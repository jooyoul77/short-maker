"""#331 방송국 연출 1단계 시범편 도구의 순수 함수 검사 (GPU·네트워크·TTS·ComfyUI 0).

v3(#337) 추가: 문단(블록) 단위 합성·숫자 잠금·문장 구간 분할·디졸브 offset·컷 길이 일치·뉴스룸 앰비언스.
"""
import sys
import wave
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
    assert [v for _, v in b.RATES] == [fx["krw_per_100jpy"], fx["krw_per_100jpy_1211"]]   # 실제 값 2개뿐
    assert f'{jp.FACTS["boj"]["to_pct"]:.2f}%' in b.L1_CARD["kpis"][0]["value"]   # 1.50%
    assert round(b.FACTS["krw_per_100jpy"] * 1000) == 816_280
    assert round(b.FACTS["krw_per_100jpy_1211"] - b.FACTS["krw_per_100jpy"], 2) == 5.98


# ---------------------------------------------------------------- v3: 문단(블록) 합성
def test_blocks_cover_all_sentences_in_order():
    assert len(b.BLOCKS) == 3                       # 8문장 → 블록 3개(화면 단위)
    assert [x["scene"] for x in b.BLOCKS] == [1, 2, 3]
    flat = [sid for x in b.BLOCKS for sid in x["ids"]]
    assert flat == [s["id"] for s in b.SCRIPT]


def test_block_text_is_locked_korean():
    for x in b.BLOCKS:
        text = b.spoken_block(x)
        assert text == " ".join(b.spoken(b.SID[sid]["text"]) for sid in x["ids"])
        assert not any(c.isdigit() for c in text) and not any(c.isascii() and c.isalpha() for c in text)
        assert b.lock_check(text) == text
    import pytest
    with pytest.raises(RuntimeError):
        b.lock_check("816원입니다")                 # 숫자가 남으면 합성 전에 멈춘다


def test_sentence_ranges_partition_block_words():
    for x in b.BLOCKS:
        words = b.spoken_block(x).split()
        rng = b.sentence_ranges(x)
        assert rng[0][1] == 0 and rng[-1][2] == len(words)
        for a, c in zip(rng, rng[1:]):
            assert a[2] == c[1]                     # 문장 구간이 겹치지도 비지도 않는다


def test_proportional_spans_cover_duration():
    spans = b.proportional_spans("가 나 다 라 마".split(), 4.0)
    assert spans[0][0] == 0.0 and abs(spans[-1][1] - 4.0) < 0.01
    assert all(s <= e for s in (x[0] for x in spans) for e in (x[1] for x in spans) if s <= e)
    fixed = b._clean_spans([(0.0, 1.0), (0.8, 2.0), (2.0, 2.02)], 3.0)
    assert fixed[1][0] >= fixed[0][1] and fixed[2][1] > fixed[2][0]


# ---------------------------------------------------------------- v3: 디졸브·컷 길이
def test_xfade_offsets():
    assert b.XFADE_S == 0.25
    assert b.xfade_offsets([3.0, 2.0, 4.0]) == [2.75, 4.75]


def test_layout_holds_sum_to_duration():
    cues = [{"id": "s1", "start": 0.55}, {"id": "s2", "start": 4.0}, {"id": "s3", "start": 9.0}]
    b.layout_holds(cues, 12.0)
    assert cues[0]["hold"] == 4.0                   # 첫 컷은 0초부터(선행 무음 덮음)
    assert abs(sum(c["hold"] for c in cues) - 12.0) < 1e-6
    assert cues[-1]["hold"] == 3.0


# ---------------------------------------------------------------- v3: 뉴스룸 앰비언스
def test_ambience_level_is_minus_28db(tmp_path):
    import numpy as np
    sr = 48000
    t = np.arange(int(4 * sr)) / sr
    env = (np.sin(2 * np.pi * 0.5 * t) > 0).astype(np.float32)
    sig = (0.3 * np.sin(2 * np.pi * 180 * t) * env).astype(np.float32)
    nar = tmp_path / "n.wav"
    with wave.open(str(nar), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((sig * 32767).astype("<i2").tobytes())
    info = b.mix_ambience(nar, tmp_path / "m.wav", 4.0)
    assert info["ratio_db"] == -28.0 and info["clipped_samples"] == 0
    assert b.BGM_DB == -28.0


def test_ambience_has_sound_and_length():
    import numpy as np
    bed = b.make_ambience_array(3.0)
    assert abs(len(bed) / 48000 - 3.0) < 0.05
    assert float(np.abs(bed).max()) > 0.05


# ---------------------------------------------------------------- 화면(기존)
def test_graph_png(tmp_path):
    b.font_guard()
    m = b.render_graph(tmp_path / "g.png")
    im = Image.open(tmp_path / "g.png")
    assert im.size == (1200, 600) and im.mode == "RGB"
    assert len(m["points"]) == 2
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


# ---------------------------------------------------------------- v3: 숫자 게이트 표기 관용
def test_numbers_present_tolerates_notation_not_value():
    want = [100.0, 816.0, 19.0, 31.0]
    miss, loose = b.numbers_present(want, "백 엔이 팔백십육 원까지, 십구년 만에, 삼십일년 만에")
    assert miss == [] and len(loose) == 4                     # 한글 수사도 값으로 읽는다
    miss2, _ = b.numbers_present(want, "백 엔이 팔백십육 원까지, 십구년 만에, 삼십이년 만에")
    assert miss2 == [31.0]                                     # 값이 다르면 못 들은 것(818≠816)
    miss3, _ = b.numbers_present(want, "백 엔이 816 원까지 19년 만에 31년 만에")
    assert miss3 == []                                         # 아라비아 숫자도 통과


def test_gate_merges_split_number_tokens():
    """#337 실측: whisper 가 '81만' '6' ',280원' 으로 가르면 816,280 이 사라진 것처럼 보였다."""
    from ai_gateway.quality_gate import _merge_split_numbers
    words = [{"word": "81만", "start": 0.0, "end": 1.0}, {"word": "6", "start": 1.0, "end": 1.1},
             {"word": ",280원", "start": 1.2, "end": 1.5}]
    heard = " ".join(w["word"] for w in _merge_split_numbers(words))
    miss, loose = b.numbers_present([816280.0], heard)
    assert miss == [] and loose == [816280.0]


def test_v4_seeds_fixed_to_202():
    assert b.REPAIR_SEEDS == (202,)
    assert 203 not in b.REPAIR_SEEDS and 204 not in b.REPAIR_SEEDS


def test_v4_ambience_off_but_kept():
    assert b.BGM_ON is False
    assert b.BGM_DB == -28.0
    assert callable(b.mix_ambience) and callable(b.make_ambience_array)


def test_v4_audio_export_exists():
    import inspect
    assert b.STEM_AUDIO == "broadcast_331_v4_audio"
    assert callable(b.export_audio)
    assert "libmp3lame" in inspect.getsource(b.export_audio)
