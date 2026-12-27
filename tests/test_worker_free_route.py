from studio import orch_bridge as ob


def test_header_detection():
    assert ob.wants_free("# route: free\n# lane: side\nhi", "side")
    assert ob.wants_free("# route: free_first\nx", "side")
    assert not ob.wants_free("# route: claude\n# lane: side\nhi", "side")
    assert not ob.wants_free("# route: free\nhi", "code")


def test_rollback_toggle(monkeypatch):
    monkeypatch.setattr(ob, "FREE_ROUTE", False)
    assert not ob.wants_free("# route: free\nhi", "side")


def test_free_chain_called():
    r = ob.run_free("q", {"ollama": lambda p: "pong"})
    assert r == ("ollama", "pong")


def test_failure_returns_none_for_claude_fallback():
    def bad(p):
        raise RuntimeError("x")
    assert ob.run_free("q", {"ollama": bad, "claude": lambda p: "never"}) is None
