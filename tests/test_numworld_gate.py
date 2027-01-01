"""numworld 게이트 순수 검사 + 템플릿 잠금 계약(브라우저·네트워크 불필요)."""
import json
from pathlib import Path

from tools import numworld_gate as g
from tools import numworld_v3 as nv

FACTS = {"december_2026": {"exports_eok_usd": 1413.0, "exports_yoy_pct": 103.3, "non_semiconductor_yoy_pct": 37},
         "annual_2026": {"exports_eok_usd": 11931, "semiconductor": {"eok_usd": 5342}}}


def _man(layouts, motions=None, kinds=("chart", "badge")):
    return {"cuts": [{"i": i, "layout": l, "motion": (motions or [f"m{i}" for i in range(len(layouts))])[i], "kinds": list(kinds),
                      "caption": "체감되시나요?" if i == len(layouts) - 1 else "x", "badge": "b"} for i, l in enumerate(layouts)]}


def test_same_layout_three_in_a_row_is_blocked():
    assert g.check_layouts(_man(["a", "a", "a", "b"]))
    assert not g.check_layouts(_man(["a", "a", "b", "a"]))


def test_adjacent_same_motion_blocked():
    assert g.check_layouts(_man(["a", "b"], motions=["fade", "fade"]))


def test_graphic_kinds_minimum_two():
    assert g.check_layouts(_man(["a", "b"], kinds=("badge",)))
    assert not g.check_layouts(_man(["a", "b"], kinds=("chart", "badge")))


def test_numbers_must_exist_in_facts():
    assert not g.check_numbers(["12월 수출은 1,413억 달러"], FACTS)
    assert g.check_numbers(["12월 수출은 9,999억 달러"], FACTS)
    assert not g.check_numbers(["반도체 44.8%"], FACTS)     # 계산값 허용


def test_cta_required_on_last_cut():
    assert not g.check_cta(_man(["a", "b"]))
    m = _man(["a", "b"]); m["cuts"][-1]["caption"] = "끝"; m["cuts"][-1]["badge"] = "끝"
    assert g.check_cta(m)


def test_explainer_needs_note_and_evidence_for_judgement():
    assert g.check_explainer({"html": "카드"}, FACTS)
    assert not g.check_explainer({"html": "속뜻 반도체 외 품목도 +37%"}, FACTS)
    assert g.check_explainer({"html": "속뜻 착시"}, {"x": 1})


def test_master_templates_locked_and_plan_has_no_triple_repeat():
    for name in nv.MASTER_SET:
        assert name in nv.TEMPLATES
    plan = nv.build_cut_plan({})
    assert len(plan) == 9 and plan[-1]["t"] == "blur_cta"
    names = [c["t"] for c in plan]
    assert all(not (names[i] == names[i + 1] == names[i + 2]) for i in range(len(names) - 2))


def test_speech_clip_needs_real_file_source_and_2_to_4_seconds(tmp_path):
    assert nv.speech_clip({}) is None                                  # 없으면 쓰지 않는다(합성 금지)
    f = tmp_path / "c.mp4"; f.write_bytes(b"x")
    assert nv.speech_clip({"clip": {"file": str(f), "source_url": "https://x", "seconds": 5}}) is None
    assert nv.speech_clip({"clip": {"file": str(f), "source_url": "", "seconds": 3}}) is None
    assert nv.speech_clip({"clip": {"file": str(f), "source_url": "https://x", "seconds": 3}})["layout"] == "speech_clip"
