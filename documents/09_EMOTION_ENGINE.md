# 09 — Emotion Engine: yerel duygu/ses tonu sınıflandırma tasarımı

**Relay / v0.2-draft / 2026-11-23 / statü: önerilen mimari; model teslim/kalite/dağıtım henüz doğrulanmamış**

> **Merkez ilke:** Yerel model **ses tonundan bir sınıflandırma tahmini** üretir. Bu sonuç gerçek duygu, psikolojik durum veya niyetin kesin ispatı değildir. Duygu motoru sesli görüşmeden bağımsız çalışır; çalışmazsa Relay konuşmaya devam eder.

## 1. Amaç ve doğrulanması gereken önkoşullar

Amaç üç parçadır: (1) arkadaşın eğitimini yaptığı modelin sürümü sabitlenmiş ve **yetkili kullanım hakkı olan** bir kopyasını Windows installer ile yerel çalıştırmak; (2) mikrofon konuşmasının ses tonu tahminini Relay UI'da güvenilir, erişilebilir bir biçimde göstermek; (3) ancak açık izin ve kalite yeterliliği varsa bu tahminleri, asistanın yanıt üslubunu değiştirmek için OpenAI'ye kısıtlı bağlam olarak aktarmak.

**Şu anda bilinmeyenler** (hiçbiri varsayım üzerinden doldurulamaz):

- Model sahibi/kurum, kod ağırlık lisansı, üçüncü taraf veri/ön eğitim lisansı ve yeniden dağıtım izni.
- Giriş: ham waveform mu, mel-spectrogram mı, prosodic features mı, metin mi, ses+metin mi? Giriş sample rate, kanal sayısı, time window/stride.
- Model framework: PyTorch, ONNX, TensorFlow, sklearn veya başka özel runtime. Artefact boyutu, RAM/CPU gereksinimi, inference süresi.
- Çıkış: sınıflar, sınıf sırası, `logits`/softmax mı, multi-label mı? Confidence kalibre mi? Bilinmeyen/sessizlik/OOD sınıfı var mı?
- Kullanılan eğitim/holdout sesleri, dil kapsamı, konuşmacı ayrımı, etiket kalitesi, önemli domain shift kaynakları.
- OpenAI/provider adaptörünün seçilen model için **bağlam ekleme** yeteneği ve `tool` loop ile yan yana güvenilir davranışı.

**Gate EM0:** Yukarıdaki bilgilerden dağıtım için kritik olanlar eksikse, “emotion support ready” iddiası yapılmaz; owner-supplied fixture ve model artifact gerekli.

## 2. Hedef mimari ve veri akışları

```mermaid
flowchart LR
  mic[Windows mikrofonu] --> cap[React AudioWorklet: capture + timestamp]
  cap -->|öncelikli, bounded| voice[Gateway desktop voice media]
  voice <--> oai[OpenAI realtime/live session]
  voice <--> agent[Kaiwen Agent: tool policy + approvals]
  cap -->|non-blocking tap; bounded newest windows| prep[Emotion preprocessing + VAD]
  prep --> engine[Local emotion model CPU adapter]
  engine --> qual[Postprocess: quality, smoothing, hysteresis]
  qual --> gui[UI: Tahmini ses tonu + unknown/off/status]
  qual --> consent{Adaptive consent + quality + freshness + provider support?}
  consent -->|evet| bridge[Emotion Context Bridge / per-turn idempotent]
  bridge -->|semantic provider context| oai
  consent -->|hayır| none[Context not sent]
```

Bu mimari logical topoloji gösterir. Gerçek ses örnekleme yolu Tauri/React + Gateway protokol sözleşmesinde M0 sırasında doğrulanmalıdır. “Zero-copy” bir garanti değildir: mümkünse shared memory/transferable buffers ile kopya azaltılır. Önemli olan **ana akışın emotion tahminini beklememesidir**.

## 3. Sorumluluk ayrımı

