"""#296 edge_words — 가짜 async stream 주입, 네트워크 0회."""
import json

import pytest

from studio.pipeline import edge_words as ew

T = ew.TICKS_PER_MS


def fake_stream(chunks):
    def make(text, voice, rate, pitch, boundary):
        async def gen():
            for c in chunks:
                yield c
        return gen()
    return make


def wb(text, start_ms, end_ms):
    return {"type": "WordBoundary", "offset": start_ms * T, "duration": (end_ms - start_ms) * T, "text": text}


AUDIO = {"type": "audio", "data": b"ID3fake"}


def test_synth_writes_audio_and_words(tmp_path):
    out = tmp_path / "s1.mp3"
    r = ew.synth_with_words("백육십일 엔 올랐다", "ko-KR-SunHiNeural", "+15%", out, pitch="+3Hz",
                            synth=fake_stream([AUDIO, wb("백육십일", 120, 610), AUDIO, wb("엔", 620, 800), wb("올랐다", 810, 1400)]))
    assert out.read_bytes() == b"ID3fakeID3fake" and r["engine"] == "edge" and r["duration_ms"] == 1400
    doc = json.loads((tmp_path / "s1.words.json").read_text(encoding="utf-8"))
    assert doc["schema"] == "edge_words_v1" and doc["voice"] == "ko-KR-SunHiNeural" and doc["rate"] == "+15%" and doc["pitch"] == "+3Hz"
    assert doc["words"][0] == {"text": "백육십일", "start_ms": 120, "end_ms": 610} and len(doc["text_sha1"]) == 40


def test_tick_to_ms_conversion_and_sort(tmp_path):
    r = ew.synth_with_words("가 나", "v", "+0%", tmp_path / "a.mp3", synth=fake_stream([wb("나", 500, 900), wb("가", 100, 450)]))
    assert [w["text"] for w in r["words"]] == ["가", "나"] and r["words"][0]["start_ms"] == 100


def test_empty_boundaries_ok(tmp_path):
    r = ew.synth_with_words("가", "v", "+0%", tmp_path / "a.mp3", synth=fake_stream([AUDIO]))
    assert r["words"] == [] and r["duration_ms"] == 0 and (tmp_path / "a.mp3").exists()
    assert ew.load(tmp_path / "a.words.json") is None        # 경계가 없으면 쓸 수 없는 문서


def test_old_edge_tts_typeerror_falls_back_to_audio_only(tmp_path, monkeypatch):
    saved = {}

    class Fake:
        def __init__(self, text, voice, rate=None, pitch=None):
            pass

        async def save(self, p):
            saved["p"] = p
            open(p, "wb").write(b"x")

    import types
    import sys
    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=Fake))

    def old(*a, **k):
        raise TypeError("unexpected keyword boundary")
    r = ew.synth_with_words("가", "v", "+0%", tmp_path / "o.mp3", synth=old)
    assert r["words"] == [] and saved["p"].endswith("o.mp3")


def test_retime_lead_200ms():
    w = [{"text": "가", "start_ms": 300, "end_ms": 500}]
    assert ew.retime(w, lead_ms=200) == [{"text": "가", "start_ms": 100, "end_ms": 300}]


def test_retime_speed_117():
    w = [{"text": "가", "start_ms": 1170, "end_ms": 2340}]
    r = ew.retime(w, speed=1.17)[0]
    assert r["start_ms"] == pytest.approx(1000, abs=1) and r["end_ms"] == pytest.approx(2000, abs=1)


def test_retime_both_and_clamp():
    w = [{"text": "가", "start_ms": 100, "end_ms": 1370}]
    r = ew.retime(w, lead_ms=200, speed=1.17)[0]
    assert r["start_ms"] == 0 and r["end_ms"] == pytest.approx((1370 - 200) / 1.17, abs=1)


