# 02 — Sistem mimarisi

**Relay / v0.2-draft / 2026-11-23 / statü: hedef tasarım; çalışan entegrasyon iddiası değildir**

## 1. Temel mimari karar

Tek dağıtılabilir masaüstü ürün; **Tauri 2 + React/TypeScript** kullanıcı arayüzü, **Rust** güvenilir yerel host, ve **bir adet yönetilen Python sidecar süreci**. Python, tüketici uygulamanın orchestration/root composition katmanıdır ve sürümü sabitlenmiş `kaiwen-gateway`, `kaiwen-agent` paketlerini kullanır. SQLite yerel veriler içindir. Docker yalnızca isteğe bağlı `SandboxRunner` işlerinde kullanılır. Ağ bağlantısı isteyen canlı model oturumu OpenAI'ye gider; hiçbir “Relay cloud backend” MVP için gerekmez.

Mimarî yaklaşım: **Modular Monolith + Ports & Adapters + least authority**. Tek paket, net modüller, ayrılabilir sağlayıcı adaptörleri. Öngörülmemiş uzaktan mikroservisler kurulmaz.

## 2. Bağlam diyagramı

```mermaid
flowchart TB
  U[Kullanıcı] --> UI[React WebView2 · Tauri]
  UI -->|invoke: kontrol| R[Rust host / capabilities]
  UI -->|WS: audio+semantic events| GW[Python: Gateway voice bridge]
  R <-->|internal IPC: yalnız izinli işlemler| P[Python product runtime]
  GW --> AI[OpenAI Realtime veya GPT-Live provider]
  GW <-->|tek oturum tool bridge| AG[Python: Kaiwen Agent policy+tools]
  AG --> TASK[Tasks + SQLite]
  AG -->|validated host action| R
  AG -->|opsiyonel| SANDBOX[DockerSandboxRunner]
  R --> OS[Windows APIs + Credential Manager]
  UI -->|approval response, Rust doğrulaması| R
```

**Not:** Diyagram mantıksal sahipliği anlatır. Python runtime ve Gateway/Agent aynı süreçte oluşturulabilir; uygulamadaki kesin bağlantı sözleşmesi M0 sırasında public API'lerle doğrulanacaktır. Ses/semantik olayların hangi transport endpoint'inde taşındığı versiyonlu bir adaptör sözleşmesiyle belirlenir, Gateway'in telefon uç noktaları desktop için doğrudan varsayılmaz.

## 3. Sorumluluk matrisi ve sınır yasaları

| Bileşen | Sahip olduğu | Sahip olmadığı |
|---|---|---|
| React UI | ekran, rendering, form, orb, sadece transient UI state | API key, dosya/süreç yetkisi, tool policy |
| Rust host | child lifecycle, key store, known folders, native launch, OS-level authorization | LLM tool loop, ses inference, provider protokolü |
| Python Relay runtime | product prompts/tools, storage adapters, provider selection, composition | sınırsız Windows host komutları, ikinci ses model döngüsü |
| Gateway | transport, voice bridge, media/cancel, network health, session | tool authorization/agent scheduler |
| Agent | model tool validation, permissions, approvals, idempotency, audit | WebSocket public listener, ham ses tamponlama |
| OpenAI adapter | sağlayıcı wire format, ses formatı ve provider event dönüşümü | izin olmadan yerel side-effect başlatma |
| SQLite | tasks, preferences, minimal audit | API key, ham ses varsayılan persist, model token secret |

**Bağımlılık yönleri:** UI → sözleşmeler/host; Rust host → native OS/host contracts; Python product → Gateway+Agent public API; provider adapter → provider SDK. `kaiwen-agent` veya `kaiwen-gateway`, Relay UI/ürün promptuna bağımlı yapılmaz. `kaiwen-agent → kaiwen-gateway` bağımlılığı yaratılmaz. Kod copy-paste ile “entegrasyon” sayılmaz.

## 4. Hedef repository dizinleri

