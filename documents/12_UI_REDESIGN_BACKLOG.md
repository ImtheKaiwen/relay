# 12 — UI yeniden tasarım backlog'u (sonraki iş paketi; WP-03'te uygulanmadı)

**Relay / 2026-11-24.** Kullanıcı geri bildirimi: mevcut tasarım beğenilmiyor. WP-03 önceliği teknik doğruluk, güvenilirlik, gerçek duygu entegrasyonu, performans ve Windows dağıtımıdır; bu belge yalnız bir sonraki paketin kapsamını kaydeder. Yeni tasarım sistemi, animasyon paketi veya büyük ekran refactor'ı **yapılmadı**.

## 1. Bilinen mevcut sorunlar (kayıt)

| # | Sorun | Etki | Not |
|---|---|---|---|
| U1 | Görsel dil sade ama kimliksiz; hiyerarşi ve boşluk tutarsız | Algı: "bitmemiş demo" | Tasarım token'ları (`@imthekaiwen/tokens`) tam kullanılmıyor |
| U2 | Canlı oturum ekranı çok kart içeriyor (maliyet, onay, duygu, transkript yan yana) | Odak dağınık | Orb/durum tek odak olmalı |
| U3 | Ses seviyesi ve konuşma durumu için görsel geri bildirim zayıf | Kullanıcı sistemin dinlediğinden emin olamıyor | Mikrofon seviye çubuğu var, orb yok |
| U4 | Duygu göstergesi ayrı bir kart; sesle görsel bağı yok | Duygu "eklenti" gibi duruyor | Orb ile bütünleşmeli |
| U5 | Onboarding çok adımlı ve metin ağırlıklı | İlk açılışta yük | Açık/beyaz tema ağırlıklı, kısa |
| U6 | Koyu tema yalnız token seviyesinde; bileşen bazlı kontrast doğrulanmadı | Erişilebilirlik riski | Kontrast denetimi gerekli |
| U7 | Tipografi sistem fontuna bağlı, ölçek tanımsız | Profesyonel görünüm eksik | |
| U8 | Mikro etkileşim yok (durum geçişleri anlık) | Akıcılık eksik | |
| U9 | Klavye/ekran okuyucu akışı yalnız temel düzeyde test edildi | Erişilebilirlik | |
| U10 | ~~Mikrofon/hoparlör seçici yok~~ **WP-04'te işlevsel olarak eklendi** (Ayarlar > Ses cihazları: seçim, izin durumu, 5 sn seviye testi, çıkış desteği yoksa açık uyarı) | Görsel tasarımı sade/işlevsel; yeniden tasarım kapsamında | Gerçek cihazla uçtan uca doğrulama `NOT_TESTED` |
| U11 | Cihaz bölümü Ayarlar sayfasında; canlı oturum ekranından doğrudan erişim yok | Test akışında ekran değiştirmek gerekiyor | Tasarım paketinde orb yanına hızlı cihaz seçici |

## 2. Hedef

- Apple seviyesinde sade ve akıcı masaüstü deneyimi; gereksiz görsel kalabalık yok.
- Beyaz/açık tema ağırlıklı onboarding; koyu tema tam desteği.
- Gelişmiş canlı **voice orb**: ses seviyesine duyarlı animasyon (dinliyor / konuşuyor / düşünüyor / kesildi durumları).
- Duygu göstergesinin orb ile bütünleşmesi (renk/ton ipucu, kesin teşhis dili yok; "Tahmini ses tonu" ilkesi korunur, kalibre edilmemiş skor yüzde olarak gösterilmez).
- Profesyonel tipografi, ölçek ve boşluk sistemi.
- Mikro animasyonlar (durum geçişleri, onay kartı).
- Erişilebilirlik: kontrast, odak sırası, ekran okuyucu etiketleri, `prefers-reduced-motion`.
- Düşük CPU/GPU tüketimi: orb animasyonu `requestAnimationFrame` + `transform/opacity`, boşta durma; ses frame'i başına React render yok (mevcut kural).

## 3. Kısıtlar (değişmez)

- Marka adı "Relay"; Renault logosu/verisi yazılı izin olmadan eklenmez.
- Tasarım duygu/onay/maliyet güvenlik davranışlarını gizleyemez: ücretli test uyarısı, tek kullanımlık onay kartı ve "model tahmini" notu her zaman görünür kalır.
- UI hiçbir zaman API anahtarını görmez; anahtar yalnız Windows Kimlik Bilgisi Yöneticisi'nde.

## 4. Önerilen sıra

1. Token/tipografi/spacing temeli ve açık-koyu tema denetimi.
2. Ana canlı ekran: orb + tek odak + ikincil paneller (transkript, onay).
3. Duygu ve orb entegrasyonu (gerçek model sonucu ile).
4. Onboarding sadeleştirme.
5. Erişilebilirlik ve performans (CPU/GPU) doğrulaması; gerçek kullanıcı testi.
