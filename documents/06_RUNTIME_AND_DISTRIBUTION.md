# 06 — Runtime, Windows entegrasyonu, paketleme ve dağıtım

**Relay / v0.2-draft / 2026-11-23 / statü: dağıtım tasarımı ve doğrulama planı**

## 0. Güncel Windows dağıtımı (0.1.0-rc.1)

Aşağıdaki bölümler tasarım tarihçesidir; uygulanan durum budur:

- **Paket:** NSIS, kullanıcı başına kurulum (yönetici gerekmez), imzasız; `%LOCALAPPDATA%\Relay`. WebView2 yoksa Microsoft'tan indirilir.
- **İçerik:** `relay-desktop.exe` (Tauri), `relay-runtime\` (PyInstaller onedir; Python, Gateway, Agent, ONNX Runtime dahil), `THIRD_PARTY_NOTICES.txt`. INTERNAL profilde ek olarak `models\emotion\ser_v5_runtime`.
- **Süreç:** ana süreç sidecar'ı başlatır, kapanınca sonlandırır; tek örnek.
- **Veri:** `%APPDATA%\app.relay.desktop` (görevler, tanılama); anahtar Kimlik Bilgisi Yöneticisi'nde. Güncelleme ve kaldırma kullanıcı verisini silmez.
- **Profiller ve haklar:** [LICENSES_AND_NOTICES](LICENSES_AND_NOTICES.md). **Release:** [DEVELOPER_GUIDE](DEVELOPER_GUIDE.md).

## 1. Varsayılan kullanıcı deneyimi

Kullanıcı bir Windows installer indirir, kurar, Relay'i açar ve OpenAI API anahtarını girer. Kullanıcıya Python, pip, Node, Rust veya Docker kurdurulmaz. Gerçek ses için internet ve OpenAI hesap erişimi gereklidir. Sandbox'a ihtiyaç duyan P2 araçları kurumsal politika izin veriyorsa ayrıca etkinleşir.

## 2. Paketleme topolojisi

```text
Relay Windows Installer (NSIS / MSI, değerlendirilecek)
  ├── Tauri.exe (Rust host + Windows WebView2 UI shell)
  ├── Frontend assets (React build)
  ├── relay-runtime.exe (bundled Python sidecar; x64)
  ├── schema/capability/model catalog manifests
  └── release metadata + checksums
```

Önce **sidecar executable proof-of-concept**: PyInstaller `onedir`/`onefile` ve alternatif bundler kıyasla. `onefile` çıkarma gecikmesi, antivirüs false-positive, Python dep/native DLL, cold-start, exe boyutu ve shutdown davranışları ölçülmeden tercih sabitlenmez.

Tauri `bundle.externalBin` ve hedef triple ile exe paketleme; Tauri v2 `plugin-shell` üzerinden sidecar başlatılabilir. Ancak **shell izinlerini genel komut yürütmeye açmayın**; yalnız paketli `relay-runtime` ikili dosyası ve sabit startup args kabul edilir. Tercihen Rust supervisor başlatır, JS'e serbest shell API verilmez.

Kaynak: https://v2.tauri.app/develop/sidecar/ ve https://v2.tauri.app/distribute/windows-installer/

## 3. Process startup/stop state machine

```text
NOT_RUNNING
 → STARTING (singleton lock + child spawn)
 → HANDSHAKING (private nonce + protocol version)
 → HEALTHY (ready response, plugin/provider caps)
 → RUNNING (UI local WS auth, microphone izin verildiğinde audio)
 → STOPPING (audio stop, WS close, pending approval revoke)
 → STOPPED (child cleanup, ports released)

