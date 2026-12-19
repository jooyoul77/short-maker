"""수익화 4대 개선안: 복구 점검·econ 포맷·키워드 필터·주간 감사 (네트워크·발행 없음)."""
import json

import pytest

from sm.cli import main as cli
from sm.engines import econ_format, keyword_filter, revenue_audit, weekly_audit


def test_pin_missing_lists_failed_and_recovered(tmp_path):
    (tmp_path / "state").mkdir()
    (tmp_path / "rendered").mkdir()
    st = {"channels": {"youtube": {"items": [
        {"episode": "a", "status": "published_pin_failed", "url": "u1", "at": "1"},
        {"episode": "b", "status": "published", "url": "u2", "at": "2"}]}}}
    (tmp_path / "state" / "publish_status.json").write_text(json.dumps(st), encoding="utf-8")
    (tmp_path / "rendered" / "c_upload_report.json").write_text(json.dumps({"status": "published_pin_unverified", "pin_fix": {"result": "pinned_ok"}}), encoding="utf-8")
    r = revenue_audit.pin_missing(tmp_path)
    assert (r["total"], r["open"], r["recovered"]) == (2, 1, 1)
    assert "pin_retry.py" in r["items"][0]["patch"]["cmd"]


def test_clip_blockers_without_dumps(tmp_path):
    c = revenue_audit.clip_state(tmp_path)
    assert not c["ready"] and any(b["id"] == "clip_session_unknown" for b in c["blockers"])


EP = {"title": "연말정산 3/5", "target_sec": [20, 25], "scenes": [{"narration": "월급 300이면 연말정산에서 40만 원 놓칩니다."}]}


def test_econ_focus25_ok_and_failures():
    assert econ_format.check(EP, "focus25") == []
    bad = {**EP, "title": "연말정산", "scenes": [{"narration": "안녕하세요 여러분 오늘은 연말정산 이야기를 해볼게요"}]}
    msgs = " ".join(econ_format.check(bad, "focus25"))
    assert "인사" in msgs and "시리즈" in msgs and "숫자" in msgs
    assert econ_format.check({**EP, "target_sec": [50, 55]}, "focus25")
    assert econ_format.check({**EP, "target_sec": [50, 55]}) == []  # standard 45~60
    assert econ_format.check({**EP, "target_sec": [20, 25]})        # standard 는 45초 미만 거부


@pytest.mark.parametrize("kw,st", [("에어프라이어 추천", "priority"), ("3만원대 가습기", "priority"), ("가습기 원리", "blocked"),
                                    ("가습기 사용 방법", "blocked"), ("미니 청소기 X1", "warn"), ("가습기 방법 비교", "priority")])
def test_keyword_classify(kw, st):
    assert keyword_filter.classify(kw)["status"] == st


def test_keyword_duplicate_blocks(tmp_path, monkeypatch):
    monkeypatch.setenv("SM_ARTIFACT_ROOT", str(tmp_path))
    monkeypatch.setenv("SM_PUBLISHED_KEYWORDS", str(tmp_path / "none.json"))
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "artifact.json").write_text(json.dumps({"id": "x", "kind": "blog_brief", "state": "APPROVED", "meta": {"keyword": "가습기 추천"}}), encoding="utf-8")
    assert keyword_filter.check("가습기  추천", "blog_brief", "y")["status"] == "blocked"
    assert keyword_filter.check("가습기 추천", "blog_brief", "x")["status"] == "priority"  # 자기 자신 제외
    assert keyword_filter.check("가습기 추천", "brief", "y")["status"] == "priority"        # 다른 종류


def test_cli_blog_prep_blocks_info_keyword(tmp_path, monkeypatch):
    monkeypatch.setenv("SM_RAW_ROOT", str(tmp_path / "raw"))
    monkeypatch.setenv("SM_ARTIFACT_ROOT", str(tmp_path / "art"))
    assert cli.main(["blog-prep", "k1", "--keyword", "가습기 원리"]) == 1


def test_weekly_flags():
    vids = [{"id": f"s{i}", "channel": "c", "format": "short", "published": f"2026-12-0{i}", "views": 1000} for i in range(1, 4)]
    vids += [{"id": f"l{i}", "channel": "c", "format": "long", "published": f"2026-12-0{i}", "views": 100} for i in range(1, 4)]
    r = weekly_audit.audit({"videos": vids, "search": [{"title": "t", "impressions": 120, "clicks": 0}, {"title": "u", "impressions": 99, "clicks": 0}]})
    flags = {(f["flag"], f.get("format") or f.get("target")) for f in r["flags"]}
    assert flags == {("DISCARD_FORMAT", "long"), ("RETITLE", "t")}
    assert "DISCARD_FORMAT" in weekly_audit.render_md(r)


def test_cli_audits_dry(tmp_path, monkeypatch):
    monkeypatch.setenv("SM_ARTIFACT_ROOT", str(tmp_path))
    src = tmp_path / "w.json"
    src.write_text(json.dumps({"videos": [], "search": []}), encoding="utf-8")
    assert cli.main(["weekly-audit", "--src", str(src)]) == 0
    assert cli.main(["revenue-audit"]) == 0
