# shorts-maker 음성·작곡·애니 모델 다운로더 (Phase 55) — download_audio_anima.bat 이 이 파일을 실행한다.
#  - 토큰 0원: 클로드 없이 집 PC 에서 직접 받기. 로그인·HF 토큰 불필요(전부 공개 저장소).
#  - 저장소 커밋(revision)을 고정해 두고, 파일 목록·크기·sha256 은 HuggingFace 공개 API 에서 받아 검사한다.
#  - 이미 받은 파일(크기 일치)은 건너뜀, 끊기면 다시 실행하면 .part 이어받기.
#  시험:  powershell -File scripts\download_audio_anima.ps1 -Pick 5 -DryRun   (받지 않고 계획만 출력)
param([string]$Pick = "", [switch]$DryRun, [string]$ComfyDir = "", [string]$ModelDir = "")

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$HF = "https://huggingface.co"
if (-not $ModelDir) { $ModelDir = Join-Path (Split-Path $PSScriptRoot -Parent) "models_audio" }

# 저장소 단위 (revision 고정, 2026-12-04 확인)
$Repos = @{
  qwen3_tts  = @{ repo = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"; rev = "0c0e3051f131929182e2c023b9537f8b1c68adfe"; lic = "Apache-2.0" }
  cosyvoice2 = @{ repo = "FunAudioLLM/CosyVoice2-0.5B"; rev = "eec1ae6c79877dbd9379285cf8789c9e0879293d"; lic = "Apache-2.0" }
  yue_s1_kr  = @{ repo = "m-a-p/YuE-s1-7B-anneal-jp-kr-cot"; rev = "9dd546b94b2316c0b994176c98c831d74f66a425"; lic = "Apache-2.0" }
  yue_s2     = @{ repo = "m-a-p/YuE-s2-1B-general"; rev = "9dfa90b7013f6b5e7eb5eb2991620dca33058a0e"; lic = "Apache-2.0" }
  yue_codec  = @{ repo = "m-a-p/xcodec_mini_infer"; rev = "fe781a67815ab47b4a3a5fce1e8d0a692da7e4e5"; lic = "Apache-2.0" }
  yue2_3b    = @{ repo = "m-a-p/YuE2-3B"; rev = "8f24312f187763b9854adeec87e437e2b03bbff1"; lic = "CC-BY-NC-4.0" }
  yue2_vae   = @{ repo = "m-a-p/YuE2-Vae"; rev = "152733a19ad43aa67e367f9b5503ef8075bb5126"; lic = "CC-BY-NC-4.0" }
}
# Anima 는 ComfyUI models 폴더에 파일 3개만 (47GB 저장소 전체 X)
$AnimaRev = "1bb9a04f43992ebb2ad28bcdb79bf14fc6ddf101"
$AnimaFiles = @(
  @("diffusion_models", "anima-turbo-v1.2.safetensors", "split_files/diffusion_models/anima-turbo-v1.2.safetensors", 4182230656, "61399914175858db09b03f329a93193277a8e682077695b5ee006c12fb22be21"),
  @("text_encoders", "qwen_3_06b_base.safetensors", "split_files/text_encoders/qwen_3_06b_base.safetensors", 1192135096, "cd2a512003e2f9f3cd3c32a9c3573f820bb28c940f73c57b1ddaa983d9223eba"),
  @("vae", "qwen_image_vae.safetensors", "split_files/vae/qwen_image_vae.safetensors", 253806246, "a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f")
)
$Bundles = [ordered]@{
  "1" = @{ name = "Qwen3-TTS 1.7B CustomVoice (한국어 성우 Sohee)"; repos = @("qwen3_tts"); anima = $false; gb = 4.5; note = "Apache-2.0" }
  "2" = @{ name = "CosyVoice2 0.5B (목소리 복제 TTS)"; repos = @("cosyvoice2"); anima = $false; gb = 4.9; note = "Apache-2.0" }
  "3" = @{ name = "Anima Turbo v1.2 (애니 그림, ComfyUI)"; repos = @(); anima = $true; gb = 5.6; note = "모델 비상업 / 그림은 상업 OK" }
  "4" = @{ name = "YuE v1 한국어 작곡 (s1 7B jp-kr + s2 1B + 코덱)"; repos = @("yue_s1_kr", "yue_s2", "yue_codec"); anima = $false; gb = 18.3; note = "Apache-2.0, 12GB 는 오프로딩" }
  "5" = @{ name = "1~4 전부 (상업 안전 조합)"; repos = @("qwen3_tts", "cosyvoice2", "yue_s1_kr", "yue_s2", "yue_codec"); anima = $true; gb = 33.3; note = "" }
  "6" = @{ name = "YuE2 3B + VAE (최신 작곡, 비상업)"; repos = @("yue2_3b", "yue2_vae"); anima = $false; gb = 7.8; note = "CC-BY-NC, 리눅스·24GB 권장" }
}

function Find-Comfy {
  $cands = @($ComfyDir, $env:COMFYUI_DIR, "D:\ComfyUI\ComfyUI_windows_portable\ComfyUI",
             "C:\ComfyUI\ComfyUI_windows_portable\ComfyUI", "$env:USERPROFILE\ComfyUI")
  foreach ($c in $cands) { if ($c -and (Test-Path -LiteralPath (Join-Path $c "models"))) { return $c } }
  return $null
}
function Get-Len([string]$p) { if (Test-Path -LiteralPath $p) { (Get-Item -LiteralPath $p).Length } else { 0 } }
function Get-FreeGB([string]$path) {
  $root = [IO.Path]::GetPathRoot([IO.Path]::GetFullPath($path))
  return [math]::Floor((New-Object IO.DriveInfo($root)).AvailableFreeSpace / 1GB)
}

function Get-One([string]$dst, [string]$url, [long]$size, [string]$sha) {
  $rel = $dst.Substring([math]::Min($dst.Length, $script:BaseLen))
  $big = $size -gt 5e7   # 50MB 이상만 한 줄씩 표시 (설정·코드 파일은 조용히)
  if ($size -gt 0 -and (Get-Len $dst) -eq $size) { if ($big) { Write-Host "  [있음]   $rel" }; return $true }
  if ($DryRun) { $script:PlanBytes += $size; if ($big) { Write-Host ("  [받을것] {0}  {1:N2} GB" -f $rel, ($size / 1e9)) }; return $true }
  New-Item -ItemType Directory -Force -Path (Split-Path $dst -Parent) | Out-Null
  $part = "$dst.part"
  if ($size -le 0 -or (Get-Len $part) -ne $size) {
    if ($size -gt 1e8) { Write-Host "  [받는 중] $rel" }
    & curl.exe -sS -L --fail --retry 5 --retry-delay 10 -C - -o $part $url
    if ($LASTEXITCODE -ne 0) { Write-Host "  [실패] $rel - 네트워크 확인 후 다시 실행하면 이어받습니다." -ForegroundColor Red; return $false }
  }
  if ($size -gt 0 -and (Get-Len $part) -ne $size) { Write-Host "  [실패] 크기 불일치 - $part 지우고 다시 실행하세요." -ForegroundColor Red; return $false }
  if ($sha) {
    if ($size -gt 1e9) { Write-Host "  [검사] sha256 확인 중..." }
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $part).Hash.ToLower() -ne $sha) {
      Write-Host "  [실패] sha256 불일치 - $part 지우고 다시 받으세요." -ForegroundColor Red; return $false
    }
  }
  Move-Item -Force -LiteralPath $part -Destination $dst
  if ($size -gt 1e8) { Write-Host "  [완료]   $rel" -ForegroundColor Green }
  return $true
}