Her aşama → FAILED (user-visible recovery, bounded restart)
```

- Boot sequence'de splash animasyonu readiness'a körü körüne bağlanmaz; animasyon bittiğinde ana ekran açılır, hazırlık status'ü görünür.
- Tek child process; ikinci Relay instance için kilit ve pencereyi odaklama kararı. Port ilk available loopback ephemeral port olarak seçilir; sabit 8765 gibi çakışan port yok.
- Child watchdog heartbeat; sağlık kontrol aralığı aşırı sık değil; exponential backoff ve restart cap (örnek: 3 deneme / belirlenen pencere); session yeniden bağlanırken eski auth invalid.
- Graceful stop timeout + process tree kill; Windows Job Object gibi mechanism incelenecek. Kapanışta dosya handle, mic track, WebSocket, sqlite transaction temizliği doğrulanır.
- Crash sonrası SQLite integrity/recovery; migrate işleminde backup ve failure path. Veri kaybı/duplike tool yürütümü önlenir.

## 4. Secret handoff ve runtime API

Anahtar OS secret store'dan Rust'ta erişilir. Python sidecar'ın provider bağlantısı açabilmesi için yalnız o oturuma gereken secret, authenticated private IPC ile aktarılır. Console/stdout, child command line, process environment ve crash report gizli taşıyıcı olarak kullanılmaz. Python memory'deki secret'ın kalma süresi minimal tutulur ve log redaction gereklidir.

**Kullanıcı API key'ini kaydetmiş olsa da** frontend'e tekrar açık göndermeyiz. UI `configured: true/false` gibi bir meta bilgi alır. `validate-key` işlemi başarısızsa secret'ın son karakteri dahi telemetriye düşmez.

## 5. Windows keşfi ve dosya yolları

- Desktop, Documents, Downloads, Pictures için Windows Known Folder ID ve OS API. `%USERPROFILE%\Desktop` sabit varsayılmamalı.
- OneDrive KFM/redirect, Türkçe profiller, özel sürücü, erişilemeyen/olmayan klasörler; arıza türü ayrı UI.
- İlk kurulumda dosya içeriği taraması yapılmaz. Kullanıcı bir klasörü açmayı istediğinde hedef o anda resolve edilir; startup cache yalnız display metadata, path hash/permission, TTL ve invalidation ile sınırlı.
- Network/UNC path, junction/reparse point ve file association özel risk olarak ele alınır.
- Uygulamaların keşfi: önceden bilinen Windows App IDs/registered entries üzerinde korumalı katalog. Registry taraması bounded ve hesap kapsamlı; modelin `exe` path üretmesi yasak.

## 6. Bağımlılık izolasyonu

- Python proje için lockfile/requirements hash; önceden yapılmış x64 wheel ve exe bundle. Kullanıcının global Python/site-packages'i kullanılmaz.
- TS `pnpm-lock.yaml`, Rust `Cargo.lock` CI'da sabit. Sidecar build artifact ve Tauri build artifact SHA-256 release manifest'te tutulur.
- Third-party licences/SBOM; bağımlılık güncelleme ve CVE review; OpenAI model/catalog versiyonları ayrıca.
- `kaiwen-agent==0.8.0b1`, `kaiwen-gateway==0.1.0b2` güncel tasarım referansıdır; kurumsal dağıtım için **uyumluluk testli versiyon matrisi** çıkmadan bu pinlerin çalıştığı iddia edilemez.
- Kaiwen Design npm yayın erişimi/integrity kontrolü; yoksa local workspace/tagged build ve lisans incelemesi.

## 7. Ayarlar ve veri dizinleri

- Per-user config data OS-resolved app data directory; sabit `C:\Users\...` yok.
- SQLite `relay.db`: `tasks`, `preferences`, minimal `audit`; migrations açık numaralı.
- Settings changes: model/voice/key değişimi varsa aktif session'ı açıkça sonlandır/yeni session oluştur; tema anlık değişebilir.
- Diagnosis/redacted logs: dönen byte, TTL/retention, kullanıcı onayıyla export; telemetry varsayılan kapalı.
- Kullanıcı data deletion: geçmiş, tasks, settings ve credential silme akışları ayrı, şeffaf.

## 8. Update ve dağıtım politikası

P0/ilk demo installer elle güncellenebilir. Auto-update P1/P2; uygulama güncellemeden önce sidecar lifecycle güvenli kapanmalı, migration ve geri alma test edilmeli. Release notes, version, manifest, checksum ve mümkünse code-sign certificate. Windows SmartScreen etkisi ve şirket IT politikaları pilot cihazda test edilir.

Network proxy / VPN / endpoint security engeli kurumsal cihazlarda görülebilir; error ekranına teşhis konur, silently insecure TLS fallback yapılmaz.

## 9. Temiz Windows test matrisi

| Vaka | Sonuç beklentisi |
|---|---|
| Python yüklü değil | Relay yine açılır |
| Docker yüklü değil | normal ses+tasks çalışır; sandbox disabled |
| OneDrive Desktop redirect | doğru folder resolve |
| OneDrive yok | standart known folder resolve |
| WebView2 yok/eski | installer kontrollü prerequisite sunar |
| Kullanıcı admin değil | demo yetkili kapsamda çalışır |
| Mikrofon izni reddedildi | ses çalışmaz, UI yönerge verir, crash yok |
| VPN/proxy/TLS issue | anlaşılır hata, gizlilik/güvenlik düşürülmez |
| İkinci instance açıldı | tek child/session policy korunur |
| App force-kill/reboot | orphan/port leak yok, safe DB recovery |
| Windows Defender/EDR | installer + sidecar launch smoke raporu |

## 10. M0 paketleme deneyi

1. Minimal Tauri React penceresi, `.exe` sidecar.
2. Rust ile start/ready/stop, fake Python health endpoint.
3. Authenticated loopback WS üzerinden 100 küçük contract event round-trip.
4. Windows idle startup times/CPU/RAM ölçümü.
5. Temiz VM, no Python/Docker koşulunda installer doğrulama.
6. Sonra gerçek Gateway/Agent build ve OpenAI live smoke.

**İlgili belgeler:** 02 mimari, 03 protokoller, 04 güvenlik, 07 test, 08 yol haritası.

## 11. v0.2 — Emotion modelinin Windows installer içine alınması

**Ürün hedefi** değişmedi: kullanıcı yalnız bir Windows installer açar; normal ses görüşmesi için Python, pip, Docker, CUDA veya ayrı model indirimi istemez. Duygu modeli `.exe` içine fiziksel olarak sıkıştırılmak zorunda değil; bir installer içindeki **versiyonlu ve hashli veri dosyası** olarak dahil edilir.

### 11.1 Önerilen build/installer layout

```text
Relay-Setup-x64.exe     # installer; imza/sha256 release aşamasında
install-dir/
  Relay.exe              # Tauri + Rust + React/WebView frontend
  relay-runtime.exe      # pinned Python binary sidecar
  models/emotion/
    manifest.json        # input/output contract, model + preprocessing hashleri
    model.<format>       # ONNX / safetensors / doğrulanmış başka format
    labels.json          # yalnız gerekiyorsa; manifestte referanslı
  runtimes/              # gerekirse hedef platforma uygun CPU inference libs
