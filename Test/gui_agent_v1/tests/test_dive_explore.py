"""계약 테스트: docs/specs/dive_explore.md. 구현자는 이 파일을 수정하지 않는다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import dive_explore as de  # noqa: E402


def _snap():
    def e(t, n, i=""):
        return {"type": t, "name": n, "id": i, "rect": [0, 0, 1, 1]}
    return {"found": True, "title": "t", "elements": [
        e("ButtonControl", "도구모음 삭제"), e("DocumentControl", "Studio"),
        e("ButtonControl", "삭제  하기\n확인", "btn1"), e("ButtonControl", "삭제  하기\n확인"),
        e("EditControl", "제목", "ed1"), e("TextControl", "그냥 글자"), e("HyperlinkControl", ""),
        e("TabItemControl", "콘텐츠"), e("ComboBoxControl", "공개 범위"), e("ButtonControl", "가" * 90),
    ]}


def test_actionable_filters_and_cleans():
    r = de.actionable(_snap())
    names = [x["name"] for x in r]
    assert "도구모음 삭제" not in names and "그냥 글자" not in names                # 문서 앞·비조작 제외
    assert names.count("삭제 하기 확인") == 1 and r[0] == {"type": "Button", "name": "삭제 하기 확인", "id": "btn1"}
    assert {"type": "Edit", "name": "제목", "id": "ed1"} in r
    assert all(len(x["name"]) <= 60 for x in r) and all(x["name"] for x in r)


def test_actionable_query_and_limit():
    assert [x["name"] for x in de.actionable(_snap(), query="공개")] == ["공개 범위"]
    assert [x["name"] for x in de.actionable(_snap(), query="삭제 하기")] == ["삭제 하기 확인"]
    assert len(de.actionable(_snap(), limit=2)) == 2


def test_step_for():
    assert de.step_for({"type": "Edit", "name": "제목", "id": "ed1"}, "T") == {"op": "bg_type", "title": "T", "name": "제목", "text": "", "id": "ed1"}
    assert de.step_for({"type": "ComboBox", "name": "공개 범위", "id": ""}, "T")["op"] == "bg_type"
    assert de.step_for({"type": "Button", "name": "저장", "id": ""}, "T") == {"op": "bg_click", "title": "T", "name": "저장"}


def test_draft_steps_missing_and_problems():
    r = de.draft_steps(_snap(), "Studio", ["콘텐츠", "없는것", "삭제 하기"])
    assert [s["name"] for s in r["steps"]] == ["콘텐츠", "삭제 하기 확인"]
    assert r["missing"] == ["없는것"]
    assert any("사용자 확인" in p for p in r["problems"])                          # 삭제 포함 → user_ok 필요
    assert de.draft_steps(_snap(), "Studio", ["콘텐츠"])["problems"] == []
    assert de.draft_steps(_snap(), "Studio", [])["steps"] == []


def test_lazy_imports_used_by_cli_exist():
    """main() 이 지연 import 하는 이름이 실제로 있는지(단위 테스트가 놓치기 쉬운 ImportError 방지)."""
    import action_backend
    import bg_backend
    assert hasattr(action_backend, "SafetyStop")
    assert hasattr(bg_backend, "uia_snapshot") and hasattr(bg_backend, "check_stop_ui")
