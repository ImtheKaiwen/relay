#Requires -Version 5.1
# Synthetic Turkish test sentences with the Windows voice "Microsoft Tolga", as 16 kHz mono PCM16.
#   powershell -File scripts/web/make_speech.ps1 -Out <folder outside the repository>
# Synthetic speech, not a person's recording; each clip ends with 900 ms of silence.
param([Parameter(Mandatory)][string]$Out)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime] | Out-Null
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, $type) { $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $task.Wait() | Out-Null; $task.Result }

$voice = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.Language -eq 'tr-TR' } | Select-Object -First 1
if (-not $voice) { throw 'no Turkish (tr-TR) voice installed' }
$sentences = [ordered]@{
  'merhaba'    = 'Merhaba, beni duyuyor musun?'
  'surucu-ac'  = 'Sürücü kapısını aç.'
  'yolcu-yari' = 'Yolcu kapısını yüzde elli aç.'
  'coklu'      = 'İki kapıyı da aç, farları yak ve aracı önden göster.'
  'far-kapat'  = 'Farları söndür.'
  'bagaj'      = 'Bagajı aç.'
  'durum'      = 'Aracın kapıları şu anda açık mı?'
  'gorev'      = 'Yapılacaklar listeme lastik basıncını kontrol etmeyi ekle.'
}
New-Item -ItemType Directory -Force $Out | Out-Null
foreach ($key in $sentences.Keys) {
  $synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
  $synth.Voice = $voice
  $stream = Wait-Op ($synth.SynthesizeTextToStreamAsync($sentences[$key])) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
  $raw = Join-Path $Out "$key.src.wav"
  $reader = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream)
  $file = [System.IO.File]::Create($raw); $reader.CopyTo($file); $file.Close(); $reader.Close()
  $synth.Dispose()
}
$python = @'
import audioop, sys, wave
from pathlib import Path
for src in Path(sys.argv[1]).glob("*.src.wav"):
    with wave.open(str(src)) as w:
        rate, ch, width, data = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.readframes(w.getnframes())
    if ch == 2:
        data = audioop.tomono(data, width, 0.5, 0.5)
    if width != 2:
        data = audioop.lin2lin(data, width, 2)
    data, _ = audioop.ratecv(data, 2, 1, rate, 16000, None)
    with wave.open(str(src).replace(".src.wav", ".wav"), "wb") as o:
        o.setnchannels(1); o.setsampwidth(2); o.setframerate(16000)
        o.writeframes(bytes(3200) + data + bytes(28800))
    src.unlink()
    print(src.name.replace(".src.wav", ""), round(len(data) / 32000, 1), "s")
'@
$python | & uv run --project "$PSScriptRoot\..\..\services\relay-runtime" python - $Out
"voice: $($voice.DisplayName)"
