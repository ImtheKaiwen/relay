# 07 — Test stratejisi, performans ve kabul metrikleri

**Relay / v0.2-draft / 2026-11-23 / statü: uygulanacak test planı; ölçülmüş sonuç yok**

## 1. Kanıt yaklaşımı

Ürün “READY” durumuna yalnız mock testlerle geçirilmez. Testler ayrılır:

- **Unit:** saf TS/Rust/Python davranışı, schema doğrulama ve state transitions.
- **Contract:** TypeScript/Rust/Python serializer/decoder ve event fixture uyumu.
- **Integration:** yerel WebSocket + fake provider + Agent fake tools ve onay akışı.
- **Live:** gerçek OpenAI key ile model/adaptör/voice/function call smoke; testin zamanı ve harcama ölçümü.
- **Security:** red-team senaryoları ve izin bypass testleri.
- **E2E/Windows:** temiz Windows VM/pilot cihazda exe kurulum ve mikrofon, OneDrive, IT policy.
- **Performance:** cihaz/OS/CPU/audio sample rate/network bilgisiyle tekrarlanabilir ölçüm.

## 2. Test matrisi

| Alan | Test ID | Senaryo | Kabul |
|---|---|---|---|
| Installer | T-001 | Python/Docker olmayan temiz Windows | normal P0 kullanılır |
| Sidecar | T-002 | start/health/stop/restart, 2. instance | tek child, orphan yok |
| Loopback | T-003 | port tarama / token yok / yanlış Origin | bağlantı reddi |
| Contract | T-004 | invalid/unknown schema version | fail closed |
| Media | T-005 | 10 dk duplex audio + UI | bounded buffers, render responsive |
| Barge-in | T-006 | asistan konuşurken kullanıcı keser | eski audio flush ve turn guard |
| Voice tools | T-007 | tasks.add → DB verify → spoken result | duplicate task yok |
| Approval | T-008 | deny/expire/replay/target swap | side-effect 0 |
| Host tools | T-009 | allowlisted app.open / unknown ID | yalnız izinli açılır |
| Folders | T-010 | OneDrive redirect + yok + unreachable | doğru veya güvenli error |
| API key | T-011 | invalid key / revoke / logs export | secret log/db/WebView storage'da yok |
| Pricing | T-012 | model unsupported / stale prices | seçilemez; tarih/kaynak gösterilir |
| Network | T-013 | internet kes, jitter, provider timeout | kontrollü reconnect/stop |
| UI | T-014 | dark/light, keyboard, reduced-motion, 1366×768 | erişilebilir, taşma yok |
| Sandbox | T-015 | Docker yok / pinned image mismatch | host fallback yok, fail closed |
| Persistence | T-016 | migration, force-kill, task retry | DB tutarlı, idempotent |
| Privacy | T-017 | recording off, history off, delete | yalnız açıkça onaylı veriler saklı |

Her testin çıktısında test ortamı, kaynak commit, package sürümleri, log sanitization, timestamp ve karar (PASS/FAIL/BLOCKED) bulunur. Uyumluluğu doğrulanmamış `gpt-realtime-2.1(-mini)` gibi model ID'leri yalnız feature-flag ve live matrix test sonrası enabled olur.

## 3. Ölçülebilir NFR hedefleri

**Aşağıdaki değerler doğrulanmış performans değil, ilk test hedef/başlangıç kabul önerileridir.** Cihaz ve ağ gözlenmeden tek bir mutlak ses yanıt süresi taahhüt edilmez.

| Metrik | İlk hedef / gözlem yöntemi |
|---|---|
| UI akıcılığı | uygun x64 cihazda 60 FPS hedef; frame-time p50/p95 ve dropped frames |
| Audio callback | işleme callback süresi frame budget altında; glitch/underrun sayısı |
| Capture→Gateway | p50/p95 yerel latency; upstream süresinden ayrı |
| Gateway internal overhead | queue wait + bridge compute p50/p95; provider latency hariç |
| Turn latency | speech-end → first assistant audio, p50/p95; network/model dahil |
| Barge-in | user speech-start → local output stop/flush; p95 ölçülür |
| Memory | idle, 10 dk active, 60 dk active; leak/slope raporu |
| CPU | idle, capture, active speaking; aynı test cihazı için p50/p95 |
| Cold start | launch → UI usable → sidecar healthy → model ready ayrı ayrı |
| Reconnect | forced disconnect → new ready session; timeout ve fail mode |
| WS buffer | max queue occupancy, overflow/drop count, boundedness proof |
| Error | crash rate, orphan subprocess, leaked microphone track | sıfır kritik leak hedef |

