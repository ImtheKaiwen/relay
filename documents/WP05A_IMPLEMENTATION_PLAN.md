# WP-05A — Uygulama planı ve sonuç soruları

**Tarih:** 2026-11-26 · Tamamı **PROPOSED**. WP-05B kullanıcı onayı olmadan başlamaz.

## 0. Başlamadan verilmesi gereken kararlar

| # | Karar | Neyi bloke eder | Öneri |
|---|---|---|---|
| K1 | Bugatti modelinin kaynağı/lisansı; yoksa başka model | WP-05D | indirme sayfası + lisans metni; yoksa lisanslı veya markasız model |
| K2 | Marka-nötr kuralı değişiyor mu (Bugatti adı/arması) | WP-05C görsel dil, 05D | yazılı karar, PRD güncellemesi |
| K3 | CSP: nonce mı `'unsafe-inline'` stil mi | WP-05B | önce nonce denemesi |
| K4 | Araç eylemlerinin onaysız yürütülmesi | WP-05F | evet, §5 koşullarıyla |
| K5 | GPT-Live araç komutu sınırı/maliyeti | WP-05F | önce `gpt-realtime` |

## 1. Sıra ve bağımlılıklar

`05B → 05C → 05D → 05F`; `05E`, 05C'den sonra başlayabilir (3D yoksa yer tutucuyla). 05D, K1'e bağlı; K1 gecikirse yer tutucu araçla ilerler.

### WP-05B — Temel: paketler, tema, shadcn, CSP

Kapsam: `packages/ui` ve `packages/app` ayrımı (davranışsız taşıma); Tailwind 4 + shadcn (Radix); tek token sistemi ve açık/koyu; CSP deneyi; `en.ts` iskeleti ve sabit metinlerin taşınması; `LiveSession` mantık/görünüm ayrımı (görünüm aynı kalır).

Kabul: mevcut Python/frontend/Rust testleri ve CI 7/7 yeşil; frontend testleri azalmaz; **paketli** build'de Dialog, Select, Scroll Area, Sonner CSP ihlalsiz; mikrofon, transkript, onay, görev, duygu davranışı aynı (kullanıcı gerçek testi); `getUserMedia` yalnız `shared/audio`'da; tercih anahtarları korunur; yeni Tauri izni yok.

### WP-05C — Ana ekran ve ses deneyimi

Kapsam: yeni düzen (3D yerine yer tutucu), orb durumları, voice-button/conversation/message uyarlaması, sağ panel, onboarding/ayarlar/recovery/toast/boş-yükleniyor durumları, klavye ve ekran okuyucu.

Kabul: orb eşlemesi tablo testli; onay kartı her düzende görünür, ESC=ret; ücretli onay ve duygu uyarıları gizlenmiyor; 960×640 ve %200 DPI'da taşma yok; kontrast AA (uygulamada ölçülür); ses karesi başına React render yok; `@elevenlabs/react` yok.

### WP-05D — 3D araç (K1, K2)

Kapsam: Blender hazırlığı (ayrı çıktı), GLB, `packages/vehicle` durum makinesi, sahne, kamera, kapı/kaput/far, yedek ve context-loss.

Kabul: orijinal dosya hash'i değişmez; GLB ≤ 8 MB, draw call ≤ 30; kapı/kaput doğru yönde (glTF sonrası doğrulanır); fare ve klavye aynı eylem yolu; Intel UHD'de ≥ 30 fps ve boşta sürekli kare yok **ölçüm raporuyla**; 3D açık/kapalı ses karşılaştırmasında düşen kare artışı yok; model git'te yok, CI modelsiz yeşil.

### WP-05E — Web demo

Kapsam: `apps/web`, `DemoHostClient`, senaryolu olaylar, `pnpm dev:web`, yer tutucu/yerel GLB.

Kabul: temiz klonda `pnpm install` + `pnpm dev:web` anahtarsız açılır; "DEMO" etiketi kalıcı; ağ trafiği yalnız localhost; anahtar alanı yok; masaüstü davranışı değişmez. Tam yerel runtime modu **ayrı** güvenlik tasarımıyla sonraya.

### WP-05F — Sesli araç kontrolü (K4, K5)

Kapsam: `vehicle.*` araçları, `vehicle.command`/`vehicle.ack` sözleşmesi, izin ve ayar anahtarı, hız sınırı, talimat güncellemeleri.

Kabul: mock Gateway + gerçek Agent testleri (onaysız ama izinli; ayar kapalıyken araç bildirilmez; ack yoksa başarısız; eski ack yok sayılır; tekrar çağrı tek etki); `tasks.add` onayı değişmez; gerçek kullanıcı testi `gpt-realtime` (ve açılırsa GPT-Live) ile; gecikme ölçülür.

## 2. İlk iş paketi önerisi: WP-05B

Neden: en büyük belirsizlik (CSP) ve en büyük göç riski (`LiveSession`) burada; lisans kararına bağlı değil; sonraki tüm paketlerin zemini. İlk adımı: paketli build'de bir Dialog + Select + Scroll Area ile CSP denemesi.

## 3. Sorular ve cevaplar

1. **Bugatti modeli web için uygun mu?** Geometri evet (≈93 bin üçgen); mevcut haliyle görünüm hayır (15 doku eksik, PBR yok); dağıtım hakkı doğrulanmadı.
2. **Hangi parçalar hareket ettirilebilir?** Sol/sağ kapı, ön kaput, tekerlekler; kamera ve iç görünüm.
3. **Blender çalışması gereken?** Camlar, arka motor kapağı, aktif kanat, direksiyon; far grupları için materyal; kaynaştırma, temizlik, GLB.
4. **Mevcut haliyle web maliyeti?** `.blend` açılamaz; ham dışa aktarımda ≈77 draw call, ≈8 MB geometri belleği, kırık dokular.
5. **shadcn + ElevenLabs birlikte?** Beklenen evet (aynı registry/token düzeni; birlikte kurulup denenmedi, NOT_TESTED); ancak ElevenLabs'ın bir kısmı kendi mikrofonunu/oturumunu açıyor veya uzaktan doku indiriyor; yalnız sunum bileşenleri alınır.
6. **Tauri 2'de aynı UI?** Beklenen evet; release CSP davranışı NOT_TESTED.
7. **Web tek komut?** `pnpm install` sonra `pnpm dev:web` (demo modu).
8. **Ses özellikleri nasıl korunacak?** Runtime/Gateway/Agent/Rust'a dokunulmaz; ses modülleri aynen taşınır; mevcut testler + kullanıcı testi kapı koşulu.
9. **Araç Agent araçları?** Enum'lu `vehicle.*`, ayrı izin, onaysız ama ayarlanabilir; UI ack'i olmadan başarı yok.
10. **Ana ekran?** Ortada araç sahnesi, altta ses çubuğu, sağda onay + görev/etkinlik/transkript ve duygu (tasarım dokümanı §5).
11. **En önemli riskler?** 3D'nin ana iş parçacığını tıkayıp sesi bozması; tümleşik GPU; CSP; lisans.
12. **İlk paket?** WP-05B (§2).

## 4. Bu pakette doğrulanmayanlar

Hiçbir kütüphane kurulmadı veya çalıştırılmadı; CSP, WebView2 performansı, glTF dışa aktarımı, R3F görünümü, ElevenLabs bileşenlerinin davranışı **NOT_TESTED**. `ui.elevenlabs.io` sayfaları okunamadı (429). shadcn MCP'nin blok ve metadata uçları çalışmadı. WP-04.4'ün kullanıcı doğrulaması kullanıcı beyanına dayanır; bu pakette yeniden test edilmedi.
