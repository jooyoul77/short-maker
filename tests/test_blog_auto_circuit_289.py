"""#289 노출 서킷 브레이커·안전모드·초세부 키워드·실사 우선 (오프라인, 네트워크·LLM·발행 0건)."""
from datetime import datetime, timedelta

import pytest
from PIL import Image

from blog_auto import checks, circuit, config, feedback, guard, images, index_check, keywords, run, slots

CFG = config.read_json(config.SCHEDULE_FILE)
POL = circuit.policy(CFG)
LONG = "<html>" + "가" * 2500 + "{}</html>"


def P(*vs):
    return [{"verdict": v} for v in vs]


# ---- index_check ----
def test_judge_log_no_found():
    page = LONG.format('<a href="https://blog.naver.com/ohjooyoul/223999999999">x</a>')
    assert index_check.judge(page, 200, "223999999999", "t")[:2] == ("INDEXED", "log_no_found")


def test_judge_no_result():
    assert index_check.judge(LONG.format("검색결과가 없습니다"), 200, "223999999999", "t")[:2] == ("MISSING", "no_result")


def test_judge_not_in_page1():
    assert index_check.judge(LONG.format("<a href='/ohjooyoul/1'>다른글</a>"), 200, "223999999999", "t")[:2] == ("MISSING", "not_in_page1")


@pytest.mark.parametrize("w", ["captcha", "https://nid.naver.com/login", "자동입력 방지"])
def test_judge_blocked(w):
    assert index_check.judge(LONG.format(w), 200, "223999999999", "t")[:2] == ("UNKNOWN", "blocked")


@pytest.mark.parametrize("page", ["", "x" * 1000])
def test_judge_empty(page):
    assert index_check.judge(page, 200, "223999999999", "t")[:2] == ("UNKNOWN", "empty_response")


def test_big_normal_page_with_login_script_is_not_blocked():
    page = LONG.format("x" * 40000 + 'captcha https://nid.naver.com/nidlogin 에 대한 검색결과가 없습니다.')
    assert index_check.judge(page, 200, "223999999999", "t")[:2] == ("MISSING", "no_result")


def test_judge_http_error():
    assert index_check.judge("", 429, "1", "t")[:2] == ("UNKNOWN", "http_429")


def test_judge_title_found_without_log_no():
    t = "겨울 가습기 추천 단점 비교"
    page = LONG.format(f"<div><strong>겨울 가습기</strong> 추천 단점 비교</div><input value='{t}'>")
    assert index_check.judge(page, 200, "", t)[:2] == ("INDEXED", "title_found")


def test_title_in_search_box_only_is_not_found():
    t = "겨울 가습기 추천 단점 비교"
    page = LONG.format(f"<input value='{t}'><title>{t} : 네이버</title>")
    assert index_check.judge(page, 200, "", t)[0] == "MISSING"


def test_dry_writes_nothing(tmp_path):
    rows = [{"state": "published", "slot": "naver_1030", "date": "2026-12-14", "at": "10:30", "title": "글",
             "url": "https://blog.naver.com/ohjooyoul/223111111111"}]
    path, mir = tmp_path / "h.json", tmp_path / "m.json"
    out = index_check.refresh(CFG, path, dry=True, rows=rows, rss_text="", fetcher=lambda u: (200, LONG.format("")),
                              sleep=lambda s: None, mirror=mir)
    assert not path.exists() and not mir.exists()
    assert out["posts"][0]["verdict"] == "MISSING"


def test_refresh_saves_and_keeps_safe_on_few_samples(tmp_path, monkeypatch):
    monkeypatch.setattr(index_check.alert, "raise_error", lambda *a, **k: True)
    rows = [{"state": "published", "slot": "naver_1030", "date": f"2026-12-1{i}", "at": "10:30", "title": f"글{i}",
             "url": f"https://blog.naver.com/ohjooyoul/22311111111{i}"} for i in range(3)]
    path = tmp_path / "h.json"
    out = index_check.refresh(CFG, path, rows=rows, rss_text="", fetcher=lambda u: (200, "x"), sleep=lambda s: None,
                              mirror=tmp_path / "m.json")
    assert path.exists() and out["mode"] == "safe" and out["counts"]["unknown"] == 3


