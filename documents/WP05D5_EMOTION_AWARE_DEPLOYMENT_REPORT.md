# WP-05D.5 — Duyguya duyarlı ses ve kendine yeten dağıtım

**Tarih:** 2026-11-28 · **Branch:** `feat/wp05d5-emotion` (PR #36'nın branch'i üzerine) · **Karar: PARTIAL_COMPLETE**

## 0. Önce bilinmesi gerekenler

1. **Gerçek zincir doğrulanmadı.** “Gerçek mikrofon → SER → bağlam → GPT-Live → uyarlanmış sesli yanıt” gerçek sağlayıcıda denenmedi. Stub sınıflandırıcı ve sahte Live/Realtime sunucularıyla doğrulandı. Ücretli çağrı yapılmadı.
2. **Politika riski:** OpenAI kullanım politikası (yürürlük 2026-11-20) tıbbi veya güvenlik gerekçesi dışında **iş ve eğitim ortamlarında duygu çıkarımını yasaklıyor**. Renault gösterimi bir iş ortamıdır. Çıkarım yerel modelde yapılsa da sonuca göre OpenAI'ye talimat gönderiliyor. Gösterimde `adaptive` açılmadan önce hukuk/uyum görüşü alın. Bu uyarı izin ekranında da yazıyor.
3. **Model lisansı:** SER v5 şartları yalnız entegrasyon/ölçüm kullanımına izin veriyor. Model repoya, CI'a, imaja veya herkese açık yere konmadı. Model içeren installer yalnız şirket içidir.
4. **Web:** web sesli asistan arka ucu (tarayıcı mikrofonu, Gateway, Agent) **yapılmadı**. Docker imajları **derlenmedi** (aşağıda).

## 1. SER modelinin durumu

Model değiştirilmedi, eğitilmedi.

| Özellik | Değer |
|---|---|
| Dosyalar | `model_emb_int8.onnx` (92,7 MB), `silero_vad.onnx` (2,3 MB), incelenmiş Python/parametre dosyaları |
| Giriş | 16 kHz mono PCM16, 3 sn pencere; çalışma kadansı 1 sn |
| Sınıflar | angry, disgust, fear, happy, neutral, sad, surprise |
| Skor | softmax, **kalibre değil**; 0,30 altı belirsiz |
| Çalışma | ayrı süreç (`relay-runtime --emotion-worker`), SHA-256 doğrulamalı klasör, API anahtarı olmayan ortam |
| Türkçe doğruluğu | `NOT_MEASURED` |

## 2. Sonuç sözleşmesi (masaüstü ve web aynı)

`emotion`, `validity`, `model_score`, `energy`, `timestamp_ms`, `session_id`, `valid_for_ms` (8000), `model_status`. Belirsiz, sessiz veya düşük güvenli her durumda `emotion = neutral` ve `validity` nedenini söyler. Eski oturumun veya turun sonucu atılır; oturum bitince arayüzden silinir.

## 3. Konuşma tarzı uyarlaması

- Kurallar: `09_EMOTION_ENGINE.md` §8 (2 uyumlu tahmin, skor ≥ 0,45, 8 sn geçerlilik, ≥ 15 sn aralık, oturumda ≤ 8, asistan konuşurken gönderilmez).
- Gönderilen: yalnız sabit Türkçe tarz notu. Ses, skor, etiket gitmez. Notta “sözler önceliklidir, duygudan söz etme, araç/onay davranışını değiştirme” yazılı.
- Sağlayıcı yolu: kaiwen-gateway **taslak PR #84** (`ConversationGuidancePort`, commit `52d8f5de`, merge edilmedi). Realtime `session.update`; GPT-Live `session.instructions.append`.
- Sınır: GPT-Live belgeye göre eklenen talimat süren konuşmayı kesebilir; eklenen metin silinemez, yalnız “standarta dön” notu eklenir.
- Ses perdesi/prozodi denetimi yoktur ve iddia edilmez; hız, enerji ve ifade yalnız talimatla istenir. **Modelin buna uyup uymadığı `NOT_VERIFIED`.**
- Eşikler tasarım değeridir, gerçek kullanıcıyla ölçülmedi.

## 4. Masaüstü (EXE) paketleme ve arayüz

- İzinler iki ayrı anahtar: yerel analiz, OpenAI'ye tarz notu. İkisi de kapalı gelir, **bir kez sorulur**, hatırlanır, Ayarlar'dan değişir (`emotion-consent-v2`).
- Hatırlanan izinle model açılışta kendiliğinden yüklenir; klasör veya Python sorulmaz.
- Kart durumları: hazır, yükleniyor, analiz ediliyor, nötr/tahmin, düşük güven, konuşma yok, kullanılamıyor + **Yeniden dene**. Gösterge yalnız bilgidir; görev, izin veya araç tetiklemez.
- Model yüklenemezse ses ve araç kontrolü etkilenmez.

### Derleme ve doğrulama

| Çıktı | Değer |
|---|---|
| Normal kimlikli uygulama (ajan çalıştırmadı) | `apps\desktop\src-tauri	arget\d5eleaseelay-desktop.exe` (yanında `relay-runtime\` ve `models\`) |
| Şirket içi installer | `installers-internal\Relay_0.1.0-wp05d5_x64-setup-INTERNAL-with-emotion-model.exe`, 94.740.905 bayt (≈ 90 MiB) |
| Installer SHA-256 | `6bfd3cf5ee870f2016185ae94a5acf9d52d323297210009cd0cd980d604ec575` |
| Installer içeriği | NSIS dosya listesinde `model_emb_int8.onnx`, `silero_vad.onnx`, `onnxruntime.dll`, numpy, `relay-runtime.exe` var; 354 MB fp32 model yok |
| Python gereksinimi | yok (işçi donmuş sidecar'ın kendisi) |

Installer **kurulup denenmedi** (bu makinede kullanıcı verisine dokunacak kurulum testi çalıştırılmadı). İçerik, derlemenin ürettiği NSIS dosya listesinden doğrulandı; paketli davranış aynı bileşenlerden kurulan test kimlikli kopyada doğrulandı. Donmuş sidecar model yüklemesini Python bulmadan kendi alt süreciyle yapar; Python kurulu olmayan temiz bir makinede `NOT_TESTED`.

Paketli test uygulamasında (`scripts/windows/ui_emotion.py`): izinler bir kez soruldu, model kendiliğinden ≈ 0,6 sn'de hazır oldu (sıcak disk), yerel bir konuşma kaydıyla gerçek modelden tahminler göründü (Nötr, Sinirli, Tiksinti, düşük güven, konuşma yok), yüzde gösterilmedi, oturum sonunda sonuç silindi, ikinci açılışta sorulmadı, CSP ihlali yok. Model klasörü olmayan kopyada “kullanılamıyor” + “Yeniden dene” göründü ve sesli oturum çalıştı. Kayıt mikrofon yerine verildi; **gerçek mikrofon testi değildir**.

## 5. Web / Docker

| Parça | Durum |
|---|---|
| Duygu servisi (tek paylaşılan model, oturum başına buffer, oturum başına en çok 1 bekleyen pencere, jeton, izin, Origin listesi, boyut/hız/boşta kalma sınırları, yükleme yeniden denemesi, `/healthz`) | Yapıldı; 12 test + Windows'ta gerçek modelle ölçüm |
| `deploy/web/` (Dockerfile'lar, Caddy TLS ters vekil, compose, CPU/RAM sınırları, salt okunur model bağlama) | Yazıldı; **`NOT_TESTED`** |
| Statik web (3D araç) | Mevcut; compose'a eklendi |
| Tarayıcı mikrofonu arayüzü, web Gateway/Agent arka ucu, kullanıcı başına sağlayıcı oturumu | **Yapılmadı** |

Docker denenemedi: Docker Desktop açılışta `...\AppData\Local\Docker\run\dockerInference` soket dosyasını silemeyip çöküyor (bu depodan bağımsız, makineye ait). Dosyaya dokunmadım. Bilgisayarı yeniden başlatmak genellikle yeterlidir.

### Ölçüm (Windows'ta yerel Python, i5-12450H, 12 mantıksal çekirdek, int8, gerçek model; konteynerde değil)

30 sn, modelin kendi örnek konuşmaları, 1 sn kadans:

| İşçi | Eşzamanlı oturum | Sonuç / beklenen | Gecikme p50 / p95 | CPU (çekirdek) | RSS tepe |
|---|---|---|---|---|---|
| 1 | 1 | 28 / 28 | 305 / 324 ms | 0,27 | 232 MB |
| 1 | 4 | 96 / 112 | 1210 / 1324 ms | 0,86 | 240 MB |
| 1 | 8 | 98 / 224 | 2413 / 2505 ms | 0,91 | 246 MB |
| 2 | 8 | 178 / 224 | 1311 / 1439 ms | 1,94 | 279 MB |
| 2 | 12 | 172 / 336 | 2066 / 2194 ms | 1,92 | 270 MB |

Başka oturuma ait sonuç: 0. Yükleme ≈ 2 sn, boşta 191 MB. Aşırı yükte pencereler düşer, kuyruk büyümez.

**VPS tahmini (ölçüm değil, çıkarım):** bir konuşan oturum ≈ 0,3 çekirdek; zamanında sonuç için çekirdek başına ≈ 3 oturum, işçi sayısı = çekirdek. 4 sanal çekirdek / 2 GB RAM ≈ 10 eşzamanlı konuşan oturum. VPS çekirdekleri farklı olabilir; satın almadan önce hedef makinede `scripts/web/emotion_load.py` ile ölçün. VPS alınmadı, dağıtım yapılmadı.

## 6. Ses hattına etkisi (masaüstü, sahte sağlayıcı, gerçek model, 1000 kare)

| | Sağlayıcıya ulaşma gecikmesi p50 / p95 / maks | Düşen kare |
|---|---|---|
| Duygu kapalı | 1,16 / 2,24 / 7,33 ms | 0 |
| Duygu açık | 1,19 / 2,71 / 12,63 ms | 0 |

İşçi: çıkarım p50 294 / p95 328 ms (1 sn bütçe), bellek 182–220 MiB, art arda çalıştırmada bir çekirdeğin %91'i (1 sn kadansta ≈ %30 beklenir). Gerçek mikrofonla ve gerçek sağlayıcıyla CPU/gecikme: `NOT_TESTED`.

## 7. Testler

| Takım | Sonuç |
|---|---|
| Python (gerçek model ve paketli sidecar ile) | 334 geçti, 1 atlandı (POSIX yolu) |
| Masaüstü arayüz / araç paketi / ui / web | 165 / 33 / 13 / 4 geçti |
| lint, tip denetimi (ruff, pyright, eslint, tsc) | temiz |
| Paketli: duygu, ses hattı (sentetik), gezinti | geçti |
| Paketli: sesli araç / araç / kabul / kontrol | 51/51, 32/32, 49/49, 57/57 geçti (betikler yeni “bir kez sor” penceresini kapatacak biçimde güncellendi) |
| kaiwen-gateway (PR #84) | 1241 geçti, 24 canlı test atlandı; ruff ve mypy temiz |
| Docker imajı / compose | `NOT_TESTED` |
| GitHub CI/Security | çalışmıyor (ödeme/harcama limiti) |

İstenen durumların karşılığı: yanlış pozitif, düşük güven, sessizlik, çelişen ve hızlı değişen tahminler, asistan konuşurken gönderim, izin geri alma, reddedilen not (`test_tone.py`, `test_tone_providers.py`); eşzamanlı oturum, yalıtım, sınırlar, yükleme hatası ve yeniden deneme, bağlantı kapanınca temizlik (`test_emotion_web_service.py`). Konteyner başlatma/yeniden başlatma denenmedi. Asistanın kesilmesi yalnız kural düzeyinde sınandı.

Gerçek mikrofon testi: **yapılmadı** (`NOT_TESTED`).

## 8. Güvenlik ve gizlilik

- Ham ses, skor, etiket geçmişi diske yazılmaz; tanılama yalnız `style_notes_sent/cleared` sayısını tutar.
- `off` ve `visual_only` modunda sağlayıcıya tarz notu sıfır (test).
- API anahtarı frontend'e, işçiye ve web servisine girmez; web yığınında anahtar yoktur.
- CSP (masaüstü) değişmedi. Web için Caddy'de `unsafe-inline/eval` içermeyen ayrı CSP yazıldı; tarayıcıda denenmedi.
- Web servisinin tek paylaşılan jetonu vardır: **kullanıcı kimliği/yetkilendirme değildir**. Gerçek dağıtımdan önce kullanıcı başına kimlik gerekir.

## 9. Açık konular

- Gerçek GPT-Live/Realtime ile tarz notunun etkisi ve süren konuşmayı kesip kesmediği.
- OpenAI politika sorusu ve model dağıtım hakkı.
- Docker imajlarının derlenip çalıştırılması; web sesli asistan arka ucu.
- Eşiklerin ve Türkçe doğruluğunun gerçek kullanıcıyla ölçülmesi.
- GitHub CI/Security ödeme/harcama limiti yüzünden başlamıyor; hiçbir PR merge edilmedi.
- GPT-Live ses sürekliliği düzeltmesi (R2) için kullanıcı görsel onayı: günlükte 18:42 UTC oturumunda `vehicle.control` iki kez başarılı, kullanıcı transkripti 12, asistan 34. Bu günlük kanıtıdır, sizin gözlem onayınız değildir.

## 10. Kısa gerçek test (isterseniz, ücretlidir)

Kulaklıkla, `gpt-live-1`, 120 sn. İzin penceresinde iki anahtarı da açın. Kartta “Hazır” görün.

1. 10 sn normal konuşun.
2. 15 sn belirgin üzgün tonda bir şey anlatın. Kartta tahmin ve altında “Konuşma tarzı notu (deneysel)” görünmeli.
3. Yanıtın tonu değişti mi, süren cümle kesildi mi, duygunuz adlandırıldı mı: not edin.
4. “Sürücü kapısını aç” deyin: araç kontrolü aynı çalışmalı.
5. Ayarlar'dan paylaşımı kapatın.

Oturumdan sonra `diagnostics.log` içindeki `session.summary` satırında `style_notes_sent` değeri kaç notun gittiğini gösterir.
