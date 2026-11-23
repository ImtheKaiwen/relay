# 10 — Doğrulanmış entegrasyon ve yetenek matrisi

**Relay / v0.2-draft / 2026-11-23 / WP-01 sonucu — kaynak kod incelemesi + Relay testleri. Canlı provider testi yapılmadı.**

Bu belge, 02/03/06'daki tasarım varsayımlarının pinlenmiş public sürümlerle **gerçekte** karşılaştırılmasıdır. "Tasarımda geçiyor" = uygulanmış sayılmaz.

## 1. Pinlenmiş sürümler (kaynak, lisans)

| Paket | Sürüm | Kaynak | Lisans | Doğrulama |
|---|---|---|---|---|
| `kaiwen-agent` | `0.8.0b1` | PyPI + GitHub tag `v0.8.0b1` | MIT | Kaynak incelendi; Relay testlerinde gerçek kullanım |
| `kaiwen-gateway` | `0.1.0b2` | PyPI + GitHub tag `v0.1.0b2` | MIT | Kaynak incelendi; Relay testlerinde gerçek kullanım |
| `@imthekaiwen/tokens` | `0.2.0` | npm | MIT | CSS token katmanı olarak kullanılıyor |
| `@imthekaiwen/ui-web` | `0.2.0` | npm | MIT | **Kullanılmadı** (M2'de değerlendirilecek; radix/motion bağımlılıkları M0 kapsamı dışı) |

Hiçbir kütüphane kaynağı Relay'e kopyalanmadı; tümü sürüm sabitli paket bağımlılığıdır.

## 2. Yetenek matrisi

| Yetenek | Kütüphane public API | Relay'de durum | Kanıt |
|---|---|---|---|
| Bounded çift yönlü ses köprüsü | Gateway `VoiceBridgeSession`, `TelephonyMediaPort`, `AIRealtimeMediaPort` | **Uygulandı** (desktop media port) | `test_voice_session.py::test_audio_flows_through_gateway_bridge` |
| Barge-in / turn fencing | Gateway `VoiceBridgeSession.interrupt()`, `InterruptibleAIPort` | **Uygulandı** (fake provider ile) | `test_barge_in_cancels_pending_approval_and_advances_turn` |
| OpenAI Realtime ses (wss `/v1/realtime`) | Gateway `OpenAIRealtimeMediaAdapter` | Kod hazır, **NOT_TESTED** (canlı), dev bayrağı arkasında | `providers/openai_gateway.py` |
| OpenAI GPT-Live ses (wss `/v1/live/sessions`) | Gateway `OpenAIGPTLiveMediaAdapter` | Kod hazır, **NOT_TESTED** (canlı), dev bayrağı arkasında | aynı |
| Provider function-call / transcript eventleri | Gateway 0.1.0b2 adapterları bu eventleri **iletmiyor**; `session.update` içinde `tools` yok; tool output gönderme yolu yok | **BLOCKED (upstream)** | adapter kaynak incelemesi (`_handle_server_event` yalnız audio/response/error işler) |
| Tool doğrulama + permission + policy + approval + idempotency | Agent `ToolExecutor`, `tool`, `ToolRegistry`, `ApprovalGate` protokolü | **Uygulandı** | `test_tool_runtime.py`, `test_approval_gate.py` |
| Tek kullanımlık, parametreye bağlı onay | Agent `ApprovalGate` protokolü + Relay `InteractiveApprovalGate` | **Uygulandı** (session/turn/call/param-hash/TTL) | `test_approval_gate.py` (8 negatif test) |
| Agent'ın kendi OpenAI Live tool köprüsü | Agent `OpenAILiveSidebandToolBridge` (gpt-live-1 sideband) | **Kullanılmadı** — sesi Gateway yerine Agent'a taşımak ADR-003 (Gateway ses, Agent tool) ile çelişir; ikinci ses döngüsü yaratır | karar: CHANGES.md ADR-013 |
| Emotion context injection | Hiçbir provider adapter'ı doğrulanmış bir yetenek bildirmiyor | **BLOCKED** (adaptive kapalı) | `test_context_bridge_fails_closed`, `test_adaptive_is_blocked_and_keeps_current_mode` |

## 3. M0 dikey dilimde gerçekte ne çalışıyor

```
UI (React) --auth WS--> RuntimeWsServer --> LiveSession
   binary PCM16 --> DesktopMediaPort --Gateway VoiceBridgeSession--> FakeScriptedProvider.media
   text test komutu --> FakeScriptedProvider --> ToolCallProposed
        --> RelayToolRuntime (kaiwen-agent ToolExecutor: validate, permission, policy,
            InteractiveApprovalGate, idempotency) --> SQLite tasks
        --> provider.submit_tool_result --> asistan transkript + ses (aynı oturum)
```

**Fake olan tek parça provider'dır** (ASR yok, ağ yok, API key yok). Gateway köprüsü, Agent policy/approval yolu, SQLite, WS kimlik doğrulama ve Rust supervisor gerçektir.

## 4. Canlı K2 kapısı için gerekenler

1. `kaiwen-gateway`'de ürün-bağımsız bir **semantik event / tool side-channel** public API'si (function_call → event; tool output → `conversation.item.create` + `response.create`; transcript eventleri). Relay içinde Gateway iç kodunu yamamak yasak (AGENTS.md); bu ayrı bir Gateway PR'ı olmalı.
2. Kullanıcı tarafından sağlanmış API anahtarı, açık canlı test izni ve maliyet limiti.
3. Kullanılacak model ID'si için canlı capability smoke (07 §2 T-007).

Bunlar sağlanana kadar K2 = **BLOCKED**.