**Önerilen ön kabul eşikleri (ekip kararı gerektirir):** 10 dakika aktif görüşmede UI kendiliğinden donmamalı; audio queue bellek kullanımı sabit üst sınır içinde kalmalı; 10 ardışık izin reddinde side-effect sayısı sıfır; 20 start/stop çevriminde orphan process sıfır. Ses latency için sayı M0 ölçümlerinden sonra belirlenir.

## 4. Profilleme ve ölçüm kapsamı

- `perf_counter`/monotonic clocks ile aynı süreçte ölçümler; TS/Rust/Python arası clock offset nedeniyle doğru korelasyon; network clock timestamps duvar saati karar aracı değildir.
- Marker: `user_audio_start`, `capture_ready`, `gateway_received`, `provider_first_response`, `assistant_output_start`, `tool_proposed`, `approval_shown`, `approved`, `tool_complete`, `provider_audio_resume`.
- OpenTelemetry ürün kapsamı değil; minimal JSONL redacted diagnostics yeterli, opt-in export.
- Ses gecikmesini ikiye ayır: **yerel sistem işleme** vs **OpenAI/network model**. Tek toplam rakamdan Gateway performansı çıkarmayın.
- GFX testinde GPU kullanımı, animasyon blur cost, CPU on battery/thermal throttling gözlenir.

## 5. Performans anti-pattern'leri

- 20 ms audio chunk'ını React state'e her seferinde set etmek.
- Base64 JSON ile her PCM frame'i taşımak.
- UI ve ses için tek sınırsız asyncio queue; yavaş ağda bellek artışı.
- Audio callback içinde disk erişimi, DB transaction, synchronous RPC.
- UI animasyonunu provider transcript token sayısıyla birebir render etmek.
- `setInterval` ile agresif health polling; fixed high-frequency logs.
- Model stream'i içinde SQLite write per token; yalnız final/opt-in record.

## 6. Güvenlik test ayrıntıları

### 6.1 Approval

```text
request A (notepad) → approve A → once executed
replay approve A                    => denied
request B (explorer) ← approve A    => denied
expired request                    => denied
session restarted, old approval    => denied
```

### 6.2 Host path

Relative `..`, Unicode normalization ambiguity, symlink/junction, UNC share, OneDrive redirect, inaccessible paths, path changing during approval. Hedef normalize hash/UI görünen hedef/Rust gerçekte açılan hedef aynı olmalı; aksi halde yürütme durur.

### 6.3 Secret

Canary API key değeri test ortamına verilir → browser storage, local app data, SQLite, logs, crash/diagnostic export, process command line ve CI artifact taranır; doğrulama **sıfır eşleşme**. Secret'ın trusted process RAM'de bulunması olağandır; “RAM'de de hiç yok” iddiası yapılmaz.

### 6.4 Sandbox

Trusted Linux Docker smoke + Windows Docker Desktop (opsiyonel) e2e. Docker unavailable, image digest mismatch, network blocked, timeout, output flood, cleanup failure, malicious symlink. Host fallback imkânsız olmalı; Windows platform testi bitmeden “Windows isolated code execution supported” denmez.

## 7. CI pipeline önerisi

1. Lint/format: TS, Rust, Python, Markdown.
2. Unit + static types: TS, Rust, Python.
3. Contract fixtures + generated type drift + golden events.
4. Integration fake Gateway/Agent/sidecar tests.
5. Windows build/installer smoke (`windows-latest` CI runner; gerçek temiz VM ayrıca).
6. Dependency, license, SBOM and secret scans.
7. E2E + live OpenAI smoke ayrı, bütçeli, manuel/secret-protected job; PR'da zorunlu ücretli çağrı yok.
8. Release gate: commit SHA, checksums, human review, no critical vulnerabilities, docs aligned.

## 8. Kabul raporu şablonu

