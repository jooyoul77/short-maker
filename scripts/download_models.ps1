# shorts-maker 모델 다운로더 (Phase 41) — download_models.bat 이 이 파일을 실행한다.
#  - 토큰 0원: 클로드 없이 집 PC 에서 직접 받기. 상업 사용 가능한(Apache-2.0) 12GB 모델만.
#  - 이미 받은 파일(크기 일치)은 건너뜀, 끊기면 다시 실행하면 .part 이어받기, 받은 뒤 sha256 검사.
#  - 크기·sha256 은 hildegard presets/models.lock.json 고정값.
#  시험:  powershell -File scripts\download_models.ps1 -Pick 4 -DryRun   (받지 않고 계획만 출력)
param([string]$Pick = "", [switch]$DryRun, [string]$ComfyDir = "")

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$HF = "https://huggingface.co"

$Files = @{
  wan_unet   = @("diffusion_models", "wan2.2_ti2v_5B_fp16.safetensors", "$HF/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors", 9999658848, "456f901338bd9eadbded3828b819109a9b68e8a525ca5cf8d0049a69fcfeca1e")
  umt5       = @("text_encoders", "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "$HF/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors", 6735906897, "c3355d30191f1f066b26d93fba017ae9809dce6c627dda5f6a66eaa651204f68")
  wan_vae    = @("vae", "wan2.2_vae.safetensors", "$HF/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan2.2_vae.safetensors", 1409400960, "e40321bd36b9709991dae2530eb4ac303dd168276980d3e9bc4b6e2b75fed156")
  klein_unet = @("diffusion_models", "flux-2-klein-4b.safetensors", "$HF/Comfy-Org/Flux-2-Klein-4B/resolve/main/split_files/diffusion_models/flux-2-klein-4b.safetensors", 7751105712, "ec3d4e733a771f61c052fb4856c48b336c55eaf2c65487c2a1faeb9bbda7a343")
  qwen       = @("text_encoders", "qwen_3_4b.safetensors", "$HF/Comfy-Org/Flux-2-Klein-4B/resolve/main/split_files/text_encoders/qwen_3_4b.safetensors", 8044982048, "6c671498573ac2f7a5501502ccce8d2b08ea6ca2f661c458e708f36b36edfc5a")
  flux2_vae  = @("vae", "flux2-vae.safetensors", "$HF/Comfy-Org/Flux-2-Klein-4B/resolve/main/split_files/vae/flux2-vae.safetensors", 336211292, "868fe7b343cc8f3a19dbcfcafbc3d5f888802be3f89bd81b65b3621a066ce8f3")
  zimg_unet  = @("diffusion_models", "z_image_turbo_bf16.safetensors", "$HF/Comfy-Org/z_image_turbo/resolve/main/split_files/diffusion_models/z_image_turbo_bf16.safetensors", 12309866400, "2407613050b809ffdff18a4ac99af83ea6b95443ecebdf80e064a79c825574a6")
  zimg_vae   = @("vae", "ae.safetensors", "$HF/Comfy-Org/z_image_turbo/resolve/main/split_files/vae/ae.safetensors", 335304388, "afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38")
}
$Bundles = [ordered]@{
  "1" = @{ name = "Wan 2.2 5B (영상 I2V)"; keys = @("wan_unet", "umt5", "wan_vae") }
  "2" = @{ name = "FLUX.2 klein 4B (그림·캐릭터)"; keys = @("klein_unet", "qwen", "flux2_vae") }
  "3" = @{ name = "Z-Image Turbo (실사 그림)"; keys = @("zimg_unet", "qwen", "zimg_vae") }
  "4" = @{ name = "위 3개 전부"; keys = @("wan_unet", "umt5", "wan_vae", "klein_unet", "qwen", "flux2_vae", "zimg_unet", "zimg_vae") }
}

function Find-Comfy {
  $cands = @($ComfyDir, $env:COMFYUI_DIR, "D:\ComfyUI\ComfyUI_windows_portable\ComfyUI",
             "C:\ComfyUI\ComfyUI_windows_portable\ComfyUI", "$env:USERPROFILE\ComfyUI")
  foreach ($c in $cands) { if ($c -and (Test-Path -LiteralPath (Join-Path $c "models"))) { return $c } }
  $c = Read-Host "ComfyUI 폴더를 못 찾았습니다. models 폴더가 있는 ComfyUI 경로를 입력하세요"
  if ($c -and (Test-Path -LiteralPath (Join-Path $c "models"))) { return $c }
  return $null
}

function Get-FreeGB([string]$path) {
  $d = (Get-Item -LiteralPath $path).PSDrive
  return [math]::Floor($d.Free / 1GB)
}

function Get-Len([string]$p) { if (Test-Path -LiteralPath $p) { (Get-Item -LiteralPath $p).Length } else { 0 } }

function Get-Model([string]$Models, [array]$f) {
  $folder, $name, $url, $size, $sha = $f
  $dir = Join-Path $Models $folder; $dst = Join-Path $dir $name; $part = "$dst.part"
  if ((Get-Len $dst) -eq $size) { Write-Host "  [있음]   $folder\$name"; return $true }
  if ($DryRun) { Write-Host ("  [받을것] {0}\{1}  {2:N1} GB" -f $folder, $name, ($size / 1e9)); return $true }
  New-Item -ItemType Directory -Force -Path $dir | Out-Null
  if ((Get-Len $part) -ne $size) {
    Write-Host "  [받는 중] $folder\$name"
    & curl.exe -L --fail --retry 5 --retry-delay 10 -C - -o $part $url
    if ($LASTEXITCODE -ne 0) { Write-Host "  [실패] 네트워크 확인 후 다시 실행하면 이어받습니다." -ForegroundColor Red; return $false }
  }
  if ((Get-Len $part) -ne $size) { Write-Host "  [실패] 크기 불일치 - $part 지우고 다시 실행하세요." -ForegroundColor Red; return $false }
  Write-Host "  [검사] sha256 확인 중 (1~2분)..."
  if ((Get-FileHash -Algorithm SHA256 -LiteralPath $part).Hash.ToLower() -ne $sha) {
    Write-Host "  [실패] sha256 불일치 - $part 지우고 다시 받으세요." -ForegroundColor Red; return $false
  }
  Move-Item -Force -LiteralPath $part -Destination $dst
  Write-Host "  [완료]   $folder\$name" -ForegroundColor Green
  return $true
}

function Invoke-Opsis {
  $opsis = Join-Path $PSScriptRoot "..\external_studios\opsis"
  if (-not (Test-Path (Join-Path $opsis "scripts\setup_local.py"))) { Write-Host "[오류] external_studios\opsis 가 없습니다."; return }
  if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "[안내] uv 가 없습니다. 설치: powershell -c `"irm https://astral.sh/uv/install.ps1 | iex`""; return
  }
  Write-Host "[주의] opsis 는 노드팩의 pip 패키지를 ComfyUI 파이썬에 직접 설치할 수 있습니다."
  Write-Host "       ComfyUI 를 먼저 켜 두고, 화면에 나오는 계획을 읽은 뒤 y 를 누르세요."
  Write-Host "       (Wan 5B·klein 은 추가 노드팩이 필요 없어서 1~4번이 더 안전합니다)"
  if ($DryRun) { return }
  Push-Location $opsis
  try { & uv run python scripts/setup_local.py --model wan-2.2-5b --model flux-2-klein-4b } finally { Pop-Location }
}

