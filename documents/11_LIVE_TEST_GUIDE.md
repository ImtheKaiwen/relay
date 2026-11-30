# 11 — Canlı OpenAI testi: kısa kullanıcı rehberi

**Relay / 2026-11-24 / WP-02, WP-04 güncellemesi.** Bu rehber, Relay'i gerçek OpenAI modeliyle ilk kez **kendinizin** denemesi içindir. Geliştirme ve CI bu adımları hiçbir zaman otomatik çalıştırmaz.

> Güncel durum (0.1.0-rc.1): GPT-Realtime ve GPT-Live ile sesli araç kontrolü kullanıcı tarafından doğrulandı. Diğer yollar için [CURRENT_STATE](CURRENT_STATE.md).

> Cihaz (mikrofon/hoparlör) ve yerel duygu testlerini adım adım anlatan güncel rehber: [13 — Real Device Test Guide](13_REAL_DEVICE_TEST_GUIDE.md).

## 1. Başlamadan

- **Hangi model:** `gpt-realtime` sesli görev eklemede kullanıcı tarafından doğrulandı. GPT-Live görevleri Responses delegation ile yapar (WP-04.4); yalnız mock doğrulandı, gerçek oturumda henüz **NOT_VERIFIED**.
- Kulaklık takın. Hoparlörden gelen asistan sesi mikrofona geri dönüp konuşmayı kendi kendine kesebilir; tarayıcı yankı engelleme her donanımda bunu önleyemez.
- OpenAI hesabınızda kullanım limiti (usage limit) tanımlayın. Relay'in süre sınırı yaklaşık bir korumadır, faturalandırma garantisi değildir.
- Bakiyeniz düşükse (ör. ~1,50 USD) ilk testte **15 sn** seçin. Tahmini maliyet gerçek faturalandırma üst sınırı **değildir**; `gpt-realtime` için dakika başı tahmin gösterilemez (OpenAI ses-token oranını belgelemiyor).

## 2. Adımlar

1. Relay'i açın: **Başlat menüsü → Relay**. Geliştirme modunda `pnpm tauri dev` da kullanılabilir.
2. **API anahtarı** ekranında anahtarınızı girip kaydedin.
   - Anahtar Windows Kimlik Bilgisi Yöneticisi'nde saklanır.
   - Arayüze, loglara, SQLite'a veya diske düz metin olarak yazılmaz.
3. **Model ve maliyet** ekranında bir model seçin:

   | Model | Ses | Görev ekleme (araç) | Fiyat |
   |---|---|---|---|
   | `gpt-realtime` | var | var | 1M ses token başına: giriş $32, çıkış $64 (resmi sayfa, 2026-11-23) |
   | `gpt-live-1` / `gpt-live-1.1` | var | delegation (canlıda doğrulanmadı) | aktif oturum $0.05/dk + `gpt-6-luna` token ($0.10 girdi / $0.50 çıktı, 1M) |

   - `gpt-realtime` için dakika başına tahmin gösterilmez, çünkü OpenAI dakika başına ses token oranını belgelemiyor.
   - OpenAI `gpt-realtime`'ı "Deprecated" olarak işaretliyor.
4. **Canlı oturum** ekranındaki "Canlı test (ücretli)" kartında:
   - Süre sınırını seçin (15 / 30 / 60 / 90 / 120 sn; varsayılan 30 — ilk test için 15–30 sn önerilir).
   - Tahmini maliyeti ve 0,20 USD uyarı eşiğini okuyun.
   - "Bu testin ücretli olduğunu … anladım" kutusunu işaretleyin.
   - **Canlı testi başlat**'a basın.
