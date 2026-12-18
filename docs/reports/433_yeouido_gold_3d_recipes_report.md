# 작업 #433 - 여의도·금값 3D 레시피 3종 집 PC 투입·headless 스모크·스틸 검증 보고서

- 결과: **성공**
- 시각: 2026-12-18T18:25:48+09:00 (KST) - 소요: 17.5초
- repo: `jooyoul77/short-maker` (`docs/reports/433_yeouido_gold_3d_recipes_report.md`)
- studio: `D:/tools/3d-studio`
- blender: `D:/tools/3d-studio/blender-5.2.6-windows-x64/blender.exe` (5.2.6 LTS)

## 1. 단계 요약

| 단계 | 결과 | 핵심 수치 |
|---|---|---|
| 파일 설치(레시피 3 + run_recipe.py + recipe_smoke.py) | OK | 5 files, sha256 match=True |
| 사전 점검(블록·base·catalog 자산) | OK | blocks 26, catalog 203, missing [] |
| run_recipe.py 드라이버(--list, --dry-run) | OK | list=True dry_run={'yeouido_gold_hook_v1': True, 'gold_dollar_scale_v1': True, 'bok_vs_retail_v1': True} |
| smoke `yeouido_gold_hook_v1` | OK | commands 57/57, checks 20/20, objects 42, materials 13, 1.78s |
| stills `yeouido_gold_hook_v1` | OK | yeouido_gold_hook_v1_f0001.png (f1, 3814512 B, luma=0.36452, alpha=1.0), yeouido_gold_hook_v1_f0130.png (f130, 3794845 B, luma=0.37596, alpha=1.0) |
| smoke `gold_dollar_scale_v1` | OK | commands 39/39, checks 20/20, objects 23, materials 10, 1.59s |
| stills `gold_dollar_scale_v1` | OK | gold_dollar_scale_v1_f0150.png (f150, 2356334 B, luma=0.2725, alpha=0.7235) |
| smoke `bok_vs_retail_v1` | OK | commands 44/44, checks 20/20, objects 24, materials 10, 1.65s |
| stills `bok_vs_retail_v1` | OK | bok_vs_retail_v1_f0220.png (f220, 1505310 B, luma=0.10507, alpha=0.5239) |

## 2. 레시피별 스모크 상세

### `yeouido_gold_hook_v1`

- smoke: ok=True rc=0 commands=57/57 checks=20/20 seconds=1.78
- session: `s_smoke_yeouido_gold_hook_v1_20261218_182532` - scene_revision 57 - last_seq 61
- objects 42 - materials 13 - images 23 (external 21, missing [])
- contract: 1080x1920 fps 30 frames [1, 270] film_transparent False engine BLENDER_EEVEE view AgX (AgX - Medium High Contrast)
- camera: `{"camera": "cam_main", "lens_mm": 30.0, "dof": true}`
- assets_used: ["acg_Marble016_2K-JPG", "acg_Metal009_2K-JPG", "acg_Metal034_2K-JPG", "ph_asphalt_02_2K", "ph_concrete_floor_worn_001_2K", "ph_shanghai_bund_4K", "ph_slate_floor_2K"]
- warnings: 0
- snapshots: S1=0033_S1_SUCCESS.blend (112277 B), S2=0046_S2_SUCCESS.blend (138661 B), S3=0053_S3_SUCCESS.blend (143855 B), S4=0061_S4_SUCCESS.blend (146606 B)
- checks: recipe_has_stages_1_4, stage1_all_succeeded, stage1_snapshot, stage2_all_succeeded, stage2_snapshot, stage3_all_succeeded, stage3_snapshot, stage4_all_succeeded, stage4_snapshot, scene_has_objects, scene_has_materials, contract_resolution, contract_fps, contract_frame_range, contract_film_transparent, camera_present, view_transform_agx, eevee_engine, external_images_resolve, stage_snapshots_readable
- stills (1,130):
  - `docs/reports/433_yeouido_gold_3d_stills/yeouido_gold_hook_v1_f0001.png` <- `D:\tools\3d-studio\live_macro_bridge\previews\yeouido_gold_hook_v1_f0001.png` (3814512 B, 1080x1920, luma=0.36452, alpha=1.0)
  - `docs/reports/433_yeouido_gold_3d_stills/yeouido_gold_hook_v1_f0130.png` <- `D:\tools\3d-studio\live_macro_bridge\previews\yeouido_gold_hook_v1_f0130.png` (3794845 B, 1080x1920, luma=0.37596, alpha=1.0)

### `gold_dollar_scale_v1`

- smoke: ok=True rc=0 commands=39/39 checks=20/20 seconds=1.59
- session: `s_smoke_gold_dollar_scale_v1_20261218_182540` - scene_revision 39 - last_seq 43
- objects 23 - materials 10 - images 17 (external 15, missing [])
- contract: 1080x1920 fps 30 frames [1, 198] film_transparent True engine BLENDER_EEVEE view AgX (AgX - Medium High Contrast)
- camera: `{"camera": "cam_main", "lens_mm": 34.0, "dof": true}`
- assets_used: ["acg_Marble016_2K-JPG", "acg_Metal009_2K-JPG", "acg_Metal034_2K-JPG", "ph_slate_floor_2K", "ph_studio_small_09_4K"]
- warnings: 0
- snapshots: S1=0019_S1_SUCCESS.blend (103583 B), S2=0029_S2_SUCCESS.blend (123105 B), S3=0036_S3_SUCCESS.blend (128168 B), S4=0043_S4_SUCCESS.blend (131161 B)
- checks: recipe_has_stages_1_4, stage1_all_succeeded, stage1_snapshot, stage2_all_succeeded, stage2_snapshot, stage3_all_succeeded, stage3_snapshot, stage4_all_succeeded, stage4_snapshot, scene_has_objects, scene_has_materials, contract_resolution, contract_fps, contract_frame_range, contract_film_transparent, camera_present, view_transform_agx, eevee_engine, external_images_resolve, stage_snapshots_readable
- stills (150):
  - `docs/reports/433_yeouido_gold_3d_stills/gold_dollar_scale_v1_f0150.png` <- `D:\tools\3d-studio\live_macro_bridge\previews\gold_dollar_scale_v1_f0150.png` (2356334 B, 1080x1920, luma=0.2725, alpha=0.7235)

