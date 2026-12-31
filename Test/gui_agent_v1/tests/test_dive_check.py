"""계약 테스트: docs/specs/dive_check.md. 구현자는 이 파일을 수정하지 않는다."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import action_backend as ab  # noqa: E402
import dive_check as dc  # noqa: E402


def _snap(*names, found=True):
    els = [{"type": "DocumentControl", "name": "Studio", "id": "", "rect": [0, 0, 1, 1]}]
    els += [{"type": t, "name": n, "id": "", "rect": [0, 0, 1, 1]} for t, n in names]
    # 도구 모음 요소(문서 앞)는 본문이 아니므로 검색 대상이 아니다
    els.insert(0, {"type": "ButtonControl", "name": "[TEST] 확장 프로그램", "id": "", "rect": [0, 0, 1, 1]})
    return {"found": found, "title": "t", "elements": els}


def test_evaluate_ok():
    chk = {"name": "c", "title": "Studio", "must_have": ["공개"], "must_not_have": ["[TEST]"]}
    r = dc.evaluate(_snap(("TextControl", "공개 상태: 공개")), chk)
    assert r == {"name": "c", "ok": True, "found": True, "missing": [], "present": []}   # 도구 모음의 [TEST] 는 무시


def test_evaluate_missing_and_present():
    chk = {"name": "c", "title": "Studio", "must_have": ["공개", "조회수"], "must_not_have": ["[test]", "초안"]}
    r = dc.evaluate(_snap(("TextControl", "[TEST] 20261228 FULL E2E"), ("TextControl", "공개")), chk)
    assert r["ok"] is False and r["missing"] == ["조회수"] and r["present"] == ["[test]"]


def test_evaluate_window_not_found():
    chk = {"name": "c", "title": "Studio", "must_have": ["공개"], "must_not_have": ["[TEST]"]}
    r = dc.evaluate(_snap(found=False), chk)
    assert r == {"name": "c", "ok": False, "found": False, "missing": ["공개"], "present": []}


def test_load_checks_skips_broken(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps({"name": "a", "title": "T", "must_have": [], "must_not_have": ["x"]}), encoding="utf-8")
    (tmp_path / "b.json").write_text("{깨짐", encoding="utf-8")
    assert list(dc.load_checks(tmp_path)) == ["a"]


def test_builtin_checks_exist():
    names = set(dc.load_checks(HERE / "checks"))
    assert {"studio_no_test", "studio_has_public", "clip_no_test", "blog_no_test"} <= names


def test_run_check_paths():
    chk = {"c": {"name": "c", "title": "Studio", "must_have": [], "must_not_have": ["[TEST]"]}}
    seen = []
    ok = dc.run_check("c", chk, lambda t: seen.append(t) or _snap(("TextControl", "영상 목록")))
    assert ok["ok"] is True and seen == ["Studio"]
    dc.run_check("c", chk, lambda t: seen.append(t) or _snap(), title="다른창")
    assert seen[-1] == "다른창"
    assert dc.run_check("zzz", chk, lambda t: _snap()) == {"ok": False, "error": "unknown_check", "name": "zzz"}

    def boom(_t):
        raise ab.SafetyStop("로그인 화면")
    assert dc.run_check("c", chk, boom) == {"ok": False, "name": "c", "safety_stop": "로그인 화면"}
