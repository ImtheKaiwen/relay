# 03 — Protokoller, şemalar ve event sözleşmeleri

**Relay / v0.2-draft / 2026-11-23 / statü: ürün-yerel öneri, mevcut public API ile birebir aynı olduğu varsayılmaz**

## 1. Sözleşme stratejisi

Bir adet `packages/contracts/schemas/` kaynak dizini; JSON Schema 2020-12 (veya ekipçe onaylanan sürüm) ile mesaj tanımları; build aşamasında TypeScript/Python/Rust tip üretimi veya uyumlu elle yazılmış tip + strict validation. Her mesaj sürümlü, tipli, uzunluğu sınırlı, schema doğrulamalı.

**İki trafik sınıfı:** (1) yüksek frekanslı **binary media**; (2) düşük frekanslı **semantic control/event**. Aynı ses chunk'ını JSON/base64 + React state'den geçirmek yasak. Gateway'in mevcut public port'larıyla desktop mapping M0'da test edilir.

## 2. Kanal ve güven sınırları

| Kanal | Kaynak/hedef | İçerik | Güvenlik |
|---|---|---|---|
| Tauri invoke | React → Rust | configure, key.save, diagnostics, permission UI ack | yalnız whitelist commands + Rust doğrulama |
| Local WSS/WS | React → Python Gateway | binary ses, event, transcript, lifecycle | `127.0.0.1` ephemeral port, cryptographic session token, Origin check |
| Private host IPC | Python runtime ↔ Rust | native action request/result, key handoff, readiness | OS ACL + process binding + per-run identity |
| Upstream | Python provider → OpenAI | ses ve model event'leri | TLS/WSS, credential trusted side only |
| SQLite adapter | Python → local SQLite | tasks, setting, audit | owner-scoped DB, migration, explicit retention |

Localhost = otomatik güvenli değildir. Her bağlantı için authentic session binding; WebSocket'i bağlayan process/Origin kaynağı kontrolü; bağlandıktan sonra `auth` tamamlanmadan audio/event kabul edilmez.

## 3. Önerilen event envelope

Aşağıdaki örnek **Relay'in iç formatıdır**, OpenAI veya Gateway'deki mevcut wire format iddiası değildir:

```json
{
  "schema_version": "1.0",
  "event_id": "evt-01",
  "session_id": "ses-opaque-id",
  "turn_id": "turn-04",
  "sequence": 18,
  "timestamp_utc": "2026-11-23T14:00:00Z",
  "type": "transcript.final",
  "payload": {"speaker": "user", "text": "Not Defteri'ni aç."}
}
```

Alan kuralları: version unknown → reject/negotiation; `session_id` trusted session'a eşlenir; `sequence` monotonic; `turn_id` stale assistant audio/events ayıklanmasında kullanılır; `event_id` dedupe; timestamp karar otoritesi değildir. Type/payload schema strict; fazla alanların kabul/ret politikası açıkça sürümlenir. Metin UTF-8 ve uzunluk limitli.

## 4. Semantik olaylar (v1 öneri)

| Event | Yön | Asgari payload | Davranış |
|---|---|---|---|
| `session.state` | server→UI | `state`, `reason?`, `capabilities?` | idle/connecting/ready/listening/speaking/reconnecting/stopped/error |
| `transcript.delta` | server→UI | `speaker`, `text_delta`, `revision` | geçici metin; yalnız aktif turn |
| `transcript.final` | server→UI | `speaker`, `text`, `quality?` | nihai metin; persist ancak opt-in |
| `voice.level` | client/local→UI | `source`, `rms_normalized` | throttle edilmiş görsel; auth/session check |
| `tool.proposed` | server→UI | `tool_name`, `summary`, `call_id` | bilgi; tek başına icra yetkisi vermez |
| `approval.requested` | server→UI | `approval_id`, `call_id`, `action`, `target`, `expires_at` | modal/card aç |
| `approval.resolved` | server→UI | `approval_id`, `decision`, `status` | sonucu göster; duplicate yanıt blok |
| `tool.completed` | server→UI | `call_id`, `outcome`, `public_result` | sesli yanıt için model devamı |
| `tool.stage` | server→UI | `call_id`, `tool_name`, `stage` | WP-04.3 gizlilik korumalı hat izi: `received` → `executed_*` → `tasks_snapshot_sent` → `result_sent`/`result_not_delivered`; argüman/başlık/anahtar taşımaz |
| `usage.updated` | server→UI | `session_id`, provider usage fields | tahmini ücret, confidence/source |
| `runtime.health` | server→UI | `component`, `status`, `code` | sidecar/provider/WS health |
| `error.public` | server→UI | `code`, `recoverable`, `message_key` | secret içermez |

