# #389 보고
1. 바뀐 파일: blog_auto/{config,slots,facts,draft,checks,images,publish_naver,run}.py, config/blog_feedback_rules.json(+md 재생성), prompts/{slot_revenue,base_tone}.md, 설계서·코더 지시서 3개, tests/test_blog_auto_389_detail_spec.py
2. 테스트: 신규 11 통과 / 기존 지정 8개 파일 84 통과 / selftest --no-claude 통과 / feedback --list warnings [] (rules_hash c6aae9a04539)
3. safe 불변: `git diff --stat blog_auto/config/blog_auto_schedule.json` 출력 없음. test_safe_mode_invariants_unchanged, test_safe_mode_blocks_links_still. CHK-SPEC/SPEC2 는 revenue 이고 safe 아님일 때만.
4. 드라이런: 안 돌림(네트워크·LLM 의존, 발행 위험 회피).
5. 남은 위험: 규격 그라운딩 실패율 미측정(실패 시 spec_missing + '규격 미확인' 캡션). 표 열 잘림은 table_png 폭 미검증. ComfyUI 없으면 규격 카드로 대체(place_image_missing 경고, 비율 미측정).
   - fallback_coder(ollama) 가 25턴 동안 같은 편집을 반복하다 실패해 규칙 예외(무료 체인 실패 시 최소 패치)로 클로드가 직접 패치함.
   - 계약 6 을 만족시키려고 M-001 에 수익형·비safe 한정 규격 단위(cm·mm·dB·kg·L) 2자리 숫자도 대조하는 옵션(spec_units)을 추가함. 다른 슬롯은 그대로.
6. 다음 후보: 매거진 ITEM 01~04 에 같은 규격 규칙 적용(이번엔 안 함).

## 후속 검증·최소 패치 (금떵이, 2026-12-17 08:2x)
집 PC 워커 커밋 `5c065fc` 를 pull 해서 직접 검증하고, 실전에서 막히는 4가지를 최소 패치로 고쳤다.
1. `{{link:URL}}` + subId 충돌 — `inventory.URL_IN_TEXT`·`checks.URL_RE` 가 닫는 `}}` 를 URL 로 먹어 subId 가 `}}` 뒤에 붙고 M-002 가 block 했다(수익형 글 전체가 막히는 기존 결함). 두 정규식에서 `}` 제외.
2. 설치 여유 기준값 — "주방에 놓기에는 얼마" 를 숫자로 쓰려면 근거가 필요한데 facts 에 없어 M-001 이 막았다. `facts.INSTALL_REF`(상판 60cm·상부장 35cm·벽면 5cm·욕실 선반 25cm, `source` 기록)를 수익형 facts 에 넣고 `facts_text`·프롬프트 ②에 연결.
3. `SEO-N03` 충돌 — 19:30 글은 첫 줄 불편 훅 단어와 링크 앞 아쉬운 점 단어를 요구한다(block). 새 골격이 이를 비켜가 실패하므로 `slot_revenue.md` ①⑤ 에 해당 단어를 명시.
4. 배치 이미지 위치 — 캡션이 문서 맨 끝으로 밀리던 것을 규격·배치 문단 바로 뒤에 오도록 `write_manuscript` 수정.
검증: `tests/test_blog_auto_389_detail_spec.py` 14 통과(신규 3개 추가: 링크 자리표시·install_ref·배치 위치), 블로그 테스트 170 통과, `selftest --no-claude` 통과, `tests/test_blog_auto_subid_283.py` 픽스처를 새 500~800자 규격 본문으로 갱신(규칙 강화로 깨진 기존 테스트).
드라이런(주입 600자 샘플, 2026-12-17 19:30 normal): `state=dry_run`, 본문 500자, SEO 85 pass, 이미지 4장(cover·place·table·gif), 캡션 `실제 규격을 반영한 배치 예시 이미지(AI 생성)`, 링크 `?subId=nb1930`.
