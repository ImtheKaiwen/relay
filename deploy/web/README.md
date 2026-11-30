# Relay web — çalıştırma ve dağıtım

Aynı Relay arayüzü tarayıcıda; arka uçta her kullanıcıya ayrı oturum, görev listesi, onaylar ve araç durumu. OpenAI anahtarı yalnız sunucudadır.

> **Durum:** arka uç ve tarayıcı arayüzü Windows'ta Docker'sız doğrulandı (sahte sağlayıcıyla). **Docker imajları ve Compose henüz derlenip çalıştırılmadı.** Gerçek OpenAI oturumu ve gerçek tarayıcı mikrofonu denenmedi. İnternete açmadan önce bkz. [CURRENT_STATE](../../documents/CURRENT_STATE.md).

## Servisler

| Servis | Görev |
|---|---|
| `proxy` (Caddy) | TLS, HTTPS/WSS; tek dışa açık port |
| `relay` | arayüz + giriş + oturumlar + Gateway/Agent |
| `emotion` (isteğe bağlı profil) | duygu çıkarım servisi; web uygulaması **kullanmaz** (politika) |

## Yerel çalıştırma (Docker)

```powershell
Copy-Item deploy/web/.env.example deploy/web/.env   # RELAY_WEB_USERS zorunlu
docker compose -f deploy/web/compose.yaml up -d --build
```

Adres: https://localhost:8443 (Caddy'nin yerel sertifikası; tarayıcı uyarır). Loglar: `docker compose -f deploy/web/compose.yaml logs relay`. Durdurma: `... down` (veriler `relay-data` volume'ünde kalır).

## Yerel çalıştırma (Docker'sız, geliştirme)

```powershell
pnpm --filter @relay/desktop build:web-app
cd services/relay-runtime
$env:RELAY_WEB_USERS="demo:<16+ karakterlik kod>"
$env:RELAY_WEB_PUBLIC_ORIGIN="http://localhost:8080"
$env:RELAY_WEB_STATIC_DIR="../../apps/desktop/dist-web"
$env:RELAY_WEB_ALLOW_TEST_PROVIDER="1"
uv run python -m relay_runtime.web.server
```

`http://` yalnız localhost için kabul edilir.

## Ayarlar (`.env`)

| Değişken | Varsayılan | Anlamı |
|---|---|---|
| `RELAY_WEB_USERS` | zorunlu | `ad:kod` çiftleri; kod ≥16 karakter, rastgele |
| `RELAY_WEB_PUBLIC_ORIGIN` | `https://localhost:8443` | açılan adresle birebir aynı |
| `RELAY_WEB_ALLOW_LIVE` + `OPENAI_API_KEY` | `0` / boş | ücretli oturumlar; ikisi de gerekir |
| `RELAY_WEB_LIVE_PER_USER_PER_DAY` / `_PER_DAY` | 5 / 20 | günlük ücretli oturum sınırı (kullanıcı ≤10) |
| `RELAY_WEB_MAX_CONNECTIONS` | 4 | aynı anda bağlı kullanıcı |
| `RELAY_WEB_ALLOW_TEST_PROVIDER` | `0` | ücretsiz sahte sağlayıcı |
| `RELAY_VEHICLE_DIR` | `./vehicle` (boş) | **lisanslı** araç modeli klasörü |

Her ücretli oturum ayrıca arayüzde süre (≤120 sn) ve maliyet onayı ister.

## VPS'e kurulum (henüz yapılmadı; kılavuz)

1. 64 bit Linux VPS, Docker Engine + Compose eklentisi; alan adının A/AAAA kaydı VPS'e.
2. Depoyu VPS'e alın (özel depo: salt okunur deploy anahtarı). `deploy/web/.env`:
   `RELAY_SITE=relay.ornek.com`, `RELAY_TLS=<e-posta>`, `RELAY_BIND=0.0.0.0`, `RELAY_HTTPS_PORT=443`,
   `RELAY_WEB_PUBLIC_ORIGIN=https://relay.ornek.com`, güçlü erişim kodları. `chmod 600 deploy/web/.env`.
3. Güvenlik duvarında yalnız 443 (ve SSH) açık; sertifika için gerekirse 80.
4. `docker compose -f deploy/web/compose.yaml up -d --build`, sonra `https://relay.ornek.com/healthz`.
5. OpenAI projesinde harcama sınırı tanımlayın; Relay'in sınırları fatura garantisi değildir.
6. Güncelleme: yeni etiketi alın, aynı komutu çalıştırın. Yedek: `relay-data` volume'ü (görevler ve günlük sayaç).

## Kaynak ihtiyacı

Ölçüm (Windows, i5-12450H, **Docker dışında**, sahte sağlayıcı, kullanıcı başına 50 kare/sn ses, 20 sn):

| Durum | CPU (çekirdek) | RSS | Araç gidiş-dönüşü p50 / maks |
|---|---|---|---|
| boşta | ≈0 | 52 MB | — |
| 1 kullanıcı | 0,01 | 53 MB | 7 / 16 ms |
| 4 kullanıcı | 0,03 | 54 MB | 25 / 30 ms |
| 8 kullanıcı | 0,05 | 56 MB | 59 / 1128 ms (bir kez ≈1,1 sn sıçrama; nedeni ayrıştırılmadı) |

Gerçek OpenAI oturumunun CPU/bellek yükü ve Docker içindeki değerler **ölçülmedi**; sahte sağlayıcı ağ ve ses kodlama yükünü temsil etmez. Duygu servisi (kullanılırsa) ayrıca konuşan oturum başına ≈0,3 çekirdek, ≈250 MB ister (WP-05D.5 ölçümü). Web arayüzü 1,5 MB (≈0,56 MB sıkıştırılmış). Docker imaj boyutları **ölçülmedi**.

**Öneri (tahmin, ölçüm değil):** en az 1 vCPU / 1 GB RAM (≤4 kullanıcı); demo için 2 vCPU / 4 GB (imaj derlemesine de yer kalır). Satın almadan önce hedefte `docker stats` ile ölçün.

## Maliyet ölçümü

Ses oturumu ve (GPT-Live'da) arka plan modeli ayrı ücretlendirilir. Her oturumun sonunda kullanıcının `diagnostics.log` dosyasındaki (`/data/users/<ad>/`) `session.summary` satırı `usage_seconds`, `input_tokens`, `cached_tokens`, `output_tokens` ve `backend_responses_total` verir; güncel fiyatlarla çarpın ve OpenAI kullanım sayfasıyla doğrulayın. Kesin tutar OpenAI faturasıdır.

## Araç modeli ve duygu

İmajlarda model yoktur. Araç modeli bağlanmazsa uygulama çizim gösterir ve araç komutları uygulanmaz. Duygu çıkarımı web uygulamasında sunulmaz.