- **TypeScript/React**: kullanıcı izin tercihi, AudioWorklet'den ses capture, görünür durum, tahmin geçmişi olmadan transient projection. React state'e ham audio frame yazılmaz.
- **Rust/Tauri**: installer varlık yolu/manifest bütünlüğü doğrulama, OS key vault ve sidecar denetimi; model dosyası sadece beklenen signed directory altında; modelin API key'e erişimi yok.
- **Python Relay Runtime**: `EmotionEngine` composition; `EmotionWorkerPort` interface; model formatına göre adapter, feature extraction, window scheduler, quality filter, consent gate, instrumentation.
- **Gateway**: realtime media connection, speaker/turn lifecycle, cancellation ve provider wire protocol; emotion modelinin kendisini çalıştırmaz.
- **Agent**: tool permission ve approval tek otoritesi; `emotion label` değişimi hiçbir tool iznini değiştirmez.
- **Provider Adapter**: GPT-Live/Realtme destek matrisi üzerinden konuşma bağlamına metadata ekler; unsupported endpoint uydurulmaz.
- **Model sahibi**: eğitim/etiket/sınıf/girdi sözleşmesi, ağırlık lisansı, test fixture ve performans bilgilerinin kaynağı.

## 4. Input modality kararı: ses mi, metin mi?

Ses modeli olduğunu **varsaymıyoruz**. Arkadaşın modelinin gerçek girişini öğrendikten sonra:

| Mod | Veri kaynağı | Gecikme/teknik sınır | Arayüzde açıklama |
|---|---|---|---|
| `audio` | Mikrofonun PCM frame'leri | VAD, pencereleme, sample rate/feature extraction | “Tahmini ses tonu” |
| `text` | İzinli transcript finalized segments | Transcript ancak sağlayıcı sunarsa; metinden içsel duygu daha az güvenilir | “Metinden çıkarılan duygu tahmini” |
| `multimodal` | Her iki kaynak, turn+timestamp eşleştirme | Çift giriş, transcript gecikmesi, provenance | “Konuşma analizi (ses ve metin)” |

**Görsel etikette modelin gerçekten ölçtüğü modalite söylenecek.** Ses analiz etmeyen model için “ses tonunu anlıyoruz” denmez. Gerekiyorsa product copy değişir; PRD/UX/contract güncellenir.

## 5. Model manifest ve adaptör sözleşmesi

`models/emotion/manifest.json` paket içi kaynak kaydıdır; ayrıca release bill-of-materials içinde bulunur. Zorunlu alanlar: `schema_version, id, version, model_sha256, file_format, input_modality, sample_rate_hz?, channels?, window_ms?, hop_ms?, preprocessing_version, labels, output_semantics, calibration_status, inference_runtime, license/redistribution_evidence`. Bunların model için geçerli olması şart; örnek placeholder/boş değer release'te yasaktır.

Önerilen ürün iç protokolü (uygulanmış interface iddiası değil):

```python
from typing import Protocol
from dataclasses import dataclass

@dataclass(frozen=True)
class AudioWindow:
    session_id: str
    turn_id: str
    start_mono_ms: int
    end_mono_ms: int
    pcm_mono: bytes       # doğrulanmış format; mutable buffer referansı tutulmaz

@dataclass(frozen=True)
class EmotionObservation:
    session_id: str
    turn_id: str
    label: str | None     # None: unknown/unreliable
    score: float | None   # 0..1; kalibrasyon kanıtı olmadan gerçek olasılık değildir
    quality: str
    model_version: str
    capture_end_mono_ms: int

class EmotionInferencePort(Protocol):
    async def infer(self, window: AudioWindow) -> EmotionObservation: ...
```

Bu interface Python sidecar ile ayrı worker arasında ortak kalır; tüm farklı framework'ler yalnız port adapter'ını değiştirir. ONNX çeviriminde orijinal modelin referans fixture sonuçlarıyla toleranslı parite testi yapılır. TensorFlow/PyTorch özel bağımlılıkları tüm ürüne bulaştırılmaz; yalnız ihtiyaç duyulan adapter/runtime getirilir.

## 6. Preprocessing ve segmentasyon politikası

