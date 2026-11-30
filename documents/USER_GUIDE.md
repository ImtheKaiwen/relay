# Relay — Kullanıcı kılavuzu

## 1. Kurulum (Windows 10/11, 64 bit)

1. `Relay_<sürüm>_x64-setup.exe` dosyasını çalıştırın. Yönetici izni, Python veya başka bir program gerekmez.
2. Paket imzasız olduğu için Windows SmartScreen uyarabilir: yalnız dosyayı güvendiğiniz kaynaktan aldıysanız ve SHA-256 değeri sürüm notundakiyle aynıysa “Yine de çalıştır” deyin. Değeri kontrol etmek için: `Get-FileHash .\Relay_..._x64-setup.exe`.
3. Güncelleme için yeni sürümü eskisinin üzerine kurun; görevleriniz ve ayarlarınız korunur.
4. Kaldırma: Windows Ayarlar → Uygulamalar → Relay. Verileriniz `%APPDATA%\app.relay.desktop` altında kalır; tümüyle silmek için bu klasörü ve Kimlik Bilgisi Yöneticisi'ndeki Relay kaydını silin.

## 2. İlk açılış

Tanıtım → **OpenAI API anahtarı** → model seçimi. Anahtar Windows Kimlik Bilgisi Yöneticisi'nde saklanır; ekrana geri getirilmez ve dosyaya yazılmaz. Anahtarsız denemek için **Test modeli**'ni seçin (gerçek bir model değildir).

## 3. Görüşme

- **Oturumu başlat** → **Mikrofonu aç** → konuşun. Windows ilk kez mikrofon izni sorar.
- Ücretli modellerde önce süre ve maliyet onayı istenir; süre dolunca bağlantı kapanır.
- **Sözünü kes** yanıtı durdurur, **Oturumu bitir** bağlantıyı kapatır.
- **Transkript** paneli konuşma metnini gösterir; metin kaydedilmez. GPT-Realtime'da kendi sözleriniz yazıya dökülmez.
- Kulaklık kullanın: hoparlör sesi mikrofona dönüp yanıtı kesebilir.

## 4. Araç ve görevler

- Örnekler: “Sürücü kapısını aç”, “İki kapıyı aç, farları yak ve aracı önden göster”, “Her şeyi eski haline getir”, “Aracın kapıları açık mı?”.
- Ekrandaki araç bir **benzetimdir**. Modelde olmayan parçalar (ör. bagaj) için “desteklenmiyor” yanıtı alırsınız.
- Sağ altındaki **Kontroller** ile elle de kullanabilirsiniz.
- “Yapılacaklara lastik kontrolü ekle” gibi görevler ekranda **onayınızı** bekler; onaylamazsanız eklenmez.
- Bu kurulumda araç modeli yoksa çizim görünür ve araç komutları uygulanmaz.

## 5. Gizlilik

- Oturum sırasında mikrofon sesiniz OpenAI'ye iletilir. Relay ses kaydı ve konuşma geçmişi tutmaz.
- Görevler bu bilgisayarda saklanır.
- Ses tonu (duygu) analizi bu kurulumda varsayılan olarak **kapalıdır**: iş ve eğitim ortamlarında duygu çıkarımına izin verilmez.

## 6. Web sürümü

Size verilen adresi açın, erişim kodunuzu girin. Anahtar sunucudadır; tarayıcıya gelmez. Mikrofon için tarayıcı izin ister. Ortak bilgisayarda işiniz bitince **Ayarlar → Oturumdan çık**.

Sorun yaşarsanız: [Sorun giderme](TROUBLESHOOTING.md).
