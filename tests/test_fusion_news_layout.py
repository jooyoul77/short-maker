"""#364 뉴스 레이아웃 계약. 네트워크·렌더·브라우저 0."""
import json
from pathlib import Path

import pytest

from studio.fusion import facts, storyboard

ROOT = Path(__file__).parents[1]
V1 = ROOT / "docs/specs/storyboard_351_fusion.json"
V2 = ROOT / "docs/specs/storyboard_364_fusion_news.json"
COMP = ROOT / "studio/fusion/remotion/src/components"

TEXT_IDS = {"tag", "headline_l1", "headline_l2", "callout_label", "callout_value", "ctx_note",
            "graph_card", "graph_note", "chart_note", "table", "delta_pill", "defense_line",
            "section_label"}
SAFE_EXCLUDE_IDS = {"chiron", "ticker", "rail", "char", "defense_line", "rise_line"}


def _j(p):
    return json.loads(p.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def v1():
    return _j(V1)


@pytest.fixture(scope="module")
def v2():
    return _j(V2)


def _els(v2):
    for c in v2["cuts"]:
        for e in c["elements"]:
            yield c, e


def _inter(a, b):
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(w, 0) * max(h, 0)


def test_01_structure(v2):
    assert storyboard.check(v2) == []


def test_02_blocks_identical(v1, v2):
    for k in ("format", "audio", "facts"):
        assert json.dumps(v1[k], sort_keys=True, ensure_ascii=False) == json.dumps(v2[k], sort_keys=True, ensure_ascii=False)


def test_03_cuts_and_transition(v2):
    assert [c["frames"] for c in v2["cuts"]] == [[0, 123], [123, 244], [244, 398], [398, 569]]
    tr = v2["format"]["transition"]
    assert tr["frames"] == 8 and tr["white_flash"] is False


def test_04_no_jitter_motion(v2):
    ids1 = [m["id"] for m in v2["cuts"][0]["motion"]]
    assert "paper_boil" not in ids1
    assert "qmark_pulse" not in json.dumps(v2, ensure_ascii=False)
    pop = [m for m in v2["cuts"][3]["motion"] if m["id"] == "qmark_pop"]
    assert pop and pop[0]["from"] == 446 and pop[0]["to"] == 458


def test_05_facts(v2):
    assert facts.scan(v2["cuts"], v2["facts"]) == []


def test_06_rail_and_chiron(v2):
    for i, c in enumerate(v2["cuts"]):
        ids = {e["id"]: e for e in c["elements"]}
        assert len(ids["rail"]["labels"]) == 4 and ids["rail"]["active"] == i
        assert "chiron" in ids


def test_07_panels(v2):
    for c in v2["cuts"]:
        ps = [e for e in c["elements"] if e.get("kind") == "news_panel"]
        assert len(ps) >= 2, c["id"]
        for p in ps:
            x, y, w, h = p["rect"]
            assert x >= 48 and x + w <= 1872 and y >= 72 and y + h <= 900, (c["id"], p["id"])


def test_08_safe_area(v2):
    for c, e in _els(v2):
        if "rect" not in e or e["id"] in SAFE_EXCLUDE_IDS or e.get("kind") == "news_panel":
            continue
        x, y, w, h = e["rect"]
        assert x >= 48 and x + w <= 1872 and y >= 72 and y + h <= 900, (c["id"], e["id"])


def test_09_texts_allowed(v2):
    allowed = facts.allowed_displays(v2["facts"])
    for c, e in _els(v2):
        t = e.get("text")
        if t:
            assert t in c["copy_all"] or t in allowed, (c["id"], e["id"], t)


def test_10_frame_no_jitter():
    s = (COMP / "Frame.tsx").read_text(encoding="utf-8")
    for bad in ("paper_boil", "jit", "period_frames"):
        assert bad not in s, bad


def test_11_diagram_pop():
    s = (COMP / "Diagram.tsx").read_text(encoding="utf-8")
    assert "qmark_pulse" not in s and "% 2" not in s
    assert "qmark_pop" in s and "Easing.out" in s


def test_12_news_components():
    for n in ("NewsPanel", "NewsTicker", "NewsChiron"):
        assert (COMP / f"{n}.tsx").exists(), n
    f = (COMP / "Frame.tsx").read_text(encoding="utf-8")
    for n in ("NewsPanel", "NewsTicker", "NewsChiron"):
        assert n in f and f"./{n}" in f, n


def test_13_no_overlap_with_char(v2):
    for c in v2["cuts"]:
        char = next((e["rect"] for e in c["elements"] if e["id"] == "char"), None)
        if not char:
            continue
        for e in c["elements"]:
            if e["id"] in TEXT_IDS and "rect" in e:
                assert _inter(char, e["rect"]) == 0, (c["id"], e["id"])
            if e["id"] == "chain":
                for n in e["nodes"]:
                    r = n["r"]
                    assert _inter(char, [n["x"] - r, n["y"] - r, 2 * r, 2 * r]) == 0, (c["id"], n["i"])


def test_14_props_no_override():
    s = (ROOT / "studio/fusion/props.py").read_text(encoding="utf-8")
    assert "650" not in s


def _c2(v2):
    return next(c for c in v2["cuts"] if c["id"] == "C2")


def test_15_stat_row(v2):
    rows = [e for e in _c2(v2)["elements"] if e["id"] == "stat_row"]
    assert len(rows) == 1 and rows[0]["kind"] == "news_stat_row"
    assert rows[0]["rect"] == [96, 672, 860, 140]
    assert len(rows[0]["items"]) == 3
    for it in rows[0]["items"]:
        assert it["label"] and it["value"]
        assert it["value"] in {"816.28원", "822.26원", "6원"}


def test_16_note_band(v2):
    n = next(e for e in _c2(v2)["elements"] if e["id"] == "ctx_note")
    assert n["bg"] == "#f3ead6" and n["color"] == "#0f1723"


def test_17_graph_area_fill():
    s = (COMP / "GraphLine.tsx").read_text(encoding="utf-8")
    assert "polygon" in s and "rgba(243,234,214,0.13)" in s
    assert "축 눈금" not in s and "tick" not in s.lower()


def test_18_render_concurrency():
    s = (ROOT / "studio/fusion/render.py").read_text(encoding="utf-8")
    assert 'default="50%"' in s and 'default="auto"' not in s


# ---- #367: 도입 수치 박스 확대 + theme 스킨 ----
SKIN_KEYS = ("bg,scrim_extra,top_gradient,panel_rgb,panel_stroke,panel_radius,panel_accent,panel_accent_w,"
             "panel_sub,panel_text,rail_on_bg,rail_on_border,rail_on_text,rail_past_bg,rail_past_text,"
             "rail_future_bg,rail_future_border,rail_future_text,rail_fill,chiron_band,chiron_badge_bg,"
             "ticker_bg,ticker_border,ticker_text,ticker_flag,ticker_flag_bg").split(",")


def _src(p):
    return p.read_text(encoding="utf-8")


def test_19_theme_field(v2):
    assert v2["theme"] == "info"
    assert {"info", "news_studio"} <= set(v2["style"]["skins"])


def test_20_skin_tokens(v2):
    sk = v2["style"]["skins"]
    assert set(sk["info"]) == set(sk["news_studio"])
    for k in SKIN_KEYS:
        assert k in sk["info"] and k in sk["news_studio"], k
    assert sk["news_studio"]["panel_radius"] == 4
    assert "#e0261c" in sk["news_studio"]["ticker_border"]
    assert sk["news_studio"]["rail_on_bg"] == "#f6cf55"
    assert sk["info"]["panel_radius"] == 18


def test_21_intro_keybox(v2):
    c1 = v2["cuts"][0]
    ids = {e["id"]: e for e in c1["elements"]}
    hl = ids["highlight"]
    assert hl["kind"] == "number_card" and hl["bg"] and hl["fg"] and hl["badge"] == "최저"
    assert ids["headline_l2"]["font"] >= 100 and ids["tag"]["font"] >= 48
    assert ids["rail"]["rect"][3] >= 56
    mids = {m["id"] for m in c1["motion"]}
    assert "keybox_in" in mids and "marker_swipe" not in mids


def test_22_skin_wired():
    for n in ("NewsPanel", "Rail", "NewsTicker", "Frame"):
        assert "sk" in _src(COMP / f"{n}.tsx"), n
    assert "rgba(15,23,35," not in _src(COMP / "NewsPanel.tsx")


def test_23_props_theme():
    s = _src(ROOT / "studio/fusion/props.py")
    assert '"theme"' in s and "--theme" in s and 'choices=["info", "news_studio"]' in s


def test_24_theme_fallback():
    assert 'props?.theme ?? "info"' in _src(ROOT / "studio/fusion/remotion/src/util.ts")
    assert "skin(props)" in _src(ROOT / "studio/fusion/remotion/src/FusionVideo.tsx")
