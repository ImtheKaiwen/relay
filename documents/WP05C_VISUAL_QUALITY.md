# WP-05C — Premium Monochrome ve çalışma alanı: görsel kalite ve kabul raporu (R2, son hali)

**Tarih:** 2026-11-26 · **Durum: KAPANDI.** Kullanıcı onayladı; PR #32 `main`'e squash merge edildi (`38f2934`), yedi CI/Security kontrolü başarılıydı. Aşağıdaki NOT_TESTED maddeleri geçerliliğini korur ve 3D sonrasındaki uçtan uca test aşamasına bırakılmıştır.

## 1. Ekran görüntüleri

Masaüstü: **paketli Tauri uygulaması** (WebView2), test kimlikli derleme (kasa yok, ücretli sağlayıcı yok), ücretsiz deterministik test sağlayıcısı. Onay, SQLite görevi, bildirim ve yanıt sesi gerçek uygulama davranışıdır; mikrofon açılmadı. Web: `apps/web` üretim derlemesi, **örnek veri**. %200 ölçek tarayıcı aygıt metrikleriyle taklit edildi.

- ![Son düzeltmeler: önce ve sonra](wp05c/6-before-after.png)
- ![Kenar çubuğu, Garaj, transkript paneli](wp05c/1-shell.png)
- ![Sayfalar](wp05c/2-pages.png)
- ![Onay ve bildirim](wp05c/3-approval-toast.png)
- ![Küçük pencereler ve Sheet](wp05c/4-small-windows.png)
- ![Web demo](wp05c/5-web-demo.png)

## 2. Yerleşim (Alternatif B)

Sol: daraltılabilir Sidebar · orta: seçilen sayfa · sağ: isteğe bağlı canlı transkript paneli · altta her sayfada Voice Dock · onay kartı dock'un üstünde, sayfadan bağımsız.

| Konu | Davranış |
|---|---|
| Sidebar | Logo + daraltma; Garaj, Görevler, Konuşmalar, Etkinlik; altta model, bağlantı, tema, Ayarlar. Ctrl+B ve kenar şeridi. 768 px altında Sheet |
| 1100 px altı | Sidebar ikon şeridiyle başlar; geniş açılabilir ama **hatırlanmaz** (çalışma alanı daralmasın). Geniş pencerede seçim saklanır |
| Transkript paneli | Non-modal, sürükleyerek 280–560 px; genişlik ve açık/kapalı saklanır. **Yalnız çalışma alanında en az 640 px kalıyorsa yanda durur** (kenar çubuğundan arta kalan genişlik ölçülür); yoksa Sheet (saklanmaz, kendiliğinden açılmaz). Pencere küçülünce sıkışan genişlik, kullanıcının seçtiği genişliğin üzerine yazılmaz. Konuşmalar sayfasında yoktur |
| Tauri penceresi | Windows'un kendi başlık çubuğu korunur (`decorations` değişmedi): sürükleme ve pencere düğmeleri işletim sisteminindir |

**Sayfa kaydı:** `packages/ui/src/workspace/pages.ts` (`PageId`, başlık, ikon, yer, `keepAlive`, `transcriptPanel`). Yeni sayfa = kayda bir kimlik + her uygulamada içeriği; TypeScript ikisini de zorunlu kılar.

**3D için yaşam döngüsü:** yalnız Garaj `keepAlive`: gizlenince bağlı kalır, `useWorkspaceActive()` `false` döner. WP-05D sahnesi bu değerle çizim döngüsünü durdurmalıdır (3D henüz yok; sınır birim testiyle doğrulandı).

**Ses oturumu:** tek `useVoiceSession` `Shell` içinde, sayfaların üstünde. Gezinme, sidebar, panel ve tema değişimi yakalamayı, oynatmayı veya oturumu yeniden başlatmaz.

## 3. Bileşen seçimi (shadcn MCP)

| Bileşen | Karar | Gerekçe |
|---|---|---|
| Sidebar | uyarlandı | `document.cookie` yerine uygulama tercihi; `fixed`/`100svh` yerine akış içi (üstte banner olabilir); Input/Skeleton/alt menü alınmadı |
| Sheet | eklendi | dar ekranda sidebar ve transkript; Radix Dialog, mevcut CSP nonce yolu |
| Resizable | eklendi (`react-resizable-panels` 4.21.0, MIT) | sürükleme imlecini `adoptedStyleSheets` ile verir; paketli CSP'de ihlal yok |
| Tabs, Dialog, Popover, ScrollArea, Tooltip | mevcut | yeniden yazılmadı |
| Toast | mevcut Radix Toast geliştirildi | shadcn'in güncel seçeneği Sonner'dır; nonce'suz stil eklediği için CSP engeller (WP-05B'de doğrulanmıştı) |
| Alert Dialog | kullanılmadı | modaldir: onay beklerken "sözünü kes / oturumu bitir" kilitlenirdi |
| Command, Collapsible, Breadcrumb, Item, Empty, Separator, Card | eklenmedi | bu ekranlarda ihtiyaç yok (Command ayrıca `cmdk` bağımlılığı ister) |

