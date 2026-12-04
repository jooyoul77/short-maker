# shorts-maker 음성·작곡·애니 모델 다운로더 (Phase 55→56) — download_audio_anima.bat 이 이 파일을 실행한다.
#  - 토큰 0원: 클로드 없이 집 PC 에서 직접 받기. 로그인·HF 토큰 불필요(전부 공개 저장소).
#  - Phase 56: curl URL 조립(폴더까지 요청해 404) 대신 huggingface_hub 공식 snapshot_download / hf_hub_download 사용.
#    huggingface_hub 가 없으면 자동 pip 설치. 저장소 revision 고정 + 크기·sha256 검사는 hf_audio_anima_fetch.py 에서.
#  - 이미 받은 파일(크기 일치)은 건너뜀, 끊기면 다시 실행하면 이어받기.
#  시험:  powershell -File scripts\download_audio_anima.ps1 -Pick 5 -DryRun   (받지 않고 계획만 출력)
param([string]$Pick = "", [switch]$DryRun, [string]$ComfyDir = "", [string]$ModelDir = "")

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
if (-not $ModelDir) { $ModelDir = Join-Path (Split-Path $PSScriptRoot -Parent) "models_audio" }

# 저장소·revision·Anima 파일 목록은 scripts\hf_audio_anima_fetch.py 한 곳에 둔다 (Phase 56)
$Bundles = [ordered]@{
  "1" = @{ name = "Qwen3-TTS 1.7B CustomVoice (한국어 성우 Sohee)"; repos = @("qwen3_tts"); anima = $false; gb = 4.5; note = "Apache-2.0" }
  "2" = @{ name = "CosyVoice2 0.5B (목소리 복제 TTS)"; repos = @("cosyvoice2"); anima = $false; gb = 4.9; note = "Apache-2.0" }
  "3" = @{ name = "Anima Turbo v1.2 (애니 그림, ComfyUI)"; repos = @(); anima = $true; gb = 5.6; note = "모델 비상업 / 그림은 상업 OK" }
  "4" = @{ name = "YuE v1 한국어 작곡 (s1 7B jp-kr + s2 1B + 코덱)"; repos = @("yue_s1_kr", "yue_s2", "yue_codec"); anima = $false; gb = 18.3; note = "Apache-2.0, 12GB 는 오프로딩" }
  "5" = @{ name = "1~4 전부 (상업 안전 조합)"; repos = @("qwen3_tts", "cosyvoice2", "yue_s1_kr", "yue_s2", "yue_codec"); anima = $true; gb = 33.3; note = "" }
  "6" = @{ name = "YuE2 3B + VAE (최신 작곡, 비상업)"; repos = @("yue2_3b", "yue2_vae"); anima = $false; gb = 7.8; note = "CC-BY-NC, 리눅스·24GB 권장" }
  "7" = @{ name = "Illustrious-XL v2.0 (웹툰·버튜버 SDXL, ComfyUI)"; repos = @(); anima = $false; illu = @("v2"); gb = 6.9; note = "OpenRAIL-M, 그림 상업 OK" }
  "8" = @{ name = "Illustrious-XL v0.1 early (비교용)"; repos = @(); anima = $false; illu = @("v01"); gb = 6.9; note = "FAIPL, 수익화 비권장" }
}

function Find-Comfy {
  $cands = @($ComfyDir, $env:COMFYUI_DIR, "D:\ComfyUI\ComfyUI_windows_portable\ComfyUI",
             "C:\ComfyUI\ComfyUI_windows_portable\ComfyUI", "$env:USERPROFILE\ComfyUI")
  foreach ($c in $cands) { if ($c -and (Test-Path -LiteralPath (Join-Path $c "models"))) { return $c } }
  return $null
}
function Get-FreeGB([string]$path) {
  $root = [IO.Path]::GetPathRoot([IO.Path]::GetFullPath($path))
  return [math]::Floor((New-Object IO.DriveInfo($root)).AvailableFreeSpace / 1GB)
}
function Find-Python {
  # 프로젝트 venv 우선 → py 런처 → python
  $venv = Join-Path (Split-Path $PSScriptRoot -Parent) "studio\.venv\Scripts\python.exe"
  if (Test-Path -LiteralPath $venv) { return @($venv) }
  if (Get-Command py.exe -ErrorAction SilentlyContinue) { return @("py.exe", "-3") }
  if (Get-Command python.exe -ErrorAction SilentlyContinue) { return @("python.exe") }
  return $null
}