Ses seviyesinin UI'ya gönderimi local olarak yapılabilir; `voice.level` socket event olması şart değildir. Her event'in ayrı public kaynağı/sahipliği implementasyon sırasında tekleştirilecektir.

## 5. Ses frame sözleşmesi

- Capture: AudioWorklet PCM Float32 → konuşulan provider/adaptörün istediği PCM16 mono/sample-rate'e **yalnız gerekli ise** dönüşüm. Örnek 20 ms frames bir başlangıç hedefidir, sağlayıcı formatı doğrulanmadan hardcode edilmez.
- Binary frame envelope: `frame_version`, `session_id` (wire bağlamında implicit olabilir), `turn_number`, `frame_sequence`, `capture_timestamp_monotonic`, codec/format negotiation. Minimum overhead; gereksiz base64 yok.
- Backpressure: `max_queued_audio_ms` sınırı (başlangıç taslak 200–500 ms aralığında benchmarkla kalibre edilecek), ring buffer high/low watermark. Aşımda drop/cancel/reconnect politikası sabitlenmeli; hiçbir durumda büyüyen sınırsız queue yok.
- Playback: turn-epoch geçersiz olduğunda tüm eski çıkış chunk'ları discard. `barge_in` cancel capability model/provider'a göre farklıdır.
- Network/token/control aynı priority queue içinde büyük ses kitleleriyle gömülmemeli.

## 6. Tool registry ve örnek şemalar

Tool adları stable semantic registry ile tanımlanır; model yalnız ürün sahibi tarafından kayıtlı tool'ları çağırabilir. Önerilen P0 araçlar:

| Tool adı | Parametreler | Side effect / onay |
|---|---|---|
| `tasks.add` | `title`, `due_at?`, `notes?` | Yerel DB yazımı; policy ile sınırlı |
| `tasks.list` | `status?`, `date_range?` | Salt okuma; PII sınırında |
| `tasks.complete` | `task_id` | DB yazımı; kaynak sahipliği denetlenir |
| `system.known_folders.list` | yok | Yalnız folder adları/konum etiketleri; path dışa sızmaz |
| `system.known_folder.open` | `folder_id` enum | Rust açar; UI onay |
| `system.app.open` | `app_id` registry enum | Rust açar; UI onay |
| `system.file.open` | `file_ref` opaque index | Rust açar; UI onay; P1/P2 |
| `demo.vehicles.lookup` | `demo_vehicle_id` | Sentetik bilgi; gerçek müşteri verisi yok |
| `sandbox.commands.run` | `preset_id`, validated params | P2 ve yalnız verified DockerRunner |

Örnek `tasks.add` sözleşmesi:

```json
{
  "name": "tasks.add",
  "arguments": {
    "title": "Renault sunumunu hazırla",
    "due_at": "2026-11-24T10:00:00+03:00"
  }
}
```

`due_at` saat dilimli ISO 8601; belirsiz tarih/saat sorulur. DB owner scope kontrol edilir. Tool result yalnız gerekli kullanıcıya açık alanları içerir.

## 7. Approval protokolü

Önerilen state makinesi:

```
PROPOSED → VALIDATED → POLICY_CHECKED → PENDING_APPROVAL
  → APPROVED → EXECUTING → SUCCEEDED / FAILED
  → DENIED / EXPIRED / CANCELLED
```