```text
relay/
├── apps/desktop/
│   ├── src/
│   │   ├── app/                      # bootstrap, shell, routes, providers
│   │   ├── features/
│   │   │   ├── onboarding/
│   │   │   ├── credentials/
│   │   │   ├── models/
│   │   │   ├── voice/
│   │   │   ├── approvals/
│   │   │   ├── tasks/
│   │   │   ├── settings/
│   │   │   └── history/
│   │   └── shared/{api,audio,ui,state,types}/
│   ├── src-tauri/
│   │   ├── src/
│   │   │   ├── bootstrap/
│   │   │   ├── sidecar/
│   │   │   ├── credentials/
│   │   │   ├── ipc/
│   │   │   ├── system/
│   │   │   ├── actions/
│   │   │   ├── security/
│   │   │   ├── windows/
│   │   │   └── diagnostics/
│   │   ├── capabilities/
│   │   └── tauri.conf.json
│   └── package.json
├── services/relay-runtime/
│   ├── src/relay_runtime/
│   │   ├── composition/
│   │   ├── voice/
│   │   ├── agent/
│   │   ├── providers/
│   │   ├── tools/{tasks,windows,knowledge,code}/
│   │   ├── approvals/
│   │   ├── storage/
│   │   ├── contracts/
│   │   └── observability/
│   └── pyproject.toml
├── packages/contracts/{schemas,typescript,generated}/
├── tests/{contract,integration,e2e,security,performance}/
├── documents/
├── scripts/
├── .github/workflows/
├── README.md
└── AGENTS.md
```

Dosya sistemi iskeleti modül bazlı büyür. Her yeni modül için “ports/adapters” katmanı gerekmedikçe yaratılmaz. Abstraction yalnız ikinci gerçek implementasyon veya test ihtiyacı varsa eklenir.

## 5. TypeScript / React mimarisi

- `app/`: route state, theme/i18n, top-level error boundaries, lifecycle. Splash Tauri window olabilir; welcome/ayarlar ana pencere içinde.
- `features/voice`: `VoiceSessionController` (finite state machine), `AudioWorkletCapture`, `AudioOutputQueue`, `TranscriptProjector`, `VoiceOrb` (render only), `VoiceToolbar`. Audio frame'leri Redux/Zustand veya React state'e her 20 ms gönderilmez; UI sadece coarse amplitude ve semantik event alır.
- `features/approvals`: immutable `ApprovalRequest` kartı; cancel/expiry görsel durumu; kullanıcı reddettiğinde optimistic success yok.
- `features/models`: `ModelCatalog`, `CapabilityMatrix`, pricing estimate açıklaması, seçili modelin bağlantı capability kontrolü.
- `shared/api`: `DesktopHostClient`, `LocalVoiceClient`, `EventEnvelopeDecoder`; component doğrudan `invoke()` çağırmaz.
- UI'de backend event'lerinin sıra/oturum kontrolü, decode sonrası yapılır. Kaynak gerçekliği yoksa transcript metni “transkripsiyon mevcut değil” durumunda kalır.

**State sınırları:** persistent preference Rust/Python tarafında; geçici UI state React; canlı session authoritative state Python/Gateway; approval authoritative state Agent. İki ayrı yerde asıl izin tablosu tutulmaz.

## 6. Rust host mimarisi

Örnek trait/port düzeyinde ayrım (çalışan kod değil):

```rust
pub trait CredentialStore { /* save / read / delete via OS secret vault */ }
pub trait KnownFolderResolver { /* desktop / documents / downloads */ }
pub trait NativeActionExecutor { /* only registered semantic actions */ }
pub trait SidecarSupervisor { /* start / readiness / stop / health */ }
```

- Rust giriş noktasında `tauri::Builder` ile dar `invoke_handler` komutları kaydedilir. Tauri capabilities her native action için güvenlik yerine geçmez; özel Rust komutları ayrıca trusted action policy uygular.
- `sidecar`: max bir child; singleton lock; readiness; bounded exponential backoff; process tree cleanup; graceful shutdown; orphan PID tespiti; safe-mode UI.
- `credentials`: key'ler yalnız Windows Secret Store; key hiçbir `invoke` cevabında açık dönmez. Python'a ihtiyaç halinde trusted private IPC veya child process inherited handle üzerinden iletilir; command line ve environment değerlerinde key geçmez.
- `system`: Windows KNOWNFOLDERID/SHGetKnownFolderPath gibi API'lerle konum bulma. OneDrive Desktop redirect varsayımsal path ile tahmin edilmez.
- `actions`: `app.open` allowlisted uygulama ID'sini, `folder.open` known-folder ID'sini, `file.open` onaylı file handle/path'i native API'yle açar. Model hiçbir shell string/URL scheme seçemez.

