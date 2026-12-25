import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import weekly_evolution as we  # noqa: E402

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


def ev(days_ago, track="econ", result="pass", reason="", cost=0.1, s=60):
    return {"ts": (NOW - timedelta(days=days_ago)).isoformat(), "track": track, "stage": "render",
            "result": result, "reason_code": reason, "elapsed_s": s, "est_cost_usd": cost}


def met(days_ago, fmt, views=0, clicks=0, revenue=0):
    t = NOW - timedelta(days=days_ago)
    return {"_t": t, "format": fmt, "views": views, "clicks": clicks, "revenue": revenue}


def test_normalize_reason():
    assert we.normalize_reason("403_block") == "403_block"
    assert we.normalize_reason("HTTP 429 Too Many") == "rate_limit_429"
    assert we.normalize_reason("CUDA out of memory") == "vram_oom"
    assert we.normalize_reason("이상한 문구") == "unknown"
    assert we.normalize_reason("") == "unknown"


def test_report_rates_top3_and_delta():
    events = [ev(1), ev(2), ev(3, result="fail", reason="timeout"), ev(2, result="fail", reason="timeout"),
              ev(1, result="blocked", reason="429"), ev(4, track="blog", result="fail", reason="x"),
              ev(9), ev(10, result="fail", reason="timeout")]
    out = we.build_report(events, [], days=7, now=NOW)
    assert "총 6건" in out and "성공률 33%" in out
    assert "1. timeout · 2건" in out
    assert "전주 대비: 건수 +4" in out
    assert "econ: 2/5" in out and "지표 없음" in out


def test_replicate_and_stop_flags():
    m = [met(1, "A", views=900), met(1, "B", views=50), met(2, "C", views=10),
         met(3, "D", views=5), met(4, "E", views=1)]
    m += [met(d, "Z") for d in (1, 8, 15, 22)]           # 4주 연속 0
    m += [met(d, "Y") for d in (1, 8)] + [met(15, "Y", views=3), met(22, "Y")]  # 중간에 조회
    out = we.build_report([], m, days=7, now=NOW)
    assert "★복제후보 A" in out and "★복제후보 E" not in out
    assert "✖중단후보 Z" in out and "✖중단후보 Y" not in out


def test_cli_empty(tmp_path, capsys):
    assert we.main(["--events", str(tmp_path / "e.jsonl"), "--metrics", str(tmp_path / "m.jsonl")]) == 0
    assert "기록 없음" in capsys.readouterr().out


def test_new_reason_codes_8053311195():
    from tools import weekly_evolution as w
    assert w.normalize_reason("missing_report_json") == "missing_report_json"
    assert w.normalize_reason("enqueue: foo_report.json 누락") == "missing_report_json"
    assert w.normalize_reason("number_misread 21 · 23.97 · 11") == "stt_number_mismatch"


def test_domain_section_and_success_patterns():
    e1 = ev(1, track="blog", result="fail", reason="fact"); e1["domain"] = "blog"
    e2 = ev(1, track="3d"); e2.update(domain="blender", status="ok", artifact="apt", note="Spot 광원")
    e3 = ev(2, track="econ", result="fail", reason="number_mismatch")  # 구 레코드(domain 없음)
    out = we.build_report([e1, e2, e3], [], days=7, now=NOW)
    assert "- blog: 0/1 (0%) | 실패: fact_fail 1건" in out
    assert "- blender: 1/1 (100%)" in out
    assert "- youtube_econ: 0/1" in out and "stt_number_mismatch 1건" in out
    assert "[blender] apt: Spot 광원" in out
