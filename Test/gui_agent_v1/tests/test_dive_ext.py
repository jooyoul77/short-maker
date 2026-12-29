"""계약 테스트: docs/specs/dive_improvements.md. 구현자는 이 파일을 수정하지 않는다."""
import sys
from pathlib import Path
import pytest
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import action_backend as ab, bg_backend as bg
import dive_ext as dx


# ---- A ----
def test_user_active_without_baseline():
    assert dx.user_active(9500, None, 10000, 3000) is True     # 0.5초 전 입력
    assert dx.user_active(5000, None, 10000, 3000) is False    # 5초 전


def test_user_active_ignores_own_input():
    assert dx.user_active(9900, 9900, 10000, 3000) is False    # 마지막 입력이 우리 것(baseline 과 동일)
    assert dx.user_active(9800, 9900, 10000, 3000) is False    # baseline 보다 오래됨
    assert dx.user_active(9950, 9900, 10000, 3000) is True     # 우리 입력 뒤 새 입력
    assert dx.user_active(9950, 9900, 20000, 3000) is False    # 새 입력이지만 충분히 오래됨


def make_clock(last_inputs):
    st = {"now": 100000, "i": 0, "slept": []}
    def now(): return st["now"]
    def last():
        v = last_inputs[min(st["i"], len(last_inputs) - 1)]
        return v if v is not None else st["now"] - 99999
    def sleep(s): st["now"] += int(s * 1000); st["i"] += 1; st["slept"].append(s)
    return now, last, sleep, st


def test_ensure_user_idle_returns_when_idle():
    now, last, sleep, st = make_clock([None])
    assert dx.ensure_user_idle(last, now, sleep, None, 3.0, 10.0) == 0.0
    assert st["slept"] == []


def test_ensure_user_idle_waits_then_ok():
    now, last, sleep, st = make_clock([99800, 99800, 99800, 99800, 99800, 99800, 99800, 99800])  # 0.2초 전 입력 후 더 이상 없음
    waited = dx.ensure_user_idle(last, now, sleep, None, 3.0, 20.0)
    assert 2.0 <= waited <= 4.0


def test_ensure_user_idle_timeout():
    st = {"now": 100000}
    def now(): return st["now"]
    def last(): return st["now"] - 100       # 계속 입력 중
    def sleep(s): st["now"] += int(s * 1000)
    with pytest.raises(dx.UserBusy):
        dx.ensure_user_idle(last, now, sleep, None, 3.0, 5.0)


# ---- B ----
def test_fallback_allowed():
    assert dx.fallback_allowed({}, {}) is False
    assert dx.fallback_allowed({"allow_physical": True}, {}) is True
    assert dx.fallback_allowed({"allow_physical": "yes"}, {}) is False
    assert dx.fallback_allowed({}, {"GUI_AGENT_BG_PHYSICAL_FALLBACK": "1"}) is True
    assert dx.fallback_allowed({}, {"GUI_AGENT_BG_PHYSICAL_FALLBACK": "0"}) is False


class FakeLite:
    def __init__(self): self.calls = []
    def execute(self, a): self.calls.append(a); return {}


def mk_bg(monkeypatch):
    b = bg.BgBackend.__new__(bg.BgBackend)
    b.fallbacks = 0; b.pid = b.wid = None; b.lite = FakeLite(); b.cua = None
    monkeypatch.setattr(bg, "uia_snapshot", lambda t: {"found": True, "walk_s": 0, "elements": [
        {"id": "force", "name": "다시", "type": "ButtonControl", "rect": [0, 0, 10, 10]}]})
    def boom(s): raise bg.BgUnavailable("cua down")
    b._tree = boom
    return b


def test_bg_click_denies_physical_fallback_by_default(monkeypatch):
    monkeypatch.delenv("GUI_AGENT_BG_PHYSICAL_FALLBACK", raising=False)
    b = mk_bg(monkeypatch)
    with pytest.raises(ab.StepFailed):
        b.execute({"op": "bg_click", "title": "x", "id": "force"})
    assert b.lite.calls == [] and b.fallbacks == 0


def test_bg_click_allows_fallback_when_opted_in(monkeypatch):
    monkeypatch.delenv("GUI_AGENT_BG_PHYSICAL_FALLBACK", raising=False)
    b = mk_bg(monkeypatch)
    r = b.execute({"op": "bg_click", "title": "x", "id": "force", "allow_physical": True})
    assert r["via"] == "lite_sendinput" and b.fallbacks == 1
    assert b.lite.calls and b.lite.calls[0]["op"] == "click"


# ---- C ----
def test_vk_extra():
    v = dx.VK_EXTRA
    for k, code in {"delete": 0x2E, "end": 0x23, "home": 0x24, "f5": 0x74, "f1": 0x70, "f12": 0x7B, "r": 0x52, "1": 0x31,
                    "0": 0x30, "pgdn": 0x22, "pgup": 0x21, "space": 0x20, "backspace": 0x08, "left": 0x25, "down": 0x28,
                    "ctrl": 0x11, "n": 0x4E}.items():
        assert v[k] == code, k


def test_wheel_delta():
    assert dx.wheel_delta(-3) == -360 and dx.wheel_delta(2) == 240
    with pytest.raises(ValueError):
        dx.wheel_delta(0)
    for bad in (1.5, "1", True, None):
        with pytest.raises(TypeError):
            dx.wheel_delta(bad)


def test_scroll_op_registered():
    assert "scroll" in ab.OPS


# ---- D ----
def test_chrome_open_steps():
    s = dx.chrome_open_steps("chrome://extensions")
    assert s[0] == {"op": "hotkey", "keys": ["ctrl", "t"]}
    assert {"op": "type", "text": "chrome://extensions"} in s
    assert s[-1] == {"op": "press", "key": "enter"}
    assert dx.chrome_open_steps("chrome://x", new_window=True)[0]["keys"] == ["ctrl", "n"]
    with pytest.raises(ValueError):
        dx.chrome_open_steps("")


def test_extension_reload_steps():
    eid = "mkombgdfkbgmbobanochpbnoofoecafc"
    s = dx.extension_reload_steps(eid)
    assert {"op": "type", "text": f"chrome-extension://{eid}/popup.html?run=reload"} in s
    for bad in ("", "short", "Z" * 32, "q" * 32):
        with pytest.raises(ValueError):
            dx.extension_reload_steps(bad)


def test_title_matches():
    assert dx.title_matches("chrome-extension://x/popup.html - Chrome", "popup.html|줍줍")
    assert dx.title_matches("네이버페이 줍줍 설정 - Chrome", "popup.html|줍줍")
    assert dx.title_matches("POPUP.HTML - Chrome", "popup.html")
    assert not dx.title_matches("Claude Code - Chrome", "popup.html|줍줍")
    assert not dx.title_matches("anything", "")
    assert not dx.title_matches("anything", "|")
    assert dx.title_matches("anything", "|any")
