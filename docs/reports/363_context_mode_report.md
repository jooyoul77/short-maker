# #363 context-mode 플러그인 설치·실측 검증 보고서

1. **설치 안 됨(아니오)** — `node` 가 v24.14.0 으로 요구 버전 `>=24.15.0` 에 못 미쳐 §4-A 에 따라 설치를 하지 않았다.
2. 버전: node `v24.14.0` · claude `2.1.347 (Claude Code)`
3. 경고: 설치하지 않았으므로 다음 큐 작업에 훅이 걸리지 않는다. 나중에 설치하면 user 스코프라 그 뒤 첫 작업이 첫 실전 시험이다.

## 1. 환경
| 항목 | 값 |
|---|---|
| node | v24.14.0 (필요 24.15.0) |
| npm | 11.9.0 |
| git | 2.52.0.windows.1 |
| git-bash | /usr/bin/bash.exe 있음 |
| claude | 2.1.347 (`claude plugin` 서브커맨드 있음) |
| gemini | 없음 (`No such file or directory`) |
| 시작 HEAD | b4ada7e |
| 끝 HEAD | 커밋 후 최종 보고에 기재 |

## 2. Claude 설치
판정: `skipped` (Node 미달). 마켓 추가·설치 명령은 실행하지 않았다. 설치 시도·우회 0회.

## 3. 검증
수행 안 함. `claude plugin list` 확인 불가(설치 안 함). 로그는 `data/363/preflight.log` (커밋 대상 아님).

## 4. Gemini
`none` (gemini CLI 미설치).

## 5. 적용 시점·위험 / 올리는 방법
- Node 올리기(사람이 실행): 관리자 PowerShell 에서 `winget install OpenJS.NodeJS.LTS` 후 새 창에서 `node -v` 가 24.15.0 이상인지 확인. 그 뒤 이 지시서를 재투입. LTS 가 24.15.0 미만이면 해당 버전을 직접 지정해야 한다.
- 설치 후 되돌리기: `claude plugin disable context-mode` / `claude plugin marketplace remove context-mode`
- MCP 서버가 `node` 를 쓰므로 node PATH 유지 필요.

## 6. 주열님이 할 일
Node 를 24.15.0 이상으로 올린 뒤 #363 재투입.

## 7. 하지 않은 것
Node 업그레이드, 설정 수동 편집, 코드 수정, 플러그인 설치, 업로드 모두 0회.

## 8. 턴 표
| 턴 | 도구 수 |
|---|---|
| 1 preflight (+pull) | 1 |
| 2 보고서·커밋·푸시 | 2~3 |

RESULT {"ok":false,"reason":"node_below_24_15_0","node":"v24.14.0","need":"24.15.0","upgrade":"winget install OpenJS.NodeJS.LTS (관리자 PowerShell) 후 새 창에서 node -v 확인 → 이 지시서 재투입","installed":false,"claude_turns":2,"files_changed":1,"code_changed":false,"head":"see-final-report"}
