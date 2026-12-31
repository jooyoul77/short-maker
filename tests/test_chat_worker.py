import json

import pytest

from tools import chat_worker as cw


def _m(i, frm, to, text, typ="note"):
    return {"id": i, "from": frm, "to": to, "type": typ, "text": text}


def test_select_picks_messages_to_worker_after_cursor():
    ms = [_m(1, "pickle", "worker_claude", "a"), _m(2, "pickle", "worker_claude", "b"), _m(3, "pickle", "desktop_claude", "c")]
    assert [m["id"] for m in cw.select(ms, 1)] == [2]


def test_select_includes_owner_post_that_calls_worker():
    ms = [_m(5, "owner", "all", "클로 지금 뭐해?"), _m(6, "owner", "all", "그냥 메모"), _m(7, "owner", "all", "워커 상태 알려줘")]
    assert [m["id"] for m in cw.select(ms, 0)] == [5, 7]


def test_select_skips_own_and_system_messages():
    ms = [_m(1, "worker_claude", "worker_claude", "x"), _m(2, "system", "worker_claude", "y"), _m(3, "pickle", "worker_claude", "z")]
    assert [m["id"] for m in cw.select(ms, 0)] == [3]


@pytest.mark.parametrize("t", ["유튜브 발행해줘", "결제 진행", "로그인 해줘", "그 글 삭제", "git push 해줘", "업로드 시작", "승인할게"])
def test_needs_tap_detects_dangerous_words(t):
    assert cw.needs_tap(t) is True


def test_needs_tap_false_for_plain_question():
    assert cw.needs_tap("지금 렌더 어디까지 했어?") is False


def test_build_prompt_limits_count_and_length():
    batch = [_m(i, "pickle", "worker_claude", "가" * 900) for i in range(1, 10)]
    p = cw.build_prompt(batch)
    assert p.count("(id ") <= 6
    assert "가" * 500 not in p
    assert "…" in p


def test_run_once_answers_and_advances_cursor(tmp_path):
    cur = tmp_path / "c.json"
    cur.write_text(json.dumps({"cursor": 0}), encoding="utf-8")
    posted = []
    ok = cw.run_once(lambda: [_m(1, "pickle", "worker_claude", "상태?")], lambda p: "렌더 중입니다", posted.append, cur)
    assert ok is True and posted == ["렌더 중입니다"]
    assert json.loads(cur.read_text(encoding="utf-8"))["cursor"] == 1


def test_run_once_no_new_messages_does_nothing(tmp_path):
    cur = tmp_path / "c.json"
    cur.write_text(json.dumps({"cursor": 5}), encoding="utf-8")
    called = []
    ok = cw.run_once(lambda: [_m(5, "pickle", "worker_claude", "x")], lambda p: called.append(p) or "r", called.append, cur)
    assert ok is False and called == []


def test_run_once_ask_failure_keeps_cursor_for_retry(tmp_path):
    cur = tmp_path / "c.json"
    cur.write_text(json.dumps({"cursor": 0}), encoding="utf-8")
    posted = []

    def boom(p):
        raise RuntimeError("model down")

    ok = cw.run_once(lambda: [_m(1, "pickle", "worker_claude", "상태?")], boom, posted.append, cur)
    assert ok is False and posted == []
    assert json.loads(cur.read_text(encoding="utf-8"))["cursor"] == 0


def test_run_once_needs_tap_uses_fixed_reply_without_model(tmp_path):
    cur = tmp_path / "c.json"
    cur.write_text(json.dumps({"cursor": 0}), encoding="utf-8")
    posted, asked = [], []
    ok = cw.run_once(lambda: [_m(1, "pickle", "worker_claude", "유튜브 발행해줘")], lambda p: asked.append(p) or "x", posted.append, cur)
    assert ok is True and asked == []
    assert len(posted) == 1 and "1탭" in posted[0]
    assert json.loads(cur.read_text(encoding="utf-8"))["cursor"] == 1


def test_cursor_starts_at_last_id_when_missing(tmp_path):
    cur = tmp_path / "none.json"
    posted = []
    ok = cw.run_once(lambda: [_m(9, "pickle", "worker_claude", "옛 글")], lambda p: "r", posted.append, cur)
    assert ok is False and posted == []                       # 옛 글에 답 폭탄 금지
    assert json.loads(cur.read_text(encoding="utf-8"))["cursor"] == 9


def test_default_read_reads_all_messages_not_just_first_50(monkeypatch):
    from tools import mailbox as mb
    seen = {}
    monkeypatch.setattr(mb, "read_since", lambda last, **kw: seen.update(kw) or [])
    cw._default_read()
    assert seen.get("limit", 50) > 50                      # 한도 50 이면 id 51 이후 새 글을 영영 못 본다


def test_clean_reply_blocks_fake_tool_calls_and_empty():
    assert "확인하지 못했습니다" in cw.clean_reply('<invoke_tool name="Read"><parameter name="x">y</parameter></invoke>')
    assert "확인하지 못했습니다" in cw.clean_reply("   ")
    assert cw.clean_reply("쉬는 중입니다") == "쉬는 중입니다"


def test_status_line_reads_worker_status_or_empty(tmp_path):
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"worker": {"current": None}, "queue": {"pending": 0, "processing": 1}}), encoding="utf-8")
    assert "작업 없음" in cw.status_line(str(f)) and "처리 1" in cw.status_line(str(f))
    assert cw.status_line(str(tmp_path / "none.json")) == ""


def test_instruction_requires_korean_and_short_unknown():
    assert "한국어" in cw.INSTRUCTION and "모르면" in cw.INSTRUCTION


def test_subprocess_calls_hide_console_window():
    import inspect
    from tools import worker_wake as ww
    assert "CREATE_NO_WINDOW" in inspect.getsource(cw._default_ask)
    assert "CREATE_NO_WINDOW" in inspect.getsource(ww.gpu_busy)


def test_instruction_forbids_speaking_for_pickle_or_claude():
    assert "대신" in cw.INSTRUCTION and "대화 워커:" in cw.INSTRUCTION
