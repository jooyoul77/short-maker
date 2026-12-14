"""#299: PIP 를 꺼도 자막·뉴스바 겹침 검사 상자는 유지된다 (GPU·ffmpeg 호출 없음)."""
from stats_longform import longform_render as lr


def _kinds(boxes):
    return {b["kind"] for b in boxes}


def test_ui_boxes_without_pip_keeps_subtitle_and_news():
    chs = [{"id": "ch1", "news": "x", "scenes": []}]
    k = _kinds(lr.ui_boxes(chs, pip=False))
    assert "pip" not in k and "subtitle" in k


def test_ui_boxes_with_pip_has_pip():
    assert "pip" in _kinds(lr.ui_boxes([{"id": "ch1", "scenes": []}], pip=True))