```text
Milestone: M0
Build SHA: ...
OS / cihaz / WebView2: ...
Agent version: ...
Gateway version: ...
Model + provider adapter: ...
Scenarios: ...
Unit/contract/integration: PASS/FAIL/BLOCKED
Live audio + tool result: PASS/FAIL/BLOCKED
Approval denial: PASS/FAIL/BLOCKED
Latency (p50/p95): ...
CPU / RAM peak and idle: ...
Key leak scan: PASS/FAIL/BLOCKED
Known issues + residual risk: ...
Decision: PASS / REWORK / BLOCKED
Reviewer + date: ...
```

**İlgili belgeler:** 01 gereksinimler, 03 protokoller, 04 güvenlik, 06 dağıtım, 08 plan.

## 9. v0.2 — Emotion kalite, gecikme ve izolasyon testleri

**Kabul kriteri:** Sesli oturumun performansı emotion yüzünden bozulmamalı. Emotion modelinin gerçek p95 inference süresi ve model doğruluğu henüz ölçülmedi; aşağıdaki hedefler **tasarım başlangıcı / M-EM2 deney hipotezi**, başarı iddiası değildir.

### 9.1 Kalite ölçütleri (model sahibinden zorunlu kanıt)

| Metrik | Nasıl ölçülür? | Karar |
|---|---|---|
| Segment sınıflandırma | Gizli test seti üzerinde sınıf başı precision/recall/F1, macro-F1, confusion matrix | Çok dengesiz sınıflar gizlenemez |
| Konuşmacı genellemesi | Speaker-disjoint test; eğitim sızıntısı kontrolü | Aynı konuşmacı train+test kabul değil |
| Türkçe uygunluğu | Doğal Türkçe, aksan, yaş grupları, konuşma hızı, mikrofon çeşitleri | Uygunluğu gösterilmeden TR başarı iddiası yok |
| Null/sessizlik/gürültü | sessizlik, non-speech, gürültü, çoklu konuşmacı ve playback echo | `uncertain`/suppression gözlenir |
| Skor kalibrasyonu | reliability diagrams / ECE / Brier (uygunsa) | Kalibre edilmemiş score'a “olasılık” denmez |
| Model paritesi | Native inference vs packaged runtime/ONNX fixture çıktıları | Tolerans önceden belirlenir, raporlanır |
| Adaptif etki | Aynı konuşma senaryosu `visual_only` vs `adaptive`, kör insan değerlendirmesi | Gürültü/düşük güven halinde manipülatif tepki yok |

Bu ölçütlerin hedef eşikleri **veri ve iş gereksinimi görüldükten sonra** önceden belirlenecek. Testten sonra başarı çıtasını geriye dönük değiştirmek yasak.

### 9.2 Perf hedefleri ve veri toplama

| İşaret | İlk hedef / üst sınır | Açıklama |
|---|---|---|
| `E-P95` | Tam hazır pencere sonrası inference p95 **≤ 200 ms aday hedef** | Yalnız ön benchmark; model büyüklüğü bilinmiyor |
| `E-UI` | UI emotion gösterimi **≤ 4 güncelleme/sn** | Hysteresis ve sakin ekran; model stride'a göre optimize |
| `V-REG` | Emotion açık/kapalı karşılaştırmasında gateway ek p95 gecikme farkı **≤ 50 ms aday hedef** | Aynı cihaz/ağ/replay ile 30+ tekrar; veriyle kalibre |
| `A-DROP` | Emotion kuyruğunda **sınırsız backlog yok** | Bounded max 1–2 pencere; drop-oldest metriği |
| `E-CPU` | CPU/bellek bütçesi hedef cihaz profilinden çıkarılacak | Model görülmeden yüzde/RAM uydurulmaz |
| `E-RECOVERY` | Worker crash → voice/tool oturumu kesilmez | Uygulama log ve UI `degraded` |
| `E-COLD` | Model load/warmup p50/p95 ölçülür; onboarding beklemez | Soğuk/yineleme başlangıcı ayrı |

Ayrı ölçülecek süreler: capture→window ready; preprocessing; queue wait; inference; smoothing; UI publish; provider context insertion. `end_to_end_emotion_lag` bunların toplamı; inference süresi ile karıştırılmaz. Ana ses hattında capture-to-provider ve provider-to-playback p50/p95; OpenAI ağ gecikmesi ayrı.

### 9.3 Ek test matrisi

