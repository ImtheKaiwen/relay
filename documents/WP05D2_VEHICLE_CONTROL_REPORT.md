# WP-05D.2 — Araç kontrol sistemi (3D simülasyon): rapor

**Tarih:** 2026-11-27 · **Branch:** `feat/wp05d2-vehicle-control` (PR #33'ün branch'i `feat/wp05d1-3d-garage` üzerine) · **Kapsam:** yalnız ekrandaki 3D aracın kontrolü. Agent tool'u, sesli komut, GPT çağrısı, yeni izin politikası, gerçek araç/CAN/OBD bağlantısı **yoktur**.

## 0. Önceki aşamanın durumu

PR #33'ün CI ve Security işleri yeniden çalıştırıldı; hiçbiri başlamadı. GitHub'ın gerekçesi: “recent account payments have failed or your spending limit needs to be increased”. Bu yüzden PR #33 **merge edilmedi** ve bu aşama onun üzerine ayrı bir bağımlı branch'te yapıldı.

## 1. Desteklenen özellikler (mevcut yerel model)

| Özellik | Durum | Not |
|---|---|---|
| Sürücü / yolcu kapısı, bağımsız ve birlikte | Çalışıyor | Menteşe ekseni manifestten; aynalar kapıyla birlikte döner |
| Yüzde bazlı açma (0–100) | Çalışıyor | Panelde 5'lik adım; sözleşmede her sayı |
| Ön kapak | Çalışıyor | Bu modelde ön bagaj kapağıdır |
| Farlar (kısa) | Çalışıyor | Lamba malzemesine emissive, hale, iki küçük nokta ışık, zemine ışık; stoplar da yanar |
| Sol / sağ sinyal, dörtlüler | Çalışıyor | Yaklaşık 1,4 Hz; hareket azaltmada sabit yanar |
| Kamera görünümü, başlangıca döndürme | Çalışıyor | Sıfırlama: parçalar kapalı, ışıklar kapalı, genel görünüm |
| Arka kapılar, camlar, bagaj, uzun far, iç aydınlatma, katlanır ayna, açılır tavan, direksiyon/tekerlek | **Modelde yok / uygulanmadı** | Panel “Bu modelde yok” der; komut `unsupported` döner |

Direksiyon ve tekerlek için model parçaları kısmen ayrı olsa da (tekerlekler) bu sürümde kontrol yazılmadı.

## 2. Mimari

```
manifest.ts   model → anlamsal parça/lamba kimlikleri (modele özel her şey burada, dosyadadır)
control.ts    komut sözleşmesi, yetenekler, durum, hareket   (three.js ve React yok)
rig.ts        durum → model pozu ve lambalar                  (three.js)
scene.ts      isteğe bağlı çizim döngüsü, görünürlük, kamera
ControlPanel  elle kontrol (yalnız `control.execute` kullanır)
Shell         VehicleController'ın sahibi (sayfaların üstünde)
```

Kod içinde Bugatti'ye ait düğüm veya malzeme adı yoktur; testler uydurma adlı bir oyuncak araçla çalışır. Kavramsal sınırlar ayrı sınıflara bölünmedi: “component/capability registry” = manifest + `capabilitiesOf`; “state” ve “animation controller” = `VehicleController` (hareket) + `VehicleRig` (poz).

Manifeste eklenen alan: `driverSide` (`left` varsayılan). Mevcut yerel `vehicle.json` değiştirilmeden çalışır.

### Hareket

Parça başına kritik sönümlü yay: konum ve hız süreklidir, bu yüzden hareket ortasında ters komut sıçrama yapmadan döndürür; tam açılma yaklaşık 1–2 sn. `current` (gerçekleşen) ve `target` (hedef) ayrıdır. Aynı komut tekrarlanınca hiçbir şey başlamaz. Sahne görünmüyorsa (başka sayfa, küçültülmüş, bağlam kaybı) veya kullanıcı hareket azaltmayı seçmişse parça hedefine **anında** geçer.

## 3. Sesli kontrol için sözleşme (WP-05D.3 hazırlığı)

```ts
type VehicleCommand =
  | { type: "set_opening"; target: OpeningId | "door.driver" | "door.passenger" | "door.all" | "window.all"; percent: number }
  | { type: "set_light"; light: "headlights.low" | "headlights.high" | "indicator.left" | "indicator.right" | "hazard" | "interior"; on: boolean }
  | { type: "set_steering"; percent: number }          // şimdilik her model için unsupported
  | { type: "set_view"; view: "overview" | "front" | "left" | "rear" | "right" }
  | { type: "reset" };

type VehicleResult =
  | { ok: true; changed: boolean; targets: string[] }  // kabul edildi; hareket sürüyor olabilir
  | { ok: false; error: "invalid_command" | "invalid_value" | "unsupported" | "not_ready"; target?: string };
```

| İstek | Komut |
|---|---|
| Sürücü kapısını aç | `set_opening door.driver 100` |
| Tüm kapıları kapat | `set_opening door.all 0` |
| Yolcu kapısını yarıya kadar aç | `set_opening door.passenger 50` |
| Farları yak | `set_light headlights.low true` |
| Ön kapağı aç | `set_opening hood 100` |
| Aracı başlangıç durumuna döndür | `reset` |

`parseCommand(unknown)` dışarıdan gelen veriyi denetler: bilinmeyen tür, hedef veya fazla alan reddedilir; aralık dışı sayı kırpılmaz, reddedilir. “Tümü” hedefleri modelde var olanlara uygulanır; hiçbiri yoksa `unsupported` döner.

### WP-05D.3 planı (bu aşamada yapılmadı)

1. Tek bir agent tool'u (`vehicle.control`) şeması `VehicleCommand`'dan üretilir; sonuç kodları modele aynen döner.
2. Python runtime → UI için yeni, sürümlü bir protokol mesajı; UI `parseCommand` + `execute` çağırır ve sonucu geri yollar.
3. **Karar gerekiyor:** araç komutları her seferinde onay istesin mi, yoksa yalnız simülasyon olduğu için onaysız mı olsun? Mevcut politika karar verilmeden değiştirilmez.
4. Sahne görünmezken/model yokken (`not_ready`) asistanın ne diyeceği.
5. Ücretli canlı doğrulama yalnız kullanıcı başlatırsa.

## 4. Arayüz

Araç görünümünün altındaki **Kontroller** düğmesi paneli açar (açılışta kapalı; onaylanan yerleşim değişmedi). Panel aracın yanında kendi yerini alır; görünüm 34rem'den darsa altına geçer; hiçbir ölçüde aracın üstüne binmez. shadcn `Slider` ve `Switch` `@relay/ui`'ye eklendi (mevcut `radix-ui` paketi; **yeni bağımlılık yok**). Kaydırıcı ve anahtarlar klavyeyle kullanılır.

## 5. Güvenlik

CSP, IPC komutları, izinler, ses oturumu, onay akışı ve bağımlılıklar **değişmedi**. Paketli uygulamada gerçek modelle CSP ihlali yok. Model ve modelin göründüğü görseller repoda değildir (`.local/`). Model hakları hâlâ **doğrulanmadı** (bkz. WP-05D.1 raporu).

## 6. Testler

| Katman | Sonuç |
|---|---|
| `packages/vehicle` | 28/28 (17 yeni: sözleşme, yetenek, hareket, ters yön, yüzde, desteklenmeyen, sıfırlama, rig, panel/klavye) |
| ui / web / desktop | 11 / 4 / 149 |
| Lint, typecheck, iki frontend build | Geçti |
| Python: ruff, format, pyright, pytest | Geçti (224 geçti, 12 atlandı) |
| Rust: fmt, clippy (ayrıca `ui-lab`), test `--include-ignored`, kasa testleri | Geçti (29) |
| `pip-audit`, `pnpm audit --prod --audit-level high`, `cargo audit` | Açık yok; 6 izinli uyarı |
| `ui_control.py` (paketli, yeni) | Son koşu 56/56; **aralıklı iki hata görüldü, aşağıya bakın** |
| `ui_vehicle.py` (paketli, 3D regresyonu) | 31/31 |
| `ui_accept.py` / `ui_walk.py` | 49/49 / 51 görüntü, ihlal yok |
| GitHub CI ve Security | **ÇALIŞMADI** (ödeme/harcama limiti) |
| gitleaks, Ubuntu işi, installer paketleme | **ÇALIŞTIRILMADI** |

Tam `pnpm audit` (geliştirme bağımlılıkları dahil) `minimatch` için 1 **orta** uyarı veriyor (yalnız lint zinciri; bu aşamada bağımlılık değişmedi; CI eşiği `high`).

`ui_control.py` hareketi yalnız sahnenin sayacından değil **ekrandan** da doğrular: ön görünümde sürücü kapısı açılınca değişen piksellerin tamamı resmin sağ yarısında (aracın solu), yolcu kapısında sol yarısında; kapatılınca resim açılmadan önceki ile birebir aynı.

Paketli denetimler `app.relay.d2test` kimlikli ayrı bir derlemede yapıldı (üretim dışı kimlik: kasa ve ücretli sağlayıcı kapalı). `ui_vehicle.py` artık yalnız `RELAY_TEST_EXE` ile verilen sürecin penceresine ve süreçlerine dokunur.

### Aralıklı sonuçlar (gizlenmeden)

Son derlemede `ui_control.py` dokuz kez tam koşuldu: **altısı temiz**.

- İki koşuda “küçültülmüş pencere çizmiyor” denetimi 56 kare saydı (bir kapı açılışı kadar). Aynı koşullarla art arda 25 küçültmede (20'si ekran öykünmesi ve dörtlülerle) hiç çizim olmadı; pencere durumu ve host bildirimi kaydedilerek yapılan sonraki tam koşu da temizdi. Neden **belirlenemedi**.
- Bir koşuda sayfa değişimi denetimlerinden önce parçalar zaten kapalı, kamera betiğin seçmediği arka görünümdeydi.

Windows'un son gerçek giriş zamanı, koşular sırasında bilgisayarın etkin kullanıldığını gösterdi; test penceresine gelen gerçek tıklamalar bu iki gözlemi açıklayabilir ama kanıtlanmadı. Bilgisayar boşken tekrar koşmak gerekir.

## 7. Performans (tek makine: RTX 4050 Laptop, 144 Hz, 1280×800)

| Durum | kare/sn | CPU (tek çekirdek %) | GPU motoru % | CPU gönderim ms (ortanca/p95) |
|---|---|---|---|---|
| Durağan, panel açık | 0.0 | 3.0 | 0.0 | — |
| Bir kapı hareket ederken | 46.6 | 33.3 | 25.06 | 1.1 / 1.9 |
| İki kapı + ön kapak birlikte | 46.5 | 39.4 | 25.36 | 1.1 / 1.8 |
| Üç parça + farlar + dörtlüler | 46.3 | 28.2 | 25.64 | 1.2 / 2.2 |
| Durağan, kapılar açık + farlar | 0.0 | 1.1 | 0.0 | — |

Kare aralığı hareket sırasında ortanca 20,8 ms, p95 21,0 ms (60 sınırı 144 Hz ekranda yaklaşık 47'ye oturuyor). Çizim çağrısı 56 (haleler açıkken en çok 65), 94 bin üçgen. CPU ve GPU yüzdeleri Windows sayaçlarından geliyor ve koşular arasında belirgin oynuyor; kesin değer sayılmamalı. Dörtlüler açıkken durağan sahne saniyede 2,8 kare çizer (yalnız görünürken).

Kaynak: 40 aç/kapat/sıfırla döngüsünden sonra doku ve geometri sayısı değişmedi; JS yığını yaklaşık 60 → 65 MB (çöp toplayıcı zorlanmadan ölçüldü; sızıntı için uzun süreli test yapılmadı). Hareket ortasında WebGL bağlamı kaybettirilip geri getirildiğinde komut edilen durum çizildi.

## 8. Bilinen eksikler

- Yan camlar modelde yok; kapı açılınca pencere boşluğu ve eksik dokular görünür.
- İç mekân ayrıntısı düşük; kapı iç yüzleri yalın.
- Açık temada far halesi koyu temaya göre çok daha az belirgin.
- Dar sahnede iki kapı açıkken ön görünümde kapı uçları kenara yaklaşır (tekerlekle uzaklaşılabilir).
- Kapı/kapak için çarpışma denetimi yok; açılma açıları manifestte sabittir ve gözle doğrulanmıştır.
- Onay penceresi açıkken panel kullanıcı için kapalıdır (onay penceresi modaldır). Testteki “onay beklerken parçalar hareket etti” adımı betikten komut verir; bu, ileride sesli komutun onay beklerken çizimi değiştirebileceğini gösterir.
- Araç durumu uygulama yeniden başlatılınca sıfırlanır.

## 9. Denenmeyenler (NOT_TESTED)

Gerçek mikrofon veya ücretli oturum sırasında araç kontrolü; canlı duygu analiziyle birlikte; tümleşik Intel ekran kartı; pil; gerçek Windows 125–200 % ölçeği; dokunmatik; ekran okuyucu; saatlerce kullanım; sürücü kaynaklı bağlam kaybı; installer.

## 10. Yerel görseller

`.local/wp05d2/control/` (git dışında): kapılar, ön kapak, farlar, sinyaller, panel ölçüleri, oturum sırasında görünüm ve `arac-kontrol.mp4` (kayıt ekran görüntüsü hızında, yaklaşık 14–19 kare/sn alındı; uygulamanın çizim hızı değildir).

## 11. Karar

**BLOCKED** — tek zorunlu engel GitHub'ın CI/Security işlerini ödeme/harcama limiti yüzünden başlatmaması (PR #33 için de aynı). Özellikler gerçek modelde çalışıyor ve yerel denetimler yukarıdaki gibi; küçültme denetimindeki aralıklı sonuç açık kalan teknik noktadır. PR'lar kullanıcı onayı olmadan merge edilmez.
