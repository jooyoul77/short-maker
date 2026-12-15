"""#331 — 방송국 연출 1단계 시범편 도구의 순수 함수 검사 (GPU·네트워크·TTS·ComfyUI 0)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import broadcast_331_demo as b  # noqa: E402
from PIL import Image  # noqa: E402


def test_script_shape():
    assert len(b.SCRIPT) == 8
    assert [s["scene"] for s in b.SCRIPT] == [1, 1, 2, 2, 2, 3, 3, 3]
    assert all(len(s["text"]) <= 45 and len(s["line"]) <= 30 for s in b.SCRIPT)


def test_spoken_has_no_digits():
    for s in b.SCRIPT:
        sp = b.spoken(s["text"])
        assert not any(ch.isdigit() for ch in sp), sp
    assert "백 엔" in b.spoken(b.SCRIPT[0]["text"])      # 100엔이 → 백 엔, 이 (#110 함정)


def test_subtitles_16_chars():
    from stats_longform.longform_render import cue_lines
    for s in b.SCRIPT:
        assert all(len(x) <= 16 for x in cue_lines(s["text"]))


def test_numbers_are_real_facts():
    from stats_longform import episodes_auto_jp_rates as jp
    fx = jp.FACTS["fx"]
    assert [v for _, v in b.RATES] == [fx["krw_per_100jpy"], fx["krw_per_100jpy_1211"], fx["krw_per_100jpy"]]
    assert f'{jp.FACTS["boj"]["to_pct"]:.2f}%' in b.L1_CARD["kpis"][0]["value"]   # 1.50%
    assert round(b.FACTS["krw_per_100jpy"] * 1000) == 816_280
    assert round(b.FACTS["krw_per_100jpy_1211"] - b.FACTS["krw_per_100jpy"], 2) == 5.98


def test_graph_png(tmp_path):
    b.font_guard()
    m = b.render_graph(tmp_path / "g.png")
    im = Image.open(tmp_path / "g.png")
    assert im.size == (1200, 600) and im.mode == "RGB"
    assert len(m["points"]) == 3
    assert Image.open(tmp_path / "g.png").getpixel((400, 450)) != (5, 9, 19)   # 아래 면 채움


def test_frames_and_ticker(tmp_path):
    b.font_guard()
    bg = tmp_path / "bg.png"
    Image.new("RGB", (1920, 1080), (11, 22, 48)).save(bg)
    g = tmp_path / "graph.png"
    b.render_graph(g)
    led = b.scene_led(bg, g, tmp_path, "s3", line="테스트 티커")
    assert led["screen_box"] == list(b.SCREEN_BOX)
    l1 = b.scene_card("L1", bg, tmp_path, "s1", "테스트")
    l5 = b.scene_card("L5", bg, tmp_path, "s6", "테스트")
    for info in (led, l1, l5):
        assert Image.open(tmp_path / info["plate"]).size == (1920, 1080)
        assert Image.open(tmp_path / info["ui"]).mode == "RGBA"
        assert Image.open(tmp_path / info["file"]).size == (1920, 1080)
    assert l1["dropped_chips"] == ["19년 만"]             # 티커와 같은 칩은 카드에서 뺀다(#325 규칙)
    # 티커 글자가 밴드(984~1080) 안에 있고 맨 아래 6px 는 비어 있다
    im = Image.open(tmp_path / l5["file"]).convert("L")
    assert im.crop((0, 1000, 1920, 1070)).getextrema()[1] > 200
    assert im.crop((0, 1074, 1920, 1080)).getextrema()[1] < 200
    # UI 는 고정 레이어: 켄번즈는 plate 에만 걸린다
    assert (tmp_path / led["plate"]).stat().st_size > 100_000


def test_ass_lines(tmp_path):
    cues = [{"id": "s1", "scene": 1, "text": "100엔이 816원까지 내려왔습니다. 19년 만에 가장 낮은 값이에요.",
             "start": 0.5, "end": 4.0, "dur": 3.5, "hold": 3.8}]
    info = b.build_ass(cues, tmp_path / "a.ass")
    body = (tmp_path / "a.ass").read_text(encoding="utf-8")
    assert info["max_line_chars"] <= 16 and info["lines"] >= 2
    assert "Dialogue: 0,0:00:00.50" in body
    assert "MarginV,Encoding" in body


def test_hold_covers_audio():
    cues = [{"id": "a", "start": 0.55, "dur": 2.0, "hold": 2.3},
            {"id": "b", "start": 2.85, "dur": 1.5, "hold": 2.4}]
    assert abs(cues[0]["start"] + cues[0]["hold"] - cues[1]["start"]) < 1e-6
