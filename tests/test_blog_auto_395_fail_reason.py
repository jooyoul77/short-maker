"""#395: review_failed/fact_check_failed 차단 사유 1줄 요약(status.json error · queue/alerts reason)
+ safe 모드 지터 대기 기록(jitter_wait_min·work_sec). 네트워크·LLM·발행 0건(전부 주입)."""
import json
import random
from datetime import datetime

from blog_auto import config, draft, feedback, run, slots

NOW = datetime(2026, 12, 17, 10, 31)

BODY = (
    "로봇청소기 사용법을 모르면 매일 같은 곳만 닦다가 먼지가 쌓인 구석을 놓치기 쉬워요.\n\n"
    "## 활용 전 확인할 점\n"
    "가구 다리 높이와 바닥 재질을 먼저 살펴요. 문턱이 높으면 이동이 막힐 수 있어요. 충전 자리는 전원 가까운 벽에 두고 주변 장애물을 치워요.\n\n"
    "## 주의점\n"
    "물걸레를 오래 방치하면 냄새가 날 수 있어요. 먼지통은 사용 뒤에 비우고 필터는 자주 털어 줘요. 사고를 막으려면 전선을 바닥에서 정리해요.\n\n"
    "## 배터리 관리\n"
    "배터리는 완전히 비우기보다 적당히 남았을 때 충전해요. 오래 쓰지 않을 때는 전원을 끄고 보관해요. 물통은 비운 뒤 말려요. 바퀴에 머리카락이 감기면 움직임이 둔해져요. 청소가 끝나면 가볍게 확인해요.\n\n"
    "## 마무리\n"
    "사용 뒤에는 앱 기록을 보고 걸린 구역을 다시 돌려요. 예약 시간은 집에 없는 시간에 맞추면 편해요."
)
# #399: 정보글 기준이 1,000~1,500자로 올라가 픽스처도 그 길이를 채운다(차단 사유 검증이 목적).
BODY = BODY + "\n\n## 관리 습관\n" + ("먼지통과 필터를 함께 관리하면 냄새와 성능 저하를 줄일 수 있어요. 바닥 재질에 맞춰 흡입 세기를 바꾸고, 문턱과 전선은 미리 정리해 두면 이동이 매끄러워요. 로봇청소기는 물걸레를 낀 채로 오래 두지 말고, 센서 창은 부드러운 천으로 닦아 주세요. " * 5)

DRAFT = {
    "title": "로봇청소기 사용법과 주의점",
    "keyword": "로봇청소기",
    "body_markdown": BODY,
    "table_rows": [["항목", "내용"], ["확인", "바닥 재질"], ["정리", "전선 정리"]],
    "tags": ["로봇청소기", "청소", "생활템", "사용법", "주의점"],
    "fact_used": [],
}
# 결정론 검사에서 M-001(근거 없는 숫자)만 남도록 facts 에 없는 수치를 하나 넣는다.
DRAFT_BAD_NUM = dict(DRAFT, body_markdown=BODY.replace("예약 시간은", "무게는 9,876원이고 예약 시간은"))

FACTS = {"keyword": "로봇청소기", "summary": "로봇청소기 사용법"}
LOCAL_BLOCK = {
    "verdict": "revise",
    "violations": [{"rule_id": "F-002", "quote": "제목 규칙 위반 문구", "fix": "키워드를 제목 맨 앞에 넣기"}],
    "muse": {},
}
# #398b/#399: 로컬 검수가 차단하려면 (a) 결정론이 못 보는 free_text 규칙이고 (b) 인용이 원고에 실제로 있어야 한다.
# F-002 는 결정론(title_longtail)이라 이제 경고로만 남는다 → 차단 경로는 free_text block 규칙으로 확인한다.
FB_BLOCK = feedback.load()
FB_BLOCK["rules"] = FB_BLOCK["rules"] + [
    {"id": "F-901", "scope": "all", "rule": "본문에 실제로 없는 약속을 하지 않는다", "severity": "block", "check": "free_text"}]
LOCAL_BLOCK_REAL = {
    "verdict": "revise",
    "violations": [{"rule_id": "F-901", "quote": "로봇청소기 사용법", "fix": "근거 없는 약속 빼기"}],
    "muse": {},
}


