# #389 blog_auto 수익형(naver_1930) 상세 리뷰 — 규격·활용도·단점·배치 예시

기준: `STANDARDS.md` §17(수정 금지). 본문 500~800자(표·이미지 제외). safe 모드·다른 슬롯·`blog_auto_schedule.json` 불변.

## 변경 요약
| 파일 | 변경 |
|---|---|
| config.py | `PLACE_CAPTION`, `PLACE_CAPTION_UNCONFIRMED` 상수 |
| slots.py | naver_1930 chars (500,800) |
| blog_feedback_rules.json(+md 재생성) | naver_revenue.chars [500,800], F-021 문구 |
| facts.py | `SPEC_QUERY`, `spec_grounded()`, collect 에서 revenue+products 일 때만 호출, 실패 시 `spec_missing` |
| draft.py | facts_text keep 에 `spec_text` |
| prompts/slot_revenue.md, base_tone.md | 골격 교체 / 1줄 보강 |
| checks.py | `spec_section()`, CHK-SPEC(block), CHK-SPEC2(warn) — `revenue and not safe` 만 |
| images.py | `place_scene()`, build(revenue, spec_confirmed, spec_line), captions |
| publish_naver.py | write_manuscript(captions=) — place 이미지 바로 다음 줄에 캡션 |
| run.py | build 호출 인자·captions 전달·리포트 항목 |

## 불변 조건
M-001·CHK-SAFE-LINK·CHK-NOAFF·M-004 약화 금지. 캡션은 CHK-LEN 뒤에 붙으므로 글자수 무관. 규격 미확인 판정은 `spec_confirmed` 인자로만.
테스트 계약: `tests/test_blog_auto_389_detail_spec.py` (11개).