MCP'nin blok listesi ve blok kaynakları **alınamadı** (GitHub API hatası); hazır sidebar blokları karşılaştırılamadı. İkonlu daralma, bileşen kaynağındaki `collapsible="icon"` davranışıdır; "inset" görünümü kullanılmadı.

## 4. Onay kartı

"İşlem için izniniz gerekiyor", işlem türü, gerçek görev başlığı, etkilenen kaynak, kalan süre, tek seferlik izin açıklaması, **Reddet / İzin ver**. İş kuralları değişmedi.

**Kapatma sözleşmesi:** kapatma düğmesi yoktur. Kart içinde `Esc` = reddet; yanıtsız kalırsa süre dolar; süresi dolan istek onaylanamaz; hiçbiri işlemi çalıştırmaz. Kart yalnız runtime `approval.resolved` bildirince veya oturum/bağlantı kapanınca kaybolur. Dar ekranda açık bir Sheet onay gelince kapanır ve geri açılmaz; onay beklerken açılamaz.

## 5. Bildirim

Sayfa başlığının boş alanında tek satır: başlık, açıklama (dar alanda yalnız ekran okuyucuya), gerçek "Görevi gör" eylemi ve kapat; bekleyen eski bildirimler "+N" ile sayılır. Yalnız runtime görevi kaydedildi dediğinde. **Sahneyi, sayfa içeriğini, onay kartını, ses çubuğunu ve başlık düğmelerini örtmez**; bildirim sürerken test uyarısı kısa biçimine ("TEST") geçer.

## 6. Ölçülen denetim (VERIFIED)

| Kontrol | Masaüstü (`ui_walk.py`, 51 görüntü, 10.280 öğe) | Web (20 görüntü) |
|---|---|---|
| Semantik olmayan doygun renk (stil ve canvas pikseli) | 0 | 0 |
| AA altı etkin metin | 0 (en düşük 5,17:1) | 0 (en düşük 5,17:1) |
| Taşma / yatay kaydırma | 0 | 0 |
| Ses çubuğu örtülü, kesik veya erişilemez | 0 | 0 |
| Onay: iki düğme erişilebilir ve özet kaydırmadan görünür | 8/8 görüntü | tümü |
| Bildirim herhangi bir şeyi örtüyor, taşıyor veya düğmesine ulaşılamıyor | 0 | 0 |
| CSP ihlali (paketli) | 0 | — |

**Genişlik taraması** (paketli, ücretsiz oturum açıkken; çalışma alanı / panel, px):

| Pencere | Geniş kenar çubuğu | İkon şeridi |
|---|---|---|
| 960 | — | Sheet · 896 |
| 1024 | — | 640 / 319 |
| 1099 | — | 640 / 394 |
| 1100 | Sheet · 860 | 640 / 395 |
| 1200 | 640 / 319 | 699 / 436 |
| 1280 | 640 / 399 | 753 / 462 |
| 1366 | 693 / 432 | 840 / 461 |
| 1920 | 1119 / 560 | 1295 / 560 |

Panel hiçbir ölçümde çalışma alanını 640 px'in altına indirmedi. Tarama sırasında yan panel/Sheet geçişlerinde oturum açık kaldı.

Paketli davranış: panel sürüklendi (1280'de üst sınır 399 px) ve saklandı; sayfalar arasında oturum sürdü; Ayarlar'da onay göründü; "Görevi gör" Görevler'i açtı; dar ekranda onay Sheet'i kapattı. CSP lab'ı (`csp_probe.py`): ihlal 0, nonce'suz stil engellendi, kasa ve runtime yalıtılmış. Web demo yalnız `localhost` ile konuştu, depolama kullanmadı.

Yerel testler (son kod): ortak UI 11, web 4, masaüstü 149; lint ve typecheck temiz. Python (224 geçti / 12 atlandı) ve Rust (26 / 1 yok sayıldı) R2'de yerelde çalıştırıldı, o koddan bu yana değişmedi; CI her ikisini her commit'te yeniden çalıştırır. CI ve Security sonucu PR'ın kendisindedir (bu dosya kendi commit'inin sonucunu içeremez).

Bu turda bulunup düzeltildi: kesirli ekran ölçeğinde 1099 px eşiği kaçıyor, kenar çubuğu daralmıyordu.

## 6a. Son kabul denetimi (VERIFIED, paketli, `scripts/windows/ui_accept.py`: 49/49)

Gerçek tuş olaylarıyla; ücretsiz test oturumu açıkken; mikrofon açılmadan. Oturum, arayüzün runtime'a gönderdiği `session.start`/`session.stop` mesajlarından izlenir.

