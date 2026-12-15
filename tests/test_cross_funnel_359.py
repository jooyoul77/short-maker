"""#359 크로스 유입 — 네트워크 0."""
import json
import sqlite3

import pytest

from blog_auto import checks, publish_blogger as pb
from studio.tools import blog_seo_gate as g
from studio.tools import blogger_indexing as bi

V = [
    {"video_id": "2532AKxMbp4", "title": "일본 금리 31년 만에 최고… 엔화 816원 최저", "published": "2026-12-15T10:00:00"},
    {"video_id": "h34HCRjnm3E", "title": "청년미래적금 3차는 2027년 1분기", "published": "2026-12-14T10:00:00"},
    {"video_id": "u5CJMimPyAQ", "title": "셧다운은 막았지만 시한은 3월 19일", "published": "2026-12-13T10:00:00"},
]
CFG = g.load_cfg("__none__")


@pytest.fixture(autouse=True)
def _iso(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "CROSS_CFG_PATH", tmp_path / "nocfg.json")
    monkeypatch.setenv("TRENDS_DB", str(tmp_path / "no_t.db"))
    monkeypatch.setenv("RADAR_DB", str(tmp_path / "no_r.db"))
    monkeypatch.setenv("BLOGGER_INDEX_ROOT", str(tmp_path))


def test_load_cfg_defaults_and_bad_require(tmp_path):
    c = g.load_cfg(tmp_path / "none.json")
    assert c["blogger"]["enabled"] is True and c["naver"]["enabled"] is False
    assert c["question_title"]["require"] == "warn"
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"question_title": {"require": "nope"}}), encoding="utf-8")
    assert g.load_cfg(p)["question_title"]["require"] == "warn"
    assert json.loads(open(g.ROOT / "blog_auto/config/cross_links.json", encoding="utf-8").read())["naver"]["enabled"] is False


def test_pick_video():
    d = {"title": "엔화 816원 일본 금리 급등", "keyword": "엔화", "body_markdown": "첫 문단"}
    v = g.pick_video(d, V, CFG)
    assert v["video_id"] == "2532AKxMbp4" and v["match"] >= 2
    assert g.pick_video({"title": "가습기 필터", "keyword": "가습기", "body_markdown": "필터"}, V, CFG) is None
    v = g.pick_video({"title": "가습기 필터", "keyword": "셧다운", "body_markdown": "필터"}, V, CFG)
    assert v["video_id"] == "u5CJMimPyAQ"          # keyword 겹침 1 -> 겹치는 영상 중 최신
    off = {**CFG, "blogger": {**CFG["blogger"], "enabled": False}}
    assert g.pick_video({"title": "엔화 일본 금리", "keyword": "엔화"}, V, off) is None


def test_embed_html():
    with pytest.raises(ValueError):
        g.embed_html({"video_id": "short", "title": "x"})
    h = g.embed_html({"video_id": "2532AKxMbp4", "title": 'a"<b>'})
    assert "youtube.com/embed/2532AKxMbp4" in h and "&quot;&lt;b&gt;" in h and "<b>" not in h


def test_build_html_video_after_first_h2_and_cta_unchanged():
    d = {"title": "t", "body_markdown": "## 첫 소제목\n\n본문\n\n## 둘째\n\n본문2", "table_rows": [["지표", "값"], ["환율", "1"]]}
    video = {"video_id": "2532AKxMbp4", "title": "영상"}
    h0, h1 = pb.build_html(d, []), pb.build_html(d, [], video=video)
    assert h0.count("<iframe") == 0 and h1.count("<iframe") == 1
    assert h1.index("<h2>첫 소제목</h2>") < h1.index("<iframe") < h1.index("<h2>둘째</h2>")
    assert checks.cta_count(d["body_markdown"], "blogger_econ")["total"] == checks.cta_count(d["body_markdown"], "blogger_econ")["total"]
    nohead = {"title": "t", "body_markdown": "본문만", "table_rows": [["a", "b"], ["c", "d"]]}
    assert pb.build_html(nohead, [], video=video).index("</table>") < pb.build_html(nohead, [], video=video).index("<iframe")


def test_rss_parse_and_cache(tmp_path):
    xml = ('<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">'
           '<entry><yt:videoId>2532AKxMbp4</yt:videoId><title>A</title><published>2026-12-15T01:00:00+00:00</published></entry>'
           '<entry><yt:videoId>bad</yt:videoId><title>B</title><published>2026-12-16T01:00:00+00:00</published></entry></feed>')
    cp = tmp_path / "yt.json"
    calls = []
    f = lambda u: (calls.append(u), xml)[1]
    v = g.load_videos(cp, f)
    assert [x["video_id"] for x in v] == ["2532AKxMbp4"] and cp.exists()
    assert g.load_videos(cp, f) == v and len(calls) == 1          # 캐시 우선
    def boom(u):
        raise OSError("x")
    assert g.load_videos(tmp_path / "none.json", boom) == []


def test_naver_off_and_safe_mode():
    video = {"video_id": "2532AKxMbp4", "url": "https://www.youtube.com/watch?v=2532AKxMbp4"}
    assert g.naver_link_line(video, CFG) == ""
    on = {**CFG, "naver": {**CFG["naver"], "enabled": True}}
    assert g.naver_link_line(video, on, "normal").endswith("2532AKxMbp4")
    assert g.naver_link_line(video, on, "safe") == ""


def _state(tmp_path, items):
    p = tmp_path / "blog_auto" / "state"
    p.mkdir(parents=True, exist_ok=True)
    (p / "blogger_indexed.json").write_text(json.dumps({"schema": "blogger_indexed_v1", "items": items}), encoding="utf-8")