## 7. Python runtime mimarisi

`CompositionRoot` package version/capability kontrolü → Gateway voice adapter → Agent policy pipeline → product tools → repositories. **Agent tek izin otoritesidir; Rust OS sınırında ikinci deny kontrolü uygular.**

Önerilen kullanım sırası:

1. `ProviderRegistry` izin verilen model/adaptör kombinasyonlarını seçer.
2. `LiveSessionCoordinator` tek konuşma/session ID ve trusted user scope oluşturur.
3. Gateway ham ses ve provider event'lerini taşır.
4. Provider function/tool teklifini Bridge, Agent'ın resmi tool execution/approval API'sine gönderir.
5. Bekleyen onay UI'ya semantic event olarak iletilir.
6. Approval gate sonuçlandığında tool sonucu aynı provider çağrısına eşlenir.
7. İdempotent task write veya Rust native action ile sonuç dönülür.

**M0 riski:** Realtime tool bridge ve Agent'ın published API'si arasında gerekli karşılıkların tamlığı henüz kanıtlı değildir. Private API veya ikinci tool-loop kullanılmadan adapter tasarlanmalıdır. Gerekirse reusable ürün-bağımsız API Gateway/Agent'da ayrı PR olarak geliştirilir.

## 8. Ses yolunun tasarımı

```
Microphone → getUserMedia → AudioWorklet
  → sample rate/channel/frame adaptörü (provider adapter isteğine göre)
  → bounded queue, binary WS → Gateway voice bridge
  → OpenAI provider session
  → provider audio → bounded output ring buffer → AudioWorklet playback
```

- Desktop transport adapter'ı gerekli; sentetik telephony endpoint'i otomatik desktop sözleşmesi değildir.
- Ağdaki kesilme/sessizlik, komut ve transcript için aynı ana event loop'u tıkamamalı.
- Backpressure: aşırı dolumda sonsuz kuyruk yapma; güvenli drop/cancel ve UI degraded uyarısı.
- Barge-in: output flush, pending generation cancellation (sağlayıcı destekliyorsa), turn ID artırma, eski event'leri yok sayma.
- Ses/Tool semantik kontrol mesajları yüksek frekanslı audio buffer içine kodlanmaz; ayrı tipli channel/event.

## 9. Veri ve oturum sahipliği

`Session` ile `Conversation` farklıdır. Session geçici canlı provider bağlantısıdır; Conversation ancak kullanıcı geçmişe izin verirse uzun süreli yerel kayda dönüşür. P0 tek aktif sesli oturum; multiwindow veya arka planda bekleyen ikinci mikrofon bağlantısı yok.

SQLite ürün verisi: `tasks`, `settings`, `model_catalog_cache`, `audit_minimal`, `conversations` (opsiyonel). `credentials` tablosu yok. Raw audio kayıt varsayılan yok. Secret ve PII redaction tüm log sink'lerde zorunlu.

## 10. Mimari ADR listesi

| ADR | Karar | Gerekçe |
|---|---|---|
| ADR-001 | Tauri+React, Electron değil | Hafif desktop UX, mevcut Rust native yetenekleri |
| ADR-002 | Tek Python sidecar | Sıfır kullanıcı Python/Docker bağımlılığı hedefi |
| ADR-003 | Gateway ses, Agent tools | Tek otorite; iki runtime döngüsü yok |
| ADR-004 | Contracts-first transport | Rust/TS/Python drift ve approval replay önleme |
| ADR-005 | Docker sadece opsiyonel sandbox | Şirket Windows cihazlarında Docker zorunlu değil |
| ADR-006 | Key OS secret store'da | frontend veya DB güvenlik sınırı yok |
| ADR-007 | UI marka-nötr, libraries internal | kurumsal demo konumlandırması |

