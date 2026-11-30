# Güncel durum

**Sürüm:** 0.1.0-rc.1 · **Tarih:** 2026-11-30 · Ayrıntılı kanıt: [WP-06 raporu](WP06_FINAL_RELEASE_AND_DEPLOYMENT_REPORT.md)

**Proje durumu: geliştirme sona erdi, sürüm donduruldu.** Yeni özellik, test veya yeniden derleme planlanmıyor. Kod `feat/wp06-release` branch'indedir (PR #41); `main`'de henüz yoktur. Aşağıdaki doğrulanmamış maddeler kapanışta açık kalmıştır.

## Çalışan özellikler

Sesli ve yazılı oturum; GPT-Live ve GPT-Realtime (kullanıcının veya sunucunun anahtarıyla, her ücretli oturum için onay ve süre sınırıyla); canlı transkript; görev ekleme/listeleme (ekleme onay ister); 3D araç benzetimi (sesli ve elle); ücretsiz test sağlayıcısı; Windows kurulum paketi; çok kullanıcılı web arka ucu; yerel duygu analizi (dağıtılan sürümlerde **kapalı ve açılamaz**).

## Gerçek kullanıcı tarafından doğrulanan

| Özellik | Kapsam |
|---|---|
| GPT-Realtime ile sesli araç kontrolü | gerçek mikrofon, masaüstü |
| GPT-Live ile sesli araç kontrolü | gerçek mikrofon, masaüstü |
| Görsel tasarım (WP-05F) | masaüstü görsel onayı |

## Yalnız otomatik testlerle doğrulanan

Docker Compose yığını (HTTPS/WSS, yalıtım, yeniden başlatma; yerel konteyner, sahte sağlayıcı); sentetik Türkçe konuşmayla tarayıcı hattı ve 3D araç hareketi (sahte sağlayıcı); görev onayı ve güvenlik kuralları; araç komutlarının tamamı (sahte sağlayıcı ve sahte OpenAI sunucularıyla); web arka ucu (giriş, yalıtım, sınırlar) ve tarayıcı arayüzü (sahte sağlayıcıyla); duygu → konuşma tarzı zinciri (sahte sunucu); installer kurulum/yükseltme/kaldırma (bu geliştirme makinesinde, ayrı test kimliğiyle).

## Doğrulanmayan

- Gerçek mikrofonla duygu analizi ve duyguya göre sesli yanıt uyarlaması.
- Web sürümünde gerçek OpenAI oturumu ve gerçek tarayıcı mikrofonu.
- Gerçek sağlayıcıyla otomatik test paketi (betik hazır; **hiç çalıştırılmadı**).
- Güncel dağıtılabilir installer dosyasının kurulum testi (test aynı sürümün önceki derlemesiyle yapıldı).
- Python/geliştirici aracı kurulu olmayan temiz Windows'ta kurulum.
- GitHub Actions (CI, Security, Release): ödeme engeli yüzünden başlamıyor.

## Teslim edilen paketler

| Paket | Boyut | SHA-256 | Durum |
|---|---|---|---|
| `dist-release\Relay_0.1.0-rc.1_x64-setup.exe` | 33.682.505 B | `3ad860b56468afcb6231f4288111ee3bd5c17f640d0c18c4336b6efe47ff8bd6` | **güncel**; araç modeli içermez, 3D yerine çizim gösterir |
| `installers-internal\` altındaki 4 exe | ≈94–95 MB | — | **eski; kullanılmamalı** (duygu modeli taşır, güncel duygu kısıtından önce derlendi) |

İki klasör de git dışındadır; dosyalar yalnız bu bilgisayardadır. Yerel araç modeli (hakları doğrulanmadı) yalnız bu bilgisayarda kullanılır; hiçbir pakete girmez.

## Bilinen sınırlamalar

Installer kod imzasızdır (SmartScreen uyarır). Web arka ucu tek sunucu süreci içindir; giriş erişim kodlarıyladır (kurumsal kimlik yok). Araç yalnız benzetimdir. Duygu modeli Türkçe için ölçülmedi.

## Dağıtım engelleri

| Engel | Etki |
|---|---|
| Araç modeli (Bugatti) hakları doğrulanmadı | Tam araç demosu için **lisanslı bir araç modeli gerekir**; dağıtılan hiçbir pakette model yoktur |
| Duygu modeli (SER v5) şartları yalnız proje içi entegrasyon/ölçüme izin verir | Dağıtılabilir pakette ve web imajında yoktur; yazılı izin gerekir |
| OpenAI kullanım politikası (yürürlük 2026-11-20): iş ve eğitim ortamlarında duygu çıkarımı yasak (tıbbi/güvenlik hariç) | Duygu analizi varsayılan kapalı; Renault gibi iş ortamlarında açılmamalı |
| GitHub ödeme/harcama limiti (private depo) | Zorunlu kontroller çalışmadan PR birleştirilemez, etiketli release üretilemez; public geçiş kararları bekliyor (WP-06-R1) |
| kaiwen-gateway PR #84 birleşmedi | Relay o commit'e pinli; kararlı sürümden önce birleştirilmeli |
