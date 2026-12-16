"""#384 테스트 계약: ref_batch 3채널·해외 카테고리 선별 + ref_trends. 네트워크·LLM·키·실제 DB 0."""
import json
from datetime import datetime
from pathlib import Path

import pytest

from studio import ref_batch as rb
from studio import ref_trends as rt

ROOT = Path(__file__).resolve().parents[1]
CATS = rb.load_categories()
KEYS5 = {"video_id", "views", "title", "viral_score", "duration"}


def _row(vid, views=20000, score=1.0, dur=40.0):
    return {"video_id": vid, "views": views, "title": "t" + vid, "viral_score": score, "duration": dur}


def _fake_top(**_):
    data = {
        "경제 쇼츠": [_row("a1", score=2.0), _row("dup", score=1.0)],
        "금리 환율": [_row("a2", score=5.0), _row("dup", score=1.0)],
        "stock market news": [_row("a3", score=3.0)],
        "日本 経済": [_row("a4", score=0.5)],
        "살림 꿀템": [_row("z1", score=9.0)],
    }

    def top(*, keyword=None, limit=50, days=None):
        return list(data.get(keyword, []))

    return top


@pytest.fixture
def iso(tmp_path, monkeypatch):
    monkeypatch.setattr(rb, "CATEGORY_MAP_PATH", tmp_path / "map.json")
    monkeypatch.setattr(rb.ref_db, "list_records", lambda **k: [])
    monkeypatch.setattr(rb, "run_batch", lambda *a, **k: {"done": [], "skipped": [], "failed": [], "ok": True})
    return ["--out", str(tmp_path / "s.md"), "--no-drive"]


def _rec(vid, title="T"):
    return {"source": {"video_id": vid, "title": title + vid, "views": 12345, "duration_sec": 40, "channel_title": "C"}}


PAYLOAD = {
    "at": "2026-12-17T05:00:00+09:00",
    "categories": {
        "econ": {"keywords": [{"keyword": "금리 인상", "source": "트렌드 KR"}, {"keyword": "환율", "source": "자동완성"}], "sources": ["트렌드 KR", "자동완성"]},
        "living": {"keywords": [], "sources": []},
        "lofi": {"keywords": [{"keyword": "lofi jazz", "source": "자동완성"}], "sources": ["자동완성"]},
    },
    "errors": [],
}


# 1~3 정본
def test_load_categories_real():
    assert CATS["order"] == ["econ", "living", "lofi"]
    c = CATS["categories"]
    assert "숫자로 읽는 세상" in c["econ"]["title"]
    assert "오늘의 리빙픽" in c["living"]["title"]
    assert "Cozy Block Lofi" in c["lofi"]["title"]
    assert all(len(c[k]["keywords"]) >= 3 for k in c)
    assert {k["region"] for k in c["econ"]["keywords"]} >= {"KR", "US", "JP"}


def test_load_categories_safe(tmp_path):
    empty = {"order": [], "categories": {}}
    assert rb.load_categories(path=tmp_path / "none.json") == empty
    bad = tmp_path / "bad.json"
    bad.write_text("{깨짐", encoding="utf-8")
    assert rb.load_categories(path=bad) == empty


def test_categories_match_radar():
    radar = json.loads((ROOT / "config" / "radar_targets.json").read_text(encoding="utf-8"))
    have = {(k["keyword"], k["region"], k["lang"]) for k in radar["keywords"]}
    want = {(k["keyword"], k["region"], k["lang"]) for c in CATS["categories"].values() for k in c["keywords"]}
    assert want <= have
    assert len(radar["keywords"]) <= 15
    assert radar["options"]["max_keywords"] >= len(radar["keywords"])
    assert radar["options"]["max_units_per_run"] >= len(radar["keywords"]) * 100


# 4~6 선별
def test_category_candidates():
    out = rb.category_candidates(CATS, "econ", limit=3, top=_fake_top())
    ids = [x["video_id"] for x in out]
    assert ids == ["a2", "a3", "a1", "dup", "a4"] or ids == ["a2", "a3", "a1", "a4", "dup"] or (
        ids[0] == "a2" and len(ids) == len(set(ids)) == 5 and "z1" not in ids)
    scores = [x["viral_score"] or 0 for x in out]
    assert scores == sorted(scores, reverse=True)
    for x in out:
        assert KEYS5 <= set(x)
        assert "keyword" in x and "region" in x


