from datetime import datetime, timezone
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

LINE_RE = re.compile(r"^(\S+):\s+(public_done|public_failed|unlisted_done)\b")


def parse_output(text: str) -> dict:
    done = []
    failed = []
    waiting = []
    if not text:
        return {"done": done, "failed": failed, "waiting": waiting}

    for line in text.splitlines():
        m = LINE_RE.match(line.strip())
        if m:
            vid, stage = m.groups()
            if stage == "public_done":
                done.append(vid)
            elif stage == "public_failed":
                failed.append(vid)
            elif stage == "unlisted_done":
                waiting.append(vid)

    return {"done": done, "failed": failed, "waiting": waiting}


def _default_runner():
    cmd = [sys.executable, str(ROOT / "scripts" / "approved_publish.py"), "run", "--due", "--execute"]
    kwargs = {"cwd": str(ROOT), "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "text": True, "timeout": 300}
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    try:
        res = subprocess.run(cmd, **kwargs)
        return res.returncode, res.stdout
    except Exception:
        return -1, ""


def run_tick(runner=None, log_path=None, notify=None, now=None):
    if runner is None:
        runner = _default_runner

    rc, stdout = runner()
    parsed = parse_output(stdout)
    result = {"rc": rc, **parsed}

    if log_path is not None:
        log_file = Path(log_path)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        if now is not None:
            ts = now()
        else:
            ts = datetime.now(timezone.utc).isoformat(timespec="seconds")

        record = {
            "ts": ts,
            "rc": rc,
            "done": len(parsed["done"]),
            "failed": len(parsed["failed"]),
            "waiting": len(parsed["waiting"]),
        }
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    if notify is not None:
        try:
            if rc == -1:
                notify("⚠️ 자동 공개 전환 실행 실패")
            else:
                d_list = parsed["done"]
                f_list = parsed["failed"]
                if d_list or f_list:
                    lines = [f"🌐 자동 공개 전환: 완료 {len(d_list)} · 실패 {len(f_list)}"]
                    for d in d_list:
                        lines.append(f"✅ {d}")
                    for f in f_list:
                        lines.append(f"❌ {f}")
                    notify("\n".join(lines))
        except Exception:
            pass

    return result


def main():
    log_path = ROOT / "logs" / "due_public.log"
    tools_dir = ROOT / "tools"
    if str(tools_dir) not in sys.path:
        sys.path.insert(0, str(tools_dir))

    notify = None
    try:
        import telegram_notify
        notify = telegram_notify.send_text
    except Exception:
        pass

    run_tick(log_path=log_path, notify=notify)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
