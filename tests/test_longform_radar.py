"""롱폼 레이더 테스트 계약: 해외경제 롱폼(8~30분) 레이더. 네트워크·API 키·실제 DB 0.

`studio/longform_radar.py` 의 설정·계획·검색(medium+long)·길이 필터·DB·리포트·가드를 본다.
`tests/test_ref_batch_384.py` 의 쇼츠 쪽 계약(카테고리·정본 일치)은 그대로 유지되는지도 함께 본다.
"""
import json
from pathlib import Path

import pytest

from studio import longform_radar as lr
from studio import radar, radar_batch

ROOT = Path(__file__).resolve().parents[1]


def _row(vid="v1", views=120000, dur=900, score=2.5, lang="ko", region="KR", keyword="미국 부채 이자",
         title="미국 부채 40조, 왜 아직 안 터지나?", channel="채널"):
    return {"video_id": vid, "title": title, "views": views, "duration": dur, "viral_score": score,
            "subscribers": 100000, "lang": lang, "region": region, "keyword": keyword,
            "channel_title": channel, "url": f"https://youtu.be/{vid}", "published_at": "2026-12-01T00:00:00Z"}


# ---------------------------------------------------------------- 1~3 설정·계획
def test_longform_config_present():
    cfg, note = lr.load_targets()
    assert cfg is not None and note == ""
    kws = cfg["keywords"]
    assert len(kws) == 18
    locales = {}
    for k in kws:
        locales[(k["region"], k["lang"])] = locales.get((k["region"], k["lang"]), 0) + 1
    assert locales == {("KR", "ko"): 9, ("US", "en"): 3, ("GB", "en"): 3, ("JP", "ja"): 3}
    opts = cfg["options"]
    assert opts["durations"] == ["medium", "long"]
    assert opts["min_seconds"] == 480 and opts["max_seconds"] == 1800
    assert opts["published_days"] >= 90


def test_longform_mandated_keywords():
    cfg, _ = lr.load_targets()
    words = {k["keyword"] for k in cfg["keywords"]}
    for want in ("일본 경제 위기", "중국 경제 붕괴", "미국 부채 이자", "엔저 환율 전망", "유럽 독일 경제", "엔화 폭락",
                 "economy crisis documentary", "china economy collapse", "us debt crisis", "japan yen crisis",
                 "日本経済 危機", "円安 解説"):
        assert want in words, want


def test_config_matches_ref_categories():
    radar = json.loads((ROOT / "config" / "radar_targets.json").read_text(encoding="utf-8"))
    cats = json.loads((ROOT / "config" / "ref_categories.json").read_text(encoding="utf-8"))
    want = {(k["keyword"], k["region"], k["lang"]) for k in radar["longform"]["keywords"]}
    have = {(k["keyword"], k["region"], k["lang"]) for k in cats["categories"]["econ"]["longform_keywords"]}
    assert want == have and len(want) == 18
    # 쇼츠 레이더 쪽 15키워드 상한은 그대로(#384 계약 보호)
    assert len(radar["keywords"]) == 15
    assert radar["options"]["max_keywords"] >= len(radar["keywords"])
    assert radar["options"]["max_units_per_run"] >= len(radar["keywords"]) * 100


def test_build_plan_units_and_filters():
    cfg, _ = lr.load_targets()
    plan = lr.build_plan(cfg)
    assert len(plan["keywords"]) == 18 and len(plan["channels"]) == 6
    assert plan["est_units"] == 18 * 2 * 100 + 18 * 2 + 6 * 3
    assert lr.build_plan(cfg, max_keywords=3)["keywords"][0]["keyword"] == "일본 경제 위기"
    assert len(lr.build_plan(cfg, max_keywords=3)["keywords"]) == 3
    only = lr.build_plan(cfg, only="円安 解説")
    assert [k["keyword"] for k in only["keywords"]] == ["円安 解説"]
    assert lr.build_plan(cfg, no_channels=True)["channels"] == []
    assert lr.build_plan(None)["keywords"] == []


