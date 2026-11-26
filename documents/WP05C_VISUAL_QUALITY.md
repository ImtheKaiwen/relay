# WP-05C — Premium Monochrome: görsel kalite raporu (R1 cila)

**Tarih:** 2026-11-26 · **Durum:** kullanıcı görsel onayı bekliyor; **PR onaysız merge edilmez.**

Bu karar, önceki dokümanlardaki mavi/lacivert vurgu önerilerinin **tamamının yerine geçer** (`WP05A_DESIGN_SYSTEM.md` §4 geçersiz).

## 1. Ekran görüntüleri

Masaüstü: **paketli Tauri uygulaması** (WebView2), test kimlikli derleme (kasa yok, ücretli sağlayıcı yok), ücretsiz deterministik test sağlayıcısı. Onay kartı, SQLite görevi, bildirim ve yanıt sesi gerçek uygulama davranışıdır; mikrofon açılmadı. Web ve ses çubuğu kayıtları: `apps/web` üretim derlemesi; veriler ve ses seviyesi **örnektir**.

Önce / sonra:

- ![Dashboard önce ve sonra](wp05c/6-before-after-dashboard.png)
- ![Ekranlar önce ve sonra](wp05c/7-before-after-screens.png)

Güncel görüntüler:

- ![Dashboard](wp05c/1-dashboard.png)
- ![Splash, onboarding, model, ayarlar](wp05c/2-screens.png)
- ![Küçük pencere, %200 ölçek, bildirim](wp05c/3-small-windows.png)
- ![Web demo](wp05c/4-web-demo.png)
- ![Ses çubuğu durumları](wp05c/5-voice-dock.png)

