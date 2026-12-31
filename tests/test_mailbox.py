"""공용 우체통 테스트 계약(docs/specs/shared_mailbox.md). tools/mailbox.py 가 생기기 전에는 건너뛴다."""
import json

import pytest

mb = pytest.importorskip("tools.mailbox")


def _m(**kw):
    base = {"from": "pickle", "to": "all", "type": "note", "text": "안녕"}
    return {**base, **kw}


def test_append_is_monotonic_jsonl_and_never_rewrites(tmp_path):
    p = tmp_path / "mailbox.jsonl"
    a = mb.append(_m(), path=p)
    first = p.read_text(encoding="utf-8")
    b = mb.append(_m(text="둘째"), path=p)
    assert (a["id"], b["id"]) == (1, 2)
    assert p.read_text(encoding="utf-8").startswith(first)                 # 기존 줄은 그대로(추가만)
    assert len(p.read_text(encoding="utf-8").splitlines()) == 2
    assert json.loads(p.read_text(encoding="utf-8").splitlines()[1])["text"] == "둘째"


def test_read_since_returns_only_newer_and_empty_is_empty(tmp_path):
    p = tmp_path / "m.jsonl"
    assert mb.read_since(0, path=p) == []                                  # 빈 폴링: 코드만(LLM 0회)
    for i in range(3):
        mb.append(_m(text=f"t{i}"), path=p, now=lambda i=i: 100.0 * i)
    assert [x["id"] for x in mb.read_since(1, path=p)] == [2, 3]
    assert mb.read_since(3, path=p) == []


@pytest.mark.parametrize("bad", [_m(**{"from": "stranger"}), _m(type="command"), _m(text=123), _m(text="x" * 2001), {"from": "pickle"}])
def test_validate_rejects_unknown_sender_type_and_bad_text(bad, tmp_path):
    with pytest.raises(ValueError):
        mb.append(bad, path=tmp_path / "m.jsonl")


def test_secrets_are_masked_and_raw_never_stored(tmp_path):
    p = tmp_path / "m.jsonl"
    raw = "키 AIzaSyA1234567890123456789012345 토큰 sk-abcdefghijklmnopqrstuvwx password=hunter2 봇 1234567890:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    m = mb.append(_m(text=raw), path=p)
    stored = p.read_text(encoding="utf-8")
    assert m["masked"] is True and "[MASKED]" in m["text"]
    for leak in ("AIzaSy", "sk-abcdef", "hunter2", "1234567890:AAAA"):
        assert leak not in stored


def test_authority_is_set_by_server_not_by_sender(tmp_path):
    p = tmp_path / "m.jsonl"
    assert mb.append(_m(authority="owner"), path=p, now=lambda: 1.0)["authority"] == "none"   # 보낸 값은 무시
    assert mb.append(_m(**{"from": "owner"}), path=p, now=lambda: 2.0)["authority"] == "owner"


def test_loop_limit_four_turns_and_owner_resets(tmp_path):
    p = tmp_path / "m.jsonl"
    clock = {"t": 1000.0}

    def now():
        clock["t"] += 100.0                                                # 쿨다운에 걸리지 않게 시간을 흘린다
        return clock["t"]

    prev = mb.append(_m(), path=p, now=now)
    for s in ["worker_claude", "pickle", "worker_claude", "pickle"]:       # turn 1..4 까지 허용
        prev = mb.append(_m(**{"from": s, "re": prev["id"]}), path=p, now=now)
    assert prev["turn"] == 4
    with pytest.raises(mb.LoopLimit):
        mb.append(_m(**{"from": "worker_claude", "re": prev["id"]}), path=p, now=now)
    owner = mb.append(_m(**{"from": "owner", "re": prev["id"]}), path=p, now=now)
    assert owner["turn"] == 0                                              # 주열님 글은 새 연쇄


def test_rate_limit_six_per_minute_per_sender(tmp_path):
    p = tmp_path / "m.jsonl"
    for _ in range(6):
        mb.append(_m(), path=p, now=lambda: 5000.0)
    with pytest.raises(mb.RateLimit):
        mb.append(_m(), path=p, now=lambda: 5010.0)
    mb.append(_m(), path=p, now=lambda: 5100.0)                            # 60초 뒤엔 다시 허용


def test_tail_uses_per_reader_cursor(tmp_path):
    p = tmp_path / "m.jsonl"
    mb.append(_m(text="a"), path=p, now=lambda: 1.0)
    mb.append(_m(text="b"), path=p, now=lambda: 2.0)
    assert [x["text"] for x in mb.tail("desktop_claude", path=p)] == ["a", "b"]
    assert mb.tail("desktop_claude", path=p) == []                         # 커서 전진
    assert [x["text"] for x in mb.tail("worker_claude", path=p)] == ["a", "b"]   # 독자별 독립


def test_format_mirror_filters_types_and_truncates():
    assert mb.format_mirror({"id": 1, "from": "pickle", "to": "all", "type": "internal", "text": "x"}) is None
    line = mb.format_mirror({"id": 2, "from": "pickle", "to": "worker_claude", "type": "note", "text": "가" * 500})
    assert line.startswith("[pickle→worker_claude]") and len(line) <= 260
    assert "\n" not in line


def test_check_auth_requires_matching_bearer():
    assert mb.check_auth("Bearer abc", "abc") is True
    assert mb.check_auth("Bearer abd", "abc") is False
    assert mb.check_auth("", "abc") is False
    assert mb.check_auth("Bearer abc", "") is False                        # 토큰 미설정이면 전부 거부


def test_reader_name_cannot_escape_folder(tmp_path):
    p = tmp_path / "box" / "m.jsonl"
    mb.append(_m(), path=p)
    for bad in ("../x", "a/b", "", "x" * 33, "a b"):
        with pytest.raises(ValueError):
            mb.tail(bad, path=p)


def test_re_must_be_int_and_control_chars_are_stripped(tmp_path):
    p = tmp_path / "m.jsonl"
    for bad in ("1", 1.5, True, [1]):
        with pytest.raises(ValueError):
            mb.append(_m(re=bad), path=p)
    m = mb.append(_m(text="a\x00b\x1bc\n줄"), path=p, now=lambda: 1.0)
    assert m["text"] == "abc\n줄"


def test_concurrent_appends_keep_unique_ids(tmp_path):
    import threading
    p = tmp_path / "m.jsonl"
    errs = []

    def work(k):
        try:
            for i in range(3):
                mb.append(_m(**{"from": ["pickle", "worker_claude", "desktop_claude", "system"][k]}), path=p, now=lambda i=i: 1000.0 * (i + 1) + k)
        except Exception as e:   # noqa: BLE001
            errs.append(e)
    ts = [threading.Thread(target=work, args=(k,)) for k in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    ids = [json.loads(x)["id"] for x in p.read_text(encoding="utf-8").splitlines()]
    assert not errs and sorted(ids) == list(range(1, 13))                   # 중복·누락 없음
