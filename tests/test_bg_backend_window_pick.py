"""피클 창 입력 실패 원인: 제목에 '피클'이 든 텔레그램 방 창을 먼저 잡았다. 정확히 같은 제목을 우선한다."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Test" / "gui_agent_v1"))
import bg_backend as bg  # noqa: E402


def _stub(titles):
    wins = [{"title": t, "pid": 100 + i, "window_id": 200 + i} for i, t in enumerate(titles)]
    return SimpleNamespace(cua=SimpleNamespace(call=lambda name, a: {"windows": wins}), pid=None, wid=None)


def test_exact_title_wins_over_earlier_partial_match():
    st = _stub(["🤝 피클↔클로 (1849)", "피클"])
    w = bg.BgBackend._win(st, {"title": "피클"})
    assert w["title"] == "피클" and st.pid == 101 and st.wid == 201


def test_partial_match_still_used_when_no_exact_title():
    st = _stub(["메모장", "피클 - 새 대화"])
    assert bg.BgBackend._win(st, {"title": "피클"})["title"] == "피클 - 새 대화"
