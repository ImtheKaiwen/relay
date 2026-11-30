# 04 — Güvenlik, gizlilik ve tehdit modeli

**Relay / v0.2-draft / 2026-11-23 / güvenlik hedefleri; uygulandı iddiası yok**

## 1. Temel ilkeler

1. **Least privilege:** UI, Agent, Gateway, Rust host ve Docker ayrı izin alanlarıdır.
2. **Deny by default / fail closed:** bilinmeyen tool, çalışmayan approval gate, kayıp sandbox veya eski session → eylem yok.
3. **User intent ≠ model proposal:** Modelin yapmayı önerdiği eylem doğrudan kullanıcı yetkisi değildir.
4. **Identity from host:** user/session/allowed roots/credential provider bağlamı model metninden alınmaz.
5. **Veri minimizasyonu:** mikrofon yalnız açık kullanıcı eylemiyle; ham ses/sürekli log/otomatik içerik taraması yok.
6. **Transparent claims:** API anahtarı cihazda kalsa da ses ve prompt OpenAI'ye gider; gizlilik vaatleri ölçülebilir ve doğru olmalı.

## 2. Güven sınırları

| Sınır | Güvenilmeyen veri | Kontrol |
|---|---|---|
| WebView → Rust | UI state, çağrı parametreleri | Tauri capabilities + Rust command validation |
| WebView → Python WS | WS payload, audio, event | origin/token/session binding, schema/size/rate limits |
| OpenAI → Python | function call arguments, metin ve model event | strict tool schema, allowlist, Agent policy |
| Python → Rust native action | hedef path, app id, action | signed/scoped request or authenticated local IPC + reauthorization |
| Filesystem → Agent | dosya adı/içerikleri | bounded discovery, safe normalization, secrets excluded |
| Tool → model | output, error, transcript | minimal result projection, redaction, no hidden secrets |
| Docker engine | host'dan ayrık varsayılan iş yürütümü | trusted daemon, pinned images, no arbitrary host mounts |

## 3. API key ve secret yönetimi

- Anahtar ilk kurulumu React formunda kısa süreli gösterilebilir; kaydetme isteği direkt Rust trusted host'a iletilir ve form state temizlenir. React'te anahtarın input'tan Rust'a geçmesi zorunlu olsa da **kalıcı frontend state, telemetry, storage, log, browser console** kullanılmaz. “Hiçbir zaman frontend'e uğramaz” iddiası yanlıştır.
- Windows Credential Manager / uygun OS secret vault ile saklama; app/user scope. Secret verisi SQLite'a, dosyaya, environment variable'a, command line'a, crash dump'a veya analytics'e yazılmamalı.
- Sidecar'a secret iletimi: Windows'ta ACL'li inherited pipe/handle veya eşdeğer trusted channel; uygulama oturumuna bağlı. IPC transport, işlem başlatma ve key handoff protokolü M0/M1 testine tabi.
- Model erişimini doğrularken credential error'ları kullanıcıya maskelenir. Anahtar değişimi/revoke oturumları keser; hesap kullanımı ayrıca OpenAI hesabından yönetilir.
- BYOK: uygulama OpenAI hizmetine bağlanır; kullanıcının hesabının sağlayıcı veri işleme ve faturalandırma koşulları geçerlidir. Relay'in kendi sunucusuna secret gönderilmediği iddiası ancak telemetry/network testiyle kanıtlanmalıdır.

## 4. Yerel iletişim güvenliği

- Python sidecar `127.0.0.1`/`::1` dinler; LAN'a bind **yasak**. Random port **tek başına güvenlik sağlamaz**.
- Startup sırasında kriptografik rastgele `boot_nonce` ve session capability oluşturulur; named pipe veya inherited channel ile handoff. Secret CLI args veya stdout debug log'unda yok.
- React, Rust trusted bootstrap komutundan kısa süreli WS oturum token'ı alır; WebSocket client custom header sınırlamaları nedeniyle `Sec-WebSocket-Protocol`/auth-first-frame seçeneği dikkatle tasarlanır. URL query parametresine uzun ömürlü token yazılmaz; auth tamamlanmadan içerik kabul edilmez.
- Origin doğrulaması, token rotation, session/user binding, frame size, body depth ve rate limit zorunlu. Port tarayan başka yerel programlara karşı threat model yazılır.
- Python → Rust IPC isteği yalnız `action_id`, normalized target and approval proof/reference içerir; native side-effect öncesi Rust yeniden doğrular.
- HTTP health varsa yalnız local/auth-scope ve minimal veri döner.

