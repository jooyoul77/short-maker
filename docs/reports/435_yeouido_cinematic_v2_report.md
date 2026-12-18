# 435 — 여의도 2단계(`yeouido_cinematic_v2`): 낮 사선광·도로/차선·차량·옥상 설비 구축 리포트

- 결과: **성공**
- 시각: 2026-12-18T18:58:42+09:00 (KST) · 소요: 12.4초
- studio: `D:\tools\3d-studio`
- blender: `D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe`
- recipe: `yeouido_cinematic_v2` (4단계 20개 명령)
- 데이터: **© OpenStreetMap contributors · ODbL 1.0** — https://www.openstreetmap.org/copyright
  - 도로: `assets/osm/yeouido_roads.json` — 캐시 OSM XML 에서 추출한 여의도 도로 351개 way (center_shift_m [189.9566, 55.7066])

## 1. 단계 요약

| 단계 | 결과 | 핵심 수치 |
|---|---|---|
| 번들 복사 | OK | 16 files, sha match=True |
| extension 재설치 (GUI용 api.py·builtin_blocks) | OK | zip 35578 bytes, installed=True |
| driver 점검 | OK | list=True dry_run=True doctor=True |
| test_block (headless) | OK | blocks 36, checks 37, failed 0 |
| test_bridge (headless) | OK | passed 37 / failed 0 |
| recipe_smoke `yeouido_cinematic_v2` | OK | passed 20 / failed 0, commands 20/20, objects 122, materials 41 |
| EEVEE 스틸 2장 | OK | yeouido_cinematic_v2_f0001.png (2971882 B, luma=0.61893), yeouido_cinematic_v2_f0120.png (3116095 B, luma=0.60743) |
| GUI 스모크 (`run_recipe --all` + 카메라뷰 + 재생) | SKIP | live bridge already running pid=30260 (not disturbed) |

## 2. `s1.street_detail` — OSM 도로·차선·횡단보도·차량

- 도로 리본 65개 way · road quads 175 · marking quads 1100 · 차량 **18대** · 횡단보도 2개
- 도로 이름: 국제금융로, 여의나루로, 여의대로, 여의동로, 의사당대로
- 차량 오브젝트: veh_00, veh_01, veh_02, veh_03, veh_04, veh_05, veh_06, veh_07, veh_08, veh_09, veh_10, veh_11, veh_12, veh_13, veh_14, veh_15, veh_16, veh_17
- 객체: street_road, street_lanes, street_lanes_yellow, street_crosswalks

## 3. `s1.rooftop_detail` — 옥상 물탱크·HVAC·난간·수증기

- 대상 옥상 24개 · 물탱크 22 · HVAC 21 · 수증기 카드 12장(교차 2면×카드) · 파라펫 quad 218
  - One IFC — 184.5 m, 거리 3.12 units, 면적 1780.9 m²
  - Conrad Seoul — 199.0 m, 거리 3.81 units, 면적 3620.4 m²
  - 파크원 타워1 — 333.0 m, 거리 3.96 units, 면적 2719.5 m²
  - (이름없음) — 56.0 m, 거리 6.87 units, 면적 734.0 m²
  - Three IFC — 284.0 m, 거리 7.11 units, 면적 2141.8 m²
  - NH금융타워(타워2) — 256.0 m, 거리 7.33 units, 면적 2719.7 m²
  - (이름없음) — 61.0 m, 거리 8.5 units, 면적 837.1 m²
  - (이름없음) — 44.0 m, 거리 9.36 units, 면적 728.1 m²
  - Two IFC — 175.5 m, 거리 9.87 units, 면적 1838.0 m²
  - 파이내셜뉴스빌딩 — 46.0 m, 거리 10.42 units, 면적 785.8 m²
  - 메리츠화재여의도사옥 — 51.0 m, 거리 10.57 units, 면적 1054.6 m²
  - 페어몬트 앰배서더 서울 — 111.0 m, 거리 11.05 units, 면적 1444.0 m²

## 4. 낮 하늘·외벽·재질·차량 이동

