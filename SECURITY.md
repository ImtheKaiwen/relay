# Güvenlik

**Bildirim:** açığı herkese açık bir issue olarak yazmayın; depo sahibine özel olarak iletin. Anahtar, ses veya konuşma içeriği eklemeyin.

**Temel kurallar**

- Model bir araç önerebilir; yetki vermez. Görev ekleme her seferinde ekrandaki onayı ister; reddedilen veya süresi dolan onay yan etki oluşturmaz.
- Masaüstü: anahtar Windows Kimlik Bilgisi Yöneticisi'nde; yerel soket yalnız `127.0.0.1`, oturum belirteci ve Origin denetimli.
- Web: anahtar yalnız sunucuda; TLS vekili, Origin denetimi, erişim kodu → kısa ömürlü belirteç, kullanıcı başına yalıtılmış veri ve oturum, hız ve günlük maliyet sınırları.
- Ses, konuşma metni, anahtar loglanmaz veya saklanmaz.

Ayrıntı ve tehdit modeli: [04 — Güvenlik ve gizlilik](documents/04_SECURITY_AND_PRIVACY.md).

**Bilinen sınırlar:** installer imzasızdır; web girişi kurumsal kimlik yönetimi değildir; web arka ucu internete yalnız TLS vekili arkasından açılmalıdır; güvenlik taramaları (gitleaks, bağımlılık denetimi) GitHub'da ödeme engeli yüzünden şu anda çalışmıyor.
