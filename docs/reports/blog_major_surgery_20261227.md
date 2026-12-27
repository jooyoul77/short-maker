# 블로그 시스템 대수술 — 진단·설계 (2026-12-27)

범위: 로컬 코드·단위 테스트·문서만. 외부 접속·발행·수정 실행 없음.

## 1. 현황 진단

| 영역 | 파일 | 상태 | 문제 |
|---|---|---|---|
| 구글 자동 발행 | `blog_auto/config/blog_auto_schedule.json` | `"autopublish": false` | `run.py:603` 이 `--due` 에서 초안만 만들고 멈춤 → 4일 dry 정지의 직접 원인(코드 버그 아님, 설정값) |
| 구글 새 글 | `blog_auto/publish_blogger.py` | 있음 | `_drive` 는 `BLOGGER_EDIT/new` 만 연다. 기존 postId 수정 경로 없음 |
| 구글 단발 | `tools/publish_blogger_once.py` | 있음 | 새 글 전용 |
| 구글 수정 | `tools/update_blogger_post.py` | **없었음 → 신규** | postId 수정, dry-run 기본, `--apply --confirm <postId>` |
| 구글 중복 | `publish_blogger.lock_get/lock_set`, `feed_has` | 제목 슬러그 잠금만 | 수정·재발행·타 슬롯 간 비교 없음 |
| 네이버 발행 | `blog_auto/publish_naver.py`, `naver_blog_poster.py` | 있음 | 같은 제목이 logNo 2개(`224531936749`/`224531945507`)로 올라가도 막는 곳 없음 |
| 네이버 회수 | `blog_auto/retract.py` | `--status/--plan/--apply --confirm` (비공개 전환, 삭제 없음) | 중복 한 쌍 중 어느 쪽을 회수할지 고르는 로직 없음 |
| 주제 중복 | `blog_auto/dedup.py` | 키워드 토큰 14일 | 제목·소스키 완전일치와 "수정 대상 자기 자신 제외" 없음 → 이번에 추가 |
| 보고 | (없음) | — | 보고에 적은 파일이 실제 있는지 확인 없음 → `dedup.assert_files_exist` 추가 |
| 스타일 | `docs/notes/infra_tech_kr_style.md` | 23줄 | 수정 시 본문 규칙(1,300~2,000자, 쿠팡 링크 0건 F-041)은 `blog_feedback_rules.json` 에 있음. 수정 경로는 아직 이 게이트를 거치지 않음 |
| 네이버 카테고리 | `blog_auto_schedule.json` | 슬롯별 `category`/`category_no` | `리빙픽` 카테고리가 없어 `11` 로 떨어진 건은 **미확인**(스케줄 전체 매핑 대조 안 함) |
| 네이버 표 PNG·다이제스트 불일치 | `images.py` 등 | **미확인** | 이번 범위에서 코드 추적 안 함 |

## 2. 이번에 넣은 코드

- `tools/update_blogger_post.py` — `update_post()`; 기본 dry-run, 적용은 `--apply` + `--confirm <postId>`(불일치 시 거부), 로그인 풀림은 재시도 0회 `needs_login`, 입력 파일 없으면 종료 2, 다른 글과 제목 중복이면 거부(자기 자신 허용).
- `blog_auto/dedup.py` — `title_key`·`source_key`·`find_duplicates`·`would_duplicate`·`missing_files`·`assert_files_exist`.
- `tests/test_update_blogger_post.py` — 8개, 전부 통과(브라우저 호출 없음, driver 주입).

## 3. 6번 방 1탭 버튼 연동 설계 (미구현)

원칙: 클릭 = 계획(dry-run) 결과 카드 확인 → 두 번째 탭이 `--apply --confirm`. "외부 공개 발행 1탭 컨펌" 규칙과 일치.

| 버튼 | 동작 | 호출 |
|---|---|---|
| 🔍 중복 점검 | 장부(`ledger`)·RSS 로 `find_duplicates` → 쌍 목록 카드 | 읽기 전용 |
| ✏️ 구글 수정 | 카드에 postId·제목·본문 글자수 → [적용] | `update_blogger_post.py --post-id X ... [--apply --confirm X]` |
| 🧹 네이버 정리 | 중복 쌍 중 최신 logNo 를 회수 후보로 제시 → [적용] | `blog_auto.retract --plan` → `--apply <logNo> --confirm <logNo>` |
| ▶️ 구글 발행 허용 | `autopublish` 가 false 인 이유를 카드에 표시. 기본은 이번 한 건만 `--slot blogger_0800 --approve` | 설정 파일은 바꾸지 않음 |

연결 지점: `studio/publish_channels_blog.py` 의 `blogger_status()` 에 `dup_pairs`, `autopublish` 값을 얹고, 버튼 핸들러는 `tools/event_router.py` 쪽 기존 콜백 규칙을 따른다(핸들러 위치는 이번에 확인하지 못함 — 구현 시 Graphify 로 확인).

발행 직전 가드(공통): `dedup.would_duplicate(title, recent_rows, source=...)` → dup 이면 발행 대신 수정 제안 카드. 보고 직전 `dedup.assert_files_exist(보고에 적을 경로들)`.

## 4. 남은 한계

- 실제 블로거 편집 화면의 `업데이트` 버튼 aria-label 은 실측 전(`업데이트`→`게시` 순으로 시도). 첫 `--apply` 는 Test 계에서 1건으로 검증 필요.
- 장부에 블로거 `postId` 가 따로 저장되지 않아(URL 만) 수정 대상 postId 는 호출자가 넘겨야 함.
- 네이버 카테고리 `11` 폴백·표 PNG·다이제스트 불일치 원인은 미조사.
- 6번 방 버튼은 설계만, `autopublish` 값은 건드리지 않음(발행 재개는 주열님 판단).
