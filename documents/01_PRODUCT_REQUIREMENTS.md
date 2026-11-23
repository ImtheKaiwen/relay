# 01 — Ürün gereksinimleri (PRD)

**Relay / v0.2-draft / 2026-11-23 / sahibi: ürün+teknik ekip / durum: tasarım**

## 1. Amaç ve başarı tanımı

Relay; kullanıcının Windows bilgisayarında, anlık Türkçe konuşmayı metin olarak gösteren, bir OpenAI ses oturumu üzerinden diyalog kuran ve **izinli** araç çağrıları yapabilen marka-nötr bir demo masaüstü uygulamasıdır. Birincil hedef, mevcut `kaiwen-gateway` ve `kaiwen-agent` kütüphanelerinin tek uygulamada uçtan uca entegre edilebildiğini kanıtlamaktır. Renault'a gösterilecek örneklerin tümü sentetik/önceden onaylı verilerle çalışır.

Başarı = “mikrofondan ses → canlı model → tool önerisi → Agent onayı/policy → tool sonucu → aynı oturumda sesli yanıt” akışının **tek gösterimde tekrarlanabilir** şekilde tamamlanması; ayrıca bağlantı ve izin hatalarında korumalı davranış.

## 2. Kullanıcı profili ve platform

- P0: Windows 11 x64; Windows 10 x64 yalnızca destek yaşam döngüsü/kurum politikası ve temiz cihaz testleri uygunsa hedeflenir. ARM64, macOS, Linux ilk demoda kapsam dışı.
- Normal kullanıcı haklarıyla kurulum/çalışma hedefi; yönetici izni gerektiren sistem operasyonları kapsam dışı.
- Kullanıcı kendi OpenAI API anahtarını sağlar; model erişimi, faturalandırma ve ağ izinleri kendi hesabına bağlıdır.
- İnternet gereklidir; yerel yapılacaklar listesi gibi işlevler offline kullanılabilir ama canlı sesli model offline çalışmaz.

## 3. MVP kapsamı ve öncelikler

| ID | Öncelik | Gereksinim | Kabul ölçütü |
|---|---|---|---|
| PRD-001 | P0 | Splash'te yalnız Relay yazısı ve kısa animasyon | Splash sonlanır, backend hatası ekranda kalıcı kilit oluşturmaz |
| PRD-002 | P0 | İlk çalıştırma onboarding: Welcome → yetenekler → teknoloji → API kurulum | İleri/Geri/Atla; ikinci açılışta tekrarlanmaz |
| PRD-003 | P0 | API key girişi, test, güvenli yerel saklama | Başarısız anahtar ayrı hata; key log/db/WebView storage'da yok |
| PRD-004 | P0 | Modeller için yetenek, erişim ve tahmini fiyat ekranı | Desteklenmeyen model seçilemez; fiyat kaynağı/tarihi gösterilir |
| PRD-005 | P0 | Gerçek zamanlı TR sesli konuşma | Connect, dinleme, cevap, kesme, stop, retry doğrulanır |
| PRD-006 | P0 | Kullanıcı/asistan metni ve live durumları | Deltalar doğru sırada; sonuçlaşmış metin net ayrılır |
| PRD-007 | P0 | Tools: tasks.add/list/complete | Model aracı çağırır; kalıcı SQLite sonucu kullanıcıya döner |
| PRD-008 | P0 | Windows known folders discover/open | OneDrive redirected Desktop dahil doğru bilinen konum kullanılır |
| PRD-009 | P0 | Allowlisted uygulamayı açma | Uygulama kimliği doğrulanır, keyfî exe yolu/arg kabul edilmez |
| PRD-010 | P0 | Tool izinlerini göster, onayla/reddet | Reddedilen işlem yan etki üretmez; onay yalnız tek isteğe bağlı |
| PRD-011 | P0 | Disconnect/recovery | Mikrofon ve output cleanup, güvenli restart, eski event'ler reddedilir |
| PRD-012 | P1 | Light/Dark/System, TR UI, reduced motion | Tüm ekranlar tek token sistemi ile çalışır |
| PRD-013 | P1 | Geçmiş ve ayarlar | Geçmiş opsiyonel; silme çalışır; ayarlardan model/key değişir |
| PRD-014 | P1 | Installer + no-Python/no-Docker çalışma | Temiz Windows profili; yalnız kurulum ve OpenAI key yeterli |
| PRD-015 | P2 | Docker kod sandbox yeteneği | Sadece kurulu/doğrulanmış engine; devre dışıyken bloke |

