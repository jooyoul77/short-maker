"""계약 테스트: docs/specs/dive_mcp.md. 구현자는 이 파일을 수정하지 않는다."""
import io
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import dive_mcp as dm  # noqa: E402


def _tools():
    def ok(args):
        return {"ok": True, "echo": args.get("x"), "mail": "a.b@gmail.com"}

    def bad(args):
        return {"ok": False, "error": "nope"}

    def boom(args):
        raise ValueError("터짐 " + "가" * 300)
    return {
        "zeta": {"description": "z", "inputSchema": {"type": "object"}, "fn": ok},
        "alpha": {"description": "a", "inputSchema": {"type": "object"}, "fn": bad},
        "boom": {"description": "b", "inputSchema": {"type": "object"}, "fn": boom},
    }


def _call(name, args=None, tools=None, logger=None):
    req = {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": name, "arguments": args or {}}}
    return dm.handle(req, tools or _tools(), logger)


def test_initialize_and_ping_and_notification():
    r = dm.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}, _tools())
    assert r["id"] == 1 and r["result"]["protocolVersion"] == "2025-03-26"
    assert r["result"]["capabilities"] == {"tools": {}} and r["result"]["serverInfo"]["name"] == "dive"
    assert dm.handle({"jsonrpc": "2.0", "id": 2, "method": "initialize"}, _tools())["result"]["protocolVersion"] == "2024-11-05"
    assert dm.handle({"jsonrpc": "2.0", "id": 3, "method": "ping"}, _tools())["result"] == {}
    assert dm.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, _tools()) is None


def test_tools_list_sorted_without_fn():
    r = dm.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, _tools())
    names = [t["name"] for t in r["result"]["tools"]]
    assert names == ["alpha", "boom", "zeta"]
    assert all("fn" not in t and "inputSchema" in t and "description" in t for t in r["result"]["tools"])


def test_call_ok_masks_and_logs():
    logs = []
    r = _call("zeta", {"x": 5}, logger=logs.append)
    res = r["result"]
    assert res["isError"] is False and res["content"][0]["type"] == "text"
    data = json.loads(res["content"][0]["text"])
    assert data["echo"] == 5 and "@" not in data["mail"]                 # 이메일 가림
    assert logs == [{"tool": "zeta", "ok": True}]


def test_call_isError_cases():
    assert _call("alpha")["result"]["isError"] is True
    r = _call("boom")["result"]
    assert r["isError"] is True
    d = json.loads(r["content"][0]["text"])
    assert d["ok"] is False and d["error"].startswith("ValueError: 터짐") and len(d["error"]) <= 230


def test_unknown_tool_and_method():
    e = _call("zzz")["error"]
    assert e["code"] == -32602 and "unknown tool: zzz" in e["message"]
    e2 = dm.handle({"jsonrpc": "2.0", "id": 9, "method": "foo/bar"}, _tools())["error"]
    assert e2["code"] == -32601 and "foo/bar" in e2["message"]


def test_parse_line():
    assert dm.parse_line("   ") is None
    assert dm.parse_line("{깨짐") == {"_parse_error": True}
    assert dm.parse_line('{"id": 1}') == {"id": 1}


def test_serve_round_trip():
    lines = [
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}),
        "",
        "{깨짐",
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
    ]
    out = io.StringIO()
    dm.serve(io.StringIO("\n".join(lines) + "\n"), out, _tools())
    msgs = [json.loads(x) for x in out.getvalue().splitlines()]
    assert [m["id"] for m in msgs] == [1, None, 2]
    assert msgs[1]["error"]["code"] == -32700


def test_build_tools_shape():
    t = dm.build_tools()
    assert {"see", "shot", "check", "do", "term"} <= set(t)
    for v in t.values():
        assert callable(v["fn"]) and v["inputSchema"]["type"] == "object" and v["description"]


def test_term_tool_runs_through_safety():
    t = dm.build_tools()["term"]["fn"]
    r = t({"cmd": "echo dive-mcp-ok", "expect_any": ["dive-mcp-ok"]})
    assert r["ok"] is True
    blocked = t({"cmd": "rd /s /q C:\\nothing"})
    assert blocked["ok"] is False
    assert t({})["ok"] is False and "missing" in t({})["error"]


def test_file_logger(tmp_path):
    p = tmp_path / "x" / "log.jsonl"
    lg = dm.file_logger(p)
    lg({"tool": "see", "ok": True})
    rec = json.loads(p.read_text(encoding="utf-8").splitlines()[0])
    assert rec["tool"] == "see" and rec["ok"] is True and "ts" in rec


def test_new_tools_registered_and_yt_status():
    t = dm.build_tools()
    assert {"yt_status", "explore"} <= set(t)
    assert t["yt_status"]["fn"]({}) == {"ok": False, "error": "missing: urls"}
    assert t["explore"]["fn"]({})["ok"] is False
