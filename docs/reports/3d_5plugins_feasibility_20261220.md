# 3D 무료 도구 3종 적용 가능성 (NS_AgvVhQ6E 신규 3종) — 2026-12-21

읽기 전용 검토. 설치·실행·Prod 수정 없음. 환경: Windows 11 / RTX 4070 12GB / Blender 5.2.6.

## 1. 작성 경위 (역할 분리)
- 1차 초안: 무료 로컬 LLM(`ai_gateway` structured_json → qwen3_5_9b). 결과: 세 도구 모두 "존재 불확실·불가"로 답함 → **환각으로 판정, 폐기**(실제로 세 도구 모두 공개 저장소 존재).
- 감리: 클로드가 웹 검색으로 라이선스·VRAM·OS를 교차 확인(아래 출처). 로컬 9B 모델은 최신 도구 조사에 부적합하다.

## 2. 도구별 판정
| 도구 | 용도 | 라이선스 | VRAM | Windows | Blender 연동 | 판정 |
|---|---|---|---|---|---|---|
| MapAnything (Meta) | 다중 사진→미터 단위 3D 복원 | 기본 체크포인트 CC-BY-NC 4.0(연구용). `map-anything-apache` 체크포인트는 Apache 2.0(상업 가능). 래핑 라이브러리는 각자 조건 | 미확인 | 미확인 | 공식 애드온 없음. 결과(PLY/GLB) import | 조건부 — 상업은 apache 체크포인트만 |
| TRELLIS.2 (Microsoft, 4B) | 이미지→3D 메시(PBR) | 코드·모델 MIT. 의존성 nvdiffrast·nvdiffrec는 NVIDIA 라이선스(비상업 소지) | 공식 24GB급. 12GB는 커뮤니티 래퍼 보고만(미검증) | 공식 Linux(WSL 표기). 네이티브 Windows는 비공식 | 공식 애드온 없음. GLB import | 조건부~부정적 |
| UniRig (VAST-AI) | 메시 자동 리깅 | 저장소 MIT(체크포인트 조건은 HF 카드 확인) | 약 8GB 이상(제3자 보고) | 미확인 | 공식 애드온은 VRM 입출력용. 결과 FBX/GLB import | 가능성 가장 높음 |

## 3. 우리 공장 적용 의견 (클로드)
1. 1순위 **UniRig** — VRAM이 4070에 맞고 MIT. 캐릭터 리깅 수작업 절감. 후속작 SkinTokens도 확인 가치.
2. 2순위 **MapAnything(apache 체크포인트)** — 소품·공간 복원. 필요가 생길 때.
3. 3순위(보류) **TRELLIS.2** — 12GB·Windows·NVIDIA 의존성 라이선스 3중 리스크. 시험은 WSL 격리에서만.
4. `3D_BUILDING_SPEC.md` 건물 규격은 이 도구로 대체 불가(생성형 메시는 창 비율·층 Array 규격을 못 지킴). 소품·캐릭터 한정.

## 4. 확인 필요
- 세 저장소 README의 최신 VRAM·Windows 항목 직접 확인(검색 요약만 근거).
- UniRig 체크포인트 라이선스, MapAnything VRAM.
- Blender 5.2.6 GLB/FBX 임포트 정상 여부(실행 금지 범위라 미검증).

출처: [MapAnything HF](https://huggingface.co/facebook/map-anything-apache/blob/refs%2Fpr%2F2/README.md), [MapAnything arXiv](https://arxiv.org/abs/2509.13414), [TRELLIS.2 README](https://cdn.jsdelivr.net/gh/microsoft/trellis.2@main/README.md), [NVIDIA 모델카드](https://build.nvidia.com/microsoft/trellis.2/modelcard), [CGWorld](https://cgworld.jp/flashnews/01-202601-TRELLIS2.html), [UniRig GitHub](https://github.com/VAST-AI-Research/UniRig), [UniRig HF](https://huggingface.co/VAST-AI/UniRig)
