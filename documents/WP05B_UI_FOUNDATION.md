# WP-05B — Ortak arayüz temeli

**Tarih:** 2026-11-26 · Etiketler: VERIFIED / PROPOSED / NOT_TESTED. Görsel yeniden tasarım değildir.

## 1. Yapı

```
apps/desktop     Tauri host + mevcut ekranlar
apps/web         minimal tarayıcı kabuğu (demo; runtime yok)
packages/ui      @relay/ui: bileşenler, tema, token, CSP nonce, ortak örnek ekran
packages/contracts   değişmedi (JSON şemaları)
```

**`packages/app` açılmadı** (WP-05A planından sapma): web kabuğu yalnız sunum bileşenlerine ihtiyaç duyuyor. Ekranları tüketicisi olmadan taşımak davranış riski getirir; WP-05E'de web gerçek ekranları kullanırken açılmalı. **`en.ts` ve sabit metin taşıması da yapılmadı** (bu iş paketinin kapsamında istenmedi); WP-05C'ye kaldı.

## 2. `@relay/ui`

Button, Dialog, Popover, Select, ScrollArea, Toast (Radix), `Panel/Row/Stack` (bugünkü sınıf adlarını korur), StatusIndicator, `useTheme`, `initStyleNonce`/`StyleNonceContext`, `cn`, `@relay/ui/showcase`. Kaynaklar shadcn/ui (MIT) registry'sinden (shadcn MCP `get_component`) uyarlandı. Pakette `@tauri-apps`, `getUserMedia`, `localStorage` yok (test ve lint ile korunur). Dil gerektiren etiketler prop'tur.

Bağımlılıklar: `radix-ui` 1.8.1, `class-variance-authority`, `clsx`, `tailwind-merge`, `get-nonce`, `lucide-react` 1.68.0, `tailwindcss` 4.3.5, `tw-animate-css`; uygulamalarda `@tailwindcss/vite`. `lucide-react` en son sürümü (bir günden yeni) pnpm'in yayın yaşı korumasına takıldığı için **kullanılmadı**.

## 3. Tema ve token'lar

- Tek anahtar: kök öğede `data-theme`. Tek kaynak: `packages/ui/src/styles/tokens.css`.
- Eski `--kw-*` renk adları bu token'lara tek yönlü takma addır; boşluk/ölçü token'ları `@imthekaiwen/tokens`'tan gelmeye devam eder. Mevcut ekranlar yeni paleti kullanır (renkler değişti, düzen değişmedi).
- Tailwind **preflight yüklenmez** (eski ekranlar tarayıcı varsayımlarına dayanıyor); yalnız `[data-slot]` bileşenlerine küçük sıfırlama.
- `styles.css` içindeki `button,input,select` kuralı `:where(:not([data-slot]))` oldu. Aksi halde katmansız kural Tailwind sınıflarını eziyordu. `:where` olmadan yazılan ilk hali `.btn-primary` yazı rengini bozdu; paketli ekran görüntüsünde yakalanıp düzeltildi.
- Tema tercihi anahtarı (`relay.preferences.v1`) değişmedi. Tema değişimi yalnız CSS'tir.

## 4. CSP denemesi (VERIFIED, paketli release uygulaması, WebView2)

Politika **değişmedi**: `style-src 'self'`, `script-src 'self'`; `unsafe-inline`/`unsafe-eval` eklenmedi.

Yöntem: `index.html` içine boş `<style data-csp-nonce>`; Tauri her yüklemede nonce ekliyor; `initStyleNonce()` bunu `get-nonce`'a, Radix viewport'larına `nonce` prop'u ile veriyor. Doğrulama: `scripts/windows/csp_probe.py`, `VITE_UI_LAB=1` + `--features ui-lab` ile derlenen, `app.relay.csptest` kimlikli uygulama; gerçek fare/klavye olayları.

