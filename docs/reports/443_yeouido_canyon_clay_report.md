# 443 — 여의도 빌딩 협곡 회색 클레이 청사진(`yeouido_canyon_clay_v1`): 라이브 조립 5단계 · 1080×1920 스틸 1컷

- 결과: **성공**
- 시각: 2026-12-18T20:40:07+09:00 (KST) · 소요: 21.8초
- studio: `D:\tools\3d-studio`
- blender: `D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe`
- recipe: `yeouido_canyon_clay_v1` (4개 브리지 단계 · 35개 명령)
- 관전 5단계 매핑: ① 도로·중앙분리대·횡단보도·보도·가로등·차량 → ② 광장·포디움(좌/우) → ③ 빌딩 8동 1동씩(코어+멀리언·스팬드럴·피어, diagrid/mega/stepped) → ④ 옥상 8동(파라펫·기계실·HVAC·물탱크·헬리패드 H)+배경 매스 → (이상 브리지 stage 1) → ⑤-a `s2.clay_blueprint` 회색 클레이 1종 → ⑤-b `s3.color_management`·`s3.world_ambient`·`s3.light` 사선 태양·`s3.eevee` → ⑤-c `s4.camera` 9:16 협곡 카메라·`s4.frame_range`

## 1. 단계 요약

| 단계 | 결과 | 핵심 수치 |
|---|---|---|
| 번들 복사 | OK | 13 files, sha match=True |
| driver 점검 | OK | list=True dry_run=True doctor=True |
| test_block (headless) | OK | blocks 43, checks 44, failed 0 |
| test_bridge (headless) | OK | passed 37 / failed 0 |
| recipe_smoke `yeouido_canyon_clay_v1` | OK | passed 20 / failed 0, commands 35/35, objects 47, materials 1 |
| EEVEE 클레이 스틸 1장 (1080×1920) | OK | yeouido_canyon_clay_v0001.png (2348349 B, luma=None, size=[1080, 1920]) |
| GUI 스모크 (`run_recipe --all` + 카메라뷰) | OK | rc=0, 11.85s, view_ok=True |

## 2. 라이브 조립 순서 (recipe stage 1 — 28개 명령)

- ① 거리: `street_road`(왕복 8차선+차선·정지선) → `street_median`(중앙분리대·가로수) → `street_crosswalk`(횡단보도 3곳) → `street_sidewalk`(보도·가로수) → `street_lamps`(가로등) → `street_cars`(클레이 차량)
- ② 광장·포디움: `plaza_l` → `plaza_r` (단차 광장·계단·화단·가로수·2~3층 아케이드 포디움·옥상 정원)
- ③ 빌딩 1동씩(8동, 좌우 번갈아): `bld_l1`, `bld_r1`, `bld_l2`, `bld_r2`, `bld_l3`, `bld_r3`, `bld_l4`, `bld_r4`
- ④ 옥상 1동씩(8동): `roof_l1`, `roof_r1`, `roof_l2`, `roof_r2`, `roof_l3`, `roof_r3`, `roof_l4`, `roof_r4` + 먼 거리 배경 매스 `backdrop_l` → `backdrop_r`

### 빌딩 8동 (stage_results 실측)

| macro | 스타일 | z_top (m) | 층수 | 스팬드럴 밴드 | 멀리언 | 대각 브레이스 | top_size |
|---|---|---|---|---|---|---|---|
| `bld_l1` | grid | 98.0 | 19 | 19 | 48 | 0 | [26.0, 42.0] |
| `bld_r1` | mega | 118.0 | 24 | 29 | 48 | 0 | [26.0, 42.0] |
| `bld_l2` | mega | 132.0 | 27 | 32 | 48 | 0 | [26.0, 42.0] |
| `bld_r2` | grid | 90.0 | 17 | 17 | 48 | 0 | [26.0, 44.0] |
| `bld_l3` | grid | 110.0 | 22 | 22 | 50 | 0 | [26.0, 46.0] |
| `bld_r3` | grid | 150.0 | 31 | 31 | 48 | 0 | [26.0, 44.0] |
| `bld_l4` | diagrid | 146.0 | 30 | 30 | 56 | 280 | [26.0, 54.0] |
| `bld_r4` | stepped | 140.0 | 24 | 28 | 132 | 0 | [15.81, 32.83] |

### 옥상 8동 (stage_results 실측)

| macro | 옥상 z (m) | HVAC | 기계실 | 물탱크 | 헬리패드(H) | 패드 중심 |
|---|---|---|---|---|---|---|
| `roof_l1` | 98.0 | 3 | 1 | 1 | - | - |
| `roof_r1` | 118.0 | 3 | 1 | 1 | - | - |
| `roof_l2` | 132.0 | 2 | 1 | 0 | 예 | [-38.5, -52.48, 133.75] |
| `roof_r2` | 90.0 | 2 | 1 | 0 | 예 | [42.0, -37.86, 91.75] |
| `roof_l3` | 110.0 | 2 | 1 | 0 | - | - |
| `roof_r3` | 150.0 | 2 | 1 | 0 | 예 | [40.0, -0.36, 151.75] |
| `roof_l4` | 146.0 | 2 | 1 | 0 | - | - |
| `roof_r4` | 140.0 | 2 | 1 | 0 | - | - |

