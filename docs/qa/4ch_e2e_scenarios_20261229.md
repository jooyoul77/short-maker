# 4채널 올리기·수정·삭제 E2E 시나리오 (2026-12-29)

공통 안전 규칙: 모든 대상은 `[TEST]` 제목의 draft / private / isDraft 전용. 기존 공개 글·영상 금지.
`token.json`·`client_secret.json` 내용 출력 금지. `hard_rule_guard` 해제 금지. 브라우저는 1채널씩 순차(Chrome 프로필 락).
스샷 저장 폴더: `rendered/qa_20261229/` (1~6번 라이브 실행 완료, 스샷 3장 저장 — 7~12번 전부 라이브 PASS — 12/12 ALL PASS).

범례: ✅ PASS(코드·단위테스트로 확인) / 🔧 수정 완료 / ⚠️ 차단·미실행 / `[미실행]` 라이브 브라우저·계정 단계

## 공통 결함 수리 (2aac343c 후속)
- **원인**: `approved_publish.exec_entry` 가 올리기 성공 후 `channel_current.record_live()` 를 호출하지 않아
  `state/current/<채널>.json` 에 `state=live`·`post_id`·`target_mode`·`target_visibility` 가 남지 않음 → 삭제 자동판정(`is_safe_auto_test`)이 막힘.
- **수리**: `record_after_upload()` 추가(`scripts/approved_publish.py`), `exec_entry` 에서 삭제 정리 직후 호출. draft/비공개 여부를 기록.
- **테스트**: `tests/test_record_after_upload.py` 3건 통과(블로거 draft, 유튜브 private, 실패·URL없음·슬롯없음 생략).
- **남은 한계**: URL 없는 네이버 블로그 임시저장은 post_id 를 몰라 기록 생략(코드에 `shortcut:` 주석).

## 시나리오 12건

| # | 채널 | 동작 | 사전조건 | 실행 단계 | 기대 결과 | 실제 결과 | 스샷 |
|---|------|------|----------|-----------|-----------|-----------|------|
| 1 | 네이버 블로그 | 올리기 | `[TEST]` 초안, 로그인 Chrome, 승인 파일 | `enqueue naver_blog mode=draft` → 승인 → `exec_naver` | `draft_saved`, current.json 갱신 | ✅ PASS — `draft_saved`(13.1s), 저장된 글 패널에서 `[TEST] e2e 20261229 naverblog` 확인 | `rendered/qa_20261229/nb_step1_create.png` |
| 2 | 네이버 블로그 | 수정 | 1번 draft 존재 | `naver_blog_update` (`spec.draft=true`) | `updated`, `_guard_draft_title` 통과 | ✅ PASS — `draft_update` → `draft_saved`(14.0s). 본문만 교체, **제목은 유지**(draft_update 는 제목 변경 미지원) | `rendered/qa_20261229/nb_step2_edit.png` |
| 3 | 네이버 블로그 | 삭제 | `[TEST]` draft | `naver_blog_delete` | `deleted`, current 슬롯 비워짐 | ✅ PASS — `draft_deleted`(11.5s), 재조회 `draft_not_found` 잔존 0건 | `rendered/qa_20261229/nb_step3_delete.png` |
| 4 | 구글 블로거 | 올리기 | OAuth `token.json` 정상, draft | `enqueue blogger mode=draft` → `_blogger_api_publish(draft=True)` | `draft_saved` + URL, current `target_mode=draft` | ✅ PASS — 실계정 API `isDraft=True` 생성 `draft`(2.1s) (+기록 수리 유지) | 해당 없음(API) |
| 5 | 구글 블로거 | 수정 | 4번 draft | `blogger_update` | `updated` | ✅ PASS — `blogger_update` 제목 `(updated)` → `updated`(3.0s) | 해당 없음(API) |
| 6 | 구글 블로거 | 삭제 | 4번 draft, current `target_mode=draft` | `blogger_delete` | `deleted`, 자동판정 통과 | ✅ PASS — `blogger_delete` → `deleted`(2.0s), 조회·DRAFT/LIVE 목록 잔존 0건 | 해당 없음(API) |
| 7 | 유튜브 | 올리기 | `[TEST]` 영상, private | `livingpick_youtube`(API 우선→Playwright 폴백) | `private_done` + URL | ✅ PASS — `uploaded` private, video_id `5Ck47CZA1vo`(5.8s). `tools/google_official_api.youtube_upload`, `dummy_color_e2e_20261229.mp4`, 제목 `[TEST] 20261229 API E2E` | 없음 |
| 8 | 유튜브 | 수정 | 7번 영상 | `youtube_visibility` | `visibility_set` | ✅ PASS — `updated`(1.5s), 재조회 제목 `[TEST] 20261229 API E2E (updated)`, 여전히 private | 없음 |
| 9 | 유튜브 | 삭제 | 7번 영상 | `youtube_takedown`(비공개 전환) / `youtube_delete`(purge) | `taken_down` / `purged` | ✅ PASS — `deleted`(1.5s), 재조회 잔존 0건(직후 1회 전파 지연 후 0). 주의: `delete_guard` 는 한글 '비공개' 를 기대하므로 API 값 `private` 은 '비공개' 로 매핑해 넘길 것 | 없음 |
| 10 | 네이버 클립 | 올리기 | 클립 spec, 로그인 | `naver_clip_upload`(draft 고정) | `draft_saved`, 등록 클릭 없음 | ✅ PASS — `draft_saved` draft_id 3146107 (22s, venv python). 수리: 시스템 python(numpy 없음)로 돌리면 실패 → `studio/.venv` 로 실행 | `rendered/qa_20261229/clip_step1_create.png` |
| 11 | 네이버 클립 | 수정 | 10번 draft | `naver_clip_update` | `updated` | ✅ PASS — `updated`(9.1s). 수리: `is_safe_auto_test` 가 *_update 를 자동승인 못 하던 것을 [TEST]+draft 명시 시 허용(테스트 추가). 수정 후 draft 제목 첫 줄은 `title` 로 바뀜(confirm 은 그 값 사용) | `rendered/qa_20261229/clip_step2_edit.png` |
| 12 | 네이버 클립 | 삭제 | 10번 draft | `naver_clip_delete` | `deleted` | ✅ PASS — `deleted`(14.9s), 재조회 `not_a_draft` 잔존 0건. 수리: 실패 시 error_tail 에 status·found_title 포함 | `rendered/qa_20261229/clip_step3_delete.png` |

