# 451 - 여의도 룩데브 1단계 `yeouido_canyon_day_pbr_v1` (중립광 / 발광 0 / 건물별 실사 PBR)

- 실행: 2026-12-18T22:41:45+09:00 · 소요 274.4 s · 전체 OK
- 분석표: `docs/reports/451_yeouido_building_textures.md`
- 조명: 월드 `#F4F6FA` strength 1.0 + 중립 흰 태양 1개(1.2 W/m2, 각도 1.5도, 그림자 ON). 창 발광·가로등·네온·노을·Bloom·헤이즈 없음. AgX / look None / exposure 0.0.

## 검증

| 항목 | 결과 | 비고 |
|---|---|---|
| 파일 설치 | OK | 36 files |
| test_block | OK | blocks 54, checks 55, failed 0 |
| test_bridge | OK | passed 37 / failed 0 |
| recipe_smoke `yeouido_canyon_day_pbr_v1` | OK | passed 20 / failed 0, commands 87/87, objects 89 |
| recipe_smoke `yeouido_canyon_night_v1` | OK | passed 20 / failed 0, commands 82/82, objects 152 |
| recipe_smoke `yeouido_canyon_clay_v2` | OK | passed 20 / failed 0, commands 44/44, objects 82 |
| recipe_smoke `yeouido_canyon_clay_v1` | OK | passed 20 / failed 0, commands 35/35, objects 62 |
| EEVEE 스틸 3장 (f1/f75/f150, 1080x1920) | OK | yeouido_canyon_day_pbr_v1_f0001.png (2381175 B, luma=0.36922), yeouido_canyon_day_pbr_v1_f0075.png (2379671 B, luma=0.36898), yeouido_canyon_day_pbr_v1_f0150.png (2381482 B, luma=0.36869) |
| 5초 MP4 (1-150f) | OK | frames 150, 540x960, fps 30/1, 142288 B, h264 |
| 카메라 `cam_low` 스틸+3초 클립 | OK | stills yeouido_canyon_day_pbr_cam_low_f0045.png, mp4 109348 B, 540 |
| 카메라 `cam_reverse` 스틸+3초 클립 | OK | stills yeouido_canyon_day_pbr_cam_reverse_f0045.png, mp4 109308 B, 540 |

## #455 보정 요약

- 건물: curtain/parc1 유리 `#13242E~#1E2C3A`(IFC·신축)/`#1B3E5E~#2C6B8F`(파크원), roughness 0.06, metallic 0.25, IOR 1.52, coat 0.4, Transmission 0.4(Raytraced), Facade 텍스처 채도 0.15·facade_mix 0.12·청회색 tint `#8FA3B8`, 멀리언/스팬드럴 무광 알루미늄 `#9AA4AE`. stone: 중성 회색 + 창 둘레 reveal 어두운 띠.
- EEVEE(s3.canyon_day_eevee): Raytracing ON, Fast GI = GLOBAL_ILLUMINATION(ray 4 / step 12), TAA 128 samples, Shadow Rays 2 / Steps 8, 유리 `use_raytrace_refraction` ON.
- 도로(s1.canyon_day_details): 황색 중앙선·흰 점선(3m/5m)·가장자리선·정지선·방향 화살표·사선, 4구 신호등+보행자 신호, 가로등 LED 헤드(발광 0), 은행나무 수관 높이 ~9m, 연석 `#9A9C9E`.

## 건물별 재질 (s2.canyon_day_facade)

| macro | mode | 벽색 | 유리색 | 벽 rough/metal | 유리 rough/metal/IOR | 텍스처 | maps |
|---|---|---|---|---|---|---|---|
| backdrop_stone | stone | #7E8794 | #2A3846 | 0.78/0.0 | 0.1/0.15/1.52 | acg_Facade006_2K-JPG | procedural_windows,color,roughness,normal |
| bld_l1_stone | stone | #8C8A84 | #0A1420 | 0.78/0.0 | 0.12/0.1/1.52 | acg_Facade001_2K-JPG | procedural_windows,color,roughness,normal |
| bld_l2_glass | parc1 | #6E7882 | #1B3E5E | 0.55/0.3 | 0.06/0.25/1.52 | acg_Facade017_2K-JPG | procedural_windows,color,roughness,normal |
| bld_l3_stone | stone | #6A707C | #0A1420 | 0.78/0.0 | 0.12/0.1/1.52 | acg_Facade006_2K-JPG | procedural_windows,color,roughness,normal |
| bld_l4_glass | curtain | #6E7882 | #172A36 | 0.55/0.3 | 0.06/0.25/1.52 | acg_Facade021A_2K-JPG | procedural_windows,color,roughness,normal |
| bld_r1_glass | curtain | #6E7882 | #13242E | 0.55/0.3 | 0.06/0.25/1.52 | acg_Facade018A_2K-JPG | procedural_windows,color,roughness,normal |
| bld_r2_glass | curtain | #CACAC4 | #253640 | 0.45/0.1 | 0.06/0.25/1.52 | acg_Facade009_2K-JPG | procedural_windows,color,roughness,normal |
| bld_r3_glass | curtain | #6E7882 | #13242E | 0.55/0.3 | 0.06/0.25/1.52 | acg_Facade021A_2K-JPG | procedural_windows,color,roughness,normal |
| bld_r4_glass | curtain | #6E7882 | #1B2D3B | 0.55/0.3 | 0.06/0.25/1.52 | acg_Facade018A_2K-JPG | procedural_windows,color,roughness,normal |
| far_c_gold | curtain | #6E6648 | #9A8450 | 0.5/0.4 | 0.12/0.35/1.52 | acg_Facade001_2K-JPG | procedural_windows,color,roughness,normal |
| far_glass | curtain | #6E7A88 | #2A3A4C | 0.6/0.1 | 0.1/0.2/1.52 | acg_Facade006_2K-JPG | procedural_windows,color,roughness,normal |
| podium_stone | podium | #2E3034 | #1D3040 | 0.55/0.05 | 0.05/0.1/1.52 | ph_slate_floor_2K | procedural_windows,color,roughness,normal |

- 발광 노드는 만들지 않았고 Emission Strength 는 0 이다(블록 코드 기준).
- warnings: 0 · 외부 이미지: 30

