# 451 - 여의도 룩데브 1단계 `yeouido_canyon_day_pbr_v1` (중립광 / 발광 0 / 건물별 실사 PBR)

- 실행: 2026-12-18T22:55:32+09:00 · 소요 282.4 s · 전체 OK
- 분석표: `docs/reports/451_yeouido_building_textures.md`
- 조명: 월드 `#F4F6FA` strength 1.0 + 중립 흰 태양 1개(1.2 W/m2, 각도 1.5도, 그림자 ON). 창 발광·가로등·네온·노을·Bloom·헤이즈 없음. AgX / look None / exposure 0.0.

## 검증

| 항목 | 결과 | 비고 |
|---|---|---|
| 파일 설치 | OK | 36 files |
| test_block | OK | blocks 54, checks 55, failed 0 |
| test_bridge | OK | passed 37 / failed 0 |
| recipe_smoke `yeouido_canyon_day_pbr_v1` | OK | passed 20 / failed 0, commands 88/88, objects 89 |
| recipe_smoke `yeouido_canyon_night_v1` | OK | passed 20 / failed 0, commands 82/82, objects 152 |
| recipe_smoke `yeouido_canyon_clay_v2` | OK | passed 20 / failed 0, commands 44/44, objects 82 |
| recipe_smoke `yeouido_canyon_clay_v1` | OK | passed 20 / failed 0, commands 35/35, objects 62 |
| EEVEE 스틸 3장 (f1/f75/f150, 1080x1920) | OK | yeouido_canyon_day_pbr_v1_f0001.png (2442215 B, luma=0.32963), yeouido_canyon_day_pbr_v1_f0075.png (2440176 B, luma=0.3294), yeouido_canyon_day_pbr_v1_f0150.png (2441089 B, luma=0.3291) |
| 5초 MP4 (1-150f) | OK | frames 150, 540x960, fps 30/1, 153824 B, h264 |
| 카메라 `cam_low` 스틸+3초 클립 | OK | stills yeouido_canyon_day_pbr_cam_low_f0045.png, mp4 116402 B, 540 |
| 카메라 `cam_reverse` 스틸+3초 클립 | OK | stills yeouido_canyon_day_pbr_cam_reverse_f0045.png, mp4 116106 B, 540 |

## #455 보정 요약

- 건물(#456): 파크원 프레임 딥레드 `#6B1420`(metallic 0.8, roughness 0.35) + 청록 유리 `#1B3E5E~#2C6B8F`. 신축 커튼월 유리 `#13242E~#1E2C3A`(roughness 0.04, metallic 0.35, Raytraced Transmission 0.4, 패널 톤 변화 0.85) + 무광 알루미늄 `#9AA4AE`. 구축 오피스 stone 베이지/회색 화강암 `#9C9482`/`#8C8A84` + 어두운 창 `#0A1420` reveal. Facade facade_mix 0.4·normal 0.9·회청 tint. 가로수 전부 은행잎 재질(`*trees*` 와일드카드), 배경 매스 좌 청록유리/우 따뜻한 벽돌.

- EEVEE(s3.canyon_day_eevee): Raytracing ON, Fast GI = GLOBAL_ILLUMINATION(ray 4 / step 12), TAA 128 samples, Shadow Rays 2 / Steps 8, 유리 `use_raytrace_refraction` ON.
- 도로(s1.canyon_day_details): 황색 중앙선·흰 점선(3m/5m)·가장자리선·정지선·방향 화살표·사선, 4구 신호등+보행자 신호, 가로등 LED 헤드(발광 0), 은행나무 수관 높이 ~9m, 연석 `#9A9C9E`.

## 건물별 재질 (s2.canyon_day_facade)

| macro | mode | 벽색 | 유리색 | 벽 rough/metal | 유리 rough/metal/IOR | 텍스처 | maps |
|---|---|---|---|---|---|---|---|
| backdrop_stone_l | stone | #7E8794 | #1F4A55 | 0.78/0.0 | 0.1/0.15/1.52 | acg_Facade006_2K-JPG | procedural_windows,color,roughness,normal |
| backdrop_stone_r | stone | #85746A | #26343F | 0.78/0.0 | 0.1/0.15/1.52 | acg_Facade006_2K-JPG | procedural_windows,color,roughness,normal |
| bld_l1_stone | stone | #9C9482 | #0A1420 | 0.78/0.0 | 0.12/0.1/1.52 | acg_Facade001_2K-JPG | procedural_windows,color,roughness,normal |
| bld_l2_glass | parc1 | #7C8791 | #1B3E5E | 0.55/0.3 | 0.06/0.3/1.52 | acg_Facade017_2K-JPG | procedural_windows,color,roughness,normal |
| bld_l3_stone | stone | #8C8A84 | #0A1420 | 0.78/0.0 | 0.12/0.1/1.52 | acg_Facade006_2K-JPG | procedural_windows,color,roughness,normal |
| bld_l4_glass | curtain | #9AA4AE | #162A34 | 0.5/0.4 | 0.04/0.35/1.52 | acg_Facade021A_2K-JPG | procedural_windows,color,roughness,normal |
| bld_r1_glass | curtain | #9AA4AE | #13242E | 0.5/0.4 | 0.04/0.35/1.52 | acg_Facade018A_2K-JPG | procedural_windows,color,roughness,normal |
| bld_r2_glass | curtain | #CACAC4 | #1F4A52 | 0.45/0.1 | 0.04/0.3/1.52 | acg_Facade009_2K-JPG | procedural_windows,color,roughness,normal |
| bld_r3_glass | curtain | #9AA4AE | #13242E | 0.5/0.4 | 0.04/0.35/1.52 | acg_Facade021A_2K-JPG | procedural_windows,color,roughness,normal |
| bld_r4_glass | curtain | #9AA4AE | #1A2E3A | 0.5/0.4 | 0.04/0.35/1.52 | acg_Facade018A_2K-JPG | procedural_windows,color,roughness,normal |
| far_c_gold | curtain | #6E6648 | #9A8450 | 0.5/0.4 | 0.12/0.35/1.52 | acg_Facade001_2K-JPG | procedural_windows,color,roughness,normal |
| far_glass | curtain | #6E7A88 | #2A3A4C | 0.6/0.1 | 0.1/0.2/1.52 | acg_Facade006_2K-JPG | procedural_windows,color,roughness,normal |
| podium_stone | podium | #1E2022 | #1D3040 | 0.55/0.05 | 0.04/0.1/1.52 | ph_slate_floor_2K | procedural_windows,color,roughness,normal |

- 발광 노드는 만들지 않았고 Emission Strength 는 0 이다(블록 코드 기준).
- warnings: 0 · 외부 이미지: 30

