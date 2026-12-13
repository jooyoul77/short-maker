from pathlib import Path

B = Path(__file__).resolve().parents[1]


def _t(n):
    return (B / n).read_text(encoding="utf-8")


def test_ps1_contract():
    s = _t("install_control_tower_task.ps1")
    for w in ("control-tower-mvp", "-AtLogOn", "-User $who", "IgnoreNew", "TimeSpan]::Zero",
              "ExecutionTimeLimit", "done OK", "wscript.exe"):
        assert w in s
    assert "schtasks" not in s


def test_vbs_contract():
    s = _t("control_tower_hidden.vbs")
    for w in ("pythonw", "tray.py", ", 0, True", "WScript.Quit"):
        assert w in s


def test_readme():
    s = _t("README.md")
    for w in ("install_control_tower_task.ps1", "control-tower-mvp", "Unregister-ScheduledTask"):
        assert w in s


def test_requirements():
    s = _t("requirements.txt")
    assert "pystray" in s and "Pillow" in s
