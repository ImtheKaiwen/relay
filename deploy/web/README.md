# Relay web — çalıştırma ve dağıtım

Aynı Relay arayüzü tarayıcıda; arka uçta her kullanıcıya ayrı oturum, görev listesi, onaylar ve araç durumu. OpenAI anahtarı yalnız sunucudadır.

> **Durum:** Compose yığını yerelde gerçek konteynerlerde doğrulandı (sahte sağlayıcı): `scripts/web/stack_test.py` 18/18, sentetik Türkçe konuşmayla tarayıcı testi (`scripts/web/voice_acceptance.py`). Gerçek OpenAI oturumu ve fiziksel tarayıcı mikrofonu denenmedi. İnternete açmadan önce bkz. [CURRENT_STATE](../../documents/CURRENT_STATE.md).

> Geliştirme kapandı (2026-11-30). Web kodu henüz `main`'de değil: `feat/wp06-release` branch'ini kullanın. Komutlar depo kökünde çalıştırılır; başlatmadan önce `deploy/web/.env` içinde `RELAY_WEB_USERS` doldurulmalıdır (örn. `demo:<16+ karakterlik rastgele kod>`).

## Servisler

| Servis | Görev |
|---|---|
| `proxy` (Caddy) | TLS, HTTPS/WSS; tek dışa açık port |
| `relay` | arayüz + giriş + oturumlar + Gateway/Agent |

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
2. Depoyu VPS'e alın (özel depo: salt okunur deploy anahtarı); PR'lar birleşene kadar `git clone -b feat/wp06-release ...`. `deploy/web/.env`:
   `RELAY_SITE=relay.ornek.com`, `RELAY_TLS=<e-posta>`, `RELAY_BIND=0.0.0.0`, `RELAY_HTTPS_PORT=443`,
   `RELAY_WEB_PUBLIC_ORIGIN=https://relay.ornek.com`, güçlü erişim kodları. `chmod 600 deploy/web/.env`.
3. Güvenlik duvarında yalnız 443 (ve SSH) açık; sertifika için gerekirse 80.
4. `docker compose -f deploy/web/compose.yaml up -d --build`, sonra `https://relay.ornek.com/healthz`.
5. OpenAI projesinde harcama sınırı tanımlayın; Relay'in sınırları fatura garantisi değildir.
6. Güncelleme: yayımlanmış etiket yoktur; yayımlanırsa o etiketi alın ve aynı komutu çalıştırın. Yedek: `relay-data` volume'ü (görevler ve günlük sayaç).

## Kaynak ihtiyacı

`docker stats` ölçümü (Docker Desktop, i5-12450H, sahte sağlayıcı, kullanıcı başına 50 kare/sn ses):

| Durum | `relay` CPU / bellek | `proxy` CPU / bellek |
|---|---|---|
| boşta | %0 / 37 MB | %0 / 13 MB |
| 1 kullanıcı | %1–11 / 37–47 MB | ≈%0,5 / 14 MB |
| 4 kullanıcı | ≈%3 / 38 MB | ≈%1,7 / 15 MB |

İmaj boyutu: `relay` 214 MB, `caddy` 83 MB. Web arayüzü 1,5 MB (≈0,56 MB sıkıştırılmış). Gerçek OpenAI oturumunun yükü **ölçülmedi** (sahte sağlayıcı ses kodlama yükünü temsil etmez). `HEAD` istekleri 502 döner; izlemeyi `GET /healthz` ile yapın.

**Öneri (tahmin, ölçüm değil):** en az 1 vCPU / 1 GB RAM (≤4 kullanıcı); demo için 2 vCPU / 4 GB (imaj derlemesine de yer kalır). Satın almadan önce hedefte `docker stats` ile ölçün.

## Maliyet ölçümü

Ses oturumu ve (GPT-Live'da) arka plan modeli ayrı ücretlendirilir. Her oturumun sonunda kullanıcının `diagnostics.log` dosyasındaki (`/data/users/<ad>/`) `session.summary` satırı `usage_seconds`, `input_tokens`, `cached_tokens`, `output_tokens` ve `backend_responses_total` verir; güncel fiyatlarla çarpın ve OpenAI kullanım sayfasıyla doğrulayın. Kesin tutar OpenAI faturasıdır.

## Araç modeli ve duygu

İmajlarda model yoktur. Araç modeli bağlanmazsa uygulama çizim gösterir ve araç komutları uygulanmaz. Web dağıtımında duygu çıkarımı **yoktur** ve açılamaz (iş/eğitim ortamı kısıtı).
