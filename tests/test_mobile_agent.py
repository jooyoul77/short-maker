import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import mobile_agent as m  # noqa: E402


def test_key_whitelist():
    for bad in ("POWER", "KEYCODE_ENTER", "CALL", "x; rm"):
        with pytest.raises(ValueError):
            m.key(bad)


def test_key_allowed(monkeypatch):
    seen = []
    monkeypatch.setattr(m, "_adb", lambda a, **k: (seen.append(a), (0, ""))[1])
    assert m.key("home") and m.key("KEYCODE_BACK")
    assert seen[0][-1] == "KEYCODE_HOME"


def test_open_url_rejects_unsafe():
    for bad in ("file:///x", "https://a.com/x;reboot", "javascript:alert(1)", "https://a b"):
        with pytest.raises(ValueError):
            m.open_url(bad)


def test_open_url_ok(monkeypatch):
    seen = []
    monkeypatch.setattr(m, "_adb", lambda a, **k: (seen.append(a), (0, ""))[1])
    assert m.open_url("https://litt.ly/livingpick26")
    assert "android.intent.action.VIEW" in seen[0]


def test_parse_status():
    s = m.parse_status("level: 87\n  status: 2", "Physical size: 1440x3040", "mWakefulness=Awake")
    assert s == {"battery": 87, "charging": True, "resolution": "1440x3040", "screen_on": True}


def test_parse_ui_and_find():
    xml = ('<hierarchy><node text="[35] 위닉스 건조기 HS3E400-NEK" content-desc="" class="android.widget.TextView" '
           'clickable="true" bounds="[10,20][110,60]"/><node text="" content-desc="" bounds="[0,0][1,1]"/></hierarchy>')
    items = m.parse_ui(xml)
    assert len(items) == 1 and items[0]["center"] == [60, 40]
    assert m.find_text(items, "HS3E400-NEK") and not m.find_text(items, "없음")
