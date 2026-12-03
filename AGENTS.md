# shorts-maker — AGENTS.md (구글 안티그래비티 등 다른 코딩 AI용, CLAUDE.md 와 같은 내용)

- 쇼츠의 색·자막·훅·배지·효과음·대본·제목 규칙은 **`BRAND_DESIGN_SYSTEM.md`** 가 단일 기준이다. 영상 관련 작업 전에 먼저 읽는다.
- 영상을 매번 코딩하지 않는다: 새 영상은 주문서 JSON(`shorts-queue\orders\`)만으로 만든다. 규칙을 바꿀 때는 코드(프리셋·템플릿)와 `BRAND_DESIGN_SYSTEM.md` 를 함께 고친다.
- 대본: 짧은 구어체, AI 번역투(`~을 통해`, `~측면에서`, `~제공합니다`) 금지, CTA 는 "링크" 대신 "설명란·고정댓글", 영어 혼입 금지.
- 제목: 숫자/혜택이 들어간 후보 3개 → 1개 선택 (`title_candidates`).
- 자막: 넷플릭스 한국어 지침(한 줄 16자 이내·가급적 한 줄·줄 끝 마침표 없음·초당 12자 이하).
- 테스트: `studio\.venv\Scripts\python.exe tools\selftest_phase23.py` (네트워크·GPU 불필요).
- 비밀: `studio/.env`(GEMINI_API_KEY 등)는 커밋·출력 금지.
