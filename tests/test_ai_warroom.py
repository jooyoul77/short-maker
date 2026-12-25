import importlib.util
import json
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
import threading
import time

P = Path(__file__).resolve().parent.parent / "Test" / "ai_warroom" / "warroom.py"
spec = importlib.util.spec_from_file_location("warroom", P)
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)

CARD = "## 결정 사항\n- 훅은 숫자형\n## 다음 액션\n- 대본 작성\n## 미확인 팩트\n- 발열 온도 출처"


def fake(model, system, prompt):
    return CARD if "회의 서기" in system else f"{model} 답변"


def test_rounds_capped_and_order():
    r = w.run_debate("주제", fake, rounds=9, slots={"claude": "요약", "muse": "복붙"})
    assert r["rounds"] == 2
    names = [m["role"] for m in r["messages"]]
    assert names == ["user", "planner", "critic", "claude", "muse", "planner", "critic"]
    assert r["card"]["actions"] == ["대본 작성"]


def test_model_failure_does_not_break():
    def bad(model, system, prompt):
        raise RuntimeError("x")
    r = w.run_debate("주제", bad, rounds=1)
    assert "응답 실패" in r["messages"][1]["text"] and r["card"]["decisions"]


def test_report_and_draft(tmp_path):
    r = w.run_debate("주제", fake, rounds=1)
    p = w.save_report(r, tmp_path)
    assert p.name.startswith("ai_warroom_") and "결정 사항" in p.read_text(encoding="utf-8")
    assert "미확인 팩트" in w.github2_draft(r)


def test_server_localhost_flow():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), w.H)
    assert srv.server_address[0] == "127.0.0.1"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    jid = w.start_job.__wrapped__ if False else None
    old = w.save_report
    w.save_report = lambda res, outdir=None: w.ROOT / "docs" / "reports" / "x.md"
    try:
        jid = w.start_job("t", 1, {}, chat=fake)
        for _ in range(50):
            j = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/job/{jid}"))
            if j["done"]:
                break
            time.sleep(0.1)
        assert j["done"] and j["card"]["decisions"] and not j["error"]
    finally:
        w.save_report = old
        srv.shutdown()
