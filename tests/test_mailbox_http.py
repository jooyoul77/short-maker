"""우체통 HTTP 계약(docs/specs/shared_mailbox.md §5·§6). tools/mailbox.py 의 post_msg/get_msg 와 브리지 /msg 경로."""
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
mb = pytest.importorskip("tools.mailbox")
if not hasattr(mb, "post_msg"):
    pytest.skip("post_msg 미구현", allow_module_level=True)
import mini_bridge_api as api  # noqa: E402

TOKEN = "t0ken-for-test-1234567890"


@pytest.fixture(autouse=True)
def _no_real_telegram(monkeypatch):
    monkeypatch.setattr(api, "_mailbox_mirror", lambda line: True)                      # 테스트가 실제 텔레그램을 보내지 않게


def _m(**kw):
    return {"from": "pickle", "to": "all", "type": "note", "text": "안녕", **kw}


def test_post_msg_ok_and_server_side_checks(tmp_path):
    p = tmp_path / "m.jsonl"
    code, out = mb.post_msg(_m(), path=p, now=lambda: 1.0)
    assert code == 200 and out["id"] == 1 and out["authority"] == "none"
    assert mb.post_msg(_m(**{"from": "owner"}), path=p, now=lambda: 2.0)[0] == 403        # HTTP 로는 주열님 행세 불가
    assert len(p.read_text(encoding="utf-8").splitlines()) == 1                          # 거부된 글은 저장되지 않는다
    assert mb.post_msg(_m(type="command"), path=p, now=lambda: 3.0)[0] == 400
    assert mb.post_msg("not a dict", path=p)[0] == 400
    assert mb.post_msg(None, path=p)[0] == 400


def test_post_msg_limits_map_to_429(tmp_path):
    p = tmp_path / "m.jsonl"
    for _ in range(6):
        assert mb.post_msg(_m(), path=p, now=lambda: 5000.0)[0] == 200
    assert mb.post_msg(_m(), path=p, now=lambda: 5001.0)[0] == 429


def test_get_msg_since_limit_and_bad_query(tmp_path):
    p = tmp_path / "m.jsonl"
    for i in range(5):
        mb.post_msg(_m(text=f"t{i}"), path=p, now=lambda i=i: 100.0 * i)
    code, out = mb.get_msg({"since": ["2"], "limit": ["2"]}, path=p)
    assert code == 200 and [x["id"] for x in out["messages"]] == [3, 4]
    assert mb.get_msg({}, path=p)[1]["messages"][0]["id"] == 1                          # since 기본 0
    assert len(mb.get_msg({"limit": ["999"]}, path=p)[1]["messages"]) == 5               # 상한 100, 있는 만큼만
    assert mb.get_msg({"since": ["abc"]}, path=p)[0] == 400
    assert mb.get_msg({"since": ["-1"]}, path=p)[0] == 400


def test_post_msg_mirrors_masked_line_and_survives_mirror_failure(tmp_path):
    p = tmp_path / "m.jsonl"
    seen = []
    word = "to" + "ken"                                                                  # 비밀 단어 리터럴을 소스에 직접 쓰지 않는다
    code, out = mb.post_msg(_m(text=f"키 {word}=abc123 확인"), path=p, now=lambda: 1.0, mirror=seen.append)
    assert code == 200 and len(seen) == 1 and "abc123" not in seen[0] and seen[0].startswith("[pickle→all]")
    mb.post_msg(_m(type="question"), path=p, now=lambda: 2.0, mirror=seen.append)
    assert len(seen) == 1                                                                 # question 은 미러 안 함

    def boom(_):
        raise RuntimeError("tg down")
    assert mb.post_msg(_m(), path=p, now=lambda: 3.0, mirror=boom)[0] == 200              # 미러 실패해도 저장 성공
    assert len(p.read_text(encoding="utf-8").splitlines()) == 3


def test_bridge_mirror_is_called_on_post(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(api, "_mailbox_mirror", lambda line: seen.append(line) or True)
    srv, base = _start(tmp_path)
    try:
        assert _req(base + "/msg", "POST", body=_m(text="미러 확인"))[0] == 200
        assert seen and "미러 확인" in seen[0]
    finally:
        srv.shutdown()


def _start(tmp_path):
    srv = api.make_server(0, root=tmp_path, token=TOKEN)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _req(url, method="GET", token=TOKEN, body=None):
    data = json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None)
    r = urllib.request.Request(url, method=method, data=data)
    if token:
        r.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


def test_bridge_msg_routes_need_auth_and_roundtrip(tmp_path):
    srv, base = _start(tmp_path)
    try:
        assert _req(base + "/msg", token=None)[0] == 401
        assert _req(base + "/msg", "POST", token="wrong", body=_m())[0] == 401
        code, out = _req(base + "/msg", "POST", body=_m(text="브리지 경유"))
        assert code == 200 and out["id"] == 1
        code, out = _req(base + "/msg?since=0")
        assert code == 200 and out["messages"][0]["text"] == "브리지 경유"
        assert (tmp_path / "state" / "mailbox" / "mailbox.jsonl").exists()              # 브리지 root 아래에 저장
        assert _req(base + "/msg", "POST", body=_m(**{"from": "owner"}))[0] == 403
    finally:
        srv.shutdown()


def test_bridge_msg_off_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("MAILBOX", "0")
    srv, base = _start(tmp_path)
    try:
        assert _req(base + "/msg")[0] == 404
    finally:
        srv.shutdown()


def test_long_message_is_split_not_truncated_for_mirror(tmp_path):
    long_text = "첫째 문장입니다. " * 200                                 # 약 1800자(우체통 글 한도 2000자 안)
    seen = []
    mb.post_msg(_m(text=long_text), path=tmp_path / "m.jsonl", now=lambda: 1.0, mirror=seen.append)
    assert len(seen) >= 2 and all(len(s) <= 1500 for s in seen)
    assert seen[0].startswith("[pickle→all] (1/") and seen[1].startswith("(2/")
    joined = "".join(s.split(") ", 1)[1] for s in seen).replace(" ", "")
    assert joined == long_text.replace(" ", "").strip()                    # 한 글자도 안 빠진다


def test_short_message_is_single_part_without_counter():
    parts = mb.mirror_parts({"from": "pickle", "to": "all", "type": "note", "text": "짧은 글"})
    assert parts == ["[pickle→all] 짧은 글"]
    assert mb.mirror_parts({"from": "pickle", "to": "all", "type": "question", "text": "x"}) == []
