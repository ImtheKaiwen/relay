# CHANGES — Relay geliştirme günlüğü

Her iş paketi için teknik değişiklikler, kararlar, gerçek test sonuçları ve açık işler.
Sonuç etiketleri: `PASS` / `FAIL` / `BLOCKED` / `NOT_TESTED` / `NOT_MEASURED`.

---

## WP-01 — Repository bootstrap, mimari temel, ilk çalışan entegrasyon

- **Tarih:** 2026-11-23
- **Branch:** `feat/m0-foundation` · **PR:** bkz. GitHub (bu dosya PR ile birlikte güncellenir)
- **Ortam:** Windows 11 Home 10.0.26200, Python 3.11.9 (uv 0.13.7), Node 22.16, pnpm 11.9, Rust 1.99.1

### Yapılanlar

**Repo / altyapı**
- Private GitHub repo `ImtheKaiwen/relay`, topic'ler, `main` + `feat/m0-foundation`, Conventional Commits.
- `.gitignore`, `.editorconfig`, `.gitattributes`, `.env.example` (secret yok), lockfile'lar (`uv.lock`, `pnpm-lock.yaml`, `Cargo.lock`).
- GitHub Actions: `ci.yml` (Python Linux+Windows, frontend, Rust Windows + gerçek sidecar entegrasyon testi), `security.yml` (gitleaks, pnpm/pip/cargo audit). Dependabot, issue/PR şablonları.
- pnpm minimum release-age politikası korunarak `typescript-eslint` 8.72.0'a sabitlendi (8.74.0 için istisna eklenmedi).

**Python runtime (`services/relay-runtime`)**
- `composition/root.py`: tek composition root.
- `voice/`: kaiwen-gateway `VoiceBridgeSession` + Relay `DesktopMediaPort` (public `TelephonyMediaPort`), `LiveSession` koordinatörü.
- `agent/tool_runtime.py`: kaiwen-agent `ToolExecutor` + `ToolRegistry` composition (ikinci tool döngüsü yok).
- `tools/tasks.py`: `tasks.add` (onay gerekli, idempotent), `tasks.list` (salt okuma).
- `approvals/gate.py`: kaiwen-agent `ApprovalGate` protokolünü uygulayan tek kullanımlık, session/turn/call/param-hash/TTL bağlı `InteractiveApprovalGate`.
- `storage/tasks_repository.py`: numaralı migration, owner scope, idempotency key UNIQUE, thread'de SQLite.
- `providers/`: provider portu, katalog (doğrulanmamış canlı = seçilemez, fiyat yok), deterministic `FakeScriptedProvider`, Gateway OpenAI Realtime/GPT-Live audio-only adapter sarmalayıcısı.
- `emotion/`: `EmotionMode`, `ModelManifest` doğrulayıcı (placeholder, pickle, path traversal reddi), `verify_artifact` (sha256/size), `EmotionModelAdapter` portu, `UnavailableAdapter` (varsayılan), bounded drop-oldest `EmotionEngine` (epoch ile revoke yarışı koruması, timeout/fail-safe), `PcmWindower`, fail-closed `EmotionContextBridge` (gönderim yolu yok), TEST etiketli `FakeEmotionAdapter`.
- `ipc/ws_server.py`: 127.0.0.1 ephemeral port, Origin allowlist, URL query reddi, auth-first-frame (constant-time), frame/rate limitleri, bounded çıkış kuyrukları.
- `ipc/control.py` + `__main__.py`: `relay-control/1` stdio protokolü (bootstrap token, health, credential handoff, shutdown, stdin EOF → kapanış).
- `observability/`: redaksiyon filtresi (kayıtlı secret + desenler), NOT_MEASURED-güvenli latency pencereleri.

**Contracts (`packages/contracts`)**
- JSON Schema 2020-12: `command`, `event`, `control` (v1.0); 60 valid/invalid fixture; binary `relay-audio/1` çerçevesi.

**Rust / Tauri (`apps/desktop/src-tauri`)**
- Supervisor: handshake, her başlatmada yenilenen token, 60 sn'de en fazla 3 restart + backoff, health watchdog, graceful stop + kill.
- Windows Job Object (`KILL_ON_JOB_CLOSE`) ile yetim süreç koruması.
- `keyring` (windows-native) ile Credential Manager kasası; anahtar UI'ya hiç dönmez, sidecar'a yalnız stdin pipe ile.
- Komut başına ACL izni (`build.rs` app manifest + `capabilities/main-window.json`), sıkı CSP, single-instance.

**React (`apps/desktop`)**
- Splash, onboarding (emotion iki anahtar da kapalı; paylaşım anahtarı devre dışı), API key (uncontrolled input, gönderimde temizlenir), model seçimi (doğrulama rozeti, fiyat yok notu), canlı oturum (orb durumları, transkript, araç aktivitesi, onay kartı, görevler, emotion göstergesi), ayarlar, kurtarma, ErrorBoundary.
- Sıkı TS decoder + `RuntimeClient` (auth-first, korelasyon, timeout, sequence guard, backpressure), AudioWorklet PCM16 yakalama, turn-aware bounded oynatma.
- `@imthekaiwen/tokens` 0.2.0 ile light/dark/system.

### Mimari kararlar

| ID | Karar | Gerekçe |
|---|---|---|
| ADR-013 | Gateway↔Agent tool köprüsü Relay'e ait `LiveSession` + provider portunda; Agent'ın `OpenAILiveSidebandToolBridge`'i kullanılmadı | ADR-003 (Gateway ses / Agent tool) ve "ikinci ses döngüsü yok" kuralı |
| ADR-014 | Gateway 0.1.0b2 OpenAI adapterları tool event iletmediği için canlı tool yolu **BLOCKED**; Relay'de yama/fork yok | AGENTS.md "kütüphane hatasını Relay'de gizleme" |
| ADR-015 | Rust↔Python kontrol kanalı: child stdio (`relay-control/1`); UI↔Python: authenticated loopback WS | Secret argv/env/dosyaya girmez; stdin EOF = yetim koruması (08 §7 açık karar kapandı) |
| ADR-016 | `tasks.add` onay gerektirir | PRD §8 açık; daha sıkı seçenek seçildi |
| ADR-017 | Emotion event'leri contract `1.0` içinde (03 §10.5'teki `1.1` önerisinden sapma) | Önceki istemci yok; tek sürüm daha az drift |
| ADR-018 | Emotion mod/consent M0'da runtime belleğinde, her açılışta `off` | Güvenli varsayılan; kalıcı consent kaydı M-EM3 |
| ADR-019 | Canlı provider'lar yalnız debug + `RELAY_ENABLE_UNVERIFIED_LIVE=1` ile seçilebilir | Doğrulanmamış canlı yol ve ücretli trafik varsayılan kapalı |
| ADR-020 | API key doğrulaması yalnız biçim kontrolü | Ağ çağrısı/ücret olmadan; canlı doğrulama M1 |

### Gerçek doğrulama sonuçları