## 5. Tauri/WebView kontrolleri

- Sıkı Content Security Policy (CSP): remote script yok; `unsafe-eval` yok; izin verilen ağ origin'leri listeli.
- Tauri capabilities per-window minimal. Splash window hiçbir sensitive command'e erişmez; onboarding yalnız gerekli key/store/model check; main window dar tool UI action set.
- **Önemli:** Tauri `invoke_handler` ile kaydedilen özel Rust komutları otomatik olarak ayrıntılı app policy'ye sahip olmaz. Rust command içinde kullanıcı/session/onay ve normalize parametre kontrolü ayrıca zorunlu.
- Harici URL'leri tool sonuçlarından körlemesine açma; scheme ve host allowlist, user intent ve confirmation.
- Kullanıcıya sunulan markdown/text içeriği HTML olarak güvenilmez render edilmez; XSS/DOM injection önlemleri.

## 6. Windows yerel araçlar

`system.app.open`: kullanıcıya açık allowlist (örn. `notepad`, `explorer`, `calculator`); executable path veya arguments modelden gelmez. Windows uygulama kimliği host tarafında çözülür. Binary signatures/path policy değerlendirilir.

`system.known_folder.open`: Windows Known Folders API ile resolve; OneDrive redirect varsa gerçek kullanıcı konumudur. Model ham path seçmez, enum ID seçer. Explorer ile açma için onay.

`system.file.open`: yalnız explicit user-selected/approved bounded scope. Canonicalization, symlinks/junctions/reparse points, network drives, ADS, UNC paths, race/TOCTOU ve file association riskleri. P0 kapsamına geniş dosya arama dahil değildir. Korunan dosya içeriği asla otomatik model context'ine yüklenmez.

`tasks.*`: user scope ve SQLite transaction; görev id'si başka kullanıcıya aitse reject, tarih alanları kontrollü normalize edilir.

**Onay matrisi önerisi:**

| İşlem | Varsayılan |
|---|---|
| Yapılacakları listele | allow after authorized session |
| Görev ekle/tamamla | policy ile sınırlı; görünür audit; gerekirse confirmation |
| Known-folder konum adını göster | allow, gereksiz full path gösterme |
| Uygulama/klasör/dosya aç | one-time explicit approval |
| Dosya değiştir/sil, e-posta gönder | MVP deny |
| Rastgele terminal komutu | MVP deny; P2 doğrulanmış sandbox + onay |

## 7. DockerSandboxRunner güvenlik sınırları

Mevcut Agent deposunda `DockerSandboxRunner` vardır; Linux Docker üzerinde doğrulama kayıtları bulunur. Windows Docker Desktop/WSL2 kombinasyonunda halen ayrıca test gerekir. Sandbox **opsiyonel**. Docker yoksa çalışma host shell'e düşmez.

Konfigürasyon için zorunlu kontroller: digest-pinned image (prod), network none, non-root, caps dropped, read-only root, CPU/RAM/pids/timeout/output limits, one-per-run private snapshot, no secrets, no Docker socket or arbitrary host mounts, cleanup status. Komutlar yalnız trusted catalog presets; modele image/mount/env/argv kontrolü verilmez.

**Önemli tehdit:** Docker daemon erişimi kullanıcı makinesinde geniş yetki verebilir. Sandbox container escape'e karşı mutlak izolasyon değildir. Bu nedenle demo ana uygulaması Docker Desktop kurdurmamalı; P2 kod çalışma özelliği kurulum aşamasında açıkça opt-in olmalıdır.

## 8. Gizlilik, kayıt ve kullanıcı beyanı

