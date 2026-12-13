import socket
import time

import pytest

import tray


def test_import_has_no_side_effects():
    assert tray.MENU_LABELS
    assert not tray.LOCK.exists() or tray.read_lock(tray.LOCK) is not None  # 락은 import 가 만들지 않는다
    assert tray._children == {}
    assert tray._icon is None


def test_child_commands():
    c = tray.child_commands("PY", tray.BASE)
    assert c["collector"] == ["PY", "collector.py", "--loop", "60"]
    d = c["dashboard"]
    assert d[1:6] == ["-m", "streamlit", "run", "app.py", "--server.address"]
    for want in ("127.0.0.1", "8501", "--server.headless", "true"):
        assert want in d
    assert "app.py" in d and not any("\\" in a or "/" in a for a in d[1:])


def test_is_port_open():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    port = s.getsockname()[1]
    assert tray.is_port_open("127.0.0.1", port) is True
    s.close()
    assert tray.is_port_open("127.0.0.1", port) is False


def test_single_instance(tmp_path):
    lock = tmp_path / "d" / "tray.lock"
    assert tray.acquire_single_instance(lock, 111) is True
    assert tray.acquire_single_instance(lock, 222, alive=lambda p: True) is False
    assert tray.acquire_single_instance(lock, 222, alive=lambda p: False) is True
    assert tray.read_lock(lock) == 222


def test_stray_collectors():
    base = tray.BASE
    procs = [
        (10, ["py", str(base / "collector.py"), "--loop", "60"]),
        (11, ["py", str(base / "collector.py"), "--loop", "60"]),
        (12, ["py", r"C:\other\collector.py", "--loop", "60"]),
        (13, ["py", str(base / "collector.py"), "--once"]),
        (14, ["py", str(base / "app.py"), "--loop", "60"]),
    ]
    import os
    procs.append((os.getpid(), ["py", str(base / "collector.py"), "--loop", "60"]))
    assert tray.stray_collectors(procs, base) == [10, 11]


def test_icon_image():
    pytest.importorskip("PIL")
    assert tray.make_icon_image().size == (64, 64)


def test_menu():
    pytest.importorskip("pystray")
    assert tray.MENU_LABELS == ["대시보드 열기", "지금 즉시 수집", "재시작", "종료"]
    m = tray.build_menu(lambda: 0, lambda: 0, lambda: 0, lambda: 0)
    items = list(m.items)
    assert len(items) == 4
    assert items[0].default is True
    assert [i.text for i in items] == tray.MENU_LABELS


def test_wait_health_closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    t = time.monotonic()
    assert tray.wait_health(f"http://127.0.0.1:{port}/x", timeout_sec=1, interval=0.2) is False
    assert time.monotonic() - t < 4


def test_log_masks_secrets(tmp_path, monkeypatch):
    import util
    seen = []
    monkeypatch.setattr(tray, "_setup_log", lambda: None)
    monkeypatch.setattr(tray._log, "info", lambda m: seen.append(m))
    tray.log("api_key=sk-ABCDEF1234567890ABCDEF1234567890")
    assert seen and "ABCDEF1234567890" not in seen[0]
    assert util.mask_secrets("api_key=sk-ABCDEF1234567890ABCDEF1234567890") == seen[0]


def test_request_stop(tmp_path):
    p = tmp_path / "x" / "tray.stop"
    assert tray.stop_requested(p) is False
    tray.request_stop(p)
    assert tray.stop_requested(p) is True


def test_stop_cli_without_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(tray, "LOCK", tmp_path / "tray.lock")
    monkeypatch.setattr(tray, "STOP", tmp_path / "tray.stop")
    assert tray.stop_running(tmp_path / "tray.lock", tmp_path / "tray.stop") == 1
    assert tray.main(["--stop"]) == 1
    assert not (tmp_path / "tray.stop").exists()
