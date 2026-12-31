# dive_mcp — 다이브를 MCP 서버로 묶기 (주열님 허가 2026-12-31 "괜찮습니다. 허가합니다")

## 목적
클로가 스크립트를 만들어 돌리지 않고 **도구로 바로** 호출할 수 있게, 다이브의 눈·손·확인·사진·터미널을 MCP(stdio) 서버 하나로 노출한다. 새 의존성 없이 JSON-RPC 를 직접 처리한다(`mcp` 패키지는 쓰지 않는다. studio venv 에 없음).

## `Test/gui_agent_v1/dive_mcp.py`
프로토콜: 줄 단위 JSON(한 줄 = 메시지 하나), UTF-8.

### 순수 함수
- `handle(req: dict, tools: dict, logger=None) -> dict | None`
  - `tools` = `{이름: {"description": str, "inputSchema": dict, "fn": callable(args: dict) -> dict}}`.
  - 응답 공통: `{"jsonrpc": "2.0", "id": req["id"], ...}`. `id` 가 없는 메시지(알림)는 `None` 을 돌려준다.
  - `initialize` → result `{"protocolVersion": 요청 params.protocolVersion 또는 "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "dive", "version": "0.1"}}`
  - `ping` → result `{}`
  - `tools/list` → result `{"tools": [{"name", "description", "inputSchema"}, ...]}` (fn 은 빼고, 이름순)
  - `tools/call` (params `name`, `arguments`): 없는 도구 → error `{"code": -32602, "message": "unknown tool: 이름"}`. 있으면 `fn(arguments or {})` 실행 → result `{"content": [{"type": "text", "text": 결과 dict 를 json.dumps(ensure_ascii=False) 한 문자열}], "isError": 결과의 "ok" 가 False 이면 True, 아니면 False}`. `fn` 이 예외를 내면 `isError` True 와 text `{"ok": false, "error": "<예외 클래스>: <메시지 앞 200자>"}`.
  - 그 외 method → error `{"code": -32601, "message": "method not found: 이름"}`.
  - `logger` 가 있으면 `tools/call` 마다 `logger({"tool": 이름, "ok": not isError})` 호출(인자 내용은 로그에 넣지 않는다).
  - 도구 결과의 **문자열 값**(dict·list 를 재귀로 돌며 str 값만)에 `dive_notify.mask` 를 적용한 뒤 `json.dumps` 한다(직렬화된 text 전체에 mask 를 걸면 JSON 이 깨지므로 금지). 이메일·긴 숫자가 가려진다.
- `parse_line(line: str) -> dict | None`: 빈 줄이면 None, JSON 이 깨졌으면 `{"_parse_error": True}`.
- `serve(inp, out, tools, logger=None)`: `inp` 의 줄을 읽어 `parse_line` → `handle` → 응답이 있으면 `out.write(json+"\n")` + `flush`. 파싱 오류는 `{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"parse error"}}` 를 쓴다. 입력이 끝나면 종료.

### 도구 정의 `build_tools() -> dict`
각 fn 은 필요한 모듈을 함수 안에서 지연 import 하고 `{"ok": bool, ...}` dict 를 돌려준다. 입력 오류(필수 인자 없음)는 `{"ok": False, "error": "missing: 키"}`.
- `see`(title 필수, needle, page=True, limit=60): `bg_backend.uia_snapshot` + `check_stop_ui` + `dive_see.report`. 결과 `{"ok": found, ...report}`.
- `shot`(title 필수): `dive_shot.shot_window(title, dive_shot.DEFAULT_DIR)` 결과 그대로(이미지 경로 반환).
- `check`(name 필수, title): `dive_check.load_checks(기본 폴더)` + `dive_check.run_check` (snapshot 은 `bg_backend.uia_snapshot`). 결과 그대로.
- `do`(steps 필수 리스트): `dive_do.run_steps(steps, bg_backend.BgBackend())`. 단계 검증 문제는 그대로 `ok False` 로 반환(실행 안 함).
- `term`(cmd 필수, cwd, timeout, expect_any, user_ok): 단계 `{"op":"term_run", ...}` 하나를 `dive_do.run_steps(steps, None)` 로 실행(차단·확인 검사가 그대로 적용된다).
- 모든 도구는 `SafetyStop` 을 잡아 `{"ok": False, "safety_stop": 이유}` 로 돌려준다.
- `inputSchema` 는 JSON Schema(`type: object`, `properties`, `required`).

### 로그·CLI
- `file_logger(path) -> callable`: 한 줄 JSON(`ts` ISO 초 단위 포함)을 path 에 append, 폴더가 없으면 만든다. 기본 경로 `Test/gui_agent_v1/logs/dive_mcp.jsonl`.
- `main()`: `serve(sys.stdin, sys.stdout, build_tools(), file_logger(기본경로))`. 표준 입출력 인코딩을 UTF-8 로 재설정한다(`reconfigure`).
