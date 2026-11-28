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
