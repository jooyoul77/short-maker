"""#234 앵커 힘 강화 랩 — 모델·네트워크 없이(ffmpeg CLI 만) 도는 신호 처리 검사."""
import pytest

pytest.importorskip("numpy")

from studio.tools import anchor_power_lab as lab  # noqa: E402

NAMES = ["a trim_cut", "b last_voiced", "c stretch A", "d stretch B", "e span_of",
         "f insert_sil", "g assemble_variant", "h one_variable_diff"]


@pytest.fixture(scope="module")
def checks(tmp_path_factory):
    return lab.selftest_checks(tmp_path_factory.mktemp("apl"))


@pytest.mark.parametrize("name", NAMES)
def test_selftest_item(checks, name):
    ok, msg = checks[name]
    assert ok, msg


def test_trim_filter_matches_lock_lab():
    from studio.tools import anchor_v2_lock_lab as lock
    assert lab.TRIM_FILTER == lock.TRIM_FILTER


def test_splice_outside_window_untouched_and_diff_zero():
    import numpy as np
    x = np.sin(np.arange(lab.SR) / 10.0) * 0.3
    s, e = 8000, 12000
    new = np.sin(np.arange(5000) / 7.0) * 0.3
    y = lab.splice(x, s, e, new)
    d = lab.one_variable_diff("A", x, y, [(s, e, len(new))])
    assert d["ok"] and d["max_outside"] == 0.0
    assert len(y) == len(x) + len(new) - (e - s)
