"""#156 Cohere STT 교차검증 — torch·네트워크 불필요."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ai_gateway import cohere_stt  # noqa: E402


def test_available_missing_venv(tmp_path, monkeypatch):
    monkeypatch.delenv("COHERE_STT_PYTHON", raising=False)
    assert cohere_stt.available(tmp_path) == (False, ".venv-cohere 없음")


def test_verify_cut_number_fixed():
    r = cohere_stt.verify_cut("약 29만 7,000 원이 줄어듭니다", "약 이십구만 칠천 원이 줄어듭니다")
    assert r["match"] and r["numbers_ok"]


def test_verify_cut_real_misread():
    r = cohere_stt.verify_cut("약 29만 7,000 원이 줄어듭니다", "약 이십구만 칠천만 원이 줄어듭니다")
    assert not r["match"]
    assert r["missing_numbers"] == ["297000"]


def test_transcribe_bridge_error_is_quiet(tmp_path, monkeypatch):
    py = tmp_path / ".venv-cohere" / ("Scripts" if sys.platform == "win32" else "bin")
    py.mkdir(parents=True)
    (py / ("python.exe" if sys.platform == "win32" else "python")).write_text("")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "cohere_stt_batch.py").write_text("")
    monkeypatch.delenv("COHERE_STT_PYTHON", raising=False)

    def boom(*a, **k):
        raise OSError("no exec")
    monkeypatch.setattr(subprocess, "run", boom)
    res = cohere_stt.transcribe([("x", tmp_path / "a.wav")], root=tmp_path)
    assert res["ok"] is False and res["items"] == []


def test_cohere_wired_only_for_number_rescue():
    src = (ROOT / "ai_gateway/quality_gate.py").read_text(encoding="utf-8").lower()
    assert "cohere_stt" in src                      # 조건부 구제로 연결됨
    assert "number_misread" in src
    for f in ("studio/worker.py", "youtube_uploader.py", "stats_longform/finalize_auto_tax.py"):
        p = ROOT / f
        if p.is_file():
            assert "cohere" not in p.read_text(encoding="utf-8").lower(), f
