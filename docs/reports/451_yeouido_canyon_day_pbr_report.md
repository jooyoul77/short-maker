# 451 - 여의도 룩데브 1단계 `yeouido_canyon_day_pbr_v1` (중립광 / 발광 0 / 건물별 실사 PBR)

- 실행: 2026-12-18T22:22:54+09:00 · 소요 72.8 s · 전체 OK
- 분석표: `docs/reports/451_yeouido_building_textures.md`
- 조명: 월드 `#F4F6FA` strength 1.0 + 중립 흰 태양 1개(1.2 W/m2, 각도 1.5도, 그림자 ON). 창 발광·가로등·네온·노을·Bloom·헤이즈 없음. AgX / look None / exposure 0.0.

## 검증

| 항목 | 결과 | 비고 |
|---|---|---|
| 파일 설치 | OK | 34 files |
| test_block | OK | blocks 52, checks 53, failed 0 |
| test_bridge | OK | passed 37 / failed 0 |
| recipe_smoke `yeouido_canyon_day_pbr_v1` | OK | passed 20 / failed 0, commands 71/71, objects 81 |
| recipe_smoke `yeouido_canyon_night_v1` | OK | passed 20 / failed 0, commands 82/82, objects 152 |
| recipe_smoke `yeouido_canyon_clay_v2` | OK | passed 20 / failed 0, commands 44/44, objects 82 |
| recipe_smoke `yeouido_canyon_clay_v1` | OK | passed 20 / failed 0, commands 35/35, objects 62 |
| EEVEE 스틸 3장 (f1/f75/f150, 1080x1920) | OK | yeouido_canyon_day_pbr_v1_f0001.png (2714356 B, luma=0.37771), yeouido_canyon_day_pbr_v1_f0075.png (2714198 B, luma=0.3774), yeouido_canyon_day_pbr_v1_f0150.png (2713245 B, luma=0.37709) |
| 5초 MP4 (1-150f) | OK | frames 150, 540x960, fps 30/1, 195399 B, h264 |

## 건물별 재질 (s2.canyon_day_facade)

| macro | mode | 벽색 | 유리색 | 벽 rough/metal | 유리 rough/metal/IOR | 텍스처 | maps |
|---|---|---|---|---|---|---|---|
| backdrop_stone | stone | #9C8068 | #1D3040 | 0.78/0.0 | 0.1/0.15/1.52 | acg_Facade006_2K-JPG | procedural_windows,color,roughness,normal |
| bld_l1_stone | stone | #8C8A84 | #060D1C | 0.78/0.0 | 0.1/0.1/1.52 | acg_Facade001_2K-JPG | procedural_windows,color,roughness,normal |
| bld_l2_glass | parc1 | #2A3844 | #1E5C86 | 0.45/0.5 | 0.07/0.15/1.52 | acg_Facade017_2K-JPG | procedural_windows,color,roughness,normal |
| bld_l3_stone | stone | #6A707C | #060D1C | 0.78/0.0 | 0.1/0.1/1.52 | acg_Facade006_2K-JPG | procedural_windows,color,roughness,normal |
| bld_l4_glass | curtain | #3A4A55 | #253640 | 0.4/0.55 | 0.06/0.15/1.52 | acg_Facade021A_2K-JPG | procedural_windows,color,roughness,normal |
| bld_r1_glass | curtain | #59323A | #1E2C3A | 0.4/0.3 | 0.06/0.15/1.52 | acg_Facade018A_2K-JPG | procedural_windows,color,roughness,normal |
| bld_r2_glass | curtain | #CACAC4 | #253640 | 0.45/0.1 | 0.08/0.1/1.52 | acg_Facade009_2K-JPG | procedural_windows,color,roughness,normal |
| bld_r3_glass | curtain | #2A3844 | #06213A | 0.4/0.55 | 0.06/0.15/1.52 | acg_Facade021A_2K-JPG | procedural_windows,color,roughness,normal |
| bld_r4_glass | curtain | #8A949E | #2A3C4C | 0.4/0.55 | 0.06/0.15/1.52 | acg_Facade018A_2K-JPG | procedural_windows,color,roughness,normal |
| far_c_gold | curtain | #8A7A4C | #B79A52 | 0.5/0.5 | 0.12/0.45/1.52 | acg_Facade001_2K-JPG | procedural_windows,color,roughness,normal |
| far_glass | curtain | #6C7480 | #2C3E52 | 0.6/0.1 | 0.1/0.2/1.52 | acg_Facade006_2K-JPG | procedural_windows,color,roughness,normal |
| podium_stone | podium | #3A3C42 | #1D3040 | 0.55/0.05 | 0.05/0.1/1.52 | ph_slate_floor_2K | procedural_windows,color,roughness,normal |

- 발광 노드는 만들지 않았고 Emission Strength 는 0 이다(블록 코드 기준).
- warnings: 0 · 외부 이미지: 34

