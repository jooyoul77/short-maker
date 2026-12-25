# takt 속도 병목 계측·개선 재시험 (2026-12-25, `#8068901009`)

격리: `Test/takt_pilot/` 안에서만 실행(`opt/` 신설). Prod 큐·워커 무변경. 모델 haiku, 샘플 2건(slugify, wordcount).

## 1. 병목 분해 (takt 초기 = 3단계, 반복 3회, 로그 `phase_start/complete` 실측)
| 구간 | slugify | wordcount | 비고 |
|---|---|---|---|
| plan 실행 | 15.1s | 12.4s | 읽기 전용인데 LLM 1회 |
| implement 실행 | 13.6s | 13.2s | 실제 일 |
| review 실행 | 10.7s | 14.1s | pytest 권한 막혀 실행 못 함 |
| **판정(judge) 3회** | 4.0+3.5+2.6 = **10.1s** | 2.6+2.4+2.7 = **7.7s** | 규칙 라우팅용 LLM 호출. 순수 오버헤드 |
| 워크플로 합계 | 52.5s | 49.3s | |
| 프로세스 기동/worktree/커밋 | ≈2s(pipeline) | ≈4s(worktree) | wall 54.7s / 53.1s 에서 역산 |
- 에이전트 콜드스타트는 단계마다 새 세션이라 단계 수만큼 반복된다(실행 구간 하한 약 6~7초/단계).
- 파일 I/O는 무시 가능(수십 ms). 시간은 거의 전부 LLM 호출 횟수(실행 3 + 판정 3 = 6회)에서 나온다.

## 2. 개선안 실측 (`opt/fast-flow.yaml`, 단계 1개)
- 변경: plan·implement·테스트작성을 1단계로 병합 / 규칙이 1개면 judge 호출이 생략됨(실측: judge 이벤트 0건) / 검수는 LLM 대신 워크플로 밖 `pytest` 0토큰.
- worktree 는 `--pipeline`(미사용)으로 생략. 읽기 전용 단계 생략은 plan 병합으로 달성.
- 토큰 로그: `.takt/config.yaml` 에 `observability: {enabled: true, usage_events_phase: true}` 를 넣으면 단계별 토큰이 `*-usage-events.phase.jsonl` 에 남는다(`logging:` 키는 0.82.0 에서 거부됨). **달러 비용은 여전히 없음(토큰만).**

## 3. 전/후 비교 (같은 샘플, wall = 프로세스 시작~종료)
| 샘플 | 기존 GitHub `claude -p`(18초대) | takt 초기(3단계) | takt 개선본 + pytest 게이트 |
|---|---|---|---|
| slugify | 17s | 54.7s | **12.2s** (+pytest 1.0s, 통과) |
| wordcount | 20s | 53.1s | **12.4s** (+pytest 0.7s, 통과 8건) |

토큰(wordcount, 같은 조건에서 usage 로그 켜고 재측정): 
| | 출력 | 캐시 생성 | 캐시 읽기 |
|---|---|---|---|
| takt 초기 3단계(6회 호출) | 6,103 | 58,537 | 290,612 |
| 개선본(1회 호출) | 1,221 | 10,714 | 41,666 |
→ 출력 약 5분의 1, 캐시 읽기 약 7분의 1. (기존 `claude -p` 토큰은 json 에 비용 0.0095~0.0102달러, 토큰 분해는 미비교.)

## 4. 판정: **HYBRID 유지** (속도 목표는 달성, 도입 이유는 약해짐)
- 목표 ≤25초 달성(12초대). 기존 18초보다도 빠르게 나온 것은 프롬프트에서 탐색·README 읽기를 금지했기 때문이며, 같은 프롬프트를 기존 워커에 적용해도 비슷하게 줄 가능성이 높다(미측정).
- 그러나 1단계로 합치면 takt 의 핵심 가치(plan→implement→review 단계 강제)가 사라지고 `claude -p` + 4초 기동 오버헤드와 차이가 없다. 단계를 강제하면 다시 약 50초.
- 따라서 채택 후보는 "단계 강제 YAML"이 아니라 **"LLM 1회 + 0토큰 pytest 게이트 + 실패 때만 fix 1회"** 패턴이며, 이는 takt 없이 기존 워커에도 이식 가능. takt 교체는 이득 불확실 → 보류.

## 한계(정직 기록)
- 샘플 2건·haiku만, 반복 측정은 slugify 개선본만 2회(11.5s·12.2s). 로컬 qwen3:14b 검수 분업은 시간 문제로 **측정하지 않음**. fix 루프(실패 시 재시도) 시간 미측정. worktree 재사용 효과는 별도 측정 안 함(pipeline 으로 생략한 결과만).
- 개선본 pytest 는 `studio/.venv` 로 실행(시스템 python 에 pytest 없음).
- 산출물: `Test/takt_pilot/opt/` (fast-flow.yaml, run_opt.sh, optA/optB/orgB, *.log)
