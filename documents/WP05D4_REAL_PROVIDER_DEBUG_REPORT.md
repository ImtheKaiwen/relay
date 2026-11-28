# WP-05D.4-R1 — Gerçek OpenAI oturumu hata giderme

**Tarih:** 2026-11-28 · **Branch:** `fix/wp05d4-real-provider` (PR #35'in branch'i üzerine) · **Ücretli çağrı:** bu çalışmada hiçbiri yapılmadı.

> **Sonuç baştan:** başarısız testin kök nedeni **kesinleşmedi**. Eski kayıtlar sesin sağlayıcıya ulaşıp ulaşmadığını tutmuyordu. Bu eksik giderildi, yanında kanıtlanmış kusurlar düzeltildi. Gerçek GPT-Realtime ve GPT-Live **VERIFIED DEĞİL**; sizin tekrar testiniz gerekiyor.

## 1. Başarısız test: bulgular

Kaynak: `%APPDATA%\app.relay.desktop\diagnostics.log` (içeriksiz; yalnız okundu). Okunan dosyanın sizin gerçek dosyanız olduğu, ajanın özel AppData kopyasında bu dosyanın bulunmadığı kontrol edilerek doğrulandı.

| Yerel saat | Model | Kayıt |
|---|---|---|
| 18:59 | gpt-live-1 | “ready” → 32 sn sonra süre sınırı; arka plan yanıtı 0, hata yok |
| 19:03 | gpt-live-1 | “ready” → 30 sn sonra sizin durdurmanız; 0, hata yok |
| 19:03 | gpt-realtime | “ready” (native araçlar) → 17 sn sonra süre sınırı; **sağlayıcıdan hiç `response.created` yok**, hata yok |

Sizin beyanınız: “Mikrofonu aç”a bastınız, seviye hareket etti. WebView2 mikrofon izni “izin verildi”. Yani **yakalama çalışıyordu**; kopukluk yakalamadan sonra. Eski sürümde runtime'a ulaşan ve sağlayıcıya giden ses hiç sayılmadığı için hangi katman olduğu bu kayıtlardan **söylenemez**.

“Ready” yazısı da yanıltıcıydı: sağlayıcı onaylamadan, köprü başlar başlamaz yazılıyordu.

## 2. Katman katman

| Katman | Durum | Kanıt |
|---|---|---|
| 1–3 Oturum isteği, maliyet onayı, runtime | Çalıştı | Günlükte `session.requested` |
| 4–6 Gateway, WebSocket, kimlik, yapılandırma | **Bilinmiyor** (hata kaydı yok) | Bağlantı/anahtar hatası olsaydı `bridge_failed` yazılırdı; onay mesajı kaydedilmiyordu |
| 7–8 Mikrofon, yakalama | Çalıştı | Sizin gözleminiz |
| 9 Arayüz → runtime | Gerçek oturum için bilinmiyor; paketli uygulamada **sentetik tonla** doğrulandı | §5 |
| 10–12 OpenAI'nin sesi alması, VAD | **Bilinmiyor** | Kaydedilmiyordu |
| 13 Kullanıcı transkripti | gpt-realtime'da **tasarım gereği yok** (giriş transkripsiyonu ayrı ücretli ve kapalı; kararınız: kapalı kalsın). GPT-Live'da olmalı | Kod |
| 14–18 Yanıt, araç, araç hareketi | Gerçekleşmedi | Yanıt sayacı 0, araç kaydı yok |

26 Kasım'da GPT-Live ile sesli görev ekleme çalışmıştı. O günden beri ses yakalama kodu, CSP ve runtime ses hattı değişmedi; değişen araç tanımları (WP-05D.3) ve arayüzün yeniden yapılandırılması. Araç şemasının reddi hata olarak görünmeliydi; görünmedi. Bu karşılaştırma bir neden **kanıtlamaz**.

## 3. Resmî API sözleşmesiyle karşılaştırma (2026-11-28 okundu)

| Konu | Relay | Belge | Sonuç |
|---|---|---|---|
| Realtime adresi | `wss://api.openai.com/v1/realtime?model=…`, Bearer | aynı | Uyumlu |
| Realtime ses | `audio/pcm` 24 kHz mono; 16→24 kHz yeniden örnekleme | yalnız 24 kHz | Uyumlu |
| VAD | `server_vad`, `create_response` ve `interrupt_response` açık | aynı alanlar | Uyumlu |
| Olay adları | `response.output_audio*.delta`, `function_call_output` + `response.create` | aynı | Uyumlu |
| GPT-Live | `/v1/live/sessions`, `session.start`, `session.input_audio.append`, `response.event` | aynı; sessizlik dahil kesintisiz ses ister | Uyumlu |
| Model | `gpt-realtime` | **kullanımdan kaldırılacak: 20 Ocak 2027**, yerine `gpt-realtime-2.1` | Şimdi çalışır; değiştirilmedi |
| Arka plan modeli | `gpt-6-luna` | belgeler arasında `gpt-6-luna` / `gpt-5.6-luna` tutarsız | Doğrulanmalı |

Kaynaklar: developers.openai.com/api/docs/guides/realtime-websocket, …/realtime-conversations, …/realtime-vad, …/live-delegation, …/deprecations ve sunucu olayları referansı. Bazı uzun sayfaların bir kısmı özetlenerek okunabildi.

**Sahte sunucuların körlüğü:** mock sunucular geçerli her şeyi kabul eder; model erişimi, kota, şema reddi ve gerçek VAD'ı taklit etmez. Bu yüzden önceki “geçti” sonuçları gerçek entegrasyon kanıtı değildi.

## 4. Kanıtlanan kusurlar ve düzeltmeler

| Kusur | Kanıt | Düzeltme |
|---|---|---|
| Sağlayıcı soketi **temiz** kapatırsa oturum hiçbir hata göstermeden “açık” kalıyor | Yazılan test düzeltmesiz başarısız oldu | Olay akışı bitince hata (`PROVIDER_CLOSED`) ve kapanış |
| Sağlayıcı onaylamadan “hazır” deniyordu | Kod | “Hazır” yalnız `session.updated` / `session.started` sonrası; 12 sn'de gelmezse hata |
| Anahtar, yetki, kota hataları tek mesaja düşüyordu | Kod | Ayrı kodlar ve kısa Türkçe mesajlar |
| Onay kartı 3D sahnenin içine sıkışıyor | Ölçüm: 683 px kart, 249–725 px sahne içinde, araç kapalı | Mevcut shadcn `Dialog` içine; kurallar aynı |
| Transkript 100 satırdan sonra yeni mesajları takip etmiyor (WP-05D.3 gerilemesi) | Paketli uygulamada ölçüm: 100 satırda gecikme 477 → 2109 px | Listede scroll anchoring kapatıldı; sonrası 0–1 px |

Ayrıca eklendi (kusur düzeltmesi değil, teşhis):

- Her oturumda içeriksiz `session.summary` satırı (§6).
- Oturum bir şey yapmadan biterse ilk kopan katmanın mesajı: mikrofondan ses gelmedi → yalnız sessizlik → sağlayıcı hazır olmadı → ses iletilemedi → konuşma algılanmadı → yanıt üretilmedi. 5 sn'den kısa oturumda söylenmez.
- Sağlayıcı konuşmayı algıladığında “Sizi duyuyorum”; gpt-realtime'da “sözleriniz yazıya dökülmez” notu.

Gözlem, Gateway adaptörlerinin açık `transport_connector` noktasıyla yapılır; Gateway yamalanmadı, ikinci OpenAI istemcisi yok.

## 5. Mikrofon ve ses paketi ölçümleri

**Sentetik ton, gerçek mikrofon değil** (paketli uygulama, `ui_audio.py`):

| Ölçüm | Değer |
|---|---|
| Süre | 7,2 sn |
| Runtime'a ulaşan kare (20 ms) | 319 (≈50/sn) |
| Sinyal taşıyan | 318 |
| Gateway köprüsünün aldığı | 319 |
| Düşen | 0 |
| Tepe (0–32767) | 9993 |

Runtime → sağlayıcı (sahte sunucu, `test_provider_visibility.py`): 50 kare → 50 `input_audio_buffer.append`, 48.000 bayt (24 kHz PCM16), tepe > 5000.

Gerçek mikrofon ve gerçek OpenAI ile ölçüm: **yok**.

## 6. Tekrar testinde ne kaydedilecek

`session.summary` alanları: `mic_frames`, `mic_signal_frames`, `mic_peak`, `mic_dropped`, `mic_forwarded`, `sent_audio_chunks`, `sent_audio_bytes`, `sent_audio_peak`, `received_audio_chunks`, `played_frames`, `connected_ms`, `ready_ms`, `speech_ms`, `response_ms`, `output_ms`, `user_transcripts`, `assistant_transcripts`, `tool_calls`, `closed_by_provider`, `sent_events`, `received_events` (yalnız olay adı:sayı), `provider_error_codes`, `code` (ilk kopan katman). Ses, metin veya anahtar yazılmaz.

## 7. Testler

| Denetim (son derleme) | Sonuç |
|---|---|
| Python: ruff, format, pyright, pytest | Geçti: 281, 12 atlandı |
| Arayüz: lint, typecheck, test, iki build | Geçti: ui 13, vehicle 33, web 4, desktop 157 |
| `pnpm audit --prod --audit-level high` | Açık yok |
| Rust | Bu branch'te Rust, `uv.lock` ve `pnpm-lock` değişmedi; Rust testleri yeniden **koşulmadı** |
| `ui_voice.py` (iki koşu) / `ui_control.py` | 51/51, 51/51 / 57/57 |
| `ui_vehicle.py` / `ui_accept.py` / `ui_walk.py` | 32/32 / 49/49 / 51 görüntü, ihlal yok |
| `ui_audio.py` (sentetik) / `ui_consent.py` | geçti / kart sahne dışında, başlat düğmesi erişilebilir |
| GitHub CI/Security | **ÇALIŞMADI** (ödeme/harcama limiti) |
| gitleaks, Ubuntu, installer | **ÇALIŞTIRILMADI** |

**Başarısız olanlar ve ne oldukları:**

- Yeni yazılan temiz-kapanış testi düzeltmeden önce başarısızdı (kusurun kanıtı).
- Ara bir derlemede `ui_voice.py` transkript takibinde iki kez kaldı. Neden: **WP-05D.3'te eklediğim takip düzeltmesi**, 100 satır sınırı aşılınca tarayıcının konumu kendiliğinden kaydırmasını kullanıcı kaydırması sayıyordu. Düzeltildi (`overflow-anchor: none`); 100 satır üstünde ölçüldü.
- Bir koşuda “elle yapılan değişiklik sesli komuttan sonra korunur” denetimi kaldı; sonraki dört koşuda geçti, neden **belirlenemedi**.
- `test_inference_timeout_does_not_block_submit_and_queue_stays_bounded` (duygu, bu branch'te değişmedi) makine yoğunken üç kez zaman aşımına uğradı; boşken geçti.

Oturum kartının görüntüleri: `.local/wp05d4/before/consent-*.png` ve `.local/wp05d4/after/consent-*.png` (araç görüldüğü için repoda değil).

## 8. Sağlayıcı bazında durum

| Sağlayıcı | Sahte sunucu | Gerçek kullanıcı testi | Durum |
|---|---|---|---|
| gpt-realtime | Ses iletimi, hazır olma, hata sınıfları, kapanış, araç çağrısı geçti | 28 Kasım: **BAŞARISIZ** | **NOT_VERIFIED** |
| gpt-live-1 / 1.1 | Ses iletimi, hazır olma, delegation araç çağrısı geçti | 28 Kasım'da iki oturum, yanıt yok | **NOT_VERIFIED** |

## 9. Sizin tekrar testiniz

Normal kimlikli derleme (ajan çalıştırmadı):

`apps\desktop\src-tauri\target\d4-live\release\relay-desktop.exe`

Önce açık bütün Relay pencerelerini kapatın (aksi halde eskisi öne gelir). Modeliniz zaten kurulu. Kulaklık takın.

1. Model: **gpt-realtime**. “Canlı testi hazırla” → süre **60 sn** → onay → başlat.
2. “Hazır/Oturum açık” yazısını bekleyin, **Mikrofonu aç**.
3. “Merhaba, beni duyuyor musun?” Yanıtı bekleyin. **Normal konuşma yoksa burada durun.**
4. Sırayla, her yanıttan sonra: “Sürücü kapısını aç.” · “Farları yak.” · “İki kapıyı aç ve aracı önden göster.” · “Camları indir.” · “Her şeyi eski haline getir.”
5. Oturumu bitirin. Ekranda çıkan mesajı not edin ve bana “test ettim” deyin; günlük satırlarını ben okurum.
6. Aynısını **gpt-live-1** ile tekrarlayın (burada kendi sözleriniz de yazılmalı).

Her açılışta en çok 3 ücretli oturum hakkı vardır; başarısız deneme de hak tüketir.

## 10. Hâlâ doğrulanmamış

Gerçek sağlayıcıyla her şey; gerçek mikrofon; hoparlörden yankı; gerçek gecikme; GPT-Live bütçe tüketimi; `gpt-6-luna` adının güncelliği; anahtar/kota hata metinlerinin gerçek OpenAI yanıtlarıyla eşleşmesi (sınıflandırma bilinen kod ve HTTP durumlarına dayanır).

## 11. GitHub

#33, #34, #35 değiştirilmedi ve merge edilmedi. CI/Security işleri ödeme/harcama limiti yüzünden başlamıyor.

## 12. Karar

**BLOCKED** — gerçek sağlayıcı sizin testiniz olmadan doğrulanamaz; ayrıca GitHub kontrolleri çalışmıyor. Merge edilmemeli.

---

# WP-05D.4-R2 — GPT-Live gerçek araç kontrolü (2026-11-28, ikinci tur)

Yukarıdaki bölümler R1 anındaki durumdur; güncel durum bu bölümdedir. Ücretli çağrı yine **yapılmadı**.

## R2.1 Kullanıcının doğruladığı GPT-Realtime testi

`d4-live` derlemesi, gerçek mikrofon ve gerçek API. Kullanıcı beyanı: “Sürücü kapısını aç” dendi, kapı açıldı. Günlükteki ilgili oturum (21:04, 30 sn):

| Ölçüm | Değer |
|---|---|
| Mikrofon karesi / sinyalli | 860 / 637 |
| Sağlayıcıya gönderilen | 860 parça, 825.600 bayt |
| Bağlantı / oturum hazır | 0,8 / 1,0 sn |
| Konuşma algılandı (`speech_started`, 2 kez) | ilk 8,6 sn |
| İlk yanıt başladı / ilk ses | 10,7 / 11,1 sn (konuşma başlangıcından ≈2,1 / 2,5 sn; konuşma süresi ve 500 ms sessizlik dahil) |
| Araç | `vehicle.control` alındı → başarılı → sonuç modele gönderildi (aynı saniye) |
| Asistan transkript olayı / oynatılan kare | 47 / 408 |
| Kullanıcı transkripti | 0 (tasarım gereği kapalı) |
| Yanıt sayısı | 3; sağlayıcı hata kodu yok |

**Doğrulandı:** gerçek ses → gerçek `gpt-realtime` → araç çağrısı → Agent → araç hareketi (kullanıcı gözlemi). **Bu kayıtla doğrulanmadı:** araçtan sonraki sesli cevabın içeriği, diğer komutlar, çoklu komut, desteklenmeyen parça cevabı. `received_events` satırı 200 karakterde kesildiği için yanıt olay adları o kayıtta görünmüyor (sınır 600'e çıkarıldı). Önceki üç Realtime oturumunda konuşma ve yanıt var, araç çağrısı yok; ne söylendiği kaydedilmez.

## R2.2 GPT-Live: bulgular

İki `gpt-live-1` oturumu (21:00): bağlantı ve `session.started` var; 243 ve 209 mikrofon karesi (sinyalli) gönderildi; sağlayıcıdan yalnız `session.output_audio.delta` (ve bir `session.usage.updated`) geldi. Transkript yok, delegation yok, hata yok. 20,9 ve 12,0 sn'lik oturumlarda yalnız ≈4,9 ve ≈4,2 sn ses gitmiş. Kullanıcı beyanı: **konuşunca mikrofonu kapattı.** `gpt-live-1.1` gerçek olarak hiç denenmedi.

Resmî rehber (live-conversations): “After `session.started`, keep input audio running, including silence before the caller speaks.” (websocket rehberi: GPT-Live ne zaman dinleyip konuşacağını kesintisiz akıştan belirler.) Relay ise mikrofon açılmadan önce ve kapatıldıktan sonra **hiçbir şey göndermiyordu**.

**Değerlendirme:** sözleşmeye aykırılık kesindir ve gözlemle tam örtüşür. Gerçek API'de nedenin bu olduğu **henüz kanıtlanmadı**; sizin testiniz gösterecek.

## R2.3 Delegation hattı

| Soru | Cevap | Kanıt |
|---|---|---|
| Konuşmayı algılıyor mu | Gerçek testte hayır (yukarıda) | günlük |
| İsteği arka plan modeline aktarıyor mu | Gerçek testte delegation hiç oluşmadı | günlük |
| Arka plan modeli `vehicle.control` / `vehicle.status` görüyor mu | Evet, `session.start` içinde bildiriliyor | sahte sunucu |
| Çağrı Kaiwen Agent'tan geçiyor mu, VehicleController'a ulaşıyor mu | Evet (aynı hat Realtime'da gerçek olarak çalıştı) | sahte sunucu + paketli test sağlayıcısı |
| Sonuç GPT-Live'a dönüyor mu | Evet: `response.item.create` + `response.create` | sahte sunucu |
| Türkçe sesli yanıt | **DOĞRULANMADI** | — |

Arka plan modeli `gpt-6-luna`: resmî delegation rehberi bu adla başlamayı söylüyor, fiyat sayfasında var (websocket rehberindeki örnek `gpt-5.6-luna` kullanıyor). Gönderilen alanlar (`model`, `instructions`, `tools`, `tool_choice`, `parallel_tool_calls=false`, `reasoning.effort=low`, `max_output_tokens=1000`) belgede izinli.

## R2.4 Bulunan ve düzeltilen sorunlar

| Sorun | Düzeltme | Kanıt |
|---|---|---|
| GPT-Live'a ses akışı mikrofon kapalıyken duruyor | Oturum hazır olduktan sonra, mikrofon karesi gelmedikçe gerçek zamanlı sessizlik gönderiliyor (yalnız GPT-Live; “Sözünü kes” sonrası 2 sn bekler) | Kesintisiz akış kapatılınca 4 test kalıyor |
| GPT-Live düz yanıttan sonra “konuşuyor”da takılıyor (tamamlanma olayı yok) | 1,5 sn yeni söz gelmezse “dinliyor” | test |
| GPT-Live satırları hep “kesinleşmemiş” görünüyor | Karşı taraf başlayınca ve oturum bitince satır kesinleşiyor | test |
| Teşhis satırı yanıt olaylarını kesiyordu | Sınır 600 karakter | — |

GPT-Realtime davranışı değiştirilmedi (sessizlik gönderilmediği testle sabit).

**Mikrofon kapalıyken:** GPT-Live oturumu artık sessizlik alır; sizin sesiniz gönderilmez. Süre zaten dakika başı faturalandığı için sessizlik ek ücret getirmez (fiyat sayfası: aktif oturum 0,05 USD/dk, saniye bazında).

## R2.5 Gerçek ve sahte sağlayıcı testleri

| Sağlayıcı | Sahte sunucu | Gerçek |
|---|---|---|
| gpt-realtime | geçti | **Kısmen doğrulandı** (R2.1) |
| gpt-live-1 | geçti (akış sürdüğünde yanıtlayan katı sahte sunucu: konuşup mikrofon kapatma, araç, durum, desteklenmeyen parça, görev onayı) | Düzeltme sonrası **NOT_VERIFIED** |
| gpt-live-1.1 | aynı kod yolu | **NOT_VERIFIED** |

İstenen on bir Türkçe cümlenin hangi araç çağrısına dönüşeceğine **gerçek model** karar verir; sahte sunucu bunu sınayamaz.

| R2 denetimi (son kod) | Sonuç |
|---|---|
| Python ruff, format, pyright, pytest | Geçti: 287, 12 atlandı |
| Arayüz lint, typecheck, test | Geçti: ui 13, vehicle 33, web 4, desktop 158 |
| Paketlenmiş sidecar smoke | 3/3 |
| `ui_audio.py` (sentetik) | geçti (319 kare, düşen 0) |
| `ui_voice.py` / `ui_control.py` / `ui_vehicle.py` | 51/51 / 57/57 / 32/32 |
| `ui_accept.py` / `ui_walk.py` / `ui_consent.py` | 49/49 / 51 görüntü, ihlal yok / çalıştı |
| Rust, bağımlılık kilitleri | Değişmedi; Rust testleri yeniden koşulmadı |
| GitHub CI/Security | **ÇALIŞMADI** (ödeme/harcama limiti) |

Paketli denetimler ücretsiz test sağlayıcısını kullanır; GPT-Live'ı sınamaz.

## R2.6 Delegation maliyeti, sınırlar ve gecikme

- **Bir araç isteği = 2 arka plan yanıtı** (çağrı + sonucu anlatan yanıt). Belgeye ve Relay sayacına göre; gerçek oturumda ölçülmedi. Çoklu komut tek çağrıdır, yine 2 yanıt. Durum sorusu da 2. Araçsız devredilen soru 1.
- Bu akışta gereksiz delegation yok: ses modelinin kendi aracı olmadığı için her araç isteği devredilmek zorunda. Kısaltmak için sonuç sonrası `response.create` atlanamaz; atlanırsa model sonucu söyleyemez.
- **12 yanıt sınırı ≈ 6 araç isteği.** Altıncıdan sonra oturum kapanır. Değiştirilmedi.
- Sabit yük her arka plan yanıtında ≈1.300 token (araç şemaları + talimat; **tahmin**, karakter/4). `gpt-6-luna` fiyatıyla (0,10 / 0,50 USD per 1M) bir araç isteğinin arka plan maliyeti kabaca 0,001 USD'nin altında; ses 120 sn için 0,10 USD. **Gerçek maliyet ölçülmedi.**
- Gerçek ölçüm artık günlükte: `usage_seconds` (ses), `input_tokens` / `cached_tokens` / `output_tokens` (arka plan veya Realtime), `backend_responses_total`, `delegations`. Gecikme: `tool_call_ms`, `tool_result_ms`, `spoken_after_result_ms`. Nihai ücret OpenAI kullanım sayfasından okunur.
- Gecikme için değerlendirilenler: sonucu beklerken ses modelinin kısa bir “hemen yapıyorum” demesi (talimat değişikliği; istenirse), `reasoning.effort` zaten `low`. Ölçüm olmadan değişiklik yapılmadı.

### Renault demo profili önerisi (uygulanmadı; onayınız gerekir)

| Sınır | Bugün | Öneri | Öneriyle en kötü ses maliyeti |
|---|---|---|---|
| Oturum süresi üst sınırı | 120 sn | 300 sn | 0,25 USD / oturum |
| Arka plan yanıtı / oturum | 12 | 40 (≈20 araç isteği) | tahminen < 0,05 USD |
| Açılış başına oturum | 3 | 5 | 1,25 USD ses |

Yalnız işletmenin verdiği bir ayarla (ortam değişkeni) açılacak, arayüzden veya modelden değiştirilemeyecek, kapalıyken bugünkü değerler geçerli olacak şekilde yapılabilir. Onay metni yeni sınırları göstermelidir.

## R2.7 Açık kalanlar

- GPT-Live ve 1.1 gerçek davranışı, Türkçe sesli yanıt, gerçek gecikme ve maliyet.
- 12 yanıt sınırı demo için dar.
- Hoparlör sesi mikrofona dönerse GPT-Live kendi sesini duyabilir: kulaklıkla deneyin.
- GitHub CI/Security ödeme engeli; model lisansı doğrulanmadı.

## R2.8 Güncel derleme ve kısa GPT-Live testi

`apps\desktop\src-tauri\target\r2-live\release\relay-desktop.exe` (ajan çalıştırmadı)

Açık Relay pencerelerini kapatın. Model **gpt-live-1**, süre **120 sn**, kulaklık. Mikrofonu açın; isterseniz cümleden sonra kapatın (artık sorun olmamalı).

Oturum 1 (≤6 araç isteği): “Merhaba, beni duyuyor musun?” → “Sürücü kapısını aç.” → “Sürücü kapısını yarıya kadar aç.” → “İki kapıyı da aç.” → “Aracın kapıları şu anda açık mı?” → “İki kapıyı aç, farları yak ve aracı önden göster.” → “Her şeyi eski haline getir.”

Uygulamayı kapatıp yeniden açmadan oturum 2: “Yolcu kapısını kapat.” → “Farları yak.” → “Farları kapat.” → “Dörtlüleri aç.” → “Camları indir.” → “Bagajı aç.”

Oturum 3: **gpt-live-1.1** ile “Merhaba” ve “Sürücü kapısını aç.”; ayrıca “Yapılacaklara lastik kontrolü ekle” (onay kartı çıkmalı).

İlk oturumda normal konuşmaya yanıt gelmezse durun ve bana haber verin.

## R2.9 Karar

**BLOCKED** — GPT-Live gerçek olarak doğrulanmadı (yalnız sizin testiniz gösterebilir) ve GitHub kontrolleri çalışmıyor. PR #36 onayınız olmadan merge edilmez.
