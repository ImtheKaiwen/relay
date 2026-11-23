# Changelog

Bu dosya [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/) biçimini izler ve
sürümler [Semantic Versioning](https://semver.org/lang/tr/) ile numaralanır.
Henüz yayınlanmış bir sürüm yoktur; doğrulanmamış bir release oluşturulmaz.

## [Unreleased]

### Added
- Relay masaüstü uygulaması iskeleti: splash, tanıtım, API anahtarı, model seçimi, canlı oturum, izin kartı, ayarlar ve hata kurtarma ekranları (açık/koyu/sistem tema).
- API anahtarının Windows Kimlik Bilgisi Yöneticisi'nde saklanması; anahtar arayüze geri gönderilmez.
- Yerel görev listesi (`tasks.add`, `tasks.list`); görev ekleme her seferinde açık onay ister, reddedilirse hiçbir değişiklik yapılmaz.
- Yerel duygu analizi için izin ekranı ve "Tahmini ses tonu" göstergesi (varsayılan kapalı; model henüz dahil değil).
- Test amaçlı, açıkça etiketlenmiş sahte sağlayıcı ile sesli oturum akışının denenmesi.

### Security
- Yerel runtime yalnız `127.0.0.1` üzerinde, oturum başına token ve Origin kontrolüyle erişilebilir.
- Uygulama kapanınca veya çökünce arka plan süreçleri otomatik sonlandırılır.

### Known limitations
- Gerçek OpenAI canlı sesli görüşme ve araç çağırma bu sürümde çalışmaz (doğrulanmadı).
- Windows kurulum paketi henüz yoktur.
