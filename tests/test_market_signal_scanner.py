import json
from datetime import date, timedelta

from ai_gateway.fact_check import fact_whitelist_check
from studio.tools import market_signal_scanner as ms
from studio.tools.video_precheck import check_hook


def _rep():
    return ms.scan(ms.UNIVERSE, ms._synthetic_loader(ms.UNIVERSE))


def test_rsi14_wilder_bounds():
    assert ms.rsi14([float(i) for i in range(40)]) == 100.0
    assert ms.rsi14([float(-i) for i in range(40)]) == 0.0
    assert 30 < ms.rsi14([100.0 + i % 2 for i in range(40)]) < 70


def test_rsi14_needs_warmup():
    assert ms.rsi14([1.0] * 14) is None and ms.rsi14([1.0] * 15) == 50.0


def test_signals_near_52w_high_and_low():
    hi, lo = ms.signals_for(ms.synthetic_rows("high")), ms.signals_for(ms.synthetic_rows("low"))
    assert hi["near_52w_high"] and not hi["near_52w_low"]
    assert lo["near_52w_low"] and not lo["near_52w_high"]


def test_signals_volume_excludes_today():
    rows = ms.synthetic_rows("high")
    assert ms.signals_for(rows)["vol_ratio"] == 3.0
    for r in rows:
        r["volume"] = 0
    sig = ms.signals_for(rows)
    assert sig["vol_ratio"] is None and sig["vol_surge"] is False


def test_signals_ma200_cross_up_and_down():
    assert ms.signals_for(ms.synthetic_rows("cross_up"))["ma200_event"] == "cross_up"
    assert ms.signals_for(ms.synthetic_rows("cross_down"))["ma200_event"] == "cross_down"


def test_signals_insufficient_rows():
    rep = ms.scan(ms.UNIVERSE[:1], lambda t: (ms.synthetic_rows(n=199), False))
    assert rep["errors"] == [{"ticker": "SPY", "reason": "데이터 부족(199)"}] and not rep["candidates"]


def test_score_counts_capped_at_four():
    every = {k: True for k in ("near_52w_high", "near_52w_low", "rsi_overbought", "rsi_oversold", "vol_surge")}
    assert ms.score({**every, "ma200_event": "cross_up"}) == 4 and ms.score({}) == 0


def test_score_ma200_is_event_only():
    assert ms.score({"ma200_event": "above"}) == 0 and ms.score({"ma200_event": "below"}) == 0
    assert ms.score({"ma200_event": "cross_up"}) == 1 and ms.score({"ma200_event": "cross_down"}) == 1
    assert ms.score({"ma200_event": "above", "ma200_near": True}) == 1
    assert ms.score({"ma200_event": "below", "ma200_near": False}) == 0
    every = {k: True for k in ("near_52w_high", "rsi_overbought", "vol_surge", "ma200_near")}
    assert ms.score({**every, "ma200_event": "cross_up"}) == 4


def test_signals_ma200_near_fields():
    sig = ms.signals_for(ms.synthetic_rows("cross_up"))
    assert "ma200_dist_pct" in sig and sig["ma200_near"] == (abs(sig["ma200_dist_pct"]) <= 3.0)


def test_candidates_sorted_and_filtered():
    def mk(t, s, chg, stale=False):
        return {"ticker": t, "score": s, "stale": stale, "signals": {"chg_1d_pct": chg}}

    out = ms.select([mk("A", 3, 1), mk("B", 4, 0), mk("C", 3, -5), mk("D", 2, 9), mk("E", 4, 9, True)])
    assert [c["ticker"] for c in out] == ["B", "C", "A"]
    old = date.today() - timedelta(days=30)
    assert not ms.scan(ms.UNIVERSE[:1], lambda t: (ms.synthetic_rows(end=old), False))["candidates"]


def test_hook_korean_number_question_under_60():
    cands = _rep()["candidates"]
    assert cands
    for c in cands:
        for text in (c["hook"], c["hook_alt"]):
            assert len(text) <= 60 and "?" in text
            assert not any(ch.isascii() and ch.isalpha() for ch in text), text
        assert c["hook"] != c["hook_alt"]


def test_hook_passes_video_precheck_check_hook():
    for c in _rep()["candidates"]:
        for text in (c["hook"], c["hook_alt"]):
            res = check_hook(hook_texts=[text])
            assert res["ok"] and {"number", "question"} <= {h["type"] for h in res["hits"]}, text


def test_hook_numbers_are_in_fact_draft(tmp_path):
    for c in _rep()["candidates"]:
        facts = tmp_path / "facts.json"
        facts.write_text(json.dumps({"facts": c["fact_draft"]}, ensure_ascii=False), encoding="utf-8")
        res = fact_whitelist_check([("hook", c["hook"]), ("alt", c["hook_alt"])], facts)
        assert res["ok"], (res["violations"], res["errors"])


def test_offline_without_cache_returns_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "CACHE_DIR", tmp_path / "cache")
    out = tmp_path / "out.json"
    assert ms.main(["--offline", "--out", str(out)]) == 3 and not out.exists()


def test_selftest_passes():
    assert ms.main(["--selftest"]) == 0


def test_dry_run_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "CACHE_DIR", tmp_path / "cache")
    assert ms.main(["--dry-run", "--out", str(tmp_path / "out.json")]) == 0
    assert not list(tmp_path.iterdir())
