# WP-05A — Web + desktop ortak mimarisi

**Tarih:** 2026-11-26 · Etiketler: VERIFIED / PROPOSED / BLOCKED / NOT_TESTED.

## 1. Monorepo (PROPOSED, sadeleştirilmiş)

Önerilen başlangıçtaki `design-system` ayrı paket **açılmaz** (tek tüketicisi `ui`).

```
apps/
  desktop/        Tauri 2 host + ince giriş (main.tsx, TauriHostClient)
  web/            Vite girişi + DemoHostClient          (WP-05E)
packages/
  ui/             shadcn + uyarlanan ElevenLabs bileşenleri + tema token'ları
  app/            Relay React deneyimi: features, reducer, runtime client, audio, i18n
  vehicle/        3D sahne, araç durum makinesi (saf TS)  (WP-05D)
  contracts/      mevcut JSON şemaları (değişmez)
services/relay-runtime/
```

Bağımlılık yönü: `apps → app → {ui, vehicle}`. `vehicle` durum modülü React/three'siz saf TS (testler ve sözleşme için). `ui` hiçbir Relay iş mantığı bilmez.

## 2. Platform adapter'ları

Mevcut `DesktopHostClient` (VERIFIED) → `RelayHost` olarak genelleştirilir:

| Yetenek | Desktop | Web demo | Web yerel (ileride) |
|---|---|---|---|
| runtime bağlantısı | sidecar (Rust supervisor) | yok → demo olay kaynağı | yerel başlatıcı |
| anahtar | Windows Credential Manager | **yok, istenmez** | başlatıcı okur; tarayıcıya gitmez |
| duygu | self-contained SER worker | yok ("demo" etiketi) | runtime |
| görevler | SQLite | bellek içi, "demo" etiketli | SQLite |
| yetenek bayrakları | `capabilities()` | aynı arayüz | aynı |

UI, platform adı yerine **yetenek** sorar (`canStoreKey`, `hasRuntime`, `hasLocalEmotion`).

## 3. Tauri 2 içinde aynı UI

**VERIFIED:** UI zaten Vite çıktısı olarak WebView2'de çalışıyor; host çağrıları tek adapter'da. **PROPOSED:** `apps/desktop` yalnız girişi ve `src-tauri`'yi tutar; `frontendDist` değişmez. **NOT_TESTED:** Tailwind/Radix/R3F'nin release CSP altında davranışı (§6).

Rust host, Python sidecar, Credential Manager, SER v5, Gateway ve Agent **değişmez**. Ses hattı (`React → runtime → Gateway → OpenAI`) aynen kalır.

## 4. Web modları

### A. Demo / önizleme (WP-05E)

```powershell
pnpm install
```
```powershell
pnpm dev:web
```

- `apps/web`, yalnız `localhost:1421`, API anahtarı ve ücretli servis yok.
- Kalıcı **"DEMO — gerçek asistan değil"** şeridi. Senaryolu olay kaynağı aynı reducer'dan geçer (transkript, onay kartı, görev, orb durumları).
- Mikrofon istenmez (isteğe bağlı "seviye önizleme" dahi yapılmaz; ayrı karar).
- Araç modeli: `apps/web/public/local-assets/vehicle.glb` (git-ignored) varsa yüklenir; yoksa **açıkça etiketli** basit yer tutucu araç. Repo klonlayan kişi lisanslı modeli almaz.
- Statik bir site olarak barındırmak "backend" sağlamaz: demo, gerçek asistan **değildir**.

### B. Tam yerel runtime modu (ayrı iş; yalnız tasarım)

Tarayıcı Tauri IPC kullanamaz; küçük bir **yerel başlatıcı** gerekir (`pnpm dev:web:local`):

1. Sidecar'ı stdin bootstrap ile başlatır; `allowed_origins` tam olarak `http://127.0.0.1:<port>`.
2. UI'ı aynı originden servis eder; CORS joker yok; `Host` başlığı doğrulanır (DNS rebinding).
3. WS token'ı yalnız terminalde gösterilen **tek kullanımlık eşleme kodu** ile verilen aynı-origin oturumuna döner; kalıcı saklanmaz.
4. API anahtarını Windows Credential Manager'dan **başlatıcı** okur; tarayıcıya hiçbir zaman gönderilmez.
5. Yalnız loopback; LAN'a açılmaz. Ücretli oturum onayı aynen geçerli.

Ek saldırı yüzeyi (diğer yerel süreçler, tarayıcı eklentileri) nedeniyle ayrı güvenlik incelemesi olmadan uygulanmaz.

**Public barındırma kapsam dışıdır:** sunucu tarafı runtime, kullanıcı kimlik doğrulaması, kullanıcı başına veri izolasyonu, anahtar yönetimi, kota/maliyet kontrolü ve gizlilik metinleri ayrıca gerekir.

## 5. 3D render mimarisi (PROPOSED)

