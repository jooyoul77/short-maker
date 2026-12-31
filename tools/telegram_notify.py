"""텔레그램 개인 봇 푸시 (검수 영상 알림). 토큰·chat_id 는 studio/.env 에서만 읽는다.

.env 키: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID  (코드·git·로그에 값 출력 금지)
사용:
  python tools/telegram_notify.py find-chat-id   # 봇에게 /start 보낸 뒤 실행 → .env 에 chat_id 기록
  python tools/telegram_notify.py send [--force] 파일...  # 수동 발송(같은 내용 재발송은 --force 만)
모든 실패는 비차단(False 반환, 예외 없음).
"""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import sys
import urllib.request
import uuid
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parent.parent / "studio" / ".env"
MAX_BYTES = 50 * 1024 * 1024  # 봇 API sendVideo 상한
SENT_PATH = Path(__file__).resolve().parent.parent / "studio" / ".telegram_sent.json"
API = "https://api.telegram.org/bot{token}/{method}"


def _read_env(path: Path = ENV_PATH) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


def _creds(env_path: Path = ENV_PATH) -> tuple[str, str]:
    e = _read_env(env_path)
    tok = os.environ.get("TELEGRAM_BOT_TOKEN") or e.get("TELEGRAM_BOT_TOKEN", "")
    cid = os.environ.get("TELEGRAM_CHAT_ID") or e.get("TELEGRAM_CHAT_ID", "")
    return tok, cid


