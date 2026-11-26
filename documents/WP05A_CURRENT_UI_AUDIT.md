# WP-05A — Mevcut UI denetimi

**Tarih:** 2026-11-26 · **İncelenen:** `main` @ `af2cc9d` · Yalnız inceleme; kod değişmedi.

Etiketler: **VERIFIED** (kaynakta görüldü) · **PROPOSED** (öneri) · **BLOCKED** · **NOT_TESTED**.

## 1. Yapı (VERIFIED)

- pnpm workspace yalnız `apps/*`; tek uygulama `apps/desktop`. `packages/contracts` bir TS paketi değil, JSON şema + fixture klasörü.
- React 19.3.1, Vite 8.3.8, TypeScript 6.0.3, Vitest 5.1.1. UI bağımlılığı yalnız `@imthekaiwen/tokens` 0.2.0 ve `@tauri-apps/api`.
- Tailwind, bileşen kütüphanesi, router, state kütüphanesi **yok**. Yönlendirme `App.tsx` içinde string state (`splash | onboarding | apiKey | model | live | settings`).
- Üretim kaynağı ≈ 3.700 satır (test hariç); stil tek dosya: `app/styles.css` (305 satır, `--kw-*` token'ları üzerinde).
- Host sınırı temiz: `DesktopHostClient` arayüzü, `TauriHostClient` ve tarayıcı için `MockHostClient`; bileşenler `invoke()` çağırmıyor.
- Runtime sınırı: `RuntimeClient` (loopback WebSocket, token + Origin doğrulaması), `useRuntime` + `sessionReducer`.
- Tauri penceresi 1200×800, en az 960×640. Release CSP: `script-src 'self'; style-src 'self'; font-src 'self'; connect-src 'self' ipc: ws://127.0.0.1:*; worker-src 'self'`.

## 2. Bileşen sınıflandırması

Sınıflar: **K** korunur · **R** görsel yeniden tasarım · **O** ortak web/desktop katmanına taşınır · **P** platforma özel kalır · **S** kaldırılabilir.

| Dosya | Görev | Sınıf | Not |
|---|---|---|---|
| `shared/audio/{capture,playback,frame,devices}.ts` | tek mikrofon hattı, AudioWorklet, oynatma | **K, O** | Davranış değişmez. Worklet yolu `/worklets/pcm-capture-worklet.js` web girişinde de servis edilmeli |
| `shared/api/contracts.ts`, `runtimeClient.ts` | olay/komut doğrulama, WS | **K, O** | Şema kaynağı `packages/contracts` |
| `shared/api/hostClient.ts` | host adapter | **K**; arayüz **O**, `TauriHostClient` **P** | `MockHostClient` web demo adapter'ının temeli |
| `features/voice/sessionReducer.ts` (+`deriveOrbState`) | oturum durumu | **K, O** | Orb eşlemesi buradan beslenir |
| `app/useRuntime.ts` | bağlantı/yeniden deneme | **K, O** | Mock host'ta `unavailable` üretir; demo modu için ayrı demo kaynağı gerekir |
| `features/voice/LiveSession.tsx` (360 satır) | ses, mikrofon, transkript, araç, görev, onay, duygu tek bileşende | **R** (önce bölünür), mantık **K** | En büyük teknik borç ve en riskli göç noktası |
| `features/voice/VoiceOrb.tsx` | ref tabanlı rAF orb | **R, O** | "ses frame'i başına React render yok" kuralı korunur |
| `features/audio/LevelMeter.tsx` | 10 Hz seviye çubuğu | **R, O** | Satır içi stil kullanıyor |
| `features/approvals/ApprovalCard.tsx` | tek kullanımlık onay, ESC = ret, odak Reddet'te | mantık **K**, görünüm **R, O** | Odak/ESC/iyimser olmayan sonuç davranışları kabul testidir |
| `features/tasks/TasksPanel.tsx` | görev listesi | **R, O** | |
| `features/emotion/EmotionIndicator.tsx`, `EmotionConsent.tsx` | tahmin gösterimi, izin | metin/izin kuralları **K**, görünüm **R, O** | Yüzde gösterilmez; "tahmin" dili kalır |
| `features/live/LiveTestConsent.tsx` | ücretli oturum onayı, fiyat | davranış **K**, görünüm **R, O** | Maliyet uyarıları gizlenemez |
| `features/models/ModelSelection.tsx`, `shared/state/selection.ts` | model seçimi | **R, O** | |
| `features/credentials/ApiKeySetup.tsx` | anahtar formu | **R**; kayıt yolu **P** | Web demoda anahtar alanı **gösterilmez** |
| `features/settings/Settings.tsx`, `AudioDevices.tsx` | ayarlar, cihaz | **R, O** | |
| `features/settings/EmotionModelConfig.tsx` | model durumu + geliştirici seçici | durum **R, O**; seçiciler **P** | Geliştirici bloğu desktop'a özel |
| `features/onboarding/Onboarding.tsx` | ilk kurulum | **R, O** | |
| `features/splash/Splash.tsx` (700 ms, runtime beklemez) | splash | davranış **K**, görünüm **R** | |
| `features/recovery/Recovery.tsx`, `app/ErrorBoundary.tsx` | hata ekranları | **R, O** | |
| `app/useTheme.ts`, `shared/state/preferences.ts` | tema, tercihler | **K, O** | `relay.preferences.v1`, `relay.audio.v1` korunur |
| `shared/i18n/tr.ts` | metinler | **K, O** | İngilizce yok; bazı metinler bileşen içinde sabit |
| `src-tauri/**` | host, supervisor, Credential Manager, ACL | **K, P** | WP-05'te değişmemeli |
| `features/voice` içindeki fake sağlayıcı metin girişi | test | **K** (yalnız `fake` sağlayıcıda) | Web demo için faydalı |

**S (kaldırılabilir):** bugün silinmesi gereken ölü bileşen görmedim. Göç tamamlandığında `app/styles.css` sınıfları ve `@imthekaiwen/tokens` kalkar. `LiveSession` içindeki `tasks.list` yenileme etkisi, runtime artık `tasks.snapshot` ittiği için gereksizleşti (WP-04.3); silmeden önce test edilmeli.

## 3. Teknik borçlar (VERIFIED)

1. `LiveSession.tsx` çok sorumluluklu: ses yaşam döngüsü ile görünüm aynı yerde. Yeni düzen için önce `useVoiceSession` (mantık) / sunum bileşenleri ayrımı gerekir.
2. Sabit metinler: `App.tsx` ("Canlı", "Ana gezinme"), `LiveSession.tsx` ("Konuşma metni", "Oturum kontrolleri"), `ApprovalCard.tsx` ("Başlık", "Tarih"), `Recovery.tsx` ("Kod:").
3. Ekran rotaları URL'siz; web'de geri tuşu ve derin bağlantı yok.
4. Koyu tema yalnız token düzeyinde; bileşen kontrastı ölçülmemiş (**NOT_TESTED**).
5. `VoiceOrb` oturum yokken de `requestAnimationFrame` döngüsünü sürdürüyor; 3D sahne eklenince boşta durmalı.
6. Satır içi `style={{...}}` kullanımı (20 yer).

## 4. Göç riskleri

| Risk | Etki | Önlem (PROPOSED) |
|---|---|---|
| `LiveSession` bölünürken mikrofon yaşam döngüsünün bozulması | ses kaybı, ikinci `getUserMedia` | Önce mevcut `audioPipeline` ve reducer testleri; davranış testi ekle, sonra böl |
| Tailwind preflight'ın mevcut sınıfları sıfırlaması | tüm ekranlar bozulur | Ekran ekran göç; geçişte preflight kapsamı sınırlanır |
| Release CSP `style-src 'self'` ile Radix/diyalog kaydırma kilidinin `<style>` enjekte etmesi | **yalnız paketli uygulamada** bozuk görünüm | WP-05B'nin ilk işi: paketli build'de doğrulama (bkz. mimari §6) |
| Onay kartının modal diyaloğa çevrilmesi | odak/ESC davranışı ve ses akışı sırasında engelleme | Modal olmayan panel kalır |
| `localStorage` anahtarlarının değişmesi | tema/model/duygu tercihi kaybolur | Anahtarlar korunur, yeni alanlar `sanitize` ile varsayılan alır |
| Monorepo taşıması | CI, Tauri `frontendDist`, installer yolu | Taşıma tek PR, davranışsız; CI paketi aynı PR'da yeşil olmalı |
