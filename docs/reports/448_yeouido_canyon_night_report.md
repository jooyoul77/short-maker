# 448 — 여의도 빌딩 협곡 2단계 야경(`yeouido_canyon_night_v1`): 텍스처·발광·차량 불빛·Max Hay 레이어

- 결과: **성공**
- 시각: 2026-12-18T21:58:34+09:00 (KST) · 소요: 96.9초
- studio: `D:\tools\3d-studio`
- blender: `D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe`
- recipe: `yeouido_canyon_night_v1` (4개 브리지 단계 · 82개 명령)
- 관전 순서: ① v2 클레이 배치 36명령(도로·광장·빌딩 8동·옥상·스카이라인) + 야경 발광 지오메트리(가로등 전구판·차량 헤드/테일램프 자식 오브젝트·옥상 간판 패널) → ② 야경 재질 31명령(파크원 딥 레드 외골격, 커튼월 유리 + Facade* PBR/발광 맵 + 창문 격자, 젖은 아스팔트·차선·가로등·간판·차량 도색) → ③ 노을/야경 하늘·태양 3종·가로등 포인트 라이트 30개·볼륨 헤이즈·EEVEE·Bloom 컴포지터 → ④ 저앵글 30.5mm 협곡 카메라·150프레임(5초)

## 1. 단계 요약

| 단계 | 결과 | 핵심 수치 |
|---|---|---|
| 번들 복사 | OK | 32 files, sha match=True |
| extension 재설치 (GUI용 api.py) | OK | zip 35835 bytes, installed=True |
| driver 점검 | OK | list=True dry_run=True doctor=True |
| test_block (headless) | OK | blocks 50, checks 51, failed 0 |
| test_bridge (headless) | OK | passed 37 / failed 0 |
| recipe_smoke `yeouido_canyon_night_v1` | OK | passed 20 / failed 0, commands 82/82, objects 152, materials 49 |
| recipe_smoke `yeouido_canyon_clay_v2` (v2 호환) | OK | passed 20 / failed 0, commands 44/44, objects 82 |
| recipe_smoke `yeouido_canyon_clay_v1` (v1 호환) | OK | passed 20 / failed 0, commands 35/35, objects 62 |
| EEVEE 야경 스틸 3장 (1080×1920, f1/f75/f150) | OK | yeouido_canyon_night_v1_f0001.png (2522898 B, luma=0.11846, size=[1080, 1920]), yeouido_canyon_night_v1_f0075.png (2521072 B, luma=0.11829, size=[1080, 1920]), yeouido_canyon_night_v1_f0150.png (2520597 B, luma=0.11806, size=[1080, 1920]) |
| 5초 차량 불빛 주행 MP4 (1-150f, 30fps) | OK | frames 150, yeouido_canyon_night_5s.mp4, 540×960, fps 30/1, duration 5.000000s, 216672 B, h264 |
| GUI 스모크 (`run_recipe --all` + 카메라뷰 + `system.play`) | OK | rc=0, 26.84s, view_ok=True, play_ok=True |

## 2. 2단계 야경 구현 내용

### ① 파크원(L2) 딥 레드 메탈릭 외곽 프레임 + 어두운 유리

- `bld_l2_frame` → `s2.canyon_night_surface`(Max Hay 레이어): base #5E0E1B · metallic 0.8 · roughness 0.34(변조 ±0.14) · 그라임 0.42 · AO 0.62 · bump 0.06 · coat 0.2 → 재질 MAT_bld_l2_frame_red
- `bld_l2_core` → `s2.canyon_night_facade`: base #0A1122 · metallic 0.72 · roughness 0.13 · lit_ratio 0.24 · 창문 발광 3.4 · 창 격자 2.7×4.4 m · asset acg_Facade009_2K-JPG · maps ['procedural_windows', 'color', 'roughness', 'metalness', 'normal', 'emission']

### ② 주변 빌딩·스카이라인 유리 + 창문 발광 + Facade* PBR

