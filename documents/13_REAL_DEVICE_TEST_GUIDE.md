# 13 — Gerçek cihaz test rehberi (mikrofon, hoparlör, canlı görüşme, yerel duygu)

**Relay / 2026-11-24 / WP-04 kapanışı.** Bu rehber, testleri **sizin** başlatmanız içindir. Otomasyon gerçek mikrofon iznini vermez, ücretli OpenAI çağrısı yapmaz. Bu testlerin sonuçları şu an `NOT_TESTED` / `NOT_VERIFIED`'dir.

> Duygu bölümü yalnız iş/eğitim dışı kontrollü testte ve `emotion-lab` derlemesinde geçerlidir; dağıtılan sürümlerde duygu analizi yoktur.

## 0. Hazırlık (1 dk)
1. Kulaklık takın (hoparlör sesi mikrofona geri dönüp konuşmayı keser).
2. Relay'i açın (Başlat menüsü → Relay). İlk açılışta tanıtımı geçin.
3. Windows: **Ayarlar → Gizlilik → Mikrofon** açık olsun.

## 1. Mikrofon testi (ücretsiz)
Önce (isteğe bağlı) **Ses hattı kendi kendine testi (mikrofonsuz)**: Ayarlar → Ses cihazları → alttaki açılır bölüm. Sentetik ton aynı yakalama hattından geçer; seviye çubuğu hareket edip çerçeve sayısı artıyorsa uygulama tarafı çalışıyordur, sorun mikrofonda/izindedir.

1. **Ayarlar → Ses cihazları**.
2. Mikrofonu listeden seçin (boş = Windows varsayılanı).
3. **Mikrofonu test et (5 sn)** → Windows/WebView2 izin istemi çıkar → **İzin ver** (siz onaylarsınız).
4. 5 sn konuşun. Beklenen: seviye çubuğu hareket eder, alttaki satır "Ses sinyali alındı (cihaz adı)". Sessiz kalırsanız "sinyal yok" yazar.
5. Cihaz adları artık görünür; listeden başka mikrofon seçip tekrar deneyin.
6. İzin istemini reddederseniz "Mikrofon izni reddedildi" görünür (uygulama çökmez). Düzeltmek için Windows Gizlilik ayarı.

**Başarısızlık:** "Mikrofon bulunamadı/başka uygulama kullanıyor" → Teams/Zoom vb. kapatın; seçili cihaz yoksa listeden yenisini seçin.

## 2. Hoparlör testi
1. **Ses cihazları → Hoparlör** listesi aktifse kulaklığı seçin. Pasifse "çıkış seçmeyi desteklemiyor" yazar ve ses Windows varsayılan çıkışından çalar (Windows ses ayarlarından kulaklığı varsayılan yapın).
2. Ücretsiz çıkış denemesi: model seçiminde **test (sahte) sağlayıcıyı** seçip canlı oturumda yazı kutusundan bir mesaj gönderin; sahte sağlayıcı kısa bir **ton** (220 Hz, konuşma değil) çalar; kulaklıktan duyduğunuzda çıkış çalışıyor demektir. (Seçenekte yoksa bu adımı atlayın ve yalnız canlı testte duyun.)

## 3. Ücretsiz uçtan uca ses testi (sahte sağlayıcı)
1. Model ekranında **sahte/test sağlayıcı** → Canlı oturum → **Oturumu başlat**.
2. **Mikrofonu aç**. Beklenen: altta "Mikrofon: sinyal alınıyor · 0 düşen çerçeve".
3. Mikrofonu fişten çekin (veya cihazı devre dışı bırakın): "Mikrofon bağlantısı koptu" görünür, mikrofon kapanır.
4. **Oturumu bitir**.

## 4. Canlı OpenAI görüşmesi (ÜCRETLİ; yalnız siz başlatırsınız)
Bakiye ~1,50 USD için kısa tutun. Maliyet tahmini gerçek fatura üst sınırı **değildir**.
1. Ayarlar'da API anahtarının tanımlı olduğunu görün (anahtar gösterilmez; `.env` kullanılmaz, Windows Kimlik Bilgisi Yöneticisi).
2. Model: `gpt-realtime` (görev ekleme doğrulandı) veya `gpt-live-1.1` (görevler arka plana devredilir; WP-04.4 canlı testi). Kısa süre seçin (60 sn).
3. Canlı test kartı: süre **15 sn**, maliyet onay kutusu → **Canlı testi başlat**.
4. **Mikrofonu aç** → kısa bir şey söyleyin ("Merhaba, nasılsın?"). Asistan sesini kulaklıktan duyun.
5. Asistan konuşurken araya girin: eski yanıt susmalı.
6. Sonraki ayrı test: "Yapılacaklara yarın Renault sunumunu ekle" → izin kartı → **Yalnız bu kez izin ver** → asistan sesli onaylar. Reddet derseniz görev eklenmez.
7. Süre dolunca otomatik kapanır; **Oturumu bitir** ile erken bitirebilirsiniz. Mikrofon serbest kalır.
8. OpenAI kullanım panelinden gerçek tüketimi kontrol edin. Sonucu issue #1/#3'e yazın (anahtar, ses, transkript eklemeyin).

