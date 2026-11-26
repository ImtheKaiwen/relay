# WP-05A — Tasarım sistemi ve bileşen eşlemesi

**Tarih:** 2026-11-26 · Hiçbir bağımlılık kurulmadı. Etiketler: VERIFIED / PROPOSED / BLOCKED / NOT_TESTED.

## 1. shadcn/ui araştırması

**VERIFIED**

- shadcn MCP erişilebilir: `list_components` (46 bileşen) ve `get_component` çalıştı. **Çalışmayanlar:** `list_blocks` ("Unexpected response from GitHub API"), `get_component_metadata` (denenen `sonner`, `drawer`, `command` için "not found"). MCP listesi resmi dokümandan geride: `ui.shadcn.com/docs/components` 66 başlık listeliyor (ör. Field, Empty, Spinner, Item, Kbd, Button Group, Input Group, Message).
- MCP'nin verdiği kaynak Radix tabanlı (`radix-ui` paketi, `new-york-v4`). Resmi CLI `--base base|radix|aria` seçeneği sunuyor; güncel örnekler `base` setini gösteriyor.
- Vite kurulumu: `tailwindcss` + `@tailwindcss/vite`, `@/*` alias, `shadcn init`, `shadcn add <ad>`. Tailwind 4.3.5 ve `shadcn` CLI 4.23.1 (npm, MIT). shadcn deposu MIT.
- Kaynak kodu projeye **kopyalanır**; güncelleme ve bakım bizdedir. Monorepo desteği var (`apps/*` + `packages/ui`, her birinde `components.json`).
- Tema: `:root` / `.dark` altında semantik CSS değişkenleri (`--background`, `--primary`, `--sidebar-*`, `--radius`, …), `@theme inline` ile Tailwind'e bağlanır, renk biçimi OKLCH.

**PROPOSED:** taban olarak **Radix** (`--base radix`): MCP aynı kaynağı veriyor, olgun erişilebilirlik davranışı. Base UI'a geçiş ayrı karar.

**NOT_TESTED / risk:** Radix `ScrollArea` ve `Select` ile diyalogların kaydırma kilidi (`react-style-singleton`) çalışma anında `<style>` öğesi ekliyor (kaynakta görüldü). Release CSP `style-src 'self'` bunları engeller. Çözüm seçenekleri mimari dokümanı §6'da.

### Bileşen → ekran eşlemesi (PROPOSED)

