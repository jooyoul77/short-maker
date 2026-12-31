import argparse
import contextlib
import datetime
import hmac
import json
import os
import re
import time
from pathlib import Path

try:
    import msvcrt
except ImportError:
    msvcrt = None

DEFAULT_PATH = Path("state/mailbox/mailbox.jsonl")

ALLOWED_FROM = {"pickle", "worker_claude", "desktop_claude", "owner", "system"}
ALLOWED_TO = {"all", "pickle", "worker_claude", "desktop_claude"}
ALLOWED_TYPE = {"note", "question", "answer", "status", "handoff"}

SECRET_WORDS = {"token", "secret", "password", "api_key", "apikey"}


class LoopLimit(Exception):
    pass


class RateLimit(Exception):
    pass


_READER_RE = re.compile(r"^[A-Za-z0-9_]{1,32}$")


@contextlib.contextmanager
def _locked(target_path: Path):
    """데이터 파일과 별도의 잠금 파일 0번 바이트를 잠근다(모든 프로세스가 같은 위치를 잠그도록)."""
    lock_path = Path(str(target_path) + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "a+b") as lf:
        lf.seek(0)
        if msvcrt:
            for _ in range(50):          # shortcut: 최대 약 10초 재시도, 업그레이드 시점은 잠금 경합이 실제로 잦아질 때
                try:
                    msvcrt.locking(lf.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.2)
            else:
                raise OSError("mailbox lock timeout")
        else:
            import fcntl
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if msvcrt:
                lf.seek(0)
                try:
                    msvcrt.locking(lf.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            else:
                import fcntl
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)


def mask_secrets(text: str) -> tuple[str, bool]:
    if not isinstance(text, str):
        return text, False

    changed = False

    def repl(m):
        nonlocal changed
        changed = True
        return "[MASKED]"

    # 1. AIza... (20자 이상)
    pattern1 = r"AIza[0-9A-Za-z\-_]{16,}"
    text, count = re.subn(pattern1, repl, text)

    # 2. sk-... or ghp_... (20자 이상)
    pattern2 = r"(?:sk-|ghp_)[0-9A-Za-z\-_]{17,}"
    text, count = re.subn(pattern2, repl, text)

    # 3. 봇 인증값: 숫자 7자리 이상 뒤에 콜론과 영숫자 30자 이상
    pattern3 = r"\d{7,}:[0-9A-Za-z\-_]{30,}"
    text, count = re.subn(pattern3, repl, text)

    # 4. 단어 = 값 형태의 비밀 단어 5종 (대소문자 무시)
    words_pattern = "|".join(SECRET_WORDS)
    pattern4 = re.compile(
        rf"\b({words_pattern})\s*=\s*([^\s,;]+)", re.IGNORECASE
    )

    def repl_word(m):
        nonlocal changed
        changed = True
        return f"{m.group(1)}=[MASKED]"

    text = pattern4.sub(repl_word, text)

    return text, changed


def _strip_ctrl(text: str) -> str:
    return "".join(c for c in text if ord(c) >= 32 or c in "\t\n\r")


def validate_msg(msg: dict):
    if not isinstance(msg, dict):
        raise ValueError("Message must be a dict")
    for key in ("from", "type", "text"):
        if key not in msg:
            raise ValueError(f"Missing required key: {key}")

    if msg["from"] not in ALLOWED_FROM:
        raise ValueError(f"Invalid from: {msg['from']}")
    
    to_val = msg.get("to", "all")
    if to_val not in ALLOWED_TO:
        raise ValueError(f"Invalid to: {to_val}")

    if msg["type"] not in ALLOWED_TYPE:
        raise ValueError(f"Invalid type: {msg['type']}")

    text = msg["text"]
    if not isinstance(text, str):
        raise ValueError("Text must be a string")
    if len(text) > 2000:
        raise ValueError("Text too long")
    
    if msg.get("re") is not None and (not isinstance(msg["re"], int) or isinstance(msg["re"], bool)):
        raise ValueError("re must be an int")


