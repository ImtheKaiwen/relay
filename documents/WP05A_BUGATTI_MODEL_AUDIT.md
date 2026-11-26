# WP-05A — Bugatti Veyron modeli denetimi

**Tarih:** 2026-11-26 · **Kaynak:** `C:\Users\kaiwe\Downloads\bugatti-veyron-fully-rigged`
**Yöntem:** klasörün bir kopyası Blender 5.3 ile arka planda (`--factory-startup --disable-autoexec`) açıldı; hiçbir dosya kaydedilmedi veya dönüştürülmedi. Orijinallerin SHA-256 değerleri öncesi/sonrası aynı. Tanı render'ları ve ham envanter yalnız yerelde: `.local/wp05a/model-audit/` (git'e girmez).

## 0. Özet hüküm

- Geometri web için **hafif ve uygun** (≈93 bin üçgen).
- Görünüm mevcut haliyle **uygun değil**: dokuların çoğu eksik, materyaller PBR değil.
- "Fully rigged" yalnız **sürüş rig'i** (tekerlek/süspansiyon/direksiyon). **Hazır animasyon yok.**
- İki kapı ve ön kaput ayrı mesh ve doğru menteşeli; camlar, arka motor kapağı, kanat, farlar ayrı **değil**.
- Lisans: **RIGHTS_UNVERIFIED**, ayrıca dikkat edilmesi gereken işaretler var (§6).

## 1. Dosya envanteri (VERIFIED)

| Dosya | Boyut | Çözünürlük | SHA-256 (ilk 16) |
|---|---|---|---|
| `source/bugatti.blend` (Blender 3.2 ile kaydedilmiş) | 18.528.612 B | — | `03bffcf19f0ff021` |
| `textures/1.png` | 26.972 B | 256×256 RGB | `f7964a0e5005b0f7` |
| `textures/4.png` | 30.871 B | 512×512 RGB | `43a4a450ae3eec15` |
| `textures/7.png` | 6.062 B | 128×128 RGB | `0f2e62ba4c79e65c` |
| `textures/9.png` | 20.332 B | 128×128 RGB | `eec93b0e08c49d08` |
| `textures/Chrome_Main.png` | 11.287 B | 128×128 RGB | `614d8aee15d3c415` |
| `textures/brakedisc_s.png` | 62.219 B | 256×256 RGB | `02a2dc1b294ae03e` |
| `textures/wheel.png` | 46.379 B | 512×512 RGB | `75be4d0c4b6c0500` |

Downloads'ta aynı içerikli iki zip (`…rigged.zip`, `…rigged (1).zip`, 18,7 MB) var; içlerinde **lisans veya README yok**.

## 2. Geometri (VERIFIED)

- 21 mesh nesnesi: **12'si araç**, 9'u rig kontrol şekli (`WGT-…`, "Rigacar widgets").
- **92.946 üçgen, 153.910 köşe.** Modifier, shape key, subdivision yok. Ölçek metrik; araç ≈5,1 m uzunluk, 2,3 m genişlik; ön yüz −Y yönünde.

| Nesne | Üçgen | Materyal yuvası | İçerik |
|---|---|---|---|
| `buDEF-Body` | 59.721 | 41 | gövde + iç mekân + motor + cam + farlar + kanat yüzeyi, **tek mesh** |
| `door_lf_ok` / `door_rf_ok` | 3.983 / 3.836 | 9 / 9 | kapılar (iç paneli ve yan camı ile) |
| `bonnet_ok` | 1.052 | 2 | ön kaput |
| 4 × `buDEF- Wheel.*` | 2.373 | 3 | tekerlekler |
| 4 × `buDEF- WheelBrake.*` | 2.902 / 4.529 | 1 | fren parçaları |

