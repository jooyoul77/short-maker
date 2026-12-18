# 447 — 여의도 빌딩 협곡 클레이 v2(`yeouido_canyon_clay_v2`): 파크원 외골격·저앵글 광각·실물형 가로수/차량 주행·옥상 디테일

- 결과: **성공**
- 시각: 2026-12-18T21:10:30+09:00 (KST) · 소요: 59.9초
- studio: `D:\tools\3d-studio`
- blender: `D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe`
- recipe: `yeouido_canyon_clay_v2` (4개 브리지 단계 · 44개 명령)
- 관전 순서: ① 도로·중앙분리대·횡단보도·보도·가로등·차량(주행 키프레임) → ② 광장·포디움+1~2층 상가 간판 → ③ 빌딩 8동 1동씩(주인공 L2 `parc1_exo`) → ④ 옥상 8동(파라펫·기계실·HVAC·헬리패드 H·배관·안테나·래티스·크라운·간판) + 먼 배경 매스 + 먼 스카이라인 → ⑤-a `s2.clay_blueprint` 회색 클레이 1종 → ⑤-b AgX·월드·사선 태양+필 라이트·EEVEE → ⑤-c 저앵글 30.5mm 협곡 카메라·150프레임(5초) 계약

## 1. 단계 요약

| 단계 | 결과 | 핵심 수치 |
|---|---|---|
| 번들 복사 | OK | 17 files, sha match=True |
| driver 점검 | OK | list=True dry_run=True doctor=True |
| test_block (headless) | OK | blocks 43, checks 44, failed 0 |
| test_bridge (headless) | OK | passed 37 / failed 0 |
| recipe_smoke `yeouido_canyon_clay_v2` | OK | passed 20 / failed 0, commands 44/44, objects 82, materials 1 |
| recipe_smoke `yeouido_canyon_clay_v1` (v1 호환) | OK | passed 20 / failed 0, commands 35/35, objects 62 |
| EEVEE 클레이 스틸 3장 (1080×1920, f1/f75/f150) | OK | yeouido_canyon_clay_v2_f0001.png (2267323 B, luma=0.60162, size=[1080, 1920]), yeouido_canyon_clay_v2_f0075.png (2266043 B, luma=0.60164, size=[1080, 1920]), yeouido_canyon_clay_v2_f0150.png (2266165 B, luma=0.60165, size=[1080, 1920]) |
| 5초 차량 주행 프리뷰 MP4 (1-150f, 30fps) | OK | frames 150, yeouido_canyon_clay_v2_5s.mp4, 540×960, fps 30/1, duration 5.000000s, 140269 B, h264 |
| GUI 스모크 (`run_recipe --all` + 카메라뷰 + `system.play`) | OK | rc=0, 14.68s, view_ok=True, play_ok=True |

## 2. 주열님 선택 4가지 + 추가 2가지 반영

### ① 🏙️ 파크원 스타일 외곽 프레임(`parc1_exo`) + 건물 비율 웅장화 — `s1.canyon_building.py`

- 새 스타일 `parc1_exo` 추가: 모서리 굵은 메가 기둥(3.2m×3.2m, 상단 캡), 면 중간 수직 메가 핀(1.76m), 층간 대형 수평 보(벨트 2.2m·4층마다, 중간 슬림 벨트 1.05m), 4층 단위 X자 사선 외골격 브레이싱(전 4면, 베이 9.5m, 브레이스 1.4×1.15m).
- 주인공 동 `bld_l2` = `parc1_exo`, **z_top 215.0m(49층), 30×48m** (v1 132m/26×42m 대비 +63% 높이·+15% 폭). 주변 동 106~178m로 대비 확대(차순위 R3 178m, L4 164m, R4 154m).

