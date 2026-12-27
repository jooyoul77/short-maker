import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blogger_ops_adapter as a  # noqa: E402

PID = "123456789012"


def test_dry_run_default_no_client_call():
    c = MagicMock()
    assert a.update(PID, "<p>x</p>", PID)["dry_run"] is True
    assert a.delete(PID, PID)["dry_run"] is True
    c.update.assert_not_called()


def test_update_apply():
    c = MagicMock()
    a.update(PID, "<p>x</p>", PID, dry_run=False, client=c)
    c.update.assert_called_once_with(PID, "<p>x</p>")


def test_delete_apply():
    c = MagicMock()
    a.delete(PID, PID, dry_run=False, client=c)
    c.delete.assert_called_once_with(PID)


def test_create_apply(tmp_path):
    d = tmp_path / "draft1.html"
    d.write_text("<p>hi</p>", encoding="utf-8")
    c = MagicMock()
    a.create_post(str(d), "draft1", dry_run=False, client=c)
    c.insert.assert_called_once_with("<p>hi</p>")


def test_confirm_mismatch_blocked(tmp_path):
    c = MagicMock()
    with pytest.raises(ValueError):
        a.update(PID, "<p>x</p>", "999999999", dry_run=False, client=c)
    with pytest.raises(ValueError):
        a.delete(PID, "", dry_run=False, client=c)
    d = tmp_path / "d.html"
    d.write_text("<p>x</p>", encoding="utf-8")
    with pytest.raises(ValueError):
        a.create_post(str(d), "other", dry_run=False, client=c)
    assert not (c.update.called or c.delete.called or c.insert.called)


def test_apply_without_client_blocked():
    with pytest.raises(ValueError):
        a.delete(PID, PID, dry_run=False)
