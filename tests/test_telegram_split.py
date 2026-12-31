import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import telegram_notify as tn


def test_split_text_keeps_every_char_and_respects_limit():
    text = "\n".join(f"줄 {i} " + "가" * 50 for i in range(400))      # 약 2만 자
    parts = tn.split_text(text, limit=3900)
    assert len(parts) >= 5 and all(0 < len(p) <= 3900 for p in parts)
    assert "".join(parts).replace("\n", "").replace(" ", "") == text.replace("\n", "").replace(" ", "")
    assert tn.split_text("짧은 글") == ["짧은 글"] and tn.split_text("") == [""]


def test_send_text_sends_all_parts_instead_of_cutting(monkeypatch):
    sent = []

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"ok": true}'

    def fake_open(req, timeout=0):
        sent.append(json.loads(req.data.decode())["text"])
        return R()
    monkeypatch.setattr(tn, "_creds", lambda p=None: ("t", "c"))
    monkeypatch.setattr(tn.urllib.request, "urlopen", fake_open)
    text = "가" * 9000
    assert tn.send_text(text) is True
    assert len(sent) == 3 and "".join(sent) == text                         # 예전엔 4000자에서 조용히 잘렸다
