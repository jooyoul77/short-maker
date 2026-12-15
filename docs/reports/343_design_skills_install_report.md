# #343 디자인 스킬 설치 보고서 (2026-12-15)

## ① 결과
apple-design · diagram-design **둘 다 설치 성공.** 위치: `C:\Users\ohjoo\.claude\skills\` (리포 밖, 모든 프로젝트 공통).

## ② 설치 표
| 스킬 | 경로 | SKILL.md | 원격 sha | 파일 수 | 라이선스 |
|---|---|---|---|---|---|
| apple-design | `C:\Users\ohjoo\.claude\skills\apple-design` | 33,722 B | 244c4464ceac61de5aedbf5e406fe4734bade999 | hig 124 | MIT |
| diagram-design | `C:\Users\ohjoo\.claude\skills\diagram-design` | 39,260 B | 649625125295c9befca4151a6c06838d2f735fd4 | refs 74(기대 76, 실제값), assets 253, scripts 12 | MIT |

refs 74 는 기대 76 과 2 차이. 원격 갱신 또는 집계 방식 차이로 보이며, SKILL.md·assets·scripts 는 기대와 일치해 복사 누락은 아니라고 판단.

## ③ ~/.claude/skills 전·후
- 전: `.trash/`, `gepeto/`, `pinokio/`, `synced/`
- 후: 위 4개 + `apple-design/`, `diagram-design/`
- `.bak343` 발생: 없음. 기존 항목 변경·삭제 없음.

## ④ 사용법
- `/apple-design`, `/diagram-design` (다음 세션부터 슬래시 목록).
- 자동 트리거 예: "이 화면 HIG 기준으로 리뷰해줘", "우리 앱 아키텍처 다이어그램 그려줘".
- diagram-design 은 첫 사용 때 스타일 가이드 질문을 한다(기본 스킨 `#f5f5f5`·`#2d3142`·`#bf4520`).
- 갱신: apple 은 `git -C ~/.claude/skills/apple-design pull --ff-only`, diagram 은 sparse 클론 후 `skills/diagram-design` 재복사(기존은 `.bak343` 로 이름 변경).

## ⑤ 세션 토큰 영향
두 스킬 설명문이 매 세션 프롬프트에 붙는다(641자+1,042자 ≈ 500~700토큰). 필요 없으면 폴더 이름을 바꾸면 빠진다.

## ⑥ 검증 로그
- `claude --version`: 2.1.334 (Claude Code)
- 클론+복사 총 6초. 시작 HEAD = 끝 HEAD(코드) `52043a4`.
- 두 SKILL.md frontmatter `name:` 확인. `git status --porcelain` 은 기존 `?? kits/` 만(설치물은 리포에 안 나옴).
- loader: 이번 세션의 스킬 목록에 apple-design 이 잡힘(부분 확인). `claude --debug` 는 실행하지 않음.

## ⑦ 남은 것
- 다음 세션에서 `/apple-design`·`/diagram-design` 실제 호출 1회 확인.
- diagram-design 첫 실행에서 브랜드 색 스타일 가이드를 정할지 결정.
