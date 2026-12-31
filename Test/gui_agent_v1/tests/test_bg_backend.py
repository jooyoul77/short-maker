import sys
from pathlib import Path
import pytest
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import action_backend as ab, bg_backend as bg

TREE = {"snapshot_id": "s1", "tree_markdown": '  - [7] Button "7" [id=num7Button actions=[invoke]]\n  - [25] Button "일치" [id=equalButton actions=[invoke]]\n'}


def test_exact_edit_skips_zero_rect_listitem():
    st = {"snapshot_id": "s1", "tree_markdown": '  - [3] ListItem "메시지 보내기" [rect=[0,0,0,0]]\n  - [9] Edit "메시지 보내기" [rect=[10,10,200,50]]\n'}
    b = bg.BgBackend.__new__(bg.BgBackend)
    assert b._token(st, {"name": "메시지 보내기", "exact": True, "role": "Edit"}) == "s1:9"


def mk():
    b = bg.BgBackend.__new__(bg.BgBackend); b.fallbacks = 0; b.lite = None; return b


def test_token_by_id_and_name():
    b = mk()
    assert b._token(TREE, {"id": "equalButton"}) == "s1:25"
    assert b._token(TREE, {"name": "7"}) == "s1:7"
    assert b._token(TREE, {"name": "없음"}) is None


def test_bg_ops_registered_and_safe():
    assert all(o in ab.OPS for o in bg.BG_OPS)
    with pytest.raises(ab.SafetyStop):
        mk().execute({"op": "bg_type", "title": "x", "text": "결제하기"})


def test_stop_ui_blocks_login_captcha():
    snap = {"elements": [{"type": "TextControl", "name": "캡차를 풀어주세요", "id": "", "rect": [0, 0, 1, 1]}]}
    with pytest.raises(ab.SafetyStop):
        bg.check_stop_ui(snap)


def test_lite_rejects_bg_op():
    l = ab.LiteSendInputBackend.__new__(ab.LiteSendInputBackend)
    with pytest.raises(ab.StepFailed):
        l.execute({"op": "bg_click", "title": "a", "id": "b"})


def test_auto_falls_back_to_lite(monkeypatch):
    monkeypatch.setattr(bg, "CUA_EXE", None)
    monkeypatch.setattr(ab, "LiteSendInputBackend", lambda: "LITE")
    assert ab._bg_factory() == "LITE"


def test_bg_expect_searches_all_elements_not_first_60(monkeypatch):
    """긴 화면에서 61번째 이후 요소도 찾아야 한다(wait_for/bg_expect). bg_read 목록 모드는 60개 제한 유지."""
    els = [{"type": "TextControl", "name": f"항목{i}", "id": "", "rect": [0, 0, 1, 1]} for i in range(200)]
    snap = {"found": True, "title": "t", "elements": els, "walk_s": 0.0}
    monkeypatch.setattr(bg, "uia_snapshot", lambda title, timeout=20: snap)
    b = bg.BgBackend.__new__(bg.BgBackend)
    assert b._bg_expect({"title": "t", "any": ["항목150"]})                       # 60개 뒤의 요소
    assert len(b._bg_read({"title": "t"})["names"]) == 60                        # 목록 읽기는 60개 유지
    import pytest
    with pytest.raises(ab.StepFailed):
        b._bg_expect({"title": "t", "any": ["없는글자"]})


def test_assets_root_env_override(monkeypatch, tmp_path):
    import importlib
    monkeypatch.delenv("DIVE_ASSETS_ROOT", raising=False)
    default = ab.assets_root()
    assert default == Path(ab.__file__).resolve().parents[1]
    monkeypatch.setenv("DIVE_ASSETS_ROOT", str(tmp_path))
    assert ab.assets_root() == tmp_path
    b2 = importlib.reload(bg)
    try:
        assert b2.GUI == tmp_path / "gui_engines"
    finally:
        monkeypatch.delenv("DIVE_ASSETS_ROOT", raising=False)
        importlib.reload(bg)


