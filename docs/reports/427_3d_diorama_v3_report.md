# 427 3D 디오라마 v3 실측 렌더·검수 보고서

1. **성공**: 150프레임 전부 렌더(중앙값 0.348s/프레임, 총 56.4s, 30분 상한 대비 약 3%). QC_RESULT ok=true.
2. 알파 테두리 후광 0, 안전영역 침범 0px, 연속성 identical_consecutive 0.
3. v3 기능(DOF·SPOT 2종·창문 Emission·팝핑 3·화살표·동전·프로시저럴 13종) 전부 통과. 미리보기 MP4 5.0초 OK.

## 1. HEAD
- 시작 668d8ef / 끝(보고서 커밋 전) 668d8ef. 인터프리터: studio/.venv python (numpy 2.5.5, PIL 13.0.0). ffmpeg/ffprobe 9.1 있음.

## 2. 렌더
| 항목 | 값 |
|---|---|
| RC / ok | 0 / true |
| engine / samples | BLENDER_EEVEE / 32 |
| view_transform | Standard (sRGB) |
| stats | count 150, min 0.316, median 0.348, mean 0.376, p95 0.400, max 3.448(1프레임 셰이더 컴파일), total 56.383s |
| wall(manifest seconds) | 56.95s, over_budget 없음 |

## 3. 카메라·DOF
- distance 13.7035, azimuth 28.5 -> 35.5, elevation 30.0, focal 42mm, lens_shift (-0.0049, 0.0237)
- projected_bbox_px [63, 639, 1020, 1495], inside_subject_window true, safety_shrinks 1
- DOF: use_dof true, aperture_fstop 0.1, blades 6, focus_distance 13.3141, bokeh_max_size 72, focus_point_world (0.42,-0.22,0.62), focus_frame 76

## 4. v3 업그레이드 실측값
- lights: light_key_spot SPOT 3000W (1.0,0.8,0.58) / light_fill_cool AREA 110W / light_rim_cool SPOT 1600W / light_house_glow POINT 20W
- bar_pop: rate_bar1 시작 9, rate_bar2 13, rate_bar3 17 (키 0 -> 1.15 -> 1.08 -> 1.0)
- rate_arrow: 시작 27, z 0.9401 -> 1.5101 -> 1.4401
- red_arrow: 45~83프레임, 1.92 -> 1.36 -> 1.44 -> 1.34 -> 1.305 -> 1.36 -> 1.34 (바운스)
- house_squash: scale.z 1.0 -> 0.985 -> 0.968(73프레임) -> 1.0
- coins: 3개, spin 52 / -44 / 58도, wobble 4~4.5도
- window_emission: #ffb84d, 57 -> 83프레임 0 -> 1, 집 글로우 0 -> 20W
- procedural_materials 13종: m_accent, m_alert, m_bank, m_bank_light, m_charcoal, m_factory, m_factory_light, m_island_side, m_island_soil, m_island_top, m_road, m_roof, m_wall

## 5. 장면
- 오브제 14개: island 24, bank 644, rate_bar1~3 각 12, rate_arrow 110, house 54, house_arrow 110, factory 1232, factory_weight 24, coin1~3 각 108, road 12 (삼각형). 사람 캐릭터 0. procedural_material_count 13.

## 6. 검수 (diorama_v3_qc.json)
- 프레임 150장 연속(1~150), 1080x1920 RGBA
- edge_vs_opaque_ratio: f1 0.9464 / f76 0.9575 / f150 0.9577 (straight alpha)
- 후광: 흰/검 배경 ring 불량 픽셀 0 (f1, f76, f150)
- 안전영역 띠(progress_bar, kicker, headline, chiron, ticker) 알파 픽셀 전부 0, bands_total_in 0
- continuity: pairs 149, identical_consecutive 0, min 0.004, max 0.246, median 0.078, max_over_median 3.15, first 0.0087, last 0.004
- v3_features ok=true (dof, warm_key_spot, cool_rim_spot, window emission, bar_pop 3, rate_arrow, red_arrow, house_squash, coin 3, 프로시저럴 13)
- MP4 ffprobe: 1080x1920, 30fps, 5.0s, yuv420p, 150프레임, 364524 bytes

## 7. 드라이브 업로드 (G:\내 드라이브\shorts-queue\3d_exp\v3)
preview.mp4 364524 / grid.png 747230 / safety.png 447155 / manifest.json 32297 / qc.json 8902 /
frame0001 1081209 / frame0026 1099952 / frame0044 1113624 / frame0060 1111453 / frame0075 1114396 / frame0095 1117004 / frame0150 1111618 (12개, 전부 diorama_v3_ 접두).

## 8. 오류/경고
- errors [], warnings [] (manifest·QC 모두). 눈으로 보는 검수는 금떵이·주열님 몫.

## 9. 다음 단계
- 이 컷을 StoryGenNews 슬롯에 얹어 자막과 실제 합성하는 1편.

RESULT {"ok":true,"frames150":true,"edge_ok":true,"bands_px":0,"median_s":0.348,"total_s":56.383,"continuity_identical":0,"dof_ok":true,"mp4_ok":true}
