# WP-05D hazırlığı — Garaj sahnesi için teknik not

**Güncelleme (WP-05D.1):** §4'teki CSP riskleri deneyle doğrulandı ve 3D entegre edildi; güncel durum `WP05D1_3D_FOUNDATION_REPORT.md`.

**Tarih:** 2026-11-26 · **Durum (o tarihte):** yalnız not. 3D kod, model veya bağımlılık **eklenmedi**. Model hakları hâlâ `RIGHTS_UNVERIFIED` (`WP05A_BUGATTI_MODEL_AUDIT.md`); lisans doğrulanmadan model dosyaları repoya, Releases'e veya herkese açık bir yere konmaz.

## 1. Bugün hazır olan sınırlar (doğrulandı)

| Sınır | Nerede | Kanıt |
|---|---|---|
| Sahne yuvası: `VehicleStage` `scene` prop'u | `packages/ui/src/dashboard/layout.tsx` | yer tutucu aynı yuvada |
| Garaj `keepAlive`: ilk ziyarette bağlanır, sonra yalnız gizlenir | `workspace/pages.ts`, `workspace/page.tsx` | birim testi; paketli `ui_accept.py`: altı pencere boyutu ve tüm sayfalarda **aynı DOM düğümü** |
| Görünürlük sinyali `useWorkspaceActive()` | `workspace/page.tsx` | birim testi (gizliyken `false`, alt ekranda da `false`) |
| Panel/Sheet geçişi sahneyi yeniden bağlamaz | `workspace/app-shell.tsx` (ana panel hep aynı yerde) | aynı paketli kontrol |
| Sahne genişliği: panel yandayken en az 640 px çalışma alanı | `workspace/panel-fit.ts` | birim testi ve 960–1920 taraması |

Henüz **yok**: sahnenin kendisi, GLB yükleyici, WebGL bağlamı. `useWorkspaceActive` henüz hiçbir gerçek çizim döngüsünde kullanılmıyor.

## 2. Render yaşam döngüsü (WP-05D'de uygulanacak)

Çizim yalnız hepsi doğruyken çalışır:

1. `useWorkspaceActive()` (Garaj görünür),
2. `document.visibilityState === "visible"` (simge durumu ayrı ele alınmalı; `useWorkspaceActive` bunu kapsamaz),
3. tuval ekranda ve boyutu > 0 (gizli sayfa `display:none` olduğundan boyut 0 okunur; yeniden görününce `ResizeObserver` ile yeniden boyutlandır),
4. bir şey değişiyor (kamera, kapı animasyonu). Durağan sahnede **isteğe bağlı çizim** (0 kare/sn); orb'da boşta uygulanan kuralın aynısı.

`prefers-reduced-motion`: otomatik dönüş yok, geçişler anlık. Onay kartı veya Sheet sahnenin üstündeyken özel durum gerekmez.

## 3. Kaynak temizleme

- Sahne yalnız uygulama çerçevesi kapanınca sökülür; sayfa değişimi sökmez. Yine de `useEffect` temizliği tam olmalı: `cancelAnimationFrame`, gözlemciler ve dinleyiciler, süren yüklemeler (`AbortController`), `geometry/material/texture/renderTarget.dispose()`, `renderer.dispose()` ve gerekiyorsa `forceContextLoss()`.
- `webglcontextlost/restored` ele alınmalı; kayıpta yer tutucuya ve kısa bir açıklamaya dönülmeli. Sahne hatası bir hata sınırıyla yalıtılmalı: ses oturumu, onay ve ses çubuğu etkilenmemeli.
- GLB ve dokular bir kez yüklenip önbellekte tutulmalı; her ziyarette yeniden yüklenmemeli.

## 4. CSP: baştan doğrulanması gereken riskler

Yayın CSP'si: `default-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self' ipc: …; worker-src 'self'`. Aşağıdakiler CSP metninden çıkarımdır, **henüz denenmedi**:

- `GLTFLoader` GLB içine gömülü dokuları `blob:` URL'siyle açar; `img-src` ve `connect-src` `blob:` içermiyor.
- Draco/Meshopt çözücüleri WebAssembly ister (`script-src` için `'wasm-unsafe-eval'` gerekebilir).
- KTX2 ve Draco işçileri `blob:` worker kullanır; `worker-src 'self'` engeller.

İlk WP-05D adımı, paketli uygulamada ihlal sayacıyla küçük bir yükleme denemesi olmalı. `'unsafe-eval'` veya `'unsafe-inline'` açılmaz; CSP'de başka bir gevşetme gerekiyorsa ayrı güvenlik kararıdır. Alternatif: harici dokular ve sıkıştırmasız geometri.

## 5. Performans ölçümü

Yöntem: `scripts/windows/ui_anim.py` ile aynı (Chromium süreç CPU'su, Windows "GPU Engine" sayacı), **paketli** uygulamada; hem NVIDIA hem Intel UHD ile.

| Ölçüm | Önerilen kabul sınırı (henüz kararlaştırılmadı) |
|---|---|
| Garaj gizli / simge durumu | 0 çizim |
| Durağan sahne | 0 çizim |
| Etkileşim sırasında kare süresi | ≤ 33 ms (tümleşik GPU) |
| İlk model yükleme, bellek artışı | ölçülüp raporlanır |
| Draw call, üçgen, doku belleği | `renderer.info` ile raporlanır (denetimdeki model: 92.946 üçgen) |
| Ses | konuşma sırasında 3D açık/kapalı kıyas: düşen mikrofon karesi ve oynatma kesintisi yok |

Başlangıç değeri: konuşma sırasında orb + dalga formu tek çekirdeğin yaklaşık %40'ını kullanıyor (R1 ölçümü, Edge, 12 mantıksal çekirdek). 3D bunun üstüne eklenir; ses hattı önceliklidir.

## 6. Açık kararlar

Model lisansı ve marka-nötr kuralıyla çelişki; üç.js benzeri bağımlılık seçimi; araç komutlarının onay politikası; GPT-Live araç bütçesi. Hiçbiri bu pakette kararlaştırılmadı.