def _multipart(fields: dict[str, str], file_field: str, path: Path) -> tuple[bytes, str]:
    b = uuid.uuid4().hex
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(
            f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8")
        )
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    head = (
        f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; '
        f'filename="{path.name}"\r\nContent-Type: {ctype}\r\n\r\n'
    ).encode("utf-8")
    parts += [head, path.read_bytes(), f"\r\n--{b}--\r\n".encode()]
    return b"".join(parts), f"multipart/form-data; boundary={b}"


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_sent(path: Path) -> dict:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _mark_sent(path: Path, digest: str, name: str) -> None:
    try:
        d = _load_sent(path)
        d[digest] = name
        path.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def send_video(path, caption: str = "", env_path: Path = ENV_PATH, timeout: int = 120,
               force: bool = False, sent_path: Path = SENT_PATH) -> bool:
    """영상(없거나 50MB 초과면 문서 대신 텍스트 알림) 발송. 실패해도 예외 없음.

    같은 내용(SHA256)을 이미 보냈으면 False(발송 안 함). force=True 일 때만 재발송.
    """
    try:
        tok, cid = _creds(env_path)
        if not tok or not cid:
            return False
        p = Path(path)
        if not p.is_file():
            return False
        digest = _sha256(p)
        if not force and digest in _load_sent(sent_path):
            return False
        if p.stat().st_size > MAX_BYTES:
            return send_text(f"[용량초과 {p.stat().st_size // 1048576}MB] {p.name}", env_path)
        is_video = p.suffix.lower() in (".mp4", ".mov", ".m4v")
        method, field = ("sendVideo", "video") if is_video else ("sendDocument", "document")
        body, ctype = _multipart(
            {"chat_id": cid, "caption": (caption or p.name)[:1000], "supports_streaming": "true"},
            field, p,
        )
        req = urllib.request.Request(
            API.format(token=tok, method=method), data=body, headers={"Content-Type": ctype}
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ok = bool(json.loads(r.read()).get("ok"))
        if ok:
            _mark_sent(sent_path, digest, p.name)
        return ok
    except Exception:
        return False


def send_video_verbose(path, caption: str = "", env_path: Path = ENV_PATH, timeout: int = 300,
                       sent_path: Path = SENT_PATH, thread_id: int | None = None) -> dict:
    """실제 API 응답을 돌려주는 발송(중복 SHA 검사 생략). 토큰은 반환·출력하지 않는다.

    반환: {file, size, http, ok, description, message_id, error}
    """
    import urllib.error
    p = Path(path)
    info: dict = {"file": p.name, "size": p.stat().st_size if p.is_file() else None,
                  "http": None, "ok": False, "description": None, "message_id": None, "error": None}
    tok, cid = _creds(env_path)
    if not tok or not cid:
        info["error"] = "no_credentials"
        return info
    if not p.is_file():
        info["error"] = "file_missing"
        return info
    is_video = p.suffix.lower() in (".mp4", ".mov", ".m4v")
    method, field = ("sendVideo", "video") if is_video else ("sendDocument", "document")
    body, ctype = _multipart(
        {"chat_id": cid, "caption": (caption or p.name)[:1000], "supports_streaming": "true",
         **({"message_thread_id": str(thread_id)} if thread_id else {})}, field, p)
    req = urllib.request.Request(API.format(token=tok, method=method), data=body,
                                 headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            info["http"] = r.status
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        info["http"] = e.code
        try:
            d = json.loads(e.read())
        except ValueError:
            d = {}
    except Exception as e:  # 네트워크 오류
        info["error"] = type(e).__name__
        return info
    info["ok"] = bool(d.get("ok"))
    info["description"] = d.get("description")
    info["message_id"] = (d.get("result") or {}).get("message_id")
    if info["ok"]:
        _mark_sent(sent_path, _sha256(p), p.name)
    return info


def split_text(text: str, limit: int = 3900) -> list:
    """텔레그램 한 메시지 한도를 넘으면 줄 경계(없으면 공백) 우선으로 나눈다. 빈 글은 [""] 하나."""
    text = text or ""
    if len(text) <= limit:
        return [text]
    chunks, rest = [], text
    while len(rest) > limit:
        cut = max(rest.rfind("\n", 0, limit), rest.rfind(" ", 0, limit))
        cut = cut + 1 if cut >= limit // 2 else limit
        chunks.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip("\n")
    chunks.append(rest)
    return [c for c in chunks if c]


def send_text(text: str, env_path: Path = ENV_PATH, thread_id: int | None = None) -> bool:
    try:
        tok, cid = _creds(env_path)
        if not tok or not cid:
            return False
        ok_all = True
        for chunk in split_text(text):             # 예전엔 4000자에서 조용히 잘렸다 → 줄 경계로 나눠 모두 보낸다
            body = {"chat_id": cid, "text": chunk}
            if thread_id:
                body["message_thread_id"] = thread_id   # 포럼형 그룹의 토픽(방) 지정
            data = json.dumps(body).encode()
            req = urllib.request.Request(
                API.format(token=tok, method="sendMessage"),
                data=data, headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=30) as r:
                ok_all = bool(json.loads(r.read()).get("ok")) and ok_all
        return ok_all
    except Exception:
        return False


def find_chat_id(env_path: Path = ENV_PATH) -> str | None:
    """getUpdates 에서 가장 최근 private chat id 를 찾아 .env 에 기록(값은 출력 안 함)."""
    tok, _ = _creds(env_path)
    if not tok:
        print("TELEGRAM_BOT_TOKEN 이 studio/.env 에 없습니다.")
        return None
    try:
        with urllib.request.urlopen(API.format(token=tok, method="getUpdates"), timeout=30) as r:
            res = json.loads(r.read()).get("result", [])
    except Exception as exc:
        print(f"getUpdates 실패: {type(exc).__name__}")
        return None
    cid = None
    for u in reversed(res):
        chat = (u.get("message") or u.get("channel_post") or {}).get("chat") or {}
        if chat.get("type") == "private":
            cid = str(chat["id"])
            break
    if not cid:
        print("봇에게 먼저 /start 를 보낸 뒤 다시 실행하세요.")
        return None
    _set_env_key("TELEGRAM_CHAT_ID", cid, env_path)
    print("TELEGRAM_CHAT_ID 를 studio/.env 에 기록했습니다.")
    return cid


def _set_env_key(key: str, value: str, path: Path) -> None:
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []
    for i, ln in enumerate(lines):
        if ln.strip().startswith(key + "="):
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if cmd == "find-chat-id":
        find_chat_id()
    elif cmd == "send":
        force = "--force" in args
        for a in (x for x in args if x != "--force"):
            print(Path(a).name, "OK" if send_video(a, force=force) else "SKIP/FAIL")
    elif cmd == "send-verbose":
        for a in args:
            print(json.dumps(send_video_verbose(a), ensure_ascii=False))
    else:
        print(__doc__)