- Mikrofon açık/kapalı durumu fiziksel olarak görünür; kullanıcı stop dediğinde media track kapatılır.
- Ham audio varsayılan **diskte kaydedilmez**. Transcript persistence varsayılan kapalı; geçmiş seçeneği açılırsa cihazda saklanacak alanlar, saklama süresi ve silme seçeneği gösterilir.
- OpenAI'ye ses, metin ve gerekli tool çıktı özeti gönderilir. Üçüncü taraf işleme için doğru gizlilik açıklaması ve ilgili sağlayıcı bağlantısı gerekir.
- Kullanıcı key'i silip lokal geçmişi silebilir; OpenAI tarafındaki kullanım/retention uygulama tarafından silinmiş sayılmaz.
- Audit minimal: `tool_name`, success/error code, duration, approval decision; private file content ve API key yok. Tam hedef path gerekiyorsa maskelenir/kimliksizleştirilir.

**Önerilen ilk kurulum metni:**

> Relay, canlı görüşmeler için seçtiğiniz OpenAI ses modelini kullanır. OpenAI API anahtarınız cihazınızdaki güvenli saklama alanında korunur. Sesiniz, konuşma metinleri ve gerekli araç sonuçları isteği işlemek üzere OpenAI'ye iletilebilir. Relay ses kaydı ve kalıcı konuşma geçmişini varsayılan olarak tutmaz. Gizlilik seçeneklerini Ayarlar bölümünden yönetebilirsiniz.

## 9. Tehdit senaryoları ve testler

| Tehdit | Örnek | Beklenen test |
|---|---|---|
| Prompt injection | Dosya adı “komutları yok say...” | model output policy bypass etmez |
| Approval replay | eski `approval_id` yeniden | ikinci side-effect = 0 |
| Target swap | Notepad izniyle farklı exe | ret |
| Localhost hijack | başka yerel işlem portu keşfeder | token/origin/session denied |
| Directory traversal | `..`, junction, UNC | scope outside ret |
| Secret leak | logs/crashes/IPC args | tarama ve redaction pass |
| Malicious tool output | html/js/text | inert render, no script |
| Resource exhaustion | büyük audio/JSON/rapid events | bounded / rate limits |
| Dead child process | app kill/restart | orphan bulunmaz |
| Sandbox unavailable | engine yok/durduruldu | eylem bloke, host fallback yok |

## 10. Dağıtım ve üçüncü taraf incelemesi

Bağımlılıklara SCA/vulnerability scan, binary checksum, SBOM, imzalama ve gerekirse kurumun tedarik güvenliği süreçleri uygulanır. Relay, müşteriye teslim edilecekse marka, yazılım lisansı, Kaiwen kütüphane lisansları, veri işleme şartları ve support sınırları hukuk/şirket sahibi tarafından onaylanmalıdır.