| macro | 대상 | asset | maps | lit_ratio | emission |
|---|---|---|---|---|---|
| `bld_l1_glass` | bld_l1_core | acg_Facade017_2K-JPG | procedural_windows, color, roughness, normal, emission | 0.34 | 2.9 |
| `bld_r1_glass` | bld_r1_core | acg_Facade018A_2K-JPG | procedural_windows, color, roughness, metalness, normal, emission | 0.34 | 3.2 |
| `bld_l2_glass` | bld_l2_core | acg_Facade009_2K-JPG | procedural_windows, color, roughness, metalness, normal, emission | 0.24 | 3.4 |
| `bld_r2_glass` | bld_r2_core | acg_Facade021A_2K-JPG | procedural_windows, color, roughness, metalness, normal, emission | 0.3 | 2.9 |
| `bld_l3_glass` | bld_l3_core | acg_Facade006_2K-JPG | procedural_windows, color, roughness, metalness, normal | 0.36 | 3.0 |
| `bld_r3_glass` | bld_r3_core | acg_Facade009_2K-JPG | procedural_windows, color, roughness, metalness, normal, emission | 0.3 | 2.6 |
| `bld_l4_glass` | bld_l4_core | acg_Facade001_2K-JPG | procedural_windows, color, roughness, metalness, normal | 0.32 | 2.9 |
| `bld_r4_glass` | bld_r4_core | acg_Facade017_2K-JPG | procedural_windows, color, roughness, normal, emission | 0.3 | 2.8 |
| `far_glass` | far_a_core, far_b_core, far_c_core, far_d_core, far_e_core, far_f_core, far_g_core | procedural(폴백/절차) | procedural_windows | 0.22 | 2.4 |
| `backdrop_glass` | backdrop_l, backdrop_r | procedural(폴백/절차) | procedural_windows | 0.2 | 2.2 |
| `podium_glass` | plaza_l_podium, plaza_r_podium | procedural(폴백/절차) | procedural_windows | 0.5 | 2.6 |