def test_rss_items_parse():
    xml = ("<rss><channel><item><title>제목A</title><link>https://blog.naver.com/ohjooyoul/223000000001</link>"
           "<pubDate>Mon, 14 Dec 2026 01:00:00 +0000</pubDate></item></channel></rss>")
    it = index_check.rss_items(xml)
    assert it[0]["title"] == "제목A" and index_check.log_no_of(it[0]["url"]) == "223000000001"


# ---- circuit ----
def test_decide_rules():
    assert circuit.decide(P("MISSING", "MISSING", "INDEXED"), "normal", POL)[0] == "safe"
    assert circuit.decide(P("UNKNOWN", "UNKNOWN", "UNKNOWN"), "safe", POL)[0] == "safe"
    assert circuit.decide(P("UNKNOWN", "UNKNOWN", "UNKNOWN"), "normal", POL)[0] == "normal"
    assert circuit.decide(P("INDEXED", "INDEXED", "INDEXED"), "safe", POL)[0] == "normal"
    assert circuit.decide(P("INDEXED", "INDEXED", "MISSING"), "safe", POL)[0] == "safe"
    assert circuit.decide(P("MISSING", "MISSING"), "normal", POL) == ("normal", "insufficient_samples:2")


def test_manual_until_holds():
    now = datetime(2026, 12, 14, 12, 0)
    fut = circuit.iso(now + timedelta(hours=5))
    assert circuit.decide(P("MISSING", "MISSING", "MISSING"), "normal", POL, manual_until=fut, now=now) == ("normal", "manual_hold")
    past = circuit.iso(now - timedelta(hours=1))
    assert circuit.decide(P("MISSING", "MISSING", "MISSING"), "normal", POL, manual_until=past, now=now)[0] == "safe"


def test_gate():
    s, n = {"mode": "safe"}, {"mode": "normal"}
    assert circuit.gate("naver_1500", CFG, s) == "mode_hold" and circuit.gate("naver_1930", CFG, s) == "mode_hold"
    for sl in ("naver_1030", "magazine_sat", "blogger_0800"):
        assert circuit.gate(sl, CFG, s) is None
    assert circuit.gate("naver_1930", CFG, n) is None and circuit.gate("naver_1500", CFG, n) == "mode_hold"


def test_current_stale(tmp_path):
    now = datetime(2026, 12, 14, 12, 0)
    c = circuit.current(CFG, {"mode": "safe", "checked_at": circuit.iso(now - timedelta(hours=50))}, now)
    assert c["stale"] and c["mode"] == "safe"


def test_set_manual(tmp_path):
    p = tmp_path / "h.json"
    st = circuit.set_manual("normal", "점검 통과", 72, p, datetime(2026, 12, 14, 12, 0))
    assert st["mode"] == "normal" and st["mode_reason"].startswith("manual:") and st["history"][-1]["to"] == "normal"


# ---- guard / run ----
def test_guard_mode_hold_before_window():
    now = datetime(2026, 12, 15, 3, 0)
    kw = dict(allowed_slots=["naver_1030"], hold=["naver_1500"])
    assert guard.check("naver_1500", now, CFG, [], **kw) == "mode_hold"
    assert guard.check("naver_1930", now, CFG, [], **kw) == "mode_hold"
    assert guard.check("naver_1030", now, CFG, [], **kw) == "outside_window"
    assert guard.check("naver_1500", now, CFG, [], dry=True, **kw) is None
    assert guard.check("naver_1500", now, CFG, [], force=True, **kw) is None