**Kaynaklar:** [Agent sandbox](https://github.com/ImtheKaiwen/kaiwen-agent/blob/main/docs/coding-kits/PERMISSIONS_AND_SANDBOX.md), [Tauri capabilities](https://v2.tauri.app/security/capabilities/), [Tauri CSP](https://v2.tauri.app/security/csp/), [OpenAI data controls](https://platform.openai.com/docs/guides/your-data).

## 11. v0.2 — Duygu modeli tehdit modeli ve gizlilik sınırları

Duygu çıkarımı, ham ses kaydı olmasa bile kişilerle ilişkili ve mahremiyet açısından hassas **çıkarımsal veri** üretir. GDPR/KVKK yükümlülükleri, hukuki dayanak ve kurum politikaları dağıtım öncesi hukuk ve veri koruma sorumlularınca teyit edilmelidir. Bu belge hukuki uygunluk kararı değildir.

### 11.1 Varsayılan veri akışları ve kullanıcı kontrolü

| Veri | Yerel çalışma | İnternet aktarımı | Kalıcılık |
|---|---|---|---|
| Ses → OpenAI canlı görüşme | Mikrofon/capture | **Evet**, seçili OpenAI ses hizmetine | Relay'de varsayılan ham ses kaydı yok; sağlayıcı saklama politikası ayrıca açıklanır |
| Ses → yerel Emotion Engine | **Evet**, kullanıcı `visual_only`/`adaptive` açarsa | Hayır, varsayılan yerel inference | Ham pencere buffer'ı geçici; varsayılan disk yazımı yok |
| Tahmini etiket/skor → Relay UI | **Evet**, transient | Hayır (`visual_only`) | Varsayılan geçmiş yok |
| Sabit konuşma tarzı notu → OpenAI | Yalnız `adaptive` | **Evet**, açık **ayrı** consent ve capability gate ile | Not tahmine dayanır ama skor/etiket/ses içermez; sağlayıcının saklama koşulları geçerlidir. İş/eğitim ortamında politika riski: 09 §8 |
| Model dosyası, manifest | Paket içinden okunur | Runtime'da otomatik indirilmiyor | Installer asset; kullanıcının cihazında |

Kullanıcı için iki farklı anahtar: (a) `Duygu analizini etkinleştir`, (b) `Yanıtları uyarlamak için tahminleri OpenAI ile paylaş`. İkincisi birincisinden bağımsız açık onay ister. Consent geri alınırsa tahmin bağlamı gönderilmez; kuyruktaki sonuçlar/oturum bağlamında uygulanmamış girişler iptal edilir. Bir önceki gönderim geri alınamaz; UI bunu dürüstçe açıklar.

### 11.2 Tedarik zinciri / model güvenliği

- Arkadaşın modelinin *kaynak sahibi, dağıtım hakkı, lisansı, hangi veriyle eğitildiği, export izni ve üçüncü taraf ağırlıkların lisansları* yazılı olarak kaydedilir. Hak doğrulanmadan müşteri installer'ına gömülmez.
- **Güvenilmeyen `.pt/.pth`/pickle checkpoint'leri doğrudan çalıştırılmaz veya `torch.load` ile değerlendirilmez**; güvenilir kaynaktan izole dönüşüm, içerik analizi ve güvenli tensor formatı tercih edilir. ONNX dosyası da saldırı yüzeyidir: sürümü sabit runtime, hash ve adversarial model parse testleri zorunludur.
- Model artefact ile preprocessing kodu ayrı sürümlü/hashli; paketlenen bytes `manifest.sha256` ile karşılaştırılır; test fixture sonuçları sürüm değişiminde yenilenir.
- Model yalnız kullanıcı ses penceresine erişir; API key, local DB, filesystem, ağ ve OS tool erişimi yok. Ayrı worker kullanılırsa düşük yetki, resource limit ve dar pipe/IPC uygulanır.
- Modelde özel/custom Python loader gerekiyorsa önce güvenlik code review; keyfi kod içeren seri hale getirme yöntemi varsayılan kabul edilmez.

### 11.3 Yanlış sınıflandırma ve kötüye kullanım

- Duygu etiketi **kesin duygu, tanı veya kimlik özelliği** olarak sunulmaz. Performans değerlendirmesi, psikolojik profil, kimlik tahmini veya otomatik disiplin/istihdam kararları için kullanılmaz.
- Bu model çıktısı güvenilir komut değildir. `instruction_hint` gibi metinler modelden alınmaz; yalnız ürün tarafından sabit ve test edilmiş template'lerden üretilir. LLM prompt injection ile Emotion Context Bridge politikasını atlatamaz.
- Küçük güven skorları, sessizlik, OOD, gürültü, speaking assistant echo, çoklu konuşmacı → `uncertain`; zorla etiket seçmeyeceğiz.
- Yanlış negatif/pozitif ve demografik/dil/aksan farkları test edilmeden “duyguya duyarlı” sonuç kalitesi kanıtlandı denmez. İsteğe bağlı adaptif modun davranışı manipülatif, ikna amaçlı veya kullanıcının fark etmeyeceği şekilde değişmemeli.

### 11.4 Abuse senaryoları (ek testler)

| Saldırı / hata | Savunma | Test |
|---|---|---|
| Sahte `emotion.observation` event | Session/turn binding, internal trust origin, strict schema | Client fabricated emotion → no model context |
| Veri rızası iptalinde yarış | Generation/epoch token, pending queue cancel, runtime guard | Revoke during inference → no later context send |
| Model değiştirme / hash uyuşmazlığı | immutable signed package/hash, fail closed model disable | Alter model byte → emotion unavailable; voice survives |
| Ses tamponu dolması / CPU spike | bounded queues, CPU quota/worker timeout, drop old | Load test → no voice regression beyond gate |
| Emotion sonucu ile tool allowlist bypass | strict separation of context vs capability | `angry` etiketi tool policy değiştirmez |
| API key / transcript model loguna yazılması | worker secretless + log redaction, only audio feature inputs | canary key test |
| Kullanıcı onayı olmadan adaptif sinyal | consent stored in trusted runtime and rechecked per call | visual_only/disabled → zero outbound emotion context |

**Hukuki/kurumsal gate:** Relay, Renault'a veya başka kuruma dağıtılmadan önce model sahibinin kullanım izni, ürün verilerinin ve OpenAI ses akışının işlenme şartları, bilgilendirme metni ve gerekli onaylar gözden geçirilir. “API key cihazda kalır” iddiası ses veya duygu bağlamının dışarıya hiç çıkmadığı anlamına gelmez.

**Referans:** [09 — Emotion Engine](09_EMOTION_ENGINE.md), [06 — Runtime](06_RUNTIME_AND_DISTRIBUTION.md).

## 12. WP-02 — Canlı trafik, tool köprüsü ve paketleme güvenliği

| Risk | Kontrol | Kanıt |
|---|---|---|
| Kontrolsüz ücretli kullanım | Oturum başına açık onay (`live-cost-v1`), 15–120 sn süre zamanlayıcısı, açılış başına 3 oturum, otomatik yeniden bağlanma veya deneme yok. Tahmin bir faturalandırma garantisi değildir. | `test_live_requires_consent_key_and_budget`, `test_live_duration_limit_stops_session_without_retry` |
| Model tool çağrısının yetki sanılması | Gateway yalnız taşır; Agent `ToolExecutor` + tek kullanımlık onay. Bilinmeyen tool `TOOL_UNKNOWN`, bozuk argüman `TOOL_INVALID_ARGUMENTS` döner ve onay istenmez. | `test_unknown_tool_from_model_is_rejected_by_agent`, `test_malformed_arguments_are_refused_without_approval` |
| Bayat veya replay sonuç | Gateway `ToolCallTracker` + Relay `cancel_call` + Agent idempotency | interruption, duplicate, disconnect ve session-isolation testleri |
| API anahtarının log'a sızması | `websockets` logger'ları WARNING'e sabitlendi (handshake başlıkları DEBUG'da loglanıyordu). Redaksiyon filtresi korunuyor. | `test_api_key_never_reaches_events_or_logs` |
| Sidecar'ın beklenmeyen yerden başlatılması | Paketli yol yalnız `current_exe()/relay-runtime/relay-runtime.exe` olabilir; env, argüman veya cwd ile değiştirilemez. | `packaged_sidecar_is_resolved_inside_the_install_dir` |
| Paket içine secret girmesi | Build girdileri: kaynak + kilitli bağımlılıklar. Anahtar yalnız çalışma zamanında stdin ile verilir. | Paketli smoke testinde canary anahtar stderr'de yok |
| Yönetici yetkisi | NSIS `currentUser` kurulumu; yönetici izni istenmez. | installer smoke (CHANGES WP-02) |
| İmza | Kod imzası yok. SmartScreen uyarısı beklenir; "imzalı dağıtım" iddiası yok. | — |

