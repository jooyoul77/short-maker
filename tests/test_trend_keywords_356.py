import sqlite3
import pytest

from studio.tools import trend_keywords as tk


class RateLimitError(Exception):
    pass


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("TRENDS_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("RADAR_DB", str(tmp_path / "radar.db"))
    monkeypatch.setenv("TRENDS_EXPLORE_STATE", str(tmp_path / "state.json"))
    return tmp_path


def _snap(at, kws=(("가", 20000),)):
    return lambda **k: {"fetched_at": at, "trends": [{"keyword": a, "volume_min": v, "news": []} for a, v in kws]}


def test_init_and_fetch_dedupe(env):
    con = tk.connect(); tk.init_db(con); tk.init_db(con); con.close()
    assert tk.fetch_rss(fn=_snap("2026-01-01T00:00:00"))["inserted"] == 1
    assert tk.fetch_rss(fn=_snap("2026-01-01T00:00:00"))["inserted"] == 0
    assert tk.fetch_rss(fn=_snap("2026-01-02T00:00:00"))["inserted"] == 1
    con = tk.connect()
    assert con.execute("SELECT COUNT(*) FROM trends").fetchone()[0] == 2


def test_demand():
    for v, e in [(1000, 0), (10000, 25), (100000, 50), (1000000, 75), (10000000, 100)]:
        assert tk.demand_score(v) == pytest.approx(e, abs=0.1)
    assert tk.demand_score(None, 1) == 100
    assert tk.demand_score(None, 20) == 0


def test_supply():
    assert tk.supply_score(0) == 0
    assert 19 <= tk.supply_score(9) <= 21
    assert 39 <= tk.supply_score(99) <= 41
    assert 59 <= tk.supply_score(999) <= 61


def _radar(path):
    con = sqlite3.connect(path)
    con.executescript("CREATE TABLE searches(id INTEGER PRIMARY KEY, keyword TEXT, result_count INT, searched_at TEXT);"
                      "CREATE TABLE videos(video_id TEXT, title TEXT, viral_score REAL, raw_json TEXT, collected_at TEXT);")
    return con


def test_competition_branches(env):
    con = _radar(env / "radar.db")
    now = tk._ts()
    con.executemany("INSERT INTO searches(keyword,result_count,searched_at) VALUES(?,?,?)",
                    [("a", 5, now), ("a", 50, now), ("a", 7, "2000-01-01 00:00:00")])
    con.executemany("INSERT INTO videos VALUES(?,?,?,?,?)",
                    [("1", "t", 1, '{"keyword": "b"}', now), ("2", "t", 1, '{"keyword": "b"}', now)])
    con.commit()
    assert tk.competition_for("a", db=con) == (50, "search")
    assert tk.competition_for("b", db=con) == (2, "videos")
    assert tk.competition_for("c", db=con) == (None, "none")


def test_score_and_order(env):
    con = _radar(env / "radar.db")
    con.execute("INSERT INTO searches VALUES(1,'b',99,?)", (tk._ts(),)); con.commit(); con.close()
    tk.fetch_rss(fn=_snap("2026-12-01T00:00:00", (("a", 1000000), ("b", 1000000), ("c", 10000))))
    rows = tk.score(days=3650)
    by = {r["keyword"]: r for r in rows}
    assert by["a"]["competition_source"] == "none" and by["a"]["gap"] == by["a"]["demand"] == 75
    assert by["b"]["gap"] == pytest.approx(35, abs=1)
    gaps = [r["gap"] for r in rows]
    assert gaps == sorted(gaps, reverse=True)
    assert "a" in tk.render_table(rows)


def test_explore_ratelimit_cooldown(env):
    calls = []

    def fake(**k):
        calls.append(k)
        raise RateLimitError("429")

    r = tk.fetch_explore(["x"], fn=fake)
    assert r["blocked"] == "rate_limit" and len(calls) == 1
    r2 = tk.fetch_explore(["x"], fn=fake)
    assert r2["blocked"] == "cooldown" and len(calls) == 1
    with pytest.raises(tk.TrendsError) as e:
        tk.fetch_explore(["a", "b", "c"], fn=fake)
    assert e.value.rc == 2


def test_selftest(env):
    assert tk.selftest() == 0
