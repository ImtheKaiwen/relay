# 05 — UI/UX, ekran akışları ve animasyon sistemi

**Relay / v0.2-draft / 2026-11-23 / statü: tasarım hedefi, görseller henüz üretilmedi**

## 1. Tasarım kimliği

Relay kurumsal ve marka-nötr bir demo: sade, beyaz/siyah ağırlıklı, tipografi öncelikli, minimum görsel kalabalık. `kaiwen-design` token/bileşenleri teknik altyapı olarak kullanılabilir; **Kaiwen adı, logosu, maskotu UI'da görünmez**. OpenAI arayüzlerinin birebir kopyası veya özel varlıkları da kullanılmaz.

Design system: semantic CSS variables (`--kw-*` veya ürün içinde eşlenen tokenlar), `Light/Dark/System`, azaltılmış hareket, erişilebilir kontrast, klavye navigasyonu, küçük Windows laptop ekranları (ör. 1366×768). Mavi/soğuk ton yalnız voice orb gibi anlamlı bölgede; genel UI neredeyse monokrom.

> **WP-05C güncellemesi (2026-11-26, görsel onay bekliyor):** palet tümüyle siyah/beyaz/gridir (aşağıdaki mavi vurgu geçersiz). Ana ekran artık daraltılabilir kenar çubuğu, sayfalar (Garaj, Görevler, Konuşmalar, Etkinlik, Ayarlar), isteğe bağlı transkript paneli, her sayfada ses çubuğu ve global onay kartından oluşur. Güncel yerleşim: `WP05C_VISUAL_QUALITY.md`.

## 2. Ekran haritası

```text
Launch
  └── Splash (yazı: RELAY, logo yok)
       ├── İlk kullanım → Onboarding [Welcome → Capabilities → Technology]
       │    └── API Key → Validate → Model & Voice → Microphone Permission
       │          └── Main Live Screen
       └── Sonraki kullanım → Main Live Screen
                  ├── Voice Session
                  ├── Transcript / Tool activity
                  ├── Approval Modal/Panel
                  ├── Tasks Panel
                  ├── Settings (key/model/voice/theme/privacy)
                  └── Recovery/Error State
```

Onboarding `Atla`, yalnız tanıtım slaytlarını atlar; API key/model gibi zorunlu kurulum adımlarını atlamaz. Ana ekran offline durumda da açılabilir; canlı konuşma başlatılmaz. Kullanıcı key'i silmişse setup'a döner.

## 3. Ekran ayrıntıları

### S0 — Splash

- Küçük centered Tauri pencere; arka plan açık yüzey. Ortada yalnız `Relay` yazısı; 300–700 ms gibi kısa hareket hedefi (ölçüme göre). Logo zorunlu değil.
- Splash görünürken sidecar health/boot hazırlığı; readiness bekleme yüzünden süresiz kilitlenme yok. Başlatma uzun sürerse ana pencerede progress/error görülsün.
- Screen-reader ve reduced motion fallback: yazı statik.

### S1 — Welcome / onboarding

- İlk açılışta tamamen beyaz/ivory arka plan, belirgin büyük başlık ve kısa metin.
- 3-4 sayfalık kararlı sırada İleri/Geri/Atla; nokta göstergeleri; kullanıcı sayfaları tekrarlayabilir.
- Örnek kopya:
  - **Karşınızda Relay.** Sesinizle konuşun, görevlerinizi yönetin.
  - **Söyleyin, birlikte tamamlayın.** Yapılacaklar, yerel uygulamalar ve izin kontrollü işlemler.
  - **Şu anda OpenAI ile çalışır.** Gelecekte Kaiwen Speech entegrasyonu değerlendirilmektedir; henüz uygulamada değildir.
- Yeteneği olduğundan fazla gösteren cümle yok: “Bilgisayarınızdaki her şeyi kontrol eder” yasak.

### S2 — API key

- Maskelenmiş key input; yapıştırma; göster/gizle yalnız kullanıcı eylemi; test bağlantısı; sil/değiştir.
- Gizlilik metni: key OS vault'ta saklanır; ses ve prompt OpenAI'ye iletilir; geçmiş varsayılan kapalı.
- Hata durumları ayrı: invalid key, permission/billing problem, network/proxy, provider unknown, timeout. Gerçek key hiçbir hata detayında görünmez.
- Input field `password` pattern, auto-complete ve clipboard politika incelemesi.

