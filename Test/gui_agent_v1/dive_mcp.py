from datetime import datetime
import io
import json
import sys
from pathlib import Path

import dive_notify


def file_logger(path):
    p = Path(path)
    def log(record):
        p.parent.mkdir(parents=True, exist_ok=True)
        rec = dict(record)
        rec["ts"] = datetime.now().isoformat(timespec="seconds")
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return log


def parse_line(line: str) -> dict | None:
    stripped = line.strip()
    if not stripped:
        return None
    try:
        return json.loads(stripped)
    except Exception:
        return {"_parse_error": True}


def _recursive_mask(obj):
    if isinstance(obj, str):
        return dive_notify.mask(obj)
    elif isinstance(obj, list):
        return [_recursive_mask(item) for item in obj]
    elif isinstance(obj, dict):
        return {k: _recursive_mask(v) for k, v in obj.items()}
    return obj


def handle(req: dict, tools: dict, logger=None) -> dict | None:
    if not isinstance(req, dict):
        return None
    
    req_id = req.get("id")
    method = req.get("method")

    if method == "initialize":
        if req_id is None:
            return None
        params = req.get("params") or {}
        protocol_version = params.get("protocolVersion", "2024-11-05")
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": protocol_version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "dive", "version": "0.1"}
            }
        }

    if method == "ping":
        if req_id is None:
            return None
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {}
        }

    if method == "tools/list":
        if req_id is None:
            return None
        sorted_tools = []
        for name in sorted(tools.keys()):
            info = tools[name]
            sorted_tools.append({
                "name": name,
                "description": info.get("description", ""),
                "inputSchema": info.get("inputSchema", {"type": "object"})
            })
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"tools": sorted_tools}
        }

    if method == "tools/call":
        if req_id is None:
            return None
        params = req.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}

        if name not in tools:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32602,
                    "message": f"unknown tool: {name}"
                }
            }

        fn = tools[name]["fn"]
        is_error = False
        try:
            res_dict = fn(arguments)
            if isinstance(res_dict, dict) and res_dict.get("ok") is False:
                is_error = True
        except Exception as e:
            is_error = True
            err_msg = f"{type(e).__name__}: {e}"
            if len(err_msg) > 230:
                err_msg = err_msg[:230]
            res_dict = {"ok": False, "error": err_msg}

        masked_res_dict = _recursive_mask(res_dict)
        text_val = json.dumps(masked_res_dict, ensure_ascii=False)

        if logger is not None:
            try:
                logger({"tool": name, "ok": not is_error})
            except Exception:
                pass

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": text_val}],
                "isError": is_error
            }
        }

    if method and method.startswith("notifications/"):
        return None

    if req_id is None:
        return None

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {
            "code": -32601,
            "message": f"method not found: {method}"
        }
    }


def serve(inp, out, tools, logger=None):
    for line in inp:
        parsed = parse_line(line)
        if parsed is None:
            continue
        if parsed.get("_parse_error"):
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {
                    "code": -32700,
                    "message": "parse error"
                }
            }
            out.write(json.dumps(err_resp, ensure_ascii=False) + "\n")
            out.flush()
            continue

        resp = handle(parsed, tools, logger)
        if resp is not None:
            out.write(json.dumps(resp, ensure_ascii=False) + "\n")
            out.flush()


def build_tools() -> dict:
    from dive_tools_extra import build_extra_tools
    import bg_backend
    import dive_see
    import dive_shot
    import dive_check
    import dive_do
    from action_backend import SafetyStop

    def _wrap_tool(fn):
        def wrapped(args):
            try:
                return fn(args)
            except SafetyStop as e:
                return {"ok": False, "safety_stop": str(e)}
            except Exception as e:
                return {"ok": False, "error": f"{type(e).__name__}: {e}"}
        return wrapped

    def see_fn(args):
        title = args.get("title")
        if not title:
            return {"ok": False, "error": "missing: title"}
        needle = args.get("needle")
        page = args.get("page", True)
        limit = args.get("limit", 60)

        snap = bg_backend.uia_snapshot(title)
        bg_backend.check_stop_ui(snap)
        rep = dive_see.report(snap, needle=needle, limit=limit, page=page)
        found = rep.get("found", False)
        res = {"ok": found}
        res.update(rep)
        return res

    def shot_fn(args):
        title = args.get("title")
        if not title:
            return {"ok": False, "error": "missing: title"}
        return dive_shot.shot_window(title, dive_shot.DEFAULT_DIR)

    def check_fn(args):
        name = args.get("name")
        if not name:
            return {"ok": False, "error": "missing: name"}
        title = args.get("title")
        checks_dir = Path(__file__).parent / "checks"
        checks = dive_check.load_checks(checks_dir)
        return dive_check.run_check(name, checks, bg_backend.uia_snapshot, title=title)

    def do_fn(args):
        steps = args.get("steps")
        if steps is None:
            return {"ok": False, "error": "missing: steps"}
        if not isinstance(steps, list):
            return {"ok": False, "error": "steps must be a list"}
        return dive_do.run_steps(steps, bg_backend.BgBackend())

    def term_fn(args):
        cmd = args.get("cmd")
        if not cmd:
            return {"ok": False, "error": "missing: cmd"}
        step = {"op": "term_run", "cmd": cmd}
        for k in ["cwd", "timeout", "expect_any", "user_ok"]:
            if k in args:
                step[k] = args[k]
        return dive_do.run_steps([step], None)

    return {
        "see": {
            "description": "See window and report UIA snapshot",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "needle": {"type": "string"},
                    "page": {"type": "boolean"},
                    "limit": {"type": "integer"}
                },
                "required": ["title"]
            },
            "fn": _wrap_tool(see_fn)
        },
        "shot": {
            "description": "Take a screenshot of a window",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"}
                },
                "required": ["title"]
            },
            "fn": _wrap_tool(shot_fn)
        },
        "check": {
            "description": "Run a named UI check",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "title": {"type": "string"}
                },
                "required": ["name"]
            },
            "fn": _wrap_tool(check_fn)
        },
        "do": {
            "description": "Run automation steps",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "steps": {"type": "array"}
                },
                "required": ["steps"]
            },
            "fn": _wrap_tool(do_fn)
        },
        "term": {
            "description": "Run a terminal command securely",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "cmd": {"type": "string"},
                    "cwd": {"type": "string"},
                    "timeout": {"type": "integer"},
                    "expect_any": {"type": "array", "items": {"type": "string"}},
                    "user_ok": {"type": "boolean"}
                },
                "required": ["cmd"]
            },
            "fn": _wrap_tool(term_fn)
        },
        **build_extra_tools(_wrap_tool),
    }


def main():
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    default_log_path = Path(__file__).parent / "logs" / "dive_mcp.jsonl"
    logger = file_logger(default_log_path)
    tools = build_tools()
    serve(sys.stdin, sys.stdout, tools, logger)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
