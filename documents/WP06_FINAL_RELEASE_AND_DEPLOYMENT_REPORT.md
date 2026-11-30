# WP-06 — Final release ve web dağıtımı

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
