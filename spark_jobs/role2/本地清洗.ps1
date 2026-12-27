$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8='1'
$python=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
function Start-LocalStage {
  param([string]$File,[string]$Region)
  if ($Region) { & $python -B -u -X utf8 $File $Region } else { & $python -B -u -X utf8 $File }
  if ($LASTEXITCODE -ne 0) {throw "Failed $File"}
}
if (!(Test-Path -LiteralPath 'work\china.jsonl') -and !(Test-Path -LiteralPath 'raw\china.osm.pbf')) {throw 'Missing work/china.jsonl or raw/china.osm.pbf'}
if (!(Test-Path -LiteralPath 'work\china.jsonl') -or ((Test-Path -LiteralPath 'raw\china.osm.pbf') -and (Get-Item 'work\china.jsonl').LastWriteTime -lt (Get-Item 'raw\china.osm.pbf').LastWriteTime)) {Start-LocalStage 'extract.py' 'china'}
Start-LocalStage 'island.py'
Start-LocalStage 'prepare.py' 'china'
Start-LocalStage 'merge.py'
& .\spark-python.cmd etl_clean.py
if ($LASTEXITCODE -ne 0) {throw 'Spark failed'}
Start-LocalStage 'verify.py'
Start-LocalStage 'report.py'