def test_load_targets_safe(tmp_path):
    assert lr.load_targets(tmp_path / "none.json")[0] is None
    bad = tmp_path / "bad.json"
    bad.write_text("{깨짐", encoding="utf-8")
    assert lr.load_targets(bad)[0] is None
    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"keywords": []}), encoding="utf-8")
    cfg, note = lr.load_targets(empty)
    assert cfg is None and "longform" in note


# ---------------------------------------------------------------- 4 길이 창
def test_in_window_and_bucket():
    opts = dict(lr.DEFAULTS)
    assert not lr.in_window(0, opts) and not lr.in_window(479, opts)
    assert lr.in_window(480, opts) and lr.in_window(1800, opts)
    assert not lr.in_window(1801, opts)
    assert lr.bucket_of(600) == "8~13분" and lr.bucket_of(779) == "8~13분"
    assert lr.bucket_of(780) == "13~20분" and lr.bucket_of(1199) == "13~20분"
    assert lr.bucket_of(1200) == "20~30분"


# ---------------------------------------------------------------- 5 검색(medium+long)
def _video(vid, dur="PT15M", views="120000", title="t"):
    return {"id": vid, "snippet": {"title": title, "channelId": "c" + vid, "channelTitle": "ch" + vid,
                                   "publishedAt": "2026-12-01T00:00:00Z",
                                   "thumbnails": {"medium": {"url": "http://t/" + vid}}},
            "statistics": {"viewCount": views}, "contentDetails": {"duration": dur}}


def test_search_keyword_calls_medium_and_long(monkeypatch):
    seen = []

    def fake(path, **kw):
        seen.append((path, kw))
        if path == "search":
            return {"items": [{"id": {"videoId": "a"}}, {"id": {"videoId": "b"}}]}
        return {"items": [_video("a", dur="PT12M"), _video("b", dur="PT3M")]}

    monkeypatch.setattr(radar, "yt_get", fake)
    cfg, _ = lr.load_targets()
    entry = cfg["keywords"][0]
    out = lr.search_keyword(entry, cfg["options"])
    windows = [kw["videoDuration"] for p, kw in seen if p == "search"]
    assert windows == ["medium", "long"]
    assert all(kw["regionCode"] == entry["region"] and kw["relevanceLanguage"] == entry["lang"]
               for p, kw in seen if p == "search")
    assert all(kw["publishedAfter"].endswith("Z") for p, kw in seen if p == "search")
    assert [i["video_id"] for i in out] == ["a"]          # 3분(180초)은 버린다
    assert out[0]["bucket"] == "8~13분" and out[0]["region"] == entry["region"]


def test_search_keyword_no_results(monkeypatch):
    monkeypatch.setattr(radar, "yt_get", lambda path, **kw: {"items": []})
    cfg, _ = lr.load_targets()
    assert lr.search_keyword(cfg["keywords"][0], cfg["options"]) == []


def test_normalize_filters(monkeypatch):
    opts = dict(lr.DEFAULTS)
    entry = {"keyword": "k", "region": "KR", "lang": "ko"}
    assert lr.normalize(_video("x", dur="PT7M58S"), entry, opts) is None      # 478초
    ok = lr.normalize(_video("x", dur="PT8M"), entry, opts)
    assert ok and ok["duration"] == 480 and ok["viral_score"] == 0.0
    assert lr.normalize(_video("x", dur="PT30M1S"), entry, opts) is None
    assert lr.normalize(_video("x", dur="PT9M", views="999"), entry, opts) is None   # 최소 조회 미달


def test_channel_handle():
    assert lr.channel_handle("https://www.youtube.com/@dwnews") == "@dwnews"
    assert lr.channel_handle("@TheEconomist") == "@TheEconomist"
    assert lr.channel_handle("cnbc") == "@cnbc"
    assert lr.channel_handle("https://www.youtube.com/channel/UC123") == ""