1. Audio acquisition sırasında monoton artan `capture_timestamp` ve session/turn ID oluşturulur; provider session reset olduğunda eski emotion sonuçları artık aktif değildir.
2. Eğer model ses tabanlıysa input PCM/SR/mono modeli gerektirdiği biçime dönüştürülür. **Sample rate ve window boyu model kartından öğrenilir; rastgele 16kHz/1sn varsayılmaz.**
3. Ses tespiti (VAD) ve enerji ölçümleri sessizliği ayıklar; yüksek gürültü/speech overlap/assistant playback yankısı durumunda kalite düşer ve `unknown` sonucuna izin verilir.
4. `window_ms` ve `hop_ms` eğitimdeki segmentasyon ile uyumlu olmalı; şeffaf resampling/normalization aynı referans kodla golden fixture karşılaştırılır.
5. Model, konuşmanın kesilmesini beklemeden pencere dolunca tahmin üretebilir; ancak pencere dolmadığında ve ses zayıfken güvenli `no_observation` davranışı uygulanır.
6. Model inference'a gönderilen veriler **geçici bellek tamponudur**. Varsayılan ham ses, feature vektörü veya skor geçmişi disk/telemetry'ye yazılmaz.

## 7. Tahminlerin anlamı: etiket, güven, kalibrasyon

- `score` bir logit ya da normalize edilmiş skor olabilir. Softmax görünmesi onun gerçek dünyada % doğruluk gösterdiği anlamına gelmez.
- Modelin kendi etiket sırası immutable versioned manifestten okunur. `neutral`, `happy`, `frustrated` gibi ürün etiketleri ancak model gerçekten bu sınıfları tanıyorsa; gerekiyorsa bir **explicit label mapping** ile çevrilir.
- Kalibrasyon yoksa UX numeric score'u gizler veya `model score` olarak niteler; `confidence_kind=uncalibrated_model_score`.
- Bir karelik sınıf değişimi UI'da ani etiket dönüşümü yaratmaz. `smoothing + minimum hold + hysteresis` yalnız referans performans karşılaştırmasında seçilir; titreşimi azaltırken gecikmeyi ölçmeliyiz.
- Stability, confidence ve quality düşükse `unknown`/`belirsiz`; zorla bir duygu seçilmez. Hata oranları raporlanır, gizlenmez.

## 8. Emotion Context Bridge — OpenAI'ye güvenli yönlendirme

**Ön koşulların tümü:** `mode=adaptive`, kullanıcı ayrı OpenAI aktarım izni vermiş, model doğrulanmış, `quality=usable`, skor kabul koşullarını geçiyor, observation güncel, session+turn eşleşiyor, provider adapter verified context-injection capability bildiriyor, turn için tekrar uygulanmamış.

**Gating pseudocode (yalnız tasarım):**

```python
if not consent.adaptive or not model.verified:
    return NotApplied("consent_or_model_missing")
if observation.session_id != current_session or observation.turn_id != current_turn:
    return NotApplied("stale_turn")
if not policy.good_quality_fresh_stable(observation):
    return NotApplied("insufficient_evidence")
if not provider_caps.supports_context_insertion:
    return NotApplied("unsupported_provider")
return apply_once_at_response_boundary(policy.fixed_tone_hint(observation.label))
```

**Örnek davranış:** “Konuşma tonunda olası gerginlik sinyali var. Yanıtı kısa, sakin ve açık tut. Kullanıcıya duygu teşhisi koyma.” Modelin bilinmeyen/kararsız tahminlerinde bu mesaj üretilmez. Prompt metni modele ait serbest çıktı değildir; ürünce imzalanmış/sürümlemiş sabit ve sınırlı talimat şablonlarından gelir. Tahminler *yetki, kullanıcı hakkı veya tool risk sınıfı* değiştirmez.

**Provider uyumu:** OpenAI Realtime ve GPT-Live aynı protokole sahip varsayılmaz; kullanılan `session.update`, iç bağlam veya yanıt seviyesinde metin ekleme kabiliyeti ayrı smoke ile doğrulanır. Bağlam eklenemiyorsa **silent fallback değil**, `context.applied=false` ve açık neden kaydı. Yalnız `visual_only` aktif kalır. Session içindeki önceki bağlamın geri alınamayacağı düşünülerek hassas/yanıltıcı tanısal ifade eklenmez.

