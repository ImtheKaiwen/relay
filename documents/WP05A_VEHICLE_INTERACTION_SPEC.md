# WP-05A — Araç etkileşimi ve Agent araç sözleşmeleri (taslak)

**Tarih:** 2026-11-26 · Tamamı **PROPOSED**; hiçbir araç veya olay yazılmadı. Araç eylemleri yalnız uygulama içi **görsel simülasyondur**; gerçek bir araca bağlantı yoktur ve arayüz bunu söyler.

## 1. Durum modeli (saf TS, `packages/vehicle`)

```ts
type PartState = "closed" | "opening" | "open" | "closing";
interface VehicleState {
  doors: { left: PartState; right: PartState };
  hood: PartState;
  lights: { headlights: boolean; hazard: boolean };
  camera: "free" | "front" | "rear" | "left" | "right" | "interior";
  focus: "none" | "left_door" | "right_door" | "hood" | "wheels" | "lights";
  revision: number;          // her kabul edilen eylemde artar
}
```

Desteklenme (modele göre):

| Eylem | Durum |
|---|---|
| sol/sağ/iki kapı aç-kapat | destekleniyor |
| ön kaput | destekleniyor |
| farlar / dörtlü | materyal çalışmasından sonra |
| kamera presetleri, odaklan, döndür, sıfırla | destekleniyor |
| camlar, arka motor kapağı, aktif kanat, direksiyon | `REQUIRES_MODEL_WORK` — düğme gösterilmez; sesle istenirse "bu model desteklemiyor" döner |

## 2. Tek eylem yolu

Fare, klavye, komut paleti ve ses **aynı** `applyVehicleAction(state, action) → { state, changed }` fonksiyonunu kullanır.

Kurallar:
- Zaten açık kapıya "aç": `ok`, `changed:false`; asistan "zaten açık" der.
- Hareket sürerken ters komut: hedef değişir, mevcut açıdan geri döner (kuyruk yok, sıçrama yok).
- Aynı hedefe tekrar: yok sayılır.
- Sahne ve kamera yeniden yüklenmez; yalnız düğüm dönüşümleri güncellenir.
- 3D yüklenmemişse/yedek görünümdeyse durum yine güncellenir ve metin olarak gösterilir; ses sonucu "görünüm kapalı" bilgisini taşır.

## 3. Agent araçları

Adlandırma mevcut kurala uyar (`tasks.add` → sağlayıcıya `tasks_add`):

| Araç | Girdi | Yan etki |
|---|---|---|
| `vehicle.door.set` | `{ door: "left"\|"right"\|"both", open: boolean }` | yerel, geri alınabilir |
| `vehicle.hood.set` | `{ open: boolean }` | yerel, geri alınabilir |
| `vehicle.lights.set` | `{ target: "headlights"\|"hazard", on: boolean }` | yerel, geri alınabilir |
| `vehicle.camera.focus` | `{ view: "front"\|"rear"\|"left"\|"right"\|"interior"\|"reset", part?: "left_door"\|"right_door"\|"hood"\|"wheels"\|"lights" }` | yalnız görünüm |
| `vehicle.state.get` | `{}` | yok |

`vehicle.window.set` model desteklemeden **bildirilmez** (modele yapamayacağı araç verilmez).

Şemalar `extra="forbid"`, enum'lu; serbest metin, açı, süre, dosya yolu parametresi yoktur.

## 4. Olay akışı ve yetki kaynağı

Durumun sahibi **UI**'dır (fare ve demo modu runtime olmadan çalışmalı; tek reducer TS'tedir). Runtime sonucu **UI onayı olmadan başarılı saymaz**.

```
Kullanıcı "sağ kapıyı aç"
→ GPT-Realtime / GPT-Live → Gateway → ToolCallProposed
→ Kaiwen Agent (doğrulama, izin, idempotency)
→ vehicle.door.set yürütücüsü
→ olay  vehicle.command { command_id, call_id, action, expires_at }      (runtime → UI)
→ UI: applyVehicleAction → animasyon başlar
→ komut vehicle.ack { command_id, accepted, changed, state, reason? }    (UI → runtime)
→ araç sonucu → model → sesli yanıt
→ olay tool.stage (mevcut hat izi)
```

- Ack 2 sn içinde gelmezse sonuç `TOOL_FAILED`; "açtım" denmez.
- `command_id` tek kullanımlık; süresi geçmiş veya eski `revision`'a ait ack yok sayılır.
- Oturum bitti / kullanıcı sözünü kesti: bekleyen komut iptal (mevcut turn fencing kuralı).
- Kullanıcının elle yaptığı değişiklik anında geçerlidir; `vehicle.state.get` güncel durumu UI'dan alır.
- Sözleşme değişikliği: `packages/contracts` şeması, fixture, `EventType`, TS doğrulayıcı, yeni komut tipi (WP-05F).

## 5. Risk ve izin politikası

| | `tasks.add` (mevcut) | `vehicle.*` (öneri) |
|---|---|---|
| Kalıcı etki | var (SQLite) | yok |
| Onay | her çağrıda zorunlu | **gerekmez**, fakat ayrı koşullarla |
| İzin | `tasks:write` | ayrı `vehicle:control` |

Onaysız yürütmenin koşulları: yalnız bu izinli, enum parametreli, kalıcı etkisiz, uygulama içi eylemler; Ayarlar'da **"Sesle araç kontrolü"** anahtarı (kapalıysa araçlar modele hiç bildirilmez); oturum başına hız sınırı (ör. 10 sn'de 8); her eylem Etkinlik panelinde görünür. Bu muafiyet başka araca **devredilmez**; yeni kalıcı veya dış etkili araç varsayılan olarak onaylıdır. `AGENTS.md` "Onay koruması" ve `04_SECURITY_AND_PRIVACY.md` bu istisnayı yazılı olarak almalıdır (**onayınız gerekir**).

Duygu tahmini araç yetkisini etkilemez (mevcut kural).

## 6. GPT-Live etkisi (önemli)

GPT-Live'da her sesli komut bir devirdir ve en az iki arka plan yanıtı tüketir (çağrı + devam). Mevcut oturum başı **12 arka plan yanıtı** sınırı (VERIFIED) yaklaşık **6 sesli araç komutu** demektir; ayrıca her komut ek token maliyeti ve devir gecikmesi getirir. `gpt-realtime` araçları doğrudan çağırır.

Seçenekler (karar gerekli): sınırı yükseltmek (maliyet uyarısıyla), araç kontrolünü önce yalnız `gpt-realtime`'da açmak, ya da ikisi. Gecikmeler **NOT_TESTED**.

## 7. Sesli komut kabul örnekleri

| Söz | Beklenen |
|---|---|
| "Relay, sağ kapıyı aç." | `vehicle.door.set{right, true}` |
| "İki kapıyı da kapat." | `{both, false}` |
| "Kaputu açar mısın?" | `vehicle.hood.set{true}` |
| "Farları yak." | `vehicle.lights.set{headlights, true}` |
| "Arkadan göster." | `vehicle.camera.focus{rear}` |
| "Camı indir." | araç çağrılmaz; "bu modelde desteklenmiyor" |
| "Sağ kapı açık mı?" | `vehicle.state.get` |

Cümle→çağrı eşlemesi modelin işidir; anahtar kelime eşlemesi yazılmaz. Mock testler yalnız hattı kanıtlar; gerçek model davranışı kullanıcı testiyle doğrulanır.
