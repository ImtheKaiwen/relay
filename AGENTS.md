# AGENTS.md — Relay kodlama ajanları için çalışma sözleşmesi

**Sürüm:** 0.2-draft · 2026-11-24 (WP-02 ekleri). Bu dosya mimari ve geliştirici kurallarını kapsar, dokümanlardan bağımsız “uygulandı” kanıtı sayılmaz.

## Başlamadan zorunlu okuma

1. `README.md` ve `documents/01_PRODUCT_REQUIREMENTS.md` — ürün kapsamı/consent.
2. `documents/02_SYSTEM_ARCHITECTURE.md` — React/Rust/Python/Gateway/Agent/Emotion sınırları.
3. `documents/09_EMOTION_ENGINE.md` — model özellikleri bilinmeyen alanlar ve M-EM kapıları.
4. `documents/03_PROTOCOLS_AND_CONTRACTS.md` + `04_SECURITY_AND_PRIVACY.md` — WS, native IPC, tool approval ve model güvenliği.
5. `documents/07_TESTING_AND_PERFORMANCE.md` + `08_IMPLEMENTATION_ROADMAP.md` — testler ve aşama kabul şartları.

## Mimari kurallar (zorunlu)

- **Kopyalamak yok:** `kaiwen-agent`, `kaiwen-gateway`, `kaiwen-design` public paketlerini sürüme sabitle; repo iç kaynak dosyalarını Relay'e taşıyarak sahte entegrasyon yapma.
- **Sorumluluk:** React görüntü ve kullanıcı niyeti; Rust güvenli native actions/key/sidecar; Python composition; Gateway voice transport; Agent tool policy/approval; Emotion Engine yerel sınıflandırma.
- **Tek yetki:** Emotion score asla tool izin, uygulama açma hakkı veya onay bypass gerekçesi değil. Model tool çağrısı olsa bile izin gerekir.
- **Onay koruması:** Approval `session_id`/`turn_id`/`call_id`/hedef/param-hash/expiry ile bağlı; bir kez kullanılır; `deny` ve süresi dolmuş durumlar yan etki oluşturmaz.
- **Sesin önceliği:** Emotion inference hiçbir zaman canlı media websocket event loop'unu bekletmez; bounded queue kullanılır, eski emotion window gerekirse düşürülür, ana voice queue korunur.
- **Yalnız doğrulanmış API:** GPT-Live/Realtme session context injection sözleşmesi gerçek provider sürümüyle doğrulanmadan `adaptive` çalışır diye işaretleme; unsupported durumda disable et.
- **Güvenilmeyen dosya yok:** Sahibinin modelini incelenmeden `torch.load`/pickle gibi kod çalıştırabilen loader ile başlatma; model artefact doğrula, hash/manifest ve legal rights aranmadan demo release yapma.
- **Consent:** Emotion `off` varsayılan. `visual_only` yerel tahmin için açık izin, `adaptive` ise OpenAI'ye seçilmiş sonuçları iletmek için ayrı izin ister. Revoke anında sonraki bağlam gönderimini kes, bekleyen işleri temizle.
- **Dürüst iddialar:** Modelin formatı, etiketleri, doğruluğu, CPU süresi, kurulum kolaylığı, OpenAI duygu çıkarımı ve ticari kullanım hakkı henüz bilinmiyor; ölçülmediyse `NOT_MEASURED`, engelliyse `BLOCKED`.
- **Veri minimizasyonu:** API key React, logs, SQLite ve model worker'a girmez; raw audio/feature/emotion score geçmişi default persist edilmez. Normal OpenAI canlı ses aktarımı kullanıcıya açıklanır.
- **Gateway semantik kanalı (WP-02):** Tool önerileri, transcript ve yanıt yaşam döngüsü yalnız Gateway `SemanticRealtimePort` üzerinden gelir; Relay içinde ikinci bir OpenAI WebSocket istemcisi veya OpenAI SDK'sı yazılmaz. Gateway eksikliği upstream PR ile kapatılır; bağımlılık tam commit SHA (veya yayımlanmış sürüm) ile pinlenir, hareketli dal kullanılmaz.
- **Ücretli canlı trafik (WP-02):** Canlı provider oturumu yalnız kullanıcının kendi anahtarı, oturum başına `live_consent` (güncel onay metni sürümü + 15–120 sn süre sınırı) ve açılış başına bütçe ile başlar; otomatik ücretli yeniden deneme yok. CI ve geliştirme mock/fake ile çalışır; ajanlar canlı testi kendiliğinden başlatmaz ve anahtar istemez. Fiyatlar yalnız resmi kaynak + tarih ile gösterilir; tahmin edilemeyen maliyet "hesaplanamıyor" olarak gösterilir.
- **Marka:** Uygulamanın görünen ismi Relay. Kaiwen yalnız bağımlılık adlarında/teknik beyanlarda kullanılır; Renault logosu/verisi yazılı izin olmadan eklenmez.

