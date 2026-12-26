# 야간 점검 2026-12-27 — 취약점 수정 + 3대장 성장 추적 현황

## 1. 수정한 것 (pytest 통과)
| 항목 | 내용 | 검증 |
|---|---|---|
| 표 이미지 열 폭 (`blog_table_image.py`) | 열마다 "가장 긴 띄어쓰기 단위" 폭을 먼저 보장하고 남는 폭만 비례 배분. 합이 넘치면 글자를 17pt까지 줄임. 줄바꿈도 띄어쓰기 우선. "가성비·확인완료·1,500W" 한 글자 줄바꿈 제거 | `tests/test_blog_table_image.py` 4개 통과, 샘플 `output/sample_table_fixed_20261227.png` |
| `_notify_pickle` 로그 누락 (`studio/worker.py`) | 코드 확인 결과 기록 안 되는 경로 2곳: ① 실행 전 종료 task(`executed` 아님)는 호출 자체를 안 함 ② `WORKER_PICKLE_CHILD` 재귀 가드는 조용히 return. 둘 다 `[pickle-notify] skip …` 1줄 추가 | `tests/test_worker_notify_pickle.py` 통과 |
| `.gitignore` | `output/` 가 이미 통째로 제외라 `output/review_scan/`·`review_smoke/`·`output/_*.txt` 는 이미 무시됨(`git check-ignore` 확인). `scratch_muse/` 는 디렉터리가 현재 없어 규칙 추가 안 함(생기면 추가) | 확인만 |

한계: ①의 원인은 코드 읽기로 추정한 것 — e2546d01 당시 실제 task 가 not-executed 였는지는 당시 로그가 없어 확인 못 함. 이제부터 로그로 구분된다.

## 2. 3대장 성장 추적 현황 (확인된 사실만)
**유튜브 `scripts/youtube_raw.py` (공개 RSS + 채널 페이지, 로그인 불필요)**
- 대상은 리빙픽·숫자로 읽는 세상·코지 블록 로파이. **infra-tech-kr 은 유튜브가 아니라 Blogger 블로그**라 이 스크립트 대상이 아님.
- `data/raw/` 에 스냅샷이 **2026-12-09 1건뿐**(당시 구독자 리빙픽 2 / 숫자 19 / 코지 1, 총조회 1,206 / 4,901 / 123). 이후 누적 없음.
- 작업 스케줄러에 `youtube_raw` 를 돌리는 등록이 **없음**(shorts-*/blog-* 12개 확인). → 매일 자동 누적 **안 됨**.

**블로그 `blog-index-check` (매일 09:30, 마지막 실행 12-26 결과 0)**
- `blog_auto/state/index_health.json`: 색인 2 / 미색인 3 / 불명 0, 모드 safe(하루 1편·링크 0).
- infra-tech-kr 은 `blog_auto/config.py` 의 Blogger 피드로 색인만 점검. 조회수·유입은 수집 안 함.

## 3. 빈 칸 (우선순위)
1. 유튜브 일일 스냅샷 스케줄 없음 → `youtube_raw.py` 를 매일 1회 등록하면 `delta_from` 으로 증감이 쌓인다(코드는 이미 있음, 등록만 필요).
2. infra-tech-kr 은 색인 여부만 있고 방문·조회 지표 없음(공개 RSS 로는 조회수 못 얻음 → 블로그 통계 로그인 필요, 로그인 건이라 자동화 안 함).
3. 전환(링크 클릭→구매) 자체 로그 없음. `growth_acquisition_playbook_20261223.md` 도 "공개 수치 없음 → 자체 로그 먼저"로 결론. 쿠팡 수익 수치는 로그인 화면이라 수동 입력 필요.
4. 숫자·구독자 모두 한 자릿수~두 자릿수라 증감 해석은 표본이 부족하다(추정 금지).
