# #389 보고
1. 바뀐 파일: blog_auto/{config,slots,facts,draft,checks,images,publish_naver,run}.py, config/blog_feedback_rules.json(+md 재생성), prompts/{slot_revenue,base_tone}.md, 설계서·코더 지시서 3개, tests/test_blog_auto_389_detail_spec.py
2. 테스트: 신규 11 통과 / 기존 지정 8개 파일 84 통과 / selftest --no-claude 통과 / feedback --list warnings [] (rules_hash c6aae9a04539)
3. safe 불변: `git diff --stat blog_auto/config/blog_auto_schedule.json` 출력 없음. test_safe_mode_invariants_unchanged, test_safe_mode_blocks_links_still. CHK-SPEC/SPEC2 는 revenue 이고 safe 아님일 때만.
4. 드라이런: 안 돌림(네트워크·LLM 의존, 발행 위험 회피).
5. 남은 위험: 규격 그라운딩 실패율 미측정(실패 시 spec_missing + '규격 미확인' 캡션). 표 열 잘림은 table_png 폭 미검증. ComfyUI 없으면 규격 카드로 대체(place_image_missing 경고, 비율 미측정).
   - fallback_coder(ollama) 가 25턴 동안 같은 편집을 반복하다 실패해 규칙 예외(무료 체인 실패 시 최소 패치)로 클로드가 직접 패치함.
   - 계약 6 을 만족시키려고 M-001 에 수익형·비safe 한정 규격 단위(cm·mm·dB·kg·L) 2자리 숫자도 대조하는 옵션(spec_units)을 추가함. 다른 슬롯은 그대로.
6. 다음 후보: 매거진 ITEM 01~04 에 같은 규격 규칙 적용(이번엔 안 함).
