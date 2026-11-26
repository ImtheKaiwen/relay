# WP-05D.1 — Gerçek 3D araç: temel entegrasyon raporu

**Tarih:** 2026-11-26 · **Branch:** `feat/wp05d1-3d-garage` · **PR:** taslak, kullanıcı onayı olmadan merge edilmez.

## 0. Özet

- Garaj sayfasında **gerçek, etkileşimli 3D araç** paketli Tauri uygulamasında ve web demoda çalışıyor (yerel model dosyasıyla).
- **Model repoda, installer'da, release'te veya yayında yok.** Hakları doğrulanamadı; yalnız bu bilgisayarda, `.local/` ve kullanıcının uygulama veri klasöründe durur. Modeli olmayan kurulum yer tutucu çizimi ve "Bu bilgisayarda araç modeli yok." metnini gösterir.
- CSP **değiştirilmedi**.
- Araç kontrolü (kapı, far, cam), yeni agent tool'u ve sesli komut **yok**.

## 1. Mimari

```
packages/vehicle
  manifest.ts      anlamsal parça/far -> modelin düğüm/malzeme adları (sıkı doğrulama)
  glb.ts           yalnız kendi içinde tam, sıkıştırmasız GLB kabul eder
  textures.ts      gömülü dokuları URL kullanmadan çözer (CSP)
  scene.ts         tek imperatif three.js sahnesi; isteğe bağlı çizim; tam temizlik
  views.ts         kamera görünümleri (aracın burun yönünden türetilir)
  source.ts        VehicleSource: araç nereden gelir (yoksa null)
  VehicleViewer.tsx  yükleniyor / yok / hata / bağlam kaybı durumları, hata sınırı
apps/desktop       VehicleSource = Rust komutları (IPC)
apps/web           VehicleSource = yerel geliştirme/önizleme sunucusu (/__vehicle)
src-tauri/vehicle.rs  <uygulama verisi>/vehicle/{vehicle.json, vehicle.glb}; yol argümanı yok
```

- **Modelden bağımsızlık:** uygulama kodunda bu modele ait hiçbir düğüm adı yok (birim testi). Komutlar ileride `door.front_left`, `hood`, `lamps.headlights` gibi anlamsal kimlikler kullanır; Renault veya başka bir model yalnız yeni bir `vehicle.json` ister. Modelin desteklemedikleri `unsupported` listesindedir.
- **Veri yolu (masaüstü):** `vehicle_manifest` ve `vehicle_model` komutları yalnız iki sabit dosyayı okur (sembolik bağ reddedilir, 64 KB / 64 MB sınırı); baytlar IPC ile gelir. Asset protokolü, dosya sistemi izni veya yeni ağ bağlantısı yok.
- **three.js tembel yüklenir** (ayrı parça: 650 KB, gzip 162 KB); model yoksa hiç indirilmez.

### Bağımlılık seçimi

| Seçenek | Karar | Gerekçe |
|---|---|---|
| `three` 0.187.0 (MIT) | **seçildi** | tek sahne, GLB, yörünge denetimi, ortam ışığı: hepsi pakette; isteğe bağlı çizim ve temizlik doğrudan elimizde |
| React Three Fiber + drei | eklenmedi | WP-05A'da öneriydi. Bu kapsamda ikinci bir React uzlaştırıcısı ve geniş bir yardımcı paketi getirir; drei'nin bazı varsayılanları ağdan dosya indirir. Sahne birden çok React bileşeniyle yönetilmeye başlarsa yeniden değerlendirilir |
| Draco / Meshopt / KTX2 | **kullanılmadı** | CSP wasm ve `blob:` worker'ı engelliyor (§4); geometri zaten küçük |

Eklenen tek çalışma zamanı bağımlılığı `three`, geliştirme bağımlılığı `@types/three`.

## 2. Model analizi

