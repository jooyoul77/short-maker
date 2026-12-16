# setup_video_analyzer_d.ps1 - byjlw/video-analyzer D: only install (idempotent). #378
param([string]$Model = 'qwen3-vl:8b')
$ErrorActionPreference = 'Stop'
$Root = 'D:\tools\video-analyzer'
$env:HF_HOME = 'D:\cache\huggingface'; $env:TORCH_HOME = 'D:\cache\torch'; $env:XDG_CACHE_HOME = 'D:\cache'
$env:UV_CACHE_DIR = 'D:\cache\uv\cache'; $env:UV_PYTHON_INSTALL_DIR = 'D:\cache\uv\python'; $env:PYTHONUTF8 = '1'
Remove-Item Env:VIRTUAL_ENV -ErrorAction SilentlyContinue
foreach ($d in 'huggingface','torch','uv\cache','uv\python') { New-Item -ItemType Directory -Force "D:\cache\$d" | Out-Null }
New-Item -ItemType Directory -Force 'D:\tools' | Out-Null
if (-not (Test-Path "$Root\setup.py")) {
  git -c core.autocrlf=false -c core.eol=lf clone https://github.com/byjlw/video-analyzer $Root
  if ($LASTEXITCODE -ne 0) { throw 'clone failed' }
} else {
  try { git -C $Root pull --ff-only } catch { Write-Host 'pull skipped' }
}
$py = "$Root\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { uv venv --python 3.12 "$Root\.venv"; if ($LASTEXITCODE -ne 0) { throw 'uv venv failed' } }
if (-not (Test-Path "$Root\.venv\Scripts\video-analyzer.exe")) {
  uv pip install --python $py $Root
  if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }
}
# upstream needs pkg_resources (setuptools<81) and PyAV<16 (faster-whisper metadata_errors)
uv pip install --python $py "setuptools<81" "av<16"
if ($LASTEXITCODE -ne 0) { throw 'pin install failed' }
$cfgDir = "$Root\config"; $cfg = "$cfgDir\config.json"
if (-not (Test-Path $cfg)) {
  New-Item -ItemType Directory -Force $cfgDir | Out-Null
  Copy-Item "$Root\video_analyzer\config\default_config.json" $cfg
  $c = Get-Content $cfg -Raw -Encoding UTF8 | ConvertFrom-Json
  $c.clients.default = 'ollama'; $c.clients.ollama.url = 'http://localhost:11434'; $c.clients.ollama.model = $Model
  $c.audio.language = 'ko'; $c.output_dir = 'D:/tools/video-analyzer/output'
  $json = $c | ConvertTo-Json -Depth 20
  [IO.File]::WriteAllText($cfg, $json, (New-Object Text.UTF8Encoding($false)))
}
$ex = "$Root\.git\info\exclude"
if (-not (Select-String -Path $ex -Pattern '^config/$' -Quiet)) { Add-Content $ex 'config/' }
foreach ($kv in @(@('HF_HOME','D:\cache\huggingface'),@('TORCH_HOME','D:\cache\torch'),@('XDG_CACHE_HOME','D:\cache'))) {
  if (-not [Environment]::GetEnvironmentVariable($kv[0],'User')) { [Environment]::SetEnvironmentVariable($kv[0],$kv[1],'User') }
}
& "$Root\.venv\Scripts\video-analyzer.exe" --help
exit $LASTEXITCODE