### S3 — Model ve maliyet

- `ModelCatalogEntry`: model ID, provider transport, capability list (audio in/out, tool calling, transcription, interruption), `availability_verified_at`, pricing source/update.
- Kullanıcı için sade karşılaştırma: **Model adı**, **konuşma profili**, **ücretlendirme şekli**, **örnek kullanım hesaplama yöntemi**, **hesapta erişilebilir mi?**
- Realtime token fiyatları ile GPT-Live süre fiyatları tek ölçeğe zorlanmaz. Tahminler girdiye/çıktıya ve aktif süreye göre değişir; fatura garantisi değildir.
- Model listesi UI'da statik sabitlenmez; doğrulanmış signed/versioned catalog. Adapter tarafından desteklenmeyen model disabled gösterilir. Model seçimi sırasında eski ses oturumu varsa kontrollü kapanır/yeniden bağlanır.
- Mikrofon, ses çıkışı, dil ve gerektiğinde voice seçimi. Seçim kaydetmeden önce kısa test.

### S4 — Main / Live

Ana pencere en sade şekilde:

```text
┌──────────────────────────────────────────────────────────────┐
│ Relay                      Model ▼             ⚙ Ayarlar     │
├──────────────────────────────────────────────────────────────┤
│                     (Canlı ses orb'u)                        │
│                  Dinliyorum / Konuşuyorum                    │
│                                                              │
│ Sen   "Yarınki sunumu görevlerime ekle."                      │
│ Relay "Tamam, ekledim."                                      │
│                                                              │
│ Araç aktivitesi / izin kartları / görevler                  │
├──────────────────────────────────────────────────────────────┤
│ Mikrofon  ·  Yazı görünümü  ·  Oturumu bitir    Bağlı ✓       │
└──────────────────────────────────────────────────────────────┘
```

- Kullanıcı ve asistan transcript'leri ayrı satır; delta (geçici) ve final (kesinleşmiş) görsel olarak ayrılır.
- Mikrofon açma/kapama ve oturum durdurma her zaman görünür.
- Tool sırasında “Kontrol ediliyor”, “İzin bekliyor”, “Tamamlandı / Reddedildi” açıklamaları; ham Python traceback kullanıcıya gösterilmez.
- Model seçimi kısa dropdown'da olabilir ancak aktif görüşme ortasında key/model change güvenli oturum restart gerektirir.

### S5 — Approval

- Ana ekran üstünde erişilebilir modal veya sağ panel; fokus modal içinde tutulur, ESC/deny davranışı net.
- Görünür hedefin tamamı, eylem adı, risk, süre, **Yalnız bu kez izin ver** ve **Reddet**.
- Onay süresi dolduğunda kart geri alınır; kullanıcıya işlem yürütülmediği söylenir.
- UI click tek başına başarı değildir; `approval.resolved` event'i gelmeden “işlem yapıldı” yazılmaz.

### S6 — Settings

- `General`: Windows ile otomatik başlatma (MVP default off), varsayılan dil, reduced motion.
- `Appearance`: Light/Dark/System; tüm bileşenler aynı semantic token.
- `Voice & Models`: mikrofon, hoparlör, model, ses, output volume, reconnect policy.
- `OpenAI`: key değiştir/sil, kullanım ve fiyat açıklaması; key son karakterleri dahil gösterme politikası denetlenir.
- `Privacy`: geçmiş aç/kapat, silme, raw audio kayıt yok açıklaması, provider privacy link.
- `Tools & Permissions`: etkin araçlar, izin geçmişi (minimal), sandbox readiness (yalnız opsiyonel).
- `Diagnostics`: redacted log export ve provider/sidecar bağlantı durumu (kullanıcı açıkça seçerse).

### S7 — Recovery

- `Microphone denied`: OS permission ayarlarına rehber ve yeniden dene.
- `API key invalid`: setup'a geri dön.
- `Provider unavailable`: oturumu sonlandır, tekrar bağlan seçeneği.
- `Python sidecar crashed`: özet hata ve sınırlı yeniden başlatma.
- `Sandbox missing`: yalnız sandbox eylemini devre dışı bırak; normal konuşmayı bozma.
- `No network`: görev listesi offline, ses kapalı.

## 4. Voice orb hareket sistemi

Beş görsel durum: `idle` sakin küre; `listening` mikrofondan RMS/ses enerjisiyle genişler; `thinking` yumuşak ritim; `speaking` çıktı enerjisine göre hareket; `approval_pending` sakinleşir/paused. `error/disconnected` gerçek durumdan türetilir.

