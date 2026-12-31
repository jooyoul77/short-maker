import argparse
import json
import re
import time


def find(elements, type, name):
    for el in elements:
        if el.get("type") == type and el.get("name") == name:
            return el
    return None


def save_count(elements):
    for el in elements:
        if el.get("type") == "ButtonControl":
            name = el.get("name", "")
            match = re.search(r"(\d+)개", name)
            if match and "임시저장" in name:
                return int(match.group(1))
    return None


def _point(rect):
    l, t, r, b = rect
    cx = (l + r) // 2
    cy = (t + b) // 2
    if (r - l) <= 2:
        cx += 4
    if (b - t) <= 2:
        cy += 4
    return (cx, cy)


def save_draft(snapshot_fn, click_fn, sleep=time.sleep):
    snap = snapshot_fn()
    save_btn = find(snap, "ButtonControl", "저장")
    if not save_btn:
        return {"saved": False, "reason": "no_save_button"}

    initial_count = save_count(snap)

    s1 = find(snapshot_fn(), "ButtonControl", "저장")
    sleep(0.3)
    s2 = find(snapshot_fn(), "ButtonControl", "저장")
    if not s1 or not s2 or s1.get("rect") != s2.get("rect"):
        return {"saved": False, "reason": "target_moving"}

    click_fn(*_point(save_btn["rect"]))
    sleep(2.5)

    final_snap = snapshot_fn()
    final_count = save_count(final_snap)

    if initial_count is not None and final_count is not None and final_count > initial_count:
        return {"saved": True, "reason": "ok"}
    if initial_count is None and final_count is not None:
        return {"saved": True, "reason": "ok"}
    return {"saved": False, "reason": "count_not_increased"}


def fill_and_save(snapshot_fn, click_fn, paste_fn, title, body, sleep=time.sleep):
    snap = snapshot_fn()
    title_field = find(snap, "TextControl", "제목")
    if not title_field:
        return {"saved": False, "reason": "no_title_field"}

    body_field = find(snap, "TextControl", "글감과 함께 나의 일상을 기록해보세요!")
    if not body_field:
        return {"saved": False, "reason": "no_body_field"}

    click_fn(*_point(title_field["rect"]))
    sleep(0.6)
    paste_fn(title)
    sleep(0.6)

    click_fn(*_point(body_field["rect"]))
    sleep(0.6)
    paste_fn(body)
    sleep(0.6)

    return save_draft(snapshot_fn, click_fn, sleep=sleep)


def publish_click(snapshot_fn, click_fn, sleep=time.sleep, user_ok=False):
    if not user_ok:
        return {"clicked": False, "reason": "need_user_ok"}

    snap = snapshot_fn()
    publish_btns = [el for el in snap if el.get("type") == "ButtonControl" and el.get("name") == "발행"]
    if not publish_btns:
        return {"clicked": False, "reason": "no_publish_button"}

    best_btn = min(publish_btns, key=lambda e: e["rect"][1])
    click_fn(*_point(best_btn["rect"]))
    sleep(1.0)
    return {"clicked": True, "reason": "ok"}


def main():
    parser = argparse.ArgumentParser(description="Dive Blog Automation")
    parser.add_argument("--title", required=True, help="Blog post title")
    parser.add_argument("--body", required=True, help="Blog post body")
    parser.add_argument("--window", default="ohjooyoul님의 블로그", help="Window name")
    args = parser.parse_args()

    import bg_backend
    from action_backend import LiteSendInputBackend

    lite = LiteSendInputBackend()
    lite.focus()
    lite.require_focus()

    def snapshot_fn():
        return bg_backend.uia_snapshot(args.window).get("elements", [])

    def click_fn(x, y):
        lite.execute({"op": "click", "x": x, "y": y})

    def paste_fn(text):
        lite.execute({"op": "paste", "text": text})

    result = fill_and_save(snapshot_fn, click_fn, paste_fn, args.title, args.body)
    print(json.dumps(result, ensure_ascii=False))

    if not result.get("saved"):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
