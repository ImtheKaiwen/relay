# Yerel Türkçe duygu değerlendirmesi (ses kayıtları GitHub'a yüklenmez)

Bu klasöre **kendi izinli** Türkçe kayıtlarınızı koyun (`*.wav`, 16-bit PCM, mono/stereo, ≥8 kHz). `.gitignore`
ses dosyalarını ve `labels.csv`'yi dışarıda tutar; kayıtlar yalnız bu makinede kalır.

İsteğe bağlı etiketler (`labels.csv`, model sınıfları: angry, disgust, fear, happy, neutral, sad, surprise):

```
file,label,speaker
kayit1.wav,happy,spk1
kayit2.wav,neutral,spk2
```

Çalıştırma (model klasörü yerelde):

```powershell
$env:RELAY_EMOTION_MODEL_DIR = "$PWD\.local\models\emotion\ser_v5_runtime"
uv run --project services/relay-runtime python scripts/emotion/evaluate.py tests/manual/emotion-tr --labels tests/manual/emotion-tr/labels.csv
```

Çıktı `.local/reports/` altına yazılır (dosya başına süre, örnekleme hızı, beklenen/tahmin, VAD/kalite sayıları,
inference süresi; ham skor yalnız yerel CSV'de). Etiket yoksa veya iki sınıftan azını kapsıyorsa metrik
hesaplanmaz: **NOT_TESTED**. Küçük ve tek konuşmacılı kümeler benchmark değildir; konuşmacı ve alan farkını
(telefon/mikrofon, gürültü) yorumlarken dikkate alın.
