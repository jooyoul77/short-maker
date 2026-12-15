"""#335 미니비서 — 헤드리스, 네트워크 0."""
import json
import queue

from studio import mini_assistant as ma


def sync(fn):
    fn()


def mk(engine=ma.ENGINE_AUTO, **kw):
    ev = queue.Queue()
    h, t = ma.History(), ma.TaskList()
    return ma.Assistant(h, t, ev, engine=engine, spawn=sync, **kw), h, t, ev


def drain(ev):
    out = []
    while not ev.empty():
        out.append(ev.get())
    return out


def test_task_state_and_check():
    t = ma.TaskList()
    x = t.add("a")
    assert x["state"] == "pending" and t.label(x).startswith("☐ 🕒")
    for s in ("running", "done"):
        t.set_state(x["id"], s)
    t.toggle_check(x["id"])
    assert t.label(x).startswith("☑ ✅")
    t.set_state(x["id"], "failed", "e")
    assert t.get(x["id"])["note"] == "e" and t.set_state(99, "done") is None


def test_engine_routing():
    calls = []
    auto = lambda p, config=None: calls.append("auto") or {"text": "A"}
    loc = lambda p, config=None: calls.append("local") or {"text": "L"}
    a, h, _, ev = mk(ma.ENGINE_AUTO, auto_generate=auto, local_gen=loc)
    a.submit("안녕")
    a.engine = ma.ENGINE_LOCAL
    a.submit("또")
    assert calls == ["auto", "local"]
    assert [e["text"] for e in drain(ev)] == ["A", "L"]


def test_local_generate_only_ollama():
    from studio import gemini_text as g
    seen = []

    def tr(*a, **k):
        seen.append(a)
        return None
    orig = g._openai_chat
    g._openai_chat = lambda url, key, prompt, model, cfg, transport: (seen.append((url, model)) or (None, "x"))
    try:
        r = ma.local_generate("hi")
    finally:
        g._openai_chat = orig
    assert not r["text"] and {u for u, _ in seen} == {g.OLLAMA_API}


def test_queue_state_parsing(tmp_path):
    p = tmp_path / "s.json"
    assert not ma.read_queue_state(p)["ok"]               # 없음
    p.write_text("", encoding="utf-8")
    assert ma.read_queue_state(p)["ok"]                   # 빈 파일
    p.write_text("{깨짐", encoding="utf-8")
    assert not ma.read_queue_state(p)["ok"]
    p.write_text(json.dumps({"items": {
        "a": {"name": "x", "state": "processing", "updated_at": "2026-01-02"},
        "b": {"name": "y", "state": "done", "updated_at": "2026-01-03"}}}), encoding="utf-8")
    q = ma.read_queue_state(p)
    assert q["counts"] == {"processing": 1, "done": 1} and q["active"] == ["x"] and q["recent"][0][0] == "y"


def test_history_limit_and_restore(tmp_path):
    h = ma.History(tmp_path / "h.json", maxlen=3)
    for i in range(5):
        h.add("user", str(i))
    assert [m["text"] for m in h.items] == ["2", "3", "4"]
    h.save()
    h2 = ma.History(tmp_path / "h.json")
    h2.load()
    assert len(h2.items) == 3
    (tmp_path / "h.json").write_text("zzz", encoding="utf-8")
    h2.load()
    assert h2.items == []


def test_task_thread_result():
    ok = lambda task, generate=None, log=None: (log("step"), {"ok": True, "label": "[fb]", "turns": 2, "diff": ""})[1]
    bad = lambda task, generate=None, log=None: {"ok": False, "error": "턴 상한"}
    boom = lambda task, generate=None, log=None: 1 / 0
    for run, state in ((ok, "done"), (bad, "failed"), (boom, "failed")):
        a, h, t, ev = mk(coder_run=run, auto_generate=lambda p, config=None: {"text": ""})
        a.submit("/작업 파일 고쳐")
        assert t.tasks[0]["state"] == state and t.tasks[0]["title"] == "파일 고쳐"
        kinds = [e["kind"] for e in drain(ev)]
        assert "task" in kinds and "chat" in kinds
    assert not ma.is_task("그냥 질문")


def test_task_in_real_thread():
    a, _, t, ev = mk(coder_run=lambda task, generate=None, log=None: {"ok": True})
    a.spawn = ma.Assistant._thread
    th = a.submit("/task x")
    th.join(5)
    assert t.tasks[0]["state"] == "done"