| macro | 스타일 | z_top (m) | 층수 | 스팬드럴 밴드 | 멀리언 | 대각 브레이스 | top_size | faces(core,frame) |
|---|---|---|---|---|---|---|---|---|
| `bld_l1` | grid | 112.0 | 22 | 22 | 48 | 0 | [26.0, 42.0] | [6, 840] |
| `bld_r1` | mega | 146.0 | 30 | 36 | 48 | 0 | [26.0, 42.0] | [6, 1212] |
| `bld_l2` | parc1_exo | 215.0 | 46 | 59 | 54 | 384 | [30.0, 48.0] | [6, 4476] |
| `bld_r2` | grid | 106.0 | 21 | 21 | 48 | 0 | [26.0, 44.0] | [6, 816] |
| `bld_l3` | grid | 120.0 | 24 | 24 | 50 | 0 | [26.0, 46.0] | [6, 900] |
| `bld_r3` | grid | 178.0 | 37 | 37 | 50 | 0 | [26.0, 46.0] | [6, 1212] |
| `bld_l4` | diagrid | 164.0 | 34 | 34 | 58 | 308 | [26.0, 56.0] | [6, 3036] |
| `bld_r4` | stepped | 154.0 | 28 | 32 | 138 | 0 | [15.81, 34.05] | [18, 1668] |
- 먼 스카이라인 `far_a`: grid · z_top 188.0 m · center [-21, 880] · size [26, 26]
- 먼 스카이라인 `far_b`: grid · z_top 158.0 m · center [25, 900] · size [22, 24]
- 먼 스카이라인 `far_c`: mega · z_top 214.0 m · center [4, 970] · size [30, 26]
- 먼 스카이라인 `far_d`: grid · z_top 122.0 m · center [-48, 770] · size [32, 30]
- 먼 스카이라인 `far_e`: grid · z_top 138.0 m · center [52, 780] · size [36, 32]
- 먼 스카이라인 `far_f`: grid · z_top 148.0 m · center [-34, 950] · size [26, 24]
- 먼 스카이라인 `far_g`: grid · z_top 126.0 m · center [40, 940] · size [26, 26]

### ② 📐 저앵글 광각 카메라 — `s4.camera` `cam_canyon`

- v1: 위치 `[0, -230, 230]` → `[0, 40, 10]`, 45mm (수직 부감 약 39°)
- v2: 위치 `[0.0, -200.0, 145.0]` → `[0.0, 65.0, 72.0]`, **30.5 mm 광각** (수직 화각 약 61°, 하향 약 15.4°)
- 효과: 양옆 초고층(좌측 주인공 `parc1_exo` 215m·좌측 L1/L4, 우측 R3 178m)이 화면 위로 치솟고, 도로 협곡이 소실점까지 깊게 뻗으며, 상단 중앙에 하늘 틈(먼 스카이라인 위)이 열림.

### ③ 🚗 실물형 가로수·차량 — `s1.canyon_street.py` / `s1.canyon_plaza.py`

- `s1.canyon_street` street_road: part=road · faces=2094 · objects=street_road, street_road_marks
- `s1.canyon_street` street_median: part=median · faces=6520 · objects=street_median, street_median_trees
- `s1.canyon_street` street_crosswalk: part=crosswalk · faces=336 · objects=street_crosswalk
- `s1.canyon_street` street_sidewalk: part=sidewalk · faces=7864 · objects=street_sidewalk, street_sidewalk_trees
- `s1.canyon_street` street_lamps: part=lamps · faces=800 · objects=street_lamps
- `s1.canyon_street` street_cars: part=cars · cars=18 · kinds={'van': 3, 'sedan': 8, 'suv': 4, 'bus': 3} · 주행 18대 · frames [1, 150] · speed 11.0 m/s · travel [43.7, 65.6] m · faces=2730
  - 오브젝트: street_cars_01, street_cars_02, street_cars_03, street_cars_04, street_cars_05, street_cars_06, street_cars_07, street_cars_08, street_cars_09, street_cars_10, street_cars_11, street_cars_12, street_cars_13, street_cars_14, street_cars_15, street_cars_16, street_cars_17, street_cars_18
