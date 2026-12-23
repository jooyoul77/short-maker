import argparse
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Test" / "adb_point_helper"))
import deploy_apk  # noqa: E402


def _args(install=False, serial=""):
    return argparse.Namespace(apk="x.apk", package="com.a", serial=serial, install=install)


def test_dry_run_without_adb():
    s = deploy_apk.run(_args(), adb_exists=False, cfg={})
    assert s["ok"] and s["mode"] == "dry-run" and s["steps"]


def test_install_without_adb_fails():
    assert not deploy_apk.run(_args(install=True), adb_exists=False, cfg={})["ok"]


def test_fold7_blocked():
    def fake(a, serial="", timeout=15):
        out = "List of devices attached\nR5ABC\tdevice\n" if a == ["devices"] else "SM-F966N\n"
        return SimpleNamespace(stdout=out, stderr="", returncode=0)
    for inst in (False, True):
        s = deploy_apk.run(_args(install=inst), adb=fake, adb_exists=True, cfg={})
        assert not s["ok"] and s["blocked"]


def test_blocked_reason_hard_list():
    assert deploy_apk.blocked_reason("Galaxy Z Fold7", "", {"blocked_models": []})
    assert not deploy_apk.blocked_reason("SM-A135", "S1", {})