def test_category_candidates_unknown():
    def boom(**k):
        raise AssertionError("top 호출 금지")
    assert rb.category_candidates(CATS, "nope", top=boom) == []


def test_select_targets_category():
    got = rb.select_targets(category="econ", limit=1, top=_fake_top(), exists=lambda v: False, cats=CATS)
    assert len(got) == 1
    assert got[0]["category"] == "econ"
    kws = {k["keyword"] for k in CATS["categories"]["econ"]["keywords"]}
    regs = {k["region"] for k in CATS["categories"]["econ"]["keywords"]}
    assert got[0]["keyword"] in kws and got[0]["region"] in regs


# 7~12 main
def _spy(monkeypatch, per_call=0):
    calls = []
    n = {"i": 0}

    def fake(**kw):
        calls.append(kw)
        out = []
        for _ in range(per_call):
            n["i"] += 1
            out.append({"video_id": "v%d" % n["i"], "category": kw.get("category")})
        return out

    monkeypatch.setattr(rb, "select_targets", fake)
    return calls


def test_main_default_three_channels(monkeypatch, capsys):
    calls = _spy(monkeypatch)
    assert rb.main(["--dry-run"]) == 0
    assert [c.get("category") for c in calls] == ["econ", "living", "lofi"]
    assert all("min_duration" in c and "max_duration" in c for c in calls)


def test_main_category_econ(monkeypatch):
    calls = _spy(monkeypatch)
    assert rb.main(["--dry-run", "--category", "econ"]) == 0
    assert len(calls) == 1 and calls[0]["category"] == "econ"


def test_main_limit_total(monkeypatch, capsys):
    _spy(monkeypatch, per_call=2)
    assert rb.main(["--dry-run", "--limit", "3", "--per-category", "2"]) == 0
    assert "계획 3건" in capsys.readouterr().out


def test_main_bad_args(monkeypatch):
    _spy(monkeypatch)
    assert rb.main(["--dry-run", "--category", "nope"]) == 2
    assert rb.main(["--dry-run", "--per-category", "0"]) == 2


def test_main_no_trends(monkeypatch, iso):
    def boom(*a, **k):
        raise AssertionError("collect 호출 금지")
    monkeypatch.setattr(rb.ref_trends, "collect", boom)
    assert rb.main(["--no-trends", "--urls", "a"] + iso) == 0


def test_main_dry_run_no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("금지")
    monkeypatch.setattr(rb.ref_trends, "collect", boom)
    monkeypatch.setattr(rb, "run_batch", boom)
    assert rb.main(["--dry-run", "--urls", "a"]) == 0


# 13~19 ref_trends
def test_parse_suggest():
    assert rt.parse_suggest('["경제",["경제","경제뉴스"],[]]') == ["경제", "경제뉴스"]
    for bad in ("", "{깨짐", '{"a":1}'):
        assert rt.parse_suggest(bad) == []


def test_parse_trends():
    xml = ("<rss><channel><title>Daily</title>"
           "<item><title>마이크론 &amp; 決算</title><ht:approx_traffic>2,000+</ht:approx_traffic></item>"
           "<item><title>lg 트윈스</title><ht:approx_traffic>500+</ht:approx_traffic></item></channel></rss>")
    out = rt.parse_trends(xml)
    assert len(out) == 2
    assert out[0]["keyword"] == "마이크론 & 決算" and out[0]["traffic"] == "2,000+"
    assert rt.parse_trends("") == [] and rt.parse_trends("<rss></rss>") == []


def test_suggest_url_and_failure():
    seen = []

    def fetch(url, **k):
        seen.append(url)
        return '["x",["a","b"],[]]'

    assert rt.suggest("作業用BGM", region="JP", fetch=fetch) == ["a", "b"]
    assert "hl=ja" in seen[0] and "gl=JP" in seen[0] and "ds=yt" in seen[0]

    def err(url, **k):
        raise OSError("net")

    assert rt.suggest("x", region="KR", fetch=err) == []


def test_trends_failure_safe():
    def err(url, **k):
        raise OSError("net")

    assert rt.trends("KR", fetch=err) == []


