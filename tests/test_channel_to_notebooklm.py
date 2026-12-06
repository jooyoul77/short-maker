import importlib.util
import json
from pathlib import Path

_p = Path(__file__).resolve().parent.parent / "scripts" / "channel_to_notebooklm.py"
_s = importlib.util.spec_from_file_location("c2n", _p)
c2n = importlib.util.module_from_spec(_s)
_s.loader.exec_module(c2n)


def _lines(items):
    return "\n".join(json.dumps(i) for i in items)


ITEMS = [
    {"id": "a", "title": "A", "duration": 30, "view_count": 5},
    {"id": "b", "title": "B", "duration": 600, "view_count": 10},
    {"id": "c", "title": "C", "duration": 900, "view_count": 99},
    {"id": "b", "title": "B", "duration": 600, "view_count": 10},
]


def test_filter_shorts_and_dedupe():
    v = c2n.select_videos(c2n.parse_entries(_lines(ITEMS)), 30)
    assert [x["id"] for x in v] == ["b", "c"]


def test_include_shorts_and_views_sort_and_limit():
    e = c2n.parse_entries(_lines(ITEMS))
    assert [x["id"] for x in c2n.select_videos(e, 30, "views", True)] == ["c", "b", "a"]
    assert len(c2n.select_videos(e, 1)) == 1
    assert c2n.select_videos(e * 1, 999, include_shorts=True)  # limit 상한 처리


def test_vtt_and_normalize():
    vtt = "WEBVTT\n\n00:00.000 --> 00:01.000\n<c>안녕</c>\n안녕\n\n2\n00:01.000 --> 00:02.000\n반가워\n"
    assert c2n.vtt_to_text(vtt) == "안녕 반가워"
    assert c2n.normalize_source("https://www.youtube.com/@abc").endswith("/@abc/videos")
    assert c2n.normalize_source("https://www.youtube.com/playlist?list=X").endswith("list=X")
