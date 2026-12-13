"""#293 6호기 일본 금리 롱폼 에피소드 — 네트워크·GPU 0회."""
from __future__ import annotations

import re

from stats_longform import episodes_auto_jp_rates as ep
from stats_longform.script_builder import check_numbers

KINDS = {"table", "bars", "donut", "gauge", "line", "kpis", "split"}


def _scene_kind(sc):
    return sc["chart"]["kind"] if sc.get("chart") else sc["type"]


def test_build_five_chapters_and_length():
    s = ep.build()
    assert len(s["chapters"]) == 5
    assert 4700 <= s["total_chars"] <= 5600


def test_narration_rules():
    allowed = ep.allowed_numbers()
    for c in ep.build()["chapters"]:
        t = c["narration"]
        assert check_numbers(t, allowed) == [], c["id"]
        assert not [b for b in ep.EXTRA_BANNED if b in t], c["id"]
        assert not re.findall(r"[A-Za-z]{2,}", t), c["id"]
        sents = [x for x in re.split(r"(?<=[.!?])\s*|\n", t) if x.strip()]
        da = [x for x in sents if re.search(r"[^니]다[.]?$", x.strip())]
        assert len(da) / len(sents) <= 0.30, c["id"]


def test_scenes_and_required_charts():
    s = ep.build()
    kinds = []
    for c in s["chapters"]:
        assert len(c["scenes"]) >= 4
        assert sum(sc["weight"] for sc in c["scenes"]) > 0
        for sc in c["scenes"]:
            assert _scene_kind(sc) in KINDS
            kinds.append(_scene_kind(sc))
    assert {"bars", "line", "donut", "table"} <= set(kinds)
    for a, b, c3 in zip(kinds, kinds[1:], kinds[2:]):
        assert not (a == b == c3)
    lines = [sc["chart"] for c in s["chapters"] for sc in c["scenes"] if sc.get("chart", {}).get("kind") == "line"]
    assert lines and lines[0]["points"][2]["y"] == 3.111
    donut = [sc["chart"] for c in s["chapters"] for sc in c["scenes"] if sc.get("chart", {}).get("kind") == "donut"][0]
    assert donut["value"] == 25.6
    for c in s["chapters"]:
        for sc in c["scenes"]:
            if sc.get("chart", {}).get("kind") == "table":
                assert len(sc["chart"]["cols"]) == 2
            if sc.get("chart", {}).get("kind") == "kpis":
                assert len(sc["chart"]["items"]) == 3


def test_no_consecutive_same_background():
    bgs = [sc["bg"] for c in ep.build()["chapters"] for sc in c["scenes"]]
    assert all(a != b for a, b in zip(bgs, bgs[1:]))


def test_bg_prompts_no_hands():
    for k, p in ep.BG_PROMPTS.items():
        low = p.lower().replace("no hands", "")
        assert not re.search(r"\b(hand|hands|finger|palm|wrist)\b", low), k
    assert len(ep.BG_PROMPTS) == 10


def test_derived_and_excluded():
    assert len(ep.DERIVED) == 6
    joined = " ".join(ep.EXCLUDED)
    assert "200%" in joined and "700원" in joined


def test_thumb_spec():
    from stats_longform.thumb_auto_jp_rates import SPEC
    for k in ("big", "sub", "source"):
        assert SPEC[k].strip()
