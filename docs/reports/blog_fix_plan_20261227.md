# 블로그 시스템 판정 + 실행 설계표 (2026-12-27)

## 1. 테스트 결과
명령: `studio\.venv\Scripts\python.exe -m pytest tests -k "blog or littly or qa_naver" -q` (192초)
**359 PASS / 4 FAIL / 2703 deselected.** 코드·설정은 수정하지 않았다.

| # | 실패 테스트 | 원인 | 성격 |
|---|---|---|---|
| F1 | `test_blog_auto_publish_html::test_blogger_login_zero_retry` | 실제 상태 파일 `blog_auto/state/blogger_publish_lock.json`에 제목 `"t"`가 남아 있다. `publish()`가 `lock_get(title)`로 먼저 중복 처리해(`publish_blogger.py:223`) 드라이버를 부르지 않고 `published, error_code=""`를 반환한다. | 테스트가 운영 상태 파일을 오염시킴(`lock_set`에 path 미주입, `:251`·`:262`) |
| F2 | `test_blogger_fail_retries_once_then_publish_failed` | F1과 같다(`:223` 락 단락). | 위와 같음 |
| F3 | `test_blog_qa_content_gate::test_safe_mode_skips_link_rule` (`:22-23`) | 낡은 테스트. `naver_blog_poster.py:1163-1174`는 2026-12-26 지시로 safe 모드도 링크 0이면 FAIL하게 바뀌었다. `test_naver_blog_poster_assets::test_gate_applies_in_safe_mode`가 새 규칙을 확인하므로 두 테스트가 서로 모순된다. | 코드는 정상, 테스트가 낡음 |
| F4 | `test_naver_blog_poster_assets::test_footwarmer_draft_blocked_until_real_short_link` (`:47-49`) | 초안 `20261225_naver_footwarmer_v2_draft.md:38`에 실제 단축링크 `jNxGpUx5wa`가 들어갔다. 그래서 "단축링크 에러가 있어야 한다"는 가정이 깨졌다. | 낡은 테스트(목적 달성됨) |

운영 코드 버그가 아니라 **테스트·상태 격리 문제 4건**이다.

부수 관찰:
- 이번 pytest 실행 뒤 `docs/blog_drafts/_table_png/*.png` 2개가 modified로 잡혔다. 표 이미지 테스트가 추적 파일을 재생성하는 것으로 보인다. 커밋 전에 확인이 필요하다.
- `queue/`와 `state/`의 변경은 워커 몫이라 건드리지 않았다.

## 2. 구조 평가
**잘 도는 것(유지)**
- `blog_auto` 14개 이상의 단위 테스트군이 모두 통과한다. 대상은 ledger, guard, circuit, gates, slots, keywords, repair, retry, selftest, parity 등이다.
- 네이버 포스터의 `validate_post` 사진·태그·대가성 검증과 `content_gate`(이미지·링크·태그 ≥1)는 동작한다.
- SEO·QA 콘텐츠 게이트, 섹션형 제품 글, 워치독 철회, Blogger 인덱싱, 드라이브 초안, 표 이미지, 감사(`sm_blog_audit`·`sm_littly_audit`) 테스트가 통과한다.
- 로그인 0회 재시도 같은 안전 설계는 코드상 정상이다(`publish_blogger.py:245-246`).

**망가졌거나 반쪽짜리인 것**
- 테스트가 운영 락·상태 파일을 오염시킨다(F1·F2). 지금 락에는 `"t"`와 실제 글 제목이 섞여 있다.
- 규칙이 바뀔 때 테스트가 따라 바뀌지 않는다(F3·F4). 2026-12-26 지시 이후 테스트 정합이 안 됐다.
- 이번 검증은 단위 테스트만 돌렸다. 실제 로그인·발행 경로는 하드 룰상 실행하지 않았다. 그래서 라이브 경로의 건강 상태는 미확인이다.

## 3. 판정: **PATCH(부분 보강)**
- 근거 1: 실패 4건이 모두 테스트·상태 격리 문제이고, 운영 로직 결함이 없다.
- 근거 2: 363건 중 359건이 통과한다. 재작성하면 이 통과 이력과 2025~2026 사고 재발 방지 게이트(#224531676289 등)를 잃는다.
- 근거 3: 코드 약 6.9k줄에 걸친 게이트·락·서킷은 사고 대응으로 쌓인 것이라 재작성 위험이 크다.
- 예상 소요: PATCH 30~60분(Wave 1 병렬). REWRITE는 며칠이고 회귀 위험이 높아 비추천이다.

## 4. 실행 단위 (Wave 1, 파일 겹침 없음)
| 단위 | 대상 파일 | 고칠 내용 | 완료 검증 | 시간 |
|---|---|---|---|---|
| W1-A | `tests/test_blog_auto_publish_html.py` (+ 필요 시 `blog_auto/publish_blogger.py`의 `LOCK_FILE` 주입점) | 락 파일을 `monkeypatch`/`tmp_path`로 격리한다. `lock_set`·`lock_get` 경로를 주입하거나 `pb.LOCK_FILE`을 패치한다. 운영 락 파일의 `"t"` 항목은 워커가 정리하거나 W1-A 안에서 제거한다. | `pytest tests/test_blog_auto_publish_html.py -q` 후 락 파일에 `"t"`가 다시 생기지 않는지 확인 | 15분 |
| W1-B | `tests/test_blog_qa_content_gate.py` | `test_safe_mode_skips_link_rule`을 새 규칙으로 반전한다. safe 모드도 링크 0이면 `QA FAIL` 1건이 나와야 한다. 이름도 `..._applies_link_rule`로 바꾼다. | `pytest tests/test_blog_qa_content_gate.py tests/test_naver_blog_poster_assets.py -q` | 5분 |
| W1-C | `tests/test_naver_blog_poster_assets.py` (`:47-49`) | footwarmer 테스트를 "실제 단축링크가 있으면 `validate_post`가 `[]`"로 바꾼다. 또는 `tmp_path` 합성 초안으로 대체한다. W1-B와 같은 파일을 읽지만 수정은 다른 줄이라, 순차 적용이 안전하다(같은 에이전트가 B→C). | 위 명령 + `pytest tests -k "blog or littly or qa_naver" -q` 전체 0 FAIL | 10분 |
| W1-D | `tests/test_blog_table_image.py` 또는 해당 생성기 | 테스트가 추적 대상 `docs/blog_drafts/_table_png/*.png`를 덮어쓰지 않게 출력 경로를 `tmp_path`로 돌린다. 먼저 어떤 테스트가 쓰는지 확인한다. | 테스트 실행 후 `git status docs/blog_drafts/_table_png`가 깨끗한지 확인 | 15분 |

규칙 준수: 코드 레인 지시서는 커밋·push 하지 않고 워커가 대신 한다. 테스트는 `D:\shorts-maker\studio\.venv\Scripts\python.exe -m pytest tests\<파일> -q`로 돌린다.

## 5. Wave 2 (선택)
- 테스트가 `config.STATE_DIR`을 쓰지 못하게 하는 `conftest.py` 오토픽스처(`STATE_DIR`을 tmp로 리다이렉트)를 둔다. 같은 오염의 재발을 막는다. (30분)
- 규칙 변경 시 `BRAND_DESIGN_SYSTEM.md`·코드·테스트를 함께 고치는 체크를 PR 템플릿에 추가한다.

스킵·미확인 / 리스크: 라이브 로그인·발행 경로는 하드 룰 때문에 실행하지 않았다. 락 파일 `"t"` 정리는 운영 상태 수정이라 이번엔 건드리지 않았다.
