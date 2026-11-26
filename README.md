# Relay — Realtime Voice, Tools & Local Emotion Demo

**Dokümantasyon sürümü:** **0.2-draft** · **Tarih:** 24 Kasım 2026 · **Durum:** WP-04: mikrofon/hoparlör seçimi ve tanılama, tek akışlı ses hattı, yerel SER v5 duygu modeli (yalnız yerel geliştirme; dağıtım izni ayrı konu) ve Windows NSIS kurulum paketi mevcut. Uçtan uca zincir mock OpenAI sunucusuyla doğrulandı; **gerçek OpenAI ile canlı doğrulama ve gerçek mikrofon/hoparlör oturumu henüz yapılmadı** (`NOT_VERIFIED` / `NOT_TESTED`). İlerleme: [CHANGES.md](CHANGES.md), [roadmap §0](documents/08_IMPLEMENTATION_ROADMAP.md).

Relay, Renault'a sunulması değerlendirilen marka-nötr bir **Windows masaüstü teknoloji demosu**dur. Tek bir uygulama içinde OpenAI canlı ses görüşmesi, `kaiwen-gateway` (stream/oturum), `kaiwen-agent` (tool/policy/onay), Windows'a kontrollü erişim ve **arkadaş tarafından eğitilmiş bir duygu/ses tonu sınıflandırıcının yerel kullanımı** planlanır.

**Değişiklik v0.2:** Emotion Engine, paralel mikrofon analizi, sadece görsel/uyarlanabilir modlar, ayrı açık kullanıcı izinleri, modelin Windows installer içinde dağıtımı, modelin lisans ve güvenli loader gereksinimi ve ölçümlü performans/kalite testleri eklendi. v0.1 mimarisi silinmedi; ilgili belgelere v0.2 ekleri işlendi. Yeni teknik odak belgesi: **[09_EMOTION_ENGINE.md](documents/09_EMOTION_ENGINE.md)**.

## Tasarımın korunacak ana ilkeleri

1. **Marka-nötr UI**: Ürün adı Relay; Kaiwen adları yalnız bağımlılık/teknik belge olarak görünür. Renault markası ve müşteri verisi izinsiz kullanılmaz.
2. **Tek Windows installer**: Tauri 2 + Rust host + React/TypeScript + paketlenmiş Python sidecar; kullanıcının Python, Docker veya GPU yüklemesi zorunlu değildir.
3. **Tek tool otoritesi**: Gateway sesi, Agent tool/policy/onayları yönetir. Windows native tool çağrılarına Rust en son yetki kontrolünü uygular.
4. **Paralel yerel emotion**: Ana mikrofon ses yolu emotion inference'ı beklemez. Duygu motoru hata verirse sesli asistan devam eder.
5. **Consent / mahremiyet**: `off` varsayılan; `visual_only` ayrı opt-in; OpenAI'ye filtrelenmiş emotion bağlamı aktaran `adaptive` için ayrıca açık opt-in. Kullanıcının canlı sesinin OpenAI'ye gönderildiği ayrıca açıklanır.
6. **Ölçülmüş kalite**: Tahmini etiketler duygu gerçeği değildir; model yerelde çalıştırıldı (ONNX, 7 sınıf, CPU) ve ölçüldü; **Türkçe başarımı, kalibrasyonu ve yeniden dağıtım izni hâlâ doğrulanmadı**. Hiçbir aşamada kanıt olmadan PASS verilmez.

## Dokümantasyon dizini (13 belge)

| Belge | Sorumluluk |
|---|---|
| [01 — Product Requirements](documents/01_PRODUCT_REQUIREMENTS.md) | Tüm MVP gereksinimleri, Emotion modları, kabul kriterleri, kapsam |
| [02 — System Architecture](documents/02_SYSTEM_ARCHITECTURE.md) | TS/Rust/Python/Gateway/Agent/Emotion veri ve güven sınırları |
| [03 — Protocols & Contracts](documents/03_PROTOCOLS_AND_CONTRACTS.md) | WS, IPC, tools, `emotion.observation`, context event şeması |
| [04 — Security & Privacy](documents/04_SECURITY_AND_PRIVACY.md) | Key, approval, model supply chain, consent, veri saklama |
| [05 — UI/UX Design](documents/05_UI_UX_DESIGN.md) | Splash, white onboarding, API/model setup, orb, emotion indicator |
| [06 — Runtime & Distribution](documents/06_RUNTIME_AND_DISTRIBUTION.md) | Tauri sidecar, Windows model asset, CPU runtime ve installer |
| [07 — Testing & Performance](documents/07_TESTING_AND_PERFORMANCE.md) | Ses regresyonu, emotion CPU/kalite, contract/security/Windows E2E |
| [08 — Implementation Roadmap](documents/08_IMPLEMENTATION_ROADMAP.md) | Ana M0–M4 + yeni M-EM0–M-EM5 bağımlılıkları |
| [09 — Emotion Engine](documents/09_EMOTION_ENGINE.md) | Giriş/çıkış, preprocessing, model manifest, inference ve OpenAI bridge |
| [10 — Integration Capability Matrix](documents/10_INTEGRATION_CAPABILITY_MATRIX.md) | Pinli kütüphanelerin doğrulanmış yetenekleri ve engeller (WP-02) |
| [11 — Live Test Guide](documents/11_LIVE_TEST_GUIDE.md) | Kendi API anahtarınızla ilk ücretli canlı testi güvenle yapma |
| [12 — UI Redesign Backlog](documents/12_UI_REDESIGN_BACKLOG.md) | Bilinen UI sorunları ve sonraki paketin tasarım kapsamı |
| [13 — Real Device Test Guide](documents/13_REAL_DEVICE_TEST_GUIDE.md) | Mikrofon, hoparlör, canlı görüşme ve yerel duygu testi — adım adım |