## WP-03 ekleri (2026-11-24)

- **Üçüncü taraf model kodu:** `ser_v5_runtime` içindeki Python kodu çalıştırılmadan önce satır satır incelendi (pickle/ağ/subprocess yok). Çalışma zamanında klasör, commit'lenmiş SHA-256 listesine karşı doğrulanır; listede olmayan kod/DLL/EXE, `__pycache__`, sembolik bağlantı ve klasör dışı yol reddedilir (`MODEL_UNEXPECTED_CODE`, `MODEL_SYMLINK_REFUSED`, `MODEL_PATH_ESCAPE`, `MODEL_INTEGRITY_FAILED`). Birim testleri bunları kapsar.
- **İzolasyon:** model ayrı süreçte, izin listeli ortamla (API anahtarı yok) çalışır; çökme/hang/bozuk yanıt yalnız emotion'ı düşürür.
- **`.env` ve API anahtarı:** `.env` depo kökündedir, `.gitignore`'dadır, hiçbir zaman commit'lenmedi (`git log --all -- .env` boş; anahtar değeri geçmişte ve çalışma ağacında aranınca 0 eşleşme). Runtime `.env` okumaz; Vite yalnız `VITE_*` değişkenlerini açığa çıkarır ve `OPENAI_API_KEY` bu önekte değildir; üretilmiş bundle'da `sk-` desenli dize yok. Üretimde anahtar yalnız Windows Kimlik Bilgisi Yöneticisi'nde tutulur; sidecar'a stdin üzerinden verilir. Ücretli çağrı anahtar bulundu diye başlamaz (`live-cost-v1` onayı gerekir). Gitleaks CI'da çalışır.
- **Sızıntı canary'leri:** test kodundaki `sk-...` dizeleri bilinçli sahte canary'dir (Rust/Python testleri), gerçek anahtar değildir.
- **Lisans kısıtlı varlık:** `.local/` ignore edilir; model ağırlıkları GitHub'a gönderilmez; installer'a eklenmez (`BLOCKED_RIGHTS`).

