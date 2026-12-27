import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

from Test.parallel_orch import free_chain as fc

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import mini_bridge_api as api  # noqa: E402

TOKEN = "t0ken-for-test-1234567890"


def test_load_env_priority(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_text("GROQ_API_KEY=fromA\nGEMINI_API_KEY_2=g2\n", encoding="utf-8")
    b.write_text("GROQ_API_KEY=fromB\nGEMINI_API_KEY=g1\n", encoding="utf-8")
    monkeypatch.setattr(fc, "ENV_PATHS", (a, b))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("NVIDIA_API_KEY", "fromOS")
    monkeypatch.setenv("GROQ_API_KEY", "")
    env = fc.load_env()
    assert env["GROQ_API_KEY"] == "fromA" and env["GEMINI_API_KEY"] == "g1" and env["NVIDIA_API_KEY"] == "fromOS"


def test_chain_order_with_gemini2():
    env = {"GEMINI_API_KEY": "a", "GEMINI_API_KEY_2": "b", "NVIDIA_API_KEY": "c", "GROQ_API_KEY": "d", "OPENROUTER_API_KEY": "e"}
    assert fc.build_chain(env) == ["gemini", "gemini_2", "nim", "groq", "openrouter", "ollama", "claude"]


def test_ping_reports_codes_without_key(monkeypatch):
    def boom(p):
        raise fc.HttpFail(429)
    monkeypatch.setattr(fc, "make_callers", lambda env: {"gemini": lambda p: "OK", "groq": boom,
                                                         "ollama": lambda p: "", "claude": lambda p: "OK"})
    rows = {r[0]: r for r in fc.ping({"GEMINI_API_KEY": "SECRETVAL", "GROQ_API_KEY": "SECRETVAL"})}
    assert rows["gemini"][1] == "OK" and rows["groq"][3] == "429" and rows["ollama"][3] == "EMPTY"
    assert rows["nim"][3] == "NOKEY" and "SECRETVAL" not in str(rows)


def _start(tmp_path):
    srv = api.make_server(0, root=tmp_path, token=TOKEN)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _req(url, method="GET", body=None, token=TOKEN):
    r = urllib.request.Request(url, method=method, data=body)
    if token:
        r.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_runtime_and_express_routes(tmp_path):
    srv, base = _start(tmp_path)
    try:
        assert _req(base + "/runtime", token=None)[0] == 401
        assert _req(base + "/express", "POST", b"{}", token=None)[0] == 401
        code, out = _req(base + "/runtime")
        assert code == 200 and out["side_max"] == 4 and out["hard_cap"] == 10
        code, out = _req(base + "/runtime", "POST", json.dumps({"side_max": 6}).encode())
        assert code == 200 and out["side_max"] == 6
        assert (tmp_path / "output" / "worker" / "runtime_config.json").exists()
        assert _req(base + "/runtime", "POST", json.dumps({"side_max": 99}).encode())[0] == 400
        assert _req(base + "/runtime", "POST", b"")[0] == 400
        (tmp_path / "f.txt").write_text("hi", encoding="utf-8")
        code, out = _req(base + "/express", "POST", json.dumps({"kind": "file_stat", "target": "f.txt"}).encode())
        assert code == 200 and out["result"]["size"] == 2
        assert _req(base + "/express", "POST", json.dumps({"kind": "file_stat", "target": "../x"}).encode())[0] == 500
        assert _req(base + "/express", "POST", json.dumps({"kind": "publish"}).encode())[0] == 400
        assert _req(base + "/express", "POST", b"")[0] == 400
    finally:
        srv.shutdown()
