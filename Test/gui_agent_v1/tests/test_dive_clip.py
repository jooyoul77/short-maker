"""계약 테스트: 클립 초안 일괄 삭제 스킬(dive_clip). 구현자는 이 파일을 수정하지 않는다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import dive_clip as dc  # noqa: E402


def E(t, n, rect):
    return {"type": t, "name": n, "id": "", "rect": rect}


def page(rows, selected=0, dialog=False):
    """rows: [(제목, 상태)] 위에서 아래 순. 행 높이 100, 첫 행 y=500."""
    els = []
    for i, (name, st) in enumerate(rows):
        y = 500 + i * 100
        els += [E("CheckBoxControl", "항목 선택", [399, y, 400, y + 1]), E("ButtonControl", f"0:10 {name}", [428, y - 20, 668, y + 50]),
                E("ButtonControl", st, [881, y, 900, y + 20])]
    if selected:
        els.append(E("TextControl", f"{selected}개 선택됨", [388, 400, 460, 420]))
    els.append(E("ButtonControl", "삭제", [636, 438, 680, 460]))
    if dialog:
        els += [E("TextControl", "클립을 삭제할까요?", [623, 707, 700, 727]), E("ButtonControl", "취소", [547, 782, 600, 800]),
                E("ButtonControl", "삭제", [687, 782, 740, 800])]
    return els


def test_rows_status_pairs_by_row():
    r = dc.rows_status(page([("a.mp4", "초안"), ("b", "공개")]))
    assert r == [("0:10 a.mp4", "초안"), ("0:10 b", "공개")]


def test_selected_count_and_dialog():
    assert dc.selected_count(page([("a", "초안")], selected=3)) == 3
    assert dc.selected_count(page([("a", "초안")])) == 0
    assert dc.dialog_open(page([("a", "초안")], dialog=True)) is True
    assert dc.dialog_open(page([("a", "초안")])) is False


class Sim:
    """목록 시뮬레이터: 체크박스 클릭 → 선택됨, 툴바 삭제 → 확인창, 확인창 삭제 → 행 제거."""
    def __init__(self, rows, break_select=False):
        self.rows, self.sel, self.dlg, self.clicks, self.break_select = list(rows), 0, False, [], break_select

    def snapshot(self):
        return page(self.rows, selected=self.sel, dialog=self.dlg)

    def click(self, x, y):
        self.clicks.append((x, y))
        if self.dlg and (x, y) == (713, 791):                    # 확인창 삭제 버튼 중앙
            self.rows.pop(0); self.sel = 0; self.dlg = False
        elif (x, y) == (403, 504):                               # 첫 행 체크박스(+4,+4)
            self.sel = 0 if self.break_select else 1
        elif (x, y) == (658, 449) and self.sel:                  # 툴바 삭제 중앙
            self.dlg = True


def test_delete_drafts_stops_at_first_non_draft():
    sim = Sim([("t1", "초안"), ("t2", "초안"), ("keep", "공개"), ("keep2", "공개")])
    r = dc.delete_drafts(sim.snapshot, sim.click, sleep=lambda s: None, limit=10, user_ok=True)
    assert r["deleted"] == ["0:10 t1", "0:10 t2"] and r["stopped"] == "first_not_draft"
    assert [n for n, _ in dc.rows_status(sim.snapshot())] == ["0:10 keep", "0:10 keep2"]


def test_delete_drafts_limit_and_abort_paths():
    sim = Sim([(f"t{i}", "초안") for i in range(5)])
    r = dc.delete_drafts(sim.snapshot, sim.click, sleep=lambda s: None, limit=2, user_ok=True)
    assert len(r["deleted"]) == 2 and r["stopped"] == "limit"
    bad = Sim([("t1", "초안")], break_select=True)
    r2 = dc.delete_drafts(bad.snapshot, bad.click, sleep=lambda s: None, limit=3, user_ok=True)
    assert r2["deleted"] == [] and r2["stopped"] == "select_failed"
    assert dc.delete_drafts(lambda: [], lambda x, y: None, sleep=lambda s: None, user_ok=True)["stopped"] == "no_rows"


def test_delete_drafts_requires_user_ok():
    sim = Sim([("t1", "초안")])
    r = dc.delete_drafts(sim.snapshot, sim.click, sleep=lambda s: None, user_ok=False)
    assert r["deleted"] == [] and r["stopped"] == "need_user_ok" and sim.clicks == []
