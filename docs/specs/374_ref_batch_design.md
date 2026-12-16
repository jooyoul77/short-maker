# 374 ref_batch 설계서

## 1. 목적
매일 새벽 radar DB 의 떡상 후보 중 아직 분석 안 한 영상 최대 N편을 `ref_analyze.analyze()` 로 3축 분석해 `data/ref_pipeline.db` 에 쌓고, 사람이 읽는 요약 md 를 다시 쓴다. 범위 밖: 3축 분석 자체(#373). 이 배치는 선택·실행·요약만 한다.

## 2. 모듈 상수
`DEFAULT_LIMIT=3` · `DEFAULT_MIN_VIEWS=10000` · `SUMMARY_NAME="ref_summary_latest.md"` · `OUT_DIR=ROOT/"out"` · `DRIVE_SUBDIR="ref_reports"`

## 3. 함수 계약
| 함수 | 입력 -> 출력 -> 실패 시 |
|---|---|
| `parse_urls(spec)` | list/tuple 또는 문자열(파일 경로면 줄 단위, `#` 주석 무시, 아니면 쉼표/공백 분리) -> 중복 제거 list[str] -> 값 없으면 `[]` |
| `candidates(*, limit, min_views, days, top)` | `top(limit=max(limit*4,20), days=days)` -> `{video_id,views,title,viral_score}` 목록 -> 예외 시 stderr 1줄 + `[]` |
| `pick(items, *, min_views, limit, exists)` | 후보 -> id 없음/중복/조회수 미달/기분석 제외, limit 도달 즉시 중단 -> 예외 없음 |
| `run_batch(targets, *, limit, analyze, dry_run, db_path, db_dir)` | 대상 -> `{ok,dry_run,planned,done,skipped,failed}` -> 항목별 Exception 격리 |
| `_facts(rec)` | 레코드 -> 5줄(훅·컷/전환·성우·규칙·차용 자료), 없는 값 `-` |
| `render_summary(records, *, generated_at, top_n)` | 레코드들 -> md 문자열 -> 빈 목록이면 안내 1줄 |
| `resolve_drive_dir(explicit, cands)` | 폴더 후보 -> 처음 존재하는 Path 또는 None -> 예외 없음 |
| `write_summary(md, *, out, drive_dir)` | md -> `{local,drive,error}` -> 드라이브 OSError 는 error 문자열 |
| `main(argv)` | CLI -> rc |

## 4. rc
0 성공(0건 포함) · 1 일부 실패(영상 실패 또는 요약 쓰기 실패) · 2 인자 오류(`--limit < 1`, `--urls` 빈 값)

## 5. 후보 dict
`{"video_id": str, "views": int, "title": str, "viral_score": float|None}`

## 6. run_batch 반환
`{"ok": bool, "dry_run": bool|None, "planned": [str], "done": [{"target","video_id"}], "skipped": [{...}], "failed": [{"target","error"}]}`

## 7. 요약 md 포맷
헤더 3줄(생성·영상 N건 (요약 상위 M건)·출처) + 레코드 블록(`## i. 제목` / `- video_id · 조회 · 초 · 채널` / 훅·컷·성우·규칙·차용) + 끝줄 안내. 빈 records 는 안내 1줄.

## 8. 데이터 흐름
`candidates()`(radar DB) -> `pick()` -> `run_batch()`(순차 analyze) -> `list_records()`+`load_record()` -> `render_summary()` -> `write_summary()`(로컬 + 드라이브 사본)

## 9. 청크 분할표
T1 헤더/상수 · T2 parse_urls · T3 candidates · T4 pick · T5 run_batch · T6 _facts · T7 render_summary · T8 resolve_drive_dir · T9 write_summary · T10 main 앞 · T11 main 뒤. 각 20~25줄, `# ==== NEXT ====` 마커 + edit.

## 10. 위험
1. 2048토큰 절단 -> 청크 20~25줄, 청크마다 AST 확인.
2. edit 불일치 -> 마커가 파일에 정확히 1곳, 실패 시 지시서 1회 재호출.
3. 드라이브 폴더 없음/쓰기 실패 -> 로컬 성공이 기준, 드라이브는 best-effort.
