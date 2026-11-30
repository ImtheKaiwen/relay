# Changelog

Bu dosya [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/) biçimini izler ve
sürümler [Semantic Versioning](https://semver.org/lang/tr/) ile numaralanır.
Henüz yayınlanmış bir sürüm yoktur; doğrulanmamış bir release oluşturulmaz.

## [Unreleased]

Geliştirme 2026-11-30'da sona erdi; sürüm donduruldu. Yeni özellik planlanmıyor. 0.1.0-rc.1 için etiket veya GitHub release oluşturulmadı.

## [0.1.0-rc.1] - 2026-11-30

İlk release candidate. Kararlı sürüm değildir; bilinen engeller: `documents/CURRENT_STATE.md`.

### Eklendi
- Ekrandaki 3D araç benzetimi; sesli (GPT-Live, GPT-Realtime) ve elle kontrol.
- Çok kullanıcılı web sürümü: erişim kodu, kullanıcı başına yalıtılmış veri ve oturum, günlük ücretli oturum sınırı, TLS vekili ile Docker Compose.
- Yerel duygu analizi ve deneysel konuşma tarzı uyarlaması (varsayılan kapalı).
- Dağıtım profilleri, üçüncü taraf bildirimleri, installer içerik denetimi, release otomasyonu.
- Uygulama içi simgeyle tutarlı Windows simgesi.

### Değişti
- Duygu analizi dağıtılan derlemelerde ve web'de kapalıdır ve açılamaz; yalnız `emotion-lab` laboratuvar derlemesi açabilir.
- Görsel son düzenlemeler (WP-05F).

### Bilinen sınırlar
- Installer imzasızdır. Docker yığını yalnız yerelde ve sahte sağlayıcıyla doğrulandı. GitHub otomasyonu hiç çalışmadı. Gerçek sağlayıcı otomatik testi, web'de fiziksel mikrofon ve temiz Windows kurulumu denenmedi. Paketlerde araç modeli ve duygu modeli yoktur.

## Önceki geliştirme (sürümlenmemiş)

### Added
- Relay masaüstü uygulaması iskeleti: splash, tanıtım, API anahtarı, model seçimi, canlı oturum, izin kartı, ayarlar ve hata kurtarma ekranları (açık/koyu/sistem tema).
- API anahtarının Windows Kimlik Bilgisi Yöneticisi'nde saklanması; anahtar arayüze geri gönderilmez.
- Yerel görev listesi (`tasks.add`, `tasks.list`); görev ekleme her seferinde açık onay ister, reddedilirse hiçbir değişiklik yapılmaz.
- Yerel duygu analizi için izin ekranı ve "Tahmini ses tonu" göstergesi (varsayılan kapalı; model henüz dahil değil).
- Test amaçlı, açıkça etiketlenmiş sahte sağlayıcı ile sesli oturum akışının denenmesi.

- Kullanıcının kendi API anahtarıyla başlattığı **ücretli canlı test** akışı:
  - Model yetenekleri ile resmi, kaynaklı ve tarihli fiyatlar gösterilir.
  - Yalnız süreye göre faturalanan modellerde tahmini maliyet hesaplanır.
  - 15–120 sn süre sınırı ve açık onay gerekir; süre dolunca bağlantı otomatik kapanır.
  - Her açılışta en fazla 3 canlı oturum açılabilir.
- OpenAI Realtime ile sesli görev ekleme: model `tasks.add` önerir, kullanıcı onaylar, sonuç aynı görüşmede modele geri iletilir. Yalnızca mock sunucuyla doğrulandı.
- Windows kurulum paketi (NSIS, kullanıcı başına kurulum, yönetici izni gerekmez). Ayrı bir Python kurulumu gerektirmez. **İmzasız.**
- Canlı test kullanıcı rehberi (`documents/11_LIVE_TEST_GUIDE.md`).

### Changed
- Canlı sağlayıcılar artık yalnızca geliştirici bayrağıyla açılmıyor. Her oturum için kullanıcı onayı ve süre sınırı zorunlu; `RELAY_DISABLE_LIVE=1` canlı modu tamamen kapatır.
- Arka plan süreci kapanırken normal Python temizliği yapılır (önceki zorla çıkış yalnız yedek yol olarak kaldı).

### Security
- Söz kesildiğinde veya bağlantı koptuğunda bekleyen araç izinleri geçersiz olur; eski tura ait sonuç modele gönderilmez.
- Aynı araç çağrısının tekrar gelmesi ikinci bir işlem oluşturmaz.
- Üçüncü taraf WebSocket kütüphanesinin bağlantı başlıklarını (Authorization dahil) loglaması engellendi.
- Yerel runtime yalnız `127.0.0.1` üzerinde, oturum başına token ve Origin kontrolüyle erişilebilir.
- Uygulama kapanınca veya çökünce arka plan süreçleri otomatik sonlandırılır.

### Known limitations
- Gerçek OpenAI ile canlı görüşme ve araç çağırma henüz doğrulanmadı (yalnız mock testleri).
- GPT-Live modelleri görevleri Responses delegation ile yürütür (arka plan modeli ayrıca ücretlendirilir; gerçek oturumda henüz doğrulanmadı).
- Kurulum paketi kod imzası taşımıyor; Windows SmartScreen uyarı verebilir.

## [Unreleased] — WP-03 ekleri

### Added
- Yerel duygu modeli (SER v5 ONNX) için ayrı süreçte çalışan adapter; hash doğrulamalı, `off` modunda hiç yüklenmez.
- Duygu göstergesi: modelin gerçek sınıfları (Türkçe adlarla), "konuşma algılanmadı", "model kullanılamıyor" nedenleri, tahmin notu.
- Canlı test süresi: 15 sn seçeneği, varsayılan 30 sn.
- Windows installer kurulum/kaldırma/yeniden kurulum smoke scripti (CI'da da koşar).

### Fixed
- Linux'ta sidecar kapanışında stdin okuyucu thread'inin `os._exit` fallback'ine yol açması.
- Kaldırma sonrası Başlat menüsü kısayolunun kalma riski (NSIS hook).

## [Unreleased] — WP-04 ekleri

### Added
- Ayarlar > Ses cihazları: mikrofon/hoparlör seçimi, izin durumu, 5 sn mikrofon testi ve seviye göstergesi, "ham ses" seçeneği.
- Canlı oturumda mikrofon sağlık satırı (sinyal/sessiz, düşen çerçeve); mikrofon çıkarılınca açık hata ve serbest bırakma.
- Duygu motoru için otomatik toparlanma; çalışma zamanı kadansı ve iş parçacığı için geliştirici ayarları.
- Yerel Türkçe duygu değerlendirme aracı (etiket yoksa metrik üretmez).

### Changed
- Duygu karar adımı varsayılanı 1 sn (ölçüme dayalı).
- CI: build ve artifact yükleme sonucu ayrı raporlanır.

## [Unreleased] — WP-04.1

### Fixed
- Anahtar kaydedildikten/değiştirildikten/silindikten sonra model listesi artık yenileniyor; devre dışı modellerin nedeni gösteriliyor; Ayarlar'dan model değiştirme çalışıyor ve geçersiz kayıtlı seçim uyarılıyor.
- Anahtar çalışan runtime'a aktarılamazsa "etkin" gösterilmiyor; neden ve yeniden başlatma düğmesi var.
- Mikrofon testi: canlı seviye çubuğu, izin bekleme aşaması ve zaman aşımı, kalıcı sonuç, askıda ses bağlamı hatası; mikrofonsuz öz-test.

### Added
- Ayarlar > Yerel duygu modeli: model klasörü ve Python seçimi (yerel OS diyaloğu), doğrulama, kalıcı ayar.

## [Unreleased] — WP-04.2

### Changed
- Duygu analizi kullanılamıyorsa gösterge nedenini ve nerede düzeltileceğini söyler (Ayarlar > Yerel duygu modeli) ve ayarları açan düğme sunar.
- Son "Yalnız göster (yerel)" tercihi kaydedilir ve çalışma ortamı yeniden başladıktan sonra yeniden uygulanır.

### Fixed
- Installer smoke betiğindeki kaldırma yarışı (CI'da aralıklı `shortcut remains` hatası).

## [Unreleased] — Self-contained emotion

### Changed
- Duygu analizi için kullanıcıdan model klasörü, Python veya yol seçmesi artık istenmez: model, çalışma ortamı (numpy + onnxruntime) ve worker kurum içi installer'a dahildir; Relay modeli kendiliğinden bulur, doğrular ve başlatır.
- Ayarlar > Duygu analizi yalnız durum gösterir (Hazır / Yükleniyor / Kullanılamıyor) ve "Onar / Yeniden dene" sunar; harici model seçimi yalnız geliştirici modunda.
- Installer smoke betiği: modelli/modelsiz derleme denetimi ve kaldırma sonrası yönetilen dosya temizliği.