[AGENTS.md](AGENTS.md) kodlama ajanlarının uyması gereken çalışma kurallarını tanımlar. İlk okuyuş: **01 → 02 → 09 → 03/04 → 05/06 → 07/08**.

## Ürün kullanıcı akışı

1. Relay splash (sadece yazı) ve açık renkli tanıtım/onboarding.
2. Emotion tanıtımı ve **kapalı varsayılan** yerel analiz / bağımsız adaptif paylaşım tercihleri.
3. OpenAI API key girişi (OS secret store); model/özellik/fiyat açıklaması.
4. Canlı voice orb, transkript, izin gerektiren tool çağrıları, tasks ve kontrollü Windows actions.
5. Opsiyonel yerel Emotion indicator: “Tahmini ses tonu” + belirsiz/kapalı/yükleniyor/hata durumları.
6. Yeterli kanıt ve açık izin varsa bağlamla uyarlanan yanıt; değilse **yalnız görsel** ya da normal konuşma.

## Mevcut kanıt / açık konular

- `kaiwen-gateway` semantik/tool kanalı (ADR-0008) upstream PR olarak açık; Relay onu tam commit SHA ile pinler. **Relay birleşik Gateway→Agent→tool konuşması yalnız mock OpenAI sunucusuyla doğrulandı.**
- `kaiwen-agent` Python beta `0.8.0b1`; `DockerSandboxRunner` var, ancak Windows + Docker Desktop ortamı için doğrulama gerekli. Docker default kullanım veya emotion inference için zorunlu değil.
- `kaiwen-design` sürüm/paket erişimi build öncesi tekrar incelenecek.
- **Duygu modeli repoda yoktur** (yerelde `.local/models/emotion/ser_v5_runtime/`, git'e girmez). Kurum içi **self-contained installer** modeli, çalışma ortamını (numpy + onnxruntime) ve worker'ı içerir; kullanıcı hiçbir şey yapılandırmaz. Bu installer yalnız şirket içi dağıtım içindir; CI modelsiz derleme üretir; kamuya açık yeniden dağıtım yetkisi ayrıca doğrulanmadan public release yapılmaz.
- OpenAI model yetenekleri ve fiyatları değişebilir; runtime'daki gerçek model/capability testi ve kaynak tarihli fiyat katalogu olmadan uyum/fatura iddiası yok.

## Kaynak teknik depolar

- [Agent](https://github.com/ImtheKaiwen/kaiwen-agent)
- [Gateway](https://github.com/ImtheKaiwen/kaiwen-gateway)
- [Design](https://github.com/ImtheKaiwen/kaiwen-design)
- [Tauri sidecar](https://v2.tauri.app/develop/sidecar/)
- [Tauri capabilities](https://v2.tauri.app/security/capabilities/)
- [OpenAI API dokümantasyonu](https://platform.openai.com/docs/)

## Sürüm notu ve kapsam dışı

**v0.1 → v0.2:** 9. teknik belge eklendi; sekiz belgenin her birine yeni duygu mimarisini ve kabul kapılarını kapsayan sürüm eki işlendi. Mevcut voice/tool planı korunmuştur. Bu ZIP yalnız Markdown tasarım dokümantasyonudur; `.exe`, Python hizmeti, `.onnx`/`.pt` model dosyası, çalışan demo veya sonuçları doğrulanmış test **içermez**.

## Geliştirici kurulumu

Gereksinimler: Windows 11, Node 22.12+, pnpm 11, Rust stable, [uv](https://docs.astral.sh/uv/) (Python 3.11 uv ile kurulur).

```powershell
cd services/relay-runtime; uv sync; cd ../..
pnpm install
pnpm dev   # Tauri penceresi + dev sidecar (repo içi .venv)
```

| Bileşen | Komutlar |
|---|---|
| Python runtime | `uv run ruff check .` · `uv run pyright` · `uv run pytest` |
| Frontend (tüm paketler) | `pnpm lint` · `pnpm typecheck` · `pnpm test` |
| Web önizlemesi (demo, anahtarsız) | `pnpm dev:web` → http://localhost:1421 · derleme `pnpm build:web` |
| Paketli CSP denemesi (Windows) | `scripts/windows/csp_probe.py` başındaki komutlar |
| Rust host | `cargo fmt --check` · `cargo clippy --all-targets -- -D warnings` · `cargo test -- --include-ignored` (`RELAY_RUNTIME_PYTHON` gerekir) |
| Sidecar paketi | `cd services/relay-runtime; uv sync --group package; uv run pyinstaller packaging/relay-runtime.spec --noconfirm --distpath dist --workpath build/pyinstaller` |
| Paketli sidecar smoke | `RELAY_RUNTIME_EXE=<repo>/services/relay-runtime/dist/relay-runtime/relay-runtime.exe uv run pytest -m packaged` |
| Installer | `cd apps/desktop; pnpm build:installer` → `apps/desktop/src-tauri/target/release/bundle/nsis/Relay_<sürüm>_x64-setup.exe` (imzasız) |

Canlı test: uygulamada API anahtarınızı girin, model seçin, "Canlı test (ücretli)" kartında süreyi seçip onaylayın. Ayrıntı: [11 — Live Test Guide](documents/11_LIVE_TEST_GUIDE.md).

Dikey dilimi denemek için model ekranında **Fake provider (test)** seçin ve canlı ekranda `görev ekle: ...` yazın; onay kartı çıkar, reddedilirse hiçbir değişiklik yapılmaz. Bu sağlayıcı gerçek bir model değildir.