- **İç mekân gerçekten var** (koltuklar, ön panel, direksiyon, konsol) fakat gövde mesh'inin parçası.
- **Direksiyon ayrı nesne değil.**
- Mesh'ler **kaynaştırılmamış**: kaput 493 kopuk parça; gövdede 144.572 kenarın 109.989'u manifold değil. Sadeleştirme/LOD öncesi UV ve normal korunarak kaynaştırma gerekir.
- Render'larda arka tampon köşelerinde gövdeden kopuk küçük parçalar görülüyor (temizlenmeli).

## 3. Rig ve animasyon (VERIFIED)

- 1 armature (`Car Rig`), **63 kemik**, 13 driver. Rigacar eklentisinin kontrol yapısı.
- Kemikler: `DEF-Body`, 4 teker, 4 fren; kalanı yer sensörü, süspansiyon, direksiyon, drift ve `MCH-*` yardımcıları.
- **Action sayısı 0.** NLA/animasyon klibi yok.
- Kapı ve kaput **kemiğe bağlı değil**; gövdenin sıradan alt nesneleri. Bu avantaj: kodda döndürülebilirler.
- Pivotlar (bellekte döndürme testiyle doğrulandı, kaydedilmedi):

| Parça | Pivot (dünya) | Eksen | Açılma yönü (Blender yerel ekseni) | Sonuç |
|---|---|---|---|---|
| Sol kapı | (1,12; −2,65; 0,90) ön menteşe | Z | **−** | dışa açılıyor ✔ |
| Sağ kapı | (−1,12; −2,65; 0,89) | Z | **+** | dışa açılıyor ✔ |
| Ön kaput | (0,00; −3,14; 0,99) arka menteşe | X | **+** (yerel X dünyaya göre ters) | önden kalkıyor ✔ |

  İşaretler glTF eksen dönüşümünden sonra **yeniden doğrulanmalıdır** (NOT_TESTED).
- glTF aktarımı: driver ve kısıtlar glTF'e **taşınmaz**. Sürüş rig'i istenirse animasyonların Blender'da pişirilmesi (bake) gerekir; bu ürün için gerekli değil.

## 4. Materyal ve doku (VERIFIED)

