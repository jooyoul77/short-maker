# MPFB2 캐릭터 ← GEM-X 모션 리타게팅 연결 절차 (1장)

> 상태: **설치·캐릭터 생성은 실제 실행 검증됨. 리타게팅(3~5단계)은 절차 설계만 — GEM-X 실출력으로 끝까지 돌려보지 않았다.**

## 0. 설치 현황 (격리, `Test/blender_game_stack/mpfb2/`)
- Blender `D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe` (MPFB2 2.0.18 은 4.2+ 요구, 5.2.6 에서 활성화·생성 확인).
- MPFB2 소스 `src/`(clone), 확장 zip `mpfb-2.0.18.zip` → **`iso/` 를 `BLENDER_USER_RESOURCES` 로 지정**해 설치(사용자 Blender 설정 무변경).
- 재현: `sh Test/blender_game_stack/mpfb2/run.sh` → `out/mpfb2_char.blend`, `out/result.json`, 스틸 `D:\shorts_preview\blender_game_stack\mpfb2_char.png`.
- 설치 명령(최초 1회): `blender -b --factory-startup --command extension install-file -r user_default --enable mpfb-2.0.18.zip` (`BLENDER_USER_RESOURCES=iso`).
- 캐릭터: 기본 휴먼 + 내장 리그 `mixamo`(본 52개, `mixamorig:Hips` 등 Mixamo 이름) — Rigify(`rigify.human`)도 `make_char.py` 의 리그 이름만 바꾸면 된다.
- 미설치: `makehuman_system_assets` 팩(피부 텍스처·옷·머리, CC0) → 스틸은 무텍스처 회색 바디. 필요 시 별도 설치.
- 라이선스: MPFB2 코드 GPL-3.0(Blender 애드온이므로 배포만 주의), 에셋 CC0/CC-BY. 비상업 가중치(SMPL-X 등)는 받지 않았다.

## 1. 핵심 사실: GEM-X 는 FBX/BVH 를 내지 않는다
`D:\RGBMoCap\GEM-X` 의 추론 결과는 `.pt`(`save_predictions`, `pred_soma_params_global` 의 `body_pose`/`global_orient`/`transl`)뿐이다. 내보내기 코드는 없다.
→ **`.pt` → BVH 변환 한 단계가 추가로 필요**하다. (FBX 는 BVH 를 Blender 에서 임포트해 내보내면 됨)

## 2. 관절 대응표 (SOMA77 → MPFB `mixamo` 리그)
| SOMA77 | mixamorig: | 비고 |
|---|---|---|
| Hips | Hips | 루트(global_orient+transl) |
| Spine1 / Spine2 / Chest | Spine / Spine1 / Spine2 | 1:1 순서 대응 |
| Neck1 + Neck2 | Neck | 두 회전을 곱해 합성 |
| Head | Head | HeadEnd·Jaw·Eye 는 버림 |
| Left/RightShoulder, Arm, ForeArm, Hand | Shoulder, Arm, ForeArm, Hand | |
| Left/RightLeg, Shin, Foot, ToeBase | UpLeg, Leg, Foot, ToeBase | SOMA 의 Leg=허벅지 |
| 손가락 24개/손 | Hand{Thumb,Index,..}1~3 | 4번째 관절(End)은 버림. 초기엔 손가락 생략 가능 |

## 3. `.pt` → BVH (GEM-X 의 `.venv` 에서 실행)
1. `torch.load` 로 `pred_soma_params_global` 읽기 → `global_orient`(T,3), `body_pose`(T,76,3 축각), `transl`(T,3), fps 는 `gem/inference/timing.py` 기준.
2. 축각 → 오일러(scipy `Rotation.from_rotvec(...).as_euler('ZXY', degrees=True)`), 위 표대로 이름 바꿔 BVH 계층(Mixamo 계층 순서)으로 기록. 오프셋(본 길이)은 MPFB 리그의 레스트 포즈 값을 사용.
3. 단위: SOMA 미터 → BVH 센티미터(Blender 임포트 스케일로 보정).

## 4. Blender 에서 붙이기 (MPFB 캐릭터 `.blend` 열고)
1. `bpy.ops.import_anim.bvh(filepath=..., axis_forward='-Z', axis_up='Y', rotate_mode='NATIVE', global_scale=0.01)` 로 모션 아마추어 임포트.
2. 이름이 같으므로(`mixamorig:*`) **본 이름 매칭 리타게팅**: 대상 아마추어 각 포즈 본에 `Copy Rotation`(World→World, 또는 Local) 제약을 걸고 Hips 에만 `Copy Location` 추가. 애드온 Rokoko/Auto-Rig Pro Remap 을 써도 동일한 이름 매칭.
3. `bpy.ops.nla.bake(frame_start, frame_end, only_selected=True, visual_keying=True, clear_constraints=True, bake_types={'POSE'})` 로 베이크 후 모션 아마추어 삭제.

## 5. 검증·내보내기
- 레스트 포즈 차이(SOMA T-포즈 vs MPFB A-포즈 약 45° 팔)가 가장 흔한 어긋남 → 어깨/팔 본 레스트 회전을 먼저 보정하고, 첫 프레임 스틸을 비교.
- 발 미끄러짐·지면 관통은 Hips `transl` 의 Z 오프셋으로 보정.
- 내보내기: 게임용 `bpy.ops.export_scene.fbx(use_selection=True, add_leaf_bones=False, bake_anim=True)` 또는 glTF.

## 6. 다음 할 일
- [ ] GEM-X 로 짧은 영상 1개 추론 → `.pt` 확보 (`scripts/predict.py`, `docs/DEMO.md`).
- [ ] `.pt → BVH` 변환 스크립트 작성(3단계) 후 4단계 스크립트화, 첫 프레임 스틸 비교.
