import sys
from pathlib import Path
import pytest
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import action_backend as ab, bg_backend as bg

TREE = {"snapshot_id": "s1", "tree_markdown": '  - [7] Button "7" [id=num7Button actions=[invoke]]\n  - [25] Button "일치" [id=equalButton actions=[invoke]]\n'}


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
