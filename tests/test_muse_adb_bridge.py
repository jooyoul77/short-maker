import importlib.util
from pathlib import Path

import pytest

P = Path(__file__).resolve().parent.parent / "Test" / "ai_warroom" / "muse_adb_bridge.py"
spec = importlib.util.spec_from_file_location("muse_adb_bridge", P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
nosleep = lambda s: None


def test_dry_run_returns_slot_and_no_real_adb():
    r = m.DryRunner("안녕 뮤즈")
    slot = m.MuseBridge(r, sleep=nosleep).ask("hello world")
    assert slot["role"] == "muse" and slot["text"] == "안녕 뮤즈"
    assert any("tap" in c for c in r.calls)


def test_korean_needs_ime():
    class NoIme(m.DryRunner):
        def __call__(self, args):
            return "" if "ime" in args else super().__call__(args)
    with pytest.raises(m.BridgeStop, match="ADBKeyBoard"):
        m.MuseBridge(NoIme(), sleep=nosleep).ask("안녕")


def test_korean_uses_b64_broadcast():
    r = m.DryRunner()
    m.MuseBridge(r, sleep=nosleep).ask("안녕")
    assert any("ADB_INPUT_B64" in c for c in r.calls)


def test_locked_retries_once_then_stops():
    calls = []

    def run(args):
        calls.append(args)
        return "mWakefulness=Asleep"
    with pytest.raises(m.BridgeStop, match="잠금"):
        m.MuseBridge(run, sleep=nosleep).ask("x")
    assert sum("KEYCODE_WAKEUP" in c for c in calls) == 1


def test_stabilize_waits_for_unchanged_polls():
    seq = iter(["a", "ab", "abc", "abc", "abc", "abc"])
    b = m.MuseBridge(lambda a: m._fake_xml(next(seq)), sleep=nosleep)
    assert b.wait_stable([]) == "abc"


def test_stabilize_timeout():
    n = iter(range(100))
    b = m.MuseBridge(lambda a: m._fake_xml(str(next(n))), sleep=nosleep, max_wait_sec=10)
    with pytest.raises(m.BridgeStop):
        b.wait_stable([])


def test_cli_dry_run(capsys):
    assert m.main(["--dry-run", "hi"]) == 0
    assert '"dry-run"' in capsys.readouterr().out


def test_parse_nodes_strips_junk_around_xml():
    xml = ("WARNING: linker <x> noise\n<?xml version='1.0' encoding='UTF-8'?>"
           "<hierarchy><node text=\"a\" class=\"android.widget.TextView\"/></hierarchy>\n"
           "UI hierarchy dumped to: /dev/tty\n")
    assert m.parse_nodes(xml)[0]["text"] == "a"
    with pytest.raises(m.BridgeStop):
        m.parse_nodes("ERROR: null root node")