## 5. Gerçek mikrofonla Emotion Engine (ücretsiz)
**Kurum içi installer'da (model dahil) hiçbir yapılandırma yoktur:** Relay'i kurun, açın, Ayarlar → "Gizlilik ve Duygu Analizi" → "Yalnız göster (yerel)". "Duygu analizi" kartı `Hazır` ve "Model: kuruluma dahil" göstermelidir; olmazsa kartta **Onar / Yeniden dene** vardır. Klasör, Python veya ortam değişkeni gerekmez; aşağıdaki geliştirici adımları yalnız modelsiz derleme veya geliştirme içindir.

### Geliştirici (modelsiz derleme / geliştirme)
Model installer'da **yok** ve GitHub'a/pakete **konmaz**. Yerel klasörünüzü kullanırsınız; her dosya gömülü SHA-256 listesiyle doğrulanır (uyuşmazsa "model dosyası doğrulanamadı" görürsünüz).

**En kolay yol (WP-04.1):** Ayarlar → **Yerel duygu modeli** → *Klasör seç…* ile `...\\.local\\models\\emotion\\ser_v5_runtime` klasörünü, *python.exe seç…* ile `...\\services\\relay-runtime\\.venv\\Scripts\\python.exe` dosyasını seçin → **Kaydet ve uygula**. Çalışma ortamı yeniden başlar; ayar kalıcıdır. Sonra "Gizlilik ve Duygu Analizi" → "Yalnız göster (yerel)". Durum satırı "ready" olmalı; olmazsa nedeni yazar (ör. model dosyası doğrulanamadı, Python'da paket yok). Aşağıdaki ortam değişkenleri yalnız alternatiftir.

**Alternatif — ortam değişkenleriyle** (PowerShell; aynı oturumda başlatın):
```powershell
$repo = "C:\Users\kaiwe\OneDrive\Desktop\relay"
$env:RELAY_EMOTION_MODEL_DIR = "$repo\.local\models\emotion\ser_v5_runtime"
$env:RELAY_EMOTION_PYTHON    = "$repo\services\relay-runtime\.venv\Scripts\python.exe"
& "$env:LOCALAPPDATA\Relay\relay-desktop.exe"
```
(`.venv` yoksa bir kez: `cd services\relay-runtime; uv sync`.) Kalıcı yapmak için `setx` kullanıp oturumu kapatıp açın; tavsiye edilen yol yukarıdaki geçici başlatmadır.

**Geliştirme modu:** aynı iki değişkeni (yalnız `RELAY_EMOTION_MODEL_DIR` yeterli) ayarlayıp `pnpm tauri dev`.

Adımlar:
1. **Ayarlar → Gizlilik ve Duygu Analizi → Yalnız göster (yerel)**. Durum "Model yükleniyor…" → birkaç saniye sonra "Ses örneği bekleniyor".
2. Duygu analizi yalnız canlı oturum **sürerken** mikrofondan beslenir: sahte sağlayıcıyla (ücretsiz) oturum başlatıp mikrofonu açın.
3. ~3–4 sn konuşun. "Tahmini ses tonu: …" etiketi görünür (yüzde yok; tahmin notu). Susunca "Konuşma algılanmadı".
4. Türkçe doğruluk **bilinmiyor**; etiketleri kesin duygu olarak yorumlamayın.
5. "Ham ses" kutusunu açıp kapatarak sonucu karşılaştırabilirsiniz (hangisinin daha iyi olduğu ölçülmedi).
6. Duygu analizini kapatınca (Kapalı) model süreci kapanır; kapalıyken model hiç yüklenmez.

**Hata durumları:** "bu paket duygu modeli çalışma ortamını içermiyor" → `RELAY_EMOTION_PYTHON` ayarlanmamış; "…Python bulunamadı" → yol yanlış; "model dosyası doğrulanamadı" → klasör değişmiş/farklı sürüm. Hiçbirinde sesli görüşme etkilenmez.

**Güvenlik:** model klasörü ve Python yolu yalnız sizin makinenizdeki yerel yapılandırmadır; çalışan worker'a API anahtarı verilmez; model ağırlıkları hiçbir yere yüklenmez.

## 6. Yerel Türkçe değerlendirme (isteğe bağlı)
`tests/manual/emotion-tr/README.md`.

## 7. "Analiz kullanılamıyor" görürseniz (WP-04.2)
Duygu göstergesi nedeni yazar. En sık neden: **model klasörü seçilmedi** → göstergedeki **Yerel duygu modeli ayarlarını aç** düğmesi (veya Ayarlar > Yerel duygu modeli) → klasör ve `python.exe` seçin → *Kaydet ve uygula*. Seçim kalıcıdır; son "Yalnız göster" tercihiniz çalışma ortamı yeniden başlayınca otomatik uygulanır. Durum satırı `ready` olmalıdır. Not: duygu gözlemi yalnız canlı oturum **sürerken** ve mikrofon açıkken üretilir.
