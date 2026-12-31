import argparse
import base64
import json
import time
from pathlib import Path
from dive_ext import title_matches

DEFAULT_DIR = Path(__file__).resolve().parent / "logs" / "shots"


def pick_window(wins, title):
    if not wins:
        return None

    target = title.strip()
    target_lower = target.lower()

    exact_matches = []
    fragment_matches = []

    for w in wins:
        w_title = w.get("title") or ""
        if w_title.strip().lower() == target_lower:
            exact_matches.append(w)
        elif title_matches(w_title, target):
            fragment_matches.append(w)

    if exact_matches:
        return exact_matches[0]
    if fragment_matches:
        return fragment_matches[0]
    return None


def shot_window(title, out_dir=DEFAULT_DIR, client=None, now=time.time):
    try:
        if client is None:
            import bg_backend
            client = bg_backend.CuaClient()
            if hasattr(client, "ensure_daemon"):
                client.ensure_daemon()

        res = client.call("list_windows", {})
        wins = res.get("windows", res) if isinstance(res, dict) else res
        if not isinstance(wins, list):
            wins = []

        win = pick_window(wins, title)
        if not win:
            return {"ok": False, "error": "window_not_found", "title": title}

        state = client.call("get_window_state", {
            "pid": win.get("pid"),
            "window_id": win.get("window_id"),
            "include_screenshot": True,
            "max_elements": 1
        }) or {}

        b64 = state.get("screenshot_png_b64")
        if not b64:
            return {"ok": False, "error": "no_screenshot"}

        out_path = Path(out_dir)
        out_path.mkdir(parents=True, exist_ok=True)

        filename = f"shot_{int(now())}.png"
        file_path = out_path / filename

        png_bytes = base64.b64decode(b64)
        file_path.write_bytes(png_bytes)

        return {
            "ok": True,
            "path": str(file_path),
            "width": state.get("screenshot_width"),
            "height": state.get("screenshot_height"),
            "title": win.get("title")
        }
    except Exception as e:
        return {"ok": False, "error": "cua_error", "detail": str(e)[:200]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--title", required=True)
    parser.add_argument("--out", default=DEFAULT_DIR)
    args = parser.parse_args()

    result = shot_window(args.title, args.out)
    print(json.dumps(result, ensure_ascii=False))
    if not result.get("ok"):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