- `s1.canyon_plaza` plaza_l: side=-1 · 슬롯 4 · faces(plaza,trees,podium)=[558, 11210, 402] · 상가 간판 faces=96 · podium_top=14.2
- `s1.canyon_plaza` plaza_r: side=1 · 슬롯 4 · faces(plaza,trees,podium)=[558, 11020, 390] · 상가 간판 faces=96 · podium_top=14.2
- `s1.canyon_backdrop` backdrop_l: blocks=14 · faces=252 · y_end=704.4 · 높이 [30.0, 96.0] m
- `s1.canyon_backdrop` backdrop_r: blocks=15 · faces=270 · y_end=706.3 · 높이 [30.0, 96.0] m
- 가로수: 원뿔(크리스마스트리형) 제거 → 줄기 원통 + 2개 분기 가지 + 비정형 저다각형 수관 덩어리 5개 + 상단 덩어리(느티나무/은행나무 실루엣, jitter 0.84~1.18). 중앙분리대·보도·광장 화단·포디움 옥상정원 전부 동일 스타일.
- 차량: 직육면체 → 세단/SUV/밴/버스 4종 클레이 모델(본체+후드/트렁크+경사진 캐빈 프리즘(앞·뒤 유리 경사)+측면 유리밴드+바퀴 원통(차축 X)+휠하우스 플레어+범퍼+그릴+헤드라이트 홈+사이드미러(SUV 루프레일)). 차량별 1개 오브젝트(`street_cars_01..18`).

### ④ ➕ 옥상 배관·안테나·간판 박스 디테일 — `s1.canyon_rooftop.py` / `s1.canyon_plaza.py`

| macro | 옥상 z | HVAC | 기계실 | 헬리패드(H) | 배관망 | 안테나 | 래티스 타워 | 크라운 프레임 | 상부 간판 박스 | faces |
|---|---|---|---|---|---|---|---|---|---|---|
| `roof_l1` | 112.0 | 3 | 1 | - | 예 | 1 | - | - | 0 | 523 |
| `roof_r1` | 146.0 | 3 | 1 | - | 예 | 1 | - | - | 0 | 523 |
| `roof_l2` | 215.0 | 2 | 1 | 예 | 예 | 2 | - | 예 | 2 | 1004 |
| `roof_r2` | 106.0 | 2 | 1 | 예 | 예 | 1 | - | - | 1 | 728 |
| `roof_l3` | 120.0 | 2 | 1 | - | 예 | 1 | - | - | 0 | 446 |
| `roof_r3` | 178.0 | 2 | 1 | 예 | 예 | 1 | 예 | 예 | 2 | 1150 |
| `roof_l4` | 164.0 | 2 | 1 | - | 예 | 1 | - | 예 | 2 | 698 |
| `roof_r4` | 154.0 | 2 | 1 | - | 예 | 1 | - | 예 | 2 | 554 |

- 루프탑 배관망: 옥상 둘레 사각 덕트(0.44m)+모서리 엘보(0.74m)+분기 스텁·플랜지+5m 간격 행거(받침) — `pipes:true` 8동 전부.
- 통신/피뢰침 안테나: 마스트(원통 0.16→0.07m, 5.5~9.5m)+크로스바 3단+휩·피뢰침(2.4m)+다이쉬 박스 — 동별 1~2기.
- 래티스 타워: `roof_r3`에 4각 다리+X자 가새+수평 링 5단+상부 플랫폼+피뢰침+비콘+패널 안테나 3면(높이 12m).
- 스카이라인 크라운 프레임: 파라펫 위로 3.0~4.2m 올라가는 얇은 포스트·상단 링 빔(0.5m)·중간 빔 — `roof_l2`(4.2m), `roof_l4`(3.2m), `roof_r3`(3.6m), `roof_r4`(3.0m).
- 상부 외벽 간판 박스(절제): 간판 폭 6.0~7.5m·높이 1.10~1.20m·돌출 0.85m — 타워 폭(26m)의 약 23~29%, 지붕선 아래 4.0~5.0m(약 1개 층) 위치, 안쪽(도로측) 면 + 남측(카메라측) 면. 내부 패널을 0.09m 돌출시켜 글자판 그림자가 읽히게. `parc1_exo` 주인공 L2는 외골격 앞 `sign_out 2.15m`, `sign_drop 5.0m`.
- 1~2층 상가 간판: `s1.canyon_plaza` 슬롯별 1F(zt+4.9m)·2F(zt+7.6m) 아케이드 전면 파시아 박스(폭 ≤7.2m/≤4.8m, 높이 1.2m/1.0m, 돌출 0.55m) — 좌우 각 4슬롯.

### ⑤ 차량 주행 애니메이션 (`s1.canyon_street` cars 파트 내장)