| Seçenek | Değerlendirme |
|---|---|
| Saf three.js | en az katman; React durumu ile elle senkron |
| **React Three Fiber 9.8.2 + Drei 10.7.9** | **seçim**: bildirimsel sahne, `frameloop="demand"`, hazır kamera/yükleme yardımcıları. Eş bağımlılık `react >=19 <19.4` (mevcut 19.3.1 uyar; React yükseltmesi buna bağlanır) |
| AnimationMixer | modelde klip yok → şimdilik gereksiz |
| GSAP 3.15 | gerekmez; lisansı OSS değil ("standard no charge") |
| Hareket | `useFrame` içinde hedefe damping; durum hedefi saf TS'ten |

- `three` 0.187 (MIT). Drei'den yalnız: `CameraControls`/`OrbitControls`, `useGLTF` (uzak decoder'lar kapalı), `Environment` (**yerel** HDR veya `Lightformer`; `preset` CDN'den indirir, kullanılmaz), `ContactShadows` (tek kare/pişirilmiş), `PerformanceMonitor`.
- Kamera: 360° yörünge, dokunma, zoom ve dikey açı sınırları, ön/arka/sol/sağ/iç presetleri, yumuşak geçiş, sıfırla, parçaya odaklan.
- Işık: stüdyo; açık/koyu temaya göre ortam yoğunluğu ve zemin; clearcoat boya; post-processing efekti **yok**.
- Dayanıklılık: Skeleton + ilerleme; WebGL yoksa yedek görünüm; `webglcontextlost` → sahneyi yeniden kur, 2 denemeden sonra yedek; sahne hatası ayrı ErrorBoundary'de, uygulamayı düşürmez.

## 6. CSP — WP-05B'nin ilk teknik kararı

**VERIFIED:** release CSP `style-src 'self'`, `script-src 'self'`, `worker-src 'self'`. Radix ScrollArea/Select ve diyalog kaydırma kilidi `<style>` ekliyor.

| Seçenek | Not |
|---|---|
| a) Radix'in `nonce` desteği + `get-nonce`, CSP'ye derleme başına nonce | güvenlik korunur; Tauri ile sabit nonce üretimi **NOT_TESTED** |
| b) `style-src 'self' 'unsafe-inline'` | basit; stil enjeksiyonuna açık, `script-src` yine kapalı. `04_SECURITY_AND_PRIVACY.md` güncellemesi ve onay gerekir |
| c) enjekte eden bileşenlerden kaçınmak | kısıtlayıcı, kırılgan |

Öneri: paketli build'de küçük bir deneme ile (a); olmazsa gerekçeli (b). 3D için: `blob:` worker ve `wasm-unsafe-eval` **eklenmez** (Draco/KTX2/Meshopt kullanılmıyor).

Diğer güvenlik kuralları aynen: uzak font/doku/CDN yok; yeni Tauri izni yok; model dosyası yalnız paket kaynağından okunur.

## 7. Model dosyasının dağıtımı

Duygu modelindeki desen (VERIFIED mevcut): git-ignored `resources-staging/` → yalnız internal installer. Araç GLB'si de aynı yolu izler; CI modelsiz derler ve yer tutucu gösterir. **Haklar doğrulanmadan internal installer'a da konmaz.**

## 8. Performans hedefleri (PROPOSED; hiçbiri ölçülmedi)

Geliştirme makinesi (VERIFIED): i5-12450H, 15,7 GB, RTX 4050 Laptop + Intel UHD. WebView2 hibrit sistemde tümleşik GPU'yu seçebilir → **alt sınır Intel UHD**.

| Ölçüt | Hedef |
|---|---|
| UI etkileşilebilir (3D'den bağımsız) | ≤ 1,5 sn |
| Araç görünür (yerel dosya) | ≤ 3 sn, öncesinde iskelet |
| FPS (hareket halinde) | RTX 60; UHD ≥ 30 |
| Boşta | `frameloop="demand"`: 0 sürekli kare |
| Ses oturumu sırasında | ≤ 30 fps, DPR ≤ 1,5, gölge güncellemesi kapalı |
| GPU belleği / draw call / GLB | ≤ 300 MB / ≤ 30 / ≤ 8 MB |
| React render | ses karesi başına 0 (mevcut kural) |
| Mikrofon düşen kare, oynatma kesintisi | 3D açık/kapalı arasında **artış yok** |
| Kalite düşürme | `PerformanceMonitor`: DPR → gölge → yansıma → statik görsel |

**En önemli risk:** ses kareleri ana iş parçacığından WS'e gidiyor ve oynatma orada zamanlanıyor. GLB ayrıştırma/shader derleme takılması sesi etkileyebilir. Önlem: oturum başlamadan yükle, oturum sırasında yükleme/derleme yapma, kare bütçesi; yetmezse `OffscreenCanvas` ile sahneyi worker'a taşıma değerlendirilir. Ölçüm: aynı senaryoda 3D açık/kapalı `dropped` sayacı, oynatma boşlukları, p50/p95 yanıt gecikmesi.
