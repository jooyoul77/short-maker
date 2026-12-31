import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000


def mask(text: str) -> str:
    if not isinstance(text, str):
        return str(text)
    # 이메일은 \S+@\S+ 토큰
    text = re.sub(r"\S+@\S+", "***", text)
    # 숫자열은 \d{11,}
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

    # trace 항목 추가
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

    # max_lines 처리
    # 계약 테스트 test_report_truncates_and_masks 에서는
    # trace 20개일 때 max_lines=8 이면 전체 줄 수가 9개가 되기를 기대함 (1 + max_lines-1 + 1 = 9 => max_lines-1 = 7개의 trace 줄)
    # 즉, 첫 줄을 제외하고 남길 수 있는 줄 수는 (max_lines - 1) 개임.
    # 첫 줄을 제외한 나머지 줄들(trace나 problems 등)에 대해 개수 제한 적용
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


def notify(text: str, sender=None) -> bool:
    try:
        if sender is not None:
            return bool(sender(text))

        repo_root = Path(__file__).resolve().parents[2]
        script_path = repo_root / "scripts" / "send_preview_tg.py"
        
        creationflags = CREATE_NO_WINDOW if sys.platform == "win32" else 0
        cmd = [sys.executable, str(script_path), text]
        
        res = subprocess.run(
            cmd,
            creationflags=creationflags,
            timeout=60,
            capture_output=True,
        )
        return res.returncode == 0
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