# ---------------------------------------------------------------- 시작
$comfy = Find-Comfy
if (-not $comfy) { Write-Host "[오류] ComfyUI models 폴더가 없습니다. 종료합니다." -ForegroundColor Red; exit 1 }
$models = Join-Path $comfy "models"
if (-not (Get-Command curl.exe -ErrorAction SilentlyContinue)) { Write-Host "[오류] curl.exe 가 없습니다 (Windows 10 이상 필요)."; exit 1 }
$free = Get-FreeGB $models

Write-Host "============================================================"
Write-Host "  shorts-maker 모델 다운로더  (클로드 토큰 사용 안 함)"
Write-Host "============================================================"
Write-Host "  ComfyUI 모델 폴더 : $models"
Write-Host ("  {0} 드라이브 여유   : {1} GB" -f $models.Substring(0, 2), $free)
Write-Host ""
foreach ($k in $Bundles.Keys) {
  $need = 0; foreach ($key in ($Bundles[$k].keys | Select-Object -Unique)) {
    $f = $Files[$key]; if ((Get-Len (Join-Path (Join-Path $models $f[0]) $f[1])) -ne $f[3]) { $need += $f[3] } }
  Write-Host ("  {0}. {1,-28} 남은 다운로드 {2,5:N1} GB  (Apache-2.0)" -f $k, $Bundles[$k].name, ($need / 1e9))
}
Write-Host "  5. (고급) opsis setup_local.py 로 받기 - uv 필요, ComfyUI 실행 중이어야 함"
Write-Host "  0. 끝내기"
Write-Host ""
Write-Host "  * LTX-2/2.5, Qwen-Image 는 24GB GPU 용이라 넣지 않았습니다."
Write-Host "  * FLUX.2 klein 9B 는 비상업 라이선스라 받지 않습니다."
Write-Host ""
if (-not $Pick) { $Pick = Read-Host "번호를 고르세요" }

if ($Pick -eq "5") { Invoke-Opsis; exit 0 }
if (-not $Bundles.Contains($Pick)) { Write-Host "끝냅니다."; exit 0 }

$keys = $Bundles[$Pick].keys | Select-Object -Unique
$need = 0; foreach ($key in $keys) { $f = $Files[$key]; if ((Get-Len (Join-Path (Join-Path $models $f[0]) $f[1])) -ne $f[3]) { $need += $f[3] - (Get-Len (Join-Path (Join-Path $models $f[0]) ($f[1] + ".part"))) } }
$needGB = [math]::Ceiling($need / 1e9) + 2
Write-Host ("`n== {0}: 필요 {1} GB (여유 2GB 포함) / 남은 공간 {2} GB ==" -f $Bundles[$Pick].name, $needGB, $free)
if ($needGB -gt $free) { Write-Host "[중단] 공간이 부족합니다. 비운 뒤 다시 실행하세요." -ForegroundColor Red; exit 1 }

$ok = $true
foreach ($key in $keys) { if (-not (Get-Model $models $Files[$key])) { $ok = $false; break } }
Write-Host ""
if ($ok -and -not $DryRun) {
  Write-Host "끝났습니다. ComfyUI 를 재시작한 뒤 확인:  python -m ai_gateway.bench --list" -ForegroundColor Green
}
if (-not $ok) { exit 1 }