def test_latest_channel_videos(monkeypatch):
    def fake(path, **kw):
        if path == "channels":
            return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]}
        if path == "playlistItems":
            return {"items": [{"contentDetails": {"videoId": "a"}}]}
        return {"items": [_video("a", dur="PT22M")]}

    monkeypatch.setattr(radar, "yt_get", fake)
    out = lr.latest_channel_videos({"url": "@dwnews", "label": "DW"}, dict(lr.DEFAULTS))
    assert [i["video_id"] for i in out] == ["a"] and out[0]["source"] == "channel"


def test_score_uses_subscribers(monkeypatch):
    monkeypatch.setattr(lr, "_channel_subs", lambda ids, cache_path=None: {"c1": 100000})
    items = [{"video_id": "v", "channel_id": "c1", "views": 250000, "subscribers": 0, "viral_score": 0.0}]
    out = lr.score(items)
    assert out[0]["subscribers"] == 100000 and out[0]["viral_score"] == 2.5


# ---------------------------------------------------------------- 6 DB
def test_db_roundtrip(tmp_path):
    dbp = tmp_path / "lf.db"
    lr.init_db(dbp)
    rec = {"video_id": "v1", "keyword": "k", "region": "KR", "lang": "ko", "title": "t", "views": 100,
           "subscribers": 10, "viral_score": 1.0, "duration": 900, "published_at": "2026-12-01",
           "url": "u", "channel_id": "c1"}
    assert lr.upsert_video(rec, dbp) is True
    assert lr.upsert_video({**rec, "views": 400, "viral_score": 9.0}, dbp) is False
    lr.upsert_video({**rec, "video_id": "v2", "views": 50, "viral_score": 0.5}, dbp)
    rows = lr.top_videos(limit=10, path=dbp)
    assert [r["video_id"] for r in rows] == ["v1", "v2"]        # viral_score 내림차순
    assert rows[0]["views"] == 400                              # 갱신됨
    assert rows[0]["first_seen"] and rows[0]["keywords_json"] == '["k"]'
    assert lr.stats(dbp)["videos"] == 2 and lr.stats(dbp)["by_lang"] == {"ko": 2}
    lr.log_run({"at": "2026-12-18 06:00:00", "status": "ok", "keywords": 1, "channels": 0, "found": 2,
                "fresh": 2, "units": 202, "seconds": 4, "note": ""}, dbp)
    assert lr.stats(dbp)["runs"] == 1
    assert lr.top_videos(limit=10, lang="ja", path=dbp) == []
    assert lr.top_videos(limit=10, keyword="k", path=dbp)[0]["video_id"] == "v1"


# ---------------------------------------------------------------- 7 리포트
def test_title_stats():
    rows = [_row(title="40조 달러의 청구서, 왜 아직 안 터지나?"),
            _row(title="Japan's Money Is Collapsing"),
            _row(title="독일 경제 2027년 전망", lang="ko")]
    st = lr.title_stats(rows)
    assert st["total"] == 3 and st["digit"] == 2 and st["question"] == 1
    assert st["crisis"] == 1 and st["why"] == 1
    assert lr.title_stats([])["total"] == 0


def test_render_report_sections():
    rows = [_row("v1", views=2581919, score=6.2),
            _row("v2", views=1901370, score=4.1, lang="en", region="GB", keyword="japan yen crisis",
                 title="What's wrong with Germany?"),
            _row("v3", views=518359, score=1.2, lang="ja", region="JP", keyword="円安 解説", dur=1500)]
    md = lr.render_report(rows, top_n=3, now="2026-12-18 06:00")
    for s in ("# 🌏 해외경제 롱폼 레이더", "## 1. 상위 롱폼", "## 2. 키워드별 성적", "## 3. 언어권별 상위 5",
              "## 4. 제목 문법 실측", "## 5. 다음 단계", "2,581,919", "https://youtu.be/v1",
              "한국어(ko)", "영어(en)", "일본어(ja)", "GB/japan yen crisis"):
        assert s in md, s
    header = [ln for ln in md.splitlines() if ln.startswith("| # |")][0]
    assert header.count("|") == 9                      # 8열
    rows_in_table = [ln for ln in md.splitlines() if ln.startswith("| 1 |")]
    assert rows_in_table and "미국 부채" in rows_in_table[0]


