"""#321: 제미나이 실패 사유를 리포트에 남기고, 같은 날 같은 슬롯을 다시 돌려도 앞 리포트가 지워지지 않는다. 네트워크 0."""
import json
from datetime import datetime

from blog_auto import config, feedback, run

NOW = datetime(2026, 12, 14, 10, 31)


def _setup(tmp_path, monkeypatch):
    for n in ("REPORTS", "DRAFTS", "FACTS"):
        monkeypatch.setattr(config, n, tmp_path / n)
    monkeypatch.setattr("blog_auto.alert.SENT", tmp_path / "sent.json")
    monkeypatch.setattr("blog_auto.alert.OPEN", tmp_path / "open.json")
    monkeypatch.setattr("blog_auto.alert.config.DRIVE_REPORTS", tmp_path / "nodrive" / "a" / "b")
    monkeypatch.setattr("blog_auto.ledger.LEDGER", tmp_path / "ledger.jsonl")


def _deps(tmp_path, gen):
    return dict(fb=feedback.load(), cfg=config.load_schedule(), rows=[], lock_path=tmp_path / "lock", status_path=tmp_path / "status.json",
                gen=gen, review=lambda *a, **k: None, kw_fetch=lambda s: [],
                grounder=lambda q: {"ok": True, "text": "로봇청소기 10,000원", "urls": ["https://x"]},
                comfy=None, commit=lambda m: True, sender=lambda k, t: None, log=lambda m: None, inv_path=tmp_path / "inv.json")


def _report(tmp_path):
    return json.loads((tmp_path / "REPORTS" / "20261214_naver_1030_report.json").read_text(encoding="utf-8"))


def test_gen_error_text_is_recorded(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    e = run.run_slot("naver_1030", NOW, deps=_deps(tmp_path, lambda p, config=None: {"text": None, "error": "429 RESOURCE_EXHAUSTED PerDay"}))
    assert e["state"] == "failed" and e["error_code"] == "llm_unavailable"
    assert "429" in _report(tmp_path)["error"]


def test_unparsable_reply_gets_a_reason(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    run.run_slot("naver_1030", NOW, deps=_deps(tmp_path, lambda p, config=None: {"text": "not json", "error": None}))
    assert "JSON" in _report(tmp_path)["error"]


def test_api_key_is_masked_in_report(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "SECRETKEY123")
    run.run_slot("naver_1030", NOW, deps=_deps(tmp_path, lambda p, config=None: {"text": None, "error": "bad key SECRETKEY123 rejected"}))
    raw = (tmp_path / "REPORTS" / "20261214_naver_1030_report.json").read_text(encoding="utf-8")
    assert "SECRETKEY123" not in raw and "***" in raw


def test_rerun_keeps_previous_report(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    run.run_slot("naver_1030", NOW, deps=_deps(tmp_path, lambda p, config=None: {"text": None, "error": "first-429"}))
    run.run_slot("naver_1030", NOW, deps=_deps(tmp_path, lambda p, config=None: {"text": None, "error": "second-503"}))
    rep_dir = tmp_path / "REPORTS"
    assert "second-503" in _report(tmp_path)["error"]
    kept = list(rep_dir.glob("20261214_naver_1030_report__*.json"))
    assert len(kept) == 1 and "first-429" in kept[0].read_text(encoding="utf-8")
    assert len(list(rep_dir.glob("*_report.json"))) == 1  # 보존본은 *_report.json 패턴에 걸리지 않는다


def test_archive_same_second_gets_counter(tmp_path):
    p = tmp_path / "20261214_x_report.json"
    for i in range(3):
        p.write_text(str(i), encoding="utf-8")
        run._archive_previous(p)
    assert len(list(tmp_path.glob("20261214_x_report__*.json"))) == 3