- 차량 18대가 각 차선의 우측통행 방향(오른쪽 x>0 차선 +y, 왼쪽 x<0 차선 -y)으로 **프레임 1→150 선형 위치 키프레임**.
- 속도 11.0 m/s(30fps 5초 동안 약 43.7~65.6 m 이동, 차량별 ±20% 속도차). 오브젝트 `location` F-curve LINEAR, 차량별 `lm_heading_x/y`·`lm_vehicle_kind`·`lm_travel_m` 속성 기록.
- 근접 차량 6대를 카메라 앞 구간(y -58~48m)에 배치해 스틸·프리뷰에서 실루엣이 크게 읽히게 구성.
- 라이브 재생: `watch_yeouido_canyon_clay.bat`이 레시피 v2 조립 후 카메라뷰 전환 → `live_macro.py send --block system.play --stage 4 --params '{"action":"play","frame_start":1,"frame_end":150}'` 로 1~150프레임 재생. 수동도 동일.
- 프레임 계약: recipe `contract.frames=150` · `s4.frame_range` 1..150 · 30fps(5.0초). 스틸 f1/f75/f150 비교 및 MP4로 움직임 확인.

## 3. 클레이 재질 · 조명 · 카메라 (stage 2~4)

- `s2.clay_blueprint`: 대상 **79개 오브젝트** · linear RGB [0.43, 0.445, 0.46] · Roughness 0.82 · Metallic 0.0 · Specular 0.25
- `s3.color_management`: view_transform AgX · look AgX - Medium High Contrast · exposure 0.0 · gamma 1.0
- `s3.world_ambient`: color #818690 · strength 1.5
- `s3.light` sun_key(주광): energy_w 4.0 · location [8.0, -80.0, 95.0] · shadow True
- `s3.light` sun_fill(필, 그림자 없음): energy_w 1.35 · location [-55.0, -35.0, 70.0] (그늘진 우측 벽면 창 그리드 가독 보강)
- `s3.eevee`: {"taa_render_samples": 64, "taa_samples": 16, "use_raytracing": true, "volumetric_samples": 32, "volumetric_tile_size": "8", "use_shadows": true, "use_volumetric_shadows": false, "volumetric_end": 300.0, "use_motion_blur": false, "engine": "BLENDER_EEVEE"}
- `s4.frame_range`: 1080×1920 · fps 30 · frames [1, 150] · film_transparent False · PNG RGB

## 4. recipe_smoke 체크 — v2 (20/20 passed)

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

- stage durations(ms): {"1": {"total": 36, "ok": 36, "failed": 0, "duration_ms": 761}, "2": {"total": 1, "ok": 1, "failed": 0, "duration_ms": 15}, "3": {"total": 5, "ok": 5, "failed": 0, "duration_ms": 69}, "4": {"total": 2, "ok": 2, "failed": 0, "duration_ms": 30}}
- final snapshot: `D:\tools\3d-studio\live_macro_bridge\snapshots\s_smoke_yeouido_canyon_clay_v2_20261218_210933\0048_S4_SUCCESS.blend`
- warnings_count: 0

## 5. recipe_smoke 체크 — v1 호환 (20/20 passed)

- result: OK, commands 35/35, objects 62

## 6. 스틸 (1080×1920 EEVEE, `render_background.py --background`)

- frame 1 → `docs/reports/447_yeouido_canyon_clay_v2_stills/yeouido_canyon_clay_v2_f0001.png` (2267323 bytes, sha256 7ecb8a6b15924534…, luma=0.60162, size=[1080, 1920])
- frame 75 → `docs/reports/447_yeouido_canyon_clay_v2_stills/yeouido_canyon_clay_v2_f0075.png` (2266043 bytes, sha256 64b918a8a078b2b8…, luma=0.60164, size=[1080, 1920])
- frame 150 → `docs/reports/447_yeouido_canyon_clay_v2_stills/yeouido_canyon_clay_v2_f0150.png` (2266165 bytes, sha256 c85df10c2bc3871f…, luma=0.60165, size=[1080, 1920])
- render result: {"ok": true, "rendered": 3, "skipped": 0, "seconds": 2.556, "avg_seconds": 0.791, "resolution": [1080, 1920], "engine": "BLENDER_EEVEE"}
- raytracing fallback: False

## 7. 5초 차량 주행 프리뷰 MP4