| Kontrol | Komut | Sonuç |
|---|---|---|
| Python lint/format | `uv run ruff check . && uv run ruff format --check .` | PASS |
| Python type (strict) | `uv run pyright` | PASS (0 hata) |
| Python testleri | `uv run pytest -q` | **140 PASS** (45'i `security` işaretli) |
| Frontend lint/type | `pnpm lint` (strictTypeChecked), `pnpm typecheck` | PASS |
| Frontend testleri | `pnpm test` (Vitest) | **69 PASS** |
| Frontend build | `vite build` | PASS |
| Rust fmt/clippy | `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings` | PASS |
| Rust testleri | `cargo test -- --include-ignored` (gerçek sidecar dahil) | **12 PASS** |
| Tauri dev smoke (Windows, bu makine) | `pnpm tauri dev` | PASS: pencere açıldı, sidecar `127.0.0.1` hazır, UI WS kimlik doğrulamalı bağlandı |
| Yetim süreç (host force-kill) | `Stop-Process -Force relay-desktop` | PASS: 2 sidecar süreci ≤2 sn'de sonlandı |
| CI (GitHub Actions, PR #7) | ci.yml: Python Linux+Windows, frontend, Rust Windows (gerçek sidecar) | PASS (4/4) |
| Güvenlik taraması | gitleaks, pnpm audit, pip-audit, cargo audit 0.23.0 | PASS (cargo audit: 0 zafiyet, 6 uyarı) |
| Canlı OpenAI ses/tool | — | **BLOCKED** (Gateway tool event yok; key/izin/bütçe verilmedi) |
| Gerçek mikrofon → ses | — | **NOT_TESTED** (yakalama kodu var, manuel test yapılmadı) |
| Windows installer / temiz VM | — | **NOT_TESTED** (sidecar exe paketlenmedi) |
| Görsel UI doğrulaması | — | **NOT_TESTED** (dev exe ekran erişimine açılamadı) |

### Ölçümler

| Metrik | Değer | Not |
|---|---|---|
| Sidecar readiness (dev venv, Python testi) | ~1.0 s | tek ölçüm, bu makine; benchmark değildir |
| Sidecar readiness (Rust supervisor testi) | stdout'a yazılır | tek ölçüm |
| Cold start, idle CPU/RAM, voice latency, interruption, emotion p95 | **NOT_MEASURED** | ölçüm altyapısı (`RuntimeMetrics`, health snapshot) var |

### Bilinen sorunlar / açık işler

- Canlı K2 kapısı BLOCKED (bkz. `documents/10_INTEGRATION_CAPABILITY_MATRIX.md` §4).
- `relay-runtime.exe` (PyInstaller) paketlenmedi → release build'de sidecar `SIDECAR_START_FAILED` raporlar.
- Windows Known Folders / `system.app.open` M1'e kaldı.
- Duygu modeli teslim edilmedi → M-EM0 BLOCKED; `visual_only` izni alınsa da analiz `unavailable`.
- `@imthekaiwen/ui-web` uyumluluk testi M2.
- Kalıcı consent ve geçmiş ayarları M-EM3/M2.
- cargo audit uyarıları (Tauri geçişli): chrono/proc-macro-error/zbus_names/zvariant(_derive) unmaintained, glib 0.18 unsound (RUSTSEC-2024-0429; Linux GTK yığını, Windows build'de kullanılmıyor). Tauri güncellemeleriyle takip edilecek.
- İlk CI turunda cargo-audit 0.21.2 yeni advisory DB'deki CVSS 4.0 kaydını parse edemedi; 0.23.0'a yükseltildi.

---

## WP-02 — Canlı ses entegrasyonu, Gateway tool köprüsü, Windows paketleme

- **Tarih:** 2026-11-24 · **Branch:** `feat/wp02-live-integration` · **Gateway PR:** ImtheKaiwen/kaiwen-gateway#82 (`3a1d04a8`)
- PR #7 CI 6/6 yeşil iken `main`'e merge edildi.

### Yapılanlar
- **Gateway (upstream):**
  - Provider-nötr semantik/tool kanalı eklendi (ADR-0008, Proposed).
  - Realtime adaptörü: tool çağrısı, transcript, lifecycle ve tool sonucu → `response.create`.
  - GPT-Live adaptörü: yalnız transcript ve lifecycle; tool desteği yok.
- **Relay runtime:**
  - `GatewaySemanticProvider` eklendi. Tool önerileri Agent `ToolExecutor` ve onay kapısından geçiyor.
  - Geri çekilen çağrıların onayı iptal ediliyor; bayat sonuç gönderilmiyor.
  - Canlı oturum açık onay (`live-cost-v1`), 15–120 sn süre sınırı ve açılış başına 3 oturumla sınırlı.
  - Yalnız kaynaklı ve tarihli resmi fiyatlar gösteriliyor.
- **Contract 1.0 ekleri:** `live_consent`, `pricing`, `live_limits`, iki yeni hata kodu; `allow_unverified_live` → `allow_live`.
- **UI:**
  - Canlı test onay kartı eklendi.
  - Ses yakalama 16 kHz dışındaki context'i reddediyor.
  - Ses hattı testleri fake Web Audio ile yazıldı.
- **Sidecar çıkışı:** stdin okuması `CancelSynchronousIo` ile iptal edilip normal finalization yapılıyor. `os._exit` yalnız loglanan yedek yol.
- **Paketleme:**
  - PyInstaller onedir sidecar (30 MB).
  - NSIS kurulum paketi, kullanıcı başına kurulum (`pnpm build:installer`, `tauri.release.conf.json` ile).
  - CI'a `package` job'u eklendi.
- **Güvenlik:** `websockets` logger'ları WARNING'e sabitlendi; DEBUG modunda handshake'teki Authorization başlığını logluyordu.

### Gerçek doğrulama
| Kontrol | Sonuç |
|---|---|
| Gateway ruff + mypy strict + pytest | PASS — 1223 passed / 24 skipped (baseline 1199) |
| Relay Python (ruff, pyright strict, pytest) | PASS — 161 test (`measure` ve `packaged` opt-in testleri dahil; paketli testler yalnız `RELAY_RUNTIME_EXE` ile çalışır) |
| Relay ↔ Gateway ↔ Agent, mock OpenAI WS | PASS: onay, ret, söz kesme, duplicate, kopma, bozuk argüman, bilinmeyen tool, oturum izolasyonu, anahtar redaksiyonu |
| Frontend (lint, typecheck, Vitest) | PASS — 88 test |
| Rust (fmt, clippy, test) | PASS — 13 test (gerçek sidecar dahil) |
| Paketli sidecar, PATH'te Python yok | PASS; spawn→ready medyan 590 ms (n=5) |
| NSIS installer | PASS: 12,85 MiB, sessiz kurulum 3,5 sn, yönetici izni yok, kurulum boyutu 32,6 MB |
| Kurulu uygulama, Python yokken | PASS. Sidecar 127.0.0.1'de dinliyor; ilk açılışta hazır olma 3,2 sn, sonraki açılışlarda ~1,9 sn (n=3) |
| Boşta kaynak kullanımı (10 sn) | CPU %0. Working set: host 28 MB, sidecar 51 MB, WebView2 toplam 350 MB |
| Kapatma / zorla öldürme | PASS: pencere kapatılınca 293 ms'de çıkış; zorla öldürmede sidecar 107 ms'de kapandı |
| Defender | Son 3 saatte tespit yok. Yerel build Mark-of-the-Web taşımadığı için SmartScreen davranışı test edilmedi. |
| İmza | NotSigned |
| Sessiz kaldırma | **WP-03R ile düzeltildi/açıklandı** (bkz. WP-03 bölümü): WP-02 testi `/D=` ile farklı klasörlere kurulum yapmıştı ve Tauri kaldırıcısı kısayolu yalnız hedefi kendi `$INSTDIR`'ı ise siler (olası neden; aynı kalıntı sonradan birebir yeniden üretilemedi). Savunma olarak `installer-hooks.nsh` eklendi. Kontrollü testte (varsayılan klasör, uygulama çalışırken) kaldırma 1,8 sn, kısayol/registry/süreç kalıntısı yok. 120 sn'den uzun süre **yeniden üretilemedi**; `uninstall.exe` kendini %TEMP%'e kopyalayıp hemen döndüğü için o ölçüm yanıltıcıydı |
| Loopback gecikme (n=20, mock) | capture→provider soketi p50 0,65 / p95 1,47 ms; onay→sonuç p50 3,55 / p95 4,72 ms; `interrupt()` p50 0,76 ms |
| Ölçülmeyenler | Tool önerisi→onay isteği, gerçek ağ/model gecikmesi, düşen ses frame sayısı: **NOT_MEASURED** |
| Gerçek mikrofon/hoparlör | **NOT_TESTED** |
| Canlı OpenAI | **NOT_VERIFIED**; ücretli çağrı yapılmadı |
| Temiz Windows VM | **NOT_TESTED** (aynı makinede, PATH'ten Python çıkarılarak denendi) |

# WP-03 — Kurtarma, gerçek duygu modeli ve Windows sürüm hazırlığı (2026-11-24)

## PR'lar
| Repo | PR | Durum |
|---|---|---|
| kaiwen-gateway | [#82](https://github.com/ImtheKaiwen/kaiwen-gateway/pull/82) semantik/tool kanalı | **MERGED** (squash) → `066440462d26c4de42c1eaab48d3200c2a4bfe03`; ağaç, Relay'in önceki pini `3a1d04a` ile birebir aynı; main CI (Fast CI) PASS |
| relay | [#23](https://github.com/ImtheKaiwen/relay/pull/23) WP-02 + WP-03R düzeltmeleri | **MERGED** (merge commit) → `1306dde0e618c8545635b20d73eb870bf57378e8`; 7/7 kontrol PASS (merge commit'te de) |
| relay | [#24](https://github.com/ImtheKaiwen/relay/pull/24) SER v5 adapter | **AÇIK** — 7/7 kontrol PASS, inceleme bekliyor (merge edilmedi) |

## WP-02R düzeltmeleri
- **Linux stdin kapanışı:** POSIX'te okuyucu thread'i kaldırıldı; stdin borusu event-loop `add_reader` ile izlenir, `stop()` kaydı siler → yorumlayıcı normal kapanır, `os._exit` fallback'i tetiklenmez. Windows `CancelSynchronousIo` yolu korundu (Linux için varsayılmadı). Test atlanmadı/gevşetilmedi; Ubuntu CI'da `test_shutdown_with_open_stdin_exits_cleanly_without_fallback` PASS. Yerelde Docker motoru kapalıydı, Linux yolu yalnız CI'da doğrulandı.
- **Windows CI:** pyright (Python 3.11) `os.set_blocking` platform daraltması düzeltildi. `package` işi artık çalışıyor (installer derleniyor + smoke). Artifact yükleme adımı hesap depolama kotası nedeniyle düşüyordu (kod hatası değil): yalnız o adım `continue-on-error`.
- **Installer:** kontrollü kurulum/çalışırken kaldırma/yeniden kurulum scripti (`scripts/windows/installer-smoke.ps1`, CI'da da koşar). Ölçüm (yerel, 3 koşu): kurulum 2,3–3,0 sn, kaldırma 1,1–1,9 sn, yeniden kurulum 1,8–2,4 sn; kalıntı dosya/registry/kısayol/süreç yok; kullanıcı verisi korunur. WP-02'deki ">120 sn" ve kalan `Relay.lnk` **yeniden üretilemedi**: o test `/D=` ile farklı klasöre kurmuştu ve `uninstall.exe` kendini %TEMP%'e kopyalayıp hemen döndüğü için süre ölçümü yanıltıcıydı. Savunma olarak NSIS post-uninstall hook'u eklendi.

## Emotion Engine (PR #24)
- **Model:** SER v5 ONNX (int8 + Silero VAD + numpy ön işleme), CPU; format, sözleşme, etiketler ve ölçümler `documents/09` §15. Kopya `.local/models/emotion/ser_v5_runtime/` (32 dosya, 457.775.954 bayt, SHA-256/boyut/sayı doğrulandı, sembolik bağ yok), git'e girmez.
- **Mimari kararlar:** ayrı worker süreci; commit'li SHA-256 listesiyle çalışmadan önce doğrulama; API anahtarsız izin listeli ortam; `off`'ta adapter hiç oluşmaz; `emotion_model_dir` bootstrap alanı (dev: `RELAY_EMOTION_MODEL_DIR`, paket: resource yolu); donmuş sidecar'da `MODEL_NOT_PACKAGED`.
- **Testler:** CI'da sentetik stub worker ile 14 test (bütünlük, kötü dosya, çökme, bozuk yanıt, hang/timeout, kuyruk sınırı, `off`, adaptive blok); yerelde gerçek model ile 3 test + 2 ölçüm testi; UI 4 test. Toplam: Python 176 PASS / 8 skip (3 gerçek model, 2 paketli sidecar, 3 ölçüm — CI dışı), Frontend 92 PASS, Rust PASS.
- **Ölçümler:** bkz. `09` §15.6 (n ve değişkenlik belirtilmiş). Özet: yükleme ~0,9 s, warm p50 ~215 ms / p95 238–542 ms, RAM ~212–220 MiB sabit, ses hattında frame kaybı 0 ve ölçülebilir gecikme artışı yok.
- **Riskler:** Türkçe doğruluk kanıtı yok; skor kalibre değil; lisans yeniden dağıtımı yasaklıyor (`BLOCKED_RIGHTS`); repo OneDrive içinde olduğundan `.local` eşitlenebilir; warm p95 makine yüküne duyarlı; model paketlenirse numpy/onnxruntime + ~101 MB eklenir (`NOT_MEASURED`).

## Doğrulanmayan / engelli
Gerçek OpenAI görüşmesi **NOT_VERIFIED** (ücretli çağrı yapılmadı); gerçek mikrofon/hoparlör **NOT_TESTED**; mikrofon/hoparlör seçici yok (backlog U10); temiz VM ve SmartScreen **NOT_TESTED**; imzasız installer; model dahil installer **BLOCKED_RIGHTS**; `adaptive` **BLOCKED**.

# WP-04 — Gerçek mikrofon altyapısı, ses hattı, duygu doğrulaması ve canlı demo hazırlığı (2026-11-24)

## GitHub
- Relay [#24](https://github.com/ImtheKaiwen/relay/pull/24) (SER v5 adapter) 7/7 kontrol yeşil, model ağırlığı/`.env` takipte yok → **MERGED**, `efc95ce1b570a33cdc0c7d8e4613e76db612ea41`; ana dal kontrolleri sonradan doğrulandı.
- WP-04 PR: [#25](https://github.com/ImtheKaiwen/relay/pull/25) (`feat/wp04-real-audio-validation`). Merge SHA'sı ve main kontrolleri bu bölümün sonundaki "Kapanış" notundadır.
- Gateway/Agent'ta yeni genel hata bulunmadı; kütüphane değişikliği yok.

## Yapılanlar
- **Mikrofon:** cihaz listeleme/seçme (`deviceId exact`), izin durumu, 5 sn test + seviye çubuğu, oturum sırasında kopma algılama (`MIC_DISCONNECTED`), seçili cihaz yoksa `MIC_DEVICE_MISSING`, ortak `CaptureClock` ile cihaz değişiminde sıra/zaman sürekliliği, geri basınçta çerçeve düşürme sayacı, sessizlik/sinyal gözlemi (1 Hz satır), 16 kHz doğrulaması, "ham ses" seçeneği (gürültü bastırma + otomatik kazanç kapalı; yankı engelleme açık).
- **Hoparlör:** `setSinkId` ile çıkış seçimi; desteklenmiyorsa/reddedilirse açık Windows varsayılanı fallback'i ve arayüzde uyarı; underrun sayacı; kapanış sonrası gelen çerçeve düşer.
- **Gateway/Agent:** yeni gerçek-Gateway akış testleri (çoklu tur, eski ses sızıntısı, oturum sonu temizliği, kopma, kayıpsız sıralı çerçeve). Mock OpenAI'ye `push_audio_delta`/`respond` test kancaları eklendi.
- **Duygu:** worker protokolüne stride; çalışma zamanı kadansı 1 s; ERROR'dan otomatik toparlanma; yerel Türkçe değerlendirme aracı + saf metrik modülü; profil/ölçüm betikleri; 15 dk kararlılık testi.
- **CI:** installer smoke'u çalışıyor; build sonucu ile artifact yüklemesi ayrı raporlanır, SHA-256 iş özetinde.

## Mimari kararlar
Tek capture hattı (runtime fan-out); duygu kadansı ölçüme göre 1 s (500 ms üretici ızgarası env ile); toparlanma motor içinde sınırlı; artifact kotası başarısızlığı gizlenmez ama build'i kırmaz.

## Testler (sayılar)
Frontend 105 PASS; Python 195 PASS / 9 skip (gerçek model + ölçüm testleri CI dışı; model klasörü verilince hepsi koştu ve geçti); Rust fmt/clippy temiz; installer smoke PASS. Ayrıntı: `documents/07`.

## Performans (bu makine; ayrıntı `documents/09` §16)
15 dk: 45.000/45.000 çerçeve, 0 düşen, 898 inference, RSS düz (Python ~67 MiB, worker ağacı ~213–219 MiB), gözlem yaşı p50 614 / p95 758 ms. Adım maliyeti oturumdan oturuma 3 kata kadar değişti (215 → ~650 ms; neden tanılanmadı). hop 500'de pencereler düştü, hop 1000'de düşmedi.

## Gerçek donanım
Realtek mikrofon+hoparlör makinede mevcut, Windows gizlilik izni açık; paketli WebView2'de AudioWorklet yüklendi, 16 kHz AudioContext açıldı, `setSinkId` var. **Gerçek mikrofon yakalama ve hoparlör çalma oturumu yapılmadı: NOT_TESTED** (WebView2 izin istemi kullanıcı onayı ister).

## Riskler
Gerçek mikrofon/yankı/çapraz konuşma doğrulanmadı; tarayıcı ses işlemesinin duygu modeline etkisi ölçülmedi; hop 1 s ile doğruluk karşılaştırılmadı; Türkçe doğruluk bilinmiyor; model dağıtım yetkisi ayrı; GPT-Live'da araç çağrısı belgelenmemiş (araç testi `gpt-realtime` ile); CI artifact kotası hesap düzeyinde; canlı OpenAI doğrulanmadı.

## Kapanış (PR #25) ve gerçek durum tablosu
| Konu | Durum |
|---|---|
| CI (7 kontrol) | PASS (Frontend, Rust, Python ubuntu + windows, gitleaks, dependency audit, Windows package) |
| **Artifact upload** | **BAŞARISIZ**: `Failed to CreateArtifact: Artifact storage quota has been hit` (GitHub hesap düzeyi kota; Relay deposunda saklı artifact yok). Job yeşil çünkü yükleme adımı bilerek `continue-on-error`; build + smoke ayrı adımlarda geçti, installer SHA-256 iş özetinde ve uyarı olarak "indirilemez" yazıldı. **CI'daki installer indirilemez; yerelde üretilir.** Kota yenilenene veya hesap ayarlarından çözülene kadar böyle |
| Gerçek mikrofon yakalama / hoparlör çalma | **NOT_TESTED** (kullanıcı izin verip test edecek) |
| Canlı OpenAI | **NOT_VERIFIED** (ücretli çağrı yapılmadı) |
| Paketli WebView2 | AudioWorklet yükleniyor, 16 kHz AudioContext, `setSinkId` var (CDP ile salt-okunur) |
| Duygu modeli installer'da | **YOK** (BLOCKED_RIGHTS); modelsiz installer |
| Yerel model ile kurulu uygulama | `RELAY_EMOTION_MODEL_DIR` + `RELAY_EMOTION_PYTHON` ile desteklenir: donmuş sidecar + dış Python + dış model klasörü → `ready` (gerçek paketli sidecar ile doğrulandı); ayarlanmazsa `MODEL_NOT_PACKAGED` |
| Kapanışta bulunan/düzeltilen hatalar | (1) `ser_v5_reviewed.json` PyInstaller paketine girmiyordu → paketli sidecar'da adapter oluşturulamıyordu; datas'a eklendi. (2) Adapter fabrikası hata fırlatırsa WebSocket işleyicisine sızıyordu; artık `unavailable` durumu. (3) `.claude/launch.json` yanlışlıkla commit'lenmişti; kaldırıldı ve `.claude/` ignore edildi. Regresyon testleri eklendi (paketli sidecar testi dahil) |

# WP-04.1 — Kritik kullanılabilirlik düzeltmeleri (2026-11-25)

Kullanıcı bildirimi: anahtarı girse de model seçilemiyor, Ayarlar'dan model değişmiyor, duygu modeli "yüklü değil", mikrofon seviyesi görünmüyor. Branch `fix/desktop-critical-usability`. PR #25'in kodu main'de (`0300410`); GitHub PR kaydı açık görünse de aynı değişiklik tekrar merge edilmedi.

## Kök nedenler (kanıtlı)
1. **Model seçilemiyor:** katalog (`catalog.get`) yalnız WebSocket bağlanınca bir kez alınıyordu. Anahtar sonradan (onboarding/Ayarlar) kaydedilince hiçbir şey kataloğu yenilemiyordu; sidecar anahtarı alsa bile UI'daki eski `KEY_MISSING` anlık görüntüsü canlı modelleri kilitli tutuyordu. Gerçek sidecar süreciyle yeniden üretilebilir: anahtar yokken `KEY_MISSING`, `credential.set` sonrası (UI yenilemeden) hâlâ eski anlık görüntü. Ek olarak Rust host, sidecar'a aktarım hatasını yutuyordu (`let _ =`) ve "kayıtlı = etkin" gösteriliyordu.
2. **Ayarlardan model değişmiyor:** aynı neden (düğmeler `selectable=false`); ayrıca Ayarlar'da seçili model gösterilmiyordu ve kayıtlı seçim artık geçersizse hiçbir uyarı yoktu.
3. **Duygu modeli "yüklü değil":** kurulu uygulamada model yok ve donmuş sidecar worker'ı çalıştıramıyordu; harici model yalnız ortam değişkenleriyle (kullanıcı için fazla karmaşık) kullanılabiliyordu.
4. **Mikrofon seviyesi:** (a) mikrofon düğmesi oturum başlayana kadar devre dışıydı ve nedeni söylenmiyordu; canlı oturum da model seçimine (1) bağlıydı. (b) Seviye göstergesi yalnız ayarlardaki küçük `progress` idi; izin penceresi yanıtlanmazsa test sonsuza dek "Dinleniyor…" gibi takılı kalıyordu. (c) AudioContext `resume()` ve askıda bağlam hatası yoktu. **Gerçek WebView2'de ölçülen:** `numberOfOutputs:0` AudioWorklet düğümü çalışıyor (1,5 sn'de 71–76 çerçeve), bağlam kullanıcı etkileşimi olmadan da `running`; yani graf kendisi bozuk değil. Gerçek mikrofon ile yakalama **NOT_TESTED** (izin kullanıcıda).

## Düzeltmeler
- Runtime her `credential.set/clear` sonrası `catalog.snapshot` **iter**; host aktarım sonucunu `synced | pending_start | failed` olarak ayrı bildirir; UI "etkin" demeyi yalnız runtime kataloğu anahtarı doğrularsa yapar, aktarım başarısızsa nedenini ve "yeniden başlat" düğmesini gösterir; model/ayar ekranına girince katalog yenilenir; devre dışı model nedeni (`KEY_MISSING`, `LIVE_DISABLED`, `PROVIDER_UNAVAILABLE`, `LIVE_BUDGET_EXHAUSTED`) gösterilir, "API anahtarı ekle" kısayolu; kayıtlı seçim geçersizse açık uyarı; model seçmek oturum başlatmaz.
- "Yerel duygu modeli" ayarı: yerel klasör ve python.exe seçimi **yerel OS diyaloğu** ile (`rfd`), Rust'ta doğrulama (mutlak yol, `..` yok, yapı denetimi, python.exe), kalıcı (`emotion-config.json`, gizli veri yok), kaydedince runtime yeniden başlar; öncelik: Ayarlar > `RELAY_EMOTION_MODEL_DIR` > kuruluma dahil klasör. Runtime SHA-256 doğrulamasını duygu açılırken yapar. Gerekli paketler yoksa `RUNTIME_DEPS_MISSING`. Kabuk komutu alınmaz, hiçbir şey çalıştırılmaz.
- Mikrofon: işlevsel seviye çubuğu (ayarlar testi + canlı oturum), açık aşamalar ("izin bekleniyor" → "dinleniyor n/5 sn · çerçeve"), kalıcı sonuç (çerçeve, tepe seviye, bağlam durumu, sessize alınmış hint), `resume()` + `AUDIO_SUSPENDED`, 20 sn izin zaman aşımı (`MIC_PERMISSION_PENDING`; geç gelen izin mikrofonu açık bırakmaz), mikrofonsuz **sentetik öz-test** (cihaz/izin arızasını uygulama arızasından ayırır), mikrofon düğmesi için "önce oturumu başlatın" açıklaması.
- Güvenlik: `.claude/launch.json` takipten çıkarıldı (önceki PR'dan); anahtar hiçbir yeni yolda görünmez.

## Gerçek Windows UI smoke (kurulu uygulama, WebView2, CDP ile gözlem; izin onaylanmadı)
Kanıt: ekran görüntüleri (`.local/shots`, repoda değil) ve DOM okumaları.
- Anahtar ekranı: "Anahtar kayıtlı ve çalışma ortamında etkin." (kullanıcının gerçek Credential Manager anahtarı; değiştirilmedi).
- Model ekranı: sahte + `gpt-realtime` + `gpt-live-*` seçilebilir; `gpt-realtime` seçilince oturum **başlamadı**, "Canlı testi başlat" onay bekliyor (ücretli çağrı yok).
- Ayarlar: model değiştirme çalıştı (`fake-scripted-v1`), seçim kalıcı (localStorage), "Seçili:" satırı güncel.
- Runtime yeniden başlatma: katalog yine seçilebilir, seçim korundu.
- Yerel SER: `emotion_config_save` ile (kötü klasör `EMOTION_MODEL_FILES_MISSING`, notepad.exe `EMOTION_PYTHON_INVALID`, göreli yol `EMOTION_PATH_NOT_ABSOLUTE` reddedildi) gerçek model + repo `.venv` Python'u kaydedildi, runtime yeniden başladı, "Yalnız göster" açılınca **`Model durumu: ready`** (paketli uygulama, gerçek ONNX). Test sonrası ayar temizlendi.
- Mikrofonsuz öz-test: seviye çubuğu hareket etti, 249 çerçeve / 5 sn, bağlam `running`, sonuç kalıcı.
- **NOT_TESTED:** gerçek mikrofon yakalama ve hoparlör çalma (WebView2 izin istemi kullanıcıya aittir), klasör/python seçici diyaloğunun elle kullanımı (OS diyaloğu otomasyonla sürülmedi), gerçek anahtar kaydetme/silme akışı (kullanıcının gerçek anahtarı korunduğu için kurulu uygulamada denenmedi; gerçek sidecar süreci + sahte anahtar testleri ve Rust birim testleri var).
- Not: `--use-fake-ui-for-media-stream` gibi izin istemini otomatik onaylayan bayraklar kullanılmadı.

## Testler
Python 205 PASS (gerçek model dahil; ölçüm testleri hariç), 4 skip; Frontend 135 PASS; Rust 21 PASS + clippy/fmt temiz; paketli sidecar testleri PASS. Yeni: `test_credential_catalog_lifecycle.py` (gerçek sidecar: anahtar yok/kaydet/değiştir/sil/LIVE_DISABLED/UI yokken/yeniden başlatma), `ApiKeySetup.test`, `ModelSelection.test`, `EmotionModelConfig.test`, `LevelMeter.test`, capture sertleştirme testleri, Rust `commands`/`emotion_config` testleri.

## Açık riskler
Gerçek mikrofon yolu hâlâ doğrulanmadı; seviye çubuğu yüksek sinyalde doyar (rms×4); duygu config bölümü OS diyaloğu elle denenmedi; model hâlâ pakete dahil değil (BLOCKED_RIGHTS); canlı OpenAI NOT_VERIFIED.

# WP-04.2 — Duygu motorunu etkinleştirme ve Agent hazırlığı (2026-11-25)

## Kapanış: PR #26
Son commit `48f5fe3`, PR kontrolleri 7/7 yeşil → **MERGED** (`44f4fd6b96a7a0b75b26c60356532166617e5841`). **Main CI düştü:** `Windows package` işi `FAIL: shortcut remains after final uninstall` ile (diğer 6 kontrol yeşil; aynı kod PR'da geçmişti). Neden ürün hatası değil, test yarışı: NSIS kaldırıcısı kurulum klasörünü kısayol ve registry anahtarından **önce** siler; smoke betiği "klasör yok" görünce hemen kısayola bakıyordu. Betik artık kalan izleri bekleyerek yoklar (`Wait-Gone`); yerelde 3/3 geçti. Bu düzeltme bu PR'da.

## Duygu modeli neden "bu kurulumda yok" diyordu?
**Yapılandırma sorunuydu (kod ve paketleme değil).** Kullanıcının `%APPDATA%\app.relay.desktop\emotion-config.json` dosyası boştu (`model_dir: null`): hiçbir model klasörü kayıtlı değildi, ortam değişkeni de yoktu. Runtime bu durumda doğru olarak `MODEL_NOT_PROVIDED` bildirir. İki ürün kusuru yanıltıcıydı:
- Mesaj sorunun nerede çözüleceğini söylemiyordu → artık "model klasörü seçilmedi (Ayarlar > Yerel duygu modeli)" ve **Ayarları aç** düğmesi var.
- Runtime yeniden başlayınca motor sessizce `off`'a dönüyordu → kullanıcının son `visual_only` tercihi artık kaydedilir ve bağlantı açılınca yeniden uygulanır (yalnız yerel analiz; sağlayıcıya hiçbir şey gitmez).

(Not: WP-04.1 QA'sında ben test sonrası ayarı temizlemiştim; kullanıcı da sonra Ayarlar'dan seçmemişti. Bu oturumda kullanıcının verdiği iki yol, uygulamanın kendi doğrulamalı komutuyla kaydedildi.)

## 11 maddelik kontrol (kurulu uygulama, gerçek WebView2 + gerçek sidecar)
1. Model klasörü: kaydedildi ve ekranda görünüyor ✔  2. Python yolu ✔  3. numpy/onnxruntime: repo `.venv`'de mevcut (testler gerçek model çalıştırdı) ✔  4. Ayar kalıcı (`emotion-config.json`) ✔  5. Kaydedince runtime yeniden başlıyor ✔  6. Sidecar yolu bootstrap ile alıyor ✔  7. SHA-256 doğrulaması geçti (model yüklendi) ✔  8. `visual_only` başlatılıyor ✔  9. Durum **`ready`** ✔ (runtime yeniden başlatıldıktan sonra da, tıklamadan) 10. **Gerçek mikrofondan** observation: **NOT_TESTED** (izin kullanıcıda); bunun yerine gerçek sidecar WebSocket'i üzerinden gerçek model + örnek konuşma kaydı: gözlemler geldi (aşağıda) 11. React'e ulaşma: reducer/bileşen birim testleri + WS'de olay; kurulu uygulamada mikrofonlu uçtan uca **NOT_TESTED**.

## Gerçek model, gerçek sidecar, gerçek WebSocket (mikrofonsuz) — `test_emotion_sidecar_e2e.py`
İkili PCM çerçeveleri → LiveSession (sahte sağlayıcı) → tek akış → duygu kuyruğu → ayrı worker → ONNX → `emotion.observation`. Hem `python -m relay_runtime` hem **donmuş sidecar** (`emotion_python` ile) geçti: model `ready`; gözlem etiketleri modelin kendi 7 sınıfından, kaynak `local_emotion_model` (test adaptörü değil), güven değeri açıkta yok; 5 sn dijital sessizlikte son gözlemler **etiketsiz** (uydurma duygu yok). Ses, modelin İngilizce/Fransızca örneğidir: bu bir **mikrofon testi değildir** ve Türkçe doğruluk hakkında bir şey söylemez (`NOT_TESTED`).

## Agent hazırlığı (ücretsiz mock; gerçek Gateway adapter + Agent)
`tasks.add`/`tasks.list` Gateway üzerinden (list onaysız, add onaylı), yetkilendirme, onay, ret, sonucun aynı oturuma `function_call_output` olarak gitmesi, sesli devam, söz kesmede eski çağrı/onayın iptali, yinelenen çağrı, bayat sonuç — mevcut testler yeniden koşuldu (45 test) + yeni `tasks.list` Gateway testi. **Yeni Agent özelliği eklenmedi.** Gerçek ücretli Agent testi kullanıcıda.

## Transkript regresyonu
Transkript yoluna dokunulmadı. Kullanıcının çalışan testi GPT-Live ile (iki transkript de dahil) olduğu için: asistan transkripti uçtan uca (mock) ve `TranscriptEvent(role="user")` eşlemesi birim düzeyinde pinlendi. Realtime kullanıcı girişi transkripsiyonu bilinçli olarak **kapalı** kalıyor (ek ücretli model). Yeni ASR/bağlantı/panel yok.

## Testler
Python 209 PASS (gerçek model dahil, ölçüm hariç), 5 skip; frontend 137 PASS; Rust clippy temiz, testler PASS; installer smoke 3/3.

## Yapılmayanlar / açık
Gerçek mikrofonla duygu gözlemi ve gerçek ücretli Agent testi kullanıcıda; Türkçe doğruluk bilinmiyor; model pakete dahil değil (`BLOCKED_RIGHTS`); `adaptive` kapalı.

# P0 — Self-contained Emotion Engine paketleme (2026-11-25)

## PR #27 kapanışı
PR #27 (son commit `c9d6749`, 7/7 yeşil) merge edildi: `d2eb7e0e50c064061a07a09cf90f00591dfb7600`. Branch: `feat/self-contained-emotion-packaging`.

## Neden kullanıcı Python ve model seçiyordu?
Donmuş (PyInstaller) sidecar'da worker için yorumlayıcı yoktu ve numpy/onnxruntime paketlenmemişti; model de lisans nedeniyle (o zamanki karar) installer'a girmiyordu. Çözüm olarak WP-04.1'de harici klasör + `python.exe` seçici eklenmişti: geliştirici için uygun, son kullanıcı için yanlış bir deneyim.

## Bağımlılık nasıl kaldırıldı?
1. **Worker = sidecar'ın kendisi:** `relay-runtime.exe --emotion-worker <model> <threads>`; `entry.py` bu bayrağı görünce yalnız worker döngüsünü çalıştırır. Ayrı süreç, izin listeli ortam, hash-gated klasör (izolasyon korunur).
2. **numpy + onnxruntime paketlendi** (spec `excludes`'tan çıkarıldı, `onnxruntime` alt modülleri toplandı). Vendor `ser` kodu paketlenmez; doğrulanmış model klasöründen yüklenir.
3. **Model installer'a dahil:** `stage_emotion_model.py` yalnız `ser_v5_reviewed.json`'daki 24 dosyayı hash doğrulayarak hazırlar; `tauri.internal-model.conf.json` ile `<kurulum>\models\emotion\ser_v5_runtime`.
4. **Arayüz:** model klasörü/python seçici ve yol girişi normal kullanıcıdan kaldırıldı (yalnız geliştirici modunda); "Duygu analizi" kartı durum + "Onar / Yeniden dene" gösterir. Kaydedilmiş harici seçim son kullanıcı sürümünde yok sayılır (dahil modeli ezemez).

**Yaklaşım seçimi:** gömme (internetsiz çalışır). İndirme alternatifi seçilmedi: erişim kontrollü kurum sunucusu yok; ilk açılışta ağ/kimlik doğrulama/yarım indirme yüzeyi eklerdi; model ~97 MiB.

## Boyut ve performans (bu makine)
| | |
|---|---|
| Kurum içi installer | **89,84 MiB** (önceki modelsiz 12,91 MiB) |
| Model (doğrulanmış 24 dosya) | 96,6 MiB (tam klasör 437 MiB; fp32/WAV/belgeler paketlenmedi) |
| Runtime + bağımlılıklar | 103 MiB (önceden 30; onnxruntime 45, numpy+libs 27) |
| Kurulu toplam | 203 MiB; kurulum 11,7–12,1 sn; kaldırma 2,5 sn |
| İlk açılış | pencere/WebView ~0,9 sn; hatırlanan opt-in ile worker ~2 sn içinde |
| Model yükleme | Kapalı→Hazır **853 ms** (arayüzde gözlenen; süreç başlatma + hash + ONNX) |
| RAM | worker ~168 MiB, sidecar ~51, uygulama ~27 MiB; mod kapalıyken worker yok (0 süreç) |
| CPU | boşta worker %0; çıkarım sırasında hop 1 s ile ~%50 çekirdek (ölçüm `09` §16) |
| Inference gecikmesi (kurulu sidecar+kurulu model, WS, n=16) | p50 596 / p95 621 ms (başka koşuda 575/817); makine durumuna duyarlı |

## Temiz kurulum doğrulaması — NE YAPILDI, NE YAPILAMADI
Windows Sandbox/VM bu makinede yok (Home sürüm, Hyper-V yok): **gerçek temiz VM = NOT_TESTED**. Bunun yerine en yakın emülasyon: önceki kurulum kaldırıldı; yalnız yeni installer kuruldu; uygulama PYTHON*/RELAY_*/VIRTUAL_ENV/UV_* ortam değişkenleri ve PATH'ten python girdileri temizlenmiş ortamda, repo'dan bağımsız (kurulu `relay-desktop.exe`) başlatıldı; `RELAY_EMOTION_MODEL_DIR` ve `RELAY_EMOTION_PYTHON` yok.
1. Açılıyor ✔ 2. Sidecar çalışıyor ✔ (`relay-runtime`) 3. Model kendiliğinden bulundu (`source: resource`, `bundled: true`) ✔ 4. Ayrı Python gerekmedi: süreç ağacı `relay-desktop → relay-runtime → relay-runtime --emotion-worker <kurulu model>`, kurulum klasöründe `python.exe` yok ✔ 5. Hash doğrulaması geçti ✔ 6. `visual_only` → **Hazır** ✔ (kullanıcının eski geliştirici ayarı yok sayıldı) 7. **Gerçek ONNX inference** ✔ (kurulu sidecar + kurulu model, WebSocket, gerçek örnek ses; etiketler modelin 7 sınıfından, kaynak `local_emotion_model`, sessizlikte etiket yok) 8. UI'a ulaşma: olaylar WS'de, React bileşen/reducer testleri ✔; **kurulu uygulamada mikrofondan uçtan uca = NOT_TESTED** 9. Mikrofon/OpenAI ses akışı: kod dokunulmadı, ilgili testler PASS; gerçek ücretli oturum yapılmadı 10. Yeniden başlatma: kapat-aç → worker 2 sn içinde, durum Hazır ✔ 11. Kaldırma: yönetilen model dosyaları silindi, kullanıcı verisi (ayar, veritabanı) korundu (smoke betiği doğrular) ✔.

Not: tahmin gerçek mikrofon yerine modelin kendi İngilizce/Fransızca örnek kaydıyla üretildi; Türkçe doğruluk **NOT_TESTED**.

## Testler
Python 212 (gerçek model + donmuş sidecar dahil, ölçüm hariç) PASS; frontend 139 PASS; Rust 22 PASS + clippy/fmt; installer smoke (modelli ve modelsiz kontrolleri) failures=0. CI modelsiz kalır.

## Açık
Gerçek temiz VM, gerçek mikrofonla duygu gözlemi, ücretli OpenAI/Agent testi, Türkçe doğruluk; kamuya açık yeniden dağıtım yetkisi (`BLOCKED_RIGHTS` public için).

**Aralıklı yavaş kaldırma (açık sorun):** son modelli installer'ın smoke koşularında 4 koşudan 1'inde kaldırma 181 sn sürüp zaman aşımına uğradı (`failures=3`); aynı installer ile hemen sonraki 2 koşu 2,4–2,5 sn'de temiz bitti. Neden **tanılanmadı** (şüphe: installer kopyalama/derleme hemen sonrası Windows Defender gerçek zamanlı taraması veya disk yarışı); WP-02'de görülen ">120 sn" ile aynı belirti olabilir. Ürün davranışı yanlış değil (dosyalar sonunda siliniyor), ama güvence verilmiyor.



---

## WP-04.3 — Sesle görev ekleme: kök neden, hat izi, dürüst GPT-Live davranışı

- **Branch:** `fix/wp04-3-voice-to-agent` · PR #28 (self-contained emotion) merge edildi: `0944b13`.
- **Gözlem (kanıt):** gerçek kullanıcı veritabanında (`%APPDATA%pp.relay.desktop
elay.db`) `tasks` tablosunda **0 satır** var: bu komut hiçbir aşamada SQLite'a ulaşmadı. Hangi modelle denendiği kayıtlı değildi; bu yüzden hangi aşamada düştüğü geriye dönük **kanıtlanamaz** (hat izi yoktu, eklendi).
- **Doğrulanan yetenek ayrımı:** `gpt-realtime` `tool_calling=true` (araçlar `session.update` ile gider), `gpt-live-1/1.1` `tool_calling=false` ve araç bildirimi **yoktur**. GPT-Live ile "Su içmek..." dendiğinde model araç çağıramaz; kullanıcıya "eklendi" demesi mümkündü ve arayüz bunu engellemiyordu. Bu, boş tablo ile tutarlı en olası nedendir ama canlı olarak ayrıca doğrulanmadı (`NOT_VERIFIED`).
- **Değişiklikler:**
  - `tool.stage` olayı (şema + fixture + TS sözleşme + reducer): hat izi, içerik taşımaz.
  - Runtime, `tasks.add` başarısından sonra `tasks.snapshot`'u kendisi iter (UI'ın tekrar sormasına bağlı değil).
  - GPT-Live için ayrı talimat: araç yok, yapamadığını söyle, `gpt-realtime` öner, asla "eklendi" deme. Araçsız oturumda ekranda kalıcı uyarı (`no-tools-notice`).
  - Araç açıklamaları ve `gpt-realtime` talimatı Türkçe doğal ifadeler için iyileştirildi (sabit anahtar kelime yok).
- **Testler (ücretsiz, gerçek Gateway adaptörü + gerçek Agent + gerçek SQLite, yalnız OpenAI sunucusu sahte):** üç ekleme komutu için onay→kayıt→snapshot→sonuç sırası, ret → kayıt yok, "göster" → onaysız liste, `session.update` içinde araçlar/talimat, GPT-Live araçsız. **Modelin Türkçe cümleyi araç çağrısına çevirmesi sahte sunucuda betiklenir; bunu yalnız gerçek `gpt-realtime` oturumu kanıtlar → `NOT_TESTED`.**
- **Açık risk (korundu):** önceki raporlanan, bir koşuda 181 sn süren nadir uninstall takılması; nedeni kanıtlanmadı, release risk listesinde durur.

---

## WP-04.4 — GPT-Live delegation + Kaiwen Agent

- **Kullanıcı doğrulaması:** `gpt-realtime` ile sesli görev ekleme gerçek oturumda başarılı (kullanıcı beyanı). **Kayıtla doğrulanmadı:** 2026-11-26 kontrolünde `%APPDATA%pp.relay.desktop
elay.db` içinde 0 görev var ve dosya 24.11'den beri yazılmamış; bu fark açıklanana kadar SQLite kabul ölçütü açık sayılır.
- **Yöntem: Responses delegation.** Relay'de ikinci bir model istemcisi, SDK veya anahtar gerekmez (AGENTS.md "Gateway semantik kanalı"); bağlamı Live hazırlar; fonksiyon çağrıları aynı sokette gelir ve mevcut Agent yürütür. Client delegation, olayda görev metni olmadığından Relay'in kendi bağlam ve model hattını kurmasını gerektirirdi.
- **Gateway:** [kaiwen-gateway#83](https://github.com/ImtheKaiwen/kaiwen-gateway/pull/83) (ADR-0009). İncelemedeki üç bulgu (kesilen turun geç çağrısı, çıktıdan önce devam, sınırsız çağrı dizini) düzeltildi; merge commit `74928535ab91673dee66edb73c0ee6c261bf0d30` pinlendi.
- **Relay:** backend `gpt-6-luna` (reasoning low, 1000 çıktı token sınırı, sıralı çağrı); 12. arka plan yanıtı tamamlanınca oturum kapanır (bekleyen onay biter ve kaydedilir, ama yeni yanıt istenmez; sağlayıcının kapanış anında başlattığı yanıt yine ücretlenebilir); `tasks.add` kaydı SQLite'tan geri okunmadan başarı dönmez; ayar reddinde araçlar kapatılır ve görünür hata; onay metni `live-cost-v2`.
- **Maliyet (resmi sayfalar, 2026-11-26):** GPT-Live $0.05/aktif dk ($0.02 standby); `gpt-6-luna` $0.10 girdi / $0.01 önbellekli / $0.50 çıktı (1M token). Görev başına arka plan maliyetinin küçük olması beklenir ama **ölçülmedi**; Relay token kullanımını okumuyor.
- **Sınırlar:** Live'da delege işi iptal eden komut yok: "sözünü kes" ve süre/oturum sonu bekleyen onayı iptal eder, sesle "vazgeç" demek bekleyen onay kartını kapatmaz. Yeni bir istek eski onayı otomatik iptal etmez. Sağlayıcı "şema kabul edildi" onayı göndermez; yalnız ret bildirilir.
- **Doğrulama:** mock GPT-Live WebSocket + gerçek Gateway/Agent/SQLite testleri. Gerçek GPT-Live oturumu (devretme, backend çağrısı, sesli sonuç, model erişimi) **NOT_VERIFIED**.

### Veritabanı tutarsızlığının nedeni (2026-11-26)

Ajan kabuğu paketli (MSIX) Claude uygulamasının alt süreci olduğundan `%APPDATA%`/`%LOCALAPPDATA%` erişimi `%LOCALAPPDATA%\Packages\Claude_*\LocalCache` altındaki özel kopyaya yönlendiriliyor. Önceki "veritabanınızda 0 görev" ve "bilgisayarınıza kuruldu" ifadeleri bu kopyaya aittir; kullanıcının gerçek verisi/kurulumu için **geçersizdir**. Kanıt: kopya `LocalCache\Roamingpp.relay.desktop` altında duruyor ve çalışan Relay (explorer.exe alt süreci) ajanın gördüğü `relay.db`'yi açık tutmuyor. Gerçek durum yalnız kullanıcının kendi PowerShell'inde `scripts/windows/relay-user-check.ps1` ile okunur.

---

## WP-05B — Ortak arayüz temeli

- `packages/ui` (shadcn/Radix + Tailwind 4, tek token/tema katmanı), minimal `apps/web` (`pnpm dev:web`, demo), `LiveSession` mantık/görünüm ayrımı, CI tüm paketleri denetliyor.
- Release CSP değişmedi; nonce yöntemi paketli uygulamada doğrulandı (ihlal 0, pozitif kontrol engellendi). Sonner reddedildi, Radix Toast.
- Mikrofon, ses, Agent, duygu ve görevlerin kurulu uygulamada yeniden doğrulanması **NOT_TESTED** (kullanıcı testi). Ayrıntı: `documents/WP05B_UI_FOUNDATION.md`.

---

## WP-05C — Premium Monochrome arayüz

- Siyah/beyaz/gri tek token sistemi; dashboard (sahne yer tutucu, voice dock, orb, waveform, sekmeli panel); web demo aynı bileşenler.
- Ses oturumu ekranların üstüne taşındı: Ayarlar ve tema değişimi mikrofonu kapatmaz.
- Rapor ve gerçek ekran görüntüleri: `documents/WP05C_VISUAL_QUALITY.md`. **Merge, kullanıcının görsel onayını bekler.** Gerçek mikrofon/ücretli oturum testleri NOT_TESTED.
- **R1 görsel cila:** yerel Inter (OFL), yeni header ve sahne kompozisyonu, hacimli monochrome orb, büyük voice dock, okunabilir görev/etkinlik/onay görünümü, gruplu Ayarlar ve model kartları; bildirim header içinde (hiçbir kontrolü örtmez). Orb kare hızı sınırlı, boşta çizim yok. Arka uç değişmedi.
- **R2 çalışma alanı:** daraltılabilir shadcn Sidebar, sayfa kaydı (Garaj, Görevler, Konuşmalar, Etkinlik, Ayarlar), isteğe bağlı boyutlandırılabilir transkript paneli, her sayfada Voice Dock ve global onay kartı; Toast'a eylem ve yığın. Tek oturum denetleyicisi ve arka uç değişmedi.
- **R2 son düzeltmeler:** transkript paneli yalnız çalışma alanında 640 px kalıyorsa yanda durur (yoksa Sheet); bildirim sayfa başlığında tek satır, hiçbir şeyi örtmez.
- **Son kabul:** hitap "siz" ile tutarlı; Sheet kapanınca odak geri döner; `ui_accept.py` kabul denetimi; WP-05D teknik notu (3D eklenmedi).

## WP-05D.1 — Gerçek 3D araç (temel)

- `packages/vehicle` (three.js): isteğe bağlı çizim, kamera görünümleri, yükleme/hata/bağlam kaybı durumları; modelden bağımsız parça manifesti.
- Model yerel dosyadır (kullanım hakları belirsiz): repoda ve installer'da yoktur. CSP değişmedi.
- Rapor: `documents/WP05D1_3D_FOUNDATION_REPORT.md`. Araç kontrolü, agent tool'u ve sesli komut eklenmedi.


## WP-05D.2 — Araç kontrol sistemi (3D simülasyon)

- Modelden bağımsız komut sözleşmesi, yetenek ve durum yönetimi; kapı, ön kapak, far, sinyal, kamera ve sıfırlama gerçek model parçalarıyla.
- Garaj'a açılır "Kontroller" alanı. Modelde olmayan parçalar "yok" olarak gösterilir ve komutta `unsupported` döner.
- Agent tool'u, sesli komut, yeni izin politikası yok; CSP ve bağımlılıklar değişmedi.

## WP-05D.3 — Sesli araç kontrolü

- `vehicle.control` / `vehicle.status` (yalnız 3D benzetim, onaysız, `vehicle:simulate`); `vehicle/1` istek/yanıt protokolü; Live (delegation) ve Realtime araç bildirimleri ve Türkçe talimatlar.
- Düzeltme: transkript, art arda gelen satırlardan sonra yeni mesajları takip etmeyi bırakabiliyordu.
- Düzeltme: küçültülmüşken oluşturulan 3D sahne kendini görünür sanıyordu.
- Yeni bağımlılık, Tauri komutu veya CSP değişikliği yok.

## WP-05D.4-R1 — Gerçek oturum hata giderme

- Düzeltme: sağlayıcı bağlantıyı temiz kapatırsa oturum sessizce açık kalıyordu.
- Ücretli oturum yalnız sağlayıcı onaylayınca “hazır” olur; hatalar anahtar/yetki/kota/zaman aşımı olarak ayrılır; hiçbir şey olmayan oturum ilk kopan katmanı söyler.
- İçeriksiz oturum özeti `diagnostics.log` dosyasında.
- Düzeltme: ücretli oturum onay kartı 3D sahnenin içine sıkışıyordu; artık ayrı pencerede.

## WP-05D.4-R2 — GPT-Live

- Düzeltme: GPT-Live'a ses akışı mikrofon kapalıyken duruyordu (belge kesintisiz akış ister); artık sessizlik gönderiliyor.
- Düzeltme: GPT-Live düz yanıttan sonra “konuşuyor”da kalıyor ve satırlar kesinleşmiyordu.
- Teşhis özetine ses zamanları, delegation ve kullanım sayaçları eklendi. Maliyet sınırları değişmedi.
