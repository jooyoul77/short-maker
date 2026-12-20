import json

from blog_auto import stats_collect as sc


def test_parse_views():
    assert sc.parse_views("조회 1,234 공감 3") == 1234
    assert sc.parse_views("조회수 7") == 7
    assert sc.parse_views("없음") is None


def test_collect_writes_stats(tmp_path):
    h = tmp_path / "h.json"
    h.write_text(json.dumps({"counts": {"indexed": 1}, "posts": [
        {"url": "u1", "verdict": "INDEXED", "title": "a"}, {"url": "u2", "verdict": "MISSING", "title": "b"}]}), encoding="utf-8")
    s = tmp_path / "s.json"
    s.write_text(json.dumps({"slots": {}}), encoding="utf-8")
    out = sc.collect(viewer=lambda urls: {"u1": 10}, status_path=s, health_path=h)
    d = json.loads(s.read_text(encoding="utf-8"))
    assert d["slots"] == {} and d["stats"] == out
    assert out["posts"][0]["indexed"] and out["posts"][0]["views"] == 10
    assert out["posts"][1]["views"] is None and not out["posts"][1]["indexed"]


def test_no_session_gives_none(tmp_path):
    h = tmp_path / "h.json"
    h.write_text(json.dumps({"posts": [{"url": "u1", "verdict": "INDEXED"}]}), encoding="utf-8")
    out = sc.collect(dry=True, viewer=lambda urls: {u: None for u in urls}, health_path=h)
    assert out["posts"][0]["views"] is None