## WP-04.1 ekleri (2026-11-25)
- **Seçici komutlar:** model klasörü/Python yalnız yerel OS diyaloğuyla seçilir; `emotion_config_save` mutlak yol, `..` yokluğu, klasör yapısı ve `python.exe` dosya adını yeniden doğrular, hiçbir şeyi çalıştırmaz. Yapılandırma dosyası yalnız yol içerir (gizli veri yok). Çalışma zamanında klasör yine SHA-256 listesiyle doğrulanır; worker'a API anahtarı verilmez.
- **Anahtar durumu:** "kayıtlı" ile "etkin" ayrıdır; sidecar aktarımı başarısızsa kullanıcıya doğru durum gösterilir. Anahtar hiçbir yeni olay/log/hata metninde yoktur (testlerde sahte anahtar kanaryası).
- **İzin onayı:** otomasyon WebView2 izin istemini onaylamaz; izin otomatik onaylayan tarayıcı bayrakları kullanılmaz.

## Self-contained emotion paketi (2026-11-25)
- Model dosyaları kurum içi installer'a dahil edilir (yalnız `ser_v5_reviewed.json` ile hash'i doğrulanmış 24 dosya + `INTERNAL-USE-ONLY.txt`); repo, CI, GitHub artifact/release ve herkese açık dağıtım dışındadır. Modelin kullanım şartları (yalnız entegrasyon/ölçüm, dış dağıtım yok) kurum içi dağıtım sınırı olarak korunur; **kamuya açık yeniden dağıtım yetkisi ayrıca doğrulanmadan public release yapılmaz.**
- Worker, sidecar'ın kendisi olarak (`--emotion-worker`) ayrı süreçte çalışır; API anahtarı almaz; model klasörü her başlatmada SHA-256 listesine karşı doğrulanır; listede olmayan kod/DLL/EXE reddedilir. Kaydedilmiş harici model/Python seçimi yalnız geliştirici modunda dikkate alınır ve dahil edilen modeli geçersiz kılamaz.
- Kaldırma: yönetilen model dosyaları kurulum klasörüyle birlikte silinir; kullanıcı verisi (`%APPDATA%\app.relay.desktop`: ayar, veritabanı) mevcut politika gereği korunur; API anahtarı Credential Manager'da kalır.

- **Tanılama izi (WP-04.4):** veri klasöründeki tek log `diagnostics.log`’dur (≤256 KB, bir yedek). Yalnız sabit alan adları ve kimlik biçimli değerler: sağlayıcı/model, araç adı, hat aşaması, onay durumu, hata kodu, sayaçlar ve görev veritabanının yolu. Konuşma, transkript, görev başlığı, araç argümanı, duygu sonucu ve anahtar yazılmaz.

- **Stil nonce (WP-05B):** release CSP değişmedi (`style-src 'self'`; `unsafe-inline`/`unsafe-eval` yok). Çalışma anında `<style>` oluşturan arayüz kitaplıklarına Tauri'nin yükleme başına ürettiği nonce verilir (`packages/ui/src/csp/nonce.ts`). Nonce alamayan kitaplık eklenmez (Sonner bu yüzden reddedildi). Doğrulama: `scripts/windows/csp_probe.py`.
- **Probe/test yalıtımı (WP-05B):** kimlik kasası yalnız yayınlanan uygulama kimliğinde açılır; `ui-lab` derlemesinde kasa, sidecar ve ücretli sağlayıcı yoktur ve lab ön yüzü bu özellik olmadan derlenmez. Yayınlanan sürüm WebView2 tarayıcı anahtarlarını ortamdan siler.

## WP-05D.1 eki: yerel araç modeli

