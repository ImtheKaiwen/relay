# 11 — Canlı OpenAI testi: kısa kullanıcı rehberi

**Relay / 2026-11-24 / WP-02.** Bu rehber, Relay'i gerçek OpenAI modeliyle ilk kez **kendinizin** denemesi içindir. Geliştirme ve CI bu adımları hiçbir zaman otomatik çalıştırmaz.

> Canlı yol yalnızca mock sunucuyla doğrulandı. Gerçek OpenAI ile çalıştığı henüz **doğrulanmadı**. İlk deneme bu doğrulamanın kendisidir.

## 1. Başlamadan

- Kulaklık takın. Hoparlörden gelen asistan sesi mikrofona geri dönüp konuşmayı kendi kendine kesebilir; tarayıcı yankı engelleme her donanımda bunu önleyemez.
- OpenAI hesabınızda kullanım limiti (usage limit) tanımlayın. Relay'in süre sınırı yaklaşık bir korumadır, faturalandırma garantisi değildir.
- Bakiyeniz düşükse (ör. ~1,50 USD) ilk testte 30 sn seçin.

## 2. Adımlar

1. Relay'i açın: **Başlat menüsü → Relay**. Geliştirme modunda `pnpm tauri dev` da kullanılabilir.
2. **API anahtarı** ekranında anahtarınızı girip kaydedin.
   - Anahtar Windows Kimlik Bilgisi Yöneticisi'nde saklanır.
   - Arayüze, loglara, SQLite'a veya diske düz metin olarak yazılmaz.
3. **Model ve maliyet** ekranında bir model seçin:

   | Model | Ses | Görev ekleme (araç) | Fiyat |
   |---|---|---|---|
   | `gpt-realtime` | var | var | 1M ses token başına: giriş $32, çıkış $64 (resmi sayfa, 2026-11-23) |
   | `gpt-live-1` / `gpt-live-1.1` | var | yok | aktif oturum $0.05/dk |

   - `gpt-realtime` için dakika başına tahmin gösterilmez, çünkü OpenAI dakika başına ses token oranını belgelemiyor.
   - OpenAI `gpt-realtime`'ı "Deprecated" olarak işaretliyor.
4. **Canlı oturum** ekranındaki "Canlı test (ücretli)" kartında:
   - Süre sınırını seçin (15 / 30 / 60 / 90 / 120 sn; varsayılan 30 — ilk test için 15–30 sn önerilir).
   - Tahmini maliyeti ve 0,20 USD uyarı eşiğini okuyun.
   - "Bu testin ücretli olduğunu … anladım" kutusunu işaretleyin.
   - **Canlı testi başlat**'a basın.
5. **Mikrofonu aç**'a basın ve Windows mikrofon iznini verin. Relay Windows'un **varsayılan** mikrofon ve hoparlörünü kullanır; uygulama içi cihaz seçici henüz yoktur (backlog U10) — test öncesi Windows ses ayarlarından doğru cihazı varsayılan yapın. İzin reddedilirse ekranda "Mikrofon izni gerekli" görünür.
6. `gpt-realtime` ile şunu söyleyin: *"Yapılacaklar listeme yarın Renault sunumunu ekle."* Beklenen akış:
   1. İzin kartı açılır.
   2. **Yalnız bu kez izin ver** derseniz görev eklenir ve asistan sesli onay verir.
   3. **Reddet** derseniz hiçbir değişiklik yapılmaz.
7. Süre dolunca bağlantı otomatik kapanır. Erken bitirmek için **Oturumu bitir**'e basın.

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
