import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import approved_publish as ap  # noqa: E402


def _clip(**kw):
    e = {"id": "c1", "kind": "naver_clip_upload", "mode": "draft", "title": "[TEST] x", "spec": {"title": "[TEST] x"}}
    return {**e, **kw}


def test_safe_test_auto_runs(tmp_path):
    assert ap.is_safe_auto_test(_clip())
    assert ap.is_safe_auto_test({"kind": "blogger", "mode": "draft", "title": "[TEST] b"})
    assert ap.is_safe_auto_test({"kind": "blogger_delete", "expected_title": "[TEST] b", "target_mode": "draft"})
    rec = ap.approve_auto_test(_clip(), approvals_dir=tmp_path)
    assert rec["via"] == "auto_test"


@pytest.mark.parametrize("e", [
    _clip(mode="live"), _clip(mode=None), {"kind": "blogger", "title": "[TEST] b", "mode": "live"},
    {"kind": "econ_youtube", "title": "[TEST] y", "visibility_first": "unlisted"},
    {"kind": "econ_youtube", "title": "[TEST] y", "visibility_first": "public"},
    {"kind": "youtube_visibility", "title": "[TEST] y", "visibility": "private"},
    {"kind": "blogger_delete", "expected_title": "[TEST] b", "target_mode": "live"},
    {"kind": "blogger_delete", "expected_title": "실글", "target_mode": "draft"},
])
def test_live_never_auto_runs(e, tmp_path):
    assert not ap.is_safe_auto_test(e)
    with pytest.raises(PermissionError):
        ap.approve_auto_test({"id": "x", **e}, approvals_dir=tmp_path)


def test_real_title_never_auto_runs():
    assert not ap.is_safe_auto_test(_clip(title="실제 제목", spec={"title": "실제 제목"}))
    assert not ap.is_safe_auto_test(_clip(spec={"title": "실제 제목"}))
    assert not ap.is_safe_auto_test(_clip(title="x [TEST]"))
