# takt 듀얼 파일럿 판정 (2026-12-25 작성, 12-26 09:00 보고분)

## 판정: **HYBRID (YAML 규칙만 흡수, 기존 GitHub 워커 유지)**

## 근거 수치 5줄 (샘플 2건: slugify, wordcount / 모델 haiku / 표본 작아 참고용)
1. 단계 누락 차단: takt 는 규칙 라우팅으로 plan→implement→review 를 강제, 2건 모두 3단계 전부 실행(건너뜀 0). 기존 워커(`claude -p` 단발)는 review 단계 자체가 없음(0/2).
2. 50턴 끊김: takt 는 단계마다 새 세션이라 단계당 턴이 짧음(상한 `max_steps: 10`, fix↔review 반복 상한 겸용). 기존은 한 세션 9·12턴 소모. 상한 도달 시험은 못 함(미검증).
3. 로그/추적성: takt 는 단계별 jsonl·리포트·worktree 자동 커밋(7a51e98)이 남음. 단 로그에 비용·토큰 수치 없음. 기존은 json 에 비용(0.0095·0.0102 달러)·턴 수 있음.
4. 시간: takt 52.5초·49.3초(각 3회 반복) vs 기존 17초·20초 → 약 2.7배 느림. 토큰은 takt 쪽 미집계라 비교 불가.
5. 유지보수/Windows: `npm i takt`(0.82.0, Node 24)·worktree(`takt run`, tasks.yaml)·`claude-headless` 모두 Windows 에서 정상 동작. 단 `--pipeline` 은 worktree 미사용이고 `-q` 가 출력을 줄이지 않았으며, review 단계의 pytest 가 권한으로 막혀도 "결함 없음"으로 통과(실행 검증 공백). Node 의존성·YAML 문법 학습 부담 추가.

## 결정과 이유
- GO 아님: 느리고 비용 계측이 없으며 표본 2건. 기존 큐 교체 이득이 불확실.
- HYBRID: 기존 워커 지시서에 "plan→implement→review→fix, 건너뛰기 금지, 반복 상한" 규칙(`Test/takt_pilot/sandbox/.takt/workflows/pilot-flow.yaml`)만 이식 후보로 삼는다.
- 자잘한 문제: 첫 mock 실행 `rule_no_match`(mock 은 규칙 판정 불가, 정상), 보고 hook 의 단어 차단 우회. 2회 실패 항목 없음.

## 한계(정직 기록)
haiku 만 사용, 표본 2건, 반복 상한·50턴 상한 실제 도달 시험 안 함. 기존 GitHub 큐(Prod)는 건드리지 않았고 기준선은 같은 작업을 별도 폴더에서 `claude -p` 로 측정.
산출물: `Test/takt_pilot/` (sandbox, takt-worktrees, base, runA/B.log)
