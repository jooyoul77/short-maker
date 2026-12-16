# #386 직행 스크립트 레인 보고서

- 요약 1: `DIRECT_SCRIPT:` 주문은 claude 없이 허용 목록 스크립트만 venv 파이썬으로 직접 실행(claude_cost $0.00).
- 요약 2: 신규 테스트 35 passed, 회귀 합계 173 passed.
- 요약 3: 구현은 무료 체인(nvidia/qwen)이 썼고, 클로드 직접 패치는 runner 4줄뿐(§2-G).

## ① HEAD
시작 HEAD `7bcee29`(pull 후, 기준 0c37fcb 이상) · 끝 HEAD/push SHA 는 `git log` 참고.

## ② 파일
| 파일 | 작성 |
|---|---|
| docs/specs/386_worker_direct_script_lane.md, docs/specs/386_coder_tasks/*.txt, tests/test_direct_lane_386.py, 이 보고서 | 클로드 |
| studio/direct_lane.py (신규), studio/worker.py, studio/queue/runner.py | 코더(무료 체인) |
| studio/queue/runner.py 4줄(payload 복사 3줄 + task 게이트 1줄) | 클로드 최소 패치(§2-G) — 코더 2회 실패 |

## ③ 게이트
G0 OK(queue/state.json 은 워커 소유라 스테이징 안 함) · G1 35 passed · G2 173 passed · G3 shell=True 0건, direct_lane 의 claude 는 claude_cost 만, process_direct_lane 에 claude 호출 0 · G4 6키 · G5 `scripts/rv_sian_html.py 2 D:\shorts-maker\studio\.venv\Scripts\python.exe` · G6 rc 0 · G7 OK · G8 커밋·푸시 · G9 구현 코드 직접 작성 4줄(최소 패치) · G10 아래 RESULT.

## ⑤ 코더
제공자 nvidia/qwen/qwen4-35b-a3b(--cloud-first). T0~T8·T10~T15 성공. 턴 상한(5)에 걸렸지만 실제 적용된 청크: T5·T9(return out 누락→T9b 재시도 성공)·T16·T19~T22. runner payload·게이트 edit 는 2회씩 실패 → 클로드 최소 패치. 설계 변경: 실패 처리를 `_direct_fail` 헬퍼로 분리(T21a/21b).

## ⑥ 클로드 턴 / ⑦ 코더 호출
클로드 약 12턴. 코더 호출 약 31회(청크당 1회 + 재시도), 상한 60 이내.

RESULT {"ok":true,"new_tests":"35 passed","regression":"173 passed","files":["studio/direct_lane.py","studio/worker.py","studio/queue/runner.py"],"claude_impl_lines":4,"report":"ok","start_head":"7bcee29","end_head":"see git log"}