def test_bg_click_physical_focuses_then_clicks_center(monkeypatch):
    snap = {"found": True, "title": "t", "elements": [
        {"type": "ButtonControl", "name": "더보기", "id": "", "rect": [100, 200, 140, 240]}], "walk_s": 0.0}
    monkeypatch.setattr(bg, "uia_snapshot", lambda title, timeout=20: snap)
    monkeypatch.setattr(bg, "check_stop_ui", lambda s: None)

    class Lite:
        def __init__(self):
            self.calls = []

        def execute(self, act):
            self.calls.append(act)
            return {}

    class Cua:
        def call(self, *a, **k):
            raise AssertionError("physical 모드에서는 Cua 를 쓰면 안 된다")

    b = bg.BgBackend.__new__(bg.BgBackend)
    b.cua, b.pid, b.wid, b.fallbacks = Cua(), None, None, 0
    lite = Lite()
    b.lite = lite
    r = b._bg_click({"title": "t", "name": "더보기", "physical": True, "allow_physical": True})
    assert r["via"] == "physical" and r["target"] == "더보기"
    assert lite.calls[0] == {"op": "focus", "title": "t"}
    assert lite.calls[1] == {"op": "require_focus", "title": "t"}
    assert lite.calls[2] == {"op": "click", "x": 120, "y": 220}
    with pytest.raises(ab.StepFailed):                                           # allow_physical 없으면 거부
        b._bg_click({"title": "t", "name": "더보기", "physical": True})
    assert len(lite.calls) == 3


def test_bg_click_physical_aborts_when_element_moves(monkeypatch):
    """클릭 직전 두 번 읽은 좌표가 다르면(창이 움직이는 중) 클릭하지 않는다."""
    monkeypatch.setattr(bg.time, "sleep", lambda s: None)
    monkeypatch.setattr(bg, "check_stop_ui", lambda s: None)
    rects = iter([[100, 200, 140, 240], [100, 260, 140, 300]] + [[100, 300, 140, 340]] * 10)

    def snap(title, timeout=20):
        return {"found": True, "title": "t", "walk_s": 0.0, "elements": [
            {"type": "ButtonControl", "name": "더보기", "id": "", "rect": next(rects)}]}
    monkeypatch.setattr(bg, "uia_snapshot", snap)

    class Lite:
        def __init__(self):
            self.calls = []

        def execute(self, act):
            self.calls.append(act)
            return {}
    b = bg.BgBackend.__new__(bg.BgBackend)
    b.cua, b.pid, b.wid, b.fallbacks = None, None, None, 0
    b.lite = Lite()
    with pytest.raises(ab.StepFailed):
        b._bg_click({"title": "t", "name": "더보기", "physical": True, "allow_physical": True})
    assert not any(c.get("op") == "click" for c in b.lite.calls)


def test_click_point_offsets_tiny_rects():
    import dive_ext as dx
    assert dx.click_point([100, 200, 140, 240]) == (120, 220)
    assert dx.click_point([399, 686, 400, 687]) == (403, 690)             # 1x1 점 좌표는 안쪽으로 4px


def test_bg_click_physical_uses_click_point_for_tiny_checkbox(monkeypatch):
    monkeypatch.setattr(bg.time, "sleep", lambda s: None)
    monkeypatch.setattr(bg, "check_stop_ui", lambda s: None)
    snap = {"found": True, "title": "t", "walk_s": 0.0, "elements": [
        {"type": "CheckBoxControl", "name": "항목 선택", "id": "", "rect": [399, 686, 400, 687]}]}
    monkeypatch.setattr(bg, "uia_snapshot", lambda title, timeout=20: snap)

    class Lite:
        def __init__(self):
            self.calls = []

        def execute(self, act):
            self.calls.append(act)
            return {}
    b = bg.BgBackend.__new__(bg.BgBackend)
    b.cua, b.pid, b.wid, b.fallbacks = None, None, None, 0
    b.lite = Lite()
    b._bg_click({"title": "t", "name": "항목 선택", "physical": True, "allow_physical": True})
    assert b.lite.calls[-1] == {"op": "click", "x": 403, "y": 690}
