# WP-05C — Premium Monochrome: görsel kalite raporu

**Tarih:** 2026-11-26 · **Durum:** kullanıcı görsel onayı bekliyor; **PR onaysız merge edilmez.**

Bu karar, önceki dokümanlardaki mavi/lacivert vurgu önerilerinin **tamamının yerine geçer** (`WP05A_DESIGN_SYSTEM.md` §4 geçersiz).

## 1. Ekran görüntüleri

Masaüstü: **paketli Tauri uygulaması** (WebView2), test kimlikli derleme (kasa yok, ücretli sağlayıcı yok), ücretsiz sahte sağlayıcı. Onay kartı, SQLite görevi, bildirim ve yanıt sesi gerçek uygulama davranışıdır; mikrofon açılmadı. Testte aynı görev adı birden çok görünür: test profili önceki koşuların görevlerini saklar. Web: `apps/web` üretim derlemesi, başsız Edge; veriler örnektir.

- ![Dashboard](wp05c/1-dashboard.png)
- ![Splash, onboarding, model, ayarlar](wp05c/2-screens.png)
- ![Küçük pencere ve %200 ölçek](wp05c/3-small-windows.png)
- ![Web demo](wp05c/4-web-demo.png)

## 2. Palet

Kaynak: `packages/ui/src/styles/tokens.css`. İstenen başlangıç değerleri kullanıldı; iki kontrast düzeltmesi:

| Token | İstenen | Kullanılan | Neden |
|---|---|---|---|
| koyu muted text | `#858585` | `#919191` | yükseltilmiş yüzeyde 4,5:1 altında kalıyordu |
| kontrol sınırı (`--input`) | border ile aynı | koyu `#6e6e6e`, açık `#8a8a8a` | giriş ve çerçeveli düğmede 3:1 |

Dekoratif sınır istenen değerlerde (`#383838` / `#d4d4d4`).

**Renk yalnız anlam taşıdığında:** hata/tehlike (kırmızı), önemli uyarı (amber; ör. "TEST sağlayıcısı"). Her ikisi ikon veya metinle birlikte. Başarı nötr onay işaretidir. "Oturumu bitir" tehlikeli bir eylem olmadığı için kırmızı **değil**.

## 3. Ölçülen denetim (VERIFIED)

`scripts/windows/ui_walk.py` her görüntüde her öğenin hesaplanmış renklerini, metin kontrastını, taşmayı ve ses çubuğunun örtülüp örtülmediğini denetler.

| Kontrol | Masaüstü (28 görüntü, 2.777 öğe) | Web |
|---|---|---|
| Semantik olmayan doygun renk | 0 | 0 |
| AA altı etkin metin | 0 (en düşük 5,04:1) | 0 (en düşük 5,74:1) |
| Ekran dışına taşma / yatay kaydırma | 0 | 0 |
| Ses çubuğu örtülü veya erişilemez | 0 | 0 |
| CSP ihlali (paketli) | 0 | — |

Paketli CSP lab'ı (`csp_probe.py`): ihlal 0, nonce'suz stil engellendi, diyalog/Select/Popover/ScrollArea/Toast geçti, kasa ve runtime yalıtılmış.

Piksel düzeyinde web görüntülerinde metin kenarlarında renkli noktalar vardır: ClearType alt piksel yumuşatması, tasarım rengi değil.

Koruma testleri: token dosyasında semantik olanlar dışında gri olmayan renk veya gradient eklenemez; eski `--kw-*` renkleri üzerine yazılmıştır.

## 4. Bulunup düzeltilenler

Dar pencere + %200'de ses çubuğunun yan panelin altında kalması; sahte sağlayıcı rozetinin tam genişliğe yayılması; bildirimin duygu kartını örtmesi; uzun onay etiketinin kutunun altına kayması; yanıt sesi çalarken orb'un "Dinliyorum"da kalması.

## 5. Davranış değişiklikleri

- **Ses oturumu ekranların üstüne taşındı.** Ayarlar'a geçmek veya tema değiştirmek artık mikrofonu kapatmaz; başlıkta "Mikrofon açık" / "Oturum sürüyor" görünür. Oturum mikrofonu kullanırken Ayarlar'daki seviye testi kapalıdır (ikinci yakalama yok). Hoparlör değişikliği canlı ekrana dönünce uygulanır; mikrofon cihazı değişikliği mikrofon kapatılıp açılınca.
- Orb ve waveform, oynatma sürerken konuşma durumunu gösterir (yalnız görsel; runtime durumu değişmez).
- Doğrulanmış her görev kaydında bir bildirim. Asistanın sözü başarı sayılmaz.
- Görev, etkinlik ve transkript sekmelidir; onay kartı sekmelerin dışında, her zaman görünür.

## 6. Sapmalar ve sınırlar

- **Orb, ElevenLabs'ın shader'ı değil:** onlarınki dışarıdan doku indiriyor ve ikinci bir WebGL bağlamı açıyor. Durum adları onlardan, çizim Relay'in (2D canvas). Waveform ve konuşma yerleşimi ElevenLabs UI'dan (MIT) uyarlandı; mikrofona dokunmaz. ElevenLabs paketi/SDK'sı eklenmedi.
- Listedeki **Sheet, Sidebar, Switch, Slider, Input, Card** bileşenleri eklenmedi: bu ekranlarda kullanılmıyorlar.
- **Inter yazı tipi paketlenmedi**; sistem yazı tipi (Segoe UI) kullanılır. İngilizce arayüz yok.
- Ayarlar düzeni aynı (stili yenilendi); "OpenAI" altında ikinci başlık gibi eski yapı tekrarları duruyor.
- Sahne yer tutucudur; araç kontrol alanı boş bırakıldı.
- Dashboard sunum bileşenleri `packages/ui` içinde; `packages/app` açılmadı.

## 7. NOT_TESTED

Gerçek mikrofonla konuşurken orb/waveform; GPT-Realtime ve GPT-Live oturumları; duygu göstergesinin canlı tahminle görünümü; gerçek %200 Windows ölçeklemesi (ölçek, tarayıcı aygıt metrikleriyle taklit edildi); ekran okuyucu; yeni installer (onaydan önce üretilmedi).