- Görsel update rate 30–60 FPS hedef; RMS değerleri 10–30 Hz'de filtrelenip interpolasyonla render edilir. Mic audio sample'ları React render döngüsüne sokulmaz.
- WebGL zorunlu değil; ilk sürüm CSS transform + SVG/canvas ile başlanabilir. Fazladan GPU shader/blur kullanımı performans ölçülmeden eklenmez.
- İki farklı genlik kaynağı aynı anda karıştırılmaz: user mic vs assistant playback ayrı. Barge-in asistan output event'ini anında invalidate eder.
- `prefers-reduced-motion` → statik/düşük hareket; kritik durum mutlaka metin/ikonla da görünür.
- İlk yüklemede güçlü flashing/pulsating yok; WCAG kontrast ve hareket tercihleri test edilir.

## 5. Tema tokenları ve bileşenler

| Semantic role | Light örnek | Dark örnek | Not |
|---|---|---|---|
| `surface.canvas` | `#FAFAF9` | `#111111` | başlangıç referansı |
| `surface.default` | `#FFFFFF` | `#1A1A1A` | kart/sheet |
| `text.primary` | `#191919` | `#F5F5F4` | erişilebilirlik testi şart |
| `text.secondary` | `#5F5F5D` | `#B8B8B5` | tüm zemin eşleşmeleri test |
| `border.subtle` | `#E8E8E6` | `#363636` | sınırlar |
| `voice.accent` | özgün mavi varyant | özgün mavi varyant | orb dışında sınırlı |

Renkler **başlangıç referansı**, WCAG 2.2 AA kontrast doğrulaması yapılmadan final kabul edilmez. Şirket isterse ürün ismi ve accent override tek konfigürasyondan güncellenebilir. Harici font lisansı doğrulanır.

## 6. Erişilebilirlik ve responsive

Keyboard tab order, visible focus, ESC semantics, screen-reader live regions, `aria-label`, minimum hit targets, reduced motion, high DPI / 125–200% scaling, uzun TR metin ve Unicode, pencere küçülürken transcript scroll koruması. Mikrofonun kapalı olma durumu yalnız renk ile iletilmez.

## 7. Tasarım testleri

- Ekran matrisi: first-run/returning, key valid/invalid, model disabled, connecting/listening/speaking/approval/error, light/dark/system, reduced motion.
- Snapshot/visual regression: Windows WebView2 sabit referans; font mismatch toleransı not edilir.
- Kullanılabilirlik: “nasıl durduracağım?”, “hangi dosyayı açacak?”, “konuşmam kaydediliyor mu?” sorularının cevabı ekranda bulunmalı.

**İlgili belgeler:** 01 gereksinimler, 03 eventler, 04 güvenlik, 07 test.

## 8. v0.2 — Emotion UX, animasyon ve onboarding

**Yeni ürün ilkesi:** Duygu motoru asistanın ayrı bir yardımcı sinyalidir; kullanıcıya gösterim her zaman “**Tahmini ses tonu**” şeklindedir. Model hata yaptığında kullanıcıya kesin psikolojik hüküm verilmez. Relay orb'unun esas anlamı mikrofondan/assistant çıkışından gelen canlı ses seviyesidir; **orb rengi veya büyüklüğü kişiyi otomatik duygu sınıfına indirgememeli.**

### 8.1 Yeni onboarding adımı (S1.5 — Emotion Setup)

İlk kurulum sırası: **Splash → Welcome → özellikler/teknoloji → Duygu Analizi Bilgilendirmesi → OpenAI key → Model/Maliyet → Ana ekran**. Duygu ekranındaki `Atla` seçimi `off` anlamına gelir, örtük izin vermez.

- Başlık: “Ses tonunuzu yerel olarak analiz edin”
- Açıklama: “Relay, cihazınızda çalışan bir model aracılığıyla konuşmanızdaki ses tonu örüntüleri hakkında tahminler gösterebilir. Bu sonuçlar kesin duygu tespiti değildir.”
- Anahtar 1: “Tahmini ses tonunu göster (yerel)” — default `off`.
- Anahtar 2: “Yanıtların üslubunu uyarlamak için seçilmiş tahminleri OpenAI ile paylaş” — default `off`; yalnız birinci anahtar açıksa, model/provider uyum kapısından geçmişse etkinleştirilebilir.
- “Bu modeli kim geliştirdi?” bölümünde doğrulanmış model sahibi, sürüm ve lisans/demoda kullanım bildirimi; bilinmiyorsa iddia yok.
- “Sonradan Ayarlar > Gizlilik ve Duygu Analizi'nden değiştirebilirsiniz.”