- **Tek oturum:** 1920×1080, 1280×800, 1100×700, 960×640, 683×600 boyutları, tüm sayfalar, sidebar ve Sheet geçişleri boyunca yalnız bir `session.start`, hiç `session.stop`; "Oturumu bitir" tek `stop` gönderdi.
- **En küçük pencere 960×640** (`tauri.conf.json`): ikon şeridi, çalışma alanı ≥ 640 px, yatay kaydırma yok.
- **Sheet:** klavyeyle açılır, odak içine girer, `Esc` kapatır, odak açan düğmeye döner; pencere büyüyünce Sheet kapanır, küçülünce kendiliğinden açılmaz; yandaki panel modal değildir.
- **Onay:** odak "Reddet"te başlar (halka görünür), `Tab`/`Shift+Tab` iki düğme arasında gezer, `Esc` ve `Enter`-Reddet görev eklemez ve başarı bildirimi çıkarmaz; Sheet açıkken gelen onay Sheet'i kapatıp odağı alır.
- **Voice Dock:** etkin her düğmeye `Tab` ile ulaşılır, odak halkası görünür.
- **Bildirim:** iki bildirimde yalnız yenisi görünür ("+1"); `F8` bildirimlere, `Tab` kapat ve "Görevi gör" düğmelerine gider; kapatınca eskisi görünür; `Enter` Görevler'i açar.
- Erişilebilirlik ağacında adsız denetim yok; "Sen"/"iznin" kalmadı; CSP ihlali yok.

Bu denetimde bulunup düzeltilen: Sheet'ler `Esc` ile kapanınca odak kayboluyordu.

## 6b. Elle yapılacak mikrofon testi (NOT_TESTED)

Mikrofon izni penceresini yalnız kullanıcı onaylar; bu yüzden otomatik test yapılmadı. Ücretsiz test sağlayıcısı kullanılır; test kimlikli derlemede API anahtarı kasası ve ücretli sağlayıcı kapalıdır, veriler ayrı klasördedir.

1. `apps/desktop/src-tauri/target/release/relay-desktop.exe` dosyasını Dosya Gezgini'nden çalıştırın.
2. Kurulum ekranlarını geçin, anahtarsız devam edin, **Test modeli**ni seçin.
3. **Oturumu başlat** → **Mikrofonu aç** → Windows/WebView2 izin penceresinde izin verin.
4. Konuşun. Beklenen: "Mikrofon açık", "Mikrofon: sinyal alınıyor · 0 düşen çerçeve", orb ve dalga sesinizle hareket eder. Test sağlayıcısı konuşmaya **yanıt vermez** (yalnız sesi sayar).
5. Konuşurken sayfaları gezin, kenar çubuğunu ve transkripti açıp kapatın, pencereyi küçültüp büyütün, temayı değiştirin. Beklenen: mikrofon hiç kapanmaz, durum satırı akmaya devam eder, düşen çerçeve artmaz.
6. Transkript kutusuna "görev ekle: mikrofon testi" yazın; onay kartından izin verin. Beklenen: görev listede, tek bildirim.
7. **Mikrofonu kapat**, **Oturumu bitir**.

## 7. Davranış değişiklikleri

- Duygu tahmini kartı kalktı: analiz **açıkken** ses çubuğunda tek satır; kapalıyken gösterilmez.
- Test sağlayıcısı uyarısı sayfa başlığında (dar alanda "TEST").
- Ücretli oturum yine yalnız Garaj'daki onay kartından başlar; başka sayfada ses çubuğunda "Canlı testi hazırla" Garaj'a götürür.
- Görevler sayfası yalnız okur ve süzer (Tümü/Açık/Tamamlanan); düzenleme/silme arka uçta yok.
- Konuşmalar yalnız o oturumun metnidir; kaydedilmez, yeni oturumda temizlenir.
- Onay düğmesi "İzin ver" oldu; hitap tutarlılığı için §8'e bakın.

## 8. Hitap dili (uygulandı, kullanıcı onayıyla)

Cümle ve açıklamalarda "siz"; düğme ve menülerde kısa emir kipi ("İzin ver", "Reddet", "Mikrofonu aç", "Görevi gör"). Değişenler: onay başlığı "İşlem için izniniz gerekiyor"; transkript ve ses çubuğunda kullanıcı etiketi "Siz" (web demo dahil); bildirim listesinin İngilizce kalan ekran okuyucu etiketi "Bildirimler (F8)". İzin kuralları, runtime davranışı ve asistanın sistem talimatı (kişiliği) değişmedi.

## 9. R1'den korunanlar

Palet, yerel Inter (SIL OFL), orb, dalga formu ve animasyon maliyeti (çizim kodu değişmedi; ölçüm R1'de: boşta 0 kare, dinleme/konuşmada tek çekirdeğin yaklaşık %40'ı). Orb ve dalga video kayıtları yereldir: `.local/wp05c-r1/anim/`.

## 10. NOT_TESTED

Gerçek mikrofon (6b adımları) ve gerçek sesle sayfa/pencere değiştirme; GPT-Realtime ve GPT-Live (delegation dahil) oturumları ve Garaj'daki ücretli onay kartının yeni yerleşimdeki görünümü; canlı duygu tahmini satırı; ekran okuyucuyla dinleme (ad/rol, odak ve klavye otomatik denetlendi); gerçek Windows %125–200 ölçeklemesi (taklit edildi); installer (üretilmedi). WP-05D teknik notu: `WP05D_PREP_NOTES.md` (3D eklenmedi).
