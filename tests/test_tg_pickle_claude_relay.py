import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import tg_pickle_claude_relay as r  # noqa: E402


def _cap():
    got = []
    return got, (lambda text, thread_id=None: got.append((text, thread_id)) or True)


def test_enqueue_format_and_mask(monkeypatch):
    monkeypatch.setenv("TG_TOPIC_PICKLE_CLAUDE", "77")
    got, s = _cap()
    body = "# route: claude\n\n핵심1 password=abc123xyz\n핵심2\n핵심3"
    assert r.relay_enqueue("작업명", body, sender=s)
    text, tid = got[0]
    assert tid == 77 and text.startswith("🥒 [피클 → 클로] 작업명")
    assert "abc123xyz" not in text and "핵심3" in text and "route" not in text


def test_done_ok_and_fail(monkeypatch):
    monkeypatch.setenv("TG_TOPIC_PICKLE_CLAUDE", "5")
    got, s = _cap()
    r.relay_done("빌드", 0, 12.7, "a\nb\nc\nd\ne", sender=s)
    r.relay_done("빌드", 2, 3, "", sender=s)
    assert "✅ rc=0, 12s" in got[0][0] and "\ne" in got[0][0]
    assert "❌ rc=2, 3s" in got[1][0]


def test_no_topic_or_error_is_silent(monkeypatch):
    monkeypatch.delenv("TG_TOPIC_PICKLE_CLAUDE", raising=False)
    monkeypatch.setattr(r.tn, "_read_env", lambda: {})
    assert r.relay_enqueue("x", "y", sender=lambda *a, **k: True) is False
    monkeypatch.setenv("TG_TOPIC_PICKLE_CLAUDE", "9")

    def boom(*a, **k):
        raise RuntimeError

    assert r.relay_done("x", 0, 1, "o", sender=boom) is False


def test_long_text_split(monkeypatch):
    monkeypatch.setenv("TG_TOPIC_PICKLE_CLAUDE", "5")
    got, s = _cap()
    out = "\n".join(f"줄{i} " + "가" * 100 for i in range(100))
    assert r.relay_done("긴", 0, 1, out, sender=s)
    assert len(got) >= 2 and all(len(t) <= 3900 for t, _ in got)
    assert "줄99" in got[-1][0]
