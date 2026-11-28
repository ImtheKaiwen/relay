# Relay web yığını (yerel geliştirme ve test)

İçerik: statik web (3D araç) + Caddy (TLS) + duygu çıkarım servisi (ONNX Runtime, CPU).
**İçermez:** web sesli asistan arka ucu (Gateway/Agent) ve tarayıcı mikrofon arayüzü. Bunlar henüz yok.

Model imaja girmez; bu bilgisayardaki incelenmiş klasör salt okunur bağlanır. Lisansı yalnız
entegrasyon/ölçüm kullanımına izin verir: herkese açık sunucuya koymayın.

```powershell
Copy-Item deploy/web/.env.example deploy/web/.env   # iki değeri doldurun
docker compose -f deploy/web/compose.yaml up --build
```

- Web: https://localhost:8443 (Caddy yerel sertifikası; tarayıcı uyarır)
- Sağlık: https://localhost:8443/emotion/healthz
- Yük denemesi: `scripts/web/emotion_load.py` (kullanımı dosyanın başında)

Durum: servis Windows'ta Python ile gerçek modelle ölçüldü. **Docker imajları ve compose henüz
derlenip çalıştırılmadı** (bkz. `documents/WP05D5_EMOTION_AWARE_DEPLOYMENT_REPORT.md`).
