import array
import math
import sys
import wave
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.pipeline import loudness_peaks as lp


def _write(path, samples, width=2, ch=1, sr=16000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(width)
        w.setframerate(sr)
        if width == 2:
            w.writeframes(array.array("h", [int(s * 32767) for s in samples]).tobytes())
        else:
            w.writeframes(b"\x00" * width * len(samples))


def _sine(amp, sec, sr=16000):
    return [amp * math.sin(2 * math.pi * 440 * t / sr) for t in range(int(sec * sr))]


def test_read_wav_mono_ok_and_stereo(tmp_path):
    _write(tmp_path / "a.wav", _sine(0.5, 0.1))
    s, sr = lp.read_wav_mono(tmp_path / "a.wav")
    assert sr == 16000 and len(s) == 1600 and max(s) <= 1.0
    _write(tmp_path / "st.wav", [0.1] * 200, ch=2)
    s2, _ = lp.read_wav_mono(tmp_path / "st.wav")
    assert len(s2) == 100


def test_read_wav_mono_24bit_raises(tmp_path):
    _write(tmp_path / "b.wav", [0] * 100, width=3)
    with pytest.raises(ValueError, match="16-bit PCM WAV 만 지원"):
        lp.read_wav_mono(tmp_path / "b.wav")


def test_find_emphasis_spans_burst():
    sp = lp.find_emphasis_spans(_sine(0.1, 3.0) + _sine(0.8, 0.3), 16000)
    assert len(sp) == 1
    assert abs(sp[0]["start"] - 3.0) <= 0.05
    assert sp[0]["peak_db"] > sp[0]["mean_db"] - 1e-9


def test_find_emphasis_spans_silence_and_empty():
    assert lp.find_emphasis_spans([0.0] * 16000, 16000) == []
    assert lp.find_emphasis_spans([], 16000) == []


def test_find_emphasis_spans_max_spans():
    sig = []
    for _ in range(4):
        sig += _sine(0.1, 1.0) + _sine(0.8, 0.2)
    sp = lp.find_emphasis_spans(sig, 16000, max_spans=2)
    assert len(sp) == 2 and sp[0]["start"] < sp[1]["start"]


def test_spans_to_cut_index():
    spans = [{"start": 0.5, "end": 0.7}, {"start": 2.5, "end": 2.7}, {"start": 99.0, "end": 99.5}]
    assert lp.spans_to_cut_index(spans, [1.0, 1.0, 1.0]) == [0, 2, 2]
    assert lp.spans_to_cut_index([], [1.0]) == []
