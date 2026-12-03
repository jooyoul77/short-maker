# shorts-maker — AGENTS.md (구글 안티그래비티 등 다른 코딩 AI용, CLAUDE.md 와 같은 내용)

- 쇼츠의 색·자막·훅·배지·효과음·대본·제목 규칙은 **`BRAND_DESIGN_SYSTEM.md`** 가 단일 기준이다. 영상 관련 작업 전에 먼저 읽는다.
- 영상을 매번 코딩하지 않는다: 새 영상은 주문서 JSON(`shorts-queue\orders\`)만으로 만든다. 규칙을 바꿀 때는 코드(프리셋·템플릿)와 `BRAND_DESIGN_SYSTEM.md` 를 함께 고친다.
- 대본: 짧은 구어체, AI 번역투(`~을 통해`, `~측면에서`, `~제공합니다`) 금지, CTA 는 "링크" 대신 "설명란·고정댓글", 영어 혼입 금지.
- 제목: 숫자/혜택이 들어간 후보 3개 → 1개 선택 (`title_candidates`).
- 자막: 넷플릭스 한국어 지침(한 줄 16자 이내·가급적 한 줄·줄 끝 마침표 없음·초당 12자 이하).
- 장면(`product_short`): **기계 작동·조리 변화·세척 결과 장면은 억지 I2V 대신 `before → after` 빠른 컷 전환을 사용한다** (주문서 `"before_after": [{"match": "그 문장"}]` 또는 씬 `"mode": "before_after"`/`"action_type": "mechanical"`, 0.7~0.9초 교차 + 전환마다 `snap`). Wan/LTX I2V 는 '당기면 다져진다·거품으로 변한다' 같은 물리 인과를 만들면 뭉개진다.
- 테스트: `studio\.venv\Scripts\python.exe tools\selftest_phase24.py` + `tools\selftest_phase23.py` (네트워크·GPU 불필요).
- 비밀: `studio/.env`(GEMINI_API_KEY 등)는 커밋·출력 금지.
