import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio import comfy_ondemand as c
import diag_snapshot as d


def run(tmp_path, now, **kw):
    killed = []
    r = c.idle_shutdown(now, stamp=tmp_path / "s.json", limit_min=10, force=True,
                        up=kw.get("up", lambda: True), busy=kw.get("busy", lambda: False),
                        kill=lambda: killed.append(1), free=lambda: None)
    return r, killed


def test_disabled_by_default(monkeypatch, tmp_path):
    monkeypatch.delenv("COMFY_ONDEMAND", raising=False)
    assert c.idle_shutdown(1e9, stamp=tmp_path / "s.json") == "off"


def test_idle_flow(tmp_path):
    s = tmp_path / "s.json"
    assert run(tmp_path, 1000, up=lambda: False)[0] == "down"
    assert run(tmp_path, 1000)[0] == "arming"            # 기록 없음 -> 지금부터 계산
    assert run(tmp_path, 1000 + 599)[0] == "active"
    r, k = run(tmp_path, 1000 + 601)
    assert r == "stopped" and k == [1]
    c.touch(s, 5000)
    r, k = run(tmp_path, 5000 + 9999, busy=lambda: True)  # 큐 작업 중이면 종료 안 함 + 시각 갱신
    assert r == "busy" and k == [] and c.last_used(s) == 5000 + 9999


def test_diag_label():
    assert "ON_DEMAND" in d.alive_label("ComfyUI", False)
    assert d.alive_label("studio.worker", False) == "꺼짐"