| Kontrol | Sonuç |
|---|---|
| Yüklemeden itibaren CSP ihlali | 0 |
| Pozitif kontrol: nonce'suz `<style>` | engellendi |
| Diyalog: açma, odak içeride, Tab döngüsü, Esc, odağın geri dönmesi | geçti |
| Kaydırma kilidi (`react-style-singleton`) | nonce ile uygulandı |
| Select: klavyeyle açma, tetikleyicinin altında hizalı, seçim | geçti |
| Popover portalı ve konumu | geçti |
| ScrollArea (nonce'lu iç stil) | geçti |
| Toast | geçti (Radix) |
| Açık / koyu | geçti |
| Mevcut onboarding ve ayarlar ekranları (normal paketli build) | ihlal 0, görsel kontrol yapıldı |

**Sonner reddedildi:** stil sayfasını nonce'suz ekliyor; release CSP engelledi ve bildirim stilsiz göründü. Yerine Radix Toast.

**NOT_TESTED:** Narrator/ekran okuyucu; %200 DPI; kurulu installer üzerinden aynı deneme (installer üretilmedi).

## 4a. Probe yalıtımı (merge öncesi düzeltme)

**Kusur:** `VITE_UI_LAB` yalnız ön yüzü değiştiriyordu; host tam üretim host'uydu ve kimlik kaydı adı koda sabit (`app.relay.desktop`). Ayrı Tauri identifier hiçbir koruma sağlamıyordu: deneme uygulaması kullanıcının anahtarını okuyup yerel runtime'a aktardı (oturum başlatılmadı).

**Düzeltme (üç bağımsız engel):**
1. `ui-lab` Cargo özelliği: boş kimlik deposu (kaydetme/silme hata döner), sidecar yok, ücretli sağlayıcı yok.
2. Kasa yalnız `app.relay.desktop` kimliğinde açılır; başka her identifier boş depo alır ve ücretli sağlayıcı sunulmaz.
3. `VITE_UI_LAB=1`, `--features ui-lab` olmadan **derlenmez** (`build.rs`); bayrak yalnız süreç ortamından okunur.

Yayınlanan sürüm ayrıca `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` değişkenini siler; uzaktan hata ayıklama yalnız debug/lab/test derlemelerinde mümkündür.

**Kanıt:** Rust testleri (iki özellik kümesi); paketli lab'da `credential_status.configured=false`, runtime `stopped`, `relay-runtime` süreci yok; test identifier'lı normal build'de de `configured=false`; CI temiz makinede kurulu üretim sürümüne hata ayıklama anahtarının ulaşmadığını denetler (`installer-smoke.ps1 -CheckNoDebugPort`). Bu makinede üretim identifier'lı build, gerçek kaydı okuyacağı için **bilerek çalıştırılmadı**.

## 5. `LiveSession`

`useVoiceSession.ts` (tüm davranış: tek mikrofon, oynatma, başlat/durdur/kes, onay, orb durumu), `LiveSessionView.tsx` (yalnız görünüm), `LiveSession.tsx` (birleştirme). Mantık ve işaretleme özgün dosyadan aynen taşındı; reducer, runtime istemcisi, ses modülleri ve olay akışı değişmedi. Yeni testler: tek ses işleyicisi (yeniden çizim ve tema değişiminde), kapanışta bırakma, onayın parametre özetiyle gönderilmesi, başlat/kes/durdur.

Mevcut davranış (değişmedi): tema Ayarlar'da değiştirilir; Ayarlar'a geçince canlı ekran kaldırılır ve mikrofon bırakılır. Başlıkta tema düğmesi WP-05C'de değerlendirilmeli.

## 6. Web kabuğu

`pnpm install` → `pnpm dev:web` (yalnız `localhost:1421`). Kalıcı "DEMO: gerçek asistan değil" şeridi; anahtar alanı, runtime, sağlayıcı ve host taklidi yok.

## 7. ElevenLabs hazırlığı (WP-05C için; kurulmadı)

Kaynaklar yeniden denetlendi (`elevenlabs/ui` @ `1909af6b52`, MIT).

| Parça | Besleme planı |
|---|---|
| `voice-button` | `state` ← oturum/mikrofon durumu; `onPress` ← `toggleMic`. Kendi erişimi yok |
| `conversation` + `message` | mevcut `state.transcript`; yeni transkript hattı yok (`use-stick-to-bottom` bağımlılığı) |
| `waveform` → yalnız `Waveform`/`StaticWaveform` | `data: number[]` ← `micLevel`/`outputLevel` ref'lerinden 10–20 Hz'de örneklenen küçük halka tampon. `Microphone*`, `Recording*`, `live-waveform` **yasak** (ikinci `getUserMedia`) |
| `orb` | doğrudan alınmaz: çalışırken `storage.googleapis.com` dokusu indiriyor. Alınacaksa doku yerelde üretilip `useTexture` kaynağı değiştirilir, `volumeMode="manual"` + `inputVolumeRef`/`outputVolumeRef`; ikinci WebGL canvas maliyeti 3D sahneyle birlikte ölçülmeli. Aksi halde kendi CSS/canvas orb'umuz |

`@elevenlabs/react`, `@elevenlabs/elevenlabs-js`, anahtar ve konuşma SDK'sı **eklenmeyecek**.

## 8. Kullanıcı kabul testleri (otomatik doğrulanmadı)

Yeni internal installer kurulduktan sonra:

1. Uygulama açılır; açık, koyu ve sistem teması çalışır; ekranlarda okunmayan metin/düğme yok.
2. `gpt-realtime` oturumu: mikrofon, ses yanıtı, transkript, sözünü kes, bitir.
3. "Su içmeyi yapılacaklarıma ekle" → onay kartı → Onayla → Görevler'de satır.
4. Aynısı `gpt-live-1.1` ile.
5. Duygu: yalnız göster → tahmin görünür; kapatınca kaybolur.
6. Ayarlar → ses cihazları ve model seçimi açılır; uygulamayı kapatıp açınca tercihler korunur.