def _setup(tmp_path, monkeypatch):
    for n in ("REPORTS", "DRAFTS", "FACTS"):
        monkeypatch.setattr(config, n, tmp_path / n)
    monkeypatch.setattr("blog_auto.alert.SENT", tmp_path / "sent.json")
    monkeypatch.setattr("blog_auto.alert.OPEN", tmp_path / "open.json")
    monkeypatch.setattr("blog_auto.alert.config.DRIVE_REPORTS", tmp_path / "nodrive" / "a" / "b")
    monkeypatch.setattr("blog_auto.ledger.LEDGER", tmp_path / "ledger.jsonl")
    monkeypatch.setattr("blog_auto.ledger.PUBLISHED_MD", tmp_path / "published.md")


def _deps(tmp_path, *, text, review, circuit="normal", sleeps=None, **kw):
    circuit_state = {"mode": circuit, "checked_at": "2026-12-17T08:00:00+09:00"}
    sleep_fn = sleeps.append if sleeps is not None else (lambda s: None)
    d = dict(fb=feedback.load(), cfg=config.load_schedule(), rows=[], lock_path=tmp_path / "lock",
             status_path=tmp_path / "status.json",
             gen=lambda p, config=None: {"text": text, "error": None}, review=review,
             kw_fetch=lambda s: [],
             grounder=lambda q: {"ok": True, "text": "로봇청소기 사용법", "urls": ["https://x"]},
             comfy=None, commit=lambda m: True, sender=lambda k, t: None, log=lambda m: None,
             inv_path=tmp_path / "inv.json", circuit_state=circuit_state, sleep=sleep_fn,
             seo_gate=lambda *a, **k: {"score": 100, "pass": True, "block": [], "warn": []})
    d.update(kw)
    return d


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_block_summary_joins_checks_block_with_local_violations():
    s = draft.block_summary([{"msg": "근거 없는 숫자: 9,876원"}],
                            [{"rule_id": "F-002", "quote": "제목 규칙 위반 문구", "fix": "키워드를 제목 맨 앞에 넣기"}])
    assert s == "근거 없는 숫자: 9,876원; F-002 '제목 규칙 위반 문구' → 키워드를 제목 맨 앞에 넣기"
    assert "\n" not in s


def test_block_summary_single_line_dedupe_and_limit():
    assert draft.block_summary([], []) == ""
    assert draft.block_summary([], None) == ""
    assert draft.block_summary([{"msg": "줄1\n줄2"}, {"msg": "줄1 줄2"}], []) == "줄1 줄2"
    assert len(draft.block_summary([{"msg": "가" * 500}], [], limit=50)) == 50
    assert draft.block_summary([], [{"rule_id": "F-004", "quote": "다양한 기능", "fix": ""}]) == "F-004 '다양한 기능'"


def test_draft_local_violation_failure_has_block_summary():
    fb = FB_BLOCK
    asg = slots.assignment("naver_1030", "2026-12-17")
    calls = []

    def gen(p, config=None):
        calls.append(1)
        return {"text": json.dumps(DRAFT)}

    res = draft.make_draft("naver_1030", asg, FACTS, fb, gen=gen, review=lambda *a, **k: dict(LOCAL_BLOCK_REAL),
                           safe=False, keyword="로봇청소기")
    assert res["status"] == "review_failed", res["status"]
    assert res["checks"]["block"] == []
    assert len(res["local_block"]) == 1 and res["local_block"][0]["rule_id"] == "F-901"
    assert "F-901" in res["block_summary"] and "로봇청소기 사용법" in res["block_summary"]
    assert "\n" not in res["block_summary"] and len(res["block_summary"]) <= 200
    assert len(calls) == 2


def test_deterministic_rule_from_local_is_only_warn():
    """#398b: 결정론이 이미 보는 F-002 지적은 차단이 아니라 경고로 내려간다."""
    fb = feedback.load()
    asg = slots.assignment("naver_1030", "2026-12-17")
    res = draft.make_draft("naver_1030", asg, FACTS, fb, gen=lambda p, config=None: {"text": json.dumps(DRAFT)},
                           review=lambda *a, **k: dict(LOCAL_BLOCK), safe=False, keyword="로봇청소기")
    assert res["status"] == "ok", res["status"]
    assert not res.get("local_block")


