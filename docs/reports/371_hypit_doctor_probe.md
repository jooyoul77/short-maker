# 371 hypit doctor 최소 프로젝트 점검

## 1. 3줄 요약
- 스킬(`~\.claude\skills\hypit`)은 설치돼 있고, `@hypit/hypit` 0.3.8 이 npx 로 실행된다(최신 버전과 일치).
- 최소 프로젝트(`D:\hypit-lab\probe`)에서 `doctor` 는 "No problems found"(0 diagnostics)로 끝났다. 단 런타임 프로필은 선택되지 않아 런타임 점검은 하지 않았다.
- Python 3.14.3 은 hypit 요구(3.10–3.13) 밖이라 이 PC의 기본 Python 으로는 맞지 않는다.

## 2. 환경
| 항목 | 이번 값 | #369 보고서 값 | 비고 |
|---|---|---|---|
| node | v24.14.0 | v24.14.0 | 같음 |
| python | 3.14.3 | 3.14.3 | 같음 |

## 3. 판정 표
| 항목 | 결과 | 근거 |
|---|---|---|
| 스킬 설치 | 설치됨 | `~/.claude/skills/hypit` 에 SKILL.md(28.7K), agents/, references/ 존재 |
| 실행 파일 `hypit` | 안됨 (PATH 에 없음), npx 경유로 실행됨 | `hypit --version` → `command not found`; `version --check` 는 npx 로 정상 출력 |
| `doctor` (최소 프로젝트) | 통과 (프로젝트 범위) — 런타임 프로필 미선택 | `Project D:\hypit-lab\probe` / `Runtime Profile not selected` / `✓ No problems found` / `0 diagnostics` |
| 업데이트 | 최신 | `@hypit/hypit 0.3.8` / `npm latest: 0.3.8 (matches installed)` |
| 로컬 런타임 준비 명령 | 확인만 (실행 안 함) | `runtime --help` → `runtime init\|use\|unset\|up\|status\|logs\|down [<profile>]` |
| Python 요구 (3.10–3.13) vs 실측 | 안 맞음 | `Python 3.14.3` |

## 4. 다음 단계
1. Python 3.13 이하 환경을 준비한 뒤 같은 `doctor` 를 다시 돌린다(현재 3.14.3 은 요구 범위 밖).
2. 런타임 점검이 필요하면 `hypit runtime init`/`use` 로 프로필을 고르고 `runtime status` 를 본다. 이번 작업에서는 실행하지 않았다(규칙 0.2).
3. 실제 레퍼런스 분석 프로젝트 위치를 정한다. 현재 `D:\hypit-lab\probe` 는 `package.json` 하나짜리 점검용이다.
- 아직 확인하지 못한 것: 프로그램·Chromium 준비 필요 여부(런타임을 실제로 올리지 않았으므로 근거 없음).

## 5. 증거 메모
- `D:\hypit-lab` 용량: 1.0K (`package.json` 1개). 저장소에는 커밋하지 않는다.
- 의존성 설치 0회, `runtime up`·`run`·`install` 0회.

RESULT: {"ok":true,"doctor":"pass","missing":["python 3.10–3.13 환경","런타임 프로필 미선택(런타임 점검 미실시)"],"hypit_version":"0.3.8","update":"latest","python_ok":false,"touched":["docs/reports/371_hypit_doctor_probe.md"],"head":"<sha>","pushed":false}