- `s1.canyon_street` street_road: part=road · faces=1722 · objects=street_road, street_road_marks
- `s1.canyon_street` street_median: part=median · faces=1063 · objects=street_median, street_median_trees
- `s1.canyon_street` street_crosswalk: part=crosswalk · faces=252 · objects=street_crosswalk
- `s1.canyon_street` street_sidewalk: part=sidewalk · faces=1336 · objects=street_sidewalk, street_sidewalk_trees
- `s1.canyon_street` street_lamps: part=lamps · faces=640 · objects=street_lamps
- `s1.canyon_street` street_cars: part=cars · faces=156 · objects=street_cars
- `s1.canyon_plaza` plaza_l: side=-1 · 슬롯 4 · faces(plaza,trees,podium)=[456, 1820, 390] · podium_top=14.2
- `s1.canyon_plaza` plaza_r: side=1 · 슬롯 4 · faces(plaza,trees,podium)=[456, 1785, 384] · podium_top=14.2
- `s1.canyon_backdrop` backdrop_l: blocks=12 · faces=216 · y_end=566.4 · 높이 [26.0, 78.0] m
- `s1.canyon_backdrop` backdrop_r: blocks=13 · faces=234 · y_end=565.7 · 높이 [26.0, 78.0] m

## 3. 클레이 재질 · 사선 태양 · 9:16 카메라 (stage 2~4)

- `s2.clay_blueprint`: 대상 **45개 오브젝트** · linear RGB [0.43, 0.445, 0.46] · Roughness 0.82 · Metallic 0.0 · Specular 0.25 · material `MAT_clay`
- `s3.color_management`: view_transform AgX · look AgX - Medium High Contrast · exposure 0.0 · gamma 1.0
- `s3.world_ambient`: color #818690 · strength 1.5
- `s3.light` sun_key: type SUN · energy_w 4.0 · location [-25.0, -60.0, 95.0] · color_temp_k None · use_shadow True
- `s3.eevee`: {"taa_render_samples": 64, "taa_samples": 16, "use_raytracing": true, "volumetric_samples": 32, "volumetric_tile_size": "8", "use_shadows": true, "use_volumetric_shadows": false, "volumetric_end": 300.0, "use_motion_blur": false, "engine": "BLENDER_EEVEE"}
- `s4.camera` cam_canyon: location [0.0, -230.0, 230.0] · lens_mm 45.0 · scene_camera cam_canyon
- `s4.frame_range`: 1080×1920 · fps 30 · frames [1, 1] · film_transparent False · PNG RGB

## 4. recipe_smoke 체크 (20/20 passed)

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

- stage durations(ms): {"1": {"total": 28, "ok": 28, "failed": 0, "duration_ms": 506}, "2": {"total": 1, "ok": 1, "failed": 0, "duration_ms": 13}, "3": {"total": 4, "ok": 4, "failed": 0, "duration_ms": 56}, "4": {"total": 2, "ok": 2, "failed": 0, "duration_ms": 27}}
- final snapshot: `D:\tools\3d-studio\live_macro_bridge\snapshots\s_smoke_yeouido_canyon_clay_v1_20261218_203949\0039_S4_SUCCESS.blend`

## 5. 스틸 (1080×1920 EEVEE, `render_background.py --background`)

- frame 1 → `docs/reports/443_yeouido_canyon_clay_stills/yeouido_canyon_clay_v0001.png` (2348349 bytes, sha256 b974cf4c15e8a5c3…) luma=None size=[1080, 1920]
- render result: {"ok": true, "rendered": 1, "skipped": 0, "seconds": 1.666, "avg_seconds": 1.392, "resolution": [1080, 1920], "engine": "BLENDER_EEVEE"}
- raytracing fallback: False
- 원본(스튜디오): `<studio>/live_macro_bridge/previews/yeouido_canyon_clay_v0001.png`

## 6. 주열님 실행 방법 (집 PC) — 더블클릭 1번

```bat
D:\tools\3d-studio\watch_yeouido_canyon_clay.bat
```

- 이 bat 이 라이브 블렌더 창을 열고(이미 열려 있으면 그 창으로) `yeouido_canyon_clay_v1` 를 0.35초 간격으로 조립한 뒤 카메라 뷰(9:16)·MATERIAL 음영으로 전환해 둡니다.
- 이미 켜져 있는 라이브 Blender 창이 설치 이전에 연 창이면 새 블록(`s1.canyon_*` 등)이 메모리에 없으므로 창을 닫고 다시 더블클릭하세요.
- 수동 실행(대안): `python D:\tools\3d-studio\run_recipe.py --recipe yeouido_canyon_clay_v1 --all --pause 0.35 --view-material` 후 `python D:\tools\3d-studio\live_macro.py view --mode MATERIAL --view camera`
- 스틸 다시 뽑기: `python D:\tools\3d-studio\live_macro.py still --frame 1 --prefix yeouido_canyon_clay_v`

RESULT {"blocks": 43, "bridge_checks": "37/37", "clay_objects": 45, "gui_smoke": true, "l1_style": "grid", "materials": 1, "objects": 47, "ok": true, "r3_helipad": true, "raytracing_fallback": false, "recipe_checks": "20/20", "recipe_commands": "35/35", "seconds": 21.8, "stills": 1}