## 9. Performans ve kaynak tahsisi

| Unsur | Varsayılan tasarım | Doğrulama |
|---|---|---|
| Capture | AudioWorklet, tek microphone track | Mikrofon tek instance |
| Audio send | Gateway hattı ana öncelik | Backpressure ve playback/interrupt testleri |
| Emotion queue | En fazla 1–2 hazır pencere, eskileri drop | Queue length sabit; drop counter |
| Inference | İlk deney CPU worker thread/executor | GIL/event loop/jitter profil; gerekiyorsa ayrı process |
| GPU | Opsiyonel, kurulum şartı değil | Clean VM no-CUDA |
| Inference p95 | Pencere hazır olduktan sonra ≤200ms **aday hedef** | Model gelince gerçek benchmark, başarısızsa revize/rapor |
| UI refresh | En çok 2–4 Hz | Accessibility ve jitter ölçümü |
| Smoothing | Model etiket kararlılığına göre | F1 ve lag tradeoff raporlanır |
| Memory | Model boyutu + runtime + audio buffers için ölçümlü tavan | 30 min soğuk/ısınmış test |
| Failure | Worker degrade/timeout; ses kesintisiz | Chaos test |

Duygu p95 gecikmesi: ses pencere tamamlanması + queue wait + feature extraction + inference + smoothing + UI eyleminin toplamı. `200ms` **yalnız inference parçasına aday hedef**, tüm konuşma duygusunun 200ms içinde anlaşılma vaadi değildir. Realtime OpenAI tarafındaki ağ/model gecikmesi ayrıca ölçülür.

## 10. Güvenlik ve gizlilik politika kapıları

**İlk kurulumda iki izin de kapalı.** Birinci izin yerel analiz; ikinci izin adaptif yanıt için seçilmiş etiketlerin OpenAI'ye iletilmesi. Modlar: `off`, `visual_only`, `adaptive`. `off` iken emotion model başlatılmaz ve micro-buffers silinir. `visual_only` iken ek emotion context dışarı çıkmaz. `adaptive` modda her gönderimden önce izin tekrar doğrulanır ve sessizce devam etmez.

- Kullanıcı, OpenAI ses görüşmesi zaten bulutta işlendiği gerçeğiyle bilgilendirilir; yerel analizin sınırları ayrı açıklanır.
- Yakalanan ses **gizlice** çalıştırılmaz; mikrofon ışığı/ikon görünürdür. Model geçmişi veya kişilik profili varsayılan tutulmaz.
- Güvenilmeyen `.pth/.pt`/pickle dosyası yüklemek yürütülebilir risk taşır. Kaynak doğrulanır, güvenli export ve denetimli loader tercih edilir. Modelin kendi process'i secrets/OS tools/SQLite erişimine sahip olmamalı.
- Model değiştirme, sahte/expired event, izin iptali yarışı, CPU flood, prompt injection, yanlış sınıf, çoklu konuşmacı ve veri sızıntısı negatif testleri zorunlu.
- Hukuki dayanak, model yeniden dağıtım izni, eğitim verisi ve üçüncü taraf paket lisansları şirket sorumluları tarafından yazılı kontrol edilir.

## 11. Dağıtım formatı ve model manifesti

**Tek installer** içinde `Relay.exe`, `relay-runtime.exe`, `models/emotion/...`, CPU runtime dosyaları, lisans/notice, manifest. *Modelin tek `.exe` binary içine gömülmesi şart değildir*; kurulumda birlikte gelmesi yeterlidir. Böylece model sürümü ayrı izlenebilir ve güvenli atomik güncelleme yapılabilir.

- Paket manifestinde `sha256` ve dosya boyutu, model formatı, label/feature/preprocessing sözleşmesi ve rights evidence bulunur.
- Kurulum bozuk veya engine eksikse emotion `unavailable`; voice yine açılabilmeli. Kullanıcı model indirme/yükleme komutu görmez.
- Windows 11 x64 CPU-only smoke ilk hedef; antivirüs/EDR, OneDrive ve normal kullanıcı profili testleri ayrıca yapılır.
- Model optimize edilip ONNX'e çevrilirse baseline fixture parity ve kalite benchmark tekrarlanır; format dönüşümü metrik iyileştirmesi kanıtlanmadan kullanılmaz.