def test_classify():
    assert rt.classify("미국 금리 인상", CATS) == "econ"
    assert rt.classify("주방 수납 꿀템", CATS) == "living"
    assert rt.classify("lofi jazz", CATS) == "lofi"
    assert rt.classify("축구 경기", CATS) is None


def _net(counter):
    def fetch(url, **k):
        counter["n"] += 1
        if "trends.google.com" in url:
            if "geo=KR" in url:
                return "<rss><channel><item><title>미국 금리 전망</title><ht:approx_traffic>1,000+</ht:approx_traffic></item></channel></rss>"
            return "<rss><channel></channel></rss>"
        q = url.split("q=")[1].split("&")[0]
        return json.dumps([q, [q + "a", q + "b"], []])

    return fetch


def test_collect_ok_and_cache(tmp_path):
    counter = {"n": 0}
    cp = tmp_path / "cache.json"
    now = datetime(2026, 12, 17, 5, 0, 0)
    out = rt.collect(CATS, fetch=_net(counter), cache_path=cp, now=now)
    assert out["errors"] == []
    for cid in CATS["order"]:
        kws = out["categories"][cid]["keywords"]
        assert len(kws) <= 5
        assert all(set(k) == {"keyword", "source"} for k in kws)
    econ = out["categories"]["econ"]["keywords"]
    assert any(k["source"] == "트렌드 KR" for k in econ)
    assert any(k["source"] == "자동완성" for k in econ)
    first = counter["n"]
    assert first > 0
    again = rt.collect(CATS, fetch=_net(counter), cache_path=cp, now=now)
    assert counter["n"] == first
    assert again["categories"]["econ"]["keywords"] == econ


def test_collect_total_failure(tmp_path):
    def err(url, **k):
        raise OSError("net")

    out = rt.collect(CATS, fetch=err, cache_path=tmp_path / "c.json", now=datetime(2026, 12, 17))
    assert out["errors"]
    for cid in CATS["order"]:
        assert out["categories"][cid]["keywords"] == []


# 20~22 요약
def test_trends_section():
    md = "\n".join(rb.trends_section(PAYLOAD, CATS))
    for s in ("## 오늘 뜨는 키워드", "| 카테고리 | 급상승 키워드 TOP 5 | 출처 |", "|---|---|---|",
              "경제 · 숫자로 읽는 세상", "금리 인상", "트렌드 KR"):
        assert s in md
    rows = [ln for ln in md.splitlines() if ln.startswith("| 경제")]
    assert rows and rows[0].count("|") == 4
    none_md = "\n".join(rb.trends_section(None, CATS))
    assert "## 오늘 뜨는 키워드" in none_md and "| - | - |" in none_md


def test_render_summary_categories():
    recs = [_rec("v1"), _rec("v2")]
    cmap = {"v1": {"category": "econ", "region": "JP", "keyword": "日本 経済"},
            "v2": {"category": "living", "region": "US", "keyword": "kitchen gadgets"}}
    md = rb.render_summary(recs, trends=PAYLOAD, cats=CATS, cat_map=cmap)
    assert md.index("## 오늘 뜨는 키워드") < md.index("### 1.")
    assert "## 경제 · 숫자로 읽는 세상 (1건)" in md
    assert "## 살림템 · 오늘의 리빙픽 (1건)" in md
    line = [ln for ln in md.splitlines() if "`v1`" in ln][0]
    assert "· JP/日本 経済" in line
    assert "| 시간(초) | 화면·대비 구성 | 실제 자막·강조 | 차용 이미지/자료 + 왜 썼는지(이유) | 사운드·호흡 |" in md
    plain = rb.render_summary(recs)
    assert "## 1. Tv1" in plain and "## 경제" not in plain
    assert "| - | - | - | - | - |" in rb.render_summary([{}])


def test_category_map_roundtrip(tmp_path):
    p = tmp_path / "m.json"
    rb.save_category_map({"v1": {"category": "econ"}}, path=p)
    assert rb.load_category_map(path=p) == {"v1": {"category": "econ"}}
    rb.save_category_map({"v2": {"category": "lofi"}}, path=p)
    assert set(rb.load_category_map(path=p)) == {"v1", "v2"}
    p.write_text("{깨짐", encoding="utf-8")
    assert rb.load_category_map(path=p) == {}