## 11. Kaynaklar ve doğrulama

- Agent: https://github.com/ImtheKaiwen/kaiwen-agent/blob/main/docs/consumer-agent-brief.md
- Gateway: https://github.com/ImtheKaiwen/kaiwen-gateway/blob/main/docs/ARCHITECTURE.md
- Tauri sidecar: https://v2.tauri.app/develop/sidecar/
- Tauri process model: https://v2.tauri.app/concept/process-model/
- Tauri capabilities: https://v2.tauri.app/security/capabilities/

**İlişkili belgeler:** 03 protokoller, 04 güvenlik, 06 dağıtım, 08 yol haritası.

## 12. v0.2 — Emotion Engine ile yeni sistem sınırları

Yeni varsayılan mimari: *tek paketlenmiş masaüstü uygulaması*, bir Tauri/Rust ana süreç, bir Python composition sidecar ve **yalnız ölçüm gerektirirse** ayrık yerel Emotion Worker alt süreci. Worker ayrık süreç olursa Rust supervisor onu da yaşam döngüsü kapsamında izler; ayrı Docker engine veya mikroservis gerekmez. Model installer'da veri dosyasıdır; UI'dan yüklenmez ve internetten otomatik indirilmez.

```mermaid
flowchart TB
    MIC[Microphone / AudioWorklet capture] --> CAP[Bounded capture fan-out / VAD / format adaptors]
    CAP -->|priority A: audio frames| GW[Gateway desktop media transport]
    CAP -->|priority B: local frame windows; drop-old| EW[Emotion Worker / inference adapter]
    GW <-->|single provider session| OAI[OpenAI GPT-Live or Realtime]
    GW <-->|approved tool call/result| AG[Agent policy / tool execution]
    EW --> EVT[Emotion result normalizer: confidence, validity, smoothing]
    EVT --> UI[Relay UI: estimated voice tone]
    EVT -.->|optional, consented, turn-boundary, capability verified| CTX[Emotion Context Bridge]
    CTX -.->|semantic context only; no permission grant| OAI
    AG -->|validated action + one-time approval| RH[Rust native host]
    RH --> WIN[Windows known folders / allowlisted app open]
    AG --> DB[SQLite tasks]
```

**Önemli:** Diyagramdaki `Emotion Context Bridge → OpenAI` okları **önerilen davranışı** gösterir, mevcut Gateway/Agent'ın hazır bir API'sini ispatlamaz. Model/protokol bazında bağlam ekleme API'si M0/M-EM4 sırasında doğrulanır. Adaptif veri yolu WP-05D.5'te `emotion.tone` + Gateway `ConversationGuidancePort` ile eklendi; gerçek sağlayıcıda doğrulanmadığı için deneysel olarak işaretlidir.

### 12.1 Modül sorumlulukları

| Modül | Yapar | Kesinlikle yapmaz |
|---|---|---|
| `shared/audio/capture` (TS) | Tek mikrofon acquisition, PCM frame ID / zaman damgası, bounded fan-out | Model inference, sınırsız audio buffer, her frame'de React re-render |
| `relay_runtime.emotion.preprocessing` | Sürümlü resample, VAD gating, feature extraction, fixed window | Canlı sesin zorunlu kritik yolunu yavaşlatma |
| `relay_runtime.emotion.inference` | Model adapter ile local CPU inference, zaman ve kalite meta | Network call, API key alma, dosya/süreç yetkisi |
| `relay_runtime.emotion.postprocess` | Etiket map, smoothing/hysteresis, düşük güven ve sessizlik işaretleri | İçsel duyguya kesin tanı koyma |
| `relay_runtime.emotion.tone` | İzin + kararlılık + geçerlilik süresi; sabit tarz notu | Prompt tekrarını spamlama, tool approval verme |
| `relay_runtime.emotion.web_service` | Web dağıtımı: tek paylaşılan model, oturum başına yalıtılmış buffer | Sağlayıcı anahtarı tutmak, ses/sonuç saklamak |
| `relay_runtime.emotion.lifecycle` | Model doğrulama, warmup, watchdog, graceful disable | Ses/agent oturumunu worker'a bağımlı kılma |
| React `features/emotion` | UI gösterim, mod aç/kapat, tanıtım/onay, erişilebilirlik | Yetki/policy hakemliği veya inference |
| Rust `sidecar/model_resources` | Bundle integrity, asset dir, izinli worker başlatma | Model çıktılarını gerçeğe dönüştürme, UI kullanıcısı yerine karar verme |