### `bok_vs_retail_v1`

- smoke: ok=True rc=0 commands=44/44 checks=20/20 seconds=1.65
- session: `s_smoke_bok_vs_retail_v1_20261218_182544` - scene_revision 44 - last_seq 48
- objects 24 - materials 10 - images 20 (external 18, missing [])
- contract: 1080x1920 fps 30 frames [1, 300] film_transparent True engine BLENDER_EEVEE view AgX (AgX - Medium High Contrast)
- camera: `{"camera": "cam_main", "lens_mm": 32.0, "dof": true}`
- assets_used: ["acg_Marble016_2K-JPG", "acg_Metal009_2K-JPG", "acg_Metal034_2K-JPG", "ph_concrete_floor_worn_001_2K", "ph_slate_floor_2K", "ph_studio_small_09_4K"]
- warnings: 0
- snapshots: S1=0017_S1_SUCCESS.blend (104379 B), S2=0027_S2_SUCCESS.blend (125326 B), S3=0034_S3_SUCCESS.blend (130611 B), S4=0048_S4_SUCCESS.blend (135893 B)
- checks: recipe_has_stages_1_4, stage1_all_succeeded, stage1_snapshot, stage2_all_succeeded, stage2_snapshot, stage3_all_succeeded, stage3_snapshot, stage4_all_succeeded, stage4_snapshot, scene_has_objects, scene_has_materials, contract_resolution, contract_fps, contract_frame_range, contract_film_transparent, camera_present, view_transform_agx, eevee_engine, external_images_resolve, stage_snapshots_readable
- stills (220):
  - `docs/reports/433_yeouido_gold_3d_stills/bok_vs_retail_v1_f0220.png` <- `D:\tools\3d-studio\live_macro_bridge\previews\bok_vs_retail_v1_f0220.png` (1505310 B, 1080x1920, luma=0.10507, alpha=0.5239)

## 3. 실패 항목

```json
[]
```

## 4. 레시피 데이터 보정 메모 (스모크 전 선반영)

- `s1.duplicate_linear.params.rot_step_deg` 는 블록 스키마상 `[x,y,z]` 배열이어야 하는데 3종 레시피 모두 스칼라(7/9/8)로 적혀 있어 `E_PARAMS` 가 났습니다. 동전 더미의 수직축(Z) 회전 의도에 맞게 `[0,0,deg]` 로 보정했습니다.
- `s4.keyframe_transform` 은 `index` 가 없을 때 `value` 가 `[x,y,z]` 배열이어야 하는데 `path: scale` 키들이 스칼라 균일 배율로 적혀 있었습니다. 의도대로 `[v,v,v]` 로 보정했습니다.
- 그 밖의 블록 파라미터는 수정 없이 3종 모두 전 명령 성공(140/140, 경고 0)했습니다.

## 5. 주열님 라이브 구경 방법 (집 PC, 그대로 실행)

1. `D:\tools\3d-studio\start_live_blender.cmd` 더블클릭 -> 라이브 블렌더 창(전용 프로필)이 뜹니다. (새 세션이 깨끗한 stage0 부터 시작)
2. 새 터미널(명령 프롬프트/PowerShell/Git Bash)에서:

```bat
python D:\tools\3d-studio\run_recipe.py --recipe yeouido_gold_hook_v1 --all --pause 0.3
```

- 다른 레시피도 같은 형식: `--recipe gold_dollar_scale_v1 --all --pause 0.3`, `--recipe bok_vs_retail_v1 --all --pause 0.3`
- 목록 보기: `python D:\tools\3d-studio\run_recipe.py --list`
- 단계별: `--stage 1` / `--from-stage 2` / `--to-stage 3` / 재질 보기 `--view-material` / 카메라 뷰 `--camera-view` / 예행연습 `--dry-run`
- 다른 레시피로 갈아탈 때는 창을 새로 열거나 `python D:\tools\3d-studio\live_macro.py reset` 후 실행하세요(이전 씬 오브젝트가 남지 않게).

## 6. 설치 파일 위치

- `D:/tools/3d-studio\run_recipe.py` - 범용 레시피 라이브 드라이버
- `D:/tools/3d-studio\live_macro_bridge\macros\recipes\yeouido_gold_hook_v1.json` / `gold_dollar_scale_v1.json` / `bok_vs_retail_v1.json`
- `D:/tools/3d-studio\live_macro_bridge\tools\recipe_smoke.py` - 범용 headless 스모크 하네스
- 스틸 사본: `docs/reports/433_yeouido_gold_3d_stills/` (리포)

RESULT {"driver": true, "ok": true, "recipes": 3, "seconds": 17.5, "smoke_checks": "60/60", "smoke_commands": "140/140", "stills": 4}
