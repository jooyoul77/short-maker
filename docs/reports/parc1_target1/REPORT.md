# 타겟 1호기 — 여의도 파크원 타워1 (1층 코너·로비 기단 ~ X-브레이스 메가프레임)

## 산출물
- `still_A_lobby_corner.png` — 로비·기단·X-브레이스 하부 코너 (3/4 대각선, 1080x1920)
- `still_B_tower_corner.png` — 타워 전체 3/4 코너
- `parc1_target1_3s.mp4` — A→B 카메라 이동 72프레임 / 24fps = 3.0초 (H.264)
- `spec_check.json` — 규격 점검 수치

## 제작
- 스크립트 `scripts/three3d_parc1_target1.py` (독립. 기존 clay/night/day_pbr/building_gn·쇼츠 코드 무수정)
- 부품 조립: Geometry Nodes (면 4개 층 모듈, X-브레이스, 로비, 기단, 난간, 옥탑) + 내부 차단 큐브(외곽 1.0 m 안쪽)
- 커튼월 유리: 50:50 Metallic+Transparent + 노이즈 범프. 딥레드 메가프레임은 PaintedMetal004 기반
- 렌더: Blender 5.2.6, Cycles + OptiX(RTX 4070 SUPER), 128샘플, OptiX 디노이저, AgX
- 카메라: 정면 1점 투시 없음. 모서리 기준 방위각 40°/46° — 정면(-Y)·좌측(-X) 두 면이 동시에 보임
- 신규 CC0 PBR(PaintedMetal004, Facade022A~025A, Concrete034/036/046, Tiles138)은 `D:\tools\3d-studio\assets\` 에 받아 카탈로그에 반영함(자산은 커밋 안 함)
- 이번 수정: Blender 5.x 에서 `ResampleCurve.mode` 속성이 없어져 난간 노드가 죽던 것을 `inputs["Mode"]` 로 고침

## 3D_BUILDING_SPEC 점검
| 항목 | 결과 |
|---|---|
| 창 비율 | 1.9 x 2.85 = 1 : 1.5 |
| 창 면적비 | 정면 0.453 / 측면 0.405 |
| 창 오목 / 모서리 여백 | 0.20 m / 2.0 m |
| 높이 | 44.2 m (로비 4.6 + 12층 x 3.3) |
| Apply Scale | 전 오브젝트 스케일 1.0 (위반 0) |
| 법선 바깥향 | 89.43 % (8479/9481면) — 섬 무게중심 휴리스틱이라 오목 부품(창틀·브레이스 교차부)이 낮게 잡힘. 렌더상 뒤집힌 면 얼룩은 없음 |
| 이중정점 | 점검용 복사본에서 2124개 검출(병합은 복사본에만 적용, 원본 GN 출력엔 미적용). 겹침 부품 경계에서 나오며 렌더 결함은 없음 |

## 한계
- 법선 100 % 미달, 이중정점은 점검만 했고 모델에는 반영하지 않았다. 규격 완전 충족은 후속에서 부품별 병합 처리가 필요.
- 지형·Gorani 데이터·원본 `.blend` 는 사용·커밋하지 않았다.
