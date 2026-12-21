"""#267 경제 채널 기본 성우 잠금 — 네트워크·GPU 없이."""
import math
import shutil
import struct
import wave

import pytest

from ai_gateway import audio_mastering as am
from ai_gateway import econ_voice as ev

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg 없음")
SR = 48000


def _wav(path, lead_ms=0, tone_ms=100, tail_ms=0, hz=440, amp=12000):
    n = lambda ms: int(SR * ms / 1000)  # noqa: E731
    fr = [0] * n(lead_ms) + [int(amp * math.sin(2 * math.pi * hz * i / SR)) for i in range(n(tone_ms))] + [0] * n(tail_ms)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(struct.pack(f"<{len(fr)}h", *fr))


def test_constants():
    assert (ev.ENGINE, ev.VOICE, ev.RATE, ev.PITCH, ev.SPEED) == ("gemini_kore", "ko-KR-SunHiNeural", "+15%", "+3Hz", 1.0)


def test_params():
    d = ev.params()
    assert (d["engine"], d["voice"], d["rate"], d["pitch"], d["speed"], d["master"]) == \
        ("gemini_kore", "ko-KR-SunHiNeural", "+15%", "+3Hz", 1.0, "anchor266")
    assert ev.params({"tts_engine": "anchor_v2"})["speed"] == 1.0
    assert ev.params({"tts_engine": "anchor_v2"})["engine"] == "anchor_v2"
    assert ev.params({"tts_engine": "qwen"})["speed"] == 1.17
    o = ev.params({"voice": "ko-KR-InJoonNeural", "rate": "+8%", "pitch": "+0Hz"})
    assert (o["voice"], o["rate"], o["pitch"]) == ("ko-KR-InJoonNeural", "+8%", "+0Hz")
    q = ev.params({"tts_engine": "qwen", "voice": "x"})      # edge_sunhi 가 아니면 voice 무시
    assert q["voice"] == "ko-KR-SunHiNeural"


def test_trim_and_lead(tmp_path):
    p = tmp_path / "a.wav"
    _wav(p, lead_ms=20, tone_ms=100, tail_ms=300)
    assert ev.trim_pcm(p)["lead_ms"] == 0
    with wave.open(str(p)) as w:
        assert w.getnframes() / SR == pytest.approx(0.180, abs=0.01)
    if shutil.which("ffmpeg"):
        assert ev.lead_silence(p) == 0.0
        q = tmp_path / "b.wav"
        _wav(q, lead_ms=20, tone_ms=200)
        assert ev.lead_silence(q) == pytest.approx(0.02, abs=0.005)


@needs_ffmpeg
def test_speak_offline(tmp_path, monkeypatch):
    def fake(text, out_mp3, **kw):
        _wav(out_mp3, lead_ms=30, tone_ms=500, tail_ms=200)     # 확장자만 mp3, 내용은 wav — ffmpeg 가 알아서 읽는다
    monkeypatch.setattr(ev, "synth_mp3", fake)
    r = ev.speak("x", tmp_path / "o.wav", master=True)
    assert r["lead_silence"] in (0.0, 0.001)
    assert -15.5 <= r["lufs"] <= -12.5
    assert 0.4 <= r["seconds"] <= 0.7


@needs_ffmpeg
def test_master_econ_anchor(tmp_path):
    src = tmp_path / "s.wav"
    _wav(src, tone_ms=3000, hz=300, amp=9000)
    r = am.master_econ_anchor_voice(src, tmp_path / "m.wav")
    for part in am.ECON_ANCHOR_FILTER.split(","):
        assert part in r["filter"]
    assert -15.0 <= r["lufs"] <= -13.0 and r["true_peak"] <= -1.2
    before = src.read_bytes()
    am.master_econ_anchor_voice(src)                 # 제자리: 임시 파일 후 교체
    assert src.read_bytes() != before and not list(tmp_path.glob("*.tmp.wav"))
