# 434 — 여의도 실제 OSM 도시 블록(`s1.osm_city_block`) 구축·100동 스모크 리포트

- 결과: **성공**
- 시각: 2026-12-18T18:38:19+09:00 (KST) · 소요: 22.4초
- studio: `D:\tools\3d-studio`
- blender: `D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe`
- recipe: `yeouido_real_100_v1` (4단계 18개 명령)
- 데이터: **© OpenStreetMap contributors · ODbL 1.0** — https://www.openstreetmap.org/copyright
  - OSM main API 0.6 `/map` 1회 추출(Overpass 미러 6곳 동시 장애) → `assets/osm/yeouido_buildings.json` 캐시(296 KB)
  - bbox `(37.5180,126.9100)-(37.5370,126.9480)` · 원점 `37.527,126.927` · 건물 617동(way 607 + relation 10), height 520 · levels 534 · name 263

## 1. 단계 요약

| 단계 | 결과 | 핵심 수치 |
|---|---|---|
| 번들 복사 | OK | 8 files, sha match=True |
| extension 재설치 (GUI용 api.py) | OK | zip 31465 bytes, installed=True |
| driver 점검 | OK | list=True dry_run=True doctor=True |
| test_block (headless) | OK | blocks 31, checks 32, failed 0 |
| test_bridge (headless) | OK | passed 37 / failed 0 |
| recipe_smoke `yeouido_real_100_v1` | OK | passed 20 / failed 0, commands 18/18, objects 8, materials 5 |
| EEVEE 스틸 2장 | OK | yeouido_real_100_v1_f0001.png (2669139 B, luma=0.16435), yeouido_real_100_v1_f0120.png (2643016 B, luma=0.15487) |
| GUI 스모크 (`run_recipe.py --all --pause 0.1`) | SKIP | live bridge already running pid=1900 (not disturbed) |

## 2. `s1.osm_city_block` 실행 결과 (실제 OSM)

- objects: `['osm_yeouido']` · **buildings 180동** · vertices 3848 · faces 5050 · skipped 32
- heights: min 42.0 m · max 333.0 m (meter_scale 0.05 → z max [0.0, 16.65])
- bounds(units): x=[-85.592, 85.592] · y=[-54.966, 55.463] · z=[0.0, 16.65] · center_shift_m=[189.96, 55.71] · uv_ok=True
- 랜드마크 실측 override 적용:
  - 파크원 타워1 — 333.0 m (`way/874639189`)
  - Three IFC — 284.0 m (`way/621752528`)
  - NH금융타워(타워2) — 256.0 m (`way/874639190`)
  - 63빌딩 — 249.0 m (`way/64989671`)
  - 전경련회관 — 245.0 m (`way/681805210`)
  - 하나증권빌딩 — 220.0 m (`way/1423002679`)
  - One IFC — 184.5 m (`way/621752526`)
  - Two IFC — 175.5 m (`way/621752527`)
  - KRX한국거래소서울사무소 — 105.0 m (`way/681808062`)
- attribution: © OpenStreetMap contributors · https://www.openstreetmap.org/copyright

## 3. `s2.city_window_emissive` 결과

- material `MAT_city_windows_city_windows` · assigned 1 objects · maps_used ['procedural', 'color', 'roughness', 'normal', 'emission']
- lit_ratio 0.26 · emission_strength 2.6 · window_color `#FFC97A` · seed 4102 · facade_asset_id `acg_Facade017_2K-JPG`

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

- assets_used: acg_Facade017_2K-JPG, ph_asphalt_02_2K, ph_concrete_floor_worn_001_2K, ph_shanghai_bund_4K
- external_images: 11 · missing_images: [] · warnings: 1
- stage durations(ms): {"1": {"total": 6, "ok": 6, "failed": 0, "duration_ms": 108}, "2": {"total": 4, "ok": 4, "failed": 0, "duration_ms": 76}, "3": {"total": 5, "ok": 5, "failed": 0, "duration_ms": 76}, "4": {"total": 3, "ok": 3, "failed": 0, "duration_ms": 44}}
- final snapshot: `D:\tools\3d-studio\live_macro_bridge\snapshots\s_smoke_yeouido_real_100_v1_20261218_183801\0022_S4_SUCCESS.blend`

## 5. 스틸 (1080×1920 EEVEE, `render_background.py --background`)

- frame 1 → `docs/reports/434_osm_city_block_stills/yeouido_real_100_v1_f0001.png` (2669139 bytes, sha256 86bf0ebadbea3d59…) luma=None size=[1080, 1920]
- frame 120 → `docs/reports/434_osm_city_block_stills/yeouido_real_100_v1_f0120.png` (2643016 bytes, sha256 2717e4d5c10cf1dd…) luma=None size=[1080, 1920]
- render result: {"ok": true, "rendered": 2, "skipped": 0, "seconds": 16.75, "avg_seconds": 8.29, "resolution": [1080, 1920], "engine": "BLENDER_EEVEE"}
- 원본(스튜디오): `<studio>/live_macro_bridge/previews/yeouido_real_100_v1_f0001.png`, `yeouido_real_100_v1_f0120.png`

## 6. GUI 드라이버 스모크

```json
{
  "attempted": true,
  "ok": false,
  "skipped_reason": "live bridge already running pid=1900 (not disturbed)"
}
```

## 7. 주열님 실행 방법 (집 PC)

```bat
D:\tools\3d-studio\start_live_blender.cmd
python D:\tools\3d-studio\run_recipe.py --recipe yeouido_real_100_v1 --all --pause 0.1
```

- 1단계에서 OSM 건물 180동 압출(파크원 333 m·IFC 284 m·63빌딩 249 m·FKI 245 m·TP 220 m·KRX 105 m override), 2단계 창문 발광(절차 + acg_Facade017), 3단계 사선 Sun·안개·AgX, 4단계 24mm 부감 카메라·120프레임.
- 라이선스 표기(ODbL): 설명란·엔드카드에 `Map data from OpenStreetMap contributors · https://www.openstreetmap.org/copyright`.
- 블록 단독 설정: `s1.osm_city_block(source="assets/osm/yeouido_buildings.json", max_buildings=...)`, `s2.city_window_emissive(target="macro/osm_yeouido", lit_ratio=0.28, emission_strength=2.6, facade_asset_id="acg_Facade017_2K-JPG")`.

RESULT {"blocks": 31, "bridge_checks": "37/37", "buildings": 180, "gui_smoke": false, "ok": true, "recipe_checks": "20/20", "recipe_commands": "18/18", "seconds": 22.4, "stills": 2, "vertices": 3848}