def append(msg: dict, *, path=None, now=None) -> dict:
    validate_msg(msg)
    
    target_path = Path(path) if path else DEFAULT_PATH
    target_path.parent.mkdir(parents=True, exist_ok=True)

    current_t = now() if now else time.time()
    if callable(current_t):
        current_t = current_t()

    msg = {**msg, "text": _strip_ctrl(msg["text"])}      # 제어문자(탭·줄바꿈 제외)는 제거해서 저장
    with _locked(target_path), open(target_path, "a+", encoding="utf-8") as f:
        try:
            f.seek(0)
            lines = f.readlines()
            
            last_id = 0
            recent_msgs = []
            
            for line in lines:
                if not line.strip():
                    continue
                try:
                    data = json.loads(line)
                    last_id = max(last_id, data.get("id", 0))
                    if data.get("from") == msg["from"]:
                        recent_msgs.append(data.get("t", 0))
                except json.JSONDecodeError:
                    continue

            # 속도 제한: 같은 from이 직전 60초 안에 6건 이상
            # 60초 내의 메시지 개수 확인
            cutoff = current_t - 60.0
            count_in_window = sum(1 for t_val in recent_msgs if t_val >= cutoff)
            if count_in_window >= 6:
                raise RateLimit("Rate limit exceeded")

            new_id = last_id + 1
            
            # turn 및 re 계산
            re_val = msg.get("re")
            turn = 0
            if msg["from"] == "owner":
                turn = 0
            elif not re_val:
                turn = 0
            else:
                # 부모 찾기
                parent_turn = 0
                for line in lines:
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                        if data.get("id") == re_val:
                            parent_turn = data.get("turn", 0)
                            break
                    except json.JSONDecodeError:
                        continue
                turn = parent_turn + 1

            if msg["from"] != "owner" and turn > 4:
                raise LoopLimit("Loop limit exceeded")

            text_masked, is_masked = mask_secrets(msg["text"])

            ts_str = datetime.datetime.fromtimestamp(current_t, datetime.timezone.utc).isoformat()
            
            authority = "owner" if msg["from"] == "owner" else "none"

            new_record = {
                "id": new_id,
                "from": msg["from"],
                "to": msg.get("to", "all"),
                "type": msg["type"],
                "text": text_masked,
                "ts": ts_str,
                "t": current_t,
                "authority": authority,
                "masked": is_masked,
                "turn": turn,
            }
            if re_val is not None:
                new_record["re"] = re_val

            f.seek(0, os.SEEK_END)
            f.write(json.dumps(new_record, ensure_ascii=False) + "\n")
            f.flush()
            return new_record
        finally:
            pass


def read_since(last_id: int, *, path=None, limit=50) -> list:
    target_path = Path(path) if path else DEFAULT_PATH
    if not target_path.exists():
        return []

    result = []
    with _locked(target_path), open(target_path, "r", encoding="utf-8") as f:
        try:
            for line in f:
                if not line.strip():
                    continue
                try:
                    data = json.loads(line)
                    if data.get("id", 0) > last_id:
                        result.append(data)
                        if len(result) >= limit:
                            break
                except json.JSONDecodeError:
                    continue
        finally:
            pass
    return result


