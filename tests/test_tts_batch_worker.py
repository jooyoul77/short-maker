"""작업 지시서 #189: 배치 워커 해시 사이드카 — torch·qwen_tts 없이."""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path

from tools import qwen3_tts_batch_worker as w


def test_import_does_not_load_torch():
    import subprocess
    code = "import sys, tools.qwen3_tts_batch_worker as _; sys.exit('torch' in sys.modules or 'qwen_tts' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], cwd=w.ROOT).returncode == 0


def test_should_synth(tmp_path):
    out = tmp_path / "a.wav"
    assert w.should_synth(out, "x")
    out.write_bytes(b"0" * 2000)
    assert w.should_synth(out, "x")
    w.sidecar(out).write_text("x", encoding="utf-8")
    assert w.sidecar(out).name == "a.wav.hash"
    assert not w.should_synth(out, "x") and w.should_synth(out, "y") and w.should_synth(out, "x", force=True)


def test_main_resynths_only_changed(tmp_path, monkeypatch, capsys):
    made = []

    class Model:
        @classmethod
        def from_pretrained(cls, *a, **k):
            return cls()

        def generate_custom_voice(self, **kw):
            made.append(kw["text"])
            return [[0.0] * 24000], 24000

    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(bfloat16=None))
    monkeypatch.setitem(sys.modules, "qwen_tts", types.SimpleNamespace(Qwen3TTSModel=Model))
    monkeypatch.setitem(sys.modules, "soundfile",
                        types.SimpleNamespace(write=lambda p, x, sr: Path(p).write_bytes(b"0" * 2000)))
    jobs = tmp_path / "jobs.json"

    def run(second):
        items = [{"text": "하나", "out": str(tmp_path / "a.wav")}, {"text": second, "out": str(tmp_path / "b.wav")}]
        jobs.write_text(json.dumps({"items": items}), encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["w", "--jobs", str(jobs)])
        assert w.main() == 0
        return json.loads(capsys.readouterr().out.split("RESULT ")[1])

    assert run("둘")["synth"] == 2
    made.clear()
    res = run("셋")
    assert made == ["셋"] and res["synth"] == 1 and res["skipped"] == 1 and res["done"] == 2