### 12.2 Dosya yapısına eklenecek parçalar

```text
apps/desktop/src/features/emotion/
  EmotionIndicator.tsx      # tahmini etiket + güven / yaş / degraded
  EmotionConsent.tsx        # visual/adaptive/off izin ekranı
  emotionStore.ts           # yalnız coarse UI state; audio tutmaz
services/relay-runtime/src/relay_runtime/emotion/
  engine.py                 # üst seviye lifecycle, geçerli session/turn denetimi
  contract.py               # model bağımsız EmotionObservation / ModelManifest
  preprocessing.py          # model-specific sample rate, VAD, windowing
  inference.py              # adapter + worker interface
  smoothing.py              # hysteresis / unknown-state
  tone.py                   # izin ve kararlılık kontrollü konuşma tarzı notu
  adapters/{onnx,pytorch}.py  # yalnız gerçekten gereken adapter oluşturulur
packages/contracts/schemas/emotion/
  emotion_observation.schema.json
  emotion_status.schema.json
models/emotion/
  manifest.json             # model sürümü + sha256 + lisans + preprocessing
  model.onnx                # örnek uzantı: gerçek format henüz bilinmiyor
```

### 12.3 Yaşam döngüsü ve hata izolasyonu

1. Uygulama başlar; model manifesti yalnız kurulumda bulunan imzalı/denetimli varlıklardan doğrulanır. **Duygu analizi opt-in verilmeden başlatılmaz.**
2. Mikrofon açılırsa capture iki bounded hatta yönlendirilir. Duygu hattı yoğunlaşırsa `drop-oldest`/`coalesce latest` yapar; voice hattını bekletmez.
3. Model analizi istemeden kapatılır veya worker çökerse ses, tool ve konuşma aynı oturumda devam eder; UI `emotion.unavailable`/`emotion.off` gösterir.
4. `visual_only` sonuçları yalnız UI'ya; `adaptive` sonuçları ayrıca consent+quality+freshness+provider support denetiminden geçer; model erişimi olmadığı durumda asistan doğal sesiyle çalışır.
5. Kullanıcı mikrofonu kapatırsa her iki hatta kalan buffer ve pending inference silinir; worker gereksiz arka plan dinlemesi yapmaz.

### 12.4 Karar kayıtları (ADR ekleri)

| ADR | Karar | Statü |
|---|---|---|
| ADR-008 | Duygu inference ana medya yolunun dışında | Hedef/uygulanacak |
| ADR-009 | Model dosyası installer ile gelir; secret'a erişmez | Hedef; arkadaş modelinin lisansı bekleniyor |
| ADR-010 | Adaptif bağlam için ayrı açık opt-in ve TTL | Hedef; provider compatibility spike bekleniyor |
| ADR-011 | UI “tahmini ses tonu” + belirsiz modu sunar | Hedef |
| ADR-012 | Ayrık worker ancak profil sonuçları gerekçe verirse | Karar kapısı (M-EM2) |

**Referans:** [09 — Emotion Engine](09_EMOTION_ENGINE.md); [03](03_PROTOCOLS_AND_CONTRACTS.md), [04](04_SECURITY_AND_PRIVACY.md), [07](07_TESTING_AND_PERFORMANCE.md).

## 13. WP-02 — Gerçekleşen Gateway semantik/tool köprüsü (2026-11-24)

