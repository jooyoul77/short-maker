import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import mini_bridge_api as api  # noqa: E402

TOKEN = "t0ken-for-test-1234567890"


def _start(tmp_path, token=TOKEN, monkeypatch=None):
    (tmp_path / "queue" / "orders").mkdir(parents=True)
    (tmp_path / "queue" / "orders" / "a.json").write_text("{}", encoding="utf-8")
    (tmp_path / "queue" / "status.json").write_text(
        json.dumps({"worker_pid": 1, "slots": 2, "API_KEY": "sekret"}), encoding="utf-8")
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "worker.log").write_text(
        "\n".join(f"line{i}" for i in range(200)) + "\nGEMINI_API_KEY=abcd1234\nAuthorization: Bearer abcdefgh12345678\n",
        encoding="utf-8")
    (tmp_path / "logs" / "telegram_bridge.log").write_text("hi\n", encoding="utf-8")
    monkeypatch.setenv("BRIDGE_RESTART_FLAG", str(tmp_path / "restart.flag"))
    srv = api.make_server(0, root=tmp_path, token=token)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _req(url, method="GET", token=TOKEN):
    r = urllib.request.Request(url, method=method, data=b"" if method == "POST" else None)
    if token:
        r.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def test_auth_and_whitelist(tmp_path, monkeypatch):
    srv, base = _start(tmp_path, monkeypatch=monkeypatch)
    try:
        for path in ("/status", "/orders", "/logs"):
            assert _req(base + path, token=None)[0] == 401
            assert _req(base + path, token="wrong")[0] == 401
        assert _req(base + "/status")[0] == 200
        code, body = _req(base + "/orders")
        assert code == 200 and "a.json" in body and "last_modified" in body
        assert _req(base + "/shell", "POST")[0] == 404
        assert _req(base + "/status", "POST")[0] == 404
        assert _req(base + "/restart")[0] == 404  # GET 불가
        code, _ = _req(base + "/restart", "POST")
        assert code == 200 and (tmp_path / "restart.flag").exists()
    finally:
        srv.shutdown()


def test_unset_token_rejects_all(tmp_path, monkeypatch):
    srv, base = _start(tmp_path, token="", monkeypatch=monkeypatch)
    try:
        assert _req(base + "/status", token="anything")[0] == 401
    finally:
        srv.shutdown()


def test_masking_and_line_cap(tmp_path, monkeypatch):
    srv, base = _start(tmp_path, monkeypatch=monkeypatch)
    try:
        code, body = _req(base + "/status")
        assert "sekret" not in body
        code, body = _req(base + "/logs?lines=5000")
        d = json.loads(body)
        assert d["lines"] == 100 and len(d["logs"]["worker"]) == 100
        assert "abcd1234" not in body and "abcdefgh12345678" not in body
        assert TOKEN not in body
        assert len(json.loads(_req(base + "/logs?lines=3")[1])["logs"]["worker"]) == 3
    finally:
        srv.shutdown()


def _post(url, payload, auth=TOKEN):
    r = urllib.request.Request(url, method="POST", data=json.dumps(payload).encode("utf-8"),
                               headers={"Content-Type": "application/json"})
    if auth:
        r.add_header("Authorization", f"Bearer {auth}")
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


