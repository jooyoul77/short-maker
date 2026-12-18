# #425 3D 스튜디오 D2: 앵커 캐릭터(anchor_v1) 베이스 생성 보고서

- 성공. Rigify 1,090본(deform 209) / 정점 34,664 · 삼각형 66,018 / GLB 15,568,608 bytes
- 엔진 BLENDER_EEVEE(폴백 아님) · 1080x1920 · samples 32 · 소요 22.2초
- 미리보기 PNG 2장 + build_result.json 드라이브 업로드 완료

## 1. HEAD
- 시작 HEAD: 728481f
- 끝 HEAD(보고서 커밋 전): 728481f

## 2. 결과
| 항목 | 값 |
|---|---|
| RC | 0 |
| summary.ok | true |
| seconds | 22.2 |
| render_engine | BLENDER_EEVEE (Workbench 폴백 아님) |
| height_m | 1.6873 |
| ground_z_after | bbox min z = -0.0032 (max z 1.6841) |

## 3. 캐릭터 구성
- 매크로: gender 1.0 · age 0.60 · asian 1.0 · height 0.56 · weight 0.45 · muscle 0.55 · proportions 0.62
- 스킨: middleage_asian_male
- 에셋: 눈 high-poly · 눈썹 eyebrow003 · 속눈썹 eyelashes01 · 치아 teeth_base · 머리 short04 · 정장 male_elegantsuit01 · 구두 shoes04
- 머티리얼: GAMEENGINE

## 4. 리그
- type rigify / metarig rigify.human_toes / object rig
- bone_count 1090 (기준 1,090 일치) / deform_bones 209
- identify_rig rigify_generated.human_toes / metarig_hidden true

## 5. 메시
| 객체 | 정점 | 삼각형 | 머티리얼 | 모디파이어 |
|---|---|---|---|---|
| anchor_body | 19158 | 36972 | 1 | ARMATURE, ARMATURE, MASK, MASK, MASK |
| eyebrow003 | 124 | 192 | 1 | ARMATURE, SUBSURF |
| eyelashes01 | 250 | 368 | 1 | ARMATURE, SUBSURF |
| high-poly | 1064 | 2040 | 1 | ARMATURE, SUBSURF |
| male_elegantsuit01 | 7613 | 14956 | 1 | ARMATURE, SUBSURF |
| shoes04 | 1722 | 3320 | 1 | ARMATURE, SUBSURF |
| short04 | 865 | 1050 | 1 | ARMATURE, SUBSURF |
| teeth_base | 3868 | 7120 | 1 | ARMATURE, SUBSURF |
| 합계 | 34664 | 66018 | 8 | |

## 6. GLB
bytes 15568608 · skins 1 · joints 1090 · meshes 8 · materials 8 · images 9
sha256 49e8f5a3ab016d3d364ea20133362c82419812b64e273bfd5577c9b83a8d6190

## 7. 미리보기 PNG
| 파일 | 크기 | bytes | lum_mean/std | 카메라 |
|---|---|---|---|---|
| preview_front.png | 1080x1920 | 1653692 | 0.5718 / 0.1844 | 0.0도, 4.375m |
| preview_34.png | 1080x1920 | 1660868 | 0.5743 / 0.1841 | 32.0도, 4.547m |

(눈으로 보는 검수는 금떵이·주열님 몫. 이미지는 열어보지 않음.)

## 8. 드라이브 업로드 (`G:\내 드라이브\shorts-queue\3d_exp\`)
- anchor_v1_preview_front.png 1653692
- anchor_v1_preview_34.png 1660868
- anchor_v1_build_result.json 10916

## 9. 오류
errors [] / warnings []. 로그의 glTF "More than one shader node tex image" 경고는 정보성이며 GLB 내보내기는 성공.

RESULT {"ok":true,"rc":0,"bones":1090,"glb_bytes":15568608,"engine":"BLENDER_EEVEE"}