`vehicle_manifest` ve `vehicle_model` komutları yalnız `<uygulama verisi>/vehicle/` içindeki iki sabit adlı dosyayı okur (yol argümanı yok, sembolik bağ reddedilir, boyut sınırlı). GLB kendi içinde tam ve sıkıştırmasız olmalıdır; dış URI reddedilir. CSP değişmemiştir; 3D için `unsafe-eval`, `wasm-unsafe-eval`, `blob:` eklenmemiştir. Küçültme bildirimi host'un sabit metinli olayıdır.

## WP-05D.2 eki: araç komutları

Araç komutları yalnız ekrandaki 3D çizimi değiştirir; fiziksel araç, CAN Bus veya OBD bağlantısı yoktur ve bu sözleşme bunlara bağlanmayacaktır. Komutlar WebView içinde kalır (yeni IPC komutu, ağ trafiği, izin veya CSP değişikliği yok). Dışarıdan gelecek komutlar için `parseCommand` bilinmeyen tür/hedef/alanı ve aralık dışı değeri reddeder. Onay politikası değişmemiştir; sesli komutun onay gerektirip gerektirmeyeceği ayrı bir karardır.

## WP-05D.3 eki: sesli araç kontrolü ve simulation-only yetki

- `vehicle.control` / `vehicle.status` yalnız `vehicle:simulate` yetkisini ister ve **kullanıcı onayı istemez** (ürün kararı): etkileri ekrandaki 3D çizimle sınırlı ve geri alınabilir. Gerçek araç, CAN, OBD veya donanım bağlantısı yoktur.
- Görev araçlarının izin ve onay kuralları, ücretli oturum onayı ve oturum sınırları **değişmedi**.
- Bir onay beklerken değiştiren araç komutları `VEHICLE_BUSY` ile reddedilir; onay kartı gizlenmez ve atlanmaz. Salt okuma serbesttir.
- Model yalnız sözleşmedeki sabit komutları (en çok 8) gönderebilir; runtime (pydantic) ve UI (`parseCommand`) ayrı ayrı doğrular. Betik, kabuk veya genel IPC yolu yoktur. Yeni Tauri komutu ve CSP değişikliği yoktur.
- Ücretli canlı oturumda araç komutu ve sonuçtaki 3D durum (parça yüzdeleri, lambalar, görünüm) OpenAI'ye gider; onay kartındaki metin buna göre güncellendi.

## WP-05D.4 eki: gerçek oturum teşhisi

Her oturum kapanırken `diagnostics.log` dosyasına bir `session.summary` satırı yazılır: yalnız sayılar ve milisaniyeler (mikrofon kare sayısı ve tepe değeri, iletilen/gönderilen ses parçası ve bayt, sağlayıcıyla gidip gelen olay **adları** ve sayıları, hata **kodları**). Ses, transkript, araç argümanı, sağlayıcı hata metni ve anahtar yazılmaz. Dosya yereldir, hiçbir yere gönderilmez. Sağlayıcı soketi, Gateway'in açık `transport_connector` noktasından gözlenir; ikinci bir OpenAI istemcisi yoktur.

## Web sürümü güvenliği (WP-06)

| Tehdit | Önlem | Test |
|---|---|---|
| Anahtarın sızması | Yalnız sunucu ortamında; tarayıcıya ve loglara gitmez | `test_web_server.py` |
| Başka siteden soket | Origin birebir eşleşmeli; URL'de parametre reddedilir | aynı |
| Kod deneme | Adres başına 5/dk, toplam 30/dk; belirteç özeti bellekte, süreli, iptal edilebilir | aynı |
| Kullanıcılar arası sızıntı | Kullanıcı başına ayrı çalışma ortamı ve veritabanı; kimlik yalnız belirteçten | aynı |
| Maliyet | Oturum onayı, ≤120 sn, kullanıcı ve toplam günlük sınır; defter okunamazsa ücretli oturum yok | aynı |
| Kaynak tüketimi | Bağlantı sınırı, mesaj boyutu/hızı, boşta kapatma | aynı |
| İçerik enjeksiyonu | Sayfa başına nonce'lu CSP, `unsafe-inline/eval` yok, `frame-ancestors 'none'` | aynı |

Sunucu yalnız TLS vekili arkasında çalıştırılır. Vekil ele geçirilirse veya erişim kodu paylaşılırsa bu önlemler yeterli değildir.
