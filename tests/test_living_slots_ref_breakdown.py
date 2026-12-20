import pytest

from sm.analyzers import ref_breakdown as rb
from studio.pipeline import living_slots as ls

BASE = {"hook_text": "빨래 아직도 이래요?", "narration": "빨래 아직도 이래요? 이 제품 하나면 끝나요. 설명란 확인하세요."}


def test_no_slots_unchanged():
    assert ls.apply_slots(BASE) is BASE


def test_why_inserted_after_hook():
    o = ls.apply_slots({**BASE, "why_need": "장마철엔 안 마르죠."})
    assert o["narration"].split(". ")[0].startswith("빨래 아직도") and "장마철엔 안 마르죠." in o["narration"]
    assert o["narration"].index("장마철") < o["narration"].index("이 제품")
    assert o["slot_labels"][0]["slot"] == "why_need"


def test_use_scene_before_cta_with_still_and_caption():
    o = ls.apply_slots({**BASE, "use_scene": {"kind": "세탁", "text": "세탁망에 넣어 돌려요", "caption": "세탁기에 쏙", "still": "washer in laundry room"}})
    assert o["narration"].endswith("설명란 확인하세요.")
    assert o["narration"].index("세탁망") < o["narration"].index("설명란")
    assert o["stills"][-1]["id"] == "use_세탁"
    assert o["slot_labels"][0]["caption"] == "세탁기에 쏙"


def test_idempotent_and_original_untouched():
    src = {**BASE, "why_need": "장마철엔 안 마르죠."}
    o = ls.apply_slots(src)
    assert ls.apply_slots(o) is o and "_slots_applied" not in src and src["narration"] == BASE["narration"]


@pytest.mark.parametrize("slot", [
    {"use_scene": {"text": "ok", "caption": "x", "kind": "요리"}},
    {"use_scene": {"text": "ok", "kind": "사용"}},
    {"use_scene": {"text": "ok", "caption": "x", "still": "hands holding it"}},
    {"why_need": "가" * 41},
    {"why_need": "링크 확인을 통해 알아보세요"},
])
def test_invalid_slots_raise(slot):
    with pytest.raises(ValueError):
        ls.apply_slots({**BASE, **slot})


VTT = """WEBVTT

00:00:00.000 --> 00:00:02.500
빨래 아직도 이래요?

00:00:02.500 --> 00:00:06.000
장마철엔 왜 이렇게 안 마를까요

00:00:06.000 --> 00:00:12.000
세탁기에 넣어 돌리면 끝

00:00:12.000 --> 00:00:15.000
설명란 확인하세요
"""


def test_parse_vtt_and_breakdown():
    lines = rb.parse_vtt(VTT)
    assert len(lines) == 4 and lines[1]["start"] == 2.5
    r = rb.breakdown(15.0, [2.5, 6.0, 12.0], lines)
    assert r["order_pattern"] == ["hook", "why_need", "use_scene", "cta"]
    assert r["has_why_need"] and r["has_use_scene"] and r["has_cta"]
    assert r["cuts"] == 4 and r["why_need_at"] == 2.5 and "세탁" in r["suggest"]["use_scene"]


def test_breakdown_without_transcript_flags_missing():
    r = rb.breakdown(20.0, [2.0, 10.0], [])
    assert not r["has_why_need"] and not r["has_use_scene"] and r["order_pattern"][0] == "hook"


def test_video_id():
    assert rb.video_id("https://www.youtube.com/shorts/abcDEF12345") == "abcDEF12345"
    assert rb.video_id("https://youtu.be/abcDEF12345?x=1") == "abcDEF12345"
    assert rb.video_id("nonsense") is None


def test_analyze_url_bad_input_warns():
    w: list[str] = []
    assert rb.analyze_url("nonsense", w) is None and w