## Klasör sahipliği ve değişiklik yapma

- `apps/desktop/src/features/emotion`: sadece UI, consent ve coarse events; model inference kodu React'a yazılmaz.
- `apps/desktop/src-tauri/src`: native safe actions, credential vault, sidecar supervisor ve asset integrity.
- `services/relay-runtime/src/relay_runtime/emotion`: windowing, inference port/adapter, normalizer, policy/turn context bridge.
- `services/relay-runtime/src/relay_runtime/{voice,agent,tools}`: mevcut Gateway/Agent public API composition.
- `packages/contracts/schemas`: schema source of truth; TS/Rust/Python tipleri üretilir veya tutarlılığı test edilir.
- `documents`: kararın ürün, mimari, güvenlik, veri formatı, kalite ve dağıtım etkilerini senkron tut.
- Yalnız gerçek ihtiyacı olan modül/abstract class oluştur; tüm klasör ağacını boş placeholder'larla doldurma.

## Her PR / milestone için zorunlu rapor

- Kapsam ve PRD/test ID'leri; değişen public contract ve schema version.
- Lint/typecheck/unit/contract + güvenlik negatif test PASS/FAIL/BLOCKED; sahte PASS yok.
- Model varsa hash, source, license/right evidence, framework/runtime, golden fixture ve packaging sonucu.
- `off`/`visual_only` modunda outbound emotion context **sıfır**, `adaptive` modda izin ve freshness gate'in test kanıtı.
- Voice-only ile emotion-on arasında p50/p95 latency/CPU/RAM farkı, worker crash isolation raporu.
- Windows normal kullanıcı, no-installed-Python/no-Docker/no-CUDA; installer ve uninstall smoke.
- Belirsiz konular ve risk kaydı; gerekirse uygulama özelliği güvenli biçimde kapalı kalır.

## Geliştirme sırası

1. Voice/tool bridge baseline (mevcut M0).
2. Duygu modelinin format/hak/model card/golden fixtures keşfi (M-EM0).
3. CPU inference/parity ve kalite deneyi (M-EM1).
4. Mikrofon bounded fan-out ve worker izolasyonu (M-EM2).
5. UI/consent (M-EM3).
6. Onaylı provider için adaptif bağlam (M-EM4; yalnız uygunsa).
7. Windows installer + regresyon/gerçek pilot (M-EM5).

## Yasak kısayollar

- Model çıktılarını "kesin duygu" veya "kişinin ruh hali" diye adlandırma.
- Sessizlik/gürültüde zorla sınıf üretme; kaynakta olmayan etiket uydurma.
- Her PCM frame'inde React render veya sınırsız emotion queue oluşturma.
- Docker yoksa keyfi host shell fallback çalıştırma.
- Yanlış key, model hash veya bozuk manifest ile yarım çalışan “başarılı” demo raporu verme.
- Sertifikasız `adaptive` bağlam için sessiz provider API varsayma.

Kod/test komutları README "Geliştirici kurulumu" bölümündedir; çalıştırılmayan CI veya smoke testi çalıştırıldı diye raporlanmaz.

## WP-03 ekleri

- **Lisans kısıtlı model:** SER v5 klasörü `.local/` içinde kalır; GitHub'a ve herkese açık yerlere konmaz. (Kurum içi dağıtım kararı için aşağıdaki "Self-contained emotion paketi" bölümüne bakın: model dahil installer yalnız şirket içidir.)
- **Model kodu:** üçüncü taraf model Python kodu yalnız `ser_v5_reviewed.json` hash'leriyle bire bir eşleşiyorsa, ayrı süreçte, API anahtarı olmayan ortamla çalıştırılır. Yeni model/sürüm = yeniden statik inceleme + yeni hash listesi.
- **Duygu UI:** yalnız modelin gerçek sınıfları gösterilir; "tahmin" dili, kalibre edilmemiş skor yüzde olarak gösterilmez; TEST adaptörü her zaman işaretlenir.
- **Ücretli çağrı:** `.env` içinde anahtar bulunsa da ajanlar ücretli OpenAI çağrısı yapmaz; canlı test kullanıcı tarafından uygulama içinden başlatılır.

