# #355 생활 대비 임팩트 이미지 표준 모듈 — 보고서

1. `studio/tools/contrast_visual.py` 완성: 주제 → 스펙(3쌍) → 플레이트 1장 → 1920×1080·1280×720 합성까지 한 번에.
2. 시드 스펙으로 실물 생성 성공(z_image_turbo, rc 0), 테스트 7개 통과, QA 위반 0.
3. 눈 검수: 좌우 대비 선명·한글 정상·배지/헤드라인 비중첩 (아래 참고).

## 6필드
1. HEAD: 시작 `b17f4bf` · 끝은 워커 커밋 후 확정(지시서는 커밋하지 않음)
2. 만든 파일: `studio/tools/contrast_visual.py`, `tests/test_contrast_visual_355.py`, `studio/tools/LICENSES.md`(+2줄), 본 보고서, `output/contrast_355/`(gitignore), 스킬 `~/.claude/skills/article-to-art`
3. 게이트 아래 표
4. 눈 검수: 좌(차가운 콘크리트·라면 바구니)↔우(금괴 카트) 대비가 한눈에 읽히고, 한글 깨짐·겹침 없음. 헤드라인이 좌측 바구니 위를 일부 가리나 가독성 문제는 아님.
5. 못 한 것: 무료 LLM(`build_spec`) 실호출은 안 함(테스트에서 주입 검증만) · 헤드라인 위치와 소품 겹침 미세조정 · 드라이브 복사는 성공
6. `RESULT {"ok":true,"gates":"G1..G7","plate":"z_image_turbo","paths":3}`

## 게이트
| 게이트 | 결과 |
|---|---|
| G1 `--check` | rc 0 |
| G2 플레이트 1344×768 + 합성 2장 | 통과 |
| G3 `--check-image` 두 장 | 모두 OK(rc 0) |
| G4 pytest | 7 passed |
| G5 스킬 | `SKILL.md` 존재, 36→37개, settings.json 무변경 |
| G6 LICENSES.md | article-to-art(MIT)·Z-Image-Turbo(apache-2.0) 2줄 추가 |
| G7 본 보고서 | 충족 |

## 후보 3쌍
| id | left_ko ↔ right_ko | 왜 이 비유인가 |
|---|---|---|
| 1 | 만 원 장바구니 ↔ 명품 카운터 | 같은 계산대에서 구매력 차이를 직접 비교 |
| 2 (선택) | 라면 한 봉지 ↔ 금괴 카트 | 장바구니 크기 자체가 격차를 시각화, 가장 직관적 |
| 3 | 빈 냉장고 ↔ 가득한 냉장고 | 일상 공간으로 격차를 보여 주지만 숫자(만 원)와 연결 약함 |

## 이미지 (절대 경로)
- `D:\shorts-maker\output\contrast_355\plate_c2_30f183_z_image_turbo_e07109e6.png`
- `D:\shorts-maker\output\contrast_355\contrast_c2_30f183_1920x1080.png`
- `D:\shorts-maker\output\contrast_355\contrast_c2_30f183_1280x720.png`

## 다음에 할 일
- `숫자로 읽는 세상` 1분 쇼츠 첫 컷에 이 모듈 연결
- 롱폼 썸네일 A/B 후보 3장 자동 생성(후보 id 1·2·3)
- `--topic` 경로(무료 LLM) 실호출 1회 검증

`RESULT {"ok":true,"gates":"G1..G7","plate":"z_image_turbo","paths":3}`