- `approval_id` tek seferlik, `call_id` + `session_id` + `trusted_user` + `tool` + normalize `target` + parametre hash + izin kapsamı ile bağlanır.
- UI yalnız `approve` veya `deny` isteğini iletir. **Bir UI tıklaması, Rust/Agent policy'de kontrol edilmeden yetki oluşturmaz.**
- Başka tool'a, başka path'e, başka session'a ait veya TTL bitmiş onay reddedilir.
- Tekrar gönderilen cevap idempotent; side effect için ayrı idempotency key. Approve sonrası uygulama kapanırsa recovery pending/unknown state'ini doğru gösterir.
- Model tool-result için `call_id` korelasyonu zorunlu; yanlış eski call'a sonuç dönülmez.
- Onay kartında işletim sistemi işlemi için tam eylem, normalize hedef, risk ve yalnız 'bu seferlik' seçeneği görünür.

Örnek `approval.requested` payload:

```json
{
  "approval_id": "apr-opaque",
  "call_id": "call-opaque",
  "action": "system.app.open",
  "target": {"app_id": "notepad", "display_name": "Not Defteri"},
  "expires_at": "2026-11-23T14:01:00Z",
  "prompt_key": "approval.open_application"
}
```

## 8. Session lifecycle ve hata kodları

| Durum | Tetikleyici | Temizlik |
|---|---|---|
| `new` | UI başlatır | no media |
| `connecting` | sidecar/adapter handshake | timeout; yetkisiz socket close |
| `ready` | provider bağlantısı ve capability OK | mikrofona izin beklenir |
| `listening` | capture aktif | giriş akışı bounded |
| `speaking` | output aktif | eski turn yakalama |
| `reconnecting` | kesinti | geçersiz token/session close; reauth |
| `stopping` | kullanıcı stop | output flush, pending tools cancel/resolve |
| `stopped` | tamamlandı | microphone tracks release, socket close |
| `failed` | unrecoverable error | fail closed, recovery UI |

Kodlar: `KEY_INVALID`, `MODEL_UNSUPPORTED`, `MODEL_NOT_AUTHORIZED`, `MIC_DENIED`, `LOCAL_AUTH_FAILED`, `PROVIDER_UNAVAILABLE`, `SIDECAR_START_FAILED`, `APPROVAL_EXPIRED`, `TOOL_DENIED`, `SANDBOX_UNAVAILABLE`, `AUDIO_FORMAT_UNSUPPORTED`, `AUDIO_BACKPRESSURE`. Teknik ayrıntı loglarda redacted, UI'ya kısa güvenli açıklama ile çıkar.

## 9. Sürüm ve test stratejisi

- Major/minor `schema_version`; breaking değişiklik major. Contract fixture'ları tüm dillerde parse/serialize round-trip testinden geçer.
- Unknown type/major → reject; replay/duplicate/stale event → deterministic handling.
- Invalid JSON depth/size, bilinmeyen komut, `turn_id` uyuşmazlığı, onay spoofing, overlong filename, Windows path traversal için negatif test.
- Provider model/API event'leri `ProviderAdapter` içinde kanonik event'e dönüşür. Provider wire formatı UI'ya sızmaz.

**İlgili belgeler:** 02 mimari, 04 güvenlik, 07 test.

## 10. v0.2 — Emotion event ve context sözleşmeleri

Buradaki olay adları **Relay'e önerilen ürün sözleşmesidir**; GPT-Live/Gateway/OpenAI'nin mevcut API olayları olarak yorumlanmamalıdır. Media akışı ve Emotion Observation ayrı kanallardır. Modelin tüm ham skorlarını sürekli dışarıya dağıtmak yerine, UI için kısıtlı semantik sonuç kullanılır.

### 10.1 `emotion.observation` (yerel, transient)

```json
{
  "schema_version": "1.1",
  "event_id": "evt-em-023",
  "session_id": "trusted-session-opaque",
  "turn_id": "turn-9",
  "sequence": 23,
  "capture_window": {"start_monotonic_ms": 101200, "end_monotonic_ms": 102800},
  "type": "emotion.observation",
  "payload": {
    "source": "local_emotion_model",
    "model_id": "approved-model",
    "model_version": "TBD",
    "session_id": "ses-...",
    "emotion": "neutral",
    "validity": "valid",
    "valid_for_ms": 8000,
    "timestamp_ms": 1795960800000,
    "energy": 0.61,
    "model_status": "ready",
    "model_score": 0.76,
    "label": "neutral",
    "uncertain": false,
    "confidence": null,
    "confidence_kind": "uncalibrated_model_score",
    "quality": "usable",
    "latency_ms": 71
  }
}
```