- `s3.world_sky`: MULTIPLE_SCATTERING, 태양 고도 30.0°, 방위 220.0°, strength 0.35, camera 0.55 · (밤 HDRI `ph_shanghai_bund` 제거)
- `s2.city_window_emissive`: emission_strength 0.5, lit_ratio 0.22, window_color #BFD8EE, facade `acg_Facade017_2K-JPG`, maps ['procedural', 'color', 'roughness', 'normal', 'emission']
- `s2.pbr_material` 횡단보도: `acg_RoadLines020B_2K-JPG` · maps ['color', 'roughness', 'normal', 'opacity', 'displacement'] · opacity_used=True
- `s4.traffic_stream`: 차량 18대 · 프레임 [1, 120] · 이동 72.0 m(3.6 units) · fcurves 54 · easing linear

## 5. recipe_smoke 체크 (20/20 passed)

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

- assets_used: acg_Facade017_2K-JPG, acg_Road012A_2K-JPG, acg_RoadLines020B_2K-JPG, kenney_car-kit_sedan, kenney_car-kit_suv, kenney_car-kit_taxi, kenney_car-kit_van, ph_asphalt_02_2K, quaternius_public-transport_Bus
- external_images: 15 · missing_images: [] · warnings: 1
- stage durations(ms): {"1": {"total": 5, "ok": 5, "failed": 0, "duration_ms": 806}, "2": {"total": 6, "ok": 6, "failed": 0, "duration_ms": 152}, "3": {"total": 5, "ok": 5, "failed": 0, "duration_ms": 76}, "4": {"total": 4, "ok": 4, "failed": 0, "duration_ms": 68}}
- final snapshot: `D:\tools\3d-studio\live_macro_bridge\snapshots\s_smoke_yeouido_cinematic_v2_20261218_185833\0024_S4_SUCCESS.blend`

## 6. 스틸 (1080×1920 EEVEE, `render_background.py --background`)

- frame 1 → `docs/reports/435_yeouido_cinematic_v2_stills/yeouido_cinematic_v2_f0001.png` (2971882 bytes, sha256 35f11406c01bd9d7…) luma=None size=[1080, 1920]
- frame 120 → `docs/reports/435_yeouido_cinematic_v2_stills/yeouido_cinematic_v2_f0120.png` (3116095 bytes, sha256 b1dfd927254f0d84…) luma=None size=[1080, 1920]
- render result: {"ok": true, "rendered": 2, "skipped": 0, "seconds": 6.067, "avg_seconds": 2.963, "resolution": [1080, 1920], "engine": "BLENDER_EEVEE"}
- 원본(스튜디오): `<studio>/live_macro_bridge/previews/yeouido_cinematic_v2_f0001.png`, `yeouido_cinematic_v2_f0120.png`

## 7. GUI 드라이버 스모크

```json
{
  "attempted": true,
  "ok": false,
  "skipped_reason": "live bridge already running pid=30260 (not disturbed)"
}
```

## 8. 주열님 실행 방법 (집 PC) — 더블클릭 1번

```bat
D:\tools\3d-studio\watch_yeouido_v2.bat
```

- 이 bat 이 라이브 블렌더 창을 열고 `yeouido_cinematic_v2` 를 조립한 뒤 카메라 뷰에서 1~120프레임을 바로 재생합니다.
- **이미 켜져 있는 라이브 Blender 창이 있으면** bat 이 안내를 띄우고 새 창을 중복으로 열지 않습니다. 그 창이 2단계 설치 이전에 열린 창이라면 새 블록(`s1.street_detail` 등)이 메모리에 없으므로 **창을 닫고 bat 을 다시 더블클릭**하세요.
- 수동 실행(대안): `python D:\tools\3d-studio\run_recipe.py --recipe yeouido_cinematic_v2 --all --pause 0.2 --view-material`

- 3단계 낮 사선 Sun(고도 약 30°, 5500K) · 절차적 맑은 낮 하늘 · 국소 볼륨 안개 · AgX Medium High Contrast.
- 라이선스 표기(ODbL): 설명란·엔드카드에 `Map data from OpenStreetMap contributors · https://www.openstreetmap.org/copyright`.

RESULT {"blocks": 36, "bridge_checks": "37/37", "crosswalks": 2, "gui_smoke": false, "hvacs": 21, "ok": true, "recipe_checks": "20/20", "recipe_commands": "20/20", "roads": 65, "roofs": 24, "seconds": 12.4, "steam": 12, "stills": 2, "tanks": 22, "traffic_vehicles": 18, "vehicles": 18}
