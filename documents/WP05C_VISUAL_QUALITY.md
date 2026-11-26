# WP-05C — Premium Monochrome ve çalışma alanı: görsel kalite raporu (R2)

**Tarih:** 2026-11-26 · **Durum:** kullanıcı görsel onayı bekliyor; **PR onaysız merge edilmez.** R1'in yerleşimi (üst bar + sağda sabit panel) bu sürümle değişti; R1 raporu ve görüntüleri git geçmişindedir.

## 1. Ekran görüntüleri

Masaüstü: **paketli Tauri uygulaması** (WebView2), test kimlikli derleme (kasa yok, ücretli sağlayıcı yok), ücretsiz deterministik test sağlayıcısı. Onay, SQLite görevi, bildirim ve yanıt sesi gerçek uygulama davranışıdır; mikrofon açılmadı. Web: `apps/web` üretim derlemesi, **örnek veri**. %200 ölçek tarayıcı aygıt metrikleriyle taklit edildi.

- ![R1 ve R2](wp05c/6-r1-r2.png)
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
| Transkript paneli | Non-modal, sürükleyerek 280–560 px; genişlik ve açık/kapalı saklanır. 900 px altında Sheet (saklanmaz, kendiliğinden açılmaz). Konuşmalar sayfasında yoktur |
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

"İşlem için iznin gerekiyor", işlem türü, gerçek görev başlığı, etkilenen kaynak, kalan süre, tek seferlik izin açıklaması, **Reddet / İzin ver**. İş kuralları değişmedi.

**Kapatma sözleşmesi:** kapatma düğmesi yoktur. Kart içinde `Esc` = reddet; yanıtsız kalırsa süre dolar; süresi dolan istek onaylanamaz; hiçbiri işlemi çalıştırmaz. Kart yalnız runtime `approval.resolved` bildirince veya oturum/bağlantı kapanınca kaybolur. Dar ekranda açık bir Sheet onay gelince kapanır ve geri açılmaz; onay beklerken açılamaz.

## 5. Bildirim

Çalışma alanının sağ üstünde, en çok 3 yığın; başlık, açıklama, kapat ve gerçek "Görevi gör" eylemi (Görevler sayfasını açar). Yalnız runtime görevi kaydedildi dediğinde. **Ses çubuğunu ve onay kartını örtemez**; sayfa içeriğinin üstünde 5 sn durabilir (ör. dar Konuşmalar sayfasında bir mesaj).

## 6. Ölçülen denetim (VERIFIED)

| Kontrol | Masaüstü (`ui_walk.py`, 50 görüntü, 10.367 öğe) | Web (20 görüntü) |
|---|---|---|
| Semantik olmayan doygun renk (stil ve canvas pikseli) | 0 | 0 |
| AA altı etkin metin | 0 (en düşük 5,17:1) | 0 (en düşük 5,17:1) |
| Taşma / yatay kaydırma | 0 | 0 |
| Ses çubuğu örtülü, kesik veya erişilemez | 0 | 0 |
| Onay: iki düğme erişilebilir ve özet kaydırmadan görünür | 8/8 görüntü | tümü |
| Bildirim ses çubuğunu/onayı örtüyor veya taşıyor | 0 | 0 |
| CSP ihlali (paketli) | 0 | — |

Paketli davranış: panel 352 → 448 px sürüklendi ve saklandı; sayfalar arasında oturum sürdü; Ayarlar'da onay göründü; "Görevi gör" Görevler'i açtı; dar ekranda onay Sheet'i kapattı. CSP lab'ı (`csp_probe.py`): ihlal 0, nonce'suz stil engellendi, kasa ve runtime yalıtılmış. Web demo yalnız `localhost` ile konuştu, depolama kullanmadı.

Testler: ortak UI 10, web 4, masaüstü 149, Python 224 geçti / 12 atlandı (paketli sidecar ve model ortamı verilmedi), Rust 26 geçti / 1 yok sayıldı; lint ve typecheck temiz. Python, Rust, protokol ve Gateway kodu değişmedi.

## 7. Davranış değişiklikleri

- Duygu tahmini kartı kalktı: analiz **açıkken** ses çubuğunda tek satır; kapalıyken gösterilmez.
- Test sağlayıcısı uyarısı sayfa başlığında (dar alanda "TEST").
- Ücretli oturum yine yalnız Garaj'daki onay kartından başlar; başka sayfada ses çubuğunda "Canlı testi hazırla" Garaj'a götürür.
- Görevler sayfası yalnız okur ve süzer (Tümü/Açık/Tamamlanan); düzenleme/silme arka uçta yok.
- Konuşmalar yalnız o oturumun metnidir; kaydedilmez, yeni oturumda temizlenir.
- Onay düğmesi "İzin ver" oldu ve başlık istenen "iznin" biçimini kullanır (arayüzün kalanı "siz" der).

## 8. R1'den korunanlar

Palet, yerel Inter (SIL OFL), orb, dalga formu ve animasyon maliyeti (çizim kodu değişmedi; ölçüm R1'de: boşta 0 kare, dinleme/konuşmada tek çekirdeğin yaklaşık %40'ı). Orb ve dalga video kayıtları yereldir: `.local/wp05c-r1/anim/`.

## 9. NOT_TESTED

Gerçek mikrofon ve gerçek sesle sayfa değiştirme; GPT-Realtime ve GPT-Live (delegation dahil) oturumları ve Garaj'daki ücretli onay kartının yeni yerleşimdeki görünümü; canlı duygu tahmini satırı; ekran okuyucu ve baştan sona klavye gezisi (ad/rol, odak ve Ctrl+B otomatik testle); gerçek Windows %200 ölçeklemesi; yeni installer (onaydan önce üretilmedi).
