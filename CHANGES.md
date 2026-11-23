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