- `docs/reports/447_yeouido_canyon_clay_v2_stills/yeouido_canyon_clay_v2_5s.mp4` — 140269 B, sha256 040e114605c99c28…, codec h264, 540×960, fps 30/1, 150 frames, duration 5.000000s
- 렌더: frames 1-150, resolution_percentage 50 (base [1080, 1920]), samples 32, 평균 0.202초/프레임, 총 33.0초, raytracing fallback False
- mean_luma 범위 0.59506 ~ 0.59513 (검은 프레임 없음), ffmpeg C:\Users\ohjoo\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.EXE

## 8. GUI 드라이버 스모크

- ok=True · bridge_alive=True · driver_rc=0 (14.68s) · view_ok=True · play_ok=True
- play tail: `  "snapshot": null, /   "warnings": [] / }`

## 9. 주열님 실행 방법 (집 PC) — 더블클릭 1번

```bat
D:\tools\3d-studio\watch_yeouido_canyon_clay.bat
```

- 이 bat 이 라이브 블렌더 창을 열고(이미 열려 있으면 그 창으로) `yeouido_canyon_clay_v2` 를 0.30초 간격으로 조립한 뒤 
  카메라 뷰(MATERIAL)로 전환하고 **프레임 1–150(5초)을 자동 재생**합니다 — 가로수 사이로 클레이 차들이 차선을 따라 주행합니다.
- 이미 켜져 있는 라이브 Blender 창이 설치 이전에 연 창이면 새 블록/차량 키프레임이 메모리에 없으므로 창을 닫고 다시 더블클릭하세요.
- 수동 실행(대안): `python D:\tools\3d-studio\run_recipe.py --recipe yeouido_canyon_clay_v2 --all --pause 0.30 --view-material` → 
  `python D:\tools\3d-studio\live_macro.py view --mode MATERIAL --view camera` → 
  `python D:\tools\3d-studio\live_macro.py send --block system.play --stage 4 --params "{\"action\":\"play\",\"frame_start\":1,\"frame_end\":150}"`
- 스틸 다시 뽑기: `python D:\tools\3d-studio\live_macro.py still --frame 1 --prefix yeouido_canyon_clay_v2_f`

## 10. 알아 두실 점/한계

- 블록 파일은 레지스트리 규약(파일당 300줄 이하·forbidden token 없음)을 지켰고 test_block 43블록/44체크 실패 0입니다.
- v1 레시피(`yeouido_canyon_clay_v1`)는 그대로 남아 있고 스모크 20/20 통과합니다(기본값으로 새 옵션은 꺼져 있어 v1 룩 유지).
- 카메라가 낮아져 주인공 L2 상단 크라운/간판(215m)은 화면 위로 넘어가고, 화면에는 외골격 X자 프레임이 크게 보입니다. 크라운·래티스·안테나·간판은 `roof_r3`·`roof_l4`·`roof_r4`에서 보이며, 배관망·헬리패드 등 옥상 바닥 디테일은 라이브 창에서 오르빗/높은 시점으로 보면 전체가 보입니다.
- 차량은 클레이 가독성을 위해 실측 대비 약 1.22배(세단 폭 2.27m, 길이 5.7m)로 키운 모델용 치수입니다. 속도 11m/s(약 40km/h), 5초간 44~65m 주행.
- 스틸 3장은 정지컷이고, 실제 주행 확인은 MP4(1–150f)와 라이브 재생으로 합니다.

RESULT {"blocks": 43, "bridge_checks": "37/37", "camera_lens": 30.5, "camera_location": [0.0, -200.0, 145.0], "car_frames": [1, 150], "car_kinds": {"bus": 3, "sedan": 8, "suv": 4, "van": 3}, "car_moved": 18, "cars": 18, "clay_objects": 79, "commands_v2": "44/44", "gui_smoke": true, "hero_bars": 384, "hero_style": "parc1_exo", "hero_z": 215.0, "materials": 1, "objects": 82, "ok": true, "pipes": 1, "plaza_l_sign_faces": 96, "r3_antennas": 1, "r3_crown": 1, "r3_lattice": 1, "r3_signs": 2, "recipe_checks_v1": "20/20", "recipe_checks_v2": "20/20", "seconds": 59.9, "stills": 3, "video_frames": 150, "video_ok": true}
