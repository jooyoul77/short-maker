"""계약 테스트: docs/specs/dive_shot.md. 구현자는 이 파일을 수정하지 않는다."""
import base64
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import dive_shot as dsh  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\nfake"


class FakeClient:
    def __init__(self, wins, state=None, boom=False):
        self.wins, self.state, self.boom = wins, state, boom
        self.calls = []

    def call(self, name, args):
        self.calls.append((name, args))
        if self.boom:
            raise RuntimeError("cua died")
        if name == "list_windows":
            return {"windows": self.wins}
        return self.state


def _state(b64=None):
    s = {"screenshot_width": 800, "screenshot_height": 600}
    if b64 is not None:
        s["screenshot_png_b64"] = b64
    return s


WINS = [{"title": "피클↔클로 (1849)", "pid": 1, "window_id": 11}, {"title": "피클", "pid": 2, "window_id": 22},
        {"title": "메모장", "pid": 3, "window_id": 33}]


def test_pick_window_prefers_exact():
    assert dsh.pick_window(WINS, "피클")["window_id"] == 22
    assert dsh.pick_window(WINS, "클로")["window_id"] == 11
    assert dsh.pick_window(WINS, "  피클 ")["window_id"] == 22
    assert dsh.pick_window(WINS, "없는창") is None
    assert dsh.pick_window([], "피클") is None


def test_shot_window_saves_png(tmp_path):
    c = FakeClient(WINS, _state(base64.b64encode(PNG).decode()))
    r = dsh.shot_window("메모장", tmp_path / "s", client=c, now=lambda: 1700000000.9)
    assert r["ok"] is True and r["width"] == 800 and r["height"] == 600 and r["title"] == "메모장"
    p = Path(r["path"])
    assert p.name == "shot_1700000000.png" and p.read_bytes() == PNG
    name, args = c.calls[-1]
    assert name == "get_window_state" and args["pid"] == 3 and args["window_id"] == 33 and args["include_screenshot"] is True


def test_shot_window_errors(tmp_path):
    assert dsh.shot_window("없는창", tmp_path, client=FakeClient(WINS))["error"] == "window_not_found"
    assert dsh.shot_window("메모장", tmp_path, client=FakeClient(WINS, _state()))["error"] == "no_screenshot"
    assert dsh.shot_window("메모장", tmp_path, client=FakeClient(WINS, _state("")))["error"] == "no_screenshot"
    r = dsh.shot_window("메모장", tmp_path, client=FakeClient(WINS, boom=True))
    assert r["ok"] is False and r["error"] == "cua_error" and "cua died" in r["detail"]


def test_list_windows_as_plain_list(tmp_path):
    class C(FakeClient):
        def call(self, name, args):
            if name == "list_windows":
                return self.wins
            return self.state
    r = dsh.shot_window("메모장", tmp_path, client=C(WINS, _state(base64.b64encode(PNG).decode())))
    assert r["ok"] is True