def tail(reader: str, *, path=None, limit=50) -> list:
    if not isinstance(reader, str) or not _READER_RE.match(reader):
        raise ValueError("invalid reader name")          # '../x' 같은 경로 조작 차단
    target_path = Path(path) if path else DEFAULT_PATH
    cursor_path = target_path.parent / f"cursor_{reader}.json"
    
    last_id = 0
    if cursor_path.exists():
        try:
            with open(cursor_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                last_id = data.get("last_id", 0)
        except Exception:
            last_id = 0

    new_msgs = read_since(last_id, path=target_path, limit=limit)
    if new_msgs:
        max_id = new_msgs[-1]["id"]
        cursor_path.parent.mkdir(parents=True, exist_ok=True)
        with open(cursor_path, "w", encoding="utf-8") as f:
            json.dump({"last_id": max_id}, f)

    return new_msgs


def format_mirror(msg: dict) -> str | None:
    t = msg.get("type")
    if t not in {"note", "answer", "status", "handoff"}:
        return None
    
    from_val = msg.get("from")
    to_val = msg.get("to")
    text = msg.get("text", "")
    
    prefix = f"[{from_val}→{to_val}] "
    # 줄바꿈 제거
    clean_text = text.replace("\r", "").replace("\n", " ")
    line = prefix + clean_text
    
    if len(line) > 260:
        # 260자 이하로 자르기 (prefix 길이 고려)
        allow_len = 260 - len(prefix)
        clean_text = clean_text[:allow_len]
        line = prefix + clean_text

    if "\n" in line:
        line = line.replace("\n", " ")

    return line


def mirror_parts(msg: dict, limit: int = 1500) -> list:
    """미러할 글을 자르지 않고 limit 자 이하 조각으로 나눈다(앞머리 [from→to], 둘째 조각부터 (2/3)). 미러 대상이 아니면 []."""
    if msg.get("type") not in {"note", "answer", "status", "handoff"}:
        return []
    prefix = f"[{msg.get('from')}→{msg.get('to')}] "
    text = str(msg.get("text", "")).replace("\r", "").replace("\n", " ").strip()
    if not text:
        return []
    room = max(200, limit - len(prefix) - 8)            # 앞머리와 (n/m) 표시 자리
    chunks, rest = [], text
    while len(rest) > room:
        cut = max(rest.rfind(sep, 0, room) for sep in (". ", "다. ", "요. ", " "))
        cut = cut + 1 if cut >= room // 2 else room      # 문장·공백 경계 우선, 없으면 그냥 자른다
        chunks.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    chunks.append(rest)
    n = len(chunks)
    return [(prefix if i == 0 else "") + (f"({i + 1}/{n}) " if n > 1 else "") + c for i, c in enumerate(chunks)]


def check_auth(header: str, token: str) -> bool:
    if not token or not header:
        return False
    parts = header.split(" ", 1)
    if len(parts) != 2 or parts[0] != "Bearer":
        return False
    return hmac.compare_digest(parts[1], token)


def post_msg(data, *, path=None, now=None, mirror=None) -> tuple[int, dict]:
    """HTTP POST /msg 처리. 주열님(owner) 행세는 HTTP 로 불가, 예외 메시지·경로는 응답에 싣지 않는다."""
    if not isinstance(data, dict):
        return 400, {"error": "invalid json"}
    if data.get("from") == "owner":
        return 403, {"error": "forbidden sender"}
    try:
        saved = append(data, path=path, now=now)
    except ValueError:
        return 400, {"error": "invalid message"}
    except (RateLimit, LoopLimit):
        return 429, {"error": "rate or loop limit"}
    if mirror is not None:                       # 텔레그램 1174방 단방향 미러(저장·마스킹된 글만, 실패해도 저장은 유지)
        try:
            for part in mirror_parts(saved):     # 예전엔 260자에서 잘렸다 → 자르지 않고 조각으로 모두 보낸다
                mirror(part)
        except Exception:  # noqa: BLE001
            pass
    return 200, saved


def get_msg(query: dict, *, path=None) -> tuple[int, dict]:
    """HTTP GET /msg?since=&limit= 처리(query 는 parse_qs 결과). 빈 폴링은 코드만 돈다."""
    try:
        since_val = int(query.get("since", ["0"])[0])
        if since_val < 0:
            raise ValueError
    except (ValueError, TypeError, IndexError):
        return 400, {"error": "invalid since"}
    try:
        limit_val = int(query.get("limit", ["50"])[0])
    except (ValueError, TypeError, IndexError):
        return 400, {"error": "invalid limit"}
    limit_val = max(1, min(100, limit_val))
    return 200, {"messages": read_since(since_val, path=path, limit=limit_val)}


def main():
    parser = argparse.ArgumentParser(description="Mailbox CLI")
    subparsers = parser.add_subparsers(dest="command")

    parser_tail = subparsers.add_parser("tail")
    parser_tail.add_argument("--reader", required=True)
    parser_tail.add_argument("--path", default=None)

    parser_post = subparsers.add_parser("post")
    parser_post.add_argument("--from", required=True, dest="from_field")
    parser_post.add_argument("--to", default="all")
    parser_post.add_argument("--type", required=True)
    parser_post.add_argument("text")
    parser_post.add_argument("--path", default=None)
    parser_post.add_argument("--re", type=int, default=None)

    args = parser.parse_args()
    if args.command == "tail":
        res = tail(args.reader, path=args.path)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif args.command == "post":
        msg = {
            "from": args.from_field,
            "to": args.to,
            "type": args.type,
            "text": args.text,
        }
        if args.re is not None:
            msg["re"] = args.re
        res = append(msg, path=args.path)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