Örnek değerler gerçeğe ait değildir. `label` yalnız **manifestte tanımlanmış** sınıf/etiket enum'undan gelir; modelin desteklemediği `frustrated` vb. etiketler icat edilmez. `confidence_kind` kalibrasyon yoksa `uncalibrated_model_score` olarak işaretlenir ve `%76 doğruluk` anlamına gelmez. `quality` değerleri: `usable | low_signal | silence | out_of_domain | error`; `unknown`/`uncertain` tahminleri UI için desteklenir.

**Güvenilirlik kuralları:** `session_id`/`turn_id` güvenilir oturuma bağlı; `start < end`, UTC değil monotonic capture clock; eski turn/session observation reddi; max payload uzunluğu ve allowed labels; sekans artan; out-of-order sonuç için timestamp+turn filtre; finite `confidence` 0..1; `NaN`, sonsuz, eksik sürüm → ret. UI temel ses döngüsünden bağımsızdır.

`emotion`, `validity` = `valid` değilse `neutral` olur (`no_speech`, `not_speech`, `low_confidence`, `error` nedenini söyler). `valid_for_ms` geçince tahmin yok sayılır. `energy` akustik ses düzeyidir, duygu değildir. `model_score` kalibre değildir ve yüzde olarak gösterilmez. Aynı yük web duygu servisinde de kullanılır (`emotion/web_service.py`).

### 10.2 Durum olayları

| Event | Yön | Örnek alanlar | Not |
|---|---|---|---|
| `emotion.status` | runtime → UI | `mode`, `model_state`, `reason?` | `off/loading/ready/degraded/unavailable` |
| `emotion.observation` | runtime → UI | `label`, `quality`, `confidence_kind`, `window` | Görselleştirme; düşük güvende belirsiz |
| `emotion.guidance` | runtime → UI | `state` (`applied/cleared/rejected`), `tone` | Sağlayıcıya tarz notu gerçekten gönderildiğinde; içerik/skor yok |
| `emotion.consent.changed` | UI→Rust→runtime | `requested_mode`, `consent_version` | Sadece kullanıcı doğrudan değiştirir; server kanonik durumu döner |
| `emotion.error.public` | runtime → UI | `error_code`, `recoverable` | Model dosya yolu ya da özel ses içeriği gösterilmez |

Mode ve consent state'e OpenAI veya modelden gelen metinle geçilmez. UI event'i yetki kaynağı değil, Rust/trusted runtime'ın tekrar doğrulanan niyet bildirimi sayılır.

### 10.3 Sağlayıcıya giden minimum bilgi

Yalnız `adaptive` modda ve `09_EMOTION_ENGINE.md` §8 kurallarıyla sabit bir Türkçe tarz notu gider (Realtime `session.update`, GPT-Live `session.instructions.append`). Ses, skor, etiket ya da kullanıcı metni nota eklenmez. Duygu çıktıları `tool` veya `approval` yetkisini değiştirmez.

### Web duygu servisi protokolü

WebSocket (TLS ters vekilde): `start{token, consent_version, local_analysis_consent}` → `ready{session_id}` → ikili 16 kHz mono PCM16 (mesaj ≤ 200 ms) → `observation{...}`. `/healthz` model yüklüyse 200. Kapanış kodları: 4400 hatalı istek, 4401 yetkisiz, 4429 yer yok, 4503 model yok.

### 10.4 `ModelManifest` (paket içi örnek sözleşme)

```json
{
  "schema_version": "1",
  "model_id": "emotion-local-demo",
  "version": "TO_BE_FILLED",
  "artifact": {"path": "model.onnx", "sha256": "TO_BE_COMPUTED", "format": "onnx"},
  "rights": {"redistribution_approved": false, "evidence_ref": null},
  "input": {"modality": "audio", "sample_rate_hz": null, "channels": 1, "window_ms": null, "stride_ms": null},
  "preprocessing_version": "TO_BE_VERIFIED",
  "output": {"labels": [], "score_semantics": "unknown", "calibration_version": null},
  "runtime": {"cpu_supported": false, "min_onnxruntime_version": null}
}
```