```
OpenAI (wss) ⇄ Gateway OpenAIRealtimeMediaAdapter ─┬─ media: AIRealtimeMediaPort ⇄ VoiceBridgeSession ⇄ DesktopMediaPort ⇄ UI
                                                   └─ semantik: SemanticRealtimePort (ADR-0008)
                                                          ↓ ToolCallRequested / Cancelled / Transcript / Lifecycle
                                              Relay GatewaySemanticProvider → LiveSession
                                                          ↓ ToolCallProposed
                                              kaiwen-agent ToolExecutor (validate → permission → InteractiveApprovalGate → idempotency → execute)
                                                          ↓ sonuç
                                              submit_tool_result → Gateway → conversation.item.create + response.create
```

- Media ve semantik düzlemler ayrıdır. Gateway semantik olayları bloklamayan, sınırlı bir kanala yazar; tool hattı yavaşlarsa ses beklemez.
- Gateway hiçbir tool'u yetkilendirmez. Tek tool otoritesi Agent'tır ve yeni bir yetki sistemi eklenmedi.
- Kimlikler ayrıdır:
  - Gateway `turn_id` güvenilir yerel tur sayacıdır.
  - Provider `call_id` opak bir kimliktir.
  - Relay `session_id` uygulama oturum kimliğidir.
- Söz kesme veya oturum kapanışı, bekleyen çağrıları Gateway'de `ToolCallCancelled` yapar. Relay bu durumda o çağrının onayını iptal eder; bayat sonuç upstream'e gönderilmez.
- Canlı oturum `ProviderCatalog` tarafından açılır ve şu sırayla korunur:
  1. Kill switch (`RELAY_DISABLE_LIVE=1`).
  2. API anahtarı.
  3. `live_consent`.
  4. Açılış başına bütçe.
  Süre sınırı ise `LiveSession` içindeki bir zamanlayıcıyla uygulanır.

## WP-05D.1 eki: 3D araç

`packages/vehicle` (three.js) yalnız sunumdur: ses, onay ve agent yollarına dokunmaz. Araç, anlamsal parça manifestiyle tanımlanır; model uygulamanın parçası değildir. Ayrıntı: `WP05D1_3D_FOUNDATION_REPORT.md`.

## WP-05D.2 eki: araç kontrolü (yalnız simülasyon)

`packages/vehicle` içinde: `control.ts` (komut sözleşmesi, yetenekler, durum, yay tabanlı hareket; three.js ve React bağımsız), `rig.ts` (durumu model pozuna ve lamba malzemelerine uygular), `ControlPanel.tsx` (elle kontrol). `VehicleController` kabuğun (Shell) içinde, sayfaların üstünde yaşar. Sesli komut aşaması aynı `execute`/`parseCommand` yolunu kullanacaktır; bugün agent'a açık bir araç tool'u yoktur. Ayrıntı: `WP05D2_VEHICLE_CONTROL_REPORT.md`.

## WP-05D.3 eki: sesli araç kontrolü

`provider → kaiwen-agent (vehicle.control) → VehicleBridge → vehicle.command → useVehicleCommands → VehicleController → 3D sahne → vehicle.result → tool sonucu → provider`. Aracın tek yetkili durumu UI'daki `VehicleController`'dır (elle panel de onu kullanır); runtime durum tutmaz. UI tarafındaki yanıtlayıcı (`packages/vehicle/src/remote.ts`) platform bağımsızdır. Ayrıntı: `WP05D3_VOICE_VEHICLE_CONTROL_REPORT.md`.

## Web dağıtımı (WP-06)

```
tarayıcı ──HTTPS/WSS── Caddy (TLS) ── relay_runtime.web (tek süreç)
                                        ├─ giriş: erişim kodu → kısa ömürlü belirteç
                                        └─ bağlı her kullanıcıya ayrı RuntimeApp
                                             (kendi veritabanı, onayları, araçları, araç köprüsü, ses oturumu)
```

Arayüz masaüstüyle aynı kaynaktan derlenir (`vite --mode web`); fark yalnız `WebHostClient`'tır (anahtar ekranı yok, belirteç sekmede). Protokol masaüstü protokolüdür. Paylaşılan tek şeyler sunucu anahtarı ve günlük ücretli oturum defteridir. Kapsam dışı: yatay ölçekleme, kurumsal kimlik, web'de duygu analizi (`emotion` servisi isteğe bağlı ve arka uca bağlı değildir).
