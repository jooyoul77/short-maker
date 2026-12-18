# 건물 1동 Geometry Nodes 부품 조립 리포트

- 스크립트: `scripts/three3d_building_gn.py` (독립 실행, 기존 청사진·라이브 매크로 코드 무변경)
- 실행: `blender -b --factory-startup --python scripts/three3d_building_gn.py -- --out <dir> [--still] [--frames 120] [--samples 64] [--start N]`
- 환경: Blender 5.2.6, Cycles + OptiX(RTX 4070 SUPER), 1080×1920, 24fps 120프레임(5초), 64샘플+OptiX 디노이즈
- 산출물: `docs/reports/building_gn/` — `building_still_f0001/f0060/f0120.png`, `building_5s.mp4`, `building_gn.blend`

## 부품 (GN 그룹)
| 부품 | 그룹 | 내용 |
|---|---|---|
| 창틀·창대·유리·층 띠·실외기·상가 | `GN_Facade`, `GN_Facade_Side` | 격자 점→창 인스턴스, 22% 무작위 실외기 |
| 기단 | `GN_Plinth` | 2단 기단+출입 계단 |
| 난간 | `GN_Railing` | 곡선 리샘플→기둥 인스턴스+상하 레일 |
| 옥탑 | `GN_Rooftop` | 계단실·출입문·물탱크·환기구 |

## 재질
- 유리: 반사(낮은 거칠기), 빗물 자국이 닿는 곳은 거칠기↑, 창마다 Object Info Random 으로 켜짐/꺼짐·밝기·따뜻한/차가운 색 변주
- 콘크리트: 세로로 늘인 노이즈 빗물 자국(어두움+젖은 부분 거칠기↓)+미세 요철
- 젖은 아스팔트 바닥, 해질녘 그라디언트 하늘+낮은 태양광

## 판정: 도입부 수준 미달 (솔직한 평가)
- 합격: 부품 조립 구조·창마다 다른 밝기·빗물 자국·유리 반사는 동작.
- 미달: 벽이 단색 갈색이라 평면적, 유리 반사 상(주변 건물)이 약함, 도시 맥락이 없어 모형 같음, 마지막 프레임은 정면 고정이라 밋밋함, 지면 반사가 흐릿함.
- 다음: 외벽 PBR 텍스처(`acg_Facade017`) 적용, 주변 건물 반사 소재 강화, 카메라 앵글 유지(측면 3/4), 샘플 128로 상향.
- 도시 전체 복제는 하지 않음(요청대로 1동 먼저).
