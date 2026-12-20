# 편집자·첫 독자 4단계 글쓰기 구조 (주열님 승인 2026-12-20)

경제·제품 쇼츠 대본과 블로그 글 모두 이 순서로 만든다. 출처 아이디어: Anthropic Felix Rieseberg 의 'AI 편집자·첫 독자' 방식.
초안은 무료 체인(`gemini→groq→openrouter→nvidia→ollama`), 클로드는 4단계 최종 확정만 한다.

| 단계 | 하는 일 | 산출물 | 담당 |
|---|---|---|---|
| 1 재료 정리 | 검증 수치·원문 팩트만 **문장 없이** 메모(숫자·단위·출처·날짜) | `materials` 메모 | 1차 모델(무료 Gemini/로컬) |
| 2 구조안 3종 | ①충격 수치형 ②내 지갑 체감형 ③반전 질문형. 각각 훅+기승전결 한 줄 요약을 쓰고 비교해 **1개 선택**(이유 1줄) | `structure_options`·`chosen` | 같은 모델 |
| 3 1차 초안 | 선택한 구조로 대본/글 작성. 재료에 없는 수치 금지 | 초안 | 같은 모델 |
| 4 첫 독자 감수 | **초안을 안 쓴 새 세션**(컨텍스트 공유 금지)이 첫 독자로 읽고 지루한 구간·논리 점프·군더더기를 찾아 **약 10% 삭제**. 삭제만 하고 새 문장·새 수치는 추가 금지 | 최종본 + `reader_report` | 새 세션(클로드 최종 확정) |

## 규칙
- 2단계 훅 스타일은 `story_rules.hook_styles` 와 매핑: 충격 수치형=`number`, 내 지갑 체감형=`warning`, 반전 질문형=`question`/`contrast`. 직전 편과 같은 스타일 금지(`no_repeat_prev_hook`).
- 4단계 삭제율 목표 8~12%(글자 수 기준). 5% 미만이면 덜 깎은 것, 15% 초과면 과삭제로 재검토.
- 4단계 감수 항목: ①지루한 구간(정보 없는 문장) ②논리 점프(그런데→그래서 연결 끊김) ③군더더기(중복·수식어). 숫자·출처·`투자 권유 아님` 문구는 삭제 금지.
- 3단계와 4단계는 반드시 다른 세션. 같은 세션이면 `reader_report.fresh_session=false` 로 기록하고 게이트 실패.
- 외부 발행·mp4 렌더는 이 구조와 무관하게 기존 1탭 컨펌 규칙을 따른다.

## 반영 위치
- `docs/reports/sian_contract.json` `writing_pipeline` 블록, 검사 `sm/engines/gate.py` `_check_writing_pipeline`
- 블로그 프롬프트 `blog_auto/prompts/base_tone.md`(구조 선택 규칙), `blog_auto/prompts/first_reader.md`(4단계 감수 프롬프트)
- 테스트 `tests/test_sm_sian_still_gate.py`
