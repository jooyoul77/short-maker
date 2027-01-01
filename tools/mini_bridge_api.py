"""미니 브리지 API — 화이트리스트 동작만(임의 셸 없음). 127.0.0.1 바인딩 전용(외부 노출은 tailscale funnel).

GET /status · GET /orders · GET /logs?lines=30 · POST /restart · POST /enqueue · POST /fast-button(dry_run 기본 true)
- POST /enqueue {target:'claude'|'local', title, body(1~8000자)} → queue/orders/bridge_YYYYMMDD_HHMMSS_해시.txt (자동 파일명만)
- 모든 요청 Bearer 토큰 필수(BRIDGE_API_TOKEN, 환경변수 또는 studio/.env). 미설정/불일치 = 401.
GET /done · GET /done/<파일>?tail=80 · POST /ops/{hold-pending,kill-git-sync,clear-index-lock,restart-bridge,restart-mini-bridge,set-env-flag}
  → tools/ops_hub.py (감사 로그 logs/ops_hub.log). 종료 대상은 github_chat_worker·고아 git.exe 로 고정, 임의 PID/명령 입력 없음.
- 임의 셸 실행 없음. /restart 는 플래그 파일 생성만(워커가 유휴 때 스스로 재시작).
- 비밀값은 응답·로그에 내지 않는다(키=값 형태 마스킹).
실행: python tools/mini_bridge_api.py [--port 8788]
"""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import hmac
import json
import os
import re
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ops_hub  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from Test.parallel_orch import express_api, runtime_api  # noqa: E402
from Test.parallel_orch.runtime_config import RuntimeController  # noqa: E402

HOST = "127.0.0.1"
DEFAULT_PORT = 8788
MAX_LINES = 100
LOG_FILES = {"worker": ["logs/worker.log", "output/worker/worker.log"],
             "telegram_bridge": ["logs/telegram_bridge.log"]}

_SECRET_KEY = re.compile(r"(?i)\b([A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|AUTH|COOKIE)[A-Z0-9_]*)\b(\s*[=:]\s*)(\S+)")
_BEARER = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{8,}")
_LONG_TOKEN = re.compile(r"\b(?:sk|ghp|gho|github_pat|xox[a-z]|AIza|gsk|nvapi)[-_A-Za-z0-9]{12,}")


def mask(text: str) -> str:
    text = _BEARER.sub(lambda m: m.group(1) + "***", text)
    text = _SECRET_KEY.sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)
    return _LONG_TOKEN.sub("***", text)


def load_token() -> str:
    tok = os.environ.get("BRIDGE_API_TOKEN", "").strip()
    if tok:
        return tok
    env = ROOT / "studio" / ".env"
    try:
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            k, _, v = line.partition("=")
            if k.strip() == "BRIDGE_API_TOKEN":
                return v.strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts).isoformat(timespec="seconds")


