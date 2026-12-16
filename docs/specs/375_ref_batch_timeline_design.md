# 375 ref_batch 길이 필터·후보 확장·컷별 타임라인표 설계

## 1. 목적·범위
기존 `studio/ref_batch.py`(#374) 동작은 유지하고 4가지만 바꾼다.
(1) 길이 필터 (2) 후보 확장 재조회 (3) 요약 md 컷별 타임라인표 (4) Remotion 적용 포인트 줄.
구현은 무료 5단 체인(`studio.fallback_coder`)이 20~25줄 청크 11장으로 쓴다. 클로드는 설계·테스트 계약만.

## 2. 함수 계약 (변경 전/후)
| 함수 | 전 | 후 |
|---|---|---|
| `candidates` | `top(limit=max(limit*4,20))`, 4키 | `fetch_limit`(기본 `max(limit*10,50)`), 5키(+`duration` float/None) |
| `pick` | views·exists 검사 | views 뒤·exists 앞에 길이 검사 (`min_duration`,`max_duration`) |
| `select_targets` | (없음) | candidates→pick, 부족하면 `fetch_limit=200` 으로 1회만 재조회 |
| `render_summary` | 헤더+`_facts` 5줄 | `_facts` 아래 표 + `👉 Remotion 적용 포인트` |
| `main` | 인자 12개 | `--min-duration`,`--max-duration` 추가, 대상 선택은 `select_targets` |
새 헬퍼: `_clip _num _hit _brief _timeline_rows _row_screen _row_caption _row_media _row_sound _remotion_points`.

## 3. 상수
`DEFAULT_MIN_DURATION=15.0`, `DEFAULT_MAX_DURATION=120.0`, `EXPAND_FETCH_LIMIT=200`, `TIMELINE_MAX_ROWS=8`.

## 4. 길이 필터
경계 포함. `duration` None/키 없음/변환 불가는 통과. 0 은 해당 경계 해제. `--urls` 에는 미적용.

## 5. 후보 확장
첫 `top` limit=`max(limit*10,50)` → 미분석 pick 이 `limit` 보다 적으면 200 으로 딱 1회 재조회.

## 6. 타임라인표 5열
`| 시간(초) | 화면·대비 구성 | 실제 자막·강조 | 차용 이미지/자료 + 왜 썼는지(이유) | 사운드·호흡 |` + `|---|---|---|---|---|`.
행 소스: cuts → utterances → borrowed_sources → `-` 1행. 시간순, 최대 8행. 셀 `|`→`/`, 줄바꿈 제거, 비면 `-`.
시간 매칭 `_hit(t0,t1,w0,w1,pad=0.25)`.

## 7. Remotion 적용 포인트
`- 👉 Remotion 적용 포인트: 훅=… · 권장 블록=slots(없으면 media_slots) 앞 2개 · 핵심 패턴=motion[0]→rules[0].rule→hook.why→-`. 항상 1줄, 예외 금지, 220자 상한.

## 8. 청크 분할
T1 candidates · T2 pick · T3 select_targets+상수 · T4 _clip/_num/_hit · T5 _brief/_timeline_rows · T6 _row_screen/_row_caption · T7 _row_media/_row_sound · T8 _remotion_points · T9 render_summary · T10 argparse · T11 main 대상 선택. T3~T8 은 `# ==== NEXT ====` 마커 프로토콜.

## 9. 위험
① 374 테스트 `test_candidates_normalizes` 키 집합 1줄 보정 ② `edit` old 불일치 → read 후 정확 복사 ③ 필드 누락·빈 레코드 → `-` 안전 렌더.
