# Lisanslar, model hakları ve üçüncü taraf bildirimleri

## Dağıtım profilleri

| Profil | İçerik | Nereye gidebilir |
|---|---|---|
| **DISTRIBUTABLE** | Uygulama, çalışma ortamı, açık kaynak bağımlılıklar, bildirimler. Model yok. | Release artifact'i, web imajı (hakları aşağıdaki gibi doğrulanmış kod) |
| **INTERNAL** | Ek olarak SER v5 duygu modeli | Yalnız şirket içi geliştirme/test; yüklenmez, yayımlanmaz |

`scripts/release/verify_installer.py` dağıtılabilir installer'da model, kayıt, veritabanı veya ortam dosyası olmadığını denetler.

## Modeller

| Varlık | Durum | Kaynak |
|---|---|---|
| SER v5 (duygu) | Şartlar: yalnız bu projenin ölçüm/entegrasyon denemeleri; proje dışına verilmez, herkese açık yere yüklenmez. **Dağıtım hakkı yok.** Hazırlayan: Sanberk Doruk Çankaya (paket `KULLANIM.md`). | Dağıtım için yazılı izin gerekir |
| Silero VAD | MIT | SER paketiyle gelir |
| Bugatti araç modeli | **RIGHTS_UNVERIFIED** (bkz. [denetim](WP05A_BUGATTI_MODEL_AUDIT.md)) | Hiçbir pakete, imaja, release'e veya web dağıtımına girmez |

**Tam araç demosu için lisansı doğrulanmış bir araç modeli (`vehicle.glb` + `vehicle.json`) gerekir.** Model yoksa uygulama çizim gösterir ve çökmez.

## Yazılım bağımlılıkları

Tam liste ve lisans metinleri: [THIRD_PARTY_NOTICES.txt](../THIRD_PARTY_NOTICES.txt) (kurulumla birlikte gelir; yeniden üretmek için `scripts/release/third_party_notices.py`). Arayüzle gelen Inter (OFL 1.1) ve three.js (MIT) lisansları `licenses/` klasöründedir. Bazı paketlerde lisans dosyası bulunmadığı için yalnız beyan edilen lisans yazılıdır; listenin başında adlarıyla belirtilir. Bağımlılıkların içindeki GPL ifadeleri GCC çalışma zamanı istisnası ve PyInstaller başlatıcı istisnası kapsamındadır. Hukuki inceleme yapılmamıştır.

## Hizmet şartları

OpenAI hizmetleri kullanıcının/işletmenin kendi hesabı ve OpenAI şartları altında kullanılır.