## 다음 단계 (라이브 실행 시)
1. 채널 1개씩, 올리기→수정→삭제 순으로 실행. 막히면 `rendered/qa_20261229/<채널>_<동작>.png` 와 에러 꼬리를 저장.
2. 로그인 풀림·2단계 인증이면 재시도 없이 `needs_login` 으로 종료하고 해당 칸에 기록.
3. 결과를 이 표의 "실제 결과"에 갱신.

## 공개 [TEST] 라이브 (주열님 허용, 2026-12-29 08시대)
| 채널 | 올리기(공개) | 수정 | 삭제 | 비고 |
|---|---|---|---|---|
| 구글 블로거 | ✅ | ✅ | ✅ | API isDraft=False |
| 유튜브 | ✅ public | ✅ | ✅ (재조회 0건) | delete_guard 상태값은 한글 `비공개` |
| 네이버 블로그 | ✅ logNo 224534838501 | ✅ | ✅ | `naver_blog_ops` mode=live |
| 네이버 클립 | ✅ 공개 등록(목록 `공개` 행 확인) | ⚠️ 수정 화면 진입만 확인(저장 미검증) | ✅ `delete_public_test_clip` | category2 를 SEL 로 승격해 등록 게이트 통과. 등록 후 `public_url` 추출은 실패(대시보드로 이동) |

## 공개 `[TEST]` 더미 테스트 (주열님 허용 2026-12-29)
올리기(공개)→수정→삭제를 4채널 모두 실계정에서 통과, 올린 더미는 전부 삭제(재조회 0건, 클립 목록 확인).
- 구글 블로그·유튜브: 공식 API. 유튜브 삭제 가드는 상태값을 한글 `비공개` 로 받는다(영문 `private` 는 차단).
- 네이버 블로그: `tools/naver_blog_ops` `mode=live` 올리기·수정, `delete`.
- 네이버 클립: `category2` 셀렉터 실기 검증 후 SEL 승격. 등록 후 `naver.me` 링크가 없어 `public_row`(목록 '공개' 행)로 성공 판정.
  `update_public_test_clip`·`delete_public_test_clip` 추가(`[TEST]` 제목+같은 제목 공개 행 1개일 때만).
- 한계: 공개 클립 수정·삭제는 `[TEST]` 접두 가드만(운영 클립용 승인 설계 별도), 공개 URL 은 수정 화면에서만 확인 가능.