```

`.onnx` örneği ONNX desteğinin kanıtı değildir. Hangi runtime/model formatı kullanılacağı model sahibinin örnek inference koduyla test edilecek. ONNX conversion doğruluk/pariteyi bozuyorsa zorlanmaz. CPU-only baseline her temiz Windows testinde birinci hedeftir. `.pt/.pth` checkpoint'ler güvenilmeyen pickle yüklemesine yol açabilecek şekilde doğrudan dağıtılmaz.

### 11.2 Version pin ve artifact doğrulama

1. `model manifest`: model ID, sürüm, kaynak/izin belgesi, format, sha256, boyut, label sırası, sample rate, frame/window, preprocessing sürümü, runtime minimum sürümü, test fixture hash.
2. CI build pipeline: kaynak → güvenli format export (uygunsa) → orijinal/test fixture parity → SHA-256/SBOM → paket. Model değişince otomatik karşılaştırma.
3. Başlangıçta Rust/sidecar yalnız **beklenen install directory** altındaki artefact'ı okur, hash ve manifest şemasını doğrular. Bozuksa emotion `unavailable`, **canlı ses özelliği açılır**.
4. Model dosyası varsayılan çalışma dizini olan `AppData` içine keyfî kopyalanmaz; kullanıcı tarafından değiştirilebilir dizinden çalıştırılmaz. Update atomik ve geri alınabilir.
5. Tauri/Windows installer ile birlikte lisans ve üçüncü taraf notice dosyaları taşınır. Arkadaşın modelinin **redistribution right** yazılı olarak onaylanmadan dağıtılmaz.

### 11.3 Tek sidecar mı, ayrı worker mı?

**Aşama A (baseline):** Tek `relay-runtime.exe` içinde emotion inference thread/executor üzerinde deney. Model yükü ses akışı event loop'unu, Python GIL'ini veya UI'yı etkiliyorsa **Aşama B:** yerel, ayrı düşük yetkili `relay-emotion-worker.exe` alt sürecine yükselt. İki biçim arasında sözleşme aynı (`EmotionWorkerPort`) kalır. Ürün Docker zorunluluğu taşımaz. Her iki yaklaşımda:

- voice/control hatları emotion'dan bağımsız, bounded buffer; eski pencere atılabilir.
- Worker başladığında modelin ilk yükleme süresi ölçülür; splash gösterimi modele kilitlenmez. Kullanıcı `off` iken worker çalıştırılmaz.
- Rust supervisor max 1 instance, kontrol edilmiş port/pipe, short-lived handshake token, restart budget, graceful shutdown, watchdog sağlar.
- Model + runtime yalnız CPU ile çalışabilmeli hedefi; GPU opsiyonel optimizasyon ama zorunlu değil.
- CPU thread sayısı benchmarkla sabitlenir, speech jitter artıyorsa worker throttling/suspend uygulanır.

### 11.4 Windows sistem/önkoşul matrisi

| Sistem | Test | Beklenen |
|---|---|---|
| Windows 11 x64 temiz VM | no Python/Docker/CUDA | API key ile voice; emotion onaylanırsa local inference |
| Windows 11 x64, OneDrive Desktop | known folder keşfi | doğru OS API; emotion model dosyası etkilenmez |
| Düşük RAM/CPU referans makine | model loading/stress | emotion degrade/disable; voice korunur |
| Antivirüs/kurumsal EDR | signed installer + child binary | engellenirse güvenli hata; bypass etmeye çalışma |
| Installer güncellemesi yarıda kesildi | atomic model swap/restart | yarım model çalıştırılmaz; rollback veya emotion unavailable |
| Windows 10 x64 | kurum politikası ile ayrı karar | destek doğrulanmadan vaat edilmez |

### 11.5 Kullanıcı verisi ve config

- Uygulama durumu/consent ve tercih: güvenilir `AppData` config/DB; modelin ham audio pencereleri diske yazılmaz.
- `emotion_mode` kapalı varsayılan. `adaptive` için revokasyona duyarlı ayrı boolean / consent sürümü + zaman damgası; gerektiğinde hukuki gereklilikler uyarınca **minimal** denetim kaydı, ses ve skor kalıcı değil.
- Modelin package license/owner bilgisi kurulum ekranında ve “Hakkında” bölümünde gösterilir. Kişisel/kurumsal sırlar telemetry ile gitmez.

**Referans:** [09 — Emotion Engine](09_EMOTION_ENGINE.md), [04 — Güvenlik](04_SECURITY_AND_PRIVACY.md).

## 12. Gerçekleşen paketleme (WP-02/WP-03R, 2026-11-24)

- Sidecar: PyInstaller 6.16.0 onedir, `upx=False`; Tauri external resource olarak `<install>/relay-runtime/` altında. Yalnızca çalışan host exe'sinden türetilen yoldan başlatılır.
- Installer: Tauri NSIS `currentUser` (yönetici izni yok), imzasız. Kurulum `%LOCALAPPDATA%\Relay`; kullanıcı verisi `%APPDATA%\app.relay.desktop` sessiz kaldırmada **korunur** (smoke testinde canary dosya ile doğrulanır).
- Ölçüm (bu makine, n=1 kurulum/kaldırma çifti): kurulum 3,0 sn, kaldırma (uygulama çalışırken) 1,8 sn, yeniden kurulum 2,4 sn.
- Kısayol: Tauri kaldırıcısı `Relay.lnk`'yi yalnız hedefi kendi `$INSTDIR`'ı ise siler. Çoklu klasör kurulumlarında kısayolun kalması olası bir nedendi (birebir yeniden üretilemedi; iki klasörlü senaryo temiz bitti); `installer-hooks.nsh` kayıtlı kurulum kalmadığında kısayolu da siler.
- `uninstall.exe` normalde %TEMP%'e kopyalanıp hemen döner; otomasyon "bitti" demeden önce kurulum klasörünün kaybolmasını beklemelidir (smoke script bunu yapar).
- Emotion modeli: varsayılan installer modelsiz üretilir ve "Emotion Engine dahil" diye etiketlenmez (`BLOCKED_RIGHTS`, bkz. 09).

## 13. WP-04: mikrofon, çıkış cihazı ve model dağıtımı (2026-11-24)

- **WebView2/Tauri:** AudioWorklet `/worklets/pcm-capture-worklet.js` yolu paketlenir (`dist/worklets`, CSP `script-src 'self'`). WebView2 mikrofon iznini kendi istemiyle sorar; Relay izin durumunu `navigator.permissions` ile okur ve reddedilmişse `MIC_DENIED` + Windows Gizlilik yönlendirmesi gösterir. Çökme yok (testli).
- **Çıkış cihazı:** Chromium tabanlı WebView2'de `AudioContext.setSinkId` mevcuttur (Chromium 156 Claude tarayıcı bölmesinde doğrulandı; kurulu uygulamada `NOT_TESTED`). Desteklenmezse Windows varsayılan çıkışı.
- **İki ayrı dağıtım:** (1) **modelsiz genel installer** (CI'da üretilen; "Emotion Engine dahil" denmez), (2) **kurumsal model dahil build** — yalnız model dağıtım yetkisi doğrulandıktan sonra, model klasörü `resources/models/emotion/ser_v5_runtime/` altına konup ayrıca paketlenir. Bugün (2) üretilmedi.
- **Model çözümleme:** dev: `RELAY_EMOTION_MODEL_DIR`; paket: `<kurulum>/resources/models/emotion/ser_v5_runtime` varsa. Model yoksa/doğrulanamazsa duygu "kullanılamıyor" gösterir, ses asistanı çalışır.
- **Yerel/kurum içi model testi (kurulu uygulama):** `RELAY_EMOTION_MODEL_DIR` (dış model klasörü) ve `RELAY_EMOTION_PYTHON` (numpy+onnxruntime+relay-runtime kurulu bir Python, örn. repo `.venv`) ile donmuş sidecar worker'ı bu yorumlayıcıyla başlatır; gerçek paketli sidecar ile `ready` durumu doğrulandı. Klasör yine SHA-256 listesiyle doğrulanır; hiçbir şey paketlenmez veya yüklenmez. Ayarlanmazsa `MODEL_NOT_PACKAGED`.
- **Donmuş sidecar sınırı:** duygu worker'ı yorumlayıcı + numpy/onnxruntime ister; PyInstaller sidecar bunları paketlemez (`MODEL_NOT_PACKAGED`). Model dahil build için worker'ın donmuş sidecar içinden (`relay-runtime.exe --emotion-worker`) başlatılması ve bağımlılıkların paketlenmesi gerekir (yapılmadı).
- **CI artifact:** build ve duman testi sonucu ile artifact yüklemesi ayrı raporlanır; installer SHA-256 iş özetine yazılır. Hesap düzeyi depolama kotası dolarsa yükleme `FAILED` olarak görünür, build yeşili korunur ama "indirilebilir" iddiası yapılmaz. Relay deposunda saklı artifact yoktur; kota başka depo/hizmet kullanımından geliyor olabilir (kota GitHub hesap ayarlarından çözülür).

## 14. Self-contained emotion installer (2026-11-25)

**Seçilen yaklaşım:** model + çalışma ortamı installer'a gömülü (internetsiz çalışır). İndirme alternatifi seçilmedi: kurum içi erişim kontrollü bir model sunucusu yok, ilk açılışta internete bağımlılık ve yarım indirme/kimlik doğrulama yüzeyi ekler; model ~97 MiB (sıkıştırılmış installer toplamı ~90 MiB) olduğundan gömmek teknik olarak uygun.

| Parça | Boyut |
|---|---|
| Modelsiz installer (CI) | ~12,9 MiB → numpy+onnxruntime eklenince ~40 MiB sınıfı (CI'da ölçülür) |
| Kurum içi installer (model dahil) | **89,84 MiB** |
| Kurulu toplam | 203 MiB |
| `relay-runtime` (sidecar + numpy + onnxruntime) | 103 MiB (önceden 30 MiB: +73, onnxruntime 45, numpy+libs 27) |
| Model dosyaları (doğrulanmış 24 dosya) | 96,6 MiB (tam klasör 437 MiB; fp32 354 MiB, WAV, belgeler paketlenmedi) |

- **Düzen:** `<kurulum>\models\emotion\ser_v5_runtime\` (Tauri resource). Host bu klasörü kendiliğinden bulur; kullanıcı ayarı yok.
- **Worker:** `relay-runtime.exe --emotion-worker <model> <threads>` (aynı exe); kurulum klasöründe `python.exe` yoktur.
- **Build:** `python scripts/windows/stage_emotion_model.py --confirm-internal` (hash doğrular, `resources-staging/` altına kopyalar) → `pnpm build:installer:internal` → çıktı kurum içi dağıtım için `installers-internal/` altında. CI `pnpm build:installer` (modelsiz) kullanır ve modelin paketle gelmediğini doğrular.
- **Yaşam döngüsü:** açılışta yönetilen klasör bulunur; mod `off` iken worker yok (0 süreç, ek RAM yok); `visual_only` açılınca worker başlar, hash doğrulanır, durum `ready`; son opt-in yeniden başlatmada korunur. Bozulma/çökme ses oturumunu etkilemez; arayüzde "Onar / Yeniden dene".
- **Geliştirici modu:** debug derleme veya `RELAY_DEVELOPER_UI=1` ile harici model/Python seçici görünür (saklanan seçim yalnız bu modda geçerli).
