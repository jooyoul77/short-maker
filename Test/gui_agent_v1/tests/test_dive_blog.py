"""계약 테스트: 네이버 블로그 글쓰기(이름 기반, 좌표 불사용). 구현자는 이 파일을 수정하지 않는다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import dive_blog as db  # noqa: E402


def E(t, n, rect):
    return {"type": t, "name": n, "id": "", "rect": rect}


def editor(count=5, empty=True):
    return [E("ButtonControl", "저장", [1155, 303, 1192, 333]), E("ButtonControl", f"임시저장된 글 보기, {count}개", [1191, 303, 1226, 333]),
            E("ButtonControl", "발행", [1231, 303, 1301, 333]), E("TextControl", "발행", [1245, 312, 1267, 325]),
            E("TextControl", "제목" if empty else "[T] x", [241, 529, 484, 562]),
            E("TextControl", "글감과 함께 나의 일상을 기록해보세요!" if empty else "b", [241, 652, 337, 667])]


def test_find_and_save_count():
    els = editor(7)
    assert db.find(els, "ButtonControl", "저장")["rect"] == [1155, 303, 1192, 333]
    assert db.find(els, "ButtonControl", "없음") is None
    assert db.save_count(els) == 7 and db.save_count([]) is None


class Sim:
    def __init__(self, bump=True):
        self.count, self.clicks, self.pastes, self.bump = 5, [], [], bump

    def snapshot(self):
        return editor(self.count)

    def click(self, x, y):
        self.clicks.append((x, y))
        if (x, y) == (1173, 318) and self.bump:                    # 저장 버튼 중앙
            self.count += 1

    def paste(self, text):
        self.pastes.append(text)


def test_save_draft_success_and_failure():
    s = Sim()
    assert db.save_draft(s.snapshot, s.click, sleep=lambda x: None)["saved"] is True
    f = Sim(bump=False)
    r = db.save_draft(f.snapshot, f.click, sleep=lambda x: None)
    assert r["saved"] is False and r["reason"] == "count_not_increased"
    assert db.save_draft(lambda: [], lambda x, y: None, sleep=lambda x: None)["reason"] == "no_save_button"


def test_fill_and_save_uses_names_not_coordinates():
    s = Sim()
    r = db.fill_and_save(s.snapshot, s.click, s.paste, "[TEST] 제목", "본문", sleep=lambda x: None)
    assert r["saved"] is True and s.pastes == ["[TEST] 제목", "본문"]
    assert s.clicks[0] == (362, 545) and s.clicks[1] == (289, 659) and s.clicks[-1] == (1173, 318)


def test_publish_needs_user_ok_and_never_in_fill():
    s = Sim()
    db.fill_and_save(s.snapshot, s.click, s.paste, "t", "b", sleep=lambda x: None)
    assert (1266, 318) not in s.clicks                              # 발행 버튼 중앙은 누르지 않았다
    p = db.publish_click(s.snapshot, s.click, sleep=lambda x: None, user_ok=False)
    assert p["clicked"] is False and p["reason"] == "need_user_ok"
    q = db.publish_click(s.snapshot, s.click, sleep=lambda x: None, user_ok=True)
    assert q["clicked"] is True and s.clicks[-1] == (1266, 318)