`P0` demo için zorunlu; `P1` dağıtım öncesi; `P2` sonraki sürüm. İsterse P1 tema/ayarlar P0 tanıtım demosuna alınabilir fakat M0 ses entegrasyonunu geciktirmemeli.

## 4. Ürün sınırları ve kapsam dışı

- Renault bayi/CRM/test sürüşü rezervasyon API entegrasyonu **yok**; gerçek araç verisi ve kurumsal logolar yalnız yazılı izinle.
- Gerçek çağrı merkezi/telefon, Verimor ve PSTN entegrasyonu **yok**.
- Autonomously executing arbitrary scripts, klavye/fare ile genel bilgisayar manipülasyonu, root/admin yetkileri **yok**.
- Sürekli ekran/mikrofon izleme, gizli dosya tarama, pasif arka plan dinlemesi **yok**.
- `Kaiwen Speech` yalnız ileriye dönük entegrasyon ihtimali olarak tanıtım ekranında açıkça belirtilir; hazır/entegre gösterilmez.
- Çoklu kullanıcı ve uzak sunucu mimarisi MVP kapsamında değil.

## 5. Temel kullanıcı senaryoları

### UC-01: İlk kurulum

Kullanıcı exe'yi açar → splash → tanıtım → “Bu demo şu an OpenAI kullanır” bilgisi → API key girişi → anahtar doğrulama → model listesi (destek/erişim/fiyat) → ses izni → ana ekran. Kaybedilen internet, hatalı key ve unsupported model ayrı durumlar olarak gösterilir.

### UC-02: Konuşma ve kesme

Kullanıcı “Merhaba” der → orb kullanıcının ses şiddetine tepki verir → transcript taslağı akar → model ses verirken asistan orb'u konuşma moduna geçer → kullanıcı araya girer → oynatım/üretim uygunsa iptal, yeni tur. Kesme yeteneği adapter'e göre test edilir; desteklenmeyen iptal davranışı UI'da yanlış temsil edilmez.

### UC-03: Yapılacaklar

“Yarın Renault sunumu hazırlamam gerektiğini ekle” → tool parametreleri doğrulanır → ürün politikasına göre basit yerel görev eklemesi çalışır → sonuç DB'de bulunur → asistan sonucu seslendirir. Tarih çözümleme cihazın zaman dilimini kullanır; belirsiz saatlerde soru sorulur.

### UC-04: Windows uygulaması/dosyası açma

“Not Defteri'ni aç” → `apps.catalog` içinde kesin kayıt → policy → gerekirse onay → Rust native launcher → sonuç raporu. “Masaüstümü aç” → Windows known-folder API → onay → Explorer açılır. Dosya içeriği otomatik OpenAI'ye iletilmez.

### UC-05: Renault demo akışı

1. Onaylı ve sentetik araç açıklaması sorulur (demo content tool).
2. Görev listesine test sürüşü takip görevi eklenir.
3. Sentetik sunum dosyasını açma için onay kartı gösterilir.
4. Modelin sesi kesilir ve yeni soru cevaplanır.

**Kabul:** Dört sahne tekrarlanabilir; gerçek Renault servisi veya müşteri verisi gerektirmez.

## 6. İşlevsel olmayan gereksinimler

