"""run_slot 전체 흐름(fake 주입). 네트워크·실발행 0."""
import json
from datetime import datetime

from blog_auto import config, feedback, run

BODY = ("방에 로봇청소기가 없으면 매일 바닥을 쓸어야 해서 번거로워요. 가격은 10,000원이에요. " * 26).strip()   # #399: 정보글 1,000~1,500자
DRAFT = {"title": "로봇청소기 단점 비교", "keyword": "로봇청소기", "body_markdown": BODY, "table_rows": [["항목", "A"], ["가격", "10,000원"], ["소음", "보통"]],
         "tags": ["a", "b", "c", "d", "e"], "fact_used": []}


def deps(tmp_path, gen_text, **kw):
    d = dict(fb=feedback.load(), cfg=config.load_schedule(), rows=[], lock_path=tmp_path / "lock", status_path=tmp_path / "status.json",
             gen=lambda p, config=None: {"text": gen_text, "error": None}, review=lambda *a, **k: None,
             kw_fetch=lambda s: [], grounder=lambda q: {"ok": True, "text": "로봇청소기 10,000원", "urls": ["https://x"]},
             comfy=None, commit=lambda m: True, sender=lambda k, t: None, log=lambda m: None,
             inv_path=tmp_path / "inv.json", seo_gate=lambda *a, **k: {"score": 100, "pass": True, "block": [], "warn": []})
    d.update(kw)
    return d


def test_dry_run_no_publish(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "REPORTS", tmp_path / "rep")
    monkeypatch.setattr(config, "DRAFTS", tmp_path / "drafts")
    monkeypatch.setattr(config, "FACTS", tmp_path / "facts")
    called = []
    e = run.run_slot("naver_1030", datetime(2026, 12, 13, 10, 30), deps=deps(tmp_path, json.dumps(DRAFT), poster=lambda m: called.append(1)))
    assert e["state"] == "dry_run", e
    assert not called
    assert not (tmp_path / "status.json").exists()
    assert (tmp_path / "drafts" / "20261213_naver_1030" / "manuscript.md").exists()
    assert 4 <= e["image_count"] <= 8


def test_publish_blocked_today(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "REPORTS", tmp_path / "rep")
    e = run.run_slot("naver_1030", datetime(2026, 12, 13, 10, 30), publish=True, deps=deps(tmp_path, json.dumps(DRAFT)))
    assert e["state"] == "not_active"


def test_publish_flow_with_fake_poster(tmp_path, monkeypatch):
    for n in ("REPORTS", "DRAFTS", "FACTS"):
        monkeypatch.setattr(config, n, tmp_path / n)
    monkeypatch.setattr("blog_auto.ledger.LEDGER", tmp_path / "ledger.jsonl")
    monkeypatch.setattr("blog_auto.ledger.PUBLISHED_MD", tmp_path / "p.md")
    monkeypatch.setattr("blog_auto.alert.OPEN", tmp_path / "open.json")
    monkeypatch.setattr("blog_auto.alert.SENT", tmp_path / "sent.json")
    commits = []
    d = deps(tmp_path, json.dumps(DRAFT), commit=lambda m: commits.append(m),
             poster=lambda ms: {"code": 0, "report": {"ok": True, "url": "https://blog.naver.com/ohjooyoul/9"}},
             rss_titles=lambda: [])
    e = run.run_slot("naver_1030", datetime(2026, 12, 14, 10, 31), publish=True, deps=d)
    assert e["state"] == "published" and e["url"].endswith("/9"), e
    assert json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))["slots"]["naver_1030"]["state"] == "published"
    assert commits and "published" in commits[0]
    e2 = run.run_slot("naver_1030", datetime(2026, 12, 14, 10, 32), publish=True, deps=dict(d, rows=run.ledger.read()))
    assert e2["state"] == "already_published"


def test_llm_unavailable_fails_without_publish(tmp_path, monkeypatch):
    for n in ("REPORTS", "DRAFTS", "FACTS"):
        monkeypatch.setattr(config, n, tmp_path / n)
    monkeypatch.setattr("blog_auto.alert.SENT", tmp_path / "sent.json")
    monkeypatch.setattr("blog_auto.alert.OPEN", tmp_path / "open.json")
    monkeypatch.setattr("blog_auto.alert.config.DRIVE_REPORTS", tmp_path / "nodrive" / "a" / "b")
    monkeypatch.setattr("blog_auto.ledger.LEDGER", tmp_path / "ledger.jsonl")
    e = run.run_slot("naver_1030", datetime(2026, 12, 14, 10, 31), publish=True, deps=deps(tmp_path, "not json", poster=lambda m: 1 / 0))
    assert e["state"] == "failed" and e["error_code"] == "llm_unavailable"


def test_review_failed_commit_has_alert_tag_295(tmp_path, monkeypatch):
    for n in ("REPORTS", "DRAFTS", "FACTS"):
        monkeypatch.setattr(config, n, tmp_path / n)
    monkeypatch.setattr("blog_auto.alert.SENT", tmp_path / "sent.json")
    monkeypatch.setattr("blog_auto.alert.OPEN", tmp_path / "open.json")
    monkeypatch.setattr("blog_auto.alert.config.DRIVE_REPORTS", tmp_path / "nodrive" / "a" / "b")
    monkeypatch.setattr("blog_auto.ledger.LEDGER", tmp_path / "ledger.jsonl")
    short = dict(DRAFT, body_markdown="로봇청소기는 편해요. 가격은 10,000원이에요.")
    msgs = []
    e = run.run_slot("naver_1030", datetime(2026, 12, 14, 10, 31), publish=True,
                     deps=deps(tmp_path, json.dumps(short), sleep=lambda m: None, poster=lambda m: 1 / 0, commit=lambda m: msgs.append(m) or True))
    assert e["state"] == "review_failed", e
    assert msgs and msgs[0].startswith("[ALERT:review_failed] [blog_auto]")
    assert json.loads((tmp_path / "queue/alerts/latest.json").read_text(encoding="utf-8"))["kind"] == "review_failed"