- Dosyada 62 materyal, **50'si araçta** kullanılıyor. Hepsi basit Principled: **metallic 0, roughness 1,0**, normal/roughness/metallic/emissive haritası **yok**. Emission rengi siyah.
- Boya (`primary`, `secondary`), camlar (`glass`, `glass.001`; transmission 0), 16 far/sinyal materyali (sol/sağ ayrı: ön, arka, fren, geri, sis, sinyal) ve `movspoiler*` yüzeyleri materyal düzeyinde ayrık.
- **Doku bağlantıları kırık:** yollar `.blend`'in yanını gösteriyor, dokular ise `textures/` altında; Blender açılışında hiçbiri çözülmüyor.
- 21 farklı dosya adı isteniyor; adı eşleşen **6**: `1, 4, 7, 9, brakedisc_s, wheel`. **15 eksik:** `2, 3, 5, 525normal_carbon, badgexdmg, carpback, carplate, glass, grille1, remap, tirea0, vehiclelights, veyron_aluminium, veyron_misc, vehicleshatter128`. `Chrome_Main.png` hiç referanslanmıyor.
- Sonuç: boya, lastik, cam, far ve ızgara dokuları yok. Boya/cam/krom/lastik materyalleri **yeniden yazılmalı** (kodda veya Blender'da); far görünümü emissive materyalle üretilebilir.

## 5. Web uyumluluğu ve optimizasyon

Mevcut haliyle maliyet (hesap, ölçüm değil):

| Kalem | Değer |
|---|---|
| Draw call (materyal yuvası başına) | ≈ **77** |
| Geometri GPU belleği (konum+normal+2 UV+indeks) | ≈ 7–8 MB |
| Mevcut doku belleği | ihmal edilebilir; eksikler yeniden üretilirse 2K başına ≈21 MB sıkıştırılmamış |
| `.blend` | tarayıcıda **açılamaz**; GLB'ye dönüşüm zorunlu |

PROPOSED dönüşüm (WP-05D; orijinal korunur, ayrı çıktı üretilir):

1. Hakları netleştir (§6). 2. Kaynaştırma ve kopuk parça temizliği. 3. Kanat, yan camlar, far grupları ve (istenirse) direksiyonu **ayrı, adlandırılmış düğümlere** ayır. 4. Rig ve widget'ları çıkar; tekerlekleri düz düğüm yap. 5. Materyalleri 6–8 PBR materyale indir (boya + clearcoat, cam, krom, karbon, lastik, iç mekân, emissive). 6. GLB: `KHR_mesh_quantization` (decoder gerektirmez). 7. Yalnız hareket etmeyen parçaları materyale göre birleştir.

Hedef: GLB ≤ 8 MB, draw call ≤ 30, doku belleği ≤ 100 MB.

| Teknik | Karar | Neden |
|---|---|---|
| Draco | kullanma | geometri küçük; wasm + `blob:` worker CSP'de engelli |
| Meshopt | ertele | wasm için `script-src 'wasm-unsafe-eval'` gerekir |
| KTX2/Basis | ertele | wasm + worker; doku az |
| LOD | gerekirse 1 düşük seviye | 93 bin üçgen modern GPU için küçük |
| Lazy/progressive load | evet | önce iskelet, 3D sonradan; UI 3D'yi beklemez |

## 6. Lisans ve haklar — **RIGHTS_UNVERIFIED**

- Klasörde ve zip'lerde lisans, yazar, kaynak bilgisi **yok**. Dosyanın nereden indirildiğini bilmiyorum.
- **Dikkat işareti (çıkarım, kanıt değil):** `door_lf_ok`, `bonnet_ok`, `bump_rear_ok`, `vehiclelights`, `vehicleshatter128`, `remap`, `primary/secondary`, `movspoiler_16.0_2000` adlandırması bir video oyununun (GTA San Andreas) araç modeli biçimine benziyor. Model oyun içeriğinden veya modundan türetilmişse dağıtım hakkı büyük olasılıkla yoktur.
- Gövdede **Bugatti arması ("EB") ve marka tasarımı** var; marka ve tasarım hakları modelin lisansından ayrıdır.
- Mevcut ürün kuralı marka-nötrlük istiyor (`05_UI_UX_DESIGN.md` §1, `AGENTS.md` "Marka"). Bugatti merkezli vizyon bu kuralı değiştirir; **ürün kararı olarak açıkça onaylanmalı**.
- Karar çıkana kadar: model dosyaları, dönüştürülmüş GLB ve render'lar public repo, Release, public hosting veya CI artifact'ına **girmez**. (Repo şu an özel; yine de model commit edilmemeli.)

**Gereken:** indirme sayfasının bağlantısı ve lisans metni. Yoksa seçenekler: lisansı açık bir model satın almak/sipariş etmek veya markasız konsept araç kullanmak.

## 7. Hareket ettirilebilirlik

| Özellik | Durum |
|---|---|
| Sol / sağ / iki kapı | **HAZIR** (kodla döndürme) |
| Ön kaput | **HAZIR** (kodla döndürme; altında basit bagaj boşluğu var) |
| Tekerlek dönüşü, ön tekerlek yönlendirme | HAZIR (ayrı mesh) |
| Kamera ön/arka/yan/iç görünüm | HAZIR (iç mekân mevcut) |
| Farlar / stoplar / sinyaller | materyal ayrık; emissive için **materyal çalışması** |
| Camlar indir/kaldır | **REQUIRES_MODEL_WORK** (cam, kapı mesh'inde) |
| Arka motor kapağı | **REQUIRES_MODEL_WORK** (motor açıkta; kapak parçası yok) |
| Aktif arka kanat | **REQUIRES_MODEL_WORK** (gövde mesh'inde materyal bölgesi) |
| Direksiyon | **REQUIRES_MODEL_WORK** (ayrı nesne değil) |

## 8. Denenmeyenler (NOT_TESTED)

glTF/GLB dışa aktarımı, three.js'te görünüm, normal yönleri/custom normal davranışı, WebView2 performansı, GPU belleği.