@pytest.fixture
def stub_run(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "_pipeline", lambda *a, **k: {"state": "dry_run"})
    monkeypatch.setattr(run, "finish", lambda *a, **k: None)
    monkeypatch.setattr(run, "write_report", lambda *a, **k: tmp_path / "r.json")
    monkeypatch.setattr(run.alert, "raise_error", lambda *a, **k: True)
    return tmp_path


def _deps(tmp, sleeps, mode="safe"):
    return {"cfg": CFG, "rows": [], "log": lambda m: None, "sleep": sleeps.append, "lock_path": tmp / "lock",
            "circuit_state": {"mode": mode, "checked_at": circuit.iso(datetime(2026, 12, 14, 9, 0))}}


def test_safe_jitter_sleeps_at_most_25min(stub_run):
    sl = []
    run.run_slot("naver_1030", datetime(2026, 12, 14, 10, 30), publish=True, deps=_deps(stub_run, sl))
    assert len(sl) == 1 and 0 <= sl[0] <= 25 * 60


def test_dry_run_and_published_never_sleep(stub_run):
    sl = []
    run.run_slot("naver_1030", datetime(2026, 12, 14, 10, 30), publish=False, deps=_deps(stub_run, sl))
    d = _deps(stub_run, sl)
    d["rows"] = [{"date": "2026-12-14", "slot": "naver_1030", "state": "published"}]
    run.run_slot("naver_1030", datetime(2026, 12, 14, 10, 30), publish=True, deps=d)
    assert sl == []


def test_normal_mode_no_jitter_and_1930_hold_in_safe(stub_run):
    sl = []
    run.run_slot("naver_1030", datetime(2026, 12, 14, 10, 30), publish=True, deps=_deps(stub_run, sl, "normal"))
    e = run.run_slot("naver_1930", datetime(2026, 12, 14, 19, 30), publish=True, deps=_deps(stub_run, sl, "safe"))
    assert sl == [] and e["state"] == "mode_hold"


# ---- keywords ----
def row(kw, vol, comp="낮음"):
    return {"relKeyword": kw, "monthlyPcQcCnt": vol, "monthlyMobileQcCnt": 0, "compIdx": comp}


def test_rank_prefers_longtail_and_fresh():
    r = keywords.rank([row("로봇청소기", 90000, "높음"), row("로봇청소기 물걸레 청소", 400)], day="2026-12-14")
    assert r[0]["keyword"] == "로봇청소기 물걸레 청소" and r[0]["words"] == 3
    r = keywords.rank([row("가습기 추천 후기", 500), row("겨울 가습기 추천", 500)], day="2026-12-14")
    assert r[0]["keyword"] == "겨울 가습기 추천" and r[0]["fresh"]


def test_rank_excludes_and_min_volume():
    r = keywords.rank([row("겨울 가습기 추천", 500), row("주방 수납 정리", 100), row("연말 집들이 선물", 500)], exclude={"겨울 가습기 추천"})
    assert [x["keyword"] for x in r] == ["연말 집들이 선물"]


def test_fresh_terms_all_months():
    assert all(slots.fresh_terms(f"2026-{m:02d}-10") for m in range(1, 13)) and "겨울" in slots.fresh_terms("2026-12-14")


# ---- images ----
def _png(p, w=800, h=600):
    Image.new("RGB", (w, h), (10, 120, 200)).save(p)


def test_real_photos_in_build(tmp_path):
    ph = tmp_path / "ph"
    ph.mkdir()
    _png(ph / "a.png")
    _png(ph / "b.png")
    _png(ph / "_skip.png")
    _png(ph / "small.png", 300, 300)
    picks = images.real_photo_paths("2026-12-14", 2, ph)
    assert len(picks) == 2 and all(not p.name.startswith("_") and p.name != "small.png" for p in picks)
    res = images.build(tmp_path / "o", {"title": "t", "body_markdown": "첫 문장은 충분히 길어요. 둘째 문장도 충분히 길어요."}, {"day": "d"}, 5,
                       ["cover", "table"], comfy=None, gif_fn=lambda *a, **k: None, real_photos=picks)
    keys = [k for k, _ in res["files"]]
    assert keys[0] == "cover" and keys[1] == "photo0" and "photo1" in keys
    assert 4 <= res["count"] <= 8 and "real_photos_missing" not in res["warnings"]