## 12. Test programı ve kabul kapıları

- **EM0**: model sahibi izin/format/card + source/test fixture; bilinmeyene PASS yazılmaz.
- **EM1**: orijinal ve paket runtime üzerinde golden inference ve CPU p50/p95; quality macro-F1 ve speaker-disjoint kanıtı.
- **EM2**: Gateway ile paralel ses fanout; `off` ve `visual_only` voice p95 regresyon, worker crash/timeout.
- **EM3**: onboarding, consent ve UI durumları; accessibility ve privacy copy; outbound zero context visual-only.
- **EM4**: provider-specific real context injection spike; adaptif izin + turn/TTL + A/B değerlendirme; **uyum yoksa feature disabled**.
- **EM5**: Windows installer, model SHA, rights notices, no Python/Docker/CUDA smoke.

Ortak test sınıfları: unit/contract, model fixture ve calibration, integration, audio stress, security, Windows E2E. Ayrıntılı ID bazında `07_TESTING_AND_PERFORMANCE.md`; M-EM bağımlılıkları `08_IMPLEMENTATION_ROADMAP.md` dosyasındadır.

## 13. Modeller ve kütüphanelerle entegrasyon sınırı

- `kaiwen-gateway`: mevcut voice adapterlarının onaylı public API'sini tüketir; Relay'e özgü emotion feature Gateway kütüphanesine varsayılan gömülmez.
- `kaiwen-agent`: tool/policy/approval tek otoritesidir; modelin emotion skorları yetki oluşturmaz. Product-owned context bridge ile provider'a giden metin ayrı konudur.
- `kaiwen-design`: UI token/komponentleri teknik kütüphane olarak kullanılabilir; kullanıcıya uygulamanın adı **Relay** görünür.
- İleride farklı yerel speech sağlayıcısı entegre edilebilecek provider sınırı korunur, mevcut demo OpenAI kullanır.
- **OpenAI modeli duyguya doğal tepki verebilir**, ama bu ayrı, ölçülebilir yerel sınıflandırıcının yerine doğrulanmış `emotion` etiketleri verdiğini kanıtlamaz. Kullanıcıya yanlış kıyas yapılmaz.

## 14. Açık kararlar ve modeli teslim eden kişiye checklist

- [ ] Modelin ana artefact'ı ve **SHA256** sağlandı.
- [ ] Model sahibi, iletişim bilgisi, ticari demo/installer **yazılı kullanım ve yeniden dağıtım izni** sağlandı.
- [ ] Framework, export formatı, ağırlık boyutu, inference script ve bağımlılık sürümleri biliniyor.
- [ ] Giriş modalitesi (audio/text/both), örnekleme hızı, pencere/stride, tensor shape, normalize/feature extractor belgeli.
- [ ] Sınıf adları/sırası, skor anlamı, `unknown`, noise/silence davranışı belgeli.
- [ ] Birkaç izinli sample audio/text fixture ve expected model output sağlandı.
- [ ] Train/test split, speaker disjoint ve Türkçe/aksana genelleme raporu mevcut veya üretilecek.
- [ ] CPU inference gerçek cihazda ölçüldü; RAM başlangıç/steady p50/p95 kaydedildi.
- [ ] Model dosyası güvenli yükleme denetiminden geçti; ONNX dönüşümü varsa parity PASS.
- [ ] Adaptif provider bağlam ekleme yolu canlı doğrulandı (ya da BLOCKED olarak kapalı).

**İlişkili belgeler:** [PRD](01_PRODUCT_REQUIREMENTS.md), [Architecture](02_SYSTEM_ARCHITECTURE.md), [Contracts](03_PROTOCOLS_AND_CONTRACTS.md), [Security](04_SECURITY_AND_PRIVACY.md), [UI/UX](05_UI_UX_DESIGN.md), [Runtime](06_RUNTIME_AND_DISTRIBUTION.md), [Testing](07_TESTING_AND_PERFORMANCE.md), [Roadmap](08_IMPLEMENTATION_ROADMAP.md).
