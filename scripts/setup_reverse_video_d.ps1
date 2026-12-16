# #377 reverse-video D:-only installer (idempotent). Usage: powershell -File scripts\setup_reverse_video_d.ps1 [-FetchModels]
param([switch]$FetchModels)
$ErrorActionPreference = 'Stop'
$Skill = 'D:\shorts-maker\.claude\skills\reverse-video'
$env:HF_HOME = 'D:\cache\huggingface'; $env:TORCH_HOME = 'D:\cache\torch'; $env:XDG_CACHE_HOME = 'D:\cache'
$env:UV_CACHE_DIR = 'D:\cache\uv\cache'; $env:UV_PYTHON_INSTALL_DIR = 'D:\cache\uv\python'
Remove-Item Env:VIRTUAL_ENV -ErrorAction SilentlyContinue
foreach ($d in 'huggingface','torch','reverse-video','uv\cache','uv\python') { New-Item -ItemType Directory -Force "D:\cache\$d" | Out-Null }
New-Item -ItemType Directory -Force 'D:\shorts-maker\.claude\skills' | Out-Null
if (-not (Test-Path "$Skill\SKILL.md")) { git clone https://github.com/kelano86/reverse-video $Skill } else { git -C $Skill pull --rebase --autostash }
# YuNet cache path patch (2 lines), skipped if already applied
$old = 'YUNET = Path.home() / ".cache" / "reverse-video"'
$patch = @{ 'measure.py' = 'YUNET = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "reverse-video"';
            'doctor.py'  = 'YUNET = Path(os_env.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "reverse-video"' }
foreach ($f in $patch.Keys) {
  $p = "$Skill\scripts\$f"; $t = [IO.File]::ReadAllText($p)
  if ($t.Contains($old)) { [IO.File]::WriteAllText($p, $t.Replace($old, $patch[$f]), (New-Object Text.UTF8Encoding($false))) }
}
$Py = "$Skill\.venv\Scripts\python.exe"
Push-Location $Skill
try {
  if (-not (Test-Path $Py)) { uv venv --python 3.12 .venv; if ($LASTEXITCODE) { throw 'uv venv failed' } }
  uv pip install --python $Py -r scripts/requirements.txt --torch-backend cpu; if ($LASTEXITCODE) { throw 'pip install failed' }
  uv pip install --python $Py --no-deps rapidocr_onnxruntime; if ($LASTEXITCODE) { throw 'rapidocr failed' }
  foreach ($kv in @(@('HF_HOME','D:\cache\huggingface'),@('TORCH_HOME','D:\cache\torch'),@('XDG_CACHE_HOME','D:\cache'))) {
    if (-not [Environment]::GetEnvironmentVariable($kv[0],'User')) { [Environment]::SetEnvironmentVariable($kv[0],$kv[1],'User') }
  }
  if ($FetchModels) { & $Py -I scripts\doctor.py --fetch-models } else { & $Py -I scripts\doctor.py }
  if ($LASTEXITCODE) { throw "doctor rc=$LASTEXITCODE" }
} finally { Pop-Location }
