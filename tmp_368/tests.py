import re
from pathlib import Path
P = Path("tests/test_fusion_news_layout.py")
s = P.read_text(encoding="utf-8")
s = s.replace("import json\nfrom pathlib", "import hashlib\nimport json\nfrom pathlib", 1)
a = s.index("def test_15_stat_row"); b = s.index("def test_17_graph_area_fill")
new1516 = '''def test_15_c2_article_block(v2):
    c2 = _c2(v2); ids = {e["id"]: e for e in c2["elements"]}
    a = ids["article"]
    assert a["kind"] == "article_card" and a["masthead"] == "이데일리"
    assert a["meta"] == "원·엔 재정환율 · 12·07" and len(a["headline"]) == 2
    assert a["paras"][0][1] == "100엔당 816.28원" and a["focus"] == {"para": 0, "part": 1}
    assert a["zoom"][1] > 1.2 and a["hl"]
    assert "stat_row" not in ids and "callout_value" not in ids and "ctx_note" not in ids


def test_16_c2_real_chart(v2):
    c2 = _c2(v2); g = {e["id"]: e for e in c2["elements"]}["graph_card"]
    assert g["kind"] == "real_chart" and g["axes"] is False
    assert [p["value"] for p in g["series"]] == [816.28, 822.26]
    assert {p["kind"] for p in g["pins"]} == {"low", "high"} and len(g["pins"]) == 2
    assert g["source"].startswith("출처:") and "ECOS" not in g["source"]
    mids = {m["id"] for m in c2["motion"]}
    assert {"graph_draw", "pin_pop", "article_in", "article_zoom", "hl_swipe"} <= mids


'''
s = s[:a] + new1516 + s[b:]
s = s.rstrip("\n") + '''


# ---- #368: 뉴스 화면 구성 풀세트 ----
def test_25_split_compare(v2):
    c3 = v2["cuts"][2]; ids = {e["id"]: e for e in c3["elements"]}
    assert ids["table"]["kind"] == "split_compare"
    assert (ids["row1"]["side"], ids["row2"]["side"]) == ("left", "right")
    assert ids["row1"]["value"] == "816.28원" and ids["row2"]["value"] == "822.26원"
    assert "vs_divider" in ids and "split_in" in {m["id"] for m in c3["motion"]}
    assert sum(1 for e in c3["elements"] if e["id"].startswith("row")) == 2


def test_26_timeline(v2):
    c4 = v2["cuts"][-1]; ch = {e["id"]: e for e in c4["elements"]}["chain"]
    assert ch["kind"] == "timeline" and len(ch["nodes"]) == 3
    assert any("?" in n["label"] for n in ch["nodes"])
    assert all(n["chip"] in facts.allowed_displays(v2["facts"]) for n in ch["nodes"])
    assert ch["axis"]["y"] == 466 and {m["id"] for m in c4["motion"]} >= {"node_light", "qmark_pop"}


NEW_BLOCKS = ("RealChartPanel", "ArticleHighlight", "SplitCompare", "TimelinePanel")


def test_27_components_exist():
    for n in NEW_BLOCKS:
        assert (COMP / f"{n}.tsx").exists(), n
    f = _src(ROOT / "studio/fusion/remotion/src/FusionVideo.tsx")
    for n in NEW_BLOCKS:
        assert n in f, n


def test_28_no_jitter_in_new_blocks():
    for n in NEW_BLOCKS:
        s = _src(COMP / f"{n}.tsx")
        for bad in ("Math.sin", "% 2", "period_frames", "sweep", "scanline", "flash", "flare", "shake"):
            assert bad not in s, (n, bad)
        assert "sk" in s, n           # 스킨 토큰 연동


def test_29_jingle_asset():
    p = ROOT / "assets/sfx/jingles/breaking_2s.mp3"
    assert p.exists() and p.stat().st_size == 36196
    assert hashlib.sha256(p.read_bytes()).hexdigest() == "b3cf199700224bb6faa774d5d2be32ad968f51f3b94d7da9618649e048283b35"
'''
P.write_text(s, encoding="utf-8")
