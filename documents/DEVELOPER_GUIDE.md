# Geliştirici kılavuzu

## Kurulum

Windows 11, Node 22.12+, pnpm 11, Rust stable, [uv](https://docs.astral.sh/uv/) (Python 3.11'i uv kurar).

```powershell
cd services/relay-runtime; uv sync; cd ../..
pnpm install
pnpm dev   # Tauri penceresi + geliştirme sidecar'ı
```

## Testler

| Bileşen | Komut |
|---|---|
| Python | `services/relay-runtime` içinde `uv run ruff check .` · `uv run ruff format --check .` · `uv run pyright` · `uv run pytest -q` |
| Gerçek duygu modeliyle | `RELAY_EMOTION_MODEL_DIR=<klasör>` ile pytest |
| Arayüz (tüm paketler) | `pnpm lint` · `pnpm typecheck` · `pnpm test` |
| Rust | `apps/desktop/src-tauri` içinde `cargo fmt --check` · `cargo clippy --all-targets -- -D warnings` · `cargo test -- --include-ignored` (`RELAY_RUNTIME_PYTHON` gerekir) |
| Paketli sidecar | `RELAY_RUNTIME_EXE=...relay-runtime.exe uv run pytest -m packaged` |
| Paketli arayüz | `scripts/windows/ui_*.py` (test kimlikli derleme; dosya başlarındaki koşullar) |
| Sürüm tutarlılığı | `python scripts/release/check_version.py` |

Ücretli OpenAI çağrısı hiçbir otomatik testte yapılmaz.

## Derleme

```powershell
# sidecar
cd services/relay-runtime
uv sync --locked --group package
uv run pyinstaller packaging/relay-runtime.spec --noconfirm --distpath dist --workpath build/pyinstaller
cd ../..
services/relay-runtime/.venv/Scripts/python.exe scripts/release/third_party_notices.py
cd apps/desktop
pnpm build:installer            # DISTRIBUTABLE (model yok)
pnpm build:installer:internal   # INTERNAL (önce scripts/windows/stage_emotion_model.py --confirm-internal)
pnpm build:web-app              # web arayüzü (dist-web/)
```

## Sürüm ve release

Sürüm: SemVer, ön sürümler `x.y.z-rc.N`; Python'da `x.y.zrcN`. Beş package.json/Tauri dosyası, Cargo, pyproject ve `__version__` aynı olmalıdır (`check_version.py`). Bugünkü öneri **0.1.0-rc.1**; kararlı `0.1.0` ancak CURRENT_STATE'teki doğrulanmayan maddeler ve dağıtım engelleri kapandıktan sonra.

**Otomatik:** `v0.1.0-rc.1` gibi bir etiket `release.yml`'i çalıştırır: sürüm denetimi → CI → Security → modelsiz Windows installer + içerik denetimi + kurulum testi + SHA-256 → web imajı derleme/duman testi → **taslak** prerelease. Kararlı etiket ayrıca depo değişkeni `RELAY_STABLE_APPROVED=<etiket>` ister. Bu akış GitHub'da henüz **hiç çalışmadı** (ödeme engeli).

**Elle (Actions çalışmıyorsa; zorunlu kontroller atlanmaz, hepsi yerelde geçmelidir):**

1. Yukarıdaki tüm testler + `gitleaks detect` + `pnpm audit --prod` + `uvx pip-audit` + `cargo audit`.
2. Sidecar, bildirimler, `pnpm build:installer`.
3. `python scripts/release/verify_installer.py apps/desktop/src-tauri/target/release/nsis/x64/installer.nsi`.
4. Temiz bir makinede `scripts/windows/installer-smoke.ps1 -Installer <exe> -KeepRunningCheck`.
5. `Get-FileHash` ile SHA-256; `release_notes.py <sürüm>`.
6. GitHub'da elle **taslak prerelease**; yayımlamadan önce bir kişi gözden geçirir.

## API anahtarı yapılandırması

Masaüstü anahtarı yalnız uygulamadan girilir. Web anahtarı yalnız sunucu ortamındadır (`deploy/web/.env`, git'e girmez). `.env.example` dosyalarında gerçek değer bulunmaz.

## Duygu özelliği (yalnız izinli kullanım)

Dağıtılan hiçbir sürümde açılamaz: ortam değişkeni veya ayar yoktur ve üretim kimliği her zaman kapalıdır. Yalnız iş/eğitim dışı kontrollü testler için laboratuvar derlemesi yapılabilir (`pnpm exec tauri build --features emotion-lab --config '{"identifier":"app.relay.lab"}'`); kullanıcı izinleri ayrıca istenir. Web sürümünde duygu çıkarımı yoktur.

## PR zinciri

`main ← #33 ← #34 ← #35 ← #36 ← #37 ← #40 ← WP-06`. Alttan üste sırayla, zorunlu kontroller geçtikten ve onay verildikten sonra birleştirilir. Gateway #84 ayrı depodadır; Relay onun commit'ine pinlidir.
