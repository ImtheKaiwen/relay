# WP-06 — Final release ve web dağıtımı

**Güncel durum için en alttaki [Proje kapanışı](#proje-kapanışı-2026-11-30) bölümüne bakın.** Önceki bölümler tarihçedir.

**Tarih:** 2026-11-30 · **Branch:** `feat/wp06-release` (PR #40'ın branch'i üzerine) · **Sürüm:** 0.1.0-rc.1

## 0. Karar

| Dağıtım | Karar | Neden |
|---|---|---|
| Masaüstü | **PARTIAL_COMPLETE** | Installer üretildi, içeriği denetlendi, kurulum mantığı doğrulandı; temiz Windows'ta kurulum yapılmadı, imzasız, GitHub kontrolleri çalışmıyor |
| Web | **BLOCKED** | Docker imajları hiç derlenemedi (Docker Desktop çöküyor); gerçek OpenAI ve gerçek tarayıcı mikrofonu denenmedi |

`DESKTOP_RELEASE_READY` ve `WEB_RELEASE_READY` verilmedi. GitHub'da release **oluşturulmadı**: zorunlu CI ve Security kontrolleri çalışmadan yayın yapılmaz.

## 1. Mevcut durum denetimi

| PR | İçerik | Durum |
|---|---|---|
| relay #33 → #34 → #35 → #36 → #37 → #40 | 3D araç … görsel rötuş | hepsi taslak, çakışmasız, birleşmemiş; sıra ile `main` üzerine |
| relay WP-06 | bu çalışma | #40 üzerine taslak |
| gateway #84 | konuşma tarzı yönlendirmesi | taslak; kendi CI'ı geçti; Relay commit `52d8f5de`'ye pinli |
| relay dependabot (#11–#22, #38, #39), gateway dependabot | bağımlılık yükseltmeleri | incelenmedi, birleştirilmedi |

- **CI/Security (relay):** bütün işler “recent account payments have failed or your spending limit needs to be increased” ile başlamıyor.
- **Görsel onay:** WP-05F kullanıcı tarafından onaylandı.
- **Gerçek kullanıcı doğrulaması:** GPT-Realtime ve GPT-Live ile sesli araç kontrolü (kullanıcı beyanı, masaüstü).
- **Doğrulanmayan:** gerçek mikrofonla duygu analizi ve sesli yanıt uyarlaması (durum değiştirilmedi); ayrıca web'de her gerçek yol.

## 2. Dokümantasyon

Yeni: `CURRENT_STATE`, `USER_GUIDE`, `DEVELOPER_GUIDE`, `TROUBLESHOOTING`, `LICENSES_AND_NOTICES`, `SECURITY.md`, `THIRD_PARTY_NOTICES.txt`. Güncellenen: `README`, `CHANGELOG`, `deploy/web/README`, 02, 04, 06, 08, 11, 13, `.env.example`. Tarihsel raporlar silinmedi. Kullanıcı kılavuzunda ürün adı Relay'dir; alt kütüphane adları yalnız teknik ve lisans belgelerindedir. 01, 03, 05, 07, 09, 10 tek tek kodla satır satır karşılaştırılmadı.

## 3. Windows dağıtımı

| Çıktı | Profil | Boyut | SHA-256 |
|---|---|---|---|
| `dist-release\Relay_0.1.0-rc.1_x64-setup.exe` | DISTRIBUTABLE (model yok) | 33.677.246 B | `2aafd6027b0af3334d4848872d5d62da163b249992de98d3eae3166eda3f9437` |
| `installers-internal\Relay_0.1.0-rc.1_x64-setup-INTERNAL-with-emotion-model.exe` | INTERNAL (SER modeli) | 94.863.129 B | `d391561e4979a7169e9a64f6472f424f85b2397cc53d17c1afc4739364e8ef55` |

- İçerik denetimi (`verify_installer.py`): dağıtılabilir 131 dosya, geçti; internal 156 dosya, geçti; internal paket dağıtılabilir kuralıyla bilerek reddediliyor.
- İkon uygulama içi simgeden üretildi (`scripts/make_icons.py`).
- **Kurulum testi** (`installer-smoke.ps1`, ayrı test kimliği “Relay Kurulum Testi”, PATH'te Python yok): eski sürüm kurulumu → rc.1'e güncelleme (kullanıcı verisi korundu) → uygulama ve sidecar kendiliğinden başladı → çalışırken kaldırma (artık dosya, kayıt, kısayol, süreç yok) → yeniden kurulum. **0 hata**; kurulum 16,9 sn, kurulu boyut 107,6 MiB.
- Sınır: bu, geliştirme makinesinde (araç ortamının sanallaştırdığı kullanıcı profili içinde) yapıldı; **temiz Windows değildir**. Windows 11 Home'da Sandbox yok. Test kimlikli derlemede anahtar kasası ve ücretli mod kapalıdır; gerçek kimlikli dağıtım installer'ı bu makinede kurulmadı (mevcut kullanıcı verisine dokunmamak için).

## 4. Dağıtım hakları

Ayrıntı: `LICENSES_AND_NOTICES.md`. SER v5 şartları yalnız proje içi ölçüm/entegrasyona izin veriyor → dağıtılabilir pakette, imajda, release'te yok. Bugatti modeli `RIGHTS_UNVERIFIED` → hiçbir yerde yok. **Tam araç demosu için lisanslı araç modeli gerekiyor.** Model yokken uygulama çizim gösterir.

## 5. Release otomasyonu

`.github/workflows/release.yml` (etiketle): sürüm tutarlılığı → CI (Python, arayüz, Rust, paket) → Security (gitleaks, bağımlılık denetimi) → modelsiz installer + içerik denetimi + kurulum testi + SHA-256 → web imajı derleme/duman testi → **taslak** (rc ise prerelease). Kararlı etiket ek onay değişkeni ister. Dosyalar şema denetiminden geçti; **GitHub'da hiç çalışmadı** (`NOT_VERIFIED`). Elle prosedür: `DEVELOPER_GUIDE.md`. Sürüm önerisi: **0.1.0-rc.1** (prerelease); kararlı 0.1.0 açık maddeler kapanmadan yayımlanmamalı.

## 6. Web sürümü

- `relay_runtime.web`: giriş (erişim kodu → kısa ömürlü belirteç), Origin denetimi, kullanıcı başına ayrı çalışma ortamı ve veritabanı, bağlantı/boşta/hız sınırları, kullanıcı ve toplam günlük ücretli oturum sınırı, sayfa başına nonce'lu CSP, kimlikli araç modeli servisi.
- Arayüz masaüstüyle aynı kaynaktan (`build:web-app`); anahtar ekranı yok.
- Gateway ve Agent aynı bağımlılıklar; ikinci bir sağlayıcı kodu yok.
- Duygu analizi web'de sunulmuyor (politika). `emotion` servisi isteğe bağlı profil olarak duruyor, arka uca bağlı değil.
- Yerelde tarayıcıda doğrulandı (sahte sağlayıcı): giriş, 3D araç, oturum, çok komutlu araç isteği, görev onayı; konsol hatası ve dış istek yok.
- **Denenmedi:** tarayıcı mikrofonu (izin istemini kullanıcı vermeli), gerçek OpenAI, transkript (gerçek), TLS vekili.

## 7. Güvenlik denetimleri (yerel)

| Denetim | Sonuç |
|---|---|
| `pnpm audit --prod --audit-level high` | açık bulunmadı |
| `pip-audit` (çalışma zamanı; git bağımlılığı hariç) | açık bulunmadı |
| `cargo audit` | açık yok; 6 uyarı (bakımsız/sağlamlık: chrono, proc-macro-error, zbus_names, zvariant, glib) |
| Depoda model/anahtar/veritabanı dosyası; geçmişte anahtar biçimli metin (kendi regex taraması) | bulunmadı |
| **gitleaks** | **çalıştırılmadı** (yüklü değil; CI'da zorunlu) |
| Web güvenlik testleri | `test_web_server.py` (26 test) geçti |

## 8. Duygu ve kullanım politikası

OpenAI Usage Policies (yürürlük 2026-11-20, 2026-11-30'da okundu) iş ve eğitim ortamlarında duygu çıkarımını, tıbbi/güvenlik istisnası dışında, yasaklıyor. Bu yüzden duygu analizi artık **kurulum politikasıyla kapalı** (`RELAY_EMOTION_ALLOWED=1` olmadan arayüz izin sormaz, çalışma ortamı reddeder; web'de hiç açılamaz). Anahtarların açılması politika uygunluğu sağlamaz. Hukuki görüş alınmadı. Gerçek duygu ve sesli uyarlama testi **yapılmadı**.

## 9. Kaynak ve maliyet ölçümleri

Tablo ve VPS önerisi `deploy/web/README.md` içindedir. Özet: arka uç boşta 52 MB; 8 kullanıcıda 56 MB, 0,05 çekirdek (sahte sağlayıcı, Docker dışında); 8 kullanıcıda bir kez ≈1,1 sn gecikme sıçraması (nedeni ayrıştırılmadı). Web arayüzü 1,5 MB. **Ölçülmedi:** Docker imaj boyutları, konteyner tüketimi, gerçek oturum yükü, gerçek maliyet.

## 10. Test sonuçları

| Takım | Sonuç |
|---|---|
| Python (gerçek duygu modeli ve paketli sidecar ile) | 360 geçti, 1 atlandı (POSIX yolu) |
| Masaüstü / araç paketi / ui / web arayüz testleri | 169 / 33 / 13 / 4 geçti |
| Rust (gerçek sidecar testi dahil), clippy | 29 geçti, temiz |
| ruff, pyright, eslint, tsc, sürüm tutarlılığı | temiz |
| Paketli arayüz betikleri (test kimliği) | duygu (model var/yok), ses hattı, gezinti, onay kartı yerleşimi, görsel tarama geçti; sesli araç 51/51, araç 32/32, kabul 49/49, kontrol 57/57; varsayılan politika kapalıyken izin sorulmuyor ve anahtarlar pasif (`ui_policy.py`). Duygu ekranlarını sınayan betikler test derlemesinde `RELAY_EMOTION_ALLOWED=1` ile koştu |
| Installer kurulum/güncelleme/kaldırma (test kimliği) | 0 hata |
| Docker build / Compose | **BLOCKED** (yalnız `docker compose config` doğrulandı) |
| GitHub CI / Security / Release | **BLOCKED** (ödeme) |
| Gerçek OpenAI, gerçek web mikrofonu | `NOT_TESTED`; ücretli çağrı yapılmadı |

## 11. Ortak kabul senaryoları

“Oto” = otomatik/sahte sağlayıcı; “Kullanıcı” = gerçek kullanıcı.

| # | Senaryo | Masaüstü | Web |
|---|---|---|---|
| 1 | Uygulama açılışı | Oto (paketli) | Oto (tarayıcı) |
| 2 | Çalışma ortamı/model hazır | Oto | Oto |
| 3 | Oturum başlatma | Oto + Kullanıcı | Oto |
| 4 | Gerçek sesli konuşma | Kullanıcı (araç kontrolü) | **bekliyor** |
| 5 | Türkçe transkript | GPT-Live günlük kanıtı; görsel onay bekliyor | **bekliyor** |
| 6 | Araç kontrolü | Oto + Kullanıcı | Oto |
| 7 | Birden fazla araç komutu | Oto | Oto |
| 8 | Desteklenmeyen komut | Oto | tarayıcıda bir kez görülmedi; ortak kod yolu |
| 9 | Görev ve onay | Oto | Oto |
| 10 | Bağlantı kesilmesi | Oto | Oto (yalıtım/temizlik testi) |
| 11 | Oturum sonlandırma | Oto | Oto |
| 12 | API hata durumları | Oto (sahte sunucu) | **web'de ayrıca denenmedi** |
| 13 | Kaynak temizliği | Oto | Oto |
| 14 | Kullanıcı yalıtımı | — | Oto |
| 15 | Güvenlik regresyonları | Oto | Oto |

### Kısa kullanıcı kabul testi (ücretli; yalnız siz başlatırsanız)

**Masaüstü (~2 dk):** rc.1'i açın → `gpt-live-1`, 60 sn → “Sürücü kapısını aç” → “İki kapıyı aç, farları yak, önden göster” → “Bagajı aç” (desteklenmiyor demeli) → “Yapılacaklara lastik kontrolü ekle” (onay kartı) → Oturumu bitir.

**Web (Docker çalışınca veya Docker'sız yerel):** `.env`'e anahtar ve `RELAY_WEB_ALLOW_LIVE=1` koyun → giriş → mikrofon iznini siz verin → aynı cümleler → ikinci tarayıcıda ikinci kullanıcıyla görevlerin görünmediğini kontrol edin.

## 12. Açık kalan sorunlar

1. GitHub ödeme/harcama limiti: CI, Security, Release çalışmıyor; hiçbir PR birleştirilemez.
2. Docker Desktop açılışta `...\Docker\run\dockerInference` dosyasını silemeyip çöküyor (30 Kasım'da da). Makine 15 Kasım'dan beri yeniden başlatılmamış: **önce Windows'u yeniden başlatın.**
3. Temiz Windows'ta kurulum testi.
4. Web'de gerçek mikrofon ve gerçek OpenAI testi.
5. Araç modeli lisansı; SER model dağıtım izni.
6. Duygu/uyarlama gerçek testi (yalnız politikaya uygun ortamda).
7. gateway #84 birleşmesi ve yayımlanmış sürüme geçiş.
8. Kod imzalama sertifikası.

---

# WP-06-R1 — Public depo, otomatik doğrulama (2026-11-30)

Yukarıdaki bölümler R1 öncesini anlatır; çelişen yerde bu bölüm geçerlidir.

## R1.1 Public geçiş denetimi: **BLOCKED** (onay ve kararlar bekliyor)

| Denetim | Sonuç |
|---|---|
| gitleaks 8.28.0 (resmî sürüm, SHA-256 doğrulandı), ayna klon, tüm dallar ve 59 PR referansı | **sızıntı yok** |
| Hiç commit edilmiş hassas dosya türü (model, 3D, ses, anahtar, veritabanı, arşiv, ofis) | yok (yalnız `.env.example` dosyaları) |
| Ekran görüntüleri (geçmiş dahil) | araç modeli yok, yalnız çizim; kişisel veri görülmedi |
| Issue, PR gövdeleri ve yorumlar | anahtar, yerel yol, e-posta, Renault yok |
| Actions: son 40 başarılı koşunun logları | anahtar, e-posta, yerel yol, Renault yok; artifact 0; secret ve değişken 0; 49 cache girişi |
| Depo bağımlılıkları | gateway public, agent PyPI, tokens npm: özel bağımlılık yok |
| Lisans dosyası | **yok** (`pyproject`: “Proprietary - all rights reserved”) |

Sır sızıntısı yok; engel olan, **yayımlama yetkisi ve içerik kararlarıdır**:

1. **Yayımlama yetkisi:** kodun şirkete/size ait olup olmadığını ben doğrulayamam. Siz (ve gerekiyorsa şirket) teyit etmelisiniz.
2. **Renault:** 18 dosyada ve geçmişte (12 commit) Renault'a sunum hedefi, demo senaryoları ve riskleri yazılı. Bu bir iş ilişkisini açığa vurur. Gizliyse yalnız dosyaları düzeltmek yetmez (geçmişte kalır).
3. **Üçüncü kişi:** duygu modelini hazırlayanın adı (Sanberk Doruk Çankaya), paketinin şartları, dosya adı/hash listesi ve ona bağlı entegrasyon kodu görünür olur. Model dosyaları depoda yoktur; yine de izni alınmalı.
4. **Kişisel veri:** 135 commit'te e-postanız ve adınız görünür; birkaç belgede yerel kullanıcı yolu (`C:\Users\...`) var.
5. **Lisans seçimi:** lisanssız public depo “tüm hakları saklı” demektir; bunu mu istediğiniz, yoksa açık lisans mı belirlenmeli.

**Public yapılırsa görünecekler:** tüm dallar ve commit geçmişi (yazar adı/e-posta), 59 PR'ın referansları, açık ve kapalı PR/issue metinleri, Actions geçmişi ve logları, belgeler ve raporlar.

**Seçenekler:** (a) yukarıdakileri onaylayıp depoyu olduğu gibi public yapmak; (b) geçmişsiz, temizlenmiş yeni bir public depo açmak (history rewrite gerektirmez; PR zinciri taşınmaz); (c) private kalıp GitHub faturalandırmasını düzeltmek. History rewrite, force push veya silme yapılmadı. Görünürlük değiştirilmedi.

**CI engeli:** private depoda işler “recent account payments have failed or your spending limit needs to be increased” ile başlamıyor. Aynı hesabın public gateway deposunda CI çalışıyor; yani public geçiş (veya ödeme düzeltmesi) engeli kaldırır. Faturalandırma ayrıntısını okuyacak yetki (`user` kapsamı) yok; istemedim.

## R1.2 Workflow sertleştirmesi (GitHub'da çalışmadı: `NOT_VERIFIED`)

Yalnız `ubuntu-latest` / `windows-latest`; secret kullanan workflow ve `pull_request_target` yok; izinler `contents: read`; release yalnız bu depoda etiketle ve taslak olarak; gitleaks indirmesi SHA-256 ile doğrulanıyor; yeni **web** işi imajları derleyip `stack_test.py` koşar; installer duman testi Python'u PATH'ten çıkarır; artifact saklama 3 gün. Ücretli test hiçbir workflow'da yok.

## R1.3 Docker: çözüldü, yerelde doğrulandı (gerçek konteyner, sahte sağlayıcı)

**Neden:** 17 Kasım'dan kalma bayat `%LOCALAPPDATA%\Docker\run\dockerInference` soket dosyası. `run` klasörü **silinmeden** `run.stale-20261130` olarak yeniden adlandırıldı; Docker Desktop açıldı. Mevcut imaj ve volume'lerinize dokunulmadı.

- `stack_test.py`: **18/18** — HTTPS, nonce'lu CSP, sağlık, yanlış kod, yabancı Origin, WSS, ücretli mod kapalı, mikrofon karesi akışı, çoklu araç komutu, görev onayı, kullanıcı yalıtımı, yanıt sesi, oturum kapatma, kaynak temizliği, **konteyner yeniden başlatmada veri korunması**, eski belirteçlerin geçersizliği.
- Kaynak (`docker stats`): boşta `relay` 37 MB / %0, `proxy` 13 MB; 1 kullanıcı ses akışında %1–11 CPU, 4 kullanıcıda ≈%3, bellek ≈38 MB.
- İmaj: `relay` **214 MB** (duygu kütüphaneleri çıkarıldı; ilk hali 399 MB), `caddy` 83 MB. İmajda model, anahtar, numpy yok; kullanıcı `uid 10001`; konteynerden OpenAI'ye TLS erişimi var.
- Sınır: `HEAD` istekleri 502 döner (arka uç yalnız `GET` anlar); izleme araçlarını `GET /healthz`'e ayarlayın.

## R1.4 Tarayıcıda sentetik konuşma testi (sahte sağlayıcı)

`voice_acceptance.py`: başsız Edge, `getUserMedia` yerine Windows “Microsoft Tolga” sesiyle üretilmiş Türkçe cümleler, konteynerdeki web, yerel araç modeli bağlı. **20/20 geçti, 1 uygulanamaz.** Altı oturumluk ücretli planın ücretsiz provası da 6/6 geçti. Konuşma sesi sunucuya ulaştı; 3D modelde sürücü kapısı, yolcu kapısı %50, çoklu komut, farlar, desteklenmeyen parça, görev onayı doğrulandı. Sahte sağlayıcı duyamadığı için cümleler ayrıca yazıldı: **bu, konuşma tanımanın testi değildir** ve fiziksel mikrofon testi değildir.

## R1.5 Ücretli gerçek sağlayıcı testi: hazır, **onay bekliyor** (`NOT_VERIFIED`)

Komut: `run_paid_acceptance.py --approved-budget-usd <tutar>`. Aynı hat gerçek sağlayıcıyla; cümleler yazılmaz, yalnız ses gider. Sabit 6 oturum (GPT-Live-1 ×3, GPT-Live-1.1 ×1, GPT-Realtime ×2), her biri en çok 120 sn, tekrar yok; sunucu günlük sınırı 6; harcama sağlayıcının bildirdiği kullanımdan hesaplanır.

| Kalem | Hesap |
|---|---|
| GPT-Live (4 oturum) | 0,05 USD/dk × en çok 8 dk = en çok 0,40 USD, arka plan modeli (`gpt-6-luna`) < 0,02 USD |
| GPT-Realtime (2 oturum) | dakika başı token oranı belgelenmediği için **hesaplanamıyor**; oturum başına 0,60 USD ayrıldı |
| **Önerilen üst sınır** | **2,00 USD** (beklenen daha düşük; ölçülmedi) |

Fiyatlar: OpenAI fiyat sayfası, 2026-11-30. Anahtar `OPENAI_API_KEY`'den veya Relay'in Windows kasa kaydından okunur; yazdırılmaz, dosyaya veya komut satırına konmaz; konteynerler iş bitince kaldırılır. Koşu sürerken anahtar yerel konteyner ortamında bulunur.

## R1.6 Duygu politikası: açık kapatıldı

Önceki sürümdeki `RELAY_EMOTION_ALLOWED` değişkeni **kaldırıldı**. Dağıtılan derlemede duygu çıkarımı hiçbir yolla açılamaz (Rust testi); yalnız `emotion-lab` özellikli ve üretim dışı kimlikli laboratuvar derlemesi açabilir. Web Compose'dan duygu servisi ve imajı çıkarıldı. SER testleri yerelde modelin kendi örnekleri ve sentetik veriyle: model yükleme, VAD, çıkarım, skor, sessizlik, düşük güven, oturum yalıtımı ve model yokken fallback testlerinde 101 testin 100'ü geçti; kalan bir zamanlama testi yük altında takıldı, boşta 3/3 geçti. Türkçe doğruluk `NOT_MEASURED`.

## R1.7 Lisanslı araç modeli araştırması

| Aday | Lisans | Uygunluk |
|---|---|---|
| Khronos **CarConcept** (glTF-Sample-Assets) | CC BY 4.0 (© 2024 Darmstadt Graphics Group, Eric Chadwick); **Khronos logoları lisans dışı** | Kapılar ayrı ve menteşeli; far malzemesi var; ön kapak ve ayrı farlar doğrulanmadı; ≈10 MB |
| Khronos ToyCar | CC0 (özet; doğrulanmadı) | açılan kapısı belirtilmiyor |

CarConcept en güçlü aday. Kullanmak için: indirme (onayınız gerekir), logoların kaldırılması, `vehicle.json` eşlemesi, atıf ve testler. **Yapılmadı**; mevcut çizim fallback'i duruyor, dağıtılan paketlerde araç hareketi yoktur.

## R1.8 Gateway bağımlılığı

Yayımlanmış gateway sürümü (0.1.0b2) gereken kanalları içermiyor. Relay `52d8f5de` commit'ine pinli kalıyor. Sürüme bağlamak için #84'ün birleşmesi ve gateway'den yeni bir ön sürüm (ör. `v0.1.0b3`) yayımlanması gerekir; ikisi de onayınızı ister.

## R1.9 Karar

**BLOCKED** — public geçiş, GitHub CI/release ve gerçek sağlayıcı testi onay/karar bekliyor. Docker engeli kalktı. Masaüstü: PARTIAL_COMPLETE. Web: yerelde konteynerde doğrulandı (sahte sağlayıcı); gerçek sağlayıcı ve fiziksel mikrofon doğrulanmadan `WEB_RELEASE_READY` değil.

## R1.8b Son yerel test koşusu

| Takım | Sonuç | Tür |
|---|---|---|
| Rust (gerçek sidecar dahil), clippy (normal ve `emotion-lab`) | 30 geçti, temiz | gerçek süreç |
| Arayüz: masaüstü / araç / ui / web | 169 / 33 / 13 / 4 geçti | mock |
| Python | 348 geçti, 12 atlandı, 1 zamanlama testi yük altında kaldı (boşta 3/3) | mock + gerçek süreç |
| Paketli: kapalı politika; duygu (lab); ses hattı; gezinti; sesli araç 51/51; araç 32/32; kabul 49/49; kontrol 57/57; görsel tarama | geçti (sesli araç ve görsel tarama ilk koşuda birer kez kaldı, tekrar koşuda geçti) | gerçek uygulama, sahte sağlayıcı, sentetik ses |
| Konteyner `stack_test.py` | 18/18 | gerçek konteyner, sahte sağlayıcı |
| Tarayıcıda sentetik konuşma | 20/20; plan provası 6/6 | sentetik ses, sahte sağlayıcı |
| gitleaks (tüm geçmiş) | sızıntı yok | gerçek |

İlk koşuda masaüstü ve web demo testlerinden birer tanesi 5 sn sınırında zaman aşımına uğradı; o sırada makinede bu işten bağımsız ağır süreçler çalışıyordu. Daha uzun sınırla hepsi geçti. **Dağıtılabilir installer R1 politikasıyla yeniden derlendi:** `dist-release\Relay_0.1.0-rc.1_x64-setup.exe`, 33.682.505 B, SHA-256 `3ad860b56468afcb6231f4288111ee3bd5c17f640d0c18c4336b6efe47ff8bd6`; içerik denetimi 131 dosya, geçti; ikili içinde `RELAY_EMOTION_ALLOWED` yok. Bu yeni dosyayla kurulum testi tekrarlanmadı (kurulum mantığı değişmedi). §3'teki eski özet geçersizdir. `installers-internal\` içindeki eski paketler eski anahtarı içerir ve **kullanılmamalıdır** (silmedim).

## R1.10 Sizden gerekenler (tek seferde)

1. **Public geçiş:** seçenek (a), (b) veya (c). (a)/(b) için yayımlama yetkisi, Renault ifadeleri, model hazırlayanın izni, e-posta görünürlüğü ve lisans cevabı.
2. **Ücretli test bütçesi:** en çok 2,00 USD onayı.
3. **CarConcept indirme:** KhronosGroup/glTF-Sample-Assets, ≈10 MB.
4. **Birleştirme ve release onayı** (kontroller geçtikten sonra, topluca): gateway #84 + gateway ön sürümü; relay #33 → #34 → #35 → #36 → #37 → #40 → #41 sırayla; ardından `v0.1.0-rc.1` taslak prerelease.
5. **Elle kalan:** fiziksel mikrofon/hoparlörle bir kısa görüşme (isteğe bağlı: temiz bir Windows'ta installer).

---

# Proje kapanışı (2026-11-30)

Geliştirme sona erdi; Relay 0.1.0-rc.1 donduruldu. Kapanışta yeni test, derleme, ücretli çağrı, merge, release veya görünürlük değişikliği yapılmadı. Yalnız belgeler güncellendi; mevcut paket özetleri ve GitHub durumu okundu.

## Tamamlanan

Sesli ve yazılı oturum (GPT-Live, GPT-Realtime), transkript, onaylı görevler, 3D araç benzetimi (sesli ve elle), Windows installer, çok kullanıcılı web sürümü ve Docker Compose, duygu analizi (dağıtımda kapalı). Gerçek mikrofonla sesli araç kontrolü ve görsel tasarım kullanıcı tarafından doğrulandı.

## Doğrulanmadan kapanan noktalar

Gerçek sağlayıcıyla otomatik test; web'de gerçek OpenAI oturumu ve fiziksel mikrofon; gerçek mikrofonla duygu analizi; temiz Windows kurulumu; güncel installer dosyasının kurulum testi; GitHub CI, Security ve Release.

## Paketler

Güncel: `dist-release\Relay_0.1.0-rc.1_x64-setup.exe`, 33.682.505 B, SHA-256 `3ad860b56468afcb6231f4288111ee3bd5c17f640d0c18c4336b6efe47ff8bd6` (kapanışta dosyadan yeniden hesaplandı, eşleşiyor). Araç modeli içermez. `installers-internal\` altındaki dört paket eskidir ve kullanılmamalıdır; silinmedi.

## PR zinciri ve birleştirme sırası

1. kaiwen-gateway #84: taslak, çakışmasız, kendi CI'ı geçti. Relay `52d8f5de` commit'ine pinli; commit'in erişilebilir kalması için merge commit ile birleştirin veya branch'i silmeyin.
2. relay #33 → #34 → #35 → #36 → #37 → #40 → #41: hepsi taslak ve çakışmasız; relay kontrolleri başlayamadığı için başarısız görünür. Her birleştirmeden sonra sıradaki PR'ın tabanı `main` yapılır; merge commit önerilir.

Dependabot PR'ları zincirin parçası değildir ve incelenmedi.

## Public / private etkisi

| | Private kalırsa | Public olursa |
|---|---|---|
| CI / Security / Release | GitHub ödeme veya harcama limiti düzeltilmeden çalışmaz | standart runner'larda ücretsiz çalışması beklenir (denenmedi) |
| Görünen | yalnız yetkili kişiler görür | tüm geçmiş, e-posta, Renault ifadeleri, model hazırlayanın adı, PR metinleri, loglar |
| Ön koşul | ödeme düzeltmesi | yayımlama yetkisi, içerik ve lisans kararları (R1.1) |

## GitHub release için kalanlar

CI engelinin kaldırılması → PR #41 kontrollerinin geçmesi → yukarıdaki sırayla birleştirme → `main` üzerinde `v0.1.0-rc.1` etiketi (release workflow'u taslak prerelease üretir) → taslağın incelenip yayımlanması. Gateway'in yayımlanmış bir sürümüne geçilmezse kaynak commit pini sürer. Her adım ayrı onay ister.