def test_no_real_photos_warns(tmp_path):
    assert images.real_photo_paths("2026-12-14", 2, tmp_path / "none") == []
    res = images.build(tmp_path / "o", {"title": "t", "body_markdown": "첫 문장은 충분히 길어요."}, {"day": "d"}, 4, ["cover"],
                       comfy=None, gif_fn=lambda *a, **k: None, real_photos=[])
    assert "real_photos_missing" in res["warnings"] and res["count"] >= 2


# ---- checks ----
def _draft(body):
    return {"title": "겨울 가습기 추천 비교", "body_markdown": body, "tags": list("abcde"), "table_rows": [["a", "b"], ["c", "d"]]}


def test_safe_links_block():
    fb = feedback.load()
    bad = checks.run_checks(_draft("본문 https://example.com/x 입니다"), "naver_1030", fb, safe=True)
    assert any(v["rule_id"] == "CHK-SAFE-LINK" for v in bad["block"])
    ok = checks.run_checks(_draft("링크 없는 본문입니다"), "naver_1030", fb, safe=True)
    assert not any(v["rule_id"] == "CHK-SAFE-LINK" for v in ok["block"])
    assert not any(v["rule_id"] == "CHK-SAFE-LINK" for v in checks.run_checks(_draft("본문 https://example.com/x"), "naver_1030", fb)["violations"])


def test_title_longtail_warn():
    fb = feedback.load()
    w = checks.run_checks(_draft("본문"), "naver_1030", fb, keyword="로봇 청소기 물걸레")["warn"]
    assert any(v["rule_id"] == "CHK-KWLONG" for v in w)
    w = checks.run_checks(_draft("본문"), "naver_1030", fb, keyword="겨울 가습기 추천")["violations"]
    assert not any(v["rule_id"] == "CHK-KWLONG" for v in w)


# ---- safe 해금 기준: [TEST] 제외 + 정보글 최소 편수 ----
def test_collect_excludes_test_posts():
    rows = [{"state": "published", "slot": "naver_1030", "date": "2026-12-2%d" % i, "at": "10:30", "title": t,
             "url": "https://blog.naver.com/ohjooyoul/2240000000%d" % i}
            for i, t in enumerate(["[TEST] 3마디 E2E", "실제 글 A", "[test] 소문자", "실제 글 B"])]
    got = index_check.collect(limit=5, rows=rows, rss_text="")
    assert [p["title"] for p in got] == ["실제 글 B", "실제 글 A"]


def test_exit_safe_needs_min_info_posts():
    pol = {**POL, "exit_safe_min_info_posts": 5}
    idx = P("INDEXED", "INDEXED", "INDEXED")
    assert circuit.decide(idx, "safe", pol, info_posts=4) == ("safe", "need_info_posts:4/5")
    assert circuit.decide(idx, "safe", pol, info_posts=5)[0] == "normal"
    assert circuit.decide(idx, "safe", pol)[0] == "normal"          # info_posts 미지정이면 기존 동작
    assert circuit.decide(P("MISSING", "MISSING", "INDEXED"), "normal", pol, info_posts=0)[0] == "safe"  # 재진입은 영향 없음


def test_count_info_posts_skips_test_and_external():
    rows = [{"state": "published", "slot": "naver_1030", "title": "A"}, {"state": "published", "slot": "naver_1930", "title": "B"},
            {"state": "published", "slot": "naver_1030", "title": "[TEST] C"}, {"state": "published", "slot": "blogger_0800", "title": "D"},
            {"state": "failed", "slot": "naver_1030", "title": "E"}]
    assert index_check.count_info_posts(rows) == 2
