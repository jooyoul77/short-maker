"""#398 — 블로거 글자수 규칙 정합(F-041) + 네이버 「클릭만 되고 URL 없음」 published 오기록 차단. 네트워크·실발행 0.

설계서: docs/specs/spec_398_blogger_length_and_publish_verify.md
지금(수정 전)은 이 파일이 전부 실패하고, 구현이 끝나면 16개 모두 통과해야 한다.
"""
import json
import re
from datetime import datetime
from pathlib import Path

from blog_auto import checks, config, draft, feedback, publish_naver as pn, run

RANGE_RE = re.compile(r"(\d[\d,]*)\s*~\s*(\d[\d,]*)\s*자")


def nums(text: str):
    m = RANGE_RE.search(text or "")
    return (int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))) if m else None


# ---------------------------------------------------------------- 1. 규칙·프롬프트 정합

def test_f041_text_matches_enforced_chars():
    fb = feedback.load()
    rule = next(r for r in fb["rules"] if r["id"] == "F-041")
    assert nums(rule["rule"]) == tuple(fb["check_params"]["blogger_econ"]["chars"])


def test_every_length_rule_matches_its_check_params():
    """길이 규칙이 말하는 범위와 실제로 막는 범위가 같아야 한다(오늘 차단의 원인)."""
    fb = feedback.load()
    bad = []
    for scope, p in fb["check_params"].items():
        chars = p.get("chars")
        if not chars:
            continue
        for r in fb["rules"]:
            if r["scope"] == scope and r["check"] == "length" and nums(r["rule"]) != tuple(chars):
                bad.append((r["id"], r["rule"], tuple(chars)))
    assert bad == []


def test_blogger_prompt_carries_enforced_range():
    txt = feedback.prompt_text(feedback.load(), "blogger_0800")
    assert "1,300~2,000" in txt
    assert "700~1,000" not in txt


def test_slot_econ_prompt_carries_enforced_range():
    p = (config.PROMPT_DIR / "slot_econ.md").read_text(encoding="utf-8")
    assert "1,300~2,000자" in p
    assert "1,300~1,800" not in p


def test_blogger_system_prompt_has_single_range():
    sys_p = draft.system_prompt("blogger_0800", {"kind": "econ", "theme": "", "vol": ""}, feedback.load())
    assert "1,300~2,000" in sys_p and "700~1,000" not in sys_p


def test_schedule_chars_match_rules():
    cfg = config.load_schedule()
    assert cfg["slots"]["blogger_0800"]["chars"] == [1300, 2000]


def test_feedback_md_matches_json():
    """md 는 json 에서 자동 생성된다 — --render-md 누락을 잡는다."""
    md = (config.CONFIG_DIR / "blog_feedback_rules.md").read_text(encoding="utf-8")
    line = next(l for l in md.splitlines() if "F-041" in l)
    assert nums(line) == (1300, 2000)


# ---------------------------------------------------------------- 2. 보강(repair)

def test_repair_prompt_keeps_table_and_tags():
    p = (config.PROMPT_DIR / "repair.md").read_text(encoding="utf-8")
    assert "table_rows" in p and "태그" in p and "5개" in p


def test_repair_range_uses_slot_chars_without_len_block():
    """CHK-LEN 이 없을 때 400~600 으로 떨어지면 블로거 원고를 줄이라는 지시가 나간다."""
    fb = feedback.load()
    ck = {"block": [{"rule_id": "CHK-TABLE", "check": "table_required", "msg": "비교표 없음", "fix": "표 추가"}], "warn": []}
    assert draft._len_range(ck, "blogger_0800", fb) == (1300, 2000)


def test_repair_prompt_hints_missing_table_and_tags():
    seen = []
    body = {"title": "미국 증시 23시간 거래, 왜 지금 나왔나", "body_markdown": "본문입니다. " * 120,
            "tags": ["미국증시", "환율", "금리", "투자", "경제"], "table_rows": [], "fact_used": []}

    def gen(prompt, config=None):
        seen.append(prompt)
        return {"text": json.dumps(body, ensure_ascii=False), "error": None}

    ck = {"block": [{"rule_id": "CHK-TABLE", "check": "table_required", "msg": "비교표 없음", "fix": "표 추가"},
                    {"rule_id": "CHK-TAG", "check": "tag_count", "msg": "태그 4개 (5개여야 함)", "fix": "태그 5개"}], "warn": []}
    draft._repair_once(gen, "sys", body, ck, {"keyword": "미국 증시"}, False, slot="blogger_0800", fb=feedback.load())
    assert seen
    p = seen[0]
    assert "1,300~2,000" in p          # 길이 범위는 슬롯 값
    assert "2행 이상" in p              # 표 힌트
    assert "정확히 5개" in p             # 태그 힌트


def test_repairable_allows_structural_blocks_only():
    structural = [{"rule_id": "CHK-LEN", "check": "length", "msg": "글자수 842자 (허용 1300~2000)"},
                  {"rule_id": "CHK-TABLE", "check": "table_required", "msg": "비교표 없음"},
                  {"rule_id": "CHK-TAG", "check": "tag_count", "msg": "태그 4개 (5개여야 함)"}]
    assert draft._repairable({"block": structural}, [], None) is True
    assert draft._repairable({"block": structural[:1]}, [], None) is True          # 기존 동작 유지
    assert draft._repairable({"block": structural + [{"rule_id": "M-001", "check": "number_grounding", "msg": "근거 없는 숫자"}]},
                             [], None) is False
    assert draft._repairable({"block": structural}, [{"rule_id": "F-005"}], None) is False


