import json
import hashlib
from pathlib import Path

import pytest

from studio.fusion import preview_html as ph

SB = {"id": "t", "format": {"fps": 30}, "facts": {"items": [{"key": "k", "display": ["1원"]}]},
      "cuts": [{"id": "C1", "frames": [0, 10], "sec": 0.3, "type": "x", "background": "bg", "copy_all": ["a"]}]}


def _setup(tmp_path, ack_sha=None, stills=True):
    sb = tmp_path / "sb.json"
    sb.write_text(json.dumps(SB), encoding="utf-8")
    sha = hashlib.sha256(sb.read_bytes()).hexdigest()
    ack = tmp_path / "ack.json"
    ack.write_text(json.dumps({"sb_sha256": ack_sha or sha}), encoding="utf-8")
    st = tmp_path / "st"
    st.mkdir()
    if stills:
        for n in ph.FRAMES:
            (st / f"f{n}.png").write_bytes(b"\x89PNG")
    return sb, ack, st


def test_ok(tmp_path):
    sb, ack, st = _setup(tmp_path)
    out = tmp_path / "o.html"
    assert ph.main(["--sb", str(sb), "--ack", str(ack), "--stills", str(st), "--out", str(out)]) == 0
    t = out.read_text(encoding="utf-8")
    assert "data:image/png;base64" in t
    assert "이 시안으로 렌더" in t


def test_sha_mismatch(tmp_path):
    sb, ack, st = _setup(tmp_path, ack_sha="bad")
    assert ph.main(["--sb", str(sb), "--ack", str(ack), "--stills", str(st), "--out", str(tmp_path / "o.html")]) == 1


def test_missing_stills(tmp_path):
    sb, ack, st = _setup(tmp_path, stills=False)
    assert ph.main(["--sb", str(sb), "--ack", str(ack), "--stills", str(st), "--out", str(tmp_path / "o.html")]) == 1
