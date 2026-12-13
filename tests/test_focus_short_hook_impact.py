"""#266 리빙픽 훅 임팩트(B4) — 네트워크·GPU 불필요."""
import math
import re
import shutil
import struct
import subprocess
import wave
from pathlib import Path

import pytest

from studio.pipeline import focus_short as fs


def test_split_hook():
    assert fs.split_hook("A? B. C.", None) == ("A?", "B. C.")
    assert fs.split_hook("A? B. C.", "A?") == ("A?", "B. C.")
    assert fs.split_hook("A? B. C.", "A? B.") == ("A? B.", "C.")
    assert fs.split_hook("한 문장뿐입니다.", None) is None
    assert fs.split_hook("가" * 46 + "? 본문입니다.", None) is None
    assert fs.split_hook("마침표 없는 훅 본문입니다", None) is None


def test_hook_params():
    assert fs.hook_params({}) == fs.HOOK_IMPACT
    assert fs.hook_params({"voice_hook_impact": False})["voice_hook_impact"] is False
    hp = fs.hook_params({"voice_hook_boost_db": "2.5", "voice_hook_gap_ms": "80"})
    assert hp["voice_hook_boost_db"] == 2.5 and hp["voice_hook_gap_ms"] == 80


def _wav(path: Path, lead_ms: int, tone_ms: int, tail_ms: int, rate: int = 48000):
    n = lambda ms: int(rate * ms / 1000)
    pcm = [0] * n(lead_ms) + [int(12000 * math.sin(2 * math.pi * 440 * i / rate)) for i in range(n(tone_ms))] + [0] * n(tail_ms)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))


def test_trim_pcm(tmp_path):
    p = tmp_path / "a.wav"
    _wav(p, 20, 100, 300)
    r = fs._trim_pcm(p)
    assert r["lead_silence"] == 0.0
    assert abs(r["seconds"] - 0.180) < 0.005
    with wave.open(str(p)) as w:
        assert abs(w.getnframes() / w.getframerate() - 0.180) < 0.005


def test_audio_chain_strings():
    on = ";".join(fs.audio_chain(2, -13.0, [1.0, 2.0], 10.0, pop_idx=4, pop_gain_db=-6.0,
                                 hook_boost={"db": 3.5, "sec": 1.1}))
    assert "volume=enable='lt(t,1.1)':volume=3.5dB" in on and "alimiter" in on
    assert "[4:a]" in on and "[p]" in on and "amix=inputs=4" in on
    assert "I=-14.5:TP=-2.0" in on and on.index("loudnorm") < on.index("alimiter")
    off = ";".join(fs.audio_chain(2, -13.0, [1.0, 2.0], 10.0))
    assert "alimiter" not in off and "[p]" not in off and "I=-14.0:TP=-1.5" in off


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg 없음")
def test_mux_measured(tmp_path):
    ff = lambda *a: subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *a], check=True, cwd=tmp_path)
    ff("-f", "lavfi", "-i", "color=c=black:s=270x480:r=30:d=3", "-pix_fmt", "yuv420p", "v.mp4")
    ff("-f", "lavfi", "-i", "sine=f=300:d=3:r=48000", "-ac", "1", "n.wav")
    ff("-f", "lavfi", "-i", "sine=f=800:d=0.2:r=48000", "-ac", "1", "pop.wav")
    (tmp_path / "s.ass").write_text("[Script Info]\nScriptType: v4.00+\nPlayResX: 270\nPlayResY: 480\n\n"
                                    "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, Alignment\n"
                                    "Style: D,Arial,20,&H00FFFFFF,2\n\n[Events]\nFormat: Layer, Start, End, Style, Text\n"
                                    "Dialogue: 0,0:00:00.00,0:00:02.00,D,hi\n", encoding="utf-8")

    def lufs(out, af):
        r = subprocess.run(["ffmpeg", "-i", str(out), "-af", af + ",loudnorm=I=-14:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True)
        return float(re.search(r'"input_i"\s*:\s*"(-?[\d.]+)"', r.stderr).group(1))

    base, boost = tmp_path / "base.mp4", tmp_path / "boost.mp4"
    fs.mux(tmp_path / "v.mp4", tmp_path / "n.wav", tmp_path / "n.wav", [], -13.0, tmp_path / "s.ass", base, 3.0)
    fs.mux(tmp_path / "v.mp4", tmp_path / "n.wav", tmp_path / "n.wav", [], -13.0, tmp_path / "s.ass", boost, 3.0,
           hook_boost={"db": 3.5, "sec": 1.1}, open_pop=tmp_path / "pop.wav", pop_gain_db=-6.0)
    head_b, head_x = lufs(base, "atrim=0:1.1"), lufs(boost, "atrim=0:1.1")
    whole = lufs(boost, "anull")
    print(f"훅 리프트 {head_x - head_b:+.2f}dB · 전체 {whole} LUFS")
    assert head_x - head_b >= 2.0
    ff("-i", "boost.mp4", "-t", "0.05", "-ac", "1", "head.wav")
    with wave.open(str(tmp_path / "head.wav")) as w:
        first = struct.unpack(f"<{w.getnframes()}h", w.readframes(w.getnframes()))
    lead = next((i for i, v in enumerate(first) if abs(v) > 600), len(first)) / 48000
    print(f"앞무음 {lead:.3f}s")
    assert lead < 0.01
