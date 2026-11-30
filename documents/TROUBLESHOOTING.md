# Sorun giderme

| Belirti | Neden / yapılacak |
|---|---|
| “Çalışma ortamı başlatılamadı” | Ayarlar → Tanılama → Çalışma ortamını yeniden başlat. Antivirüs `relay-runtime.exe`yi engellemiş olabilir. |
| Model seçilemiyor: “API anahtarı gerekli” | Ayarlar → Model ve anahtar. Anahtar kayıtlı ama etkin değilse çalışma ortamını yeniden başlatın. |
| “Bu açılışta canlı test hakkı doldu” | Masaüstünde açılış başına 3 ücretli oturum; uygulamayı yeniden başlatın. Web'de günlük sınır dolmuştur. |
| Mikrofon açılmıyor | Windows Ayarlar → Gizlilik → Mikrofon; başka uygulama (Teams vb.) cihazı tutuyor olabilir. Ayarlar → Ses → mikrofon testi. |
| GPT-Live yanıt vermiyor | Oturum açık kaldığı sürece bekleyin; mikrofonu kapatmak sorun değildir. Kota ve internet bağlantısını kontrol edin. |
| Yanıt kendi kendini kesiyor | Kulaklık takın. |
| Araç yerine çizim görünüyor | Bu kurulumda araç modeli yok (lisans gerekir). |
| Duygu anahtarları pasif | Bu kurulumda politika gereği kapalı. |
| Web: “Erişim kodu kabul edilmedi” / “Çok fazla deneme” | Kodu yöneticiden alın; bir dakika bekleyin. |
| Web: bağlanamıyor | `RELAY_WEB_PUBLIC_ORIGIN` açtığınız adresle birebir aynı olmalı (şema, alan adı, port). `docker compose logs relay`. |
| Web: mikrofon yok | Tarayıcı yalnız HTTPS (veya localhost) üzerinde mikrofon verir. |
| Docker Desktop açılışta çöküyor (`...Docker\run\dockerInference` silinemiyor) | Bu depodan bağımsızdır. Docker Desktop kapalıyken `%LOCALAPPDATA%\Dockerun` klasörünü **silmeden yeniden adlandırın** (yalnız geçici soketler içerir), sonra Docker'ı açın. |

**Tanılama günlüğü:** `%APPDATA%\app.relay.desktop\diagnostics.log`. İçinde ses, konuşma metni veya anahtar yoktur; yalnız sayaçlar ve hata kodları vardır. Destek isterken yalnız ilgili satırları paylaşın.