def test_best_match(tmp_path):
    assert bi.recent_posts() == []
    posts = [{"url": "https://b/1", "title": "엔화 환율 정리", "published": "2026-12-15"},
             {"url": "https://b/2", "title": "오늘 기준 차트 정리", "published": "2026-12-14"}]
    assert bi.best_match("엔화 816원", posts)["url"] == "https://b/1"
    assert bi.best_match("기준 차트 오늘 정리 세상", posts) is None            # 불용어만
    assert bi.best_match("엔화 816원", posts, min_overlap=2) is None
    _state(tmp_path, posts)
    assert [p["url"] for p in bi.recent_posts()] == ["https://b/1", "https://b/2"]


def test_build_meta_cases(tmp_path, monkeypatch):
    from stats_longform.shorts_issue_json import build_meta
    o = {"title": "일본 금리 31년 만에 최고", "hook": ["a", "b"], "facts": [{"text": "x", "source": "CME", "as_of": "2026-12-09"}]}
    assert "블로그 정리글" not in build_meta(o)                                  # 상태 파일 없음
    _state(tmp_path, [{"url": "https://x.blogspot.com/a.html", "title": "일본 금리 정리", "published": "2026-12-15"}])
    m = build_meta(o)
    assert m.count("블로그 정리글: https://x.blogspot.com/a.html") == 1
    assert m.index(g.__name__ and "블로그 정리글") > m.index("투자 권유가 아닌")
    off = tmp_path / "off.json"
    off.write_text(json.dumps({"youtube_desc": {"enabled": False}}), encoding="utf-8")
    monkeypatch.setattr(g, "CROSS_CFG_PATH", off)
    assert "블로그 정리글" not in build_meta(o)


BODY_Q = "## 왜 지금 나왔나?\n\n" + "본문이에요. " * 5 + "\n\n## 배경\n\n" + "배경이에요. " * 5
BODY_P = "## 배경\n\n" + "본문이에요. " * 5 + "\n\n## 전망\n\n" + "전망이에요. " * 5
TQ = "가습기 필터 언제 갈까요? 3개월인지 6개월인지"
TP = "가습기 필터 교체 시기 정리 글입니다 짧게 쓰지 않고 길게"


def _q(title, body, slot="blogger_0800", cfg=None):
    r = g.check_article({"title": title, "body_markdown": body}, slot, fb={"banned_phrases": [], "check_params": {}}, cross_cfg=cfg)
    return r, {v["code"] for v in r["warn"]}, {v["code"] for v in r["block"]}


def test_q_rules(monkeypatch):
    monkeypatch.setattr(g, "keyword_pool", lambda limit=200: ["가습기"])
    _, w, _ = _q(TQ, BODY_Q)
    assert not {"SEO-Q01", "SEO-Q02", "SEO-Q03", "SEO-Q04"} & w
    _, w, _ = _q(TP, BODY_P)
    assert {"SEO-Q01", "SEO-Q02"} <= w and "SEO-Q04" not in w
    _, w, _ = _q("짧은 제목", BODY_Q)
    assert "SEO-Q04" in w
    _, w, _ = _q("가" * 61 + "?", BODY_Q)
    assert "SEO-Q04" in w
    monkeypatch.setattr(g, "keyword_pool", lambda limit=200: ["전혀무관"])
    assert "SEO-Q03" in _q(TQ, BODY_Q)[1]
    monkeypatch.setattr(g, "keyword_pool", lambda limit=200: [])
    r, w, _ = _q(TQ, BODY_Q)
    assert "SEO-Q03" in w and any("keyword_db_missing" in v["msg"] for v in r["warn"])
    blk = {**CFG, "question_title": {**CFG["question_title"], "require": "block"}}
    _, w, b = _q(TP, BODY_P, cfg=blk)
    assert "SEO-Q01" in b and "SEO-Q01" not in w
    _, w, b = _q(TP, BODY_P, slot="magazine_sat")
    assert not any(c.startswith("SEO-Q") for c in w | b)


def test_faq_headings_do_not_count_as_question_subheads(monkeypatch):
    monkeypatch.setattr(g, "keyword_pool", lambda limit=200: [])
    body = BODY_P + "\n\n## 자주 묻는 질문\n\n### Q. 지금 사도 되나요?\n\n답"
    assert "SEO-Q02" in _q(TQ, body)[1]


def test_keyword_pool(tmp_path, monkeypatch):
    assert g.keyword_pool() == []
    assert not (tmp_path / "no_t.db").exists()                  # 읽기 전용: DB 를 만들지 않는다
    t = sqlite3.connect(tmp_path / "t.db")
    t.executescript("CREATE TABLE keyword_stats(keyword TEXT, geo TEXT, gap REAL);"
                    "CREATE TABLE trends(keyword TEXT, fetched_at TEXT);"
                    "INSERT INTO keyword_stats VALUES('엔화','KR',5),('금리','KR',9);"
                    f"INSERT INTO trends VALUES('셧다운','{__import__('datetime').datetime.now():%Y-%m-%d %H:%M:%S}');"
                    "INSERT INTO trends VALUES('옛날','2020-01-01 00:00:00');")
    t.commit(); t.close()
    r = sqlite3.connect(tmp_path / "r.db")
    r.executescript("CREATE TABLE searches(id INTEGER PRIMARY KEY, keyword TEXT);INSERT INTO searches(keyword) VALUES('가습기');")
    r.commit(); r.close()
    monkeypatch.setenv("TRENDS_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("RADAR_DB", str(tmp_path / "r.db"))
    assert g.keyword_pool() == ["금리", "엔화", "셧다운", "가습기"]