def test_revise_line_includes_table_fix(monkeypatch):
    calls = []
    base = {"title": "미국 증시 23시간 거래, 왜 지금 나왔나", "table_rows": [["a", "b"]],
            "tags": ["미국증시", "환율", "금리", "투자", "경제"], "fact_used": []}

    def gen(prompt, config=None):
        calls.append(prompt)
        return {"text": json.dumps(dict(base, body_markdown="가" * 1400), ensure_ascii=False), "error": None}

    def fake_checks(*a, **k):
        return {"block": [{"rule_id": "CHK-TABLE", "check": "table_required", "msg": "비교표 없음",
                           "fix": "facts 수치로 table_rows 2행 이상 추가"}], "warn": [], "chars": 1400}

    monkeypatch.setattr(draft.checks, "run_checks", fake_checks)
    monkeypatch.setattr(draft.inventory, "stamp_subids_in_draft", lambda d, s: 0)
    draft.make_draft("blogger_0800", {"kind": "econ", "theme": "", "vol": ""}, {"keyword": "미국 증시"}, feedback.load(),
                     gen=gen, review=lambda *a, **k: None)
    assert len(calls) >= 2
    assert "table_rows 2행 이상" in calls[1]


# ---------------------------------------------------------------- 3. 네이버 발행 오기록

class Runner:
    def __init__(self, *results):
        self.results, self.calls = list(results), 0

    def __call__(self, ms):
        self.calls += 1
        return self.results[min(self.calls - 1, len(self.results) - 1)]


CLICKED = {"code": 0, "report": {"ok": True, "status": "publish_clicked", "url": None, "error": None}}
OK = {"code": 0, "report": {"ok": True, "status": "published", "url": "https://blog.naver.com/ohjooyoul/224520057724"}}
POSTWRITE = {"code": 0, "report": {"ok": True, "status": "published", "url": "https://blog.naver.com/ohjooyoul/postwrite"}}
SCHEDULED = {"code": 0, "report": {"ok": True, "status": "scheduled", "reserved": True, "url": None}}


def test_classify_publish_clicked_is_not_ok():
    assert pn.classify(CLICKED) == "publish_unverified"
    assert pn.classify(POSTWRITE) != "ok"
    assert pn.classify(OK) == "ok"
    assert pn.classify(SCHEDULED) == "ok"


def test_ok_without_status_key_needs_url():
    assert pn.classify({"code": 0, "report": {"ok": True}}) != "ok"


def test_publish_clicked_records_failed_without_retry():
    r = Runner(CLICKED, OK)          # 2번째 결과가 성공이어도 다시 누르면 안 된다
    out = pn.publish(Path("x.md"), "제목", "kw", runner=r, rss=lambda: [])
    assert (out["state"], out["error_code"], out["attempts"], r.calls) == ("failed", "publish_failed", 1, 1)
    assert out["url"] == ""
    assert ("logNo" in out["error"]) or ("주소" in out["error"])


# ---------------------------------------------------------------- 4. run 까지 이어지는 기록

BODY = ("방에 로봇청소기가 없으면 매일 바닥을 쓸어야 해서 번거로워요. 가격은 10,000원이에요. " * 26).strip()   # #399: 정보글 1,000~1,500자
DRAFT = {"title": "로봇청소기 단점 비교", "keyword": "로봇청소기", "body_markdown": BODY,
         "table_rows": [["항목", "A"], ["가격", "10,000원"], ["소음", "보통"]],
         "tags": ["a", "b", "c", "d", "e"], "fact_used": []}


def _deps(tmp_path, gen_text, **kw):
    d = dict(fb=feedback.load(), cfg=config.load_schedule(), rows=[], lock_path=tmp_path / "lock",
             status_path=tmp_path / "status.json", gen=lambda p, config=None: {"text": gen_text, "error": None},
             review=lambda *a, **k: None, kw_fetch=lambda s: [],
             grounder=lambda q: {"ok": True, "text": "로봇청소기 10,000원", "urls": ["https://x"]},
             comfy=None, commit=lambda m: True, sender=lambda k, t: None, log=lambda m: None,
             inv_path=tmp_path / "inv.json", seo_gate=lambda *a, **k: {"score": 100, "pass": True, "block": [], "warn": []},
             circuit_state={"mode": "normal"}, sleep=lambda s: None)
    d.update(kw)
    return d


def test_run_naver_click_without_url_is_recorded_failed(tmp_path, monkeypatch):
    for n in ("REPORTS", "DRAFTS", "FACTS"):
        monkeypatch.setattr(config, n, tmp_path / n)
    monkeypatch.setattr("blog_auto.ledger.LEDGER", tmp_path / "ledger.jsonl")
    monkeypatch.setattr("blog_auto.ledger.PUBLISHED_MD", tmp_path / "p.md")
    monkeypatch.setattr("blog_auto.alert.OPEN", tmp_path / "open.json")
    monkeypatch.setattr("blog_auto.alert.SENT", tmp_path / "sent.json")
    monkeypatch.setattr("blog_auto.alert.config.DRIVE_REPORTS", tmp_path / "nodrive" / "a" / "b")
    d = _deps(tmp_path, json.dumps(DRAFT), poster=lambda ms: CLICKED, rss_titles=lambda: [])
    e = run.run_slot("naver_1030", datetime(2026, 12, 14, 10, 31), publish=True, deps=d)
    assert (e["state"], e["error_code"]) == ("failed", "publish_failed"), e
    assert e["url"] == "" and e["error"]
    st = json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))["slots"]["naver_1030"]
    assert st["state"] == "failed" and st["error"]
    rows = [json.loads(l) for l in (tmp_path / "ledger.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert rows and rows[-1]["state"] == "failed"