def test_draft_fact_check_failure_summary_from_checks_block():
    fb = feedback.load()
    asg = slots.assignment("naver_1030", "2026-12-17")
    res = draft.make_draft("naver_1030", asg, FACTS, fb, gen=lambda p, config=None: {"text": json.dumps(DRAFT_BAD_NUM)},
                           review=lambda *a, **k: None, safe=False, keyword="로봇청소기")
    assert res["status"] == "fact_check_failed", res["status"]
    assert res["local_block"] == []
    assert "근거 없는 숫자" in res["block_summary"] and "9,876원" in res["block_summary"]


def test_run_slot_puts_block_reason_into_status_error_and_alert_reason(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    sleeps = []
    e = run.run_slot("naver_1030", NOW, publish=True,
                     deps=_deps(tmp_path, text=json.dumps(DRAFT), review=lambda *a, **k: dict(LOCAL_BLOCK_REAL),
                                circuit="normal", sleeps=sleeps, fb=FB_BLOCK))
    assert e["state"] == "review_failed" and e["error_code"] == "review_failed"
    assert "F-901" in e["error"] and "로봇청소기 사용법" in e["error"]
    assert sleeps == [] and e["jitter_wait_min"] == 0 and e["work_sec"] == e["duration_sec"]
    slot = _json(tmp_path / "status.json")["slots"]["naver_1030"]
    assert slot["error"] == e["error"] and slot["error_code"] == "review_failed"
    latest = _json(tmp_path / "queue" / "alerts" / "latest.json")
    assert latest["kind"] == "review_failed" and latest["reason"] == e["error"][:160] and latest["reason"]
    rep = _json(tmp_path / "REPORTS" / "20261217_naver_1030_report.json")
    assert rep["error"] == e["error"]


def test_run_slot_puts_fact_check_reason_into_status_and_alert(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    e = run.run_slot("naver_1030", NOW, publish=True,
                     deps=_deps(tmp_path, text=json.dumps(DRAFT_BAD_NUM), review=lambda *a, **k: None,
                                circuit="normal"))
    assert e["state"] == "failed" and e["error_code"] == "fact_check_failed"
    assert "근거 없는 숫자" in e["error"] and "9,876원" in e["error"]
    slot = _json(tmp_path / "status.json")["slots"]["naver_1030"]
    assert slot["error"] == e["error"]
    latest = _json(tmp_path / "queue" / "alerts" / "latest.json")
    assert latest["kind"] == "fact_check_failed" and latest["reason"] == e["error"][:160]


def test_safe_mode_jitter_recorded_and_work_sec_excludes_it(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    sleeps = []
    e = run.run_slot("naver_1030", NOW, publish=True,
                     deps=_deps(tmp_path, text=json.dumps(DRAFT), review=lambda *a, **k: dict(LOCAL_BLOCK_REAL),
                                circuit="safe", sleeps=sleeps, fb=FB_BLOCK))
    expected = random.Random("2026-12-17naver_1030").randint(0, 25)
    assert expected == 21
    assert e["circuit"] == "safe"
    assert sleeps == [expected * 60]
    assert e["jitter_wait_min"] == expected
    assert e["work_sec"] == max(0.0, round(e["duration_sec"] - expected * 60, 1))
    assert "F-901" in e["error"]
    rep = _json(tmp_path / "REPORTS" / "20261217_naver_1030_report.json")
    assert rep["jitter_wait_min"] == expected and rep["work_sec"] == e["work_sec"]
    assert _json(tmp_path / "status.json")["slots"]["naver_1030"]["jitter_wait_min"] == expected


def test_safe_mode_policy_unchanged():
    mp = config.load_schedule()["mode_policy"]
    assert mp["safe"]["slots"] == ["naver_1030"] and mp["safe"]["jitter_min"] == 25
    assert mp["normal"]["jitter_min"] == 0
    assert mp["exempt_slots"] == ["magazine_sat", "blogger_0800"]
