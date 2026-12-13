# -*- coding: utf-8 -*-
"""#285 롱폼 유입형(trailer) 대본 모드 (네트워크·렌더 0회)."""
import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("gis285", ROOT / "scripts" / "generate_issue_script.py")
gis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gis)

from stats_longform.shorts_issue_json import stage_plan  # noqa: E402

FACTS_PATH = ROOT / "docs" / "issue-script-gen" / "example_facts.json"
FACTS = gis.load_facts_file(FACTS_PATH)


def _doc() -> dict:
    return gis._mock_trailer("issue_t285", FACTS)


def test_trailer_prompt_has_stages():
    p = gis.build_prompt("카드 공제", FACTS, "issue_t285", 7, mode="trailer")
    for s in ("0~3", "3~15", "15~30", "30~40", "관련 동영상", "감사합니다", "구독"):
        assert s in p
    assert "① 숫자는 facts" in p


def test_complete_prompt_has_no_trailer():
    p = gis.build_prompt("카드 공제", FACTS, "issue_t285", 8)
    assert p == gis.build_prompt("카드 공제", FACTS, "issue_t285", 8, mode="complete")
    for s in ("⑨", "관련 동영상", "0~3초", "유입"):
        assert s not in p
    assert "전체 50~70초 분량" in p


def test_dry_run_cli(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    rc = gis.main(["--topic", "카드 공제", "--facts", str(FACTS_PATH), "--mode", "trailer", "--dry-run"])
    out = capsys.readouterr().out
    assert rc == 0 and "30~40초" in out and "비트 7개" in out and gis.TRAILER_CTA in out


def test_valid_trailer_passes():
    d = _doc()
    assert gis.schema_errors(d) == []
    errs, _ = gis.validate(d, FACTS, "trailer")
    assert errs == []


def test_trailer_rejections():
    d = _doc()
    d1 = copy.deepcopy(d)
    d1["payload"]["beats"][6][0] = "시청해 주셔서 감사합니다."
    assert gis.validate(d1, FACTS, "trailer")[0]
    d2 = copy.deepcopy(d)
    d2["payload"]["cta"] = gis.DEFAULT_CTA
    assert gis.validate(d2, FACTS, "trailer")[0]
    d3 = copy.deepcopy(d)
    d3["payload"]["beats"][6][0] = "전체 데이터와 해결책은 아래 관련 동영상에서 확인하실 수 있으니 지금 바로 눌러 보세요 꼭요요"
    assert len(d3["payload"]["beats"][6][0]) > 45
    assert any("마지막 비트" in e for e in gis.trailer_errors(d3["payload"]))
    d4 = copy.deepcopy(d)
    d4["payload"]["beats"][1][0] += " 그래서 " + "가나다라마바사아자차" * 25
    errs = gis.validate(d4, FACTS, "trailer")[0]
    assert any("길이 추정" in e for e in errs)


def test_modes_differ():
    d = _doc()
    d["payload"]["cta"] = gis.DEFAULT_CTA            # complete 에서는 구독 CTA 가 정상
    d["payload"].pop("script_mode")
    errs, warns = gis.validate(d, FACTS, "complete")
    assert errs == []
    assert warns and "길이 추정" in warns[0]         # 30초대는 complete 에서 경고만
    assert gis.validate(d, FACTS, "trailer")[0]


def test_script_mode_schema():
    d = _doc()
    d["payload"]["script_mode"] = "bogus"
    assert any("script_mode" in e for e in gis.schema_errors(d))


def test_finalize_marks_trailer_only():
    class A:
        cta, badge, vtuber, mode = None, None, True, "trailer"
    d = gis.finalize(_doc(), "issue_t285", FACTS, A)
    assert d["payload"]["script_mode"] == "trailer" and d["payload"]["cta"] == gis.TRAILER_CTA
    A.mode = "complete"
    d2 = gis.finalize(gis._mock_doc("issue_t285"), "issue_t285", FACTS, A)
    assert "script_mode" not in d2["payload"] and d2["payload"]["cta"] == gis.DEFAULT_CTA


def test_stage_plan_seven_beats():
    o = {"beats": [[s, c] for s, c in (b for b in _doc()["payload"]["beats"])]}
    plan = stage_plan(o)
    st = {s["stage"]: s["beats"] for s in plan["stages"]}
    assert st == {"hook": [1], "body": [2, 3, 4], "climax": [5, 6], "cta": [7]}
    assert 30 <= plan["total"] <= 40 and plan["in_target"] is True
    assert plan["in_target"] == (28 <= plan["total"] <= 42)
    assert plan["stages"][0]["from"] == 0.0 and abs(plan["stages"][-1]["to"] - plan["total"]) < 0.11


def test_stage_plan_other_counts():
    for n, body in ((6, [2, 3]), (8, [2, 3, 4])):
        o = {"beats": [["가나다라마바사아자차카타파하" * 2, ["a", "b", "c"]]] * n}
        st = {s["stage"]: s["beats"] for s in stage_plan(o)["stages"]}
        assert st["body"] == body and st["hook"] == [1] and st["cta"] == [n]


def test_selftest_rc0(capsys):
    assert gis.main(["--selftest"]) == 0
    assert capsys.readouterr().out.count("[OK]") == 6


def test_direct_run_script_mode_key():
    from studio import direct_run as dr
    assert "script_mode" in dr.JOB_KEYS["issue_short"]
    d = _doc()
    assert gis.contract_errors(d) == []
    d["payload"]["script_mode"] = "x"
    assert gis.contract_errors(d)
