import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import telegram_notify as tn  # noqa: E402


def test_no_creds_returns_false(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    f = tmp_path / "a.mp4"
    f.write_bytes(b"x")
    assert tn.send_video(f, env_path=tmp_path / "none.env") is False


def test_set_env_key_roundtrip(tmp_path):
    p = tmp_path / ".env"
    p.write_text("TELEGRAM_BOT_TOKEN=t\nA=1\n", encoding="utf-8")
    tn._set_env_key("TELEGRAM_CHAT_ID", "42", p)
    tn._set_env_key("TELEGRAM_CHAT_ID", "43", p)
    e = tn._read_env(p)
    assert e["TELEGRAM_CHAT_ID"] == "43" and e["A"] == "1"


def test_send_failure_nonblocking(tmp_path, monkeypatch):
    p = tmp_path / ".env"
    p.write_text("TELEGRAM_BOT_TOKEN=t\nTELEGRAM_CHAT_ID=1\n", encoding="utf-8")
    f = tmp_path / "a.mp4"
    f.write_bytes(b"x")
    monkeypatch.setattr(tn.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    assert tn.send_video(f, env_path=p) is False


def test_preview_copy_survives_notify_error(tmp_path, monkeypatch):
    import preview_copy as pc
    monkeypatch.setattr(pc, "PREVIEW_DIR", tmp_path / "prev")
    monkeypatch.setattr(tn, "send_video", lambda *a, **k: (_ for _ in ()).throw(RuntimeError()))
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    assert len(pc.copy_to_preview(f)) == 1


def test_duplicate_blocked_unless_force(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("TELEGRAM_BOT_TOKEN=t\nTELEGRAM_CHAT_ID=1\n", encoding="utf-8")
    sent = tmp_path / "sent.json"
    f = tmp_path / "a.mp4"
    f.write_bytes(b"same")
    calls = []

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"ok": true}'

    monkeypatch.setattr(tn.urllib.request, "urlopen", lambda *a, **k: calls.append(1) or R())
    assert tn.send_video(f, env_path=env, sent_path=sent) is True
    assert tn.send_video(f, env_path=env, sent_path=sent) is False
    assert len(calls) == 1
    assert tn.send_video(f, env_path=env, sent_path=sent, force=True) is True
    assert len(calls) == 2