def test_estimate_lead():
    ws = [{"text": "가", "start_ms": 90, "end_ms": 300}]
    assert ew.estimate_lead_ms(ws) == 90 and ew.estimate_lead_ms(ws, 5000, 4900) == 100


# ---- 덩어리 ↔ 경계
DISPLAY = "금리는 161엔까지 올랐고 시장은 크게 놀랐어요"
CHUNKS = ["금리는 161엔까지", "올랐고 시장은", "크게 놀랐어요"]


def words_for(spoken, start=0.0, per=100):
    out, t = [], start
    for tok in spoken.split():
        out.append({"text": tok, "start_ms": t, "end_ms": t + per - 10})
        t += per
    return out


def test_chunk_spans_expected_times_with_number_expansion():
    from studio import phonetic_normalizer as pn
    m = pn.to_spoken_with_map(DISPLAY, mode="full")
    assert "백육십일 엔" in m["spoken"]              # 숫자 확장으로 단어 수가 늘어난다
    words = words_for(m["spoken"])
    sp = ew.chunk_spans(CHUNKS, DISPLAY, m["tokens"], words, m["spoken"])
    toks = m["spoken"].split()
    i_olla = toks.index("올랐고")
    i_keuge = toks.index("크게")
    assert sp[0][0] == 0.0 and sp[0][1] == pytest.approx(words[i_olla - 1]["end_ms"] / 1000)
    assert sp[1][0] == pytest.approx(words[i_olla]["start_ms"] / 1000)
    assert sp[2][0] == pytest.approx(words[i_keuge]["start_ms"] / 1000) and sp[2][1] == pytest.approx(words[-1]["end_ms"] / 1000)
    assert all(a < b for a, b in sp) and sp[0][1] <= sp[1][0] <= sp[1][1] <= sp[2][0]


def test_chunk_spans_fallback_when_text_mismatch():
    from studio import phonetic_normalizer as pn
    m = pn.to_spoken_with_map(DISPLAY, mode="full")
    assert ew.chunk_spans(CHUNKS, DISPLAY, m["tokens"], words_for("전혀 다른 문장"), m["spoken"]) is None
    assert ew.chunk_spans(CHUNKS, DISPLAY, m["tokens"], [], m["spoken"]) is None


def test_scene_spans_identity_when_synth_text_is_display(tmp_path):
    display = "금리가 올랐어요 시장이 놀랐어요"
    out = tmp_path / "scene.mp3"
    ew.synth_with_words(display, "v", "+0%", out, synth=fake_stream([wb("금리가", 0, 300), wb("올랐어요", 310, 700), wb("시장이", 900, 1200), wb("놀랐어요", 1210, 1600)]))
    sp = ew.scene_spans(tmp_path / "scene.words.json", display, ["금리가 올랐어요", "시장이 놀랐어요"], 10.0, 12.0)
    assert sp == [(10.0, 10.7), (10.9, 11.6)]


def test_scene_spans_none_when_sha_mismatch_or_missing(tmp_path):
    assert ew.scene_spans(tmp_path / "none.words.json", "가나", ["가나"], 0, 1) is None
    ew.synth_with_words("다른 글", "v", "+0%", tmp_path / "x.mp3", synth=fake_stream([wb("다른", 0, 100), wb("글", 100, 200)]))
    assert ew.scene_spans(tmp_path / "x.words.json", "전혀 다른 표기", ["전혀 다른 표기"], 0, 1) is None


def test_enabled_env(monkeypatch):
    monkeypatch.delenv("SHORTS_EDGE_WORDS", raising=False)
    assert not ew.enabled()
    monkeypatch.setenv("SHORTS_EDGE_WORDS", "1")
    assert ew.enabled()


def test_tts_capture_words_flag_default_false():
    import inspect
    from studio.pipeline import tts
    assert inspect.signature(tts.synth_with_retry).parameters["capture_words"].default is False
    assert inspect.signature(tts._synth).parameters["capture_words"].default is False