def test_enqueue(tmp_path, monkeypatch):
    import re
    srv, base = _start(tmp_path, monkeypatch=monkeypatch)
    orders = tmp_path / "queue" / "orders"
    try:
        ok = {"target": "local", "title": "../../evil", "body": "한글 본문 테스트"}
        assert _post(base + "/enqueue", ok, auth=None)[0] == 401
        assert _post(base + "/enqueue", ok, auth="wrong")[0] == 401
        assert _post(base + "/enqueue", {**ok, "target": "x"})[0] == 400
        assert _post(base + "/enqueue", {**ok, "body": ""})[0] == 400
        assert _post(base + "/enqueue", {**ok, "body": "a" * 8001})[0] == 400
        assert _post(base + "/enqueue", {**ok, "body": "유튜브에 발행해"})[0] == 400
        assert _post(base + "/enqueue", {**ok, "file": "../x.txt"})[0] == 200  # 파일명 입력 무시
        code, out = _post(base + "/enqueue", {**ok, "target": "claude"})
        assert code == 200 and out["ok"] and out["target"] == "claude"
        assert re.fullmatch(r"bridge_\d{8}_\d{6}_[0-9a-f]{8}\.txt", out["file"])
        assert (orders / out["file"]).read_text(encoding="utf-8").startswith("# route: claude")
        code, out = _post(base + "/enqueue", ok)
        txt = (orders / out["file"]).read_text(encoding="utf-8")
        assert "qwen3:14b" in txt and "한글 본문 테스트" in txt
        assert not (tmp_path / "x.txt").exists() and not (orders.parent / "x.txt").exists()
        assert {p.parent for p in tmp_path.rglob("bridge_*.txt")} == {orders}
    finally:
        srv.shutdown()


def test_enqueue_lane_gate(tmp_path, monkeypatch):
    srv, base = _start(tmp_path, monkeypatch=monkeypatch)
    orders = tmp_path / "queue" / "orders"
    try:
        b = {"target": "claude", "title": "t", "body": "본문"}
        # 제목 끝 '# lane: side'
        c, o = _post(base + "/enqueue", {**b, "title": "작업 # lane: side"})
        lines = (orders / o["file"]).read_text(encoding="utf-8").split("\n")
        assert lines[1] == "# lane: side" and lines[2] == "# title: 작업"
        assert o["lane_detected"] == "side" and o["first_line_ok"] and o["warnings"] == []
        # JSON lane + 본문 중복 줄 → 1회만
        c, o = _post(base + "/enqueue", {**b, "lane": "side", "body": "# lane: side\n본문"})
        txt = (orders / o["file"]).read_text(encoding="utf-8")
        assert txt.count("# lane:") == 1 and o["lane_detected"] == "side"
        # 본문 줄만
        c, o = _post(base + "/enqueue", {**b, "body": "# lane: side\n본문"})
        assert o["lane_detected"] == "side"
        # 일반 main + sian_ 경고
        c, o = _post(base + "/enqueue", {**b, "body": "sian_foo 만들어"})
        assert o["lane_detected"] == "main" and o["first_line_ok"] and len(o["warnings"]) == 1
        assert "# lane:" not in (orders / o["file"]).read_text(encoding="utf-8")
    finally:
        srv.shutdown()


def test_upload(tmp_path, monkeypatch):
    import base64
    inbox = tmp_path / "inbox"
    monkeypatch.setattr(api.Handler, "upload_dir", inbox)
    srv, base = _start(tmp_path, monkeypatch=monkeypatch)
    png = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode()
    try:
        assert _post(base + "/upload", {"filename": "a.png", "content_b64": png}, auth=None)[0] == 401
        code, out = _post(base + "/upload", {"filename": "a.png", "content_b64": png})
        assert code == 200 and out["ok"] and out["bytes"] == 12 and (inbox / "a.png").is_file()
        assert _post(base + "/upload", {"filename": "a.exe", "content_b64": png})[0] == 400
        code, out = _post(base + "/upload", {"filename": "../../evil.png", "content_b64": png})
        assert code == 200 and (inbox / "evil.png").is_file() and not (tmp_path / "evil.png").exists()
        assert _post(base + "/upload", {"filename": "b.png", "content_b64": "!!"})[0] == 400
    finally:
        srv.shutdown()


def test_enqueue_lane_side_header_recognized(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from studio import worker
    code, out = api.post_enqueue(tmp_path, {"target": "claude", "title": "t", "body": "x", "lane": "side"})
    assert code == 200
    data = (tmp_path / "queue" / "orders" / out["file"]).read_bytes()
    assert data.startswith(b"# route: claude\n# lane: side\n")
    assert worker.lane_of(out["file"], data) == "side"
    assert api.post_enqueue(tmp_path, {"target": "claude", "title": "t", "body": "x", "lane": "zzz"})[0] == 400