## WP-04 ekleri

- **Tek yakalama hattı:** mikrofon yalnız bir `startMicrophoneCapture` ile açılır; aynı çerçeveler runtime'da hem Gateway'e hem duygu kuyruğuna gider. İkinci bir `getUserMedia`/capture eklenmez. Cihaz değişiminde sıra numarası/zaman damgası `CaptureClock` ile sürer.
- **Cihaz dürüstlüğü:** gerçek mikrofon/hoparlör oturumu yapılmadıkça `NOT_TESTED` yazılır; sahte `getUserMedia` testi gerçek donanım testi sayılmaz. Çıkış cihazı seçimi desteklenmiyorsa (`setSinkId` yok) arayüz bunu açıkça söyler ve Windows varsayılanına düşer.
- **Duygu kadansı:** çalışma zamanı varsayılanı karar adımı 1 s'dir (`RELAY_EMOTION_HOP_MS`, 500 üreticinin ölçüm ızgarasıdır); ölçülmeden değiştirilmez. Duygu hatası ses hattını etkilemez; ERROR'dan sınırlı otomatik toparlanma vardır.
- **Artifact ve build ayrı raporlanır:** CI'da installer derlenip duman testinden geçmesi ile artifact'ın indirilebilir olması aynı şey değildir; kota yüzünden yükleme düşerse bu görünür biçimde belirtilir.
- **Yerel Türkçe değerlendirme:** ses kayıtları `tests/manual/emotion-tr/` altında kalır ve git'e girmez; etiket yoksa metrik üretilmez (`NOT_TESTED`).

## WP-04.1 ekleri

- **Kayıtlı ≠ etkin:** anahtar için "etkin" yalnız runtime kataloğu doğruladığında gösterilir; host–sidecar aktarım sonucu (`synced|pending_start|failed`) yutulmaz.
- **Katalog tek seferlik değildir:** anahtar/runtime durumu değişince runtime `catalog.snapshot` iter, UI ilgili ekranlara girerken yeniler.
- **Seçici ve yol kuralı:** harici model/Python yolları yalnız OS diyaloğu + Rust doğrulamasıyla; kabuk komutu, serbest argüman veya WebView'den komut çalıştırma yok.
- **İzin otomasyonu yok:** mikrofon/WebView2 izin istemini onaylayan bayraklar (`--use-fake-ui-for-media-stream` vb.) kullanılmaz; gerçek cihaz testi kullanıcıya bırakılır, sentetik öz-test ayrıca etiketlenir.

## Self-contained emotion paketi (kurum içi karar, 2026-11-25)

- **Sıfır yapılandırma:** son kullanıcıdan model klasörü, `python.exe`, yol, ortam değişkeni veya terminal istenmez. Duygu modeli kuruluma dahildir; Relay onu bulur, SHA-256 ile doğrular ve kullanıcı yerel analizi açınca başlatır. Ayarlarda yalnız durum + "Onar / Yeniden dene" görünür; harici model seçimi **yalnız geliştirici modunda** (debug derleme veya `RELAY_DEVELOPER_UI=1`).
- **Worker:** donmuş sidecar kendini `--emotion-worker` ile yeniden başlatır (numpy + onnxruntime paketli); ayrı süreç, izin listeli ortam, hash-gated klasör. Worker için Python kurulumu/venv/`.venv\Scripts\python.exe` yoktur.
- **Model dağıtım politikası (kurum içi):** model ağırlıkları **repoya, CI'a, GitHub artifact/release'e veya herhangi bir herkese açık yere girmez**. Model dahil installer yalnız yerelde, `scripts/windows/stage_emotion_model.py --confirm-internal` ile hazırlanan, git'e girmeyen `resources-staging/` üzerinden ve `pnpm build:installer:internal` ile üretilir; çıktı `installers-internal/` altında kalır ve yalnız şirket içinde dağıtılır. CI yalnız modelsiz installer üretir (smoke betiği modelsiz derlemede modelin olmadığını doğrular). Kamuya açık yeniden dağıtım yetkisi ayrıca doğrulanmadan public release yapılmaz.
- Pakete yalnız `ser_v5_reviewed.json` listesindeki doğrulanmış dosyalar girer (int8 model, VAD, incelenmiş kod/parametre; fp32, örnek WAV ve belgeler hariç).