- 창문 발광: 월드 좌표 기반 격자(벽면 노멀 방향으로 수평축 선택, v=높이) + 셀별 WhiteNoise 점등 비율 + 따뜻한 주황(#FFAE52)→노랑(#FFD792)→쿨 화이트(#D2E0FF) 색 램프. Facade* 텍스처가 있으면 색·조도·금속·노멀·발광 맵을 박스 투영으로 겹치고 그 위에 Noise 그라임·AO·조도 노이즈 레이어를 씌운다.

### ③ 도로·보도·가로수·가로등·상가/상부 간판

| macro | 대상 | 재질 | base | asset | maps |
|---|---|---|---|---|---|
| `road_wet` | street_road | MAT_road_wet | #11151C | acg_Asphalt033_2K-JPG | procedural, color, roughness, normal |
| `road_marks` | street_road_marks | MAT_road_marks | #E6E1D2 | - | procedural, emission |
| `crosswalk` | street_crosswalk | MAT_crosswalk | #EFEADD | - | procedural, emission |
| `median_curb` | street_median | MAT_median_curb | #262A31 | - | procedural |
| `sidewalk` | street_sidewalk | MAT_sidewalk | #2C3038 | ph_slab_tiles_2K | procedural, color, roughness, normal |
| `street_lamps` | street_lamps | MAT_street_lamps | #1A1E24 | - | procedural |
| `ground_dark` | ground, ground_far | MAT_ground_dark | #0B0E13 | - | procedural |
| `plaza_slabs` | plaza_l_plaza, plaza_r_plaza | MAT_plaza_slabs | #30333A | ph_slab_tiles_2K | procedural, color, roughness, normal |
| `trees_night` | plaza_l_trees, plaza_r_trees, street_median_trees, street_sidewalk_trees | MAT_trees_night | #0F2C1D | - | procedural |
| `roofs` | roof_l1_roof, roof_l2_roof, roof_l3_roof, roof_l4_roof 외 7 | MAT_roofs | #262C36 | - | procedural |
| `bld_l2_frame_red` | bld_l2_frame | MAT_bld_l2_frame_red | #5E0E1B | - | procedural |
| `bld_frames_concrete` | bld_l1_frame, bld_r1_frame, bld_r2_frame, bld_l3_frame 외 3 | MAT_bld_frames_concrete | #39404C | ph_concrete_floor_worn_001_2K | procedural, color, roughness, normal |
| `far_frames` | far_a_frame, far_b_frame, far_c_frame, far_d_frame 외 3 | MAT_far_frames | #1E2532 | - | procedural |
| `shop_signs_l` | plaza_l_signs | MAT_shop_signs_l | #1A140C | - | procedural, emission |
| `shop_signs_r` | plaza_r_signs | MAT_shop_signs_r | #141821 | - | procedural, emission |
| `lamp_bulbs` | night_lamp_bulbs | MAT_lamp_bulbs | #FFC57A | - | procedural, emission |
| `car_headlights` | car_headlights_01, car_headlights_02, car_headlights_03, car_headlights_04 외 14 | MAT_car_headlights | #FFF8EC | - | procedural, emission |
| `car_taillights` | car_taillights_01, car_taillights_02, car_taillights_03, car_taillights_04 외 14 | MAT_car_taillights | #FF2A22 | - | procedural, emission |
| `roof_signs` | night_signs | MAT_roof_signs | #1B1510 | - | procedural, emission |

### ④ 차량 18대 도색 + 헤드라이트/테일램프

- `s2.canyon_night_cars`: 차량 18대 · kinds {'van': 3, 'sedan': 8, 'suv': 4, 'bus': 3} · 택시 4대 · 광택 도장(금속·코트)
  - `street_cars_01` van #E3E5E7
  - `street_cars_02` sedan #E6E8EC
  - `street_cars_03` suv #343A44
  - `street_cars_04` sedan #F2B41C (택시)
  - `street_cars_05` sedan #A9B2BC
  - `street_cars_06` bus #1F5FBF
  - `street_cars_07` bus #2E8B57
  - `street_cars_08` sedan #F2B41C (택시)
  - `street_cars_09` van #AEB4BA
  - `street_cars_10` van #D9DCDF
  - `street_cars_11` bus #C0392B
  - `street_cars_12` sedan #14171C
  - `street_cars_13` suv #D7DBDF
  - `street_cars_14` sedan #F2B41C (택시)
  - `street_cars_15` sedan #22406E
  - `street_cars_16` suv #1D2C4B
  - `street_cars_17` suv #4A3B2C
  - `street_cars_18` sedan #F2B41C (택시)
- `s1.canyon_night_glow`: 가로등 전구판 40개(night_lamp_bulbs) · 헤드라이트 자식 오브젝트 18개 · 테일램프 자식 오브젝트 18개 · 옥상 간판 발광 패널 9개
- 헤드라이트(백색 #FFF6E0, 55) / 테일램프(#FF1A12, 35) / 가로등 전구(#FFB45C, 22) / 간판(#FFC170, 4.2) — 차량 불빛 오브젝트는 `s1.canyon_street` 차량에 부모-자식으로 붙어 프레임 1→150 주행 키프레임을 그대로 따라 움직인다.

## 3. 하늘·조명·대기·컴포지터 (Covingsworth식 배경/조명 분리)

- `s3.canyon_night_sky`: zenith #030714 · mid #091632 · horizon #243A6B · sunset #E6803F(strength 1.5, power 5.0, band 0.22) · star 0.2 · camera_strength 1.0 · lighting #1B2F5C(strength 0.55)
- `s3.light` sun_key: SUN · energy_w 2.4000000953674316 · location [-75.0, -100.0, 65.0] · shadow True
- `s3.light` sun_moon: SUN · energy_w 1.399999976158142 · location [55.0, 95.0, 90.0] · shadow True
- `s3.light` sun_bounce: SUN · energy_w 0.6000000238418579 · location [0.0, 30.0, -40.0] · shadow False
- `s3.canyon_night_lights`: 포인트 라이트 30개 · 합계 22800.0 W · 컬렉션 LM_Stage3
- `s3.volume_fog` haze: center [0.0, 100.0, 70.0] · size [170.0, 200.0, 150.0] · density 0.006 · anisotropy 0.5
- `s3.eevee`: {"taa_render_samples": 48, "taa_samples": 16, "use_raytracing": true, "volumetric_samples": 32, "volumetric_tile_size": "8", "use_shadows": true, "use_volumetric_shadows": false, "volumetric_end": 450.0, "use_motion_blur": false, "engine": "BLENDER_EEVEE"}
- `s3.canyon_night_compositor`: Bloom · quality High · threshold 0.85 · strength 0.55 · size 0.55 · mode node_group
- `s3.color_management`: view_transform AgX · look AgX - Medium High Contrast · exposure 0.75 · gamma 1.0
- `s4.camera` cam_canyon: location [0.0, -200.0, 145.0] · lens 30.5 mm · scene_camera cam_canyon
- `s4.frame_range`: 1080×1920 · fps 30 · frames [1, 150] · film_transparent False · PNG RGB

## 4. 에셋 사용 현황 (recipe_smoke summary)

- assets_used: acg_Asphalt033_2K-JPG, acg_Facade001_2K-JPG, acg_Facade006_2K-JPG, acg_Facade009_2K-JPG, acg_Facade017_2K-JPG, acg_Facade018A_2K-JPG, acg_Facade021A_2K-JPG, ph_concrete_floor_worn_001_2K, ph_slab_tiles_2K
- external_images: 36 · missing_images: [] · warnings_count: 0

## 5. recipe_smoke 체크 — night (20/20 passed)

- [x] recipe_has_stages_1_4
- [x] stage1_all_succeeded
- [x] stage1_snapshot
- [x] stage2_all_succeeded
- [x] stage2_snapshot
- [x] stage3_all_succeeded
- [x] stage3_snapshot
- [x] stage4_all_succeeded
- [x] stage4_snapshot
- [x] scene_has_objects
- [x] scene_has_materials
- [x] contract_resolution
- [x] contract_fps
- [x] contract_frame_range
- [x] contract_film_transparent
- [x] camera_present
- [x] view_transform_agx
- [x] eevee_engine
- [x] external_images_resolve
- [x] stage_snapshots_readable

- stage durations(ms): {"1": {"total": 40, "ok": 40, "failed": 0, "duration_ms": 888}, "2": {"total": 31, "ok": 31, "failed": 0, "duration_ms": 845}, "3": {"total": 9, "ok": 9, "failed": 0, "duration_ms": 144}, "4": {"total": 2, "ok": 2, "failed": 0, "duration_ms": 35}}
- final snapshot: `D:\tools\3d-studio\live_macro_bridge\snapshots\s_smoke_yeouido_canyon_night_v1_20261218_215701\0086_S4_SUCCESS.blend`

## 6. 호환성 회귀 — v2 / v1 클레이 레시피 (20/20, 20/20 passed)

- `yeouido_canyon_clay_v2`: OK, commands 44/44, objects 82
- `yeouido_canyon_clay_v1`: OK, commands 35/35, objects 62

## 7. 스틸 (1080×1920 EEVEE, `render_background.py --background`)

- frame 1 → `docs/reports/448_yeouido_canyon_night_stills/yeouido_canyon_night_v1_f0001.png` (2522898 bytes, sha256 fb3c2dad026c2a67…, luma=0.11846, size=[1080, 1920])
- frame 75 → `docs/reports/448_yeouido_canyon_night_stills/yeouido_canyon_night_v1_f0075.png` (2521072 bytes, sha256 f6ca52d5ab1b94a3…, luma=0.11829, size=[1080, 1920])
- frame 150 → `docs/reports/448_yeouido_canyon_night_stills/yeouido_canyon_night_v1_f0150.png` (2520597 bytes, sha256 0b508b3c827f23dd…, luma=0.11806, size=[1080, 1920])
- render result: {"ok": true, "rendered": 3, "skipped": 0, "seconds": 3.987, "avg_seconds": 1.261, "resolution": [1080, 1920], "engine": "BLENDER_EEVEE"}
- raytracing fallback: False

## 8. 5초 차량 불빛 주행 MP4

- `docs/reports/448_yeouido_canyon_night_stills/yeouido_canyon_night_5s.mp4` — 216672 B, sha256 0be93d296f5f9b89…, codec h264, 540×960, fps 30/1, 150 frames, duration 5.000000s
- 렌더: frames 1-150, resolution_percentage 50 (base [1080, 1920]), samples 32, 평균 0.328초/프레임, 총 52.21초, raytracing fallback False
- mean_luma 범위 0.11946 ~ 0.12036 (검은 프레임 없음), ffmpeg C:\Users\ohjoo\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.EXE

## 9. GUI 드라이버 스모크

- ok=True · bridge_alive=True · driver_rc=0 (26.84s) · view_ok=True · play_ok=True
- play tail: `  "snapshot": null, /   "warnings": [] / }`

## 10. 주열님 실행 방법 (집 PC) — 더블클릭 1번

```bat
D:\tools\3d-studio\watch_yeouido_canyon_night.bat
```

- 이 bat 이 라이브 블렌더 창을 열고(이미 열려 있으면 그 창으로) `yeouido_canyon_night_v1` 를 0.25초 간격으로 조립한 뒤 
  카메라 뷰(MATERIAL)로 전환하고 **프레임 1–150(5초)을 자동 재생**합니다 — 야경 협곡 도로를 따라 차량 헤드라이트·테일램프가 움직입니다.
- 이미 켜져 있는 라이브 Blender 창이 설치 이전에 연 창이면 새 야경 블록/재질이 메모리에 없으므로 창을 닫고 다시 더블클릭하세요.
- 수동 실행(대안): `python D:\tools\3d-studio\run_recipe.py --recipe yeouido_canyon_night_v1 --all --pause 0.25 --view-material` → 
  `python D:\tools\3d-studio\live_macro.py view --mode MATERIAL --view camera` → 
  `python D:\tools\3d-studio\live_macro.py send --block system.play --stage 4 --params "{\"action\":\"play\",\"frame_start\":1,\"frame_end\":150}"`
- 스틸 다시 뽑기: `python D:\tools\3d-studio\live_macro.py still --frame 1 --prefix yeouido_canyon_night_v1_f`

## 11. 알아 두실 점

- 기존 클레이 v1/v2 레시피와 블록 기본값은 그대로라 `yeouido_canyon_clay_v2`·`yeouido_canyon_clay_v1` 스모크가 모두 통과했다.
- Facade* / 콘크리트·아스팔트·보도 PBR은 `D:\tools\3d-studio\assets\catalog.json`에서 조회해 연결한다. 텍스처나 catalog가 없는 환경(Linux 샌드박스)에서는 경고만 남기고 절차적 PBR 폴백으로 오류 없이 통과한다.
- 컴포지터 Glare Bloom은 가로등·헤드라이트·테일램프·창문·간판 발광에만 번짐을 준다.
- 차량 불빛은 발광 메시(헤드라이트 백색, 테일램프 적색)이며, 1~150프레임 차량 주행 키프레임을 부모로 따라 움직인다.
- 설치 스크립트가 `live/blender_profile` 확장(`live_macro_bridge`)도 다시 패킹·설치해 라이브 GUI 가 새 `api.py`(search_assets)를 쓰도록 맞춘다.

RESULT {"assets_used": ["acg_Asphalt033_2K-JPG", "acg_Facade001_2K-JPG", "acg_Facade006_2K-JPG", "acg_Facade009_2K-JPG", "acg_Facade017_2K-JPG", "acg_Facade018A_2K-JPG", "acg_Facade021A_2K-JPG", "ph_concrete_floor_worn_001_2K", "ph_slab_tiles_2K"], "blocks": 50, "bridge_checks": "37/37", "car_kinds": {"bus": 3, "sedan": 8, "suv": 4, "van": 3}, "cars": 18, "commands_night": "82/82", "compositor": "Bloom", "extension_installed": true, "external_images": 36, "facade_assets": ["acg_Facade001_2K-JPG", "acg_Facade006_2K-JPG", "acg_Facade009_2K-JPG", "acg_Facade017_2K-JPG", "acg_Facade018A_2K-JPG", "acg_Facade021A_2K-JPG"], "gui_smoke": true, "headlights": 18, "hero_frame_base": "#5E0E1B", "hero_glass_asset": "acg_Facade009_2K-JPG", "lamp_bulbs": 40, "lamp_lights": 30, "lights_energy_w": 22800.0, "materials": 49, "objects": 152, "ok": true, "recipe_checks_night": "20/20", "recipe_checks_v1": "20/20", "recipe_checks_v2": "20/20", "road_asset": "acg_Asphalt033_2K-JPG", "road_roughness_var": 0.34, "seconds": 96.9, "sign_panels": 9, "sky_sunset": 1.5, "stills": 3, "taillights": 18, "taxis": 4, "video_frames": 150, "video_ok": true, "warnings": 0, "window_lit": 0.24}
