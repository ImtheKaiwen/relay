# 10 — Doğrulanmış entegrasyon ve yetenek matrisi

**Relay / v0.2-draft / 2026-11-24 / WP-02 sonucu — kaynak incelemesi, resmi OpenAI belgeleri (2026-11-23) ve mock'lu testler. Ücretli canlı provider testi yapılmadı.**

Bu belge, 02/03/06'daki tasarım varsayımlarının pinlenmiş sürümlerle **gerçekte** karşılaştırılmasıdır. "Tasarımda geçiyor" uygulanmış sayılmaz; "mock'la geçti" canlı doğrulanmış sayılmaz.

## 1. Pinlenmiş sürümler (kaynak, lisans)

| Paket | Sürüm | Kaynak | Lisans | Doğrulama |
|---|---|---|---|---|
| `kaiwen-agent` | `0.8.0b1` | PyPI + GitHub tag `v0.8.0b1` | MIT | Kaynak incelendi; Relay testlerinde gerçek kullanım |
| `kaiwen-gateway[openai]` | git commit `066440462d26c4de42c1eaab48d3200c2a4bfe03` (`0.1.0b2` + semantik kanal) | [ImtheKaiwen/kaiwen-gateway#82](https://github.com/ImtheKaiwen/kaiwen-gateway/pull/82) (main'e squash merge edildi; ağaç, daha önce pinlenen `3a1d04a` ile birebir aynı), `uv.lock` ile sabit | MIT | Upstream PR; Gateway suite 1223 PASS; Relay testlerinde gerçek kullanım |
| `@imthekaiwen/tokens` | `0.2.0` | npm | MIT | CSS token katmanı |
| `@imthekaiwen/ui-web` | `0.2.0` | npm | MIT | **Kullanılmadı** (M2) |
| `pyinstaller` (yalnız build) | `6.16.0` | PyPI, `package` dependency group | GPL-2.0 + bootloader istisnası | Sidecar onedir paketleme; runtime bağımlılığı değil |

Hiçbir kütüphane kaynağı Relay'e kopyalanmadı. Gateway hareketli `main` dalı değil, tam SHA ile pinlenir; yeni bir PyPI sürümü yayımlanınca (bu iş paketinde yayımlanmadı) PyPI pinine dönülecek.

## 2. Yetenek matrisi

| Yetenek | Kütüphane public API | Relay'de durum | Kanıt |
|---|---|---|---|
| Bounded çift yönlü ses köprüsü | Gateway `VoiceBridgeSession` | **Uygulandı** | `test_voice_session.py`, `test_gateway_live_integration.py` |
| Barge-in / turn fencing | `VoiceBridgeSession.interrupt()`, `InterruptibleAIPort` | **Uygulandı**; Realtime'da upstream `response.cancel` mock'ta gözlendi | `test_barge_in_invalidates_pending_approval_and_sends_no_stale_result` |
| Semantik kanal (tool çağrısı, transcript, lifecycle) | Gateway `SemanticRealtimePort` (ADR-0008, Proposed) | **Uygulandı** (`GatewaySemanticProvider`) | `test_gateway_live_integration.py` (12 test) |
| OpenAI Realtime `gpt-realtime`: ses + tool + asistan transcript | `OpenAIRealtimeMediaAdapter` (`enable_semantic_events`, `tools`) | **MOCK_VERIFIED**; canlı **NOT_VERIFIED** | mock OpenAI WS sunucusu (gerçek WebSocket) |
| Realtime tool sonucu → yanıt devamı | `submit_tool_result` → `conversation.item.create` + `response.create` | **MOCK_VERIFIED** | `test_voice_tool_call_approved_result_returned_and_spoken_same_session` |
| Realtime kullanıcı transcript'i | `input_transcription_model` | **Kapalı** (ek ücretli model; açık karar gerekiyor) | — |
| OpenAI GPT-Live `gpt-live-1` / `gpt-live-1.1`: ses + transcript delta | `OpenAIGPTLiveMediaAdapter` (`enable_semantic_events`) | **MOCK_VERIFIED** (Gateway testleri); canlı **NOT_VERIFIED** | `kaiwen-gateway/tests/test_openai_gpt_live_semantic.py` |
| GPT-Live tool çağrısı (Responses delegation) | Gateway `ResponsesDelegationConfig` (ADR-0009), backend `gpt-6-luna`; Relay Agent onayı + SQLite | **MOCK_VERIFIED**; canlı **NOT_VERIFIED** | `tests/test_wp044_gpt_live_delegation.py`, Gateway `tests/test_openai_gpt_live_delegation.py` |
| Tool doğrulama + izin + policy + onay + idempotency | Agent `ToolExecutor`, `ApprovalGate` | **Uygulandı**; yeni yetki sistemi yok | `test_tool_runtime.py`, `test_approval_gate.py` |
| Duplicate/replay tool event | Gateway `ToolCallTracker` + Agent idempotency anahtarı | **Uygulandı** (tek onay, tek kayıt) | `test_duplicate_tool_events_create_one_approval_and_one_task` |
| Bayat sonuç reddi (kesinti / oturum kapanışı) | `ToolCallCancelled`, `StaleToolCallError` | **Uygulandı** (upstream'e hiçbir şey gitmez) | interruption, disconnect, session-isolation testleri |
| Fiyat gösterimi | — | Yalnız resmi, kaynaklı ve tarihli fiyatlar | `providers/pricing.py`, `test_catalog_pricing_is_source_dated_and_not_guessed` |
| Emotion context injection | Hiçbir adapter doğrulanmış yetenek bildirmiyor | **BLOCKED** (`adaptive` kapalı) | `test_context_bridge_fails_closed` |

## 3. Ücretsiz testlerde gerçekte çalışan zincir

```
UI (React) --auth WS--> RuntimeWsServer --> LiveSession
  binary PCM16 --> DesktopMediaPort --VoiceBridgeSession--> OpenAIRealtimeMediaAdapter --WS--> [mock OpenAI]
  [mock] function_call --> Gateway semantik kanal --> GatewaySemanticProvider --> ToolCallProposed
     --> RelayToolRuntime (Agent ToolExecutor: validate, permission, InteractiveApprovalGate, idempotency)
     --> SQLite --> submit_tool_result --> conversation.item.create + response.create --> [mock]
  [mock] transcript + audio --> aynı oturumda UI
```

Mock olan tek parça OpenAI sunucusudur (loopback, anahtar yok, ücret yok). Gateway adapter'ı gerçek WebSocket istemcisidir.

## 4. Canlı K2 kapısı

| Ön koşul | Durum |
|---|---|
| Gateway semantik/tool public API'si | **DONE** (upstream PR #82; maintainer kabulü/release bekliyor) |
| Relay entegrasyonu + negatif testler | **DONE** (mock) |
| Kullanıcı başlatmalı, maliyet onaylı canlı test akışı | **DONE** (`live-cost-v1`, 15–120 sn, açılış başına 3 oturum) |
| Kullanıcının kendi anahtarıyla gerçek smoke (`gpt-realtime`, tool + sesli devam) | **NOT_VERIFIED** — kullanıcı başlatacak (bkz. `documents/11_LIVE_TEST_GUIDE.md`) |

**Not:** OpenAI model sayfası `gpt-realtime`'ı "Deprecated" olarak işaretliyor. Yeni realtime modelleri (ör. `gpt-realtime-2`) için event uyumluluğu doğrulanmadı ve katalogda yok.

## 5. Emotion modeli (WP-03)

| Yetenek | Durum | Kanıt |
|---|---|---|
| SER v5 ONNX yerel inference (CPU, ayrı süreç) | **LOCAL_VERIFIED** (yalnız bu makinede, İngilizce/Fransızca örnek WAV) | `test_emotion_ser_v5.py` (`real_model`), `documents/09` §15 |
| Türkçe doğruluğu | **NOT_TESTED** | — |
| Installer'a model dahil etme | **BLOCKED_RIGHTS** | `KULLANIM.md`: yeniden dağıtım yok |
| Adaptive (sağlayıcı bağlamı) | **BLOCKED** | sağlayıcı sözleşmesi doğrulanmadı |

## 6. Ses cihazları ve hat (WP-04)

| Yetenek | Durum | Kanıt |
|---|---|---|
| Mikrofon listeleme/seçme, izin durumu, kopma algılama | **MOCK_VERIFIED** (fake `getUserMedia`/`enumerateDevices`); gerçek cihaz **NOT_TESTED** | `audioPipeline.test.ts`, `AudioDevices.test.tsx` |
| Çıkış cihazı (`setSinkId`) | Destek var (Chromium 156 tarayıcı bölmesinde); **WebView2'de NOT_TESTED**; yoksa açık varsayılan çıkış fallback'i | testler: destekli/reddedilen/desteksiz |
| Tek capture → Gateway + duygu kuyruğu | **Gerçek Gateway + stub/gerçek worker ile doğrulandı** (mock OpenAI) | `test_wp04_audio_flows.py` |
| Barge-in, eski ses/onay iptali, oturum sonu temizliği | **Gerçek Gateway ile doğrulandı** (mock OpenAI) | aynı dosya + `test_gateway_live_integration.py` |
| Duygu worker çökme/timeout/toparlanma | **DONE** (stub ve gerçek model) | `test_emotion_ser_v5.py` |
| Gerçek mikrofonla uçtan uca oturum | **NOT_TESTED** | kullanıcı cihazında |
| GPT-Live sesli iptal/değiştirme (bekleyen onayı sesle geri çekme) | Live'da delege işi iptal komutu belgelenmemiş | **Uygulanmadı** — onay kartında reddet / sözünü kes | WP-04.4 |

