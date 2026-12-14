# #294 ComfyUI 이미지 모델 점검 (2026-12-14, RTX 4070 12GB)

ComfyUI `http://127.0.0.1:8188` up=True. 폴더 `D:\ComfyUI\ComfyUI_windows_portable\ComfyUI\models`.

| id | installed | license | commercial_ok | 비고 |
|---|---|---|---|---|
| z_image_turbo | ✅ | apache-2.0 | ✅ | 1순위, 8스텝 |
| flux2_klein_4b | ✅ | apache-2.0 | ✅ | 2순위, 4스텝 |
| flux1_schnell | ✅ | apache-2.0 | ✅ | 3순위, 4스텝 |
| anima | ✅ | circlestone-nc | ❌ | 자동 선택 금지 |
| illustrious_xl | ❌ | creativeml-openrail-m | ✅ | 누락: `checkpoints/illustrious-xl-v2.0*.safetensors` |

이번 실행은 Z-Image·klein 이 **이미 설치돼 있어** 다운로드가 필요 없었다(`--allow-download` 미사용).

## 미설치 상태일 때 설치 명령 (참고)
```
scripts\download_models.bat -Pick 3 -DryRun     :: Z-Image Turbo 계획만
scripts\download_models.bat -Pick 3             :: Z-Image Turbo (unet 12,309,866,400B + 텍스트 인코더 + VAE 335,304,388B, 약 20GB)
scripts\download_models.bat -Pick 2             :: FLUX.2 klein 4B (unet 7,751,105,712B + 인코더 + VAE, 약 16GB)
```
sha256(`scripts/download_models.ps1` `$Files` 값): z_image_turbo_bf16 `2407613050b8…74a6`, ae `afc8e28272cd…9e38`, flux-2-klein-4b `ec3d4e733a77…a343`.
받은 뒤 `--comfy-check` 로 installed 확인 → `--backend comfyui --force` 로 재생성.
**FLUX.2 klein 9B 는 비상업이라 받지 않는다.**

## 실측 (같은 프롬프트·seed 294·1344x768 → 1920x1080)
| 테마 | 모델 | steps | 소요 | 피크 VRAM |
|---|---|---|---|---|
| spiral | z_image_turbo | 8 | 15.3s | 11398MB |
| greenhouse | z_image_turbo | 8 | 12.2s | 11295MB |
| nordic | z_image_turbo | 8 | 14.4s | 11368MB |
| spiral(비교) | flux2_klein_4b | 4 | 8.2s | 11381MB |

Gemini 쪽은 #292 가 429 로 0장이라 비교 대상이 없다(`compare_sheet: null`).

## 다음 단계 (이번엔 하지 않음)
한 장 선택 → I2V 짧은 모션 시험 → 50/10 뽀모도로 타이머 오버레이 → 25분/10시간 본편 → 업로드. 각 단계 별도 승인 후.
