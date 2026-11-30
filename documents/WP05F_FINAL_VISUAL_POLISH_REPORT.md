# WP-05F — Son görsel rötuş

**Tarih:** 2026-11-29 · **Branch:** `feat/wp05f-polish` (PR #37'nin branch'i üzerine) · **Karar: READY_FOR_USER_APPROVAL** (görsel onayınız için; merge edilmedi)

Yeni özellik, izin veya mimari değişikliği yok. Brifte sözü edilen ekran görüntüleri mesaja eklenmemişti; mevcut sürümün görüntüleri paketli uygulamadan alınıp onların üzerinden çalışıldı. Sizin gördüğünüz bir ayrıntıyı kaçırmış olabilirim.

## 1. Görsel değişiklikler

| Alan | Değişiklik |
|---|---|
| Marka | Simge koyu/açık zeminli yuvarlak köşeli kare içinde (`BrandTile`); yazı geniş aralıklı “RELAY” yerine sıkı dizilmiş “Relay”. Dar kenar çubuğunda kare tek başına ortalanır. Windows uygulama simgesi (.ico) değişmedi. |
| Durum rozeti | 28 px yükseklik, hafif dolgu ve ince kenar, orta kalınlık; metin büyük harften “Test sağlayıcısı — gerçek model değil”e. Transkript düğmesi 36 px. |
| Transkript | Konuşmacı değişiminde geniş, aynı konuşmacıda dar boşluk; yuvarlak balonlar ve konuşmacı tarafında köşe; ince kaydırma çubuğu; girdi ve “Gönder” aynı yükseklikte, üstü çizgiyle ayrılmış; kısa örnek metin. Panel kayarak açılıp kapanır; dar pencerede sheet de kayar. |
| Sahne altı | Sahneden çizgiyle ayrılan şerit; kamera görünümleri tek segment kontrol; lisans satırı sağda, dar alanda alta iner. |
| Kenar çubuğu altı | Sıra: Ayarlar, ayraç, model + bağlantı tek blok, küçük tema seçici. Ayrı “Bağlı” satırı kalktı; dar çubukta durum noktası model simgesinin köşesinde. |
| Ayarlar | Üstte segment kontrol; görünen bölüm seçili görünür; küçük pencerede yatay kayar. Tema kutularında radyo daireleri gizlendi (klavye ve ekran okuyucu için duruyor). |
| Mikrofon alanı | Etiket, liste ve açıklama tek alan; kendi ok simgesi; “Windows varsayılanı — cihaz adı” (ad bilinirse); izin ve cihaz notları ayrı bölümde. Davranış aynı. |
| Splash | Büyük simge karesi, “Relay”, “Sesli asistan”, ince ilerleme çizgisi; süre aynı (700 ms). |
| Mikro hareket | Düğme basma ölçeği, yumuşak hover/odak, sekme geçişi; “hareketi azalt” ayarında kapalı. |
| İzin anahtarları | Duygu izinleri onay kutusu yerine anahtar görünümünde (aynı öğe, aynı davranış). |
| Metin | Test sağlayıcısının yanıtı Türkçe; tanılama satırı Türkçe (“Çalışma ortamı: çalışıyor · Bağlantı: açık”); mikrofon durumunda atlanan parça yoksa sayı gösterilmez; “öz testi”. |

## 2. Önce / sonra

Depodaki görüntüler araç modeli **olmadan** alındı (model lisansı doğrulanmadığı için görüntüleri repoya girmez). Araçlı görüntüler yalnız bu bilgisayarda: `.local/wp05f/before` ve `.local/wp05f/after`.

| Görünüm | Önce | Sonra |
|---|---|---|
| Splash | ![](wp05f/00-splash-once.png) | ![](wp05f/00-splash-sonra.png) |
| İzin penceresi | ![](wp05f/01-emotion-question-dark-once.png) | ![](wp05f/01-emotion-question-dark-sonra.png) |
| Garaj | ![](wp05f/02-garage-idle-dark-once.png) | ![](wp05f/02-garage-idle-dark-sonra.png) |
| Uzun transkript, açık oturum | ![](wp05f/05-long-transcript-dark-once.png) | ![](wp05f/05-long-transcript-dark-sonra.png) |
| Dar kenar çubuğu | ![](wp05f/08-sidebar-collapsed-dark-once.png) | ![](wp05f/08-sidebar-collapsed-dark-sonra.png) |
| Ayarlar | ![](wp05f/10-settings-top-dark-once.png) | ![](wp05f/10-settings-top-dark-sonra.png) |
| Ses ayarları (açık tema) | ![](wp05f/11-settings-1-audio-light-once.png) | ![](wp05f/11-settings-1-audio-light-sonra.png) |
| Dar pencere, transkript sheet'i | ![](wp05f/15-narrow-700-transcript-dark-once.png) | ![](wp05f/15-narrow-700-transcript-dark-sonra.png) |

## 3. Dokunulan bileşenler

`packages/ui`: `brand`, `badge`, `button`, `sidebar`, `sheet`, `tabs`, `theme-toggle`, `app-shell`, `views`, `lists` · `packages/vehicle`: `VehicleViewer` (yalnız şerit sınıfları) · `apps/desktop`: `styles.css`, `Splash`, `Onboarding`, `Settings`, `AudioDevices`, `devices.ts` (varsayılan cihaz adı), `useVoiceSession` (yalnız durum metni), `tr.ts` · `scripts/windows/ui_polish.py` (yeni).

## 4. Test sonuçları

| Kontrol | Sonuç |
|---|---|
| lint, tip denetimi | temiz |
| Masaüstü / araç paketi / ui / web testleri | 165 / 33 / 13 / 4 geçti |
| Python | 323 geçti, 12 atlandı (yerel model ve paketli sidecar gerektirenler bu koşuda kapalı; bu turda Python'da tek bir yanıt metni değişti) |
| Paketli: duygu (model var / yok), ses hattı (sentetik), gezinti, onay kartı yerleşimi | geçti |
| Paketli: sesli araç / kabul / kontrol | 51/51, 49/49, 57/57 |
| Paketli: araç sahnesi | ilk koşuda 31/32 (“küçültülen pencere çizmiyor”: pencere o anda küçülmedi, görünür kaldı), tekrar koşuda 32/32 |
| Görsel tarama (`ui_polish.py`, 40 görüntü) | yatay kaydırma yok, pencere dışına taşan öğe yok, tek renk dışı doygun renk yok, düşük kontrast yok, CSP ihlali yok, onay düğmeleri erişilebilir |
| Kapsanan durumlar | 1440×900, 1100×700, 960×640, 700×600; transkript açık/kapalı; kenar çubuğu açık/dar; açık ve koyu tema; ses oturumu açık; duygu yükleniyor/hazır; onay; 3D sahne ve kontrol paneli |
| GitHub CI/Security | çalışmıyor (ödeme/harcama limiti) |
| Gerçek sağlayıcı, gerçek mikrofon | `NOT_TESTED`; ücretli çağrı yapılmadı |

### Derleme

| Çıktı | Değer |
|---|---|
| Normal kimlikli uygulama (ajan çalıştırmadı) | `apps\desktop\src-tauri	argeteleaseelay-desktop.exe` |
| Şirket içi installer (model dahil; dışarı verilmez) | `installers-internal\Relay_0.1.0-wp05f_x64-setup-INTERNAL-with-emotion-model.exe`, 94.831.392 bayt |
| Installer SHA-256 | `6f42359f1e7f8b612b4bdd152e925df7207ed31c02023084b5a42a93a245be02` |

Installer kurulup denenmedi. Testler aynı kaynaktan derlenen test kimlikli kopyada çalıştırıldı.

## 5. Bilinen küçük eksikler

- Windows uygulama simgesi (.ico) ve installer görselleri değiştirilmedi; yeni simge karesi yalnız uygulama içinde.
- Ses listeleri Windows'un kendi açılır listesini kullanır; yalnız kapalı hali yeniden çizildi.
- Panel kapanış animasyonu yalnız yan panel ve sheet'tedir; sürükleyerek yeniden boyutlandırma değişmedi.
- Transkript kaydırılırken en üstteki satır başlığın altında yarım görünebilir (olağan kaydırma).
- Araç lisans satırı küçük punto; uzun olduğu için dar alanda ikinci satıra iner.
- Dar pencerede mikrofon durumu ve ses tonu göstergesi iki satıra ayrılır.
- Animasyonların akıcılığı ekran görüntüsünden doğrulanamaz; gözle bakmanız gerekir.

## 6. Duygu testi

Duygu uyarlaması (WP-05D.5) hâlâ **kullanıcı tarafından doğrulanmadı**: gerçek GPT-Live/Realtime ve gerçek mikrofonla denenmedi. Bu turda duygu davranışına dokunulmadı. OpenAI kullanım politikasındaki iş/eğitim ortamı uyarısı geçerlidir.
