# #374 ref_batch 보고서

1. 배치가 돈다: `--dry-run`·0건 경로·실측 1건(`--limit 1`) 모두 rc 0.
2. 신규 테스트 15개 + 회귀(373, queue_store) 합쳐 57개 통과.
3. 실측 1건 성공(IWgUKYRjLYM, 약 36초). 단 8초짜리 쇼츠라 분석이 `auto_signal`/`low` 신뢰도로 얕게 나옴.

## 필드
- 시작 HEAD `c389ec7` (8e685ee 이상). 끝 HEAD: 커밋 SHA 는 최종 답에 적음.
- 파일: 설계서·테스트·코더 지시서 11장·스케줄 4파일·보고서 = 클로드 / `studio/ref_batch.py`(339줄) = 코더.
- 스케줄 등록 대기: `86_install_ref_batch_task.bat` 더블클릭 1회(매일 04:30, `shorts-ref-batch`). 등록은 실행하지 않았다.

## 코더 실행표
기본값(로컬 ollama 우선)은 약한 모델이 같은 함수를 4~5번 반복 기록해 T2~T4 가 중복됐다(T1 포함 폐기). `--cloud-first` + 지시서에 "성공 즉시 done" 한 줄을 넣고 T1~T4 를 다시 돌렸다(T1 은 write 로 덮어쓰기). 이후 T5~T11 은 한 번에 성공.

| 청크 | 제공자/모델 | 턴 | ok |
|---|---|---|---|
| T1~T4 (1차) | ollama/my-coder | 5 | 턴 상한, 중복 기록 -> 폐기 |
| T1 | openrouter/meta/muse-ember-1.1:free | 3 | ok |
| T2 | 同 | 3 | ok |
| T3 | 同 | 4 | ok |
| T4 | 同 | 3 | ok |
| T5 | 同 | 4 | ok |
| T6 | 同 | 3 | ok |
| T7 | 同 | 4 | ok |
| T8 | 同 | 5 | ok |
| T9 | 同 | 4 | ok |
| T10 | 同 | 4 | ok |
| T11 | 同 | 4 | ok |

(턴 수는 로그 순서 기준. 최종 11/11 ok, 코더 호출 총 15회.)

## 클로드 턴
약 8턴(확인·설계·테스트·지시서·코더 실행 2회·스케줄/실측·보고). `claude_code_lines: 0`.

## 게이트
| G | 결과 |
|---|---|
| G0 | 클로드 직접 구현 0줄 |
| G1 | 11/11 (위 표) |
| G2 | 15 + 회귀 57 passed |
| G3 | `--dry-run` rc 0, 계획 3건 출력, 네트워크 0 |
| G4 | 없는 radar DB 에서 rc 0, `후보 0` |
| G5 | `--urls` 2값 dry-run rc 0, 순서 유지 |
| G6 | 실측 1건 성공, rc 0, DB·요약·드라이브 사본 `G:\내 드라이브\shorts-queue\ref_reports\` 생성 |
| G7 | 스케줄 4파일 확인(경로·/ST 04:30·/TN) |
| G8 | 기존 4모듈 diff 0. `queue/state.json` 은 워커 변경이라 스테이징 안 함 |
| G9 | 아래 인용 |

## 요약 md 첫 블록
```
## 1. 킹받는 크리스마스 선물 #shorts #쇼츠 #크리스마스선물
- `IWgUKYRjLYM` · 조회 9,292,165회 · 8.0초 · Quick Knowledge
- 훅: - - "-" (-s)
- 컷/전환: 컷 1 · 전환 0 · 줌 0 · SFX 0
- 성우: -/- · - wpm · -
- 규칙: -
- 차용 자료: -
```
참고: 후보 선정이 조회수 기준이라 8초 영상처럼 분석할 내용이 없는 것도 뽑힌다.

## 다음 후보
①요약 md 링크 텔레그램 알림 ②`--min-duration` 추가·`--days 7` ③분석 결과를 `remotion_mapping` 으로 연결.

RESULT {"ok":true,"tests":15,"claude_turns":8,"claude_code_lines":0,"coder_ok":11,"coder_calls":15,"coder_provider":"openrouter/meta/muse-ember-1.1:free","dry_run":"ok","zero_candidates":"ok","sample":"ok","schedule_files":4,"scheduled_registered":false}
