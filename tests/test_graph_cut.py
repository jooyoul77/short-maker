"""#243 graph_cut.py — 주문서 데이터 게이트·화면 문자열(manim 불필요)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio.tools import graph_cut as gc  # noqa: E402


def test_default_is_241_lock():
    d, fig = gc.check()
    assert fig == gc.DEFAULT_EXPECTED
    assert d["title"] == "코스피" and d["unit"] == "p"


def test_figures_from_order_data():
    d, fig = gc.check({"title": "원 달러", "prev": 1321.2, "close": 1327.7, "unit": "원",
                       "date_label": "전일", "source": "출처 · 연합뉴스"})
    assert fig["prev"] == "1,321.20" and fig["close"] == "1,327.70"
    assert fig["delta"] == "+6.50원" and fig["pct"] == "+0.49%"
    assert d["delta"] == 6.5


def test_delta_pct_optional_computed():
    d, fig = gc.check({"title": "나스닥", "prev": 20000, "close": 19000})
    assert d["delta"] == -1000 and d["pct"] == -5.0 and fig["pct"] == "-5.00%"


@pytest.mark.parametrize("extra", [{"pct": -3.0}, {"delta": -100.0}, {"pct": -5.35}])
def test_declared_numbers_must_match(extra):
    with pytest.raises(gc.NumberGate):
        gc.check({"title": "코스피", "prev": 5351.09, "close": 5064.32, **extra})


def test_matching_declared_numbers_pass():
    d, fig = gc.check({"title": "코스피", "prev": 5351.09, "close": 5064.32, "delta": -286.77, "pct": -5.36})
    assert fig["delta"] == "-286.77p"


@pytest.mark.parametrize("data", [{"title": "x", "close": 1}, {"title": "x", "prev": 1},
                                  {"title": "", "prev": 1, "close": 2}, {"prev": 1, "close": 2},
                                  {"title": "x", "prev": 0, "close": 2},
                                  {"title": "x", "prev": 1, "close": 2, "beat": 1},
                                  {"title": "x", "prev": "1", "close": 2},
                                  {"title": "x", "prev": 1, "close": 2, "pct": True}])
def test_bad_data_is_value_error(data):
    with pytest.raises(ValueError):
        gc.check(data)


def _cli(*args):
    return subprocess.run([sys.executable, str(ROOT / "studio" / "tools" / "graph_cut.py"), *args],
                          cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")


def test_cli_check_default():
    r = _cli("--check")
    assert r.returncode == 0 and "OK 숫자 일치" in r.stdout and "5,064.32" in r.stdout


def test_cli_check_order_file(tmp_path):
    f = tmp_path / "spec.json"
    f.write_text(json.dumps({"title": "코스피", "prev": 100, "close": 95}, ensure_ascii=False), encoding="utf-8")
    r = _cli("--data", str(f), "--check")
    assert r.returncode == 0 and "-5.00%" in r.stdout


def test_cli_check_accepts_full_order(tmp_path):
    f = tmp_path / "order.json"
    f.write_text(json.dumps({"schema": "direct_run_v1", "name": "x", "job": "issue_short",
                             "payload": {"graph_cut": {"title": "코스피", "prev": 100, "close": 95}}},
                            ensure_ascii=False), encoding="utf-8")
    assert _cli("--data", str(f), "--check").returncode == 0


def test_cli_number_gate_exit_4(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text(json.dumps({"title": "코스피", "prev": 100, "close": 95, "pct": -3.0}), encoding="utf-8")
    r = _cli("--data", str(f), "--check")
    assert r.returncode == 4 and "숫자 불일치" in r.stdout


def test_cli_bad_data_exit_2(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text(json.dumps({"title": "코스피"}), encoding="utf-8")
    r = _cli("--data", str(f), "--check")
    assert r.returncode == 2 and "데이터 오류" in r.stdout
