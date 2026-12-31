import argparse
import json
import re
import sys
from pathlib import Path

import dive_see as ds
import dive_do as dd

ACTION_TYPES = {
    "ButtonControl",
    "HyperlinkControl",
    "EditControl",
    "CheckBoxControl",
    "RadioButtonControl",
    "ComboBoxControl",
    "TabItemControl",
    "ListItemControl",
}


def actionable(snap: dict, query: str = None, limit: int = 40) -> list[dict]:
    elements = ds.page_elements(snap)
    seen = set()
    result = []
    
    for el in elements:
        control_type = el.get("type", "")
        if control_type not in ACTION_TYPES:
            continue
            
        name = el.get("name")
        if not name:
            continue
            
        cleaned_name = " ".join(name.split())
        if not cleaned_name:
            continue
            
        if query and query.lower() not in cleaned_name.lower():
            continue
            
        short_name = cleaned_name[:60]
        type_prefix = control_type[:-7] if control_type.endswith("Control") else control_type
        
        key = (type_prefix, short_name)
        if key in seen:
            continue
        seen.add(key)
        
        item = {
            "type": type_prefix,
            "name": short_name,
        }
        el_id = el.get("id")
        if el_id:
            item["id"] = el_id
            
        result.append(item)
        if len(result) >= limit:
            break
            
    return result


def step_for(el: dict, title: str) -> dict:
    t = el["type"]
    if t in ("Edit", "ComboBox"):
        step = {
            "op": "bg_type",
            "title": title,
            "name": el["name"],
            "text": "",
        }
    else:
        step = {
            "op": "bg_click",
            "title": title,
            "name": el["name"],
        }
    if el.get("id"):
        step["id"] = el["id"]
    return step


def draft_steps(snap: dict, title: str, queries: list[str]) -> dict:
    steps = []
    missing = []
    
    for q in queries:
        acts = actionable(snap, query=q, limit=1)
        if acts:
            steps.append(step_for(acts[0], title))
        else:
            missing.append(q)
            
    problems = dd.validate_steps(steps) if steps else []
    return {
        "steps": steps,
        "missing": missing,
        "problems": problems,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--title", required=True)
    parser.add_argument("--query", action="append", default=[])
    parser.add_argument("--limit", type=int, default=40)
    args = parser.parse_args()

    from bg_backend import uia_snapshot, check_stop_ui
    from action_backend import SafetyStop

    try:
        snap = uia_snapshot(args.title)
        check_stop_ui(snap)
    except SafetyStop as e:
        print(json.dumps({"safety_stop": str(e)}, ensure_ascii=False))
        return 3

    if args.query:
        res = draft_steps(snap, args.title, args.query)
        print(json.dumps(res, ensure_ascii=False))
    else:
        res = actionable(snap, limit=args.limit)
        print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


if __name__ == "__main__":
    raise SystemExit(main())
