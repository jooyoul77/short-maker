"""#300: 롱폼 --engine anchor_v2 — 불가하면 폴백 없이 RuntimeError(합성 0회)."""
import subprocess
import sys
from pathlib import Path

import pytest

from stats_longform import longform_render as lr

ROOT = Path(__file__).resolve().parent.parent


def test_help_lists_anchor_v2():
    out = subprocess.run([sys.executable, "-m", "stats_longform.longform_render", "--help"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT).stdout
    assert "anchor_v2" in out


def test_tts_batch_anchor_unavailable_raises(monkeypatch):
    from studio.tools import anchor_voice as av
    monkeypatch.setattr(av, "available", lambda *a, **k: False)
    with pytest.raises(RuntimeError, match="anchor_v2"):
        lr._tts_batch([], "anchor_v2")


def test_tts_batch_anchor_failure_raises(monkeypatch):
    from studio.tools import anchor_voice as av
    monkeypatch.setattr(av, "available", lambda *a, **k: True)
    monkeypatch.setattr(av, "batch", lambda *a, **k: {"engine": "none", "error": "boom"})
    with pytest.raises(RuntimeError, match="anchor_v2"):
        lr._tts_batch([], "anchor_v2")