- **Güvenlik:** least privilege, fail closed, credential protection, yalnız gerekli Windows erişimi; bk. 04.
- **Performans:** ses yolunda non-blocking, bounded buffers, ölçüm bazlı hedefler; bk. 07.
- **Kurulum:** sidecar binariyası ürünle paketli; Docker/Python kullanıcıdan istenmez; bk. 06.
- **Kullanılabilirlik:** klavye erişimi, mikrofon durum göstergesi, ekran okuyucu etiketleri, TR metinler, azaltılmış hareket.
- **Maliyet:** oturum başlatmadan önce seçili model fiyatı, doğrulanma tarihi, tahmin yöntemi; kullanıcı onayladığında maliyet doğabilir.
- **Gizlilik:** kayıt ve geçmiş varsayılan kapalı; OpenAI'ye işlenecek veri aktarımı açık anlatılır.

## 7. Kabul kapıları

- **K1:** Fake provider ve fake tools ile event/approval akışı.
- **K2:** Gerçek OpenAI + Gateway → Agent → tool → aynı ses oturumu canlı smoke.
- **K3:** İzin reddi, replay ve wrong-target saldırıları sıfır side effect.
- **K4:** Temiz Windows kullanıcı profilinde installer, API key girişi, ses, OneDrive redirected Desktop testi.
- **K5:** Yanıt gecikmesi, belleği, CPU, ses kesme ve ayrılma senaryolarında ölçülmüş rapor.

## 8. Açık ürün kararları

- “Her araçta izin iste” mi, yoksa düşük riskli görev ekleme otomatik mi? Varsayılan öneri: görev eklemeyi politikayla sınırlandır; OS eylemlerinde açık onay.
- Kurumsal ağ proxy kısıtları ve model/provider erişim matrisi.
- Renault demoda kullanılacak sentetik veri, marka görselleri ve fikri mülkiyet onayları.
- Fiyat katalog güncellemesi için sorumlu ve versiyonlama politikası.

**İlgili belgeler:** 02 mimari, 04 güvenlik, 05 ekranlar, 08 plan.

## 9. v0.2 — Yerel duygu analizi gereksinimleri (23.11.2026)

**Ürün kararı:** Arkadaş tarafından geliştirilmiş duygu sınıflandırıcı model Relay installer'ına *isteğe bağlı yerel bileşen* olarak eklenebilir. Modelin formatı, lisansı, sınıfları, eğitim/test verisi, teknik kalitesi ve Windows CPU performansı henüz bilinmiyor. Bu belge modelin varlığını kesinleşmiş bir entegrasyon olarak sunmaz. Duygu sınıflandırması, insanın içsel duygusunun doğrulanmış tespiti değildir; arayüzde **“Tahmini ses tonu”** denmelidir.

### 9.1 Kullanım modları

| Mod | Kullanıcıya görünen davranış | OpenAI'ye ek duygu sinyali | Varsayılan |
|---|---|---|---|
| `off` | Duygu motoru çalışmaz; normal konuşma | Hayır | **İlk kurulumda, açık opt-in alınana kadar** |
| `visual_only` | Seste sınıflandırılmış tahmin + kararsız/belirsiz durumu | Hayır | Açık onaydan sonra önerilen ilk demo modu |
| `adaptive` | Görsel analiz + güvenilir ve güncel tahminle yanıt tonuna yumuşak yönlendirme | **Evet, açık ikinci izinle** | Ancak M-EM4 uyumluluk ve kalite kanıtından sonra |

Sesin OpenAI'ye gönderilmesiyle, **yerel duygu etiketinin ayrıca OpenAI'ye gönderilmesi** farklı veri aktarımlarıdır. Tanıtım ve ayarlar bu ayrımı açıklar. API key olmadan yerel `visual_only` denemesi yapılabilir; canlı ses görüşmesi internet ve OpenAI erişimi ister. UI'da kullanıcı her iki veri akışını kontrol eder.

### 9.2 Yeni gereksinimler