| Test ID | Test | Geçiş koşulu |
|---|---|---|
| EM-T01 | Manifest/hash ve model lisans kanıtı | Artifacts doğru, unknown rights → release BLOCKED |
| EM-T02 | Model load / sample rate / VAD | Beklenen shape, dtype, sr ve window fixtures |
| EM-T03 | Model failure/timeout | Voice ve tool roundtrip PASS; UI degraded |
| EM-T04 | Backpressure / CPU contention | Kuyruk bounded, ana ses yolunda kabul bütçesi |
| EM-T05 | Session/turn stale/out-of-order events | Eski tahmin başka oturum veya tura karışmaz |
| EM-T06 | Consent off / visual_only | OpenAI'ye **sıfır** ek emotion context |
| EM-T07 | Consent revocation race | Revoke sonrası outbound context sıfır; pending buffer temiz |
| EM-T08 | Provider capability unsupported | Adaptif özellik disable, sadece görsel analiz sürer |
| EM-T09 | Model trust (malformed/tampered) | Model reddedilir; process key/DB erişimi yok |
| EM-T10 | Clean installer/no-Python/no-Docker | Model dosyası + CPU runtime yüklenir ve çalışır |
| EM-T11 | Çoklu konuşmacı/echo/gürültü | Uygun suppression/belirsizlik davranışı belgeli |
| EM-T12 | UI erişilebilirlik ve dil | Tahmin kesinlik ifade etmiyor, reduced-motion PASS |
| EM-T13 | Adaptif davranış karşılaştırması | Önceden yazılı ölçüm protokolü ve insan incelemesi |
| EM-T14 | En az 30 dakika long run | Memory leak, handle leak, temp dosya ve queue growth yok |

### 9.4 Benchmark protokolü

Referans cihazın OS/build, RAM, CPU, model dosya SHA'sı, model formatı, runtime sürümü, ses örnekleme hızı, test konuşma seti ve ağ koşulları kaydedilir. 1) Baseline emotion `off`, 2) `visual_only`, 3) `adaptive` karşılaştırılır. Cold start ve warm start ayrı; stress test sırasında voice stream ve tasks.add tool çağrısı çalışır. Ortalama yerine **p50/p95/p99, en kötü durum ve sayım** sunulur. Sentetik fake sonuç gerçek eğitimli model başarısı diye raporlanmaz.

### 9.5 CI ve release eşikleri

- Pull request CI: stub model/small deterministic fixture contract ve failover testleri; gerçek modelin gizli ağırlıkları zorunlu çevrimiçi indirmez.
- İzinli/release CI: model integrity, CPU smoke, paket boyutu, malware/secret scan, Windows installer smoke.
- Ayrı offline kalite harness: model sahibince verilen veya kullanım izni olan holdout sesler; gizli/sentetik olmayan veriler üçüncü taraflara yüklenmez.
- Model skor/etiket sınıfları değiştiğinde şema fixtures, UI dil eşlemeleri ve adaptif policy testi zorunludur.

**Kabul raporuna eklenecek alanlar:** emotion model SHA; lisans/dağıtım izni; model inference CPU p95; cold start; voice regression p95; macro-F1 ve test seti; calibration; consent E2E; `Emotion Context Bridge` canlı capability PASS/BLOCKED. Bilinmeyen alanlar `BLOCKED/NOT_MEASURED`; tahmin edilip PASS yazılmaz.

**Referans:** [09 — Emotion Engine](09_EMOTION_ENGINE.md).

## 10. WP-02 — Gerçek / mock ayrımı ve yeni test grupları

| Grup | Gerçek | Mock / fake | Dosya |
|---|---|---|---|
| Gateway semantik kanal | Gateway adapter + gerçek WebSocket istemcisi | OpenAI sunucusu (loopback) | `kaiwen-gateway/tests/test_openai_realtime_semantic.py`, `test_openai_gpt_live_semantic.py`, `test_voice_semantic.py` |
| Relay ↔ Gateway ↔ Agent | Gateway adapter, `VoiceBridgeSession`, `LiveSession`, Agent `ToolExecutor`, onay kapısı, SQLite | OpenAI sunucusu | `services/relay-runtime/tests/test_gateway_live_integration.py` |
| Ses hattı (UI) | `capture.ts`, `playback.ts`, `frame.ts`, AudioWorklet betiği | `getUserMedia`, `AudioContext`, render thread | `apps/desktop/src/shared/audio/audioPipeline.test.ts` |
| Paketli sidecar | PyInstaller exe; PATH'te Python yok | — | `tests/test_packaged_sidecar.py` (`RELAY_RUNTIME_EXE`) |
| Gerçek mikrofon/hoparlör | — | — | **NOT_TESTED** |
| Canlı OpenAI | — | — | **NOT_VERIFIED** (ücretli, kullanıcı başlatır) |

