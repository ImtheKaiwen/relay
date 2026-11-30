# Relay

Türkçe konuşan, onay kontrollü bir sesli asistan; ekrandaki 3D araç **benzetimini** sesle veya elle kontrol eder. Windows masaüstü uygulaması ve web sürümü aynı arayüzü ve aynı arka ucu kullanır.

**Sürüm:** 0.1.0-rc.1 (release candidate; yayımlanmış kararlı sürüm yok) · **Güncel durum ve dağıtım engelleri:** [documents/CURRENT_STATE.md](documents/CURRENT_STATE.md)

**Geliştirme sona erdi (2026-11-30).** Sürüm donduruldu: yeni özellik ve test planlanmıyor; yalnız proje sahibinin açıkça onayladığı yayınlama işlemleri yapılır. Yayımlanmış release yoktur, PR zinciri birleştirilmemiştir ve doğrulanmamış noktalar vardır ([CURRENT_STATE](documents/CURRENT_STATE.md), [kapanış raporu](documents/WP06_FINAL_RELEASE_AND_DEPLOYMENT_REPORT.md#proje-kapanışı-2026-11-30)).

> Gerçek araç, CAN, OBD veya donanım bağlantısı yoktur. Renault markası ve verisi kullanılmaz.

## Hızlı başlangıç

| Ne istiyorsunuz | Belge |
|---|---|
| Uygulamayı kullanmak | [Kullanıcı kılavuzu](documents/USER_GUIDE.md) |
| Windows kurulum paketi ve dağıtım | [06 — Dağıtım](documents/06_RUNTIME_AND_DISTRIBUTION.md) |
| Web sürümünü çalıştırmak / VPS'e kurmak | [deploy/web/README.md](deploy/web/README.md) |
| Geliştirmek, test etmek, sürüm çıkarmak | [Geliştirici kılavuzu](documents/DEVELOPER_GUIDE.md) |
| Bir şey çalışmıyor | [Sorun giderme](documents/TROUBLESHOOTING.md) |
| Model ve üçüncü taraf hakları | [Lisanslar](documents/LICENSES_AND_NOTICES.md) |
| Güvenlik bildirimi ve sınırlar | [SECURITY.md](SECURITY.md) |

## Mimari (özet)

```
React arayüzü ──(kimlik doğrulamalı WebSocket)── Python çalışma ortamı ── OpenAI (GPT-Live / Realtime)
  masaüstü: Tauri + Rust ana süreç, yerel sidecar        │
  web:      TLS vekili + çok kullanıcılı sunucu          └─ araç önerileri → izin/onay → görevler, araç benzetimi
```

Ayrıntı: [02 — Mimari](documents/02_SYSTEM_ARCHITECTURE.md), [04 — Güvenlik ve gizlilik](documents/04_SECURITY_AND_PRIVACY.md).

## Belge dizini

Tasarım ve sözleşmeler: [01](documents/01_PRODUCT_REQUIREMENTS.md) · [02](documents/02_SYSTEM_ARCHITECTURE.md) · [03](documents/03_PROTOCOLS_AND_CONTRACTS.md) · [04](documents/04_SECURITY_AND_PRIVACY.md) · [05](documents/05_UI_UX_DESIGN.md) · [06](documents/06_RUNTIME_AND_DISTRIBUTION.md) · [07](documents/07_TESTING_AND_PERFORMANCE.md) · [08 — yol haritası](documents/08_IMPLEMENTATION_ROADMAP.md) · [09 — duygu](documents/09_EMOTION_ENGINE.md) · [10](documents/10_INTEGRATION_CAPABILITY_MATRIX.md) · [11 — canlı test](documents/11_LIVE_TEST_GUIDE.md) · [13 — gerçek cihaz testi](documents/13_REAL_DEVICE_TEST_GUIDE.md)

Tarihsel iş paketi raporları `documents/WP05*.md`, `documents/WP06*.md` ve [CHANGES.md](CHANGES.md) içindedir; güncel durum için onları değil CURRENT_STATE'i esas alın. [AGENTS.md](AGENTS.md) kodlama ajanlarının kurallarıdır.