Bu `manifest` **örnektir; üretimde null/boş/PLACEHOLDER kabul edilmez**. Format ONNX olmak zorunda değildir. Hash, lisans, model boyutu, sınıf sırası, sample rate, preprocessing ve test fixture'ları tamamlanmadan paket **release gate** geçemez.

### 10.5 Contract ve geri uyum

- `schema_version=1.1` Relay önerisidir; ileride kodlanacak. v1.0 istemciler emotion olaylarını açıkça ignore etmeli; bilinmeyen güvenlik/komut event'leri fail-closed.
- `off` modunda `emotion.observation` **üretilmez**; mod değişince pending inference iptal edilir ve bellekteki pencereler temizlenir.
- `emotion.context.applied` için tek seferlik turn/idempotency kaydı; tekrar event adaptif prompt'un iki kez eklenmesine yol açmaz.
- Contract testleri: stale session/turn, out-of-order, NaN skor, sahte label, high-frequency flood, consent revocation race, unsupported provider ve worker crash.

**Referans:** [09 — Emotion Engine](09_EMOTION_ENGINE.md), [07 — Test/performans](07_TESTING_AND_PERFORMANCE.md).

## 11. WP-02 — Contract 1.0 ekleri (geriye uyumlu)

`schema_version` `1.0` olarak kaldı; tüm alanlar opsiyonel veya yeni enum değeridir. Fixture'lar `packages/contracts/fixtures/v1` altındadır.

| Kanal | Değişiklik |
|---|---|
| `session.start` | `live_consent?: { notice_version: "live-cost-vN", max_duration_s: 15..120 }` alanı eklendi. Canlı provider için zorunludur; ek alanlar reddedilir. |
| `catalog.snapshot.providers[]` | `pricing: null \| ModelPricing[]` eklendi. Her kayıtta `source_url` yalnız `https://developers.openai.com/` veya `https://platform.openai.com/`, `retrieved_on` ise `YYYY-MM-DD` biçiminde olabilir. Yalnız süreye göre faturalanan modellerde `estimate_usd_per_minute` dolar. |
| `catalog.snapshot.providers[]` | `live_limits` eklendi: `notice_version`, varsayılan/min/maks süre, `warn_threshold_usd`, açılış başına oturum ve kalan hak. |
| Hata kodları | `LIVE_CONSENT_REQUIRED`, `LIVE_LIMIT_REACHED`, `TOOL_BACKEND_UNAVAILABLE` (WP-04.4: sağlayıcı delegation arka plan ayarlarını reddetti) |
| `session.state.reason` | `live_limit_reached` (süre doldu, bağlantı kapatıldı) |
| Kontrol kanalı (`relay-control/1`) | `bootstrap.allow_unverified_live` → `allow_live` olarak yeniden adlandırıldı. Host ve runtime aynı commit'te güncellendi. |

Gateway tarafındaki provider-nötr semantik sözleşme (`SEMANTIC_CONTRACT_VERSION = "1.0"`) Relay'in UI contract'ından bağımsızdır. Provider event adları UI'ya ulaşmaz.

## WP-04.1 ekleri (2026-11-25)

- **Katalog yenileme:** runtime her `credential.set`/`credential.clear` kontrol komutundan sonra, ack'in ardından `catalog.snapshot` olayını bağlı UI'ya iter (bağlı UI yoksa düşer; sonraki `catalog.get` güncel olur).
- **Host komutları (Tauri):** `credential_save`/`credential_delete` artık `{configured, runtime: synced|pending_start|failed}` döner (`runtime` sidecar'ın ack'ini yansıtır). Yeni ACL'li komutlar: `emotion_config_get`, `emotion_config_pick_model_dir`, `emotion_config_pick_python`, `emotion_config_save` (doğrular, kaydeder, runtime'ı yeniden başlatır). Seçiciler yerel OS diyaloğudur; yol WebView'den serbest metinle gelse de `save` yeniden doğrular.
- **Bootstrap (additive):** `emotion_python` (isteğe bağlı mutlak yol). Hata kodları: `EMOTION_PATH_*`, `EMOTION_PYTHON_INVALID`, `EMOTION_MODEL_FILES_MISSING`, `EMOTION_CONFIG_WRITE_FAILED`; runtime durum nedenleri: `RUNTIME_DEPS_MISSING`, `EMOTION_PYTHON_MISSING`.
- **Capture hata kodları (ek):** `MIC_PERMISSION_PENDING`, `AUDIO_SUSPENDED`.

