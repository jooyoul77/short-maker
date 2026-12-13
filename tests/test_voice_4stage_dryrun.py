"""작업 지시서 #184: 계획 → 정규화 → 숫자 검사 → 선검증 → 실패 컷 재합성까지 1회 통과 (모의 STT·TTS)."""
from __future__ import annotations

import json
import shutil

import pytest

from studio.pipeline import focus_short as fs
from studio.tools import script_pronounce_guard as guard
from studio.tools import voice_plan as vp
from studio.tools import voice_precheck as vc
from tests.voice_mocks import tone, words

SCRIPT = "오늘은 새 소식을 전해 드립니다. 모집. 금리는 4.00%입니다. 참석자는 18명입니다."
GOOD = ["오늘은 새 소식을 전해 드립니다.", "모집.", "금리는 4.00%입니다.", "참석자는 18명입니다."]
BAD = [GOOD[0], "무집.", *GOOD[2:]]


def speaker(said):
    def speak(text, out, order):
        said.append(text)
        tone(out, 0.5)
        return {"ok": True}
    return speak


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg 없음")
def test_dryrun_one_cut_resynth(tmp_path):
    plan = vp.build_plan(SCRIPT, llm=False)
    for c in plan["cuts"]:
        assert guard.guard_cut(c["display"], c["spoken"])["ok"]
    raw = tone(tmp_path / "voice_raw.wav", 6.0)
    rounds = iter([BAD, GOOD])
    stt = lambda p: words(*next(rounds))  # noqa: E731
    rep = vc.precheck_voice(raw, plan, transcribe=stt, work=tmp_path)
    assert rep["failed"] == [2]
    said = []
    rep = vc.splice_failed(raw, plan, rep["failed"], {}, tmp_path, speak=speaker(said), transcribe=stt, report=rep)
    assert rep["ok"] and rep["status"] == "pass" and len(said) == 1 and "모집" in said[0]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg 없음")
def test_make_voice_blocks_render_on_failure(tmp_path, monkeypatch):
    """끝까지 불합격이면 음량 정리 전에 RuntimeError. 합성은 처음 1회 + 실패 컷 2회뿐."""
    said = []
    monkeypatch.setattr(fs, "_speak_order", lambda t, o, order: speaker(said)(t, o, order))
    monkeypatch.setattr(vc, "_default_transcribe", lambda raw, prompt=None: words(*BAD))
    monkeypatch.setattr(vp, "default_llm", lambda p: None)
    with pytest.raises(RuntimeError, match="발음 선검증 실패"):
        fs.make_voice({"narration": SCRIPT, "voice_hook_impact": False}, tmp_path)
    assert len(said) == 3 and not (tmp_path / "narration.wav").exists()
    assert json.loads((tmp_path / "voice_precheck_report.json").read_text(encoding="utf-8"))["failed"] == [2]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg 없음")
def test_make_voice_passes_then_locks_on_reuse(tmp_path, monkeypatch):
    said, listened = [], []

    def stt(raw, prompt=None):
        listened.append(1)
        return words(*GOOD)

    monkeypatch.setattr(fs, "_speak_order", lambda t, o, order: speaker(said)(t, o, order))
    monkeypatch.setattr(vc, "_default_transcribe", stt)
    from ai_gateway import audio_mastering as am
    monkeypatch.setattr(am, "master_announcer_voice", lambda a, b: (shutil.copy(a, b), {"filter": "mock"})[1])
    monkeypatch.setattr(am, "measure_loudness", lambda p: {})
    order = {"narration": SCRIPT, "voice_hook_impact": False}
    first = fs.make_voice(order, tmp_path)
    again = fs.make_voice(order, tmp_path, reuse=True)
    assert first["precheck"]["status"] == "pass" and again["precheck"]["cached"] is True
    assert len(said) == len(listened) == 1 and order["narration"] == SCRIPT
    assert "18명" in first["tts_text"] and "열여덟 명" in first["spoken_text"] == said[0]
