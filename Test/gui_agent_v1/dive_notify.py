import argparse
import json
import re
import sys
from pathlib import Path


def mask(text: str) -> str:
    if not isinstance(text, str):
        return str(text)
    text = re.sub(r"\S+@\S+", "***", text)
    text = re.sub(r"\d{11,}", "***", text)
    return text


def _truncate_line(line: str) -> str:
    if len(line) > 120:
        return line[:119] + "…"
    return line


def format_report(name: str, result: dict, max_lines: int = 8) -> str:
    problems = result.get("problems")
    if problems:
        header = f"⚠️ 다이브 {name}: 실행 전 차단"
        lines = [header]
        for p in problems:
            lines.append(str(p))
    elif result.get("stopped") == "safety":
        reason = result.get("reason", "")
        lines = [f"⛔ 다이브 {name}: 안전 정지 - {reason}"]
    elif result.get("ok"):
        trace = result.get("trace", [])
        lines = [f"✅ 다이브 {name}: 완료 ({len(trace)}단계)"]
    else:
        failed_at = result.get("failed_at", "")
        lines = [f"❌ 다이브 {name}: {failed_at}단계 실패"]

    for t in result.get("trace", []):
        i = t.get("i")
        op = t.get("op")
        ok = t.get("ok")
        tries = t.get("tries", 1)
        status = "OK" if ok else "FAIL"
        line = f"{i}. {op} {status}({tries})"
        error = t.get("error")
        if error:
            line += f" - {error}"
        lines.append(line)

    if len(lines) > max_lines:
        allowed_count = max_lines - 1
        head = lines[:1]
        body = lines[1 : 1 + allowed_count]
        overflow = len(lines) - (1 + allowed_count)
        tail = [f"… 외 {overflow}줄"]
        lines = head + body + tail

    masked_lines = [mask(line) for line in lines]
    final_lines = [_truncate_line(line) for line in masked_lines]
    return "\n".join(final_lines)


def default_sender(text: str, send_text=None, read_env=None) -> bool:
    try:
        if send_text is None or read_env is None:
            tools_path = Path(__file__).resolve().parents[2] / "tools"
            if str(tools_path) not in sys.path:
                sys.path.insert(0, str(tools_path))
            import telegram_notify as tn
            if send_text is None:
                send_text = tn.send_text
            if read_env is None:
                read_env = tn._read_env

        env_vars = read_env() or {}
        thread_id = None
        
        val_claude = env_vars.get("TG_TOPIC_PICKLE_CLAUDE")
        if isinstance(val_claude, str) and val_claude.strip().isdigit():
            thread_id = int(val_claude.strip())
        else:
            val_preview = env_vars.get("TG_TOPIC_PREVIEW")
            if isinstance(val_preview, str) and val_preview.strip().isdigit():
                thread_id = int(val_preview.strip())

        return bool(send_text(text, thread_id=thread_id))
    except Exception:
        return False


def notify(text: str, sender=None) -> bool:
    try:
        if sender is not None:
            return bool(sender(text))
        return default_sender(text)
    except Exception:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="다이브 실행 결과 텔레그램 알림")
    parser.add_argument("--result", required=True, help="결과 JSON 파일 경로")
    parser.add_argument("--name", default="작업", help="다이브 이름")
    parser.add_argument("--send", action="store_true", help="텔레그램 전송 여부")
    
    args = parser.parse_args()

    result_path = Path(args.result)
    try:
        with open(result_path, "r", encoding="utf-8") as f:
            result_data = json.load(f)
    except Exception as e:
        print(f"결과 파일을 읽는 중 오류 발생: {e}", file=sys.stderr)
        return 1

    report_text = format_report(args.name, result_data)
    print(report_text)

    if args.send:
        success = notify(report_text)
        if not success:
            print("전송 실패", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