5. **Cihazları seçin ve test edin:** **Ayarlar → Ses cihazları** bölümünde
   - mikrofonu seçin (boşsa Windows varsayılanı),
   - hoparlörü seçin (bu çalışma ortamı çıkış seçmeyi desteklemiyorsa liste pasif görünür ve ses Windows varsayılan çıkışından çalar),
   - **Mikrofonu test et (5 sn)** düğmesine basın ve konuşun; seviye çubuğu hareket etmeli, sonuç "Ses sinyali alındı" olmalı. İlk kez Windows/WebView2 mikrofon izni soracaktır; siz onaylarsınız.
   - Duygu modeli açacaksanız "Ham ses" kutusunu düşünün: gürültü bastırma/otomatik kazanç tarayıcıda sinyali değiştirir; hangisinin model için daha iyi olduğu **henüz ölçülmedi**.
6. Canlı oturum ekranında **Mikrofonu aç**'a basın. Altında "Mikrofon: sinyal alınıyor · N düşen çerçeve" satırı çıkmalı. Mikrofon çıkarılırsa ekranda "Mikrofon bağlantısı koptu" görünür ve cihaz serbest bırakılır.
7. `gpt-realtime` ile önce kısa bir konuşma yapın (ör. "Merhaba, bugün hava nasıl olur?"). Sonraki testte şunu söyleyin: *"Yapılacaklar listeme yarın Renault sunumunu ekle."* Beklenen akış:
6. `gpt-realtime` ile şunu söyleyin: *"Yapılacaklar listeme yarın Renault sunumunu ekle."* Beklenen akış:
   1. İzin kartı açılır.
   2. **Yalnız bu kez izin ver** derseniz görev eklenir ve asistan sesli onay verir.
   3. **Reddet** derseniz hiçbir değişiklik yapılmaz.
8. Asistan konuşurken araya girerseniz eski yanıt susar ve yeni tur başlar; bekleyen izin kartı geçersiz olur.
9. Süre dolunca bağlantı otomatik kapanır. Erken bitirmek için **Oturumu bitir**'e basın; mikrofon serbest bırakılır.

## 3. Güvenlik sınırları (kod tarafından zorlanır)

- Onay olmadan canlı oturum başlamaz.
  - Onay metni sürümü: `live-cost-v1`.
  - Süre sınırı en az 15, en fazla 120 sn.
- Uygulama her açılışta en fazla 3 canlı oturuma izin verir. Başarısız denemeler de hak tüketir.
  - Kopan bağlantı otomatik yeniden kurulmaz.
  - Yeni hak için uygulamayı yeniden başlatın.
- Model bir araç önerdiğinde bu yalnızca bir öneridir.
  - Kaiwen Agent doğrulama ve izin zincirinden geçmeden hiçbir şey yazılmaz.
  - Söz kesildiğinde bekleyen izin geçersiz olur.
- Duygu analizi kapalıdır ve OpenAI'ye duygu bilgisi gönderilmez.
- Canlı modu tamamen kapatmak için `RELAY_DISABLE_LIVE=1` ortam değişkenini kullanın.

## 4. Test sonrası

- OpenAI kullanım panelinden gerçek tüketimi kontrol edin.
- Sonucu (başarılı/başarısız, model, süre, gözlenen hata kodu) Relay issue #1'e yazın.
- Anahtarı, ses kaydını veya transcript'i issue'ya eklemeyin.
- Anahtarı silmek için: **Ayarlar → Anahtarı sil**.

## 5. Duygu analizi (yerel, isteğe bağlı)

- Duygu analizi varsayılan **kapalıdır**. Açılırsa yalnız Relay ekranında "Tahmini ses tonu" görünür; OpenAI'ye hiçbir duygu bilgisi gönderilmez (`visual_only`).
- Bu kurulumda model dosyası yoksa durum "Analiz kullanılamıyor: bu kurulumda duygu modeli yok" görünür; sesli görüşme etkilenmez.
- Geliştirme makinesinde denemek için (model klasörü sizde): `RELAY_EMOTION_MODEL_DIR` ortam değişkenini model klasörüne ayarlayıp `pnpm tauri dev` ile açın. Türkçe için doğruluk kanıtı yoktur.