def test_render_report_empty_is_safe():
    md = lr.render_report([], top_n=5)
    assert "아직 수집된 롱폼이 없습니다" in md and "## 1." not in md
    md2 = lr.render_report([{}], top_n=5)
    assert "## 1. 상위 롱폼" in md2 and "| 1 |" in md2


def test_write_report_json(tmp_path):
    out, jp = tmp_path / "r.md", tmp_path / "r.json"
    res = lr.write_report("# hi", out=out, json_path=jp, rows=[_row("v1")])
    assert out.read_text(encoding="utf-8") == "# hi" and res["error"] is None
    payload = json.loads(jp.read_text(encoding="utf-8"))
    assert payload["count"] == 1 and payload["videos"][0]["video_id"] == "v1"


# ---------------------------------------------------------------- 8 main (네트워크·DB 가짜)
@pytest.fixture
def iso(tmp_path, monkeypatch):
    monkeypatch.setattr(lr, "DB", tmp_path / "lf.db")
    monkeypatch.setattr(lr, "OUT", tmp_path / "out" / "longform_latest.md")
    monkeypatch.setattr(lr, "JSON_OUT", tmp_path / "data" / "latest.json")
    monkeypatch.setattr(lr, "LOG", tmp_path / "output" / "radar.log")
    monkeypatch.setattr(lr, "DAILY", tmp_path / "daily.json")
    monkeypatch.setattr(lr, "CH_CACHE", tmp_path / "ch.json")
    monkeypatch.setattr(radar_batch, "QUOTA", tmp_path / "quota.json")
    monkeypatch.setattr(radar_batch, "SAFE_LIMIT", 9000)
    return tmp_path


def _fake_api(calls):
    def fake(path, **kw):
        calls.append((path, kw))
        if path == "search":
            return {"items": [{"id": {"videoId": "a"}}, {"id": {"videoId": "b"}}]}
        if path == "channels":
            return {"items": [{"id": "ca", "statistics": {"subscriberCount": "100000"}},
                              {"id": "cb", "statistics": {"subscriberCount": "50000"}}]}
        return {"items": [_video("a", dur="PT12M", views="300000"), _video("b", dur="PT3M", views="9000")]}
    return fake


def test_main_dry_run_no_network(monkeypatch, iso, capsys):
    def boom(path, **kw):
        raise AssertionError("dry-run 에서 네트워크 호출 금지")

    monkeypatch.setattr(radar, "yt_get", boom)
    assert lr.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "키워드 18개" in out and "예상" in out
    assert lr.main(["--list"]) == 0
    assert not (iso / "lf.db").exists()


def test_main_collect_end_to_end(monkeypatch, iso):
    calls = []
    monkeypatch.setattr(radar, "yt_get", _fake_api(calls))
    rc = lr.main(["--only", "미국 부채 이자", "--force", "--no-channels"])
    assert rc == 0
    searches = [kw for p, kw in calls if p == "search"]
    assert [kw["videoDuration"] for kw in searches] == ["medium", "long"]
    rows = lr.top_videos(limit=10, path=iso / "lf.db")
    assert [r["video_id"] for r in rows] == ["a"]                     # 3분은 저장 안 함
    assert rows[0]["keyword"] == "미국 부채 이자" and rows[0]["viral_score"] == 3.0
    assert lr.stats(iso / "lf.db")["runs"] == 1
    md = (iso / "out" / "longform_latest.md").read_text(encoding="utf-8")
    assert "## 1. 상위 롱폼" in md and "미국 부채 이자" in md
    quota = json.loads((iso / "quota.json").read_text(encoding="utf-8"))
    assert quota["calls"]["search"] == 2 and quota["units"] == 202     # search 200 + videos 1 + channels 1
    # 두 번째 실행은 20시간 가드로 건너뛴다(호출 0)
    before = len(calls)
    assert lr.main(["--only", "미국 부채 이자", "--no-channels"]) == 0
    assert len(calls) == before