| ID | Öncelik | Gereksinim | Ölçülebilir kabul |
|---|---|---|---|
| PRD-EM-001 | P0 | Duygu modeline ait lisans/IP ve redistribüsyon onayı alınır | Dağıtım sahibi, sürüm, lisans/izin yazılı ve model SHA-256 manifestte |
| PRD-EM-002 | P0 | Modelin giriş/çıkış sözleşmesi keşfi | Örnek veride sample rate/segment/etiket/sınıf sırası ve skor semantiği belgeli |
| PRD-EM-003 | P0 | Model çevrimdışı ve CPU üzerinde inference yapar | Referans Windows cihazında tekrar üretilebilir smoke + ölçümler |
| PRD-EM-004 | P0 | Mikrofon sesi ana konuşma akışını engellemeyen ikinci hatta ulaşır | Emotion worker yavaş/kapalı/çökmüş olsa bile voice/tool çağrıları sürer |
| PRD-EM-005 | P0 | Kullanıcı duygu analizini açabilir/kapatabilir | Kapalı durumda analiz başlamaz, tampon temizlenir, UI “kapalı” gösterir |
| PRD-EM-006 | P0 | Gerçek zamanlı görsel duygu sonucu ve belirsizlik | Tahmin kaynağı/yaşı görünür; sessizlik ve düşük güvende `belirsiz` |
| PRD-EM-007 | P1 | Adaptif yanıt modu | Bağlam yalnız açık onayla, eşiği ve süre koşulunu geçerse, turn-boundary'de eklenir |
| PRD-EM-008 | P0 | Installer ile model + runtime taşıma | Temiz normal kullanıcı Windows x64'te model otomatik kurulup yerel yüklenir |
| PRD-EM-009 | P0 | Duygu verisi kayıt politikası | Ham ses ve sonuçların geçmişi varsayılan kaydedilmez; silme/opt-out testleri |
| PRD-EM-010 | P0 | Model çöküşü, dosya bozulması ve bulunamaması | Sesli asistan çalışır; emotion durumu unavailable/degraded; secret sızıntısı yok |
| PRD-EM-011 | P1 | Bias / alan testi | Türkçe, farklı konuşmacılar, sessizlik, gürültü, farklı cihazlarda önceden tanımlı değerlendirme raporu |
| PRD-EM-012 | P1 | Kod/supply-chain güvenliği | Güvenilmeyen serialized checkpoint yüklenmez; imzalı/hashli, sürümü sabit model paketi |

### 9.3 Ürün demo akışı — duygu sahnesi

1. Duygu analizi için açık kullanıcı tercihi gösterilir. Önce `visual_only` etkinleştirilir.
2. Kullanıcı farklı tonlarda örnek cümleler söyler; UI yalnız **tahmini** sonucu (ya da “belirsiz”) gösterir. Modelin etiketleri doğrulanmadan “mutlu/öfkeli” sabit etiketler tasarıma bağlanmaz.
3. Sesli sohbet kesintisiz devam eder; tool görev ekleme çalışır. Worker kontrollü durdurulunca sesli sohbet **bozulmaz**.
4. `adaptive` özelliği demo için doğrulanırsa ayrıca açılır ve **aynı senaryo** görsel-only ile karşılaştırılır. Etki gösterilemiyorsa adaptif özellik kapalı kalır; sonuçlar abartılmaz.

### 9.4 Veri, etik ve kapsam sınırları

- Duygu tahmini **tıbbi/psikolojik tanı**, niyet, karakter, dürüstlük, çalışan performansı veya işe alım ölçütü değildir. Böyle kullanımlar kapsam dışıdır.
- Gizli/pasif mikrofon dinlemesi, çalışanları gözlemlemek için sessiz analiz, duygunun kişiye ait kalıcı profil olarak saklanması yok.
- Model hatalı olabilir; arayüz kullanıcıyı “sinirlisin” diye kesin yargılamaz. Duygu modundan bağımsız “araç izni” kuralları değişmez; duygu tahmini hiçbir zaman yetki vermez.
- Arkadaşın modeli açıkça dağıtılamıyorsa model ZIP/installer'a konmaz; uygun hukuki izin veya güvenilir alternatif beklenir.

**Yeni ana referans:** [09 — Emotion Engine](09_EMOTION_ENGINE.md). Mevcut `PRD-001`–`PRD-015` gereksinimleri geçerliliğini korur; yukarıdaki satırlar ilavedir.