Orb ve dalga formu video kaydı yereldir (git'e girmez): `.local/wp05c-r1/anim/voice-dock-{dark,light}.mp4`.

## 2. R1'de değişenler

| Alan | Önce | Sonra |
|---|---|---|
| Yazı tipi | Segoe UI | Inter (değişken, optik boyut), **yerel paket**, SIL OFL 1.1; lisans metni uygulamaların `licenses/` klasöründe. Dış font CDN'i yok |
| Header | küçük, ham model kimliği | marka işareti, okunur model adı (ham kimlik ipucunda), bağlantı rozeti, aynı boyda kontroller |
| Sahne | küçük siluet | daha büyük marka-nötr siluet, stüdyo zemini, dönüş halkaları, gölge; "Kamera görünümleri" ve "Araç kontrolleri" için ayrılmış alan (**düğme değil**) |
| Orb | düz gri daire | ışık alan küre, iç katmanlar, yumuşak hale; dinleme (yüzey sese uyar), işleme (dönen yaylar), konuşma (dışa halkalar) |
| Ses çubuğu | küçük metin ve dalga | büyük durum başlığı, "Mikrofon açık/kapalı/açılıyor" rozeti, geniş dalga (dar ekranda alt satıra geçer, kaybolmaz), eşit düğmeler |
| Durum metni | mikrofon kapalıyken "Dinliyorum" | "Oturum açık"; bağlanırken "Bağlantı kuruluyor…"; yanıt çalarken "Relay konuşuyor" |
| Görevler | checkbox'a benzeyen daireler | daire yok; başlık, durum, tarih hiyerarşisi; "bu listeden değiştirilemez" notu; tasarlanmış boş durumlar |
| Etkinlik | `tasks.add` ve tek satır iz | "Görev ekle", hedef, sonuç, adım listesi |
| Onay kartı | 2 px beyaz çerçeve | ince çerçeve ve sol şerit; geniş "izin ver" düğmesi; sekmelerin dışında, hep görünür |
| Ayarlar | alt alta kartlar, yinelenen başlık | bölüm menüsü, gruplar, görünüm seçici; ham "Model: off" satırı kaldırıldı |
| Model seçimi | teknik liste | maliyet ve araç desteği önde; taşıyıcı ve kimlik "Teknik ayrıntılar" altında |
| Bildirim | içeriğin üstünde | header'ın boş alanında tek satır; hiçbir kontrolü örtmez |

Onboarding metinleri, izin ve gizlilik politikası, akış sırası değişmedi. Arka uç, protokol, ses hattı ve oturum denetleyicisi değişmedi; ikinci mikrofon veya AudioContext eklenmedi.

## 3. Palet

Kaynak: `packages/ui/src/styles/tokens.css`. İki kontrast düzeltmesi: koyu muted metin `#919191` (istenen `#858585`), kontrol sınırı `--input` koyu `#6e6e6e` / açık `#8a8a8a`. Orb için yalnız gri `--orb-*` token'ları eklendi. Gri derinlik geçişleri (orb, sahne zemini) vardır; renkli gradient yoktur. Renk yalnız hata (kırmızı) ve önemli uyarıda (amber).

## 4. Ölçülen denetim (VERIFIED)

`scripts/windows/ui_walk.py` her görüntüde hesaplanmış renkleri, metin kontrastını, taşmayı, ses çubuğunun örtülmesini/kesilmesini, bildirimin kontrol örtmesini ve **canvas piksellerini** denetler.

| Kontrol | Masaüstü (34 görüntü, 5.280 öğe) | Web |
|---|---|---|
| Semantik olmayan doygun renk (stil) | 0 | 0 |
| Doygun canvas pikseli | 0 | 0 |
| AA altı etkin metin | 0 (en düşük 5,04:1) | 0 (en düşük 5,74:1) |
| Taşma / yatay kaydırma | 0 | 0 |
| Ses çubuğu örtülü veya kesik | 0 | 0 |
| Bildirimin örttüğü kontrol | 0 | 0 |
| CSP ihlali (paketli) | 0 | — |

Paketli CSP lab'ı (`csp_probe.py`): ihlal 0, nonce'suz stil engellendi, kasa ve runtime yalıtılmış. Yalnız Inter yüklendi; web demo ağda yalnız `localhost` ile konuştu ve depolama kullanmadı.

Testler: arayüz 10, web 3, masaüstü 148; lint ve typecheck temiz. Python ve Rust kodu değişmedi (CI çalıştırır).

## 5. Animasyon maliyeti

`scripts/windows/ui_anim.py`, Edge (WebView2 ile aynı motor), 1280×800, 144 Hz ekran, 12 mantıksal çekirdek; yüzdeler **tek çekirdeğin** yüzdesidir, tek makine ölçümüdür.

| Durum | Orb kare/sn | Renderer CPU | GPU süreci CPU | GPU motoru |
|---|---|---|---|---|
| Boşta / hazır | 0 | %0,1 | %0,1 | %0 |
| Dinliyor | 29 (+dalga 21) | %19 | %21 | %2,4 |
| İşliyor | 24 | %16 | %13 | %1,1 |
| Konuşuyor | 29 (+dalga 21) | %18 | %20 | %2,2 |
| İzin bekliyor | 12 | %13 | %10 | %0,5 |
| Hareket azaltma açık | 0 | %0,2 | %0,1 | %0 |
| Ekran dışında (kaydırılmış) | 0 | %0,3 | %0,3 | %0 |

Konuşma sırasında toplam yaklaşık %40 tek çekirdek (makinenin ~%3'ü): **sıfır değildir**; zayıf cihazda kare hızı düşürülebilir. Kare sınırı eklenmeden önce 144 Hz ekranda orb 72 kare/sn çiziyordu (%25 + %35). Belge gizliyken döngü durur (kod); simge durumuna küçültme ayrıca ölçülmedi.

## 6. Bulunup düzeltilenler

- **Koyu temada orb mavi çiziliyordu:** derleme `#ffffff`'i `#fff` yapıyor, renk yanlış okunuyordu. Stil denetimi canvas'ı görmediği için geçmişti; elle bakışta bulundu. Düzeltildi, birim testi ve canvas piksel denetimi eklendi.
- 960×540'ta (%200) ses çubuğu düğmeleri alttan kesiliyordu; kısa pencere düzeni ve "kesik" denetimi eklendi.
- Mikrofon kapalıyken "Dinliyorum" yazıyordu.

## 7. Sapmalar ve sınırlar

- Orb, ElevenLabs shader'ı değil, Relay'in 2D canvas çizimi (durum adları onlardan, MIT). Waveform ve konuşma yerleşimi ElevenLabs UI'dan uyarlandı.
- Sheet, Sidebar, Switch, Slider, Input, Card bileşenleri eklenmedi (kullanılmıyorlar). İngilizce arayüz yok. `packages/app` açılmadı.
- Sahne yer tutucudur; gerçek 3D, kamera ve araç kontrolü WP-05D'dir.
- Inter pakete yaklaşık 206 KB ekler.

## 8. NOT_TESTED

Gerçek mikrofonla orb/dalga; GPT-Realtime ve GPT-Live oturumları; duygu kartının canlı tahminle görünümü; "Bağlantı kuruluyor" ve "Mikrofon açık" durumlarının gerçek görüntüsü; gerçek Windows %200 ölçeklemesi (aygıt metrikleriyle taklit edildi); ekran okuyucu; yeni installer (onaydan önce üretilmedi).
