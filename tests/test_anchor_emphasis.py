"""#236 B안 강조 후처리 — 모델·GPU 없이 ffmpeg 합성 톤만."""
import shutil
import subprocess

import numpy as np
import pytest

from studio.tools import anchor_emphasis as ae
from studio.tools import anchor_voice as av
from studio.tools.anchor_power_lab import SR, read_wav, write_wav


@pytest.fixture
def tone(tmp_path):
    t = np.arange(int(0.5 * SR)) / SR
    x = np.concatenate([np.zeros(int(.3 * SR)), 0.3 * np.sin(2 * np.pi * 220 * t), np.zeros(int(.3 * SR))])
    return write_wav(tmp_path / "a.wav", x)


@pytest.fixture
def fixed(monkeypatch):
    monkeypatch.setattr(ae, "words_of", lambda *a, **k: {"words": [{"word": "점도표", "start": .3, "end": .8}]})
    monkeypatch.setattr(ae, "span_of", lambda w, ph: (.3, .8) if ph == "점도표" else None)


def test_apply(tone, fixed, tmp_path):
    r = ae.apply_cut(tone, tmp_path / "o.wav", "점도표")
    m = r["measure"]
    assert r["applied"] and abs(m["ratio"] - 1.10) <= .02
    assert abs(m["gain_db"] - 1.5) <= .5 and abs(m["semitones"]) <= .3
    a, b = read_wav(tone), read_wav(tmp_path / "o.wav")
    assert np.abs(a[int(.05 * SR):int(.25 * SR)] - b[int(.05 * SR):int(.25 * SR)]).max() <= 1e-3
    n = len(a[int(.85 * SR):])
    assert np.abs(a[int(.85 * SR):] - b[-n:]).max() <= 1e-3
    r2 = ae.apply_cut(tone, tmp_path / "o2.wav", "점도표")           # 멱등
    assert np.abs(read_wav(tmp_path / "o2.wav") - b).max() <= 1e-3


def test_no_change_paths(tone, fixed, tmp_path):
    raw = tone.read_bytes()
    for w in (None, "", "없는말"):
        d = tmp_path / f"x{w}.wav"
        r = ae.apply_cut(tone, d, w)
        assert not r["applied"] and d.read_bytes() == raw
    bad = tmp_path / "bad.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tone), "-ar", "16000", str(bad)], check=True)
    r = ae.apply_cut(bad, tmp_path / "bo.wav", "점도표")
    assert not r["applied"] and r["why"] == "형식 불일치" and (tmp_path / "bo.wav").read_bytes() == bad.read_bytes()


def test_items_idempotent(tone, fixed, tmp_path):
    out = tmp_path / "c.wav"
    shutil.copyfile(tone, out)
    it = [{"text": "점도표", "out": str(out), "emphasis_word": "점도표"}, {"text": "x", "out": "none.wav"}]
    r = ae.emphasize_items(it, log=lambda m: None)
    assert len(r) == 1 and r[0]["cut"] == 1
    n1 = len(read_wav(out))
    ae.emphasize_items(it, log=lambda m: None)
    assert len(read_wav(out)) == n1


def test_lock_values():
    v = ae.lock_values()
    assert v["time"] == 1.10 and v["gain_db"] == 1.5
    assert (v["pauses"]["base"], v["pauses"]["sentence"], v["pauses"]["topic"]) == (0.35, 0.6, 0.8)
    assert (v["stt_gate"]["jamo_cer_max"], v["stt_gate"]["number_omission_max"]) == (0.18, 0.0)


def test_locked_regression():
    lk = av.locked()
    assert lk is not None and set(lk) == {"ref_audio", "ref_text", "seed", "sampling"}


def test_set_emphasis():
    from stats_longform import shorts_02 as s2
    beats = [("셧다운 우려", ("a", "b", "c")), ("점도표 공개", ("a", "b", "c")), ("끝", ("a", "b", "c"))]
    assert s2.set_emphasis(None, beats) is None and s2.set_emphasis([], beats) is None
    assert s2.set_emphasis(["셧다운"], beats) == ["셧다운", None, None]
    assert s2.set_emphasis(["셧다운", "점도표", "끝", "넘침"], beats) == ["셧다운", "점도표", "끝"]
    assert s2.set_emphasis(["셧다운", "없음", None], beats) == ["셧다운", None, None]


def test_batch_fallback_skips(tmp_path, monkeypatch):
    monkeypatch.setenv("ANCHOR_V2_TTS", "0")
    f = tmp_path / "o.wav"
    f.write_bytes(b"abc")
    r = av.batch([{"text": "a", "out": str(f), "emphasis_word": "a"}], fallback=lambda it: "edge", log=lambda m: None)
    assert r["emphasis"] == "skipped:fallback" and f.read_bytes() == b"abc"


def test_check_issue_emphasis():
    from pathlib import Path
    from studio.direct_run import check_issue
    p = {"title": "t", "hook": ["a", "b"], "beats": [["문장 하나", ["c", "d", "e"]]] * 8,
         "facts": [{"text": "f", "source": "s", "as_of": "2026-12-12"}]}
    assert check_issue({**p, "emphasis": ["문장", None]}, Path("."))["emphasis"] == ["문장", None]
    assert "emphasis" not in check_issue(dict(p), Path("."))
    for bad in ("문장", ["a"] * 9):
        with pytest.raises(ValueError, match="emphasis"):
            check_issue({**p, "emphasis": bad}, Path("."))
