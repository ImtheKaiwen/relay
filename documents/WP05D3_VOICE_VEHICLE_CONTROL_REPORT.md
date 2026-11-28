# WP-05D.3 — Sesli araç kontrolü entegrasyonu: rapor

**Tarih:** 2026-11-28 · **Branch:** `feat/wp05d3-voice-vehicle` (PR #34'ün branch'i üzerine) · **Kapsam:** ekrandaki 3D araç benzetimi. Gerçek araç, CAN, OBD veya donanım yoktur.

> **Ne kanıtlandı, ne kanıtlanmadı.** Araç çağrısının gerçek 3D modeli hareket ettirdiği ve gerçek sonucun sağlayıcıya döndüğü **ücretsiz senaryolu test sağlayıcısıyla** (paketli uygulama) ve **sahte OpenAI sunucularıyla** (Realtime ve GPT-Live protokolleri) doğrulandı. Gerçek bir modelin Türkçe cümleden doğru aracı çağırdığı, ne söylediği, gerçek mikrofonla davranışı ve gerçek konuşma gecikmesi **DOĞRULANMADI**. Ücretli hiçbir çağrı yapılmadı.

## 1. Önceki aşamalar

PR #33 ve #34'ün CI/Security işleri yeniden çalıştırıldı; GitHub ödeme/harcama limiti yüzünden hiçbiri başlamadı. **Hiçbir PR merge edilmedi.** PR #34 için görsel kullanıcı onayı henüz verilmedi; bu aşama onun üzerine kuruludur.

## 2. Mimari

```
konuşma ─ sağlayıcı (test | Realtime | GPT-Live delegation)
          └ araç önerisi → kaiwen-agent (doğrulama, yetki, tekrar koruması)
              └ vehicle.control → VehicleBridge → olay vehicle.command
                  └ useVehicleCommands → VehicleController ← elle panel
                      └ 3D sahne
                  ┌ komut vehicle.result (gerçek durum)
          ┌ araç sonucu ← 
```

- Yeni agent çatısı, gateway veya LLM istemcisi yok; mevcut hat kullanıldı.
- Tek yetkili araç durumu UI'daki `VehicleController`'dır. Runtime durum tutmaz.
- `vehicle.control`: tek çağrıda 1–8 komut. Çoklu istek (“kapıları aç, farları yak, önden göster”) tek araç çağrısı ve tek arka plan yanıtıdır.
- `vehicle.status`: salt okunur; modelin yetenekleri ve anlık durum. Oturum başında ayrıca bağlam itilmez (ek maliyet yok).
- Protokol `vehicle/1`: benzersiz istek kimliği, oturum bağı, şema, 3 sn zaman aşımı, bağlantı kopunca iptal, geç/yinelenen yanıtın yok sayılması (ayrıntı `03_PROTOCOLS_AND_CONTRACTS.md`).
- Kabul ≠ tamamlanma: sonuç `current`/`target` verir; modele “açılıyor de, açıldı deme” talimatı ve sonuç notu gider.

## 3. İzin politikası

| Durum | Davranış |
|---|---|
| Araç komutu | Onay **istenmez**; yalnız `vehicle:simulate` yetkisi |
| Başka bir onay bekliyorken değiştiren komut | `VEHICLE_BUSY`; hiçbir şey değişmez, kart ekranda kalır |
| Onay beklerken durum okuma | Serbest |
| Görev ekleme | Eskisi gibi her seferinde onay |
| Ücretli oturum | Eskisi gibi maliyet onayı, süre ve oturum sınırı |

Onay kartındaki **açıklama metni** değişti: “her işlem ayrıca izin ister” artık doğru olmayacaktı; şimdi görev eklemenin izin istediğini, araç benzetiminin istemediğini söylüyor. Onay mekanizması ve sürümü aynı.

## 4. Desteklenen komutlar (mevcut model)

Sürücü/yolcu/sağ/sol kapı ve tüm kapılar (aç, kapat, yüzde), ön kapak, farlar, sol/sağ sinyal, dörtlüler, kamera (genel, ön, sol, arka, sağ), sıfırlama, durum sorma. Camlar, bagaj, arka kapılar, uzun far, iç aydınlatma, ayna, tavan: komut araca gider ve `unsupported` döner. Sağ/sol aracın kendi yönüdür; sürücü tarafı manifestten gelir.

Hangi kapı olduğu belirsizse test sağlayıcısı kısa bir soru sorar ve hiçbir şey değiştirmez; gerçek modele aynı davranış talimatla istenir.

## 5. Sağlayıcılar

| Yol | Mekanizma | Doğrulama |
|---|---|---|
| Test sağlayıcısı | Sabit Türkçe kural listesi (dil anlama değildir) | Paketli uçtan uca |
| `gpt-realtime` | Yerel function calling | Sahte sunucu: bildirim, çağrı, `function_call_output` |
| `gpt-live-1(.1)` | Mevcut Responses delegation (`gpt-6-luna`) | Sahte sunucu: delegation, çağrı, `response.item.create` |

**Demo için önemli sınır:** GPT-Live oturumu 12 arka plan yanıtında kapanır (mevcut maliyet koruması; değiştirilmedi). Bir araç isteği tipik olarak iki arka plan yanıtı harcarsa bir oturum yaklaşık 6 araç isteği kaldırır — bu sayı gerçek oturumda **ölçülmedi**. Ayrıca açılış başına 3 canlı oturum ve en çok 120 sn sınırı sürer.

## 6. Aralıklı test sorunları (WP-05D.2)

| Konu | Bulgu |
|---|---|
| Küçültülmüşken çizim | **Kanıtlanmış bir boşluk bulundu ve düzeltildi:** küçültme bildirimi yalnız değişim anında gönderiliyordu; o sırada oluşturulan sahne kendini görünür sanıyordu. Bunun gözlenen iki hatanın nedeni olduğu **kanıtlanmadı**. |
| Beklenmedik kamera/parça durumu | Neden **belirlenemedi**. Eski kanıt dosyası saklanmamıştı. |
| Test yalıtımı | Test penceresi artık gerçek fare/klavyeye kapalı (devre dışı + görev çubuğunda yok), ayrı kimlik ve klasörde; sahne “neden çizmiyorum” bilgisini yayımlıyor. |
| Yeniden koşular | Son derlemede küçültme 10 kez denendi (`ui_voice.py` 6, `ui_control.py` 3, `ui_vehicle.py` 1): hiçbirinde çizim yok. `ui_control.py` üç kez üst üste 57/57. Aralıklı sonuç görülmedi; bu, tekrar olmayacağını kanıtlamaz. |

Ayrıca bulunan ve düzeltilen kusur (WP-05C'den): transkript, hemen ardından uzun bir yanıt gelince yeni mesajları izlemeyi bırakıyor ve bir daha toparlanmıyordu. Paketli uygulamada ölçülerek doğrulandı, birim testi eklendi.

## 7. Testler

| Katman | Sonuç |
|---|---|
| Python (ruff, format, pyright, pytest) | Geçti: 270 test, 12 atlandı (yerel duygu modeli ve paket gerektirenler) |
| Arayüz testleri | ui 13, vehicle 33, web 4, desktop 155 (hepsi geçti; lint ve typecheck temiz) |
| Rust | fmt, clippy (ayrıca `ui-lab`), test `--include-ignored` 29, kasa testleri: geçti |
| Bağımlılık denetimleri | `pip-audit`, `pnpm audit --prod --audit-level high`: açık yok; `cargo audit`: 6 izinli uyarı |
| Paketlenmiş sidecar smoke | 3/3 |
| `ui_voice.py` (paketli, sesli yol) | 51/51 |
| `ui_control.py` / `ui_vehicle.py` | 57/57 (üç koşu) / 32/32 |
| `ui_accept.py` / `ui_walk.py` | 49/49 / 51 görüntü, ihlal yok |
| GitHub CI/Security | **ÇALIŞMADI** (ödeme/harcama limiti) |
| gitleaks, Ubuntu, installer | **ÇALIŞTIRILMADI** |

`ui_voice.py` kapsamı: belgelenen cümleler, çoklu ve hızlı komutlar, hareket ortasında ters komut, elle + sesli kullanım, gizli sayfa, küçültme (6 kez), bağlam kaybı, onay beklerken `busy` ve görev onayı akışı, model yokken, oturum yaşam döngüsü, CSP. Oturum kapanırken bekleyen komut, kopan bağlantı, geç/yinelenen yanıt ve başka oturum yanıtı runtime testlerinde (`tests/test_vehicle.py`) doğrulandı.

## 8. Gecikme (yerel hat; **konuşma gecikmesi değildir**)

Yazılı test cümlesi, senaryolu sağlayıcı, ses tanıma ve model yok. RTX 4050, tek makine, 20'şer tekrar.

| Ölçüm (ms) | Far ortanca / p95 / en çok | Kapı ortanca / p95 / en çok |
|---|---|---|
| Sağlayıcı + Agent işleme (yazılı girdi → `vehicle.command`) | 8.6 / 21.1 / 21.4 | 12.6 / 41.5 / 76.4 |
| Komutun kabulü (UI'da `VehicleController`) | 0.2 / 0.3 / 0.4 | 0.2 / 0.3 / 0.4 |
| Runtime ↔ arayüz gidiş-dönüş (`vehicle.command` → `tool.completed`) | 13.1 / 18.8 / 19.5 | 13.7 / 62.4 / 109.8 |
| İlk görsel değişim (komut → çizilen kare) | 7.9 / 11.7 / 13.6 | 26.4 / 32.3 / 32.4 |
| Hareketin tamamlanması | 7.9 / 11.7 / 13.6 | 1068.1 / 1080.0 / 1081.5 |
| Yazılı girdi → senaryolu yanıt metni | 24.6 / 38.4 / 40.7 | 26.8 / 135.6 / 151.7 |

Gerçek kullanımda buna ses tanıma, modelin karar süresi, ağ ve (GPT-Live'da) arka plan modeli eklenir; hiçbiri ölçülmedi.

## 9. Web ve masaüstü

Ortak: `VehicleController`, panel, 3D görünüm ve `createVehicleResponder` (`packages/vehicle`). Web demosu **sahte veriyle** çalışır ve bunu ekranda söyler; sesli kontrolü yoktur ve bu aşamada eklenmedi.

Gerçek web sunumu için eksikler (yapılmadı):

1. Sunucuda çalışan runtime: kullanıcı/oturum kimliği, oturum yalıtımı, kota ve maliyet sınırı. Bugünkü runtime tek kullanıcılı, yalnız `127.0.0.1` dinleyen bir sidecar'dır.
2. API anahtarı yalnız sunucuda; tarayıcıya kısa ömürlü oturum belirteci. Pakete, depolamaya veya açık ayara anahtar konmaz.
3. TLS üzerinden WebSocket ve tarayıcı istemci adaptörü (bugünkü `RuntimeClient` yalnız `ws://127.0.0.1` kabul eder).
4. HTTPS'te mikrofon izni, ses taşıma ve yankı/gecikme testi.
5. Araç modeli: hakları doğrulanmış bir model olmadan **web'de yayımlanamaz**.
6. Görev deposu ve onay akışının çok kullanıcılı hâli; denetim kaydı, hız sınırı.

## 10. Gerçek mikrofon ve ücretli test senaryoları (sizin başlatacağınız)

Bunlar için **normal kimlikli** bir derleme hazırlandı (ajan tarafından hiç çalıştırılmadı):
`apps\desktop\src-tauri\target\d3-live\release\relay-desktop.exe`
Bu derleme kayıtlı API anahtarınızı ve gerçek Relay veri klasörünüzü kullanır; duygu modeli içermez. Test (`d3`) derlemesinde ücretli sağlayıcı kapalıdır.

Hazırlık: açık Relay'leri kapatın (kurulu olan dahil); kulaklık takın; OpenAI hesabında kullanım limiti tanımlayın; modeli kendi PowerShell pencerenizde `scripts\vehicle\install-local-vehicle.ps1 -Target app` ile kurun.

Önce `gpt-realtime`, 60 sn:

| # | Söyleyin | Beklenen |
|---|---|---|
| 1 | “Sürücü kapısını aç.” | Sol ön kapı açılır; “açılıyor” der; onay kartı çıkmaz |
| 2 | “Yolcu kapısını yarıya kadar aç.” | Sağ kapı %50 |
| 3 | “Farları yak ve aracı önden göster.” | İkisi birlikte |
| 4 | “Camları indir.” | Desteklenmediğini söyler; hiçbir şey değişmez |
| 5 | “Kapıyı aç.” | Hangi kapı olduğunu sorar |
| 6 | “Her şeyi eski haline getir.” | Hepsi sıfırlanır |
| 7 | Konuşurken araya girin: “Dur, kapıyı kapat.” | Eski yanıt susar; yeni komut uygulanır |
| 8 | “Yapılacaklara lastik kontrolü ekle”, kart açıkken “farları yak” | Farlar değişmez; önce onayı yanıtlamanızı söyler |

Aynı 1, 3, 4, 6'yı `gpt-live-1.1` ile tekrarlayın. Her adımda not edin: doğru parça mı hareket etti, asistan ne dedi, sözün bitiminden harekete kadar yaklaşık süre, Etkinlik sayfasındaki sonuç. Anahtarı hiçbir yere yazmayın veya paylaşmayın.

## 11. Açık sorunlar

- Gerçek model davranışı, gerçek mikrofon, gerçek gecikme ve GPT-Live bütçe tüketimi doğrulanmadı.
- Normal kimlikli derleme hazır ama çalıştırılmadı; installer üretilmedi.
- Model kullanım hakları hâlâ doğrulanmadı; model repo ve installer dışında.
- Söz kesme, gönderilmiş bir araç komutunu geri almaz.
- Küçültme hatasının kök nedeni kesinleşmedi (§6).

## 12. Karar

**PARTIAL_COMPLETE.** Ücretsiz sağlayıcıyla uçtan uca akış gerçek 3D modelde çalışıyor ve gerçek sonuç sağlayıcıya dönüyor; iki OpenAI protokolü sahte sunucuyla doğrulandı. Eksik kalan: gerçek modelle ve gerçek mikrofonla doğrulama (yalnız siz başlatabilirsiniz) ve GitHub CI/Security (ödeme/harcama limiti). Bunlar tamamlanmadan merge edilmemelidir.
