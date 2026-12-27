# Reads a text aloud into a WAV file with a voice that Windows already has. say.ps1 -Text in.txt -Out out.wav -Lang bg      -List names the voices.
param([string]$Text,[string]$Out,[string]$Lang,[switch]$List)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$S=[Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
[void][Windows.Storage.Streams.DataReader,Windows.Storage.Streams,ContentType=WindowsRuntime]
function Get-Older{Add-Type -AssemblyName System.Speech;$script:old=New-Object System.Speech.Synthesis.SpeechSynthesizer;$script:older=@($old.GetInstalledVoices()|?{$_.Enabled}|%{$_.VoiceInfo})}
if($List){Get-Older;$S::AllVoices|%{$_.Language};$older|%{$_.Culture.Name};exit 0}
$say=[IO.File]::ReadAllText($Text,[Text.Encoding]::UTF8)
$v=$S::AllVoices|?{$_.Language -like "$Lang-*"}|select -First 1
if($v){
  $as=[System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'}|select -First 1
  function Wait-Op($o,$t){$k=$as.MakeGenericMethod($t).Invoke($null,@($o));[void]$k.Wait();$k.Result}
  $n=New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
  $n.Voice=$v
  $r=Wait-Op ($n.SynthesizeTextToStreamAsync($say)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
  $d=[Windows.Storage.Streams.DataReader]::new($r.GetInputStreamAt(0))
  [void](Wait-Op ($d.LoadAsync([uint32]$r.Size)) ([uint32]))
  $b=New-Object byte[] ([int]$r.Size);$d.ReadBytes($b);[IO.File]::WriteAllBytes($Out,$b);exit 0
}
Get-Older
$v=$older|?{$_.Culture.Name -like "$Lang-*"}|select -First 1
if(-not $v){exit 4}
$old.SelectVoice($v.Name);$old.SetOutputToWaveFile($Out);$old.Speak($say);$old.Dispose()
