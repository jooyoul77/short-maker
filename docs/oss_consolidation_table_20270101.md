# HyperFrames 통합 후보 표 (목록만 · 삭제·운영 반영 없음)

근거: `docs/installed_oss_inventory.md`(상태 열)와 `docs/complete_project_oss_list_20261230.md`. 용량·라이선스는 두 문서 모두 대부분 "미확인"이라 이 표도 미확인으로 둔다.

**먼저 알아 둘 것**: HyperFrames 0.10.10 + GSAP 3.15 는 이미 `tools/overlay` 에 설치되어 "사용중"이다. 새로 까는 것이 아니라 이미 있는 엔진을 시안·본 렌더 공용 엔진으로 넓힐지의 문제다.

## A. HyperFrames 안으로 이식할 알짜 (이미 설치·사용중)
| 항목 | 위치 | 쓰임 | 이식 방식 |
|---|---|---|---|
| ECharts 6.1 / `echarts.min.js` | `sm\engines\remotion`, `tools\vendor` | 경제·통계 차트 | HTML 안에 `<script>` 로 그대로 포함(빌드 불필요) |
| GSAP 3.15 | `tools\overlay`, `Test\real_oss_run\mf` | 타이밍·이징 연출 | HyperFrames 타임라인과 같은 엔진 계열, 그대로 사용 |
| FFmpeg 9.1 | PATH | 합성·음성 처리 | 공용 유지(이식 대상 아님) |
| faster-whisper 1.2.1 | `studio\.venv` | 자막 단어 타이밍 | 공용 유지 |
| VoxCPM2 + clean_ref | `Test\voxcpm2\venv` | 음성 표준 | 공용 유지(영구 표준) |
| `Test\all_oss_examples` (카탈로그) | `Test\` | 예제 목록 | 참고용으로 유지 |
| 푸드워머 v5 연출(쿨→웜·글로우·김·배지) | `scripts/foodwarmer_sian_v5.py` | 제품 쇼츠 온기 연출 | CSS/SVG 로 옮길 때 기준 사양 |

## B. 판단 보류 (HyperFrames 시험 뒤 결정)
| 항목 | 위치 | 보류 이유 |
|---|---|---|
| Remotion 4.0.550 | `sm\engines\remotion`, `studio\fusion\remotion` | 지금 본 렌더 엔진. HyperFrames 가 대체 가능한지 샘플 1편으로 확인 전에는 유지 |
| `Test\design_engines` (html-ppt-skill, motionforge, sphyrex-vox-skill, explainer-video) | `Test\` | HTML 시안 계열, 기능이 겹치는지 비교 필요 |
| `Test\real_oss_run` (ev, mf, ppt, vox) | `Test\` | 위와 같음 |
| `Test\docu_tools` (OpenMontage, reelkit, revideo, kaestral) | `Test\` | 영상 도구 시험, 기능 겹침 비교 필요 |
| `Test\gh_top18_custom` | `Test\` | 인기 18개 커스텀 계획, 계획서만 참고 |

## C. 삭제 후보 (무거운 시험·휴면 폴더, **주열님 OK 전 삭제 금지**)
| 항목 | 위치 | 상태 | 비고 |
|---|---|---|---|
| Applio venv | `Test\applio\venv` | 보류 | venv 만 8.0G(문서 기록) |
| CosyVoice2 | `Test\cosyvoice2\venv`, `D:\tools\CosyVoice` | 보류 | TTS 비교용, 표준이 VoxCPM2 로 확정 |
| ACE-Step 1.5 / DiffRhythm / YuE | `D:\tools\…`, `models_audio` | 보류 | 음악 생성, 현재 쇼츠 파이프라인 미사용 |
| LivePortrait / MediaPipe venv | `D:\tools\liveportrait`, `lp-venv`, `mp-venv` | 보류 | 얼굴 애니메이션, 미사용 |
| Blender 실험 | `Test\blender_lab_v2` | 보류 | vendor 포함, 3D 규격은 별도 문서 기준 |
| 개별 파일럿 | `Test\depth_pilot`, `earshot_smoke`, `treegen`, `takt_pilot`, `mapcast` | 보류 | earshot_smoke 는 효과음 원본이 있을 수 있어 확인 후 |
| 외부 스튜디오 클론 | `external_studios\` (hildegard, opsis, shotforge) | 보류 | **불가침 목록, 손대지 않음** |
| 루트 잡동사니 | `D:\` 의 botty, rockylab, storygen-studio 등 | 미확인 | 내용 미확인이라 판단 불가 |

## 스킵·미확인 / 리스크
- 폴더별 실제 용량(`du`)은 이 표를 만들 때 재지 않았다(문서 기록만 인용).
- `Test\`·`D:\tools` 안에 다른 프로젝트가 참조하는 파일이 있는지 grep 하지 않았다. 삭제 전 참조 확인이 필요하다.
- `external_studios`, `kits`, `models_*`, `tts_venv` 는 불가침 목록이라 삭제 후보에서 제외한다.
- 라이선스는 HyperFrames(Apache 2.0, 피클 확인)만 알려져 있고 나머지는 미확인.
