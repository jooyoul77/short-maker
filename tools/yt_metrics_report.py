import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def summarize(data, goals=None):
    if goals is None:
        goals = {}
    collected_at = data.get("collected_at", "")
    date_str = collected_at.split("T")[0] if collected_at else ""
    lines = [f"유튜브 수치 {date_str}"]

    for ch in data.get("channels", []):
        name = ch.get("name", "")
        status = ch.get("status", "")
        if status == "ok":
            subs = ch.get("subscribers", 0)
            line = f"{name} 구독 {subs}명"
            if name in goals:
                g = goals[name]
                diff = max(g - subs, 0)
                line += f"(목표 {g}까지 {diff}명)"
            total_views = ch.get("total_views", 0)
            line += f" · 총조회 {total_views:,}"
            videos = ch.get("videos", [])
            if videos:
                best_video = max(videos, key=lambda v: int(v.get("views", "0") if str(v.get("views", "0")).isdigit() else 0))
                title = best_video.get("title", "")
                views = best_video.get("views", "")
                line += f" · 상위: {title} {views}"
            lines.append(line)
        else:
            reason = ch.get("reason", "")
            lines.append(f"{name} 수집 실패({reason})")

    return "\n".join(lines)


def latest_file(dir_path):
    d = Path(dir_path)
    if not d.exists() or not d.is_dir():
        return None
    files = list(d.glob("yt_api_metrics_*.json"))
    if not files:
        return None
    
    def extract_key(p):
        m = re.search(r"yt_api_metrics_(\d+)\.json", p.name)
        return m.group(1) if m else ""

    valid_files = [f for f in files if extract_key(f)]
    if not valid_files:
        return None
    return max(valid_files, key=extract_key)


def save_local(data, state_dir):
    s_dir = Path(state_dir)
    s_dir.mkdir(parents=True, exist_ok=True)
    collected_at = data.get("collected_at", "")
    date_str = collected_at.split("T")[0].replace("-", "") if collected_at else "unknown"
    out_path = s_dir / f"{date_str}.json"
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def default_send(text):
    from tools.telegram_notify import send_text
    return send_text(text)


def default_post(text):
    import subprocess
    cmd = [sys.executable, "-m", "tools.mailbox", "post", "--from", "desktop_claude", "--to", "all", "--type", "note", text]
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.returncode == 0


def deliver(text, send=None, post=None):
    if send is None:
        send = default_send
    if post is None:
        post = default_post

    tg_success = False
    mb_success = False

    try:
        res = send(text)
        tg_success = bool(res) if res is not None else True
    except Exception:
        tg_success = False

    try:
        res = post(text)
        mb_success = bool(res) if res is not None else True
    except Exception:
        mb_success = False

    return {"telegram": tg_success, "mailbox": mb_success}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-collect", action="store_true")
    parser.add_argument("--no-send", action="store_true")
    args = parser.parse_args()

    if not args.no_collect:
        try:
            from tools import yt_api_metrics
            yt_api_metrics.main([])
        except Exception:
            pass

    downloads_dir = ROOT / "downloads"
    latest = latest_file(downloads_dir)
    if not latest:
        print("No yt_api_metrics data found.")
        return 1

    try:
        data = json.loads(latest.read_text(encoding="utf-8"))
    except Exception:
        print("Failed to read latest yt_api_metrics data.")
        return 1

    state_dir = ROOT / "state" / "yt_metrics"
    save_local(data, state_dir)

    goals = {"숫자로 읽는 세상": 50}
    text = summarize(data, goals=goals)
    print(text)

    if not args.no_send:
        deliver(text)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
