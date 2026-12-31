from __future__ import annotations
import argparse
import json
import time


def _point(rect):
    l, t, r, b = rect
    if (r - l) <= 2:
        return ((l + r) // 2 + 4, (t + b) // 2 + 4)
    return ((l + r) // 2, (t + b) // 2)


def rows_status(elements):
    rows = []
    for el in elements:
        if el.get("type") == "ButtonControl" and str(el.get("name", "")).startswith("0:"):
            rows.append(el)
    rows.sort(key=lambda x: x.get("rect", [0, 0, 0, 0])[1])

    status_els = []
    for el in elements:
        if el.get("type") == "ButtonControl" and el.get("name") in ("초안", "공개", "비공개", "게시중"):
            status_els.append(el)

    result = []
    for row in rows:
        r_rect = row.get("rect", [0, 0, 0, 0])
        r_center_y = (r_rect[1] + r_rect[3]) // 2
        best_name = "?"
        min_diff = 40
        for st_el in status_els:
            s_rect = st_el.get("rect", [0, 0, 0, 0])
            s_center_y = (s_rect[1] + s_rect[3]) // 2
            diff = abs(r_center_y - s_center_y)
            if diff < min_diff:
                min_diff = diff
                best_name = st_el.get("name")
        result.append((row.get("name"), best_name))
    return result


def selected_count(elements):
    for el in elements:
        if el.get("type") == "TextControl":
            name = str(el.get("name", ""))
            if name.endswith("개 선택됨"):
                try:
                    return int(name[:-5])
                except ValueError:
                    pass
    return 0


def dialog_open(elements):
    for el in elements:
        if el.get("name") == "클립을 삭제할까요?":
            return True
    return False


def pick_checkbox(elements):
    cbs = [el for el in elements if el.get("type") == "CheckBoxControl" and el.get("name") == "항목 선택"]
    if not cbs:
        return None
    cbs.sort(key=lambda x: x.get("rect", [0, 0, 0, 0])[1])
    return cbs[0]


def pick_toolbar_delete(elements):
    btns = [el for el in elements if el.get("type") == "ButtonControl" and el.get("name") == "삭제"]
    if not btns:
        return None
    btns.sort(key=lambda x: x.get("rect", [0, 0, 0, 0])[1])
    return btns[0]


def pick_confirm_delete(elements):
    btns = [el for el in elements if el.get("type") == "ButtonControl" and el.get("name") == "삭제"]
    if not btns:
        return None
    btns.sort(key=lambda x: x.get("rect", [0, 0, 0, 0])[1], reverse=True)
    return btns[0]


def stable_click(snapshot_fn, click_fn, sleep, pick_fn):
    els1 = snapshot_fn()
    target1 = pick_fn(els1)
    if not target1:
        return False
    r1 = target1.get("rect")

    sleep(0.3)

    els2 = snapshot_fn()
    target2 = pick_fn(els2)
    if not target2:
        return False
    r2 = target2.get("rect")

    if r1 != r2:
        return "target_moving"

    click_fn(*_point(r2))
    return True


def delete_drafts(snapshot_fn, click_fn, sleep=time.sleep, limit=50, user_ok=False):
    if not user_ok:
        return {"deleted": [], "stopped": "need_user_ok"}

    deleted = []
    for _ in range(limit):
        elements = snapshot_fn()
        statuses = rows_status(elements)
        if not statuses:
            return {"deleted": deleted, "stopped": "no_rows"}
        
        first_title, first_st = statuses[0]
        if first_st != "초안":
            return {"deleted": deleted, "stopped": "first_not_draft"}

        if selected_count(elements) != 1:
            res = stable_click(snapshot_fn, click_fn, sleep, pick_checkbox)
            if res == "target_moving":
                return {"deleted": deleted, "stopped": "target_moving"}
            if not res:
                return {"deleted": deleted, "stopped": "select_failed"}
            sleep(0.8)
            if selected_count(snapshot_fn()) != 1:
                return {"deleted": deleted, "stopped": "select_failed"}

        res = stable_click(snapshot_fn, click_fn, sleep, pick_toolbar_delete)
        if res == "target_moving":
            return {"deleted": deleted, "stopped": "target_moving"}
        if not res:
            return {"deleted": deleted, "stopped": "dialog_missing"}
        sleep(0.8)

        if not dialog_open(snapshot_fn()):
            return {"deleted": deleted, "stopped": "dialog_missing"}

        res = stable_click(snapshot_fn, click_fn, sleep, pick_confirm_delete)
        if res == "target_moving":
            return {"deleted": deleted, "stopped": "target_moving"}
        if not res:
            return {"deleted": deleted, "stopped": "dialog_missing"}
        sleep(2.5)

        new_elements = snapshot_fn()
        new_statuses = rows_status(new_elements)
        if len(new_statuses) >= len(statuses):
            return {"deleted": deleted, "stopped": "row_not_removed"}

        deleted.append(first_title)

    return {"deleted": deleted, "stopped": "limit"}


def main():
    parser = argparse.ArgumentParser(description="클립 초안 일괄 삭제")
    parser.add_argument("--title", default="클립 크리에이터")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()

    import bg_backend
    import action_backend

    def snapshot_fn():
        snap = bg_backend.uia_snapshot(args.title)
        return snap.get("elements", [])

    backend = action_backend.LiteSendInputBackend()
    try:
        backend.execute({"op": "focus", "title": args.title})
        time.sleep(0.8)
        backend.execute({"op": "require_focus", "title": args.title})
    except Exception:
        pass

    def click_fn(x, y):
        backend.execute({"op": "click", "x": x, "y": y})

    result = delete_drafts(snapshot_fn, click_fn, sleep=time.sleep, limit=args.limit, user_ok=args.yes)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