function Get-RepoFiles($r) {
  # 공개 API: 고정 revision 의 전체 파일 목록 + 크기 + LFS sha256 (토큰 불필요)
  $api = "$HF/api/models/$($r.repo)/tree/$($r.rev)?recursive=1"
  return @(Invoke-RestMethod -Uri $api -TimeoutSec 60 | Where-Object { $_.type -eq "file" -and $_.path -notmatch "__pycache__|\.pyc$" })  # 캐시 바이트코드는 받지 않음
}

function Get-Repo([string]$key) {
  $r = $Repos[$key]
  $dir = Join-Path $ModelDir ($r.repo -replace "/", "__")
  Write-Host ("`n-- {0}  ({1}, rev {2})" -f $r.repo, $r.lic, $r.rev.Substring(0, 8))
  try { $files = Get-RepoFiles $r } catch { Write-Host "  [실패] 파일 목록을 못 받았습니다: $_" -ForegroundColor Red; return $false }
  foreach ($f in $files) {
    $sha = if ($f.lfs) { $f.lfs.oid } else { "" }
    $size = if ($f.lfs) { [long]$f.lfs.size } else { [long]$f.size }
    $dst = Join-Path $dir ($f.path -replace "/", "\")
    $url = "$HF/$($r.repo)/resolve/$($r.rev)/$($f.path)"
    if (-not (Get-One $dst $url $size $sha)) { return $false }
  }
  return $true
}

function Get-Anima([string]$models) {
  Write-Host "`n-- circlestone-labs/Anima (Turbo v1.2) → $models"
  foreach ($f in $AnimaFiles) {
    $folder, $name, $path, $size, $sha = $f
    $url = "$HF/circlestone-labs/Anima/resolve/$AnimaRev/$path"
    if (-not (Get-One (Join-Path (Join-Path $models $folder) $name) $url $size $sha)) { return $false }
  }
  return $true
}

# ---------------------------------------------------------------- 시작
if (-not (Get-Command curl.exe -ErrorAction SilentlyContinue)) { Write-Host "[오류] curl.exe 가 없습니다 (Windows 10 이상 필요)."; exit 1 }
$comfy = Find-Comfy
New-Item -ItemType Directory -Force -Path $ModelDir | Out-Null
$ModelDir = (Resolve-Path -LiteralPath $ModelDir).Path

Write-Host "============================================================"
Write-Host "  음성·작곡·애니 모델 다운로더 (Phase 55, 클로드 토큰 사용 안 함)"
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
Write-Host ""
if (-not $Pick) { $Pick = Read-Host "번호를 고르세요" }
if (-not $Bundles.Contains($Pick)) { Write-Host "끝냅니다."; exit 0 }
$b = $Bundles[$Pick]

if ($Pick -eq "6" -and -not $DryRun) {
  $yes = Read-Host "YuE2 는 비상업 라이선스입니다. 연구·시험용으로만 받으려면 y"
  if ($yes -ne "y") { Write-Host "끝냅니다."; exit 0 }
}
$free = Get-FreeGB $ModelDir
if (($b.gb + 2) -gt $free) { Write-Host ("[중단] 공간 부족: 필요 약 {0:N0} GB / 여유 {1} GB" -f ($b.gb + 2), $free) -ForegroundColor Red; exit 1 }

$script:BaseLen = $ModelDir.Length + 1
$script:PlanBytes = 0
$ok = $true
foreach ($key in $b.repos) { if (-not (Get-Repo $key)) { $ok = $false; break } }
if ($ok -and $b.anima) {
  if (-not $comfy) { Write-Host "[건너뜀] ComfyUI 폴더를 못 찾아 Anima 는 받지 않았습니다 (-ComfyDir 지정)." -ForegroundColor Yellow }
  else { $script:BaseLen = (Join-Path $comfy "models").Length + 1; $ok = Get-Anima (Join-Path $comfy "models") }
}
Write-Host ""
if ($DryRun) { Write-Host ("[시험] 받을 총량 {0:N2} GB (이미 받은 파일 제외)" -f ($script:PlanBytes / 1e9)) }
if ($ok -and -not $DryRun) {
  Write-Host "끝났습니다. 확인:  python -m ai_gateway.audio_anima_audit" -ForegroundColor Green
}
if (-not $ok) { exit 1 }