def _scrub(obj):
    """JSON 값 안의 비밀 키 제거·문자열 마스킹."""
    if isinstance(obj, dict):
        return {k: ("***" if _SECRET_KEY.search(f"{k}=x") else _scrub(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(v) for v in obj]
    if isinstance(obj, str):
        return mask(obj)
    return obj


def get_status(root: Path) -> dict:
    out: dict = {"time": _iso(datetime.now().timestamp())}
    for name in ("queue/status.json", "queue/state.json"):
        p = root / name
        if p.is_file():
            try:
                out[Path(name).stem] = _scrub(json.loads(p.read_text(encoding="utf-8-sig")))
            except (OSError, ValueError):
                out[Path(name).stem] = {"error": "unreadable"}
    for d in ("processing", "orders"):
        p = root / "queue" / d
        try:
            out[f"{d}_count"] = sum(1 for f in p.iterdir() if f.is_file()) if p.is_dir() else 0
        except OSError as e:  # 권한 거부 등은 숨기지 않고 정확한 경로·오류를 첫 키로 노출
            out = {"error": f"{type(e).__name__}: {p}: {e}", **out}
            out[f"{d}_count"] = None
    out["restart_pending"] = restart_flag(root).exists()
    return out


def get_orders(root: Path) -> dict:
    d = root / "queue" / "orders"
    items = []
    try:
        if d.is_dir():
            for f in sorted(d.iterdir()):
                if f.is_file():
                    items.append({"name": f.name, "last_modified": _iso(f.stat().st_mtime)})
    except OSError as e:
        return {"error": f"{type(e).__name__}: {d}: {e}", "count": len(items), "orders": items}
    return {"count": len(items), "orders": items}


def tail_lines(path: Path, n: int) -> list[str]:
    with path.open("rb") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        fh.seek(max(0, size - 64 * 1024))
        data = fh.read()
    return data.decode("utf-8", errors="replace").splitlines()[-n:]


def get_logs(root: Path, lines: int) -> dict:
    n = max(1, min(lines, MAX_LINES))
    out = {}
    for key, cands in LOG_FILES.items():
        for c in cands:
            p = root / c
            if p.is_file():
                out[key] = [mask(x) for x in tail_lines(p, n)]
                break
        else:
            out[key] = []
    return {"lines": n, "logs": out}


def restart_flag(root: Path) -> Path:
    # 워커(studio/worker.py RESTART_FLAG)가 실제로 감시하는 위치. 바꾸려면 BRIDGE_RESTART_FLAG.
    env = os.environ.get("BRIDGE_RESTART_FLAG")
    return Path(env) if env else root / "output" / "worker" / "restart.flag"


def post_restart(root: Path) -> dict:
    p = restart_flag(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("bridge_api", encoding="utf-8")
    return {"ok": True, "flag": "created", "note": "워커가 처리 중 주문을 끊지 않고 유휴 때 재시작"}


ENQUEUE_TARGETS = {"claude": "claude", "local": "local ollama qwen3:14b|gemma4:12b (free)"}
MAX_BODY = 8000
MAX_TITLE = 200
MAX_REQ_BYTES = 64 * 1024
# 공개발행·승인 우회 지시는 직통 큐로 받지 않는다(1탭 컨펌 대상).
_FORBIDDEN = re.compile(r"(?i)\b(approve[ds]?|publish(?:ed)?|auto[-_ ]?publish)\b|발행|승인")


_LANE_TITLE_RE = re.compile(r"\s*#\s*lane:\s*(\w+)\s*$", re.I)
_LANE_BODY_RE = re.compile(r"^[ \t]*#\s*lane:[ \t]*(\w+)[ \t]*\n?", re.I | re.M)


def post_enqueue(root: Path, data) -> tuple[int, dict]:
    if not isinstance(data, dict):
        return 400, {"error": "invalid json"}
    target = data.get("target")
    title = data.get("title", "")
    body = data.get("body")
    if target not in ENQUEUE_TARGETS:
        return 400, {"error": "invalid target"}
    if not isinstance(title, str) or not isinstance(body, str):
        return 400, {"error": "invalid fields"}
    title = " ".join(title.split())[:MAX_TITLE]
    if not body.strip() or len(body) > MAX_BODY:
        return 400, {"error": "body must be 1..8000 chars"}
    if _FORBIDDEN.search(title) or _FORBIDDEN.search(body):
        return 400, {"error": "publish/approve instructions are not allowed"}
    now = datetime.now()
    digest = hashlib.sha1(f"{now.isoformat()}{os.urandom(8).hex()}{body}".encode("utf-8")).hexdigest()[:8]
    name = f"bridge_{now:%Y%m%d_%H%M%S}_{digest}.txt"
    d = root / "queue" / "orders"
    d.mkdir(parents=True, exist_ok=True)
    dest = d / name  # 이름은 서버가 만든 고정 패턴 — 사용자 입력은 내용에만 들어간다
    lane = data.get("lane")
    if lane is not None and lane not in ("side", "code", "gpu"):
        return 400, {"error": "invalid lane"}
    # 입구 게이트: 제목 끝·본문 줄의 `# lane: X` 를 감지·제거하고 헤더 한 곳으로 정규화(중복 제거)
    found = _LANE_TITLE_RE.search(title) or _LANE_BODY_RE.search(body)
    if lane is None and found:
        lane = found.group(1).lower()
        if lane not in ("side", "code", "gpu"):
            return 400, {"error": "invalid lane"}
    title = _LANE_TITLE_RE.sub("", title).strip()
    body = _LANE_BODY_RE.sub("", body).strip("\n")
    warnings = []
    if re.search(r"\bsian_\w*", body) and not re.search(r"(?i)[A-Za-z]:[\\/]|[\\/]|\bpath\b", body):
        warnings.append("sian_ 폴더명만 있고 path(전체 경로) 가 없음")
    # worker.LANE_HEADER_RE 는 route 줄 바로 다음 줄만 본다 → lane 줄을 route 직후 첫 줄에 넣는다
    lane_line = f"# lane: {lane}\n" if lane else ""
    text = f"# route: {ENQUEUE_TARGETS[target]}\n{lane_line}# title: {title}\n\n{body}\n"
    with dest.open("x", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    lines = text.split("\n")
    first_line_ok = (not lane) or lines[1] == f"# lane: {lane}"
    try:  # 🤝 피클↔클로 방 중계 — 실패해도 enqueue 는 막지 않는다(비차단)
        import threading
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import tg_pickle_claude_relay as _relay
        threading.Thread(target=_relay.relay_enqueue, args=(title or name, body), daemon=True).start()
    except Exception:
        pass
    return 200, {"ok": True, "file": name, "target": target,
                 "lane_detected": lane or "main", "first_line_ok": first_line_ok,
                 "warnings": warnings}


UPLOAD_DIR = Path(os.environ.get("BRIDGE_UPLOAD_DIR") or r"D:\shorts_preview\inbox")
UPLOAD_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_UPLOAD = 10 * 1024 * 1024
MAX_MEDIA = 25 * 1024 * 1024
MEDIA_ROOT = Path(r"D:\shorts_preview")
MEDIA_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif", ".mp4": "video/mp4"}
MAX_UPLOAD_REQ = MAX_UPLOAD * 4 // 3 + 4096  # base64 + JSON 래퍼


def get_media(media_root: Path, rel: str) -> tuple[int, bytes, str]:
    if not rel or rel.startswith("/") or "\\" in rel or "\0" in rel or ".." in Path(rel).parts or Path(rel).is_absolute() or ":" in rel:
        return 400, json.dumps({"error": "bad request"}).encode("utf-8"), "application/json"
    ext = Path(rel).suffix.lower()
    if ext not in MEDIA_TYPES:
        return 400, json.dumps({"error": "bad request"}).encode("utf-8"), "application/json"
    try:
        full_path = (media_root / rel).resolve()
        if not full_path.is_relative_to(media_root.resolve()):
            return 404, json.dumps({"error": "not found"}).encode("utf-8"), "application/json"
        if not full_path.is_file():
            return 404, json.dumps({"error": "not found"}).encode("utf-8"), "application/json"
        st = full_path.stat()
        if st.st_size > MAX_MEDIA:
            return 413, json.dumps({"error": "payload too large"}).encode("utf-8"), "application/json"
        body = full_path.read_bytes()
        return 200, body, MEDIA_TYPES[ext]
    except Exception:
        return 404, json.dumps({"error": "not found"}).encode("utf-8"), "application/json"


def post_upload(dest_dir: Path, data) -> tuple[int, dict]:
    if not isinstance(data, dict):
        return 400, {"error": "invalid json"}
    fn, b64 = data.get("filename"), data.get("content_b64")
    if not isinstance(fn, str) or not isinstance(b64, str) or not fn.strip():
        return 400, {"error": "invalid fields"}
    name = Path(fn.replace("\\", "/")).name  # 경로 탈출 차단
    if not name or name in (".", "..") or Path(name).suffix.lower() not in UPLOAD_EXTS:
        return 400, {"error": "extension not allowed"}
    try:
        raw = base64.b64decode(b64, validate=True)
    except (ValueError, binascii.Error):
        return 400, {"error": "invalid base64"}
    if not raw or len(raw) > MAX_UPLOAD:
        return 400, {"error": "size must be 1..10MB"}
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / name
    dest.write_bytes(raw)
    return 200, {"ok": True, "path": str(dest), "bytes": len(raw)}


def _express_runner(root: Path):
    """읽기 전용 러너. file_stat/status_check 만 구현(root 밖 경로 거부). 나머지는 미구현 → 500."""
    def run(req: dict):
        kind = req.get("kind")
        if kind == "status_check":
            return get_status(root)
        if kind == "file_stat":
            p = (root / str(req.get("target") or "")).resolve()
            if root.resolve() not in p.parents and p != root.resolve():
                raise PermissionError("outside root")
            if not p.exists():
                return {"exists": False}
            st = p.stat()
            return {"exists": True, "size": st.st_size, "mtime": _iso(st.st_mtime), "is_dir": p.is_dir()}
        raise NotImplementedError(kind)
    return run


def post_fast_button(raw: bytes, register=None) -> tuple[int, dict]:
    """POST /fast-button {kind,item_id,meta?,dry_run?=true}. dry_run 기본 true(운영 큐·텔레그램 불변)."""
    try:
        d = json.loads(raw.decode("utf-8"))
    except ValueError:
        return 400, {"error": "invalid json"}
    if isinstance(d, dict) and isinstance(d.get("channel"), str) and isinstance(d.get("action"), str):
        from tools import channel_ops  # channel/action 직통 — dry_run 기본 true
        pl = d.get("payload") if isinstance(d.get("payload"), dict) else {}
        return 200, channel_ops.dispatch(d["channel"], d["action"], pl, str(d.get("confirm_title") or ""),
                                         dry_run=d.get("dry_run", True) is not False)
    if not isinstance(d, dict) or not isinstance(d.get("kind"), str) or not isinstance(d.get("item_id"), str) \
            or not isinstance(d.get("meta", {}), dict):
        return 400, {"error": "kind/item_id(str)·meta(object) 필요"}
    if register is None:
        from Test.parallel_orch.fast_approval import register_and_send as register
    out = register(d["kind"], d["item_id"], d.get("meta") or {}, dry_run=d.get("dry_run", True) is not False)
    return 200, out


class Handler(BaseHTTPRequestHandler):
    root: Path = ROOT
    token: str = ""
    upload_dir: Path = UPLOAD_DIR
    media_root: Path = MEDIA_ROOT
    server_version = "MiniBridge"

    def log_message(self, fmt, *args):  # 쿼리·헤더 로그 금지
        pass

    def _send(self, code: int, body: dict):
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _authed(self) -> bool:
        if not self.token:
            return False
        h = self.headers.get("Authorization", "")
        if not h.lower().startswith("bearer "):
            return False
        return hmac.compare_digest(h[7:].strip().encode(), self.token.encode())

    def _raw_body(self) -> bytes:
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return b""
        return self.rfile.read(n) if 0 < n <= MAX_REQ_BYTES else b""

    def _body_json(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if n <= 0 or n > MAX_REQ_BYTES:
            return None
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except ValueError:
            return None

    def _ops(self, name: str):
        r = self.root
        simple = {"hold-pending": ops_hub.hold_pending, "kill-git-sync": ops_hub.kill_git_sync,
                  "clear-index-lock": ops_hub.clear_index_lock, "restart-bridge": ops_hub.restart_bridge,
                  "restart-mini-bridge": ops_hub.restart_mini_bridge}
        if name in simple:
            return self._send(200, simple[name](r))
        if name == "set-env-flag":
            data = self._body_json()
            if not isinstance(data, dict):
                return self._send(400, {"error": "invalid json"})
            code, out = ops_hub.set_env_flag(r, data.get("key"), data.get("value"))
            return self._send(code, out)
        return self._send(404, {"error": "not found"})

    def _handle(self, method: str):
        if not self._authed():
            return self._send(401, {"error": "unauthorized"})
        u = urlparse(self.path)
        try:
            if method == "GET" and u.path.startswith("/media/"):
                code, body, ctype = get_media(self.media_root, unquote(u.path[len("/media/"):]))
                return self._send_bytes(code, body, ctype)
            if method == "GET" and u.path == "/status":
                return self._send(200, get_status(self.root))
            if method == "GET" and u.path == "/orders":
                return self._send(200, get_orders(self.root))
            if method == "GET" and u.path == "/logs":
                try:
                    n = int(parse_qs(u.query).get("lines", ["30"])[0])
                except ValueError:
                    n = 30
                return self._send(200, get_logs(self.root, n))
            if method == "GET" and u.path == "/done":
                return self._send(200, ops_hub.get_done(self.root))
            if method == "GET" and u.path.startswith("/done/"):
                try:
                    tail = int(parse_qs(u.query).get("tail", ["80"])[0])
                except ValueError:
                    tail = 80
                code, out = ops_hub.get_done_file(self.root, unquote(u.path[len("/done/"):]), tail)
                return self._send(code, out)
            if method == "POST" and u.path.startswith("/ops/"):
                return self._ops(u.path[len("/ops/"):])
            if method == "POST" and u.path == "/enqueue":
                try:
                    n = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    n = -1
                if n <= 0 or n > MAX_REQ_BYTES:
                    return self._send(400, {"error": "invalid body size"})
                try:
                    data = json.loads(self.rfile.read(n).decode("utf-8"))
                except ValueError:
                    return self._send(400, {"error": "invalid json"})
                code, out = post_enqueue(self.root, data)
                return self._send(code, out)
            if u.path == "/msg" and method in ("GET", "POST") and os.environ.get("MAILBOX", "1") != "0":
                from tools import mailbox as _mailbox   # 표준 라이브러리 mailbox 와 이름이 겹치므로 패키지 경로로 가져온다
                box = self.root / "state" / "mailbox" / "mailbox.jsonl"
                if method == "GET":
                    code, out = _mailbox.get_msg(parse_qs(u.query), path=box)
                else:
                    raw = self._raw_body()
                    try:
                        data = json.loads(raw.decode("utf-8")) if raw else None
                    except ValueError:
                        data = None
                    code, out = _mailbox.post_msg(data, path=box, mirror=_mailbox_mirror)
                return self._send(code, out)
            if method == "POST" and u.path == "/upload":
                try:
                    n = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    n = -1
                if n <= 0 or n > MAX_UPLOAD_REQ:
                    return self._send(400, {"error": "invalid body size"})
                try:
                    data = json.loads(self.rfile.read(n).decode("utf-8"))
                except ValueError:
                    return self._send(400, {"error": "invalid json"})
                code, out = post_upload(self.upload_dir, data)
                return self._send(code, out)
            if u.path == "/runtime" and method in ("GET", "POST"):
                ctrl = RuntimeController(self.root / "output" / "worker" / "runtime_config.json")
                if method == "GET":
                    code, out = runtime_api.get_runtime(ctrl)
                else:
                    code, out = runtime_api.post_runtime(ctrl, self._raw_body())
                return self._send(code, _scrub(out))
            if method == "POST" and u.path == "/express":
                code, out = express_api.post_express(self._raw_body(), _express_runner(self.root))
                return self._send(code, _scrub(out))
            if method == "POST" and u.path == "/fast-button":
                code, out = post_fast_button(self._raw_body())
                return self._send(code, _scrub(out))
            if method == "POST" and u.path == "/restart":
                return self._send(200, post_restart(self.root))
        except Exception:  # 내부 경로·값 노출 방지
            return self._send(500, {"error": "internal"})
        self._send(404, {"error": "not found"})

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._send(404, {"error": "not found"}) if self._authed() else self._send(401, {"error": "unauthorized"})

    do_DELETE = do_PATCH = do_PUT


def _mailbox_mirror(line: str) -> bool:
    """우체통 글을 텔레그램 1174방에 한 줄 미러(단방향, 참고용). 테스트에서는 덮어쓴다."""
    from tools import tg_pickle_claude_relay as _relay
    return _relay.relay(line)


def make_server(port: int, root: Path = ROOT, token: str | None = None, media_root: Path | None = None) -> ThreadingHTTPServer:
    h = type("H", (Handler,), {"root": root, "token": load_token() if token is None else token, "media_root": media_root or MEDIA_ROOT})
    return ThreadingHTTPServer((HOST, port), h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    a = ap.parse_args()
    if not load_token():
        print("경고: BRIDGE_API_TOKEN 미설정 — 모든 요청이 401 로 거부됩니다.")
    srv = make_server(a.port)
    print(f"mini_bridge_api: http://{HOST}:{a.port} (화이트리스트)")
    srv.serve_forever()


if __name__ == "__main__":
    main()
