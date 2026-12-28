# 4채널 올리기·수정·삭제 E2E 시나리오 (2026-12-29)

공통 안전 규칙: 모든 대상은 `[TEST]` 제목의 draft / private / isDraft 전용. 기존 공개 글·영상 금지.
`token.json`·`client_secret.json` 내용 출력 금지. `hard_rule_guard` 해제 금지. 브라우저는 1채널씩 순차(Chrome 프로필 락).
스샷 저장 폴더: `rendered/qa_20261229/` (이번 턴에는 라이브 브라우저를 돌리지 않아 **저장된 스샷 0장**).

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
| 1 | 네이버 블로그 | 올리기 | `[TEST]` 초안, 로그인 Chrome, 승인 파일 | `enqueue naver_blog mode=draft` → 승인 → `exec_naver` | `draft_saved`, current.json 갱신 | 코드 경로 확인. URL 없는 draft 는 current 기록 생략 / 라이브 `[미실행]` | 없음 |
| 2 | 네이버 블로그 | 수정 | 1번 draft 존재 | `naver_blog_update` (`spec.draft=true`) | `updated`, `_guard_draft_title` 통과 | 가드 코드 확인 / 라이브 `[미실행]` | 없음 |
| 3 | 네이버 블로그 | 삭제 | `[TEST]` draft | `naver_blog_delete` | `deleted`, current 슬롯 비워짐 | `clear_current_after_delete` 단위테스트 기존 통과 / 라이브 `[미실행]` | 없음 |
| 4 | 구글 블로거 | 올리기 | OAuth `token.json` 정상, draft | `enqueue blogger mode=draft` → `_blogger_api_publish(draft=True)` | `draft_saved` + URL, current `target_mode=draft` | 🔧 기록 누락 수리·테스트 통과 / 실계정 API `[미실행]` | 없음 |
| 5 | 구글 블로거 | 수정 | 4번 draft | `blogger_update` | `updated` | 라이브 `[미실행]` | 없음 |
| 6 | 구글 블로거 | 삭제 | 4번 draft, current `target_mode=draft` | `blogger_delete` | `deleted`, 자동판정 통과 | 🔧 판정 입력(`target_mode`) 기록 수리 / 라이브 `[미실행]` | 없음 |
| 7 | 유튜브 | 올리기 | `[TEST]` 영상, private | `livingpick_youtube`(API 우선→Playwright 폴백) | `private_done` + URL | 🔧 visibility 기록 수리 / 라이브 `[미실행]` | 없음 |
| 8 | 유튜브 | 수정 | 7번 영상 | `youtube_visibility` | `visibility_set` | 라이브 `[미실행]` | 없음 |
| 9 | 유튜브 | 삭제 | 7번 영상 | `youtube_takedown`(비공개 전환) / `youtube_delete`(purge) | `taken_down` / `purged` | 라이브 `[미실행]` | 없음 |
| 10 | 네이버 클립 | 올리기 | 클립 spec, 로그인 | `naver_clip_upload`(draft 고정) | `draft_saved`, 등록 클릭 없음 | 🔧 draft 기록 수리 / 라이브 `[미실행]` | 없음 |
| 11 | 네이버 클립 | 수정 | 10번 draft | `naver_clip_update` | `updated` | 라이브 `[미실행]` | 없음 |
| 12 | 네이버 클립 | 삭제 | 10번 draft | `naver_clip_delete` | `deleted` | 라이브 `[미실행]` | 없음 |

## 다음 단계 (라이브 실행 시)
1. 채널 1개씩, 올리기→수정→삭제 순으로 실행. 막히면 `rendered/qa_20261229/<채널>_<동작>.png` 와 에러 꼬리를 저장.
2. 로그인 풀림·2단계 인증이면 재시도 없이 `needs_login` 으로 종료하고 해당 칸에 기록.
3. 결과를 이 표의 "실제 결과"에 갱신.