**Kaynak:** `C:\Users\kaiwe\Downloads\bugatti-veyron-fully-rigged` (yeniden indirilmedi; orijinal dosyaların özetleri `WP05A_BUGATTI_MODEL_AUDIT.md` ile aynı, kopya üzerinde çalışıldı).

| Konu | Bulgu |
|---|---|
| Hiyerarşi | 12 araç mesh'i + 9 rig denetim şekli; 1 armature (63 kemik, yalnız sürüş rig'i) |
| Geometri | 92.946 üçgen, UV var, şekil anahtarı yok; ön yüz −Y (glTF'te +Z) |
| Animasyon | **hazır animasyon yok** (0 action) |
| Kapılar | iki ön kapı ayrı mesh, doğru menteşeli (`check_hinges.py`: dışa açılıyor) |
| Ön kapak | ayrı mesh, yukarı açılıyor; bu araçta **bagaj bölmesi de budur** |
| Arka bagaj / motor kapağı | **yok** |
| Camlar | ayrı indirilebilir cam **yok**; kapılarda yalnız küçük köşe camı (4 üçgen), yan pencereler açık görünür |
| Farlar | materyal olarak ayrık: ön sol/sağ, arka sol/sağ, fren, sinyal sol/sağ, geri, sis. Ayrı düğüm değil; WP-05D.2 emissive değeriyle sürebilir |
| Tekerlekler | 4 ayrı mesh, pivot göbekte; fren parçaları ayrı |
| Kanat, direksiyon | ayrı parça **değil** |
| Pivotlar | kapılar ön menteşede, kapak arka menteşede, tekerlek göbekte (doğrulandı) |
| Materyal | 50 kullanılan düz materyal (metallic 0, roughness 1) |
| Doku | 21 isteniyor, **6 mevcut**, 15 eksik (rozet, lastik, ızgara, karbon, far, cam dokuları …) |
| Mevcut maliyet | ≈77 materyal yuvası |

### Dönüştürme (`scripts/vehicle/convert_bugatti.py`)

Kopyadan GLB üretir: rig ve widget'lar çıkar; parçalara kalıcı adlar; 50 materyal → 26 PBR materyal (monochrome boya: siyah ve gümüş; her far grubu ayrı); mevcut 6 doku gömülür; araç zemine ortalanır. Sonuç: **GLB 6,9 MB**, 9 doku nesnesi, ekranda 56 draw call ve 94.230 çizilen üçgen. Eksik dokular yerine düz PBR değerleri kullanıldı; model "orijinal görünümünde" diye sunulmuyor.

### Desteklenmeyenler ve sonradan nasıl yapılır

| Özellik | Gereken iş |
|---|---|
| Cam indirme / %30 açma | Blender'da kapıdan ayrı cam parçası modellemek (şu an cam yok) |
| Bagaj | "bagajı aç" bu araçta ön kapağa eşlenebilir; ayrı arka bagaj yok. Asistan bunu söylemeli |
| Motor kapağı, aktif kanat, direksiyon | Blender'da ayırma/modelleme |
| Far yakma | materyaller hazır; emissive ve isteğe bağlı ışık WP-05D.2 |
| Kapı / kapak animasyonu | manifestteki eksen ve açıyla kodda döndürme (hazır) |

## 3. Lisans durumu: **kullanım hakları BELİRSİZ**

- **Beyan:** Sketchfab kaydı (zip'lerin indirme bilgisinden bulundu ve herkese açık API ile okundu): *Bugatti Veyron fully rigged.*, yükleyen **NoObStUfFs**, **CC BY 4.0**, 92.946 üçgen (dosyamızla aynı). <https://sketchfab.com/3d-models/bugatti-veyron-fully-rigged-5ca18dc84d074655966a6fe7165aa157>
- **Beyanı kuşkulu yapan kanıt:** parça adları (`door_lf_ok`, `bonnet_ok`), `vehiclelights` / `vehicleshatter128` dokuları ve boya/far materyallerinin renk kodları (60,255,0 · 255,0,175 · 255,175,0 · 0,255,200 · 185,255,0 · 255,60,0) **GTA San Andreas araç modeli biçiminin** işaretleridir. Model büyük olasılıkla oyundan veya bir modundan dönüştürülmüştür; yükleyenin bu içeriği lisanslayabildiği doğrulanamıyor.
- **Ayrıca:** gövdede Bugatti arması ve tasarımı var; marka/tasarım hakları CC lisansının konusu değildir. Ürünün marka-nötrlük kuralıyla da çelişir (karar sizin).
- **Uygulanan kural:** model, dönüştürülmüş GLB ve **aracın göründüğü render'lar** git'e girmez (`.gitignore`: `*.glb`, `*.blend`, `.local/`), installer'a eklenmez, yayımlanmaz. Arayüzde yazar, beyan edilen lisans ve "hakları doğrulanmadı, yalnız yerel" yazar.
- **Ürüne girmesi için:** hak sahipliği doğrulanabilen bir model (satın alma/sipariş) ya da markasız özgün bir model. Altyapı model değişimine hazırdır.

## 4. CSP: deneysel doğrulama

`scripts/windows/csp_vehicle_probe.py`, paketli uygulama, yayın CSP'si (WebAssembly denemesinde DevTools muafiyeti kapalı):

| Deney | Sonuç |
|---|---|
| `blob:` görsel (GLTFLoader'ın gömülü doku yolu) | **engelli** (`img-src`) |
| `blob:` fetch (ImageBitmapLoader yolu) | **engelli** (`connect-src`) |
| `data:` fetch | **engelli** |
| `data:` görsel | izinli |
| `blob:` Web Worker (Draco/KTX2/Meshopt) | **engelli** (`worker-src`) |
| `WebAssembly.compile` / `instantiate` | **engelli** (`script-src`) |
| Dış ağ | **engelli** |
| `createImageBitmap(Blob)` (URL'siz) | izinli |
| WebGL2 | izinli (ANGLE, RTX 4050 Laptop) |

**Sonuç:** gevşetme gerekmedi. Dokular `createImageBitmap` ile çözülüyor (`textures.ts`), model IPC ile geliyor, sıkıştırma çözücüsü gerektiren veya dış dosyaya bakan GLB reddediliyor. Gerçek modelle paketli koşuda **CSP ihlali 0**.

## 5. Yaşam döngüsü

| Durum | Davranış | Doğrulama (paketli) |
|---|---|---|
| Durağan sahne | çizim yok | 0 kare/sn |
| Sürükleme sonrası | sönümlenip durur | 1,0 sn |
| Etkileşim | en çok 60 kare/sn | 144 Hz ekranda 48 |
| Başka sayfa | sahne bağlı kalır, çizmez (tema değişse bile) | 0 kare |
| Geri dönüş | aynı tuval, aynı kamera, **yeniden yükleme yok** | `loads = 1` |
| Pencere küçültme | host bildirir (`relay:window`), çizim durur | 0 kare |
| Panel / Sheet / boyut | tuval sahneye uyar, kadraj korunur | 960–1920 |
| Bağlam kaybı / geri gelme | uyarı ve çizim; ortam ışığı yeniden üretilir | `WEBGL_lose_context` |
| Bozuk model | hata ve "Yeniden dene"; tuval kaldırılır; oturum başlatılabilir | evet |
| Model yok | normal durum, yer tutucu | evet |
| Temizlik | geometri, materyal, doku, bitmap, ortam hedefi, renderer, bağlam | birim testi (`disposeTree`); uygulama kapanışında bellek ayrıca ölçülmedi |

WebView2 küçültülen sayfayı "görünür" saymaya devam ediyor (ölçüldü); bu yüzden host sabit metinli bir olay gönderiyor. Yeni Tauri izni eklenmedi.

3D, ses yolundan bağımsızdır: tek oturum denetleyicisi, onay kuralları ve agent bağlantısı değişmedi.

## 6. Performans ölçümleri

Paketli uygulama, 1280×800 (%100 benzetim), tuval 1014×485, RTX 4050 Laptop, 144 Hz, 12 mantıksal çekirdek. CPU yüzdesi **tek çekirdeğe** göre, tüm uygulama süreçlerinin toplamı. Tek makine.

| Durum | Araç kare/sn | CPU (toplam) | GPU motoru |
|---|---|---|---|
| Garaj, durağan | 0 | %1–5 | %0 |
| Sürekli döndürme | 47 | %46–50 | %24 |
| Başka sayfa | 0 | %2 | %0 |
| Modelsiz (taban) | 0 | %0,3 | %0 |

| Ölçüm | Değer |
|---|---|
| Garaj açılışından ilk kareye | 0,30–0,33 sn |
| Ayrıştırma ve yükleme (`parseAsync` + sahne) | 22–27 ms |
| Döndürürken kare aralığı | ortanca 20,8 ms, p95 21,1 ms |
| Çizim komutlarının CPU süresi | ortanca 1,4 ms, p95 3,5 ms |
| Draw call / üçgen / doku / geometri | 56 / 94.230 / 9 / 53 |
| Bellek (özel, tüm süreçler), boşta | modelli 462 MB, modelsiz 305 MB (taze açılış çifti) |
| GPU belleği (GPU süreci, adanmış), boşta | modelli 143 MB, modelsiz 55 MB (aynı çift) |

Bellek sayaçları koşudan koşuya oynuyor (ikinci çiftte 379 / 309 MB ve 67 / 67 MB; o koşuda sahne çizim yapıyordu). **VRAM için kesin bir model payı verilemez.** Tümleşik (Intel) GPU'da ölçüm yapılmadı; GPU kare süresi ölçülemedi (zamanlayıcı sorgusu kullanılmadı).

## 7. Test sonuçları

| Test | Sonuç |
|---|---|
| `ui_vehicle.py` (paketli, 3D) | 31/31 |
| `ui_accept.py` (klavye, bildirim, tek oturum) | 49/49 |
| `ui_walk.py` (51 görüntü) | renk, kontrast, taşma, dock, onay, bildirim, CSP: kusur 0 |
| Web demo denetimi (20 görüntü) | kusur 0; ağ yalnız `localhost`, depolama yok |
| Birim | ortak UI 11, vehicle 11, web 4, masaüstü 149, Rust 28 (+1 yok sayıldı) |
| Lint, typecheck, clippy | temiz |
| Menteşe geometrisi (`check_hinges.py`) | 3/3 |

**GitHub CI ve Security ÇALIŞMADI:** GitHub işleri başlatmadı ("recent account payments have failed or your spending limit needs to be increased"; runner atanmadı, 0 adım). Kod hatası değildir; fatura/limit ayarı düzeltilip işler yeniden çalıştırılmalıdır.

Aynı adımlar yerelde (Windows) çalıştırıldı ve geçti: `uv sync --locked`, ruff, format, pyright, pytest (224 geçti / 12 atlandı); `pnpm install --frozen-lockfile`, lint, typecheck, test, iki build; cargo fmt, clippy (`-D warnings`, ayrıca `ui-lab`), `cargo test --include-ignored` (29), ui-lab kasa testleri (5), lab koruması; `pnpm audit` ve `pip-audit` açık bulmadı, `cargo audit` yalnız izinli 6 uyarı verdi. **Yerelde yapılamayan:** gitleaks gizli anahtar taraması (araç kurulu değil), Ubuntu üzerinde Python işi, Windows installer paketleme ve kurulum smoke testi. Merge sonrası `main` (`38f2934`) kontrollerinin tamamı daha önce başarılıydı.

Son commit'in derlemesinde `ui_vehicle.py` 31/31 ve `ui_accept.py` 49/49 yeniden geçti. Bir koşuda testin "yükleniyor" anını yakalama adımı model isteğini görmedi ve betik durdu; adım sağlamlaştırıldıktan sonraki koşuda yakaladı (uygulama davranışı değişmedi).

Test sırasında bulunup düzeltilenler: sayfa geri gelince kamera mesafesinin kayması; küçültülen pencerede çizimin durmaması; bağlam kaybında koyu temada beyaz tuval; etkileşimin ekran hızında (144 Hz) çizilmesi.

## 8. Bilinen sorunlar

- Yan pencereler açık görünür; ön cam çok soluk. Rozet, lastik ve ızgara dokuları yok.
- Arka tamponda modelden gelen küçük kopuk parçalar var.
- Koyu temada aracın siyah boyalı gölge tarafı arka planla az ayrışıyor.
- Çok küçük web görünümünde (683×500) araç küçük kalıyor ve atıf iki satır oluyor; masaüstünün en küçük penceresi (960×640) etkilenmiyor.
- Bir ölçüm koşusunda, dokunulmadığı sanılan sahne 5 saniye boyunca 45 kare/sn çizdi. Sonraki **9 taze açılışta tekrarlanmadı** (0 kare). Aynı oturumlarda bilgisayarın gerçek faresinden pencereye hareket olayları kaydedildi; büyük olasılıkla kullanıcı etkileşimiydi, **kanıtlanmadı**.
- three.js parçası 650 KB (Vite boyut uyarısı).

## 9. NOT_TESTED

Gerçek mikrofon ve ücretli oturumla 3D birlikte; canlı duygu analizi; tümleşik GPU; pil üzerinde güç; gerçek Windows %125–200 ölçeklemesi (benzetildi; taze açılış %125'te yapıldı); uzun süreli çalışma ve bellek sızıntısı; sürücü kaynaklı gerçek bağlam kaybı (uzantıyla benzetildi); dokunmatik; ekran okuyucu; installer (üretilmedi); manifestteki açma açılarının görsel uygunluğu.

## 10. Kendi bilgisayarınızda görmek

Model dosyaları `.local/vehicle/` içinde hazır. Kendi PowerShell pencerenizde, depo kökünde:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\vehicle\install-local-vehicle.ps1
```

Sonra `apps\desktop\src-tauri\target\release\relay-desktop.exe` (test derlemesi: ücretli model ve anahtar kasası kapalı). Modeli kaldırmak için aynı komuta `-Remove` ekleyin. Web için: `pnpm dev:web`.

Yeniden dönüştürmek için (kaynak kopyası üzerinde):

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup --disable-autoexec <kopya>\source\bugatti.blend -P scripts\vehicle\convert_bugatti.py -- <kopya>\textures .local\vehicle
```

## 11. Ekran görüntüleri

Repoda yalnız modelin görünmediği durumlar: ![Yükleniyor, bozuk model, model yok](wp05d1/durumlar.png)

Aracın göründüğü paketli ve web görüntüleri **yalnız yereldedir** (`.local/wp05d1/report/`): `1-garaj.png` (koyu, açık, 960, Sheet, transkript, 1920), `2-kamera.png` (beş açı), `3-oturum.png` (onay, aktif oturum, bağlam kaybı), `4-web.png`.

## 12. WP-05D.2 önerisi (araç durumu ve kontrol; henüz başlanmadı)

1. **Karar:** ürün modeli (haklı bir model) ve marka-nötrlük.
2. `packages/vehicle` içine three'siz saf durum makinesi (`applyVehicleAction`, WP-05A taslağı): kapı, ön kapak, farlar, kamera; desteklenmeyen eylem açıkça `unsupported` döner.
3. Sahne yalnız durumu uygular: menteşe animasyonu (manifest ekseni), emissive farlar; animasyon bitince çizim durur.
4. Fare/klavye düğmeleri ("Araç kontrolleri" alanı), aynı eylem yolu.
5. Testler: sahte manifestle durum testleri; paketli görsel ve kare sayısı denetimi.
6. WP-05D.3: agent tool'ları ve sesli komut; onay politikası ve GPT-Live araç bütçesi ayrıca kararlaştırılır.
