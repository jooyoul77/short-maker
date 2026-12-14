"""#295 studio.alerts — tmp_path 만 쓴다."""
import json
from datetime import datetime, timedelta, timezone

from studio import alerts

T = datetime(2026, 12, 14, 10, 34, 24, tzinfo=timezone(timedelta(hours=9)))


def rec(tmp_path, **kw):
    a = dict(kind="review_failed", subject="naver_1030", reason="글자수 370자", report_path="rendered/x.json",
             source="blog_auto", root=tmp_path, now=T)
    a.update(kw)
    return alerts.record(a.pop("kind"), a.pop("subject"), a.pop("reason"), a.pop("report_path"), **a)


def test_fields_and_files(tmp_path):
    r = rec(tmp_path)
    d = tmp_path / "queue" / "alerts"
    latest = json.loads((d / "latest.json").read_text(encoding="utf-8"))
    assert latest["schema"] == "queue_alert_v1" and latest["id"].startswith("20261214T103424-review_failed-naver_1030-")
    assert latest["at"].startswith("2026-12-14T10:34:24") and latest["day"] == "2026-12-14" and r["source"] == "blog_auto"
    assert len((d / "history.jsonl").read_text(encoding="utf-8").splitlines()) == 1
    assert (d / "latest.json").stat().st_size < 2048


def test_duplicate_is_none_and_untouched(tmp_path):
    assert rec(tmp_path)
    before = (tmp_path / "queue/alerts/latest.json").read_text(encoding="utf-8")
    assert rec(tmp_path, now=T + timedelta(minutes=5)) is None
    assert (tmp_path / "queue/alerts/latest.json").read_text(encoding="utf-8") == before


def test_take_tag_once(tmp_path):
    rec(tmp_path, kind="qc_failed")
    assert alerts.take_tag(tmp_path) == "[ALERT:qc_failed] "
    assert alerts.take_tag(tmp_path) == ""


def test_unwritable_root_never_raises(tmp_path):
    f = tmp_path / "file"
    f.write_text("x")
    assert rec(f) is None
    assert alerts.take_tag(f) == ""


def test_unknown_kind_is_other(tmp_path):
    assert rec(tmp_path, kind="weird")["kind"] == "other"


def test_other_day_is_new(tmp_path):
    assert rec(tmp_path)
    assert rec(tmp_path, now=T + timedelta(days=1), day="2026-12-15")


def test_preflight_failed_kind_whitelisted(tmp_path):
    """#296: preflight fail → kind=preflight_failed 로 기록(other 로 떨어지지 않는다)."""
    r = rec(tmp_path, kind="preflight_failed", subject="stats_06", reason="길이 612.4초 (600~900초 밖)",
            report_path="work/stats_06/preflight.json", source="preflight")
    assert r["kind"] == "preflight_failed" and r["source"] == "preflight"
    assert alerts.take_tag(tmp_path) == "[ALERT:preflight_failed] "
