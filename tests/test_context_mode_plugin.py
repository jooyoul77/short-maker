from sm.plugins import context_mode as cm


def test_unavailable_degrades(monkeypatch, tmp_path):
    monkeypatch.setattr(cm, "binary", lambda: None)
    assert cm.available() is False
    assert cm.index(tmp_path, tmp_path) is False
    assert cm.search("x", tmp_path) is None


def test_search_strips_meta(monkeypatch, tmp_path):
    monkeypatch.setattr(cm, "_run", lambda a, p, timeout=60: "hit line\nDB: x\nProject: y\n")
    assert cm.search("q", tmp_path) == "hit line"


def test_project_flag_passed(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(cm, "_run", lambda a, p, timeout=60: seen.append(a) or "")
    cm.index(tmp_path / "x.log", tmp_path)
    cm.search("q", tmp_path)
    assert all("--project" in a for a in seen)