## WP-04 ekleri: ses yakalama ve çalma sözleşmesi (2026-11-24)

- **Yakalama (React):** `getUserMedia({audio:{channelCount:1, deviceId:{exact}?, echoCancellation:true, noiseSuppression, autoGainControl}})`. `rawAudio=true` gürültü bastırma ve otomatik kazancı kapatır (duygu modeli ses seviyesi/ton ipuçlarına duyarlıdır); yankı engelleme açık kalır. AudioContext 16 kHz değilse yakalama `AUDIO_FORMAT_UNSUPPORTED` ile reddedilir (yanlış etiketleme yok).
- **Çerçeve:** 20 ms, 320 örnek PCM16 mono, `sequence` tek `CaptureClock` ile cihaz değişiminde de artar, `timestamp_ms` aynı saatten. WS `bufferedAmount` eşiği aşılırsa `sendAudio=false` döner ve çerçeve **düşer** (sayaç: `dropped`); sınırsız kuyruk yoktur.
- **Hata kodları (UI):** `MIC_DENIED`, `MIC_UNAVAILABLE`, `MIC_DEVICE_MISSING` (seçili cihaz yok), `MIC_DISCONNECTED` (oturum sırasında cihaz kopması/izin iptali), `AUDIO_FORMAT_UNSUPPORTED`.
- **Gözlem:** capture her çerçevede `frames`, `dropped`, `maxGapMs`, `signalSeen`, `silentMs`, `sampleRate`, `deviceLabel` tutar; UI 1 Hz okur (çerçeve başına React render yok).
- **Çalma:** `AudioPlayback`; `setSinkId` varsa seçilen çıkış, yoksa/reddedilirse Windows varsayılanı (`outputRouting: selected|default`). En fazla ~2 s ileri zamanlama; `turn_id` daha eski çerçeveler düşer; yeni tur/flush tüm kaynakları durdurur; `close()` sonrası gelen çerçeve düşer. Underrun: akış ortasında <300 ms boşluk.
- **Bootstrap (host → runtime), additive:** `emotion_model_dir` (isteğe bağlı mutlak yol). Şema sürümü 1.0 korunur.
- **Geliştirici ortam değişkenleri (protokol değil):** `RELAY_EMOTION_MODEL_DIR` (yalnız debug host), `RELAY_EMOTION_HOP_MS` (500/1000/1500/2000, varsayılan 1000), `RELAY_EMOTION_THREADS` (varsayılan 1).

## WP-05D.3 eki: `vehicle/1` (araç benzetimi istek/yanıtı)

- **İstek (runtime → UI olayı `vehicle.command`):** `{protocol:"vehicle/1", vehicle_request_id:"veh-<16 hex>", commands:[0..8]}`. Zarftaki `session_id`/`turn_id` oturuma bağlar. Boş `commands` = yalnız durum oku.
- **Yanıt (UI → runtime komutu `vehicle.result`):** `{protocol, session_id, vehicle_request_id, results:[komut başına], state:{ready, visible, driver_side, openings{current,target}, lights, view}}`.
- **Tek kullanım:** her istek en çok bir yanıtla kapanır; geç, yinelenen, bilinmeyen veya başka oturuma ait yanıt `VEHICLE_REQUEST_UNKNOWN` döner ve hiçbir şeyi değiştirmez. UI aynı istek kimliğini ikinci kez uygulamaz.
- **Zaman aşımı:** 3 sn. Sonuç `VEHICLE_TIMEOUT`: değişip değişmediği **bilinmiyor** olarak bildirilir. Otomatik yeniden deneme yok.
- **Kabul ≠ tamamlanma:** sonuç komutun kabul edildiğini söyler; `current != target` ise parça hâlâ hareket ediyordur.
- Tanımlar: `packages/contracts/schemas/v1/{command,event}.schema.json`.
