# 사진→Blender 3D 무료 오픈소스 3종 도입 설계표 (2026-12-24)

읽기 전용 조사. 설치·다운로드·venv 생성·GPU 사용·렌더 없음. 환경: RTX 4070 SUPER 12GB, RAM 31GB, D: 여유 약 163GB (`dark_fantasy_3d_pipeline_20261223.md` 기준).
배경: Depth Anything V2 단일 `Displace`(#8000564236)는 넓은 면(이불 주름)은 좋았으나 독립 소품(선풍기 철망·병·옷가지)은 판화처럼 눌림.
원인: 깊이맵 1장은 "한 장의 높이 필드"라서 소품의 뒷면·분리를 만들 수 없다. 면은 깊이/포인트맵, 소품은 이미지→3D 생성으로 나눠야 한다.

## 1. 3종 요약
| 항목 | Depth Pro | MoGe-2 | TRELLIS.2 / Pixal3D |
|---|---|---|---|
| 하는 일 | 미터 단위 깊이맵, 경계 선명 | 미터 단위 XYZ 포인트맵+법선+마스크 | 이미지 1장→완결 3D 메시(PBR) |
| **라이선스** | **연구 전용(상업 불가)**. 코드 Apple Sample Code, 가중치 research-only. 후속 Depth Pro 2도 연구용 | MIT (DINOv2 부분만 Apache-2.0) | TRELLIS.2 MIT, Pixal3D MIT(이전 보고서 확인). 단 DINOv3는 Meta 약관 별도 수락, nvdiffrast는 NVIDIA 별도 약관 |
| 상업 영상 사용 | **불가 → 도입 보류**(Apple 라이선스 원문 재확인 전) | 가능 | 가능(렌더 의존성 약관 확인 조건) |
| VRAM(12GB) | 실측 자료 못 찾음. 체크포인트 1.9GB, ViT 대형이라 12GB 추론은 가능할 것으로 보이나 미실측 | 파라미터 35M~331M, 12GB 여유(추정) | TRELLIS.2 공식 24GB 필요. 12GB는 Pixal3D `--low_vram` 가설(미실측) |
| 디스크 | 약 2GB + 환경 | 약 0.2~1.5GB + 환경 | 단일뷰만 약 35~40GB(전부 약 65GB) |
| Windows | 가능(순수 PyTorch) | 가능(순수 PyTorch, ONNX 변환본도 있음) | TRELLIS.2는 Linux 검증만. 시험은 WSL 격리 권장 |
| 약점 | 라이선스 | 얇은 철망·투명체는 한 장 포인트맵 한계 | 12GB 불확실, 의존성 무거움 |

## 2. Blender 연결 경로
1. **Depth Pro (보류)**: 16비트 깊이 PNG → 블러 1~2px → `Displace`(Subdivision 후) 또는 이를 포인트맵 대용. 철망·커튼 같은 얇은 경계가 강점이라 깊이맵 품질은 좋지만, 상업 불가라 본 채널 영상에는 쓰지 않는다. 대체: 상업 가능한 깊이 모델은 MoGe-2로 흡수.
2. **MoGe-2 (벽·바닥·방 구조)**: 추론 결과 `points`(H×W×3)·`mask`·`normal` → `.ply` 또는 `.obj`로 저장(저장소 제공 CLI/`--ply`류 옵션) → Blender `Import PLY/OBJ` → mask로 늘어진 경계면 삭제 → Decimate → 직각 확인 후 평면 스냅. 평면 벽·직각 보존이 장점(법선·메트릭 스케일). 포인트맵이므로 정면 카메라 기준 2.5D. 카메라 이동은 ±15° 이내.
3. **TRELLIS.2/Pixal3D (독립 소품)**: 소품 1개를 배경 제거한 사진 → `GLB` 출력 → Blender `File > Import > glTF` 또는 `Append`(다른 .blend 보관 시) → 스케일 맞춤(MoGe 메트릭 값으로 실제 크기 보정) → 벽/바닥 포인트맵 위에 배치. 재질은 PBR 텍스처 포함이라 그대로 렌더, 필요시 베이크.

## 3. 용도별 선택 매트릭스
| 대상 | 1순위 | 2순위 | 비고 |
|---|---|---|---|
| 이불·침대 주름 등 넓은 면 | 기존 Depth Anything `Displace` 유지 | MoGe-2 법선 | 이미 성공 |
| 벽·바닥·방 직각 구조 | **MoGe-2** | 수동 평면 | 메트릭 스케일 |
| 선풍기·병·스탠드 독립 소품 | **Pixal3D/TRELLIS.2** | 수동 모델링 | 뒷면 생성 필요 |
| 철망·커튼 등 얇은 구조 | 소품 생성 후 알파 카드 보강 | 수동 | 3종 모두 약함 |
| 옷가지 | 면 처리(Displace)+Cloth 시뮬 | TRELLIS.2 | 뒤엉킨 형태는 생성도 불안정 |

## 4. 추천 도입 순서 (원지시 1→2→3 재평가)
- 원안 1번 Depth Pro는 **상업 불가 때문에 3순위로 내림**(연구용 시험만 가능, 채널 영상에는 사용 금지). 나머지 2종을 앞당긴다.
1. **MoGe-2 먼저**: MIT, 가장 가볍고(0.2~1.5GB), 면·직각 문제를 바로 풀고, 다음 단계 소품 스케일 기준이 된다. 시험 1컷: 방 사진 1장 → PLY → Blender.
2. **Pixal3D(`--low_vram`) 다음**: 소품 3종(선풍기·병·스탠드)으로 512→1024 순차 시험, `nvidia-smi` 로깅. 실패 시 WSL 또는 ComfyUI 래퍼. 정식 도입 전 nvdiffrast·DINOv3 약관 확인. ComfyUI-Pixal3D 쪽은 "academic-only" 문구가 있으니 래퍼 라이선스를 따로 확인.
3. **Depth Pro**: 연구용 비교 시험만. 상업 영상에 쓰려면 Apple 라이선스 원문 재확인이 먼저.

## 5. 예상 자원표 (추정, 미실측)
| 단계 | 디스크 | 피크 VRAM | 시험 소요 |
|---|---|---|---|
| MoGe-2 | 약 2~3GB(환경 포함 시 +5GB) | 약 2~4GB | 컷당 수 초 |
| Pixal3D 단일뷰 low_vram | 약 35~40GB | 8~12GB 가설(경계) | 소품당 수 분 |
| Depth Pro(보류) | 약 2GB+환경 | 약 4~8GB 추정 | 컷당 수 초 |
- 신규 venv 필수 분리(기존 ComfyUI·studio venv 오염 금지). GPU 렌더 유휴 때만 시험.

## 6. 한계·미확인
- VRAM·시간은 모두 문헌·가설이며 실측 없음. Depth Pro VRAM은 자료를 못 찾음.
- Depth Pro 라이선스 표기가 HF 카드마다 달라(amlr/ascl) 저장소 LICENSE 원문 확인 필요.
- MoGe는 2026-08 MoGe-3 소식이 README에 있어 도입 시 최신 버전·라이선스 재확인.
- 근거 보고서: `dark_fantasy_3d_pipeline_20261223.md`, `3d_5plugins_feasibility_20261220.md`.

출처: [Depth Pro HF](https://huggingface.co/apple/DepthPro-hf) · [ml-depth-pro](https://github.com/apple/ml-depth-pro) · [Depth Pro 2](https://huggingface.co/apple/DepthPro2) · [MoGe](https://github.com/microsoft/moge) · [MoGe-2 논문](https://arxiv.org/abs/2507.02546v1) · [TRELLIS.2-4B](https://huggingface.co/microsoft/TRELLIS.2-4B/blob/main/README.md) · [NVIDIA 모델카드](https://build.nvidia.com/microsoft/trellis.2/modelcard)