def test_main_collect_with_channels(monkeypatch, iso):
    def fake(path, **kw):
        if path == "search":
            return {"items": []}
        if path == "channels" and kw.get("forHandle"):
            return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UUx"}}}]}
        if path == "channels":
            return {"items": [{"id": "ca", "statistics": {"subscriberCount": "100000"}}]}
        if path == "playlistItems":
            return {"items": [{"contentDetails": {"videoId": "a"}}]}
        return {"items": [_video("a", dur="PT21M", views="200000")]}

    monkeypatch.setattr(radar, "yt_get", fake)
    assert lr.main(["--only", "円安 解説", "--force", "--max-keywords", "1"]) == 0
    rows = lr.top_videos(limit=10, path=iso / "lf.db")
    assert rows and rows[0]["source"] == "channel" and rows[0]["bucket"] == "20~30분"


def test_main_interval_guard(monkeypatch, iso):
    (iso / "daily.json").write_text(json.dumps({"last_run": lr.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}),
                                    encoding="utf-8")

    def boom(path, **kw):
        raise AssertionError("간격 가드에서 호출 금지")

    monkeypatch.setattr(radar, "yt_get", boom)
    assert lr.main([]) == 0


def test_main_quota_guard(monkeypatch, iso):
    (iso / "quota.json").write_text(json.dumps({"date": lr.datetime.now().strftime("%Y-%m-%d"),
                                                "units": 8990, "calls": {}}), encoding="utf-8")

    def boom(path, **kw):
        raise AssertionError("쿼터 가드에서 호출 금지")

    monkeypatch.setattr(radar, "yt_get", boom)
    assert lr.main(["--force"]) == 0


def test_main_paging_guard_mid_run(monkeypatch, iso):
    """실행 중 오늘 units 가 안전선에 닿으면 남은 키워드를 건너뛴다."""
    calls = []

    def fake(path, **kw):
        calls.append((path, kw))
        if path == "search":
            return {"items": [{"id": {"videoId": "a"}}]}
        if path == "channels":
            return {"items": [{"id": "ca", "statistics": {"subscriberCount": "100000"}}]}
        return {"items": [_video("a", dur="PT12M")]}

    monkeypatch.setattr(radar, "yt_get", fake)
    monkeypatch.setattr(radar_batch, "SAFE_LIMIT", 400)
    assert lr.main(["--force", "--no-channels", "--max-keywords", "5"]) == 0
    assert len([1 for p, _ in calls if p == "search"]) <= 4      # 400 units 넘기 전에 중단


def test_main_report_only(monkeypatch, iso):
    lr.init_db(iso / "lf.db")
    lr.upsert_video({"video_id": "v1", "keyword": "k", "region": "KR", "lang": "ko", "title": "t",
                     "views": 100000, "subscribers": 10000, "viral_score": 10.0, "duration": 900,
                     "published_at": "2026-12-01", "url": "u"}, iso / "lf.db")

    def boom(path, **kw):
        raise AssertionError("--report 는 네트워크 0회")

    monkeypatch.setattr(radar, "yt_get", boom)
    assert lr.main(["--report"]) == 0
    assert "## 1. 상위 롱폼" in (iso / "out" / "longform_latest.md").read_text(encoding="utf-8")


def test_main_no_keywords(tmp_path, monkeypatch, iso):
    bad = tmp_path / "t.json"
    bad.write_text(json.dumps({"longform": {"keywords": [], "channels": []}}), encoding="utf-8")
    monkeypatch.setattr(lr, "TARGETS", bad)
    assert lr.main(["--dry-run"]) == 2


def test_describe_lines():
    cfg, _ = lr.load_targets()
    plan = lr.build_plan(cfg)
    lines = lr.describe(plan, "", {"units": 0}, {})
    assert "롱폼 레이더" in lines[0] and len([ln for ln in lines if ln.strip().startswith("키워드:")]) == 18


def test_selftest_all_pass():
    assert lr.selftest() == 0
