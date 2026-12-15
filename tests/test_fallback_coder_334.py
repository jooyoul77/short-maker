"""#334 백업 코딩 에이전트. 네트워크·GPU 없음(generate 주입)."""
import json

import pytest

from studio import fallback_coder as fc


def gen_of(*texts, provider="fake", model="fake-model"):
    it = iter(texts)

    def gen(prompt):
        t = next(it, None)
        return {"text": t, "error": "" if t else "끝", "provider": provider, "model": model}
    return gen


def act(tool, **args):
    return json.dumps({"tool": tool, "args": args})


def test_parse_action():
    assert fc.parse_action('설명입니다\n```json\n{"tool":"list","args":{"path":"x"}}\n```\n끝') == \
        {"tool": "list", "args": {"path": "x"}}
    assert fc.parse_action('{"action":"read","arguments":{"path":"a"}}') == {"tool": "read", "args": {"path": "a"}}
    assert fc.parse_action('{"tool":"format_disk","args":{}}') is None
    assert fc.parse_action("그냥 글") is None


def test_sandbox(tmp_path):
    for bad in ("../x", "queue/a.txt", ".env", ".git/config", "kits/a", "studio/.env"):
        with pytest.raises(ValueError):
            fc.safe_path(tmp_path, bad)
    assert fc.safe_path(tmp_path, "output/worker/x.txt").parent.name == "worker"


def test_cmd_deny_does_not_execute(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(fc.subprocess, "run", lambda *a, **k: called.append(a) or None)
    out = fc.run_tool(tmp_path, "run", {"cmd": "git push origin main"})
    assert out.startswith("거부") and not called
    assert not fc.cmd_denied("git status")


def test_turn_limit(tmp_path):
    r = fc.run("t", root=tmp_path, max_turns=2, generate=lambda p: {"text": act("list"), "provider": "fake", "model": "m"})
    assert r["turns"] == 2 and r["ok"] is False


def test_time_limit(tmp_path):
    ticks = iter([0, 0, 5000, 5000, 5000])
    r = fc.run("t", root=tmp_path, max_turns=9, timeout=100, clock=lambda: next(ticks),
               generate=lambda p: {"text": act("list"), "provider": "fake", "model": "m"})
    assert r["ok"] is False and "시간" in r["error"]


def test_done_label(tmp_path):
    r = fc.run("t", root=tmp_path, generate=gen_of(act("done", summary="끝")))
    assert r["ok"] is True and r["label"] == "[fallback-coder: fake/fake-model]"


def test_edit_zero_match_continues(tmp_path):
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    seen = []

    def gen(prompt):
        seen.append(prompt)
        return {"text": act("edit", path="a.txt", old="zzz", new="y") if len(seen) == 1 else act("done", summary="x"),
                "provider": "fake", "model": "m"}
    r = fc.run("t", root=tmp_path, generate=gen)
    assert r["ok"] is True and "0곳" in seen[1]
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "hello"


def test_write_and_edit(tmp_path):
    fc.run_tool(tmp_path, "write", {"path": "output/w/x.txt", "content": "ok\n"})
    assert fc.run_tool(tmp_path, "edit", {"path": "output/w/x.txt", "old": "ok", "new": "no"}) == "수정 완료"
    assert (tmp_path / "output/w/x.txt").read_text(encoding="utf-8") == "no\n"