Ölçüm notu: tek makinede az örnekli ölçümler benchmark sayılmaz. p50/p95 yalnız yeterli örnek olduğunda raporlanır.

## WP-03 test sonuçları (2026-11-24)

| Alan | Sonuç |
|---|---|
| Linux shutdown | `ControlChannel` POSIX'te event-loop fd okuyucu (thread yok); Ubuntu CI PASS; birim testleri (`test_control_channel.py`) |
| Installer smoke | `scripts/windows/installer-smoke.ps1`: kurulum 2,3 sn, kaldırma (uygulama çalışırken) 1,1 sn, yeniden kurulum 2,1 sn, kalıntı yok, kullanıcı verisi korunur; CI `package` işinde de koşar |
| Emotion adapter (CI, stub worker) | bütünlük kapısı (eksik/bozuk/yabancı kod/sembolik bağlantı/`__pycache__`), worker çökmesi, bozuk yanıt, hang→timeout, sınırlı kuyruk, `off` worker açmaz, `adaptive` bloklu |
| Emotion adapter (yerel, gerçek model) | yükleme, örnek WAV akışında etiketler manifest sınıflarında, sessizlikte etiket yok; `-m real_model` (CI'da asla) |
| Ölçümler | bkz. `documents/09_EMOTION_ENGINE.md` §15.6 (`-m measure`, yerel) |
| UI | `EmotionIndicator.test.tsx`: Türkçe etiket, yüzde yok, sessizlik/konuşma dışı, neden kodları, TEST adaptörü işareti |

## WP-04 test sonuçları (2026-11-24)

| Alan | Gerçek / mock | Sonuç |
|---|---|---|
| Frontend (ESLint, tsc, Vitest) | fake cihaz | 105 test (10 dosya); capture (cihaz seçimi, ihlal kodları, kopma, sıra sürekliliği, geri basınç sayacı), playback (`setSinkId`, underrun, kapanış sonrası çerçeve), cihaz listesi/tercihler, `AudioDevices` bileşeni |
| Ses/tur akışları | **gerçek Gateway adapter + Agent**, mock OpenAI | iki ardışık tur, eski tur sesinin yeni tura sızmaması, oturum sonunda temizlik ve yeni oturum, sağlayıcı kopması (otomatik yeniden bağlanma yok), 100 çerçeve kayıpsız/sıralı |
| Duygu fan-out | gerçek Gateway + stub worker | tek akış; pencereler Gateway çerçevelerinin dilimi; asılı worker ses hattını geciktirmez/düşürmez; oturum kapanınca worker süreci kalmaz |
| Duygu toparlanma | stub worker | ERROR → yeni worker → gözlemler sürer; tükenince ERROR'da kalır, mod değişimi iptal eder |
| Gerçek model (yerel) | gerçek ONNX | yükleme, örnek WAV akışı, sessizlik, 20 sn akış, 15 dk kararlılık |
| Installer | gerçek Windows | smoke: kurulum 2,0 sn / çalışırken kaldırma 2,0 sn / yeniden kurulum 1,9 sn; uygulama + sidecar süreçleri başlıyor, kalıntı yok |
| Paketli WebView2 (CDP ile salt-okunur yoklama) | **gerçek paketli uygulama** | origin `tauri.localhost`, `setSinkId` var, AudioContext 16 kHz (baseLatency 10 ms), **AudioWorklet CSP altında yüklendi**, mikrofon izni `prompt`, cihaz adları izinden önce gizli |
| Gerçek mikrofon yakalama / hoparlör çalma | — | **NOT_TESTED** (WebView2 izin istemi kullanıcıya aittir; Relay'de "Mikrofonu test et" düğmesi bunu tek tıkla yapar) |

Gerçek donanım: bu makinede Realtek mikrofon ve hoparlör **mevcut** (Windows uç noktaları ve gizlilik izni "Allow" görüldü), ancak izin istemini kullanıcı adına onaylamadığım için uçtan uca yakalama yapılmadı.
