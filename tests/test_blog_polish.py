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


def test_polish_retries_once_with_reason():
    calls = []

    def gen(p):
        calls.append(p)
        return {"text": json.dumps({"body_markdown": "## 가\n\n짧다\n\n## 나\n\n짧다" if len(calls) == 1 else OLD.replace("해요", "합니다")})}
    d, why = polish.polish(gen, {"body_markdown": OLD}, FACTS)
    assert len(calls) == 2 and "반려" in calls[1] and "분량" in calls[1]


def test_accept_rejects_polish_that_drops_commands():
    old = "## 가\n\n" + "`rsync -av a b` 와 `crontab -e` 를 써요. " * 30
    new = "## 가\n\n" + "동기화 도구와 예약 도구를 써요. " * 30
    assert "구체 행동" in polish.accept(old, new, "", 1, 99999)
    assert polish.accept(old, old, "", 1, 99999) is None


def test_polish_reads_json_wrapped_in_prose():
    out = "네, 다듬었어요.\n```json\n" + json.dumps({"body_markdown": OLD.replace("해요", "합니다")}, ensure_ascii=False) + "\n```\n끝"
    d, why = polish.polish(lambda p: {"text": out}, {"body_markdown": OLD}, FACTS)
    assert why in ("polished",) or why.startswith("rejected:")      # 파싱은 성공(no_json·JSON 오류가 아님)
    assert "no_json" not in why and "JSONDecodeError" not in why


def test_safe_mode_uses_sectioned_builder_with_safe_line(monkeypatch):
    from blog_auto import draft as dmod
    from blog_auto import feedback
    monkeypatch.setenv("BLOG_SECTIONED", "1")
    seen = {}

    def fake_build(gen, system, facts_text, keyword, chars=(1300, 2000), log=None):
        seen["system"] = system
        return None          # None 이면 통짜 경로로 넘어간다 — 여기선 호출 여부만 본다
    monkeypatch.setattr(dmod.sectioned, "build", fake_build)
    monkeypatch.setattr(dmod, "_gen", lambda gen, prompt: None)
    asg = {"kind": "info", "revenue": False, "chars": (1000, 1500), "platform": "naver"}
    dmod._make_draft("naver_1030", asg, {"keyword": "k", "warnings": []}, feedback.load(), gen=lambda p, c=None: {"text": ""}, safe=True, keyword="k")
    assert dmod.SAFE_LINE in seen.get("system", "")
