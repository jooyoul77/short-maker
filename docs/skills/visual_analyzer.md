# visual_analyzer — 화면 초기 분석 전략 툴 (0원 · 전 채널 공용)

gemma4 주관 평가 **전에**, 참조 이미지(원작 샷·잘 터진 썸네일·영화 컷)를 숫자와 맵으로 뜯어보는 툴.
코드: `studio/blender_kit/visual_analyzer.py` · 테스트: `tests/test_visual_analyzer.py`

## 사용
```
# 1) 초기 분석 → {name}_analysis.json + {name}_board.png
studio\.venv\Scripts\python.exe -m studio.blender_kit.visual_analyzer --input ref.png [--crop x,y,w,h] --out-dir D:\shorts_preview\...
# 2) 1:1 비교 → [원작 | 내 샷 | 깊이 비교 | 팔레트+수치 차이표] 1장 + JSON
studio\.venv\Scripts\python.exe -m studio.blender_kit.visual_analyzer --ref ref.png --cand out.png [--crop ..] [--cand-crop ..]
```
- `--crop x,y,w,h`: 화면녹화 레터박스·UI·자막이 섞인 참조는 **렌더 영역만** 잘라 분석(안 자르면 검정 34%가 팔레트 1위가 됨).
- 종료코드 3 = 깊이 모델·환경 없음(`[DEPTH_UNAVAILABLE]`). **다른 방식으로 대체하지 않고 중단**(no_substitution). `--no-depth` 를 명시한 때만 깊이를 건너뛰며 JSON 에 `skipped` 로 남는다.

## 측정 6종
| # | 항목 | 방법 | JSON 키 |
|---|---|---|---|
|1|해상도·선명도|W×H·종횡비·Laplacian variance(긴 변 1280 정규화)|`resolution`|
|2|구조·구도|Canny 엣지 밀도·중앙1/3 집중·삼분할 교차점 비율, 비교 시 SSIM|`structure`, `compare.ssim`|
|3|입체감·원근감|Depth Anything V2 Small → 전/중/원경 비율·16빈 히스토그램·히트맵|`depth`|
|4|채도·명암|HSV 평균/표준편차, 과노출(V>245)·암부(V<15)|`tone`|
|5|색 팔레트|K-means(Lab) 5색 HEX+점유율, 비교 시 CIEDE2000 ΔE(헝가리안 매칭, 점유율 가중)|`palette`, `compare.palette_delta_e2000`|
|6|시선·대비|로컬 콘트라스트·밝기/대비 중심 좌표·피크|`attention`|

## 깊이 모델 설치 (최초 1회, 이미 됨)
- 모델: `depth-anything/Depth-Anything-V2-Small-hf` (Apache-2.0, ~100MB) → `models_depth/Depth-Anything-V2-Small-hf/` (gitignore).
- 추론은 torch+transformers 가 있는 **별도 파이썬 프로세스**(기본 `tts_venv`, 읽기 전용 사용·패키지 설치 없음)에서 돈다. studio venv 에는 torch 를 넣지 않는다.
- 바꾸려면 `VISUAL_ANALYZER_DEPTH_PYTHON`, `VISUAL_ANALYZER_DEPTH_MODEL` 환경변수 또는 `--depth-python/--depth-model`.
- 깊이는 **상대 깊이**(0=원경, 1=근경)이므로 같은 이미지 안 층 비교·ref/cand 형태 비교에만 쓴다(절대 거리 아님).

## 읽는 법 (전략 시사점)
- ΔE2000: <5 거의 같음 · 5~15 눈에 띔 · >20 다른 색. SSIM 은 구도가 같을 때만 의미 있음(구도 다르면 0.3 이하가 정상).
- `depth_corr` 가 낮으면 전/중/원 배치 자체가 다름 → 소품 배치·카메라부터 고친다. 그다음 채도·명도, 마지막에 팔레트.
- 스모크: Froggie 원작 1:52 `D:\shorts_preview\visual_analyzer_smoke\`.
