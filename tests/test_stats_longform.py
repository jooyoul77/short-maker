"""stats_longform 단위 시험 (네트워크·GPU·TTS 불필요)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stats_longform.episodes_01 import ALLOWED_NUMBERS, CHAPTERS, FACTS  # noqa: E402
from stats_longform.longform_render import build_ass, cue_lines, scene_plan, split_sentences  # noqa: E402
from stats_longform.script_builder import BANNED, check_numbers  # noqa: E402


def test_cue_lines_limit_and_no_trailing_period():
    for s in ["평균 자산 5억 9,400만 원에서 부채 9,700만 원을 빼면, 순자산 4억 9,700만 원이 남아요.",
              "가나다라마바사아자차카타파하가나다라마바사아자차카타파하"]:
        lines = cue_lines(s)
        assert lines and all(len(x) <= 16 for x in lines)
        assert not any(x.endswith((".", ",")) for x in lines)


def test_number_guard_blocks_invented_numbers():
    assert check_numbers("순자산은 4억 9,700만 원, 금융자산은 8.8퍼센트 늘었어요.", ALLOWED_NUMBERS) == []
    assert "1억2000만" in check_numbers("평균이 1억 2,000만 원이 됩니다.", ALLOWED_NUMBERS)
    assert any(b in "다음 파트에서 설명할게요" for b in BANNED)


def test_facts_are_the_published_numbers():
    assert (FACTS["net_asset_eok"], FACTS["gini"], FACTS["top10_share"]) == (4.97, 0.633, 47)
    assert round(FACTS["avg_asset_eok"] - FACTS["net_asset_eok"], 2) == 0.97      # 부채 9,700만 원


def test_scene_plan_covers_chapter_and_ass_cps(tmp_path):
    cues = [{"text": f"문장 번호 {i}번 입니다.", "start": 1 + i * 2.5, "end": 1 + i * 2.5 + 2.0} for i in range(40)]
    timing = {"duration": 105.0, "cues": cues}
    plan = scene_plan(CHAPTERS[1], timing)
    assert abs(sum(p["dur"] for p in plan) - 105.0) < 1e-6 and all(p["dur"] >= 3.4 for p in plan)
    info = build_ass(cues, tmp_path / "a.ass")
    assert info["max_line_chars"] <= 16 and info["max_cps"] <= 12


def test_split_sentences():
    assert split_sentences("첫째예요.\n둘째일까요? 셋째죠!") == ["첫째예요.", "둘째일까요?", "셋째죠!"]


def test_chart_clip_renders(tmp_path):
    from stats_longform.chart_animator import render_chart_clip
    r = render_chart_clip(CHAPTERS[3]["scenes"][1]["chart"], tmp_path / "d.mp4", anim_sec=0.4)
    assert Path(r["path"]).stat().st_size > 1000 and Path(r["last_frame_png"]).exists()