| shadcn bileşeni | Relay'de kullanım |
|---|---|
| Button, Badge, Card, Separator, Label, Input | her yer |
| Sidebar | geniş pencerede sağ panel iskeleti (Görevler / Etkinlik / Transkript) |
| Tabs | sağ panel sekmeleri; Ayarlar bölümleri |
| Sheet | dar pencerede sağ panel; ayarlar hızlı erişim |
| Drawer | yalnız web dar/mobil (vaul stil enjekte edebilir; desktop'ta Sheet) |
| Dialog | model seçimi, anahtar güncelleme |
| Alert Dialog | geri dönüşsüz işlemler (anahtarı sil). **Araç onayı için kullanılmaz** (modal olmayan kart kalır) |
| Popover, Dropdown Menu, Tooltip | kamera presetleri, araç kontrolleri, cihaz hızlı seçici |
| Select, Switch, Slider, Radio Group | cihaz, tema, duygu modu, süre sınırı |
| Scroll Area | transkript ve görevler (CSP doğrulanana kadar düz `overflow`) |
| Progress, Skeleton, Spinner, Empty | 3D yükleme, boş görev/transkript |
| Sonner | geçici bilgi ("Görev kaydedildi"). Eylem gerektiren hata toast'ta **kalmaz**, kalıcı Alert olur |
| Alert | CSP, bağlantı, maliyet, araçsız oturum uyarıları |
| Command (`cmdk` 1.1.1) | Ctrl+K: ekran değiştir, kamera preset, kapı aç (WP-05F sonrası) |
| Field (resmi listede, MCP'de yok) | formlar; MCP'deki `form` react-hook-form ister, mevcut formlar küçük olduğu için gerekmez |

## 2. ElevenLabs UI araştırması

**VERIFIED** (`elevenlabs/ui` GitHub kaynağı; `ui.elevenlabs.io` sayfaları HTTP 429 verdi ve **okunamadı**): lisans **MIT** (Copyright 2025 Eleven Labs Inc.); shadcn registry üzerine kurulu; kurulum `shadcn add https://ui.elevenlabs.io/r/<ad>.json` veya `@elevenlabs/cli components add <ad>`. Sunum bileşenleri için API anahtarı gerekmiyor.

| Bileşen | Mikrofon / ses erişimi | Dış bağımlılık / ağ | Relay kararı (PROPOSED) |
|---|---|---|---|
| `orb` | yok; seviyeyi dışarıdan alır (`volumeMode="manual"`, `inputVolumeRef`, `outputVolumeRef`, `agentState`) | three, R3F, drei; **çalışırken `storage.googleapis.com` üzerinden doku indiriyor**; ikinci WebGL canvas | **Olduğu gibi kullanma.** CSP engeller, üçüncü tarafa istek gider. İstenirse doku yerelde üretilip kod uyarlanır |
| `bar-visualizer` | `getUserMedia` yok; `MediaStream` alırsa kendi `AudioContext`'ini açar | yalnız react | `mediaStream` **verilmez**; seviye ref'inden besleyen uyarlama |
| `voice-button` | yok (yalnız `state`/`onPress`) | lucide-react | **Kullanılabilir** |
| `conversation`, `message` | yok | `use-stick-to-bottom`, cva | **Kullanılabilir** (mevcut transkript verisiyle) |
| `waveform` | `Microphone*`, `Recording*` varyantları **`getUserMedia` açıyor** | react | yalnız veri alan `Waveform`/`StaticWaveform`; mikrofon varyantları **yasak** |
| `live-waveform` | **`getUserMedia` + AudioContext** | — | **Kullanma** (ikinci mikrofon) |
| `mic-selector` | cihaz listesi için **`getUserMedia` çağırıyor** | — | **Kullanma**; mevcut `AudioDevices` + shadcn Select |
| `conversation-bar` | `getUserMedia` | **`@elevenlabs/react`** (kendi ses oturumu) | **Kullanma** |
| `transcript-viewer` | yok | `@elevenlabs/elevenlabs-js` tipleri | Kullanma |
| `speech-input` | doğrudan erişim görülmedi | framer-motion | Gerekmiyor |
| `response` | yok | `streamdown` (markdown) | Gerekmiyor (transkript düz metin) |
| `shimmering-text` | yok | `motion` | İsteğe bağlı |

React sürüm şartı belirtilmemiş; WebView2 uyumu ve animasyon performansı **NOT_TESTED**. Koyu tema: orb `<html class="dark">` izliyor; Relay bugün `data-theme` kullanıyor → ikisi birlikte ayarlanmalı.

**Değişmez kurallar:** tek mikrofon (`startMicrophoneCapture`), tek ses oturumu, ElevenLabs anahtarı/SDK'sı yok, transkript hattı değişmez. WP-05C kabul testi: üretim paketinde `getUserMedia` yalnız `shared/audio` içinde; `@elevenlabs/react` bağımlılığı yok.

## 3. Orb durumları (PROPOSED; kaynak `deriveOrbState`)

| İstenen | Mevcut kaynak | Görsel | Seviye kaynağı |
|---|---|---|---|
| Idle | `idle` / `stopped` | durağan, döngü kapalı | yok |
| Listening | `listening` / `ready` | mavi, nefes + genlik | `micLevel` |
| Thinking | `processing` (`thinking`, `connecting`, …) | yavaş dönüş | yok |
| Speaking | `speaking` | dışa dalga | `outputLevel` |
| Interrupted | `session.state` `reason="interrupted"` (ayrı durum değil) | 600 ms geçiş efekti | yok |
| Error | `error` | kırmızı kontur + metin | yok |
| (ek) Onay bekliyor | `approval` | amber halka | yok |
| (ek) İzin / bağlantı yok | `permission` / `disconnected` | gri + eylem metni | yok |

GPT-Live'da konuşma sonu olayı yoktur: "speaking" bitişi oynatma kuyruğundan (playback) türetilmelidir (**NOT_TESTED**). Durum her zaman metinle de bildirilir (`aria-live`).

## 4. Tek token sistemi (PROPOSED)

İki tema sistemi kurulmaz: **kaynak shadcn semantik değişkenleri** (Relay paleti, `packages/ui` içinde). Geçiş süresince `--kw-*` adları bu değişkenlere **tek yönlü takma ad** yapılır; son ekran taşınınca `@imthekaiwen/tokens` kaldırılır (ürün kararı: `05_UI_UX_DESIGN.md` güncellenir).

### Renkler

| Rol | Açık | Koyu |
|---|---|---|
| background | `#F6F7F9` | `#0B0D11` |
| card/surface | `#FFFFFF` | `#14171E` |
| foreground | `#0E1A2E` (koyu lacivert) | `#EDF0F5` |
| muted-foreground | `#52607A` | `#A6B0C0` |
| primary (elektrik mavisi) | `#1F5EDB` / üstü `#FFFFFF` | `#5C93FF` / üstü `#06101F` |
| border (dekoratif) | `#D7DCE5` | `#2A303B` |
| ring | `#1F5EDB` | `#7FABFF` |
| destructive | `#B3261E` | `#FF8A80` |
| warning | `#8A5300` | `#F2B65A` |
| success | `#1B6E3C` | `#6FD39A` |

**VERIFIED (hesaplanan WCAG kontrastı):** metin çiftleri açıkta 5,3–17,4, koyuda 6,0–17,0 (AA ≥ 4,5). **Dekoratif border 1,35–1,38**: giriş alanı/kontrol sınırı olarak yetersiz (3:1 gerekir) → `input` için ayrı, daha koyu/açık ton seçilecek. Uygulama üzerinde doğrulama NOT_TESTED. Uygulamada OKLCH'ye çevrilir.

Glow yalnız etkin ses durumunda ve odakta; blur yalnız 3D üzerindeki tek yüzen kontrol çubuğunda.

### Tipografi, boşluk, şekil

- Yazı tipi: yerel paketlenen **Inter** (OFL; CSP `font-src 'self'`), yedek `"Segoe UI Variable", system-ui`. Türkçe glifler (İ ı ğ ş) test edilir. Sayılarda `tabular-nums`.
- Ölçek (px / satır): 12/16, 14/20 (gövde), 16/24, 20/28, 28/36, 40/44.
- Boşluk: 4 tabanlı (4, 8, 12, 16, 24, 32, 48).
- Köşe: 6 (kontrol), 10 (kart), 16 (sahne paneli), tam (ses düğmesi).
- Gölge: 2 seviye (yüzen, diyalog). Yüzey hiyerarşisi: zemin → kart → yüzen.
- İkon: `lucide-react` (ISC), 16/20 px, metinsiz düğmede `aria-label`.

### Hareket

| Tür | Süre | Eğri |
|---|---|---|
| mikro (hover, press) | 120 ms | ease-out |
| panel/sekme | 200 ms | ease-out |
| diyalog/sheet | 240 ms | cubic-bezier(0.2,0,0,1) |
| kamera geçişi | 700–900 ms | damping |
| kapı/kaput | 900 ms | damping |

CSS geçişleri yeterli; ek animasyon kütüphanesi gerekmez. `prefers-reduced-motion`: kamera ve parça hareketi anında/kısa, orb ölçeklemesi kapalı, glow sabit.

### Erişilebilirlik, DPI, yerelleştirme

- Görünür odak halkası (2 px, ring); tüm 3D eylemlerinin **DOM düğmesi** karşılığı vardır (canvas tek kontrol yolu olamaz). Canvas `aria-hidden`, araç durumu metinle duyurulur.
- Kısayollar: Ctrl+K komut paleti; Esc onayı reddeder; boşluk yalnız odaktaki düğmede.
- %100–200 DPI; en az 960×640 (desktop). Web: < 960 px'de sağ panel Sheet olur.
- `tr.ts` tipinden türeyen `en.ts` (aynı şekil, eksik anahtar derleme hatası); bileşen içi sabit metinler taşınır. Ek i18n kütüphanesi yok. Tarih/sayı `Intl`.
- Tercih göçü: `relay.preferences.v1` ve `relay.audio.v1` **korunur**; yeni alanlar (`locale`, `scene.quality`, `voiceVehicleControl`) `sanitize` varsayılanıyla eklenir.
- Splash mevcut 700 ms davranışını korur; runtime ve 3D yüklemesini beklemez.
- Hata/toast metni: ne oldu + kullanıcının yapabileceği eylem + (varsa) kod.

## 5. Ana ekran (PROPOSED)

```
┌ Relay ─ model ▾ ─ ● bağlantı ─────────────── tema · ayarlar ┐
│                                            │ Onay (varsa,   │
│            3D ARAÇ SAHNESİ                 │  en üstte)     │
│   [ön][yan][arka][iç]          [sıfırla]   │ ─ sekmeler ─   │
│   [sol kapı][sağ kapı][kaput][farlar]      │ Görevler       │
│                                            │ Etkinlik       │
├────────────────────────────────────────────┤ Transkript     │
│  (orb)  Dinliyorum…  “son cümle”           │ ─────────────  │
│  [mikrofon] [sözünü kes] [bitir] ▮▮▮▯      │ Tahmini ses    │
└────────────────────────────────────────────┴ tonu ──────────┘
```

- Onay kartı her zaman görünür ve odaklanabilir; sekme arkasında kalmaz.
- Ücretli oturum onayı sahnenin üstünde panel olarak açılır.
- 3D yüklenmezse/WebGL yoksa sahne yerine durağan görsel veya boş durum; ses, görev ve onay **tam çalışır**.

Diğer ekranlar: Splash (kelime işareti), Onboarding (3 adım: tanıtım → izinler → model), API key, Model, Ayarlar (sekmeli: Genel, Ses, Gizlilik/Duygu, Model, Hakkında), Recovery (tek birincil eylem), boş/yükleniyor durumları.

> **WP-05B güncellemesi:** Sonner release CSP altında doğrulandı ve reddedildi; bildirimler Radix Toast ile. `<style>` enjekte eden Radix parçaları nonce ile çalışıyor (K3: nonce). Ayrıntı: `WP05B_UI_FOUNDATION.md`.

> **WP-05C kararı:** görsel kimlik premium monochrome. §4'teki mavi/lacivert palet ve vurgu önerileri geçersizdir; güncel palet `WP05C_VISUAL_QUALITY.md` ve `packages/ui/src/styles/tokens.css`.
