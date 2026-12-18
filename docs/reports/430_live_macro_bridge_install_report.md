# Live Macro Bridge install & pilot_scale_v1 smoke report

- 결과: **성공**
- 시각: 2026-12-18T17:25:28+09:00 (KST) · 소요: 18.1초
- studio: `D:\tools\3d-studio`
- blender: `D:/tools/3d-studio/blender-5.2.6-windows-x64/blender.exe` (5.2.6 LTS)

## 1. 단계 요약

| 단계 | 결과 | 핵심 수치 |
|---|---|---|
| bundle 복사 | OK | 48 files |
| catalog.json | OK | assets 25 {"hdri": 10, "material": 15} |
| base blend | OK | 515873 bytes, rc 0 |
| extension install | OK | zip 27149 bytes, installed=True |
| test_bridge (headless) | OK | passed 37 / failed 0 (blocks 31) |
| test_recipe pilot_scale_v1 | OK | passed 31 / failed 0, objects 23, materials 10 |
| background stills | OK | still_s_smoke_20261218_172515_f0001.png (3399011 B, luma=0.37457), still_s_smoke_20261218_172515_f0057.png (3427669 B, luma=0.38124) |

## 2. pilot_scale_v1 스모크 상세

- session: `s_smoke_20261218_172515` · scene_revision 64 · last_seq 68
- objects 23 · materials 10 · images 17
- snapshots:
  - S1: `D:\tools\3d-studio\live_macro_bridge\snapshots\s_smoke_20261218_172515\0023_S1_SUCCESS.blend` (103602 bytes)
  - S2: `D:\tools\3d-studio\live_macro_bridge\snapshots\s_smoke_20261218_172515\0055_S2_SUCCESS.blend` (123967 bytes)
  - S3: `D:\tools\3d-studio\live_macro_bridge\snapshots\s_smoke_20261218_172515\0062_S3_SUCCESS.blend` (128966 bytes)
  - S4: `D:\tools\3d-studio\live_macro_bridge\snapshots\s_smoke_20261218_172515\0067_S4_SUCCESS.blend` (130737 bytes)
- framing (UV bounds): `{"plinth": {"x": [0.047, 0.953], "y": [0.333, 0.539]}, "base_disc": {"x": [0.116, 0.884], "y": [0.365, 0.539]}, "pan_left": {"x": [0.186, 0.393], "y": [0.562, 0.596]}, "pan_right": {"x": [0.607, 0.814], "y": [0.562, 0.596]}, "gold_bar_3": {"x": [0.233, 0.336], "y": [0.594, 0.617]}, "yen_coin_04": {"x": [0.69, 0.773], "y": [0.596, 0.611]}, "label_us": {"x": [0.142, 0.389], "y": [0.628, 0.671]}, "label_jp": {"x": [0.629, 0.856], "y": [0.628, 0.671]}}`

### checks
- [x] stage1_all_succeeded
- [x] stage1_objects_count
- [x] stage1_text_bodies
- [x] stage1_parent_chain
- [x] stage1_bevel_modifier
- [x] stage1_snapshot
- [x] stage1_rerun_idempotent
- [x] stage2_all_succeeded
- [x] stage2_material_assignment
- [x] stage2_pbr_nodes_and_images
- [x] stage2_gold_has_metalness_map
- [x] stage2_assets_used_recorded
- [x] stage2_snapshot
- [x] stage3_all_succeeded
- [x] stage3_agx
- [x] stage3_world_hdri
- [x] stage3_three_point_lights
- [x] stage3_volume_fog
- [x] stage3_dof_pending_before_camera
- [x] stage3_eevee_settings
- [x] stage3_snapshot
- [x] stage4_all_succeeded
- [x] stage4_camera_and_contract
- [x] stage4_pending_dof_applied
- [x] stage4_tilt_keyframes
- [x] stage4_camera_orbit
- [x] stage4_framing_all_in_frame
- [x] stage4_snapshot
- [x] stage4_snapshot_objects_count
- [x] all_stage_snapshots_readable
- [x] stage2_rerun_single_upsert

## 3. 실패 항목

```json
[]
```

## 4. 설치 파일 위치

- `D:\tools\3d-studio\start_live_blender.cmd` — 더블클릭 1회로 라이브 블렌더(전용 프로필) + 브리지 기동
- `D:\tools\3d-studio\run_pilot_scale.py` — 4단계 매크로를 inbox로 보내는 드라이버 (`--stage 1`, `--all`, `--from-stage 2`)
- `D:\tools\3d-studio\render_background.py` — GUI와 분리된 `--background` 스틸/영상 렌더
- `D:\tools\3d-studio\live_macro.py` — CLI (status/doctor/send/snapshot/view/still/render/undo/reset/resume)
- `D:\tools\3d-studio\live_macro_bridge\` — 확장 소스 + 파일 큐(runtime) + macros/blocks + recipes
- `D:\tools\3d-studio\live\blender_profile\` — 전용 BLENDER_USER_RESOURCES (기본 프로필 무간섭)
- `D:\tools\3d-studio\live\base\live_base_stage0.blend` — 세션 시작 템플릿
- `D:\tools\3d-studio\assets\catalog.json` — 에셋 카탈로그(실제 폴더 스캔)

## 5. 다음 단계 (주열님)

1. `D:\tools\3d-studio\start_live_blender.cmd` 더블클릭 -> 라이브 블렌더 창(전용 프로필)이 뜸
2. 새 터미널에서 `python D:\tools\3d-studio\run_pilot_scale.py --stage 1 --pause 0.4` (또는 `--all`)
3. 뷰포트를 마우스로 360도 돌려보며 1호 씬(미·일 금리차 물리 저울) 조립 과정 라이브 구경
4. `python D:\tools\3d-studio\live_macro.py view --mode MATERIAL` (2단계 끝나고 재질 확인)

RESULT {"blocks": 31, "bridge_checks": "37/37", "catalog_assets": 25, "objects": 23, "ok": true, "recipe_checks": "31/31", "seconds": 18.1, "stills": 2}
