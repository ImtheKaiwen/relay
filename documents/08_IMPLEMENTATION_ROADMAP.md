# 08 — Uygulama yol haritası ve teslim kapıları

**Relay / v0.2-draft / 2026-11-23 / statü: plan + gerçek ilerleme kaydı (§0, WP-01 sonrası)**


## Kapanış (WP-06, 2026-11-30)

**Geliştirme sona erdi; sürüm donduruldu.** Planlanan geliştirme veya test yoktur; yalnız açıkça onaylanan yayınlama işlemleri yapılır. Tamamlananlar ve doğrulanmayanlar: [CURRENT_STATE](CURRENT_STATE.md). Aşağıdaki aşamalar ve `TODO` / `BLOCKED` etiketleri tarihçedir; yapılmış sayılmaz.

## 0. Gerçek ilerleme durumu (WP-01, 2026-11-23)

Kanıt: `CHANGES.md` WP-01 bölümü ve `documents/10_INTEGRATION_CAPABILITY_MATRIX.md`. Etiketler: `DONE` (test kanıtlı), `PARTIAL`, `BLOCKED`, `TODO`.

### M0 — Teknik feasibility

| Madde | Durum | Not |
|---|---|---|
| Depo sürümleri/lisansları ve public API matrisi | DONE | agent 0.8.0b1, gateway 0.1.0b2, tokens 0.2.0 (MIT); doc 10 |
| Gateway voice adapter ↔ Agent tool/approval köprüsü (fake provider) | DONE | `test_voice_session.py`, `test_ws_server.py` |
| Gerçek OpenAI live smoke (tool + spoken continuation) | BLOCKED | Gateway 0.1.0b2 tool event iletmiyor; key/izin/bütçe yok |
| Protokol kabiliyet tablosu (`gpt-realtime`, `gpt-live-1`) | PARTIAL | kaynak incelemesi; canlı doğrulama yok |
| Minimal AudioWorklet/WS stream + interruption/transcript contract | PARTIAL | kod + contract testleri; gerçek mikrofon testi NOT_TESTED |
| Tauri host + Python sidecar start/readiness/stop | DONE | Rust gerçek sidecar testi + `tauri dev` smoke |
| No-Python-installed smoke | TODO | PyInstaller sidecar paketi yok |
| Sandbox Windows durum raporu | DONE | Docker opsiyonel; WP-01'de hiç kullanılmıyor, host shell fallback yok |
| **M0 exit** | **BLOCKED** | canlı K2 kapısı |

### M1 — öne çekilen işler

| Madde | Durum |
|---|---|
| Source tree, lockfile, CI iskeleti | DONE |
| `tasks.add` / `tasks.list` + migration + idempotency | DONE (`tasks.complete` TODO) |
| Known folders / allowlisted app open | TODO |
| Voice screen temel versiyon | PARTIAL (UI var; gerçek ses doğrulanmadı) |
| OS secret vault, key flow | PARTIAL (vault DONE; canlı key doğrulama TODO) |
| Local WS/IPC auth, single-instance, crash cleanup | DONE |

### M-EM

