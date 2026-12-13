import json

from blog_auto import feedback

BASE = {"version": 1, "rules": [{"id": "F-001", "scope": "all", "rule": "x", "severity": "warn", "check": "free_text"}],
        "banned_phrases": ["완벽한"], "check_params": {"naver_info": {"chars": [400, 600]}}}


def put(tmp_path, data, md="## 추가 피드백 (여기에 한 줄씩)\n"):
    j, m = tmp_path / "r.json", tmp_path / "r.md"
    j.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    m.write_text(md, encoding="utf-8")
    return j, m


def test_merge_and_hash(tmp_path):
    j, m = put(tmp_path, BASE, "<!-- 헤더 -->\n## 추가 피드백 (여기에 한 줄씩)\n- 이모지 쓰지 말기\n- 두 번째\n")
    fb = feedback.load(j, m)
    assert [r["id"] for r in fb["rules"]] == ["F-001", "F-MD-1", "F-MD-2"]
    assert fb["rules"][1]["severity"] == "warn" and fb["rules"][1]["check"] == "free_text"
    h1 = fb["rules_hash"]
    m.write_text(m.read_text(encoding="utf-8") + "- 세번째\n", encoding="utf-8")
    assert feedback.load(j, m)["rules_hash"] != h1
    assert feedback.load(j, m)["rules_hash"] == feedback.load(j, m)["rules_hash"]


def test_broken_json_uses_md_only(tmp_path):
    j, m = put(tmp_path, "{깨짐", "## 추가 피드백 (x)\n- md 룰\n")
    fb = feedback.load(j, m)
    assert fb["warnings"] == ["feedback_json_invalid"]
    assert [r["id"] for r in fb["rules"]] == ["F-MD-1"]


def test_invalid_rule_dropped(tmp_path):
    d = dict(BASE, rules=BASE["rules"] + [{"id": "F-9", "scope": "zzz", "rule": "x", "severity": "warn", "check": "free_text"}])
    j, m = put(tmp_path, d)
    fb = feedback.load(j, m)
    assert len(fb["rules"]) == 1 and "feedback_json_invalid" in fb["warnings"]


def test_add_rule_and_render_keeps_extra(tmp_path):
    j, m = put(tmp_path, BASE, "## 추가 피드백 (x)\n- 보존될 줄\n")
    rid = feedback.add_rule("새 룰", "naver_info", "block", path=j)
    assert rid == "F-002"
    fb = feedback.load(j, m)
    md = feedback.render_md(fb, existing=m.read_text(encoding="utf-8"))
    assert "- 보존될 줄" in md and "F-002" in md and md.startswith("<!-- 자동 생성")


def test_slot_scope_and_chars(tmp_path):
    fb = feedback.load()
    ids = {r["id"] for r in feedback.for_slot(fb, "naver_1930")}
    assert "F-020" in ids and "F-010" not in ids
    assert feedback.chars_range(fb, "magazine_sat") == (700, 900)
    assert "금지어" in feedback.prompt_text(fb, "naver_1030")
