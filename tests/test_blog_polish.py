"""개선안 C 마무리 윤문: 숫자·소제목·분량·금지어가 달라지면 원본 유지."""
import json

from blog_auto import polish

OLD = "## 가\n\n" + "서버 백업은 rsync 로 해요. 2012년부터 쓰였어요. " * 40 + "\n\n## 나\n\n" + "cron 으로 예약해요. " * 30
FACTS = "rsync cron 2012년 3개"


def _gen(body):
    return lambda prompt, config=None: {"text": json.dumps({"body_markdown": body})}


def test_accept_rules():
    assert polish.accept(OLD, OLD.replace("해요", "합니다"), FACTS, 1, 99999) is None
    assert "소제목" in polish.accept(OLD, OLD.replace("## 나", "## 다"), FACTS, 1, 99999)
    assert "숫자" in polish.accept(OLD, OLD + " 99대 서버", FACTS, 1, 99999)
    assert "분량" in polish.accept(OLD, "## 가\n\n짧다\n\n## 나\n\n짧다", FACTS)
    assert "금지어" in polish.accept(OLD, OLD + " 다양한 방법", FACTS, 1, 99999)


def test_polish_uses_new_body_when_accepted(monkeypatch):
    monkeypatch.setattr(polish, "accept", lambda *a, **k: None)
    d, why = polish.polish(_gen("## 가\n\n새 본문"), {"body_markdown": OLD, "title": "t"}, FACTS)
    assert why == "polished" and d["body_markdown"] == "## 가\n\n새 본문" and d["title"] == "t"


def test_polish_keeps_original_when_rejected_or_error():
    orig = {"body_markdown": OLD}
    d, why = polish.polish(_gen("## 가\n\n짧다"), orig, FACTS)
    assert d is orig and why.startswith("rejected:")
    d, why = polish.polish(lambda p, c=None: {"text": "not json"}, orig, FACTS)
    assert d is orig and why.startswith("polish_error:")


def test_claude_gen_uses_runner_and_handles_failure():
    class P:
        returncode, stdout, stderr = 0, '{"body_markdown":"x"}', ""
    r = polish.claude_gen("p", runner=lambda *a, **k: P())
    assert r["text"] == '{"body_markdown":"x"}'

    def boom(*a, **k):
        raise FileNotFoundError("claude")
    assert polish.claude_gen("p", runner=boom)["text"] == ""


def test_pick_gen_switch(monkeypatch):
    monkeypatch.delenv("BLOG_POLISH_GEN", raising=False)
    assert polish.pick_gen("base") == "base"
    monkeypatch.setenv("BLOG_POLISH_GEN", "claude")
    assert polish.pick_gen("base") is polish.claude_gen


def test_polish_retries_once_with_reason():
    calls = []

    def gen(p):
        calls.append(p)
        return {"text": json.dumps({"body_markdown": "## 가\n\n짧다\n\n## 나\n\n짧다" if len(calls) == 1 else OLD.replace("해요", "합니다")})}
    d, why = polish.polish(gen, {"body_markdown": OLD}, FACTS)
    assert len(calls) == 2 and "반려" in calls[1] and "분량" in calls[1]
