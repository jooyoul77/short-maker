# 뮤즈(S10+) 글쓰기 최후 폴백 (2026-12-30)

문제: Gemini 등 모든 무료 단계가 실패하면 블로그 생성이 빈 응답으로 끝난다. 주열님이 손으로 하던 "S10+ 뮤즈 앱에 요청 → 답변 회수"를 최후 단계로 자동화한다.
재사용: `Test/ai_warroom/muse_adb_bridge.py` 의 `MuseBridge.ask(text)`(전송·응답 안정화 대기) + `ask_full()`(길게 누르기→복사→붙여넣기→덤프→비우기로 원문 100% 회수), `live_runner`, `BridgeStop`. 새로 짜지 않는다.

## 모듈 `blog_auto/muse_fallback.py`
- `ask_muse(prompt, bridge=None) -> dict` : `{"text": str|None, "error": str|None, "provider": "muse", "model": "s10-muse"}`.
  - bridge 가 None 이면 `MuseBridge(live_runner())` 를 만든다(주입 가능 → 테스트에서 가짜 사용).
  - 순서: `bridge.ask(prompt)` 로 전송·대기 → `bridge.ask_full()` 로 원문 회수 → 회수 text 가 비면 ask 결과의 text 사용.
  - `BridgeStop`(팝업·화면 잠금·입력창 없음 등)은 재시도하지 않고 `{"text": None, "error": "needs_human: <사유>"}` 로 돌려준다.
- `make_muse_fallback(gen, bridge=None, max_calls=None) -> gen2` : `gen(prompt, config=None)` 래퍼.
  - 먼저 `gen` 을 호출. 결과에 text 가 있으면 그대로 반환(뮤즈 호출 0).
  - text 가 없을 때만 `ask_muse`. 한 실행(래퍼 인스턴스)당 호출 상한 `max_calls`(기본 환경변수 `BLOG_MUSE_MAX_CALLS`, 없으면 3). 상한 초과나 스위치 꺼짐(`BLOG_MUSE_FALLBACK` 가 "1" 이 아님)이면 원래 실패 결과를 그대로 반환.
  - 뮤즈 결과도 반환 dict 에 `provider="muse"` 가 남아 이후 기존 검사(길이·금지어·근거 숫자)를 그대로 받는다.
  - `gen2.muse_calls`(호출 횟수), `gen2.needs_human`(마지막 사유 또는 "")를 노출한다.

## 안전
- 기본 꺼짐(스위치 `BLOG_MUSE_FALLBACK=1` 일 때만). 폰이 없어도 기존 동작은 달라지지 않는다.
- 푸시·발행·로그인 없음. 사람 확인이 필요한 상태는 `needs_human` 만 남기고 멈춘다.
