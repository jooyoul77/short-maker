"""#228: 숫자 덩어리 자막·마무리 블록·앵커 표정 (네트워크·GPU·TTS 없음)."""
import re
import pytest

from stats_longform import shorts_02 as s2
from stats_longform import shorts_issue_json as sij
from studio.pipeline import anchor_loop as al


def _need_font():
    try:
        s2.font(78, "bold")
    except Exception:  # noqa: BLE001
        pytest.skip("폰트 없음")


def test_num_atoms():
    assert s2.num_atoms(["2조", "6,918억원을"]) == ["2조 6,918억원을"]
    assert s2.num_atoms(["2027년", "3월", "19일까지"]) == ["2027년 3월 19일까지"]
    assert s2.num_atoms(["82", "대", "14"]) == ["82 대 14"]
    assert s2.num_atoms(["어제", "코스피가", "5.36%", "빠졌습니다"]) == ["어제", "코스피가", "5.36%", "빠졌습니다"]
    assert s2.num_atoms(["상원은", "통과시켰습니다"]) == ["상원은", "통과시켰습니다"]


@pytest.mark.parametrize("text,keep", [
    ("외국인은 2조 6,918억원을 팔았습니다", "2조 6,918억원을"),
    ("예산은 2027년 3월 19일까지 이어집니다", "2027년 3월 19일까지"),
    ("달러 환율은 1,327.7원으로 올랐습니다", "1,327.7원으로"),
    ("어제 코스피가 5.36% 빠졌습니다", "5.36%"),
])
def test_sub_lines_keep_numbers(text, keep):
    _need_font()
    ls = s2.sub_lines(text)
    assert any(keep in x for x in ls), ls
    assert " ".join(ls) == text


def test_sub_lines_no_one_syllable_start():
    _need_font()
    assert not any(x.startswith("시가") for x in s2.sub_lines("한국 시간 오후 2시가 시한이었습니다"))


def _cues():
    return [{"text": "어제 코스피가 5.36% 빠졌습니다", "start": 0.0, "end": 3.0},
            {"text": "환율은 우리 지갑의 수입 가격표입니다 그래서 더 길게 씁니다", "start": 4.0, "end": 8.0}]


def test_chunk_close_block():
    _need_font()
    cues = _cues()
    assert len(s2.sub_lines(cues[-1]["text"])) >= 2
    subs = s2.chunk_subs(cues, 10.0, close_block=True)
    assert "\n" in subs[-1][0] and subs[-1][1] == 4.0 and subs[-1][2] >= 9.95
    assert all(subs[k][2] <= subs[k + 1][1] + 1e-9 for k in range(len(subs) - 1))
    plain = s2.chunk_subs(cues, 10.0, close_block=False)
    assert not any("\n" in x[0] for x in plain)


def test_srt_splits_block(tmp_path):
    from ai_gateway.quality_gate import parse_srt
    p = tmp_path / "a.srt"
    s2.srt([("한 줄", 0.0, 1.0), ("가나다\n라마바사", 1.0, 3.0)], p)
    items = parse_srt(p)
    assert len(items) == 3
    assert all("\n" not in str(i) for i in items)
    txt = p.read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:01,000\n한 줄" in txt


def test_anchor_plan():
    assert sij.anchor_plan({"anchor": "pip", "anchor_mood": "serious"}, 40)["loop"].endswith("anchor_real_desk_serious_loop_5s.mp4")
    assert sij.anchor_plan({"anchor": "pip", "anchor_mood": "default"}, 40)["loop"].endswith("anchor_real_desk_loop_5s.mp4")
    assert sij.anchor_plan({"anchor": "pip"}, 40)["loop"].endswith("anchor_real_desk_loop_5s.mp4")
    assert sij.anchor_plan({"anchor": "pip", "anchor_mood": "serious", "anchor_loop": "x.mp4"}, 40)["loop"] == "x.mp4"
    assert al.loop_for("serious")[0].name == "anchor_real_desk_serious_9x16.png"
    assert al.loop_for()[0] == al.DEFAULT_SRC


def test_check_issue_mood():
    import json
    from pathlib import Path
    from studio.direct_run import check_issue, ROOT
    f = sorted((ROOT / "queue" / "done").glob("direct_run_222_2_*v3b.json"))
    if not f:
        pytest.skip("기준 주문 없음")
    p = dict(json.loads(f[0].read_text(encoding="utf-8"))["payload"])
    p["anchor_mood"] = "serious"
    assert check_issue(p, ROOT / "work")["anchor_mood"] == "serious"
    p["anchor_mood"] = "happy"
    with pytest.raises(ValueError):
        check_issue(p, ROOT / "work")
