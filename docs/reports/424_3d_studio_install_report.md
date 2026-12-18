# #424 3D 스튜디오 D: 설치 보고서

- 성공: Blender 5.2.6 LTS + MPFB 2.0.18 + MakeHuman 시스템 자산 설치, 스모크 5/5 통과
- 핵심: 정점 19158 · 기본 본 163 · Rigify 본 1090 · GLB 4,691,476 B · 설치 총 2.0G
- 소요: 설치 65.0초(2026-12-18 10:28:12 -> 10:29:17, 재시도 없음)

## 1. HEAD
- 시작 HEAD: `4eb5f15` (798f994 포함 확인)
- 끝 HEAD: 푸시 후 `git log` 참조(보고서 커밋)

## 2. 결과
| 항목 | 값 |
|---|---|
| RC | 0 |
| RESULT.ok | true (errors 없음) |
| blender | 5.2.6 LTS (build 7ff2de0bb2c1) |
| mpfb | 2.0.18 |
| smoke | 5/5 |
| vertices | 19158 |
| bones_default | 163 |
| bones_rigify | 1090 |
| glb_bytes | 4691476 |
| 소요 | 65.0 s |

## 3. 스모크 S1~S5
| 체크 | ok | 핵심 수치 |
|---|---|---|
| S1 | true | 모듈 `bl_ext.user_default.mpfb.services.humanservice`, manifest 존재 |
| S2 | true | 정점 19158 (object Human) |
| S3 | true | 본 163, deform 본 163, vertex_groups 291 |
| S4 | true | check_for_rigify true, metarig `Human.metarig` 213본, 생성 Rigify 1090본 |
| S5 | true | GLB 4691476 B, skins 1, joints 163, meshes 1, materials 0, animations 0 |

## 4. 설치물
| 항목 | 값 |
|---|---|
| blender.exe | `D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe` |
| toolchain.json | `D:\tools\3d-studio\toolchain.json` |
| 스모크 JSON | `D:\tools\3d-studio\out\smoke_day1.json` |
| blender zip sha256 | 005457c5228eb777adadc3587a8d8eef864cac730b92001f6cffd1918c1f033e (405,737,032 B) |
| mpfb zip sha256 | c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad (45,956,992 B) |
| assets zip sha256 | b542127a8e25547c7c29c19f2d1d2adb9a664c80396ecd694095dbc8028a0107 (280,737,770 B) |
| 전체 크기 | `du -sh` 2.0G |
| 자산 개수 | skins 23, clothes 40, hair 20, eyes 11, eyebrows 24, eyelashes 8, teeth 12, tongue 2, proxymeshes 7 |
| C: 미사용 | toolchain.json 에 보이는 경로 전부 D:/tools/3d-studio (확인함) |

## 5. 실패
없음.

## 6. 다음 단계
D2: `build_base.py` 로 기본 캐릭터 생성 + 스킨·헤어·의상(base_character.blend/character_definition.json)

RESULT {"ok":true,"rc":0,"smoke":"5/5","blender":"5.2.6 LTS","mpfb":"2.0.18"}