### 8.2 Ana ekran — emotion indicator (S4 alt bileşeni)

| Durum | Görünüm | Erişilebilir açıklama |
|---|---|---|
| `off` | Etiket gizli veya “Duygu analizi kapalı” | Analiz yürütülmüyor |
| `loading` | Küçük spinner; canlı ses normal devam eder | Model yükleniyor |
| `listening` | “Ses örneği bekleniyor” | Yeterli ses yok |
| `estimated` | Örn. “Tahmini ses tonu: Nötr” + isteğe bağlı skor tipi | Sınıflandırıcı sonucu; doğrulanmış olgu değil |
| `uncertain` | “Belirsiz / yeterli kanıt yok” | Ses seviyesi düşük/güven belirsiz |
| `degraded` | “Analiz geçici kullanılamıyor” + yeniden dene | Görüşme devam eder |
| `adaptive` | İnce bilgi: “Yanıt üslubu bu tahminden etkilenebilir” | OpenAI'ye seçilmiş sinyal gidebilir |

Skor sayısı kullanıcıyı yanıltmamalı: `confidence_kind=uncalibrated_model_score` ise `%87 doğru` denmez; “model skoru” veya skor gizleme seçilir. Kalibrasyon yoksa tercihen numeric confidence hiç gösterilmez. UI'da sonuçlar saniyede 60 kez değişmez; öneri 2–4 Hz **görsel üst limit**, stabil/hysteresis sonrası güncelleme. Bu hız gereksinimi model inference window/stride ile yeniden kalibre edilir.

### 8.3 Ayarlar ve izin yönetimi

- Ayarlar > **Duygu Analizi**: Kapalı / Yalnız göster / Adaptif cevap; model sağlık durumu, model sürümü, açıklayıcı veri akışı, rızayı geri çekme.
- Ayarlar > **Gizlilik**: “Ses OpenAI'ye canlı yanıt için iletilir” ve “yerel emotion analizinden çıkan etiketlerin paylaşımı” ayrı açıklanır; artık gönderilmiş veri geri alınamaz.
- Görüşme sırasında küçültülmüş bir `emotion.status` göstergesi; ekranda tool approval modalı açılınca duygu göstergesi onu örtmez.
- Yeni model seçilince provider capability `adaptive_context_supported` değilse adaptif seçenek devre dışı kalır ve gerekçe gösterilir.

### 8.4 Orb / motion sözleşmesi

- `user_speaking`: mikrofona dayalı normalize edilmiş RMS/peak ile yumuşak scale, erişilebilir motion fallback.
- `assistant_speaking`: gerçek çıkış sesinin amplitude envelope'u; kullanıcı sesiyle karıştırma.
- `emotion`: orb'un *ana* rengini her tahminde değiştirme. Opsiyonel küçük dış halka/indikator, yalnız stabil etiket ve kullanıcı açık tercihi varsa.
- `thinking`, `permission_pending`, `reconnecting`, `stopped`: sabit tasarım tokenları; `prefers-reduced-motion` azaltılmış animasyonla aynı bilgiyi korur.
- Frame rendering sadece CSS transform/opacity; inference/UI state değişimi her audio frame'de React re-render tetiklemez.

### 8.5 Ekran kabul senaryoları

- İlk onboarding’de iki consent de kapalı; `Atla` → kapalı.
- `visual_only` modunda model çalışır, UI tahmini gösterir, OpenAI'ye ayrı emotion bağlamı gitmez.
- Kullanıcı `adaptive` açıp sonra kapatır → bundan sonraki hiçbir turda emotion context gönderilmez; durum açıkça anlaşılır.
- Model yok, hash bozuk, sınıf belirsiz, birden çok konuşmacı → UI crash değil açıklayıcı durum.
- Açık/koyu sistem tema, TR uzun etiket, klavye/screen-reader, reduced motion ve farklı DPI'da görünüm bozulmaz.

**Referans:** [09 — Emotion Engine](09_EMOTION_ENGINE.md), [04 — Gizlilik](04_SECURITY_AND_PRIVACY.md).