| Aşama | Durum |
|---|---|
| M-EM0 due diligence | **PARTIAL (güncel)** — model sağlandı ve incelendi; lisans yalnız entegrasyon denemesi; Türkçe kanıtı yok (bkz. §0.2/§0.3) |
| Foundation (port, manifest doğrulama, modlar, bounded engine, event şeması, UI) | DONE (deterministic TEST adapter ile) |
| M-EM1..M-EM5 | BLOCKED / TODO (M-EM0'a bağlı) |
| `off`/`visual_only` outbound emotion context = 0 | DONE (test kanıtı; gönderim yolu yok) |
| `adaptive` | BLOCKED (provider capability + model doğrulaması yok) |

## 1. Uygulama stratejisi

İlk teslimat için **dikey dilim** öncelikli: ses → Gateway → OpenAI model → tool proposal → Agent policy/approval → task write → aynı oturumda sesli cevap. Bu dilim çalışmadan onboarding/animasyona haftalar harcanmayacak. Sonra masaüstü shell, security, UI polish ve Renault demo içerikleri eklenir.

Her aşama bir sonraki için bağımlılık oluşturur, ama QA/security workstream'leri paralel yürüyebilir. İnsan kaynağı ve deney sonucuna dayanmadan takvim/gün garantisi verilmez.

## 2. Milestone'lar ve kapsam

### M0 — Teknik feasibility / kırmızı riski kapatma

**Teslim:** prototip teknik spike, henüz ürün değil.

- Depo sürümlerini ve lisanslarını doğrula; pinned `kaiwen-agent` ve `kaiwen-gateway` public API matrix.
- Test `Gateway voice adapter ↔ Agent tool/approval` köprüsü; tek OpenAI session; fake provider tool çağrısından gerçek live smoke'a kadar yükselt.
- Protokol kabiliyet tablosu: `gpt-realtime` ve `gpt-live-1` baseline; diğer model ID'lerini live/capability testten sonra aç.
- Minimal React AudioWorklet/WSS stream; interruption ve transcript event contract.
- Minimal Tauri Rust host + Python sidecar start/readiness/stop; no Python installed smoke.
- Sandbox Windows durum raporu: optional/unsupported olarak doğru işaretle.

**M0 exit:** gerçek key ile 1 canlı konuşmada tool çağrısı + onay + sonuç + spoken continuation; denial smoke; Windows sidecar kontrolü; bilinen blocker'lar listesi. Teknik kopukluk varsa M1'e geçilmez.

### M1 — Çalışan MVP

- Product source tree ve build/lockfile'lar; CI iskeleti.
- `tasks.add/list/complete` SQLite repository + migrations ve idempotency.
- Windows KnownFolderResolver ve native allowlisted app open; approval gate.
- Voice screen (orb, transcript, mic, stop) temel versiyon.
- Device/OS secret vault, valid/invalid OpenAI key flow; model capability catalog v1.
- Local WS/IPC auth; single-instance and crash cleanup.

**M1 exit:** tüm P0 voice/tasks/Windows tool testleri, izin reddinde sıfır yan etki, 10 dakikalık smoke, temiz Windows normal kullanıcı çalışması.

### M2 — Kurumsal kullanıma uygun demo UX ve güvenlik

- Splash; white onboarding; technology disclosure; API/key/model/price setup; atla geri ileri.
- Kaiwen Design token/bileşen entegrasyonu; ürün kimliği yalnız Relay; light/dark/system.
- Voice orb states, backpressure/degraded state, keyboard/aria/reduced motion.
- Security threat tests: local socket auth, path TOCTOU, approval replay, secret leakage, diagnostics redaction.
- Model price/usage catalog, timestamp/source, estimated cost breakdown.
- Installer ve WebView2 prerequisite.

**M2 exit:** tam onboarding ve setting flows, security test pass, Windows installer smoke, P0/P1 UX kabul.

### M3 — Renault gösterim paketi

- Onaylı sentetik demo araç kataloğu ve örnek dosyalar.
- Önceden belirlenen 4 sahnelik senaryo: soru → task → izinli file/app open → barge-in.
- Offline/invalid key/proxy/OneDrive missing gibi teknik aksaklıkların recovery arayüzü.
- Redacted diagnostics ve kullanıcı dokümantasyonu; demo video ancak live kanıtın yerine geçmez.
- Şirket sunumuna uygun kimlik, telif ve kütüphane lisans incelemesi.

**M3 exit:** temiz pilot Windows cihazında senaryo tekrar PASS, karar sahibi onayı, acceptance raporu, paket imzası/manifesti ve kalan risk listesi.

### M4 — MVP sonrası (opsiyonel)

- P2 Docker sandbox kod preset çalıştırma (Windows verified mode varsa).
- Dosya semantik arama / güçlü izinli dosya seçimi.
- Auto update, system tray, global push-to-talk, login/start at boot (opt-in).
- Gelecekte Kaiwen Speech sağlayıcı adaptörü; *mevcut model hazır varsayılmaz*.
- Telephony/CRM/kurumsal API ancak ayrı yazılı kapsam ve güvenlik incelemesiyle.

## 3. Bağımlılık grafiği

```mermaid
flowchart LR
  M0A[Public API / model matrix] --> M0B[Live tool bridge]
  M0C[Sidecar boot/auth] --> M0B
  M0B --> M1A[Tasks + OS tools]
  M0B --> M1B[Voice UI]
  M1A --> M2[UI + security + installer]
  M1B --> M2
  M2 --> M3[Renault demo acceptance]
  M3 -.-> M4[Optional sandbox / future providers]
```

## 4. İşi yatay modüllere ayırma

| İş paketi | Çıktı | Kritik doküman |
|---|---|---|
| A — Product & Contracts | requirements IDs, API schemas, fixtures | 01,03 |
| B — Host/Packaging | Rust supervisor, OS vault, installer | 02,04,06 |
| C — Voice | AudioWorklet, Gateway adapter, OpenAI live | 02,03,07 |
| D — Agent/Tools | policy, tasks, approvals, Windows tool integration | 02,03,04 |
| E — UI | onboarding, main, theme, settings, orb | 05 |
| F — Quality | CI, e2e, threat model, perf, docs | 04,07 |
| G — Demo | sentetik veri, test raporu, release checklist | 01,07,08 |

## 5. Definition of Done (tüm özellikler için)

- İlgili requirements ID ve modül sahibi tanımlı.
- Public contract + semantic error codes test edilmiş.
- Type/lint/unit testleri; tool ise negatif güvenlik testleri.
- User-visible UI state; loading/denied/expired/error davranışı.
- Logging privacy-redacted; key/PII içermiyor.
- Performance regression ve crash/cleanup değerlendirilmiş.
- Doküman/test kaydı güncel ve sahte “PASS” raporu yok.
- PR/release insan incelemesinden geçmiş.

## 6. Risk kaydı

| ID | Risk | Etki | Önlem / karar kapısı |
|---|---|---|---|
| R-01 | Gateway↔Agent tool bridge henüz entegre değil | kritik | M0 en önde, public API ile smoke |
| R-02 | Published adapter yeni modelle uyumsuz | yüksek | model/adaptör capability matrix; unsupported disable |
| R-03 | Python sidecar Windows paketleme antivirüs/soğuk başlatma | yüksek | PyInstaller seçeneklerini temiz VM benchmark |
| R-04 | Rust IPC / localhost yetki zafiyeti | kritik | per-session auth, Origin/ACL, security tests |
| R-05 | Speech interruption yanlış event temizliği | yüksek | turn epoch guard; Barge-in tests |
| R-06 | OneDrive redirect path farklı | orta | OS Known Folders; VM test |
| R-07 | Key ve kişisel veriler loglara sızar | kritik | canary secret scanning; manual threat review |
| R-08 | Dokümantasyon/ürün fazla kapsamlı olur | orta | P0 cap, M0 vertical slice, P2 postpone |
| R-09 | Renault marka/IP ve sözleşme belirsizliği | yüksek | gerçek entegrasyon/marka yok; kurumsal onay |
| R-10 | Docker Windows sandbox doğrulanmamış | orta | optional, fail-closed, M4 |
| R-11 | Model ve fiyat değişiklikleri | orta | verified catalog, update date/source, cost disclaimer |
| R-12 | Şirket cihazı WebView2 / proxy / endpoint policy | yüksek | pilot IT checklist, installer matrix |

## 7. Karar ve açık soru kayıtları

- `[Karar]` Ürün adı Relay; sürümsüz marka sahibi veya Renault ticari markası olarak sunulmaz.
- `[Karar]` Tauri + React + Rust; Electron yalnız ölçümlü engel varsa fallback adayı.
- `[Karar]` Bir Python sidecar, Docker zorunlu değil.
- `[Karar]` İlk demo canlı OpenAI; gelecekteki Kaiwen Speech için adapter sınırı.
- `[Açık]` Model/adaptör canlı uyumluluk matrisi ve mevcut Agent approval API tamluğu.
- `[Karar — WP-01]` Rust↔Python: child stdio `relay-control/1`; UI↔Python: authenticated loopback WS (ADR-015).
- `[Açık]` Şirketin IP/lisans ve demo dağıtım yetkisi; Renault'dan gelen kesin gereksinimler.
- `[Açık]` Maliyet tahmini katalog ve provider backend tool usage hesabı.
- `[Açık]` Windows 10 desteği ve kurum cihaz politikasının imkânı.

## 8. Önce yapılacak ilk 12 görev

1. GitHub release/tag ve package metadata doğrula.
2. Gateway Agent API uyumluluk haritası çıkar; public API'leri listele.
3. Model/provider tool event ve session capability contracts gözden geçir.
4. Fake provider → real Agent tool execution/approval round trip.
5. Gerçek OpenAI canlı oturumda single call + tool result + spoken continuation.
6. Minimal Tauri 2 + React UI aç.
7. Minimal Rust sidecar supervisor ve IPC handshake.
8. 10 dakika audio capture/output + barge-in spike.
9. `packages/contracts` versiyonlu schema ve contract fixtures.
10. Known Folders + notepad allowlist + reject/approve tests.
11. API key vault + secret-leak canary test.
12. Windows VM installer/no-Python/no-Docker smoke; ardından UX üretimi.

## 9. Release/demo checklist

- [ ] M0 live bridge PASS, model/adaptör kanıtı dokümante
- [ ] Consent, privacy copy, permissions ve data deletion görünür
- [ ] Key leak/approval replay/target swap security testleri PASS
- [ ] Ses kesme, microphone stop ve old turn events PASS
- [ ] OneDrive + no-OneDrive Win x64 testleri PASS
- [ ] Kullanıcının Python/Docker yüklemesi gerekmez
- [ ] Installer SHA, source commit ve bağımlılık sürümleri ekli
- [ ] Renault gerçek verileri ve telifli marka varlıkları izinsiz yok
- [ ] Fiyat bilgileri kaynak/tarihle ve tahmin notuyla gösterilir
- [ ] Açık kritik risk kalmadı, şirket sorumlusu demo kapsamını onayladı

**İlgili belgeler:** 01–07; README.md; AGENTS.md.

## 10. v0.2 — Emotion Engine uygulanabilir milestone zinciri (önceki M0–M4'e ek)

**Yeni kritik yol:** Mevcut M0 Gateway→Agent→OpenAI ses+tool entegrasyonunu değiştirmiyoruz. Emotion işi ayrı M-EM zinciriyle yürür; ses entegrasyonu ve duygu inference birbirinden bağımsız geliştirilebilir. **Demo scope kararı:** duygu modelinin yerel görsel sonuç üretmesi istenir; adaptif konuşma ancak yeterli ölçüm ve provider support varsa etkinleşir. İzin/kalite kanıtı yoksa bunun yerine sahte canlı duygu analizi sunulmaz.

| Aşama | İşi | Bitirme kapısı / kanıt | Bağımlılık |
|---|---|---|---|
| **M-EM0: Due diligence** | Model sahibiyle format, framework, training language, tokenizer/feature extractor, preprocessing, label list, inference, lisans ve dağıtım haklarını doğrula | Hak/izin kanıtı + SHA manifest taslağı + model teknik sözleşmesi | Arkadaşın modeli ve sahibinin yanıtı |
| **M-EM1: Local inference** | Orijinal inference'ı fixture ses üzerinde CPU'ya al; ONNX parite ve runtime seçeneklerini ölç; speaker-disjoint kalite testini tasarla | Bilinen input→output fixture ve CPU p50/p95; model format kararı | M-EM0 |
| **M-EM2: Parallel media** | AudioWorklet bir ses akışını iki bounded hatta paylaştır; VAD/gating, worker/IPC, crash izolasyonu, turn timestamp | Voice path bağımsız PASS, queue bounded, kapalı modda zero inference | Mevcut ses M0 + M-EM1 |
| **M-EM3: UI + consent** | Onboarding izinleri, “Tahmini ses tonu”, uncertain/off/degraded ve ayarlar | UI/consent testleri, visual-only outbound emotion = 0 | M-EM2 |
| **M-EM4: Adaptive GPT behavior** | Consent+confidence+TTL+turn boundary ile provider-specific context bridge; gerçek model/adaptör testleri | Canlı capability PASS + adversarial tests + compare baseline; yoksa özellik DISABLED | M-EM3 + provider contracts |
| **M-EM5: Packaging & release** | İmzalı asset manifest, model + runtime installer, Windows x64 CPU smoke, lisans notice | Normal kullanıcıda Python/Docker/CUDA olmadan voice+emotion; clean VM raporu | M-EM1/M-EM3, M-EM4 opsiyonel |

### 10.1 Release kararları — kademeli kalite

**Demo A (minimum kabul):** ses→tool→ses, güvenli approval, yerel emotion `visual_only` (kullanıcı açıkça açmış), doğru emotion UI, worker arıza toleransı. Duygu sınıflandırmasının gerçek geçerliliği açıklanır.

**Demo B (isteğe bağlı):** Demo A + `adaptive` mod; `Emotion Context Bridge` sağlayıcı API'sinde gerçek, onaylı ve test edilmiş; etik ve kullanıcı onay testi tamamlanmış. Demo A'nın çalışması Demo B'ye bağlı değil.

**Release blocker:** Model sahibinin yeniden dağıtım hakkı belirsiz, güvenilmeyen checkpoint loader, eksik yerel CPU inference, buffer leak, akışta belirgin gecikme regresyonu veya consent dışı ek emotion gönderimi. Bunlar giderilmeden duygu destekli installer dağıtılmaz.

### 10.2 Yeni riskler

| ID | Risk | Seviyesi | Önlem |
|---|---|---|---|
| R-EM01 | Model dosyası/formatı veya preprocessing bilinmiyor | kritik | M-EM0 sözleşme ve fixture; tahmini label/shape yok |
| R-EM02 | Arkadaşın modelinin lisansı ve veri hakları belirsiz | kritik | Yazılı redistribüsyon onayı; yoksa dağıtım yok |
| R-EM03 | Türkçe/gerçek mikrofon genellemesi zayıf | yüksek | Speaker-disjoint/gerçek kayıt değerlendirmesi, “belirsiz” durum |
| R-EM04 | CPU'da ana ses path'i bloke olması | kritik | Bounded fan-out, async/worker izolasyonu, off/visual/adaptive benchmark |
| R-EM05 | Model checkpoint üzerinden kod yürütme | kritik | Güvenilir dönüşüm + hash/manifest, key/DB'den ayrık worker |
| R-EM06 | Yanlış duygu sinyali model üslubunu bozuyor | yüksek | Calibrated confidence, turn TTL, adaptif A/B, default off |
| R-EM07 | Adaptif provider protocol desteklemiyor | yüksek | Capability probe; visual-only fallback, uydurma API yok |
| R-EM08 | Müşteri gizlilik beklentisi uyumsuz | yüksek | Çift consent, açık cloud disclosure, default local-only analysis |
| R-EM09 | Windows installer çok büyük/antivirüs blok | orta | Model format seçimi, clean VM, imza, portable binary audit |

### 10.3 İlk 10 somut görev (yenisi)

1. Model sahibinden `model card`, kullanım lisansı, sample inference script ve örnek izinli ses fixture'larını al.
2. Parametre/MB, mimari, model dosyası türü, yükleme güvenliği, sınıf sırası ve preprocessing'i kayda geçir.
3. Yerel CPU üzerinde gerçek inference'ı çalıştır; örnek çıktıları deterministik olarak kaydet.
4. Çıktıların confidence mı logit mi olduğunu ayır; unknown/silence politikasını kur.
5. AudioWorklet/Gateway capture fan-out bounded prototype, frame/turn ID ve drop metric.
6. Worker crash, timeout, model yok, hash mismatch sırasında voice+tool smoke.
7. Emotion UI ve opt-in wizard + Settings kontrolü.
8. `visual_only` durumunda sıfır emotion signal outbound test et.
9. Provider'ın supported context append yolu varsa `adaptive` tur sınırı entegrasyonu; yoksa BLOCKED.
10. Temiz Windows 11 x64 üzerinde signed/hashed installer ile voice+emotion, no Docker/Python/GPU testi.

### 10.4 Sorumluluk ve kaynak belgeleri

Emotion Engine'in teknik tek kaynağı `09_EMOTION_ENGINE.md`; UI `05`, consent/policy `04`, event contract `03`, paketleme `06`, ölçüm `07`, ürün kabul `01`. Her PR'da ilgili tüm belgelerin çapraz referansları gözden geçirilir.

**Not:** Önceki M0–M4 planı ürünün ana sesli asistan yol haritası olarak geçerlidir; bu M-EM zinciri onu geçersiz kılmaz, bağımlılıklarını genişletir. Ürün toplam gerçek ilerleme oranı `PASS` raporlarıyla ölçülür, yalnız dokümanla değil.

## 0.1 WP-02 / WP-03R durumu (2026-11-24)

| Madde | Durum | Kanıt |
|---|---|---|
| Gateway semantik/tool kanalı (ADR-0008) | DONE (upstream PR kabulü bekliyor) | kaiwen-gateway PR #82, 1223 test |
| Relay ↔ Gateway entegrasyonu (mock OpenAI) | DONE | `test_gateway_live_integration.py` (12 test) |
| Canlı OpenAI smoke | NOT_VERIFIED | yalnız kullanıcı başlatır (`documents/11_LIVE_TEST_GUIDE.md`) |
| PyInstaller sidecar + NSIS installer | DONE (imzasız) | 12,85 MiB installer, kurulu 32,6 MB |
| Linux stdin shutdown | DONE | POSIX'te thread yok, event-loop fd okuyucu; Ubuntu CI PASS |
| Installer install/uninstall/reinstall | DONE | `scripts/windows/installer-smoke.ps1` (CI'da da koşar) |
| Gerçek mikrofon/hoparlör | NOT_TESTED | |
| Temiz VM / SmartScreen | NOT_TESTED | |

## 0.2 WP-03 durumu (2026-11-24) — Emotion Engine

| Aşama | Durum | Not |
|---|---|---|
| M-EM0 due diligence | **PARTIAL** | Format/giriş/çıkış/etiketler belgelendi (`09` §15). Lisans: yalnız entegrasyon denemesi; yeniden dağıtım izni yok → **BLOCKED_RIGHTS**. Türkçe kanıtı yok → NOT_TESTED |
| M-EM1 CPU inference | **DONE (yerel)** | ONNX int8, ayrı süreç; ölçümler `09` §15.6 |
| M-EM2 bounded fan-out + worker izolasyonu | **DONE** | tek mikrofon akışı, drop-oldest kuyruk 2, çökme/timeout/bozuk yanıt testleri |
| M-EM3 UI/consent | **PARTIAL** | gerçek sınıflar, durumlar, neden kodları; kapsamlı tasarım `12_UI_REDESIGN_BACKLOG.md` |
| M-EM4 adaptive | **BLOCKED** | sağlayıcı bağlam sözleşmesi doğrulanmadı |
| M-EM5 installer + pilot | **BLOCKED_RIGHTS** | model dağıtım izni gelene kadar modelsiz installer; "Emotion Engine dahil" denmez |

## 0.3 WP-04 durumu (2026-11-24)

| Madde | Durum | Not |
|---|---|---|
| PR #24 (SER v5 adapter) | **MERGED** | merge `efc95ce` |
| Mikrofon/hoparlör seçimi, izin, test, kopma algılama | **DONE (fake cihaz)**; gerçek cihaz **NOT_TESTED** | `AudioDevices`, `capture.ts` |
| Çıkış cihazı | **PARTIAL** | `setSinkId` WebView2'de mevcut; seçim akışı gerçek cihazla test edilmedi |
| Tek akış capture → Gateway + duygu | **DONE** (gerçek Gateway, mock OpenAI) | `test_wp04_audio_flows.py` |
| Barge-in / tur sınırı / temizlik | **DONE** (mock OpenAI) | |
| Gerçek model dayanıklılık + toparlanma | **DONE** (15 dk) | `09` §16 |
| Türkçe değerlendirme altyapısı | **DONE**; sonuç **NOT_TESTED** | `scripts/emotion/evaluate.py` |
| Canlı OpenAI | **NOT_VERIFIED** | kullanıcı başlatacak |
| Model dağıtımı | **BLOCKED_RIGHTS** (kurumsal yetki ayrıca doğrulanacak) | |
| `adaptive` | **BLOCKED** | |
| UI yeniden tasarımı | **TODO** (sonraki paket) | `12_UI_REDESIGN_BACKLOG.md` |

## 0.4 WP-04.1 durumu (2026-11-25)

| Madde | Durum | Not |
|---|---|---|
| Anahtar → katalog → model seçimi | **DONE** | gerçek sidecar testleri + kurulu uygulamada gözlem |
| Ayarlardan model değiştirme | **DONE** | kurulu uygulamada doğrulandı |
| Yerel duygu modeli ayarı (klasör/Python) | **DONE** (kurulu uygulamada `ready`); OS diyaloğu elle **NOT_TESTED** | `EmotionModelConfig` |
| Mikrofon seviye çubuğu + test aşamaları + öz-test | **DONE** (sentetik ton ile gerçek WebView2'de); gerçek mikrofon **NOT_TESTED** | |
| Canlı OpenAI | **NOT_VERIFIED** | |

## 0.5 WP-04.2 durumu (2026-11-25)

| Madde | Durum | Not |
|---|---|---|
| Gerçek duygu modeli kurulu uygulamada | **DONE** (`ready`, yeniden başlatmada korunur) | neden: boş yapılandırma; UX düzeltildi |
| Gerçek model → WS → observation (mikrofonsuz) | **DONE** (dev + donmuş sidecar) | `test_emotion_sidecar_e2e.py` |
| Mikrofondan gerçek duygu gözlemi | **NOT_TESTED** | kullanıcı testi |
| Agent (mock) hazırlığı | **DONE** | yeni özellik yok |
| Transkript regresyonu | **DONE** | altyapıya dokunulmadı |
| Türkçe duygu doğruluğu | **NOT_TESTED** | |

## 0.6 Self-contained emotion (2026-11-25)

| Madde | Durum | Not |
|---|---|---|
| Kullanıcı yapılandırması (model/Python) | **KALDIRILDI** (yalnız geliştirici modu) | |
| Model + numpy/onnxruntime + worker installer'da (kurum içi) | **DONE** | 89,84 MiB; `06` §14 |
| Kurulu uygulamada sıfır yapılandırmayla `ready` | **DONE** (temiz-ortam emülasyonu) | gerçek temiz VM **NOT_TESTED** |
| Gerçek ONNX inference (kurulu sidecar + model) | **DONE** | mikrofon değil |
| Mikrofondan duygu gözlemi (kurulu uygulama) | **NOT_TESTED** | kullanıcı testi |
| Kamuya açık dağıtım | **BLOCKED_RIGHTS** | yalnız kurum içi |
