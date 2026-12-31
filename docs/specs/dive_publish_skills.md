# dive 발행 스킬 설계 — 네이버 블로그·클립을 다이브로 발행 (주열님 2026-12-31 "배포를 다이브로")

## 원칙
- 유튜브·블로거는 공식 API 유지(다이브는 확인용). 네이버 블로그·클립은 다이브가 주 수단.
- 발행·삭제 클릭은 `dive_do` 의 `user_ok: true` 가 있어야만 실행된다. `user_ok` 는 **텔레그램 1탭 승인**(approved_publish 큐) 뒤에만 넣는다. 승인 없이 스킬이 스스로 켜지 못한다.
- `[TEST]` 제목으로만 먼저 시험한다. 공개된 `[TEST]` 는 삭제 스킬로 바로 정리할 수 있어야 한다(삭제 화면 학습이 선행).

## 만들 스킬(단계 JSON, `Test/gui_agent_v1/skills/`)
1. `naver_clip_delete.json`: 클립 관리 목록에서 제목(첫 줄)이 일치하는 항목을 찾아 삭제. 선행 과제(현재 `selector_unknown`).
2. `naver_clip_publish.json`: 초안 저장 후 "게시" 단계(`user_ok` 필요). 게시 뒤 목록에서 제목 확인(`bg_expect`).
3. `naver_blog_publish.json`: 글쓰기 화면 입력 → "발행" (`user_ok` 필요) → 글 목록에서 제목 확인.

## 단계별 학습 방법(다이브 도구)
- 화면을 열어 둔 상태에서 `dive_explore --title 조각 --query 삭제 --query 더보기 ...` 로 버튼 이름·id 를 확정하고 `draft_steps` 로 초안을 만든다.
- 초안은 `dive_do --dry-run` 으로 검증 → `[TEST]` 항목 1건으로 실행 → `dive_see`/`dive_shot` 으로 결과 확인.

## 선행 조건
- 주열님이 해당 네이버 페이지(클립 관리, 블로그 글쓰기)를 크롬에 열어 둔다(로그인 상태).
- 로그인·캡차·2단계 화면이면 즉시 정지(`needs_login`), 우회하지 않는다.