# ---------------------------------------------------------------- 시작
$py = @(Find-Python | Where-Object { $_ })
if ($py.Count -eq 0) { Write-Host "[오류] 파이썬이 없습니다 (studio\.venv 또는 python.org 설치 필요)."; exit 1 }
$comfy = Find-Comfy
New-Item -ItemType Directory -Force -Path $ModelDir | Out-Null
$ModelDir = (Resolve-Path -LiteralPath $ModelDir).Path

Write-Host "============================================================"
Write-Host "  음성·작곡·애니 모델 다운로더 (Phase 56, 클로드 토큰 사용 안 함)"
Write-Host "============================================================"
Write-Host "  TTS·작곡 저장 폴더 : $ModelDir   (여유 $(Get-FreeGB $ModelDir) GB)"
Write-Host ("  ComfyUI 모델 폴더  : {0}" -f $(if ($comfy) { Join-Path $comfy "models" } else { "(못 찾음 - 3번은 -ComfyDir 지정)" }))
Write-Host ""
foreach ($k in $Bundles.Keys) {
  $b = $Bundles[$k]
  Write-Host ("  {0}. {1,-44} 약 {2,5:N1} GB  {3}" -f $k, $b.name, $b.gb, $b.note)
}
Write-Host "  0. 끝내기"
Write-Host ""
Write-Host "  * RTX 4070 SUPER 12GB 기준: TTS 2종·Anima 는 바로 OK, YuE v1 7B 는 오프로딩(YuEGP 등) 필요."
Write-Host "  * YuE2 는 비상업(CC-BY-NC) + 리눅스·24GB 권장이라 수익 채널 BGM 에는 쓰지 마세요."
Write-Host "  * Anima 는 모델 자체는 비상업 라이선스지만, 만든 그림은 상업 사용 가능(모델 카드 기준)."
Write-Host "  * Illustrious-XL 은 7번(v2.0, 상업 OK)을 쓰세요. 8번 v0.1 은 비교 시험용."
Write-Host ""
if (-not $Pick) { $Pick = Read-Host "번호를 고르세요" }
if (-not $Bundles.Contains($Pick)) { Write-Host "끝냅니다."; exit 0 }
$b = $Bundles[$Pick]

if ($Pick -eq "6" -and -not $DryRun) {
  $yes = Read-Host "YuE2 는 비상업 라이선스입니다. 연구·시험용으로만 받으려면 y"
  if ($yes -ne "y") { Write-Host "끝냅니다."; exit 0 }
}
if ($Pick -eq "8" -and -not $DryRun) {
  $yes = Read-Host "Illustrious v0.1 은 수익화 비권장(FAIPL) 입니다. 비교 시험용으로만 받으려면 y"
  if ($yes -ne "y") { Write-Host "끝냅니다."; exit 0 }
}
$free = Get-FreeGB $ModelDir
if ($b.illu -and $comfy) { $free = Get-FreeGB $comfy }
if (($b.gb + 2) -gt $free) { Write-Host ("[중단] 공간 부족: 필요 약 {0:N0} GB / 여유 {1} GB" -f ($b.gb + 2), $free) -ForegroundColor Red; exit 1 }

# 실제 받기는 huggingface_hub(snapshot_download / hf_hub_download) 로 (Phase 56: curl 404 수정)
$helper = Join-Path $PSScriptRoot "hf_audio_anima_fetch.py"
$pyArgs = @($helper, "--model-dir", $ModelDir)
if ($b.repos.Count -gt 0) { $pyArgs += "--keys"; $pyArgs += $b.repos }
if ($b.anima) {
  $pyArgs += "--anima"
  if ($comfy) { $pyArgs += @("--comfy-models", (Join-Path $comfy "models")) }
}
if ($b.illu) {
  # Phase 59: Illustrious-XL 은 ComfyUI models\checkpoints 로 (hf_hub_download + sha256)
  $pyArgs += "--illustrious"; $pyArgs += $b.illu
  if ($comfy -and -not $b.anima) { $pyArgs += @("--comfy-models", (Join-Path $comfy "models")) }
}
if ($DryRun) { $pyArgs += "--dry-run" }
$exe = $py[0]; $pre = @($py | Select-Object -Skip 1)
& $exe @pre @pyArgs
$ok = ($LASTEXITCODE -eq 0)
Write-Host ""
if ($ok -and -not $DryRun) {
  Write-Host "끝났습니다. 확인:  python -m ai_gateway.audio_anima_audit" -ForegroundColor Green
}
if (-not $ok) { Write-Host "[실패] 위 메시지를 확인하세요. 다시 실행하면 이어받습니다." -ForegroundColor Red; exit 1 }
