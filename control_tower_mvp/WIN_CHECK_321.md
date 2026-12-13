# WIN_CHECK_321 — control_tower_mvp 윈도우 실측 (2026-12-14)

## 1. venv 생성 + 설치
- `py -3.14` = Python 3.14.3, `.venv` 생성, `pip install -r requirements.txt` 성공. 설치 시간 약 25초 (venv 생성 포함).
- 참고: pip 25.3 → 26.3.1 업데이트 안내만 있음(업그레이드 안 함).

## 2. 버전 (pip list)
| 패키지 | 버전 |
|---|---|
| streamlit | 1.68.0 |
| pandas | 3.1.2 (streamlit 의존성으로 설치됨) |
| psutil | 7.2.2 |
| pytest | 9.2.0 |

## 3. pytest tests -q (마지막 줄들)
```
..........................                                               [100%]
26 passed in 3.04s
```
실패 없음.

## 4. collector.py --once
- 종료코드 0, 약 0.1초 (collector 자체 보고 0.1s)
- 출력: `[2026-12-14 00:40:22] 수집 완료 worst=yellow 실패한 원본=없음 (0.1s)`
- config.json 의 실제 D:/G: 경로 사용.

## 5. tests\verify_readonly.py
```json
{
  "exit_code": 0,
  "seconds": 0.18,
  "peak_rss_mb": "25.1",
  "sources_unchanged": true,
  "git_status_unchanged": true,
  "collector_stdout": [
    "[2026-12-14 00:40:22] 수집 완료 worst=yellow 실패한 원본=없음 (0.1s)",
    "PEAK_RSS_MB=25.1"
  ],
  "collector_stderr": ""
}
```

## 6. 마지막 state (data/system.db, ts 2026-12-14 00:40:22, worst=yellow)
| 규칙 | 색 | 제목 | detail (앞 150자) |
|---|---|---|---|
| R-01 | green | 워커 하트비트 | 마지막 박동 2026-12-14 00:40:15 (7초 전) |
| R-01b | green | 워커 하트비트(지연) | 마지막 박동 2026-12-14 00:40:15 (7초 전) |
| R-02 | green | 연속 실패 | consecutive_failures=0 (출처 heartbeat) |
| R-03 | green | 실행 중 작업 | 진행 중. claude_task_321_control_tower_win_check / 클로드 작업 중 (끝나면 100%) 10% / 마지막 갱신 2026-12-14 00:39:41 |
| R-04 | green | 진짜 대기 | 진짜 대기 파일 없음 / 루트 잔여 복사본 4건(처리됨), 오래된 미처리 2건(잔여 의심) |
| R-05 | yellow | dead_letter | 확인 필요 3건 (이미 있던 항목) |
| R-06 | yellow | 워치독 로그 | 워치독 오탐 가능 (실제 대기 파일이 없는데 stall 로 기록됨). 마지막 줄 2026-12-14 00:39:01 stall: 대기 작업이 안 집혀 갑니다: claude_task_258_gif_blink_musetalk.txt(924분), claude_task_299 |

R-04 상세 (state.root):
- 진짜 대기(pending): 0건
- 루트 잔여 복사본(leftovers, 처리됨) 4건: claude_task_258_gif_blink_musetalk.txt(925.6분), claude_task_299_extract_sub_sunCx-MmhNk.txt(122.7분), claude_task_320_probe_env_for_oss_dashboard.txt(57.9분), claude_task_321_control_tower_win_check.txt(2.4분, 지금 이 작업)
- 오래된 미처리(orphans, 잔여 의심) 2건: claude_task_v4.txt(약 15894분), claude_task_v5.txt(약 15875분)
- done_count 1243, root_total 6
- errors(읽지 못한 원본): 없음 (`{}`)

## 7. 화면 (streamlit)
- 시작 전 8501 사용 중 아님 → 1개 기동(127.0.0.1:8501, headless).
- 15초 후 `/_stcore/health` → HTTP 200, 본문 `ok`.
- 해당 프로세스(PID 34012) 메모리 RSS 67.6MB (자식 없음). 첫 페이지 요청 후 측정. 최대값 연속 추적은 안 했고 1회 측정값임.
- 종료: PID 34012 만 terminate. 종료 후 8501 LISTEN 없음 확인. (런처 PID 16984, 백그라운드 셸 PID 29969 도 남아 있지 않음.)

## 8. 막힌 것
없음.

## 9. 제안 (코드는 수정하지 않음)
- R-04: leftovers 4건 중 이름이 현재 실행 중 작업(321)과 같은 것도 "처리됨"으로 세어짐. 실행 중 작업은 따로 표시하면 오해가 줄어듦.
- R-06: 워치독의 258·299 stall 기록은 이미 처리된 파일에 대한 것이라 오탐 판정이 맞음. 다만 루트 잔여 복사본(258, 299)은 정리 후보.
- orphans v4/v5 (약 11일 경과)는 사람이 확인 후 정리할지 판단 필요.
- 콘솔이 cp949 라 한글 출력이 깨짐. DB를 직접 읽는 스크립트는 `PYTHONUTF8=1` 또는 파일로 출력해야 함 (앱·collector 에는 영향 없음).
- 이 작업 중 `.venv`, `data/system.db`, `data/verify.db`, `logs/` 가 control_tower_mvp 안에 생김(규칙 범위 내). `.venv` 와 `data/` 가 .gitignore 에 있는지는 확인하지 않음.
