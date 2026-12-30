"""#158: 숫자 오탐(number_misread)만 Cohere 2b 로 구제. 스텁만 사용(torch·GPU·네트워크 불필요)."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_gateway import cohere_stt, quality_gate as qg  # noqa: E402

SCRIPT = "약 29만 7,000 원이 줄어듭니다"
WRONG = "약 이십구만 칠천만 원이 줄어듭니다"
RIGHT = "약 이십구만 칠천 원이 줄어듭니다"


def _stub_extract(monkeypatch, tmp_path):
    wav = tmp_path / "seg.wav"
    wav.write_bytes(b"RIFF")
    monkeypatch.setattr(qg, "_extract_cut_wav", lambda *a, **k: (wav, ""))


def _stub(monkeypatch, available=(True, ""), text=RIGHT, calls=None):
    monkeypatch.setattr(cohere_stt, "available", lambda root=None: available)

    def tr(items, model="2b", **k):
        if calls is not None:
            calls.append((list(items), model))

        def pick(i):
            return text(i) if callable(text) else (text.get(str(i), "") if isinstance(text, dict) else text)
        return {"ok": True, "model": model, "items": [{"id": i, "ok": True, "text": pick(i)} for i, _ in items]}
    monkeypatch.setattr(cohere_stt, "transcribe", tr)


def _forbid(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("cohere 호출되면 안 됨")
    monkeypatch.setattr(cohere_stt, "available", boom)
    monkeypatch.setattr(cohere_stt, "transcribe", boom)


def test_targets_only_pure_number_misread():
    c2 = {"cut": 2, "reasons": [{"type": "number_misread"}]}
    targets, skipped = qg.cohere_rescue_targets([
        {"cut": 1, "reasons": [{"type": "number_misread"}, {"type": "timing"}]}, c2,
        {"cut": 3, "reasons": [{"type": "mispronounced"}]}])
    assert targets == [c2] and targets[0] is c2
    assert skipped == [{"cut": 1, "why": "다른 사유 동반: timing"}]


def test_not_called_when_pass(monkeypatch):
    _forbid(monkeypatch)
    r = qg.audio_stt_audit("x", SCRIPT, transcribe=lambda v: RIGHT)
    assert r["ok"] is True and "cohere_rescue" not in r


def test_not_called_for_other_errors(monkeypatch):
    _forbid(monkeypatch)
    r = qg.audio_stt_audit("x", SCRIPT, transcribe=lambda v: "전혀 다른 말")
    assert r["ok"] is False
    cr = r["cohere_rescue"]
    assert cr["called"] is False and cr["skipped"]


def test_venv_missing_keeps_fail(monkeypatch, tmp_path):
    _stub(monkeypatch, available=(False, ".venv-cohere 없음"))
    r = qg.audio_stt_audit("x", SCRIPT, transcribe=lambda v: WRONG)
    assert r["ok"] is False and r["cohere_rescue"]["called"] is False
    assert r["cohere_rescue"]["reason"] == ".venv-cohere 없음"
    assert len(r["error_cuts"]) == 1


def test_rescued_passes_and_records(monkeypatch, tmp_path):
    _stub_extract(monkeypatch, tmp_path)
    _stub(monkeypatch, text=RIGHT)
    r = qg.audio_stt_audit("x", SCRIPT, transcribe=lambda v: WRONG)
    assert r["ok"] is True and r["number_miss_rate"] == 0
    assert r["missing_numbers"] == [] and r["error_cuts"] == []
    cr = r["cohere_rescue"]
    assert cr["rescued_cuts"] == [1]
    row = cr["rescued"][0]
    assert row["numbers_ok"] and row["match"] and row["ratio"] >= 0.9


def test_2b_disagree_keeps_fail(monkeypatch, tmp_path):
    _stub_extract(monkeypatch, tmp_path)
    _stub(monkeypatch, text=WRONG)
    r = qg.audio_stt_audit("x", SCRIPT, transcribe=lambda v: WRONG)
    assert r["ok"] is False
    assert r["cohere_rescue"]["rescued_cuts"] == [] and len(r["cohere_rescue"]["kept"]) == 1


def test_one_batch_call_for_many_cuts(monkeypatch, tmp_path):
    _stub_extract(monkeypatch, tmp_path)
    calls = []
    _stub(monkeypatch, text={"1": "약 이십구만 칠천 원이 줄어듭니다", "2": "다음 해엔 백팔십만 원입니다"}, calls=calls)
    script = "약 29만 7,000 원이 줄어듭니다. 다음 해엔 180만 원입니다."
    r = qg.audio_stt_audit("x", script, transcribe=lambda v: "약 이십구만 칠천만 원이 줄어듭니다. 다음 해엔 백만 원입니다.")
    assert len(calls) == 1 and len(calls[0][0]) == 2
    assert r["cohere_rescue"]["rescued_cuts"] == [1, 2]
    assert r["ok"] is True and r["number_miss_rate"] == 0


def test_switch_off(monkeypatch):
    _forbid(monkeypatch)
    r = qg.audio_stt_audit("x", SCRIPT, transcribe=lambda v: WRONG, cohere_rescue=False)
    assert r["ok"] is False and "cohere_rescue" not in r
    monkeypatch.setenv("SHORTS_COHERE_RESCUE", "0")
    r = qg.audio_stt_audit("x", SCRIPT, transcribe=lambda v: WRONG)
    assert r["ok"] is False and "cohere_rescue" not in r


def test_run_upload_gate_surfaces_rescue(monkeypatch, tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg 없음")
    p = tmp_path / "t.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:d=3:r=10",
                    "-pix_fmt", "yuv420p", str(p)], check=True)
    # run_upload_gate 에 나중에 붙은 검사(오디오 결함·떨림·음성)는 실제 mp4 를 연다 — 이 테스트의 대상이 아니므로 막는다
    monkeypatch.setattr(qg, "audio_defect_gate", lambda *a, **k: {"ok": True})
    monkeypatch.setattr("ai_gateway.jitter_check.check_jitter", lambda *a, **k: ([], {}))
    monkeypatch.setattr("ai_gateway.voice_guard.voice_gate", lambda *a, **k: {"ok": True})
    _stub_extract(monkeypatch, tmp_path)
    _stub(monkeypatch, text=RIGHT)
    g = qg.run_upload_gate(p, SCRIPT, None, lambda v: WRONG, out_dir=tmp_path / "f", subtitles=None,
                           cohere_rescue=True, use_sidecar=False)
    assert g["ok"] is True and g["cohere_2b_rescued"] == [1]
