import argparse
import json
import sys
from pathlib import Path

import dive_see as ds


def load_checks(folder=None) -> dict[str, dict]:
    if folder is None:
        folder = Path(__file__).resolve().parent / "checks"
    else:
        folder = Path(folder)
        
    checks = {}
    if not folder.exists():
        return checks
        
    for p in folder.glob("*.json"):
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and "name" in data:
                    checks[data["name"]] = data
        except Exception:
            continue
    return checks


def evaluate(snap: dict, check: dict) -> dict:
    name = check.get("name", "")
    found = snap.get("found", False)
    
    must_have = check.get("must_have", [])
    must_not_have = check.get("must_not_have", [])
    
    if not found:
        return {
            "name": name,
            "ok": False,
            "found": False,
            "missing": list(must_have),
            "present": []
        }
        
    page_els = ds.page_elements(snap)
    
    # page_elements 중 PAGE_TYPES에 속하는 요소들의 name 목록 수집
    valid_names = []
    for el in page_els:
        if el.get("type") in ds.PAGE_TYPES:
            el_name = el.get("name")
            if el_name:
                valid_names.append(el_name.lower())
                
    missing = []
    for item in must_have:
        item_lower = item.lower()
        matched = False
        for vn in valid_names:
            if item_lower in vn:
                matched = True
                break
        if not matched:
            missing.append(item)
            
    present = []
    for item in must_not_have:
        item_lower = item.lower()
        matched = False
        for vn in valid_names:
            if item_lower in vn:
                matched = True
                break
        if matched:
            present.append(item)
            
    ok = found and not missing and not present
    
    return {
        "name": name,
        "ok": ok,
        "found": found,
        "missing": missing,
        "present": present
    }


def run_check(name: str, checks: dict, snapshot_fn, title: str = None) -> dict:
    if name not in checks:
        return {"ok": False, "error": "unknown_check", "name": name}
        
    chk = checks[name]
    target_title = title if title is not None else chk.get("title")
    
    try:
        snap = snapshot_fn(target_title)
    except Exception as e:
        import action_backend as ab
        if isinstance(e, ab.SafetyStop):
            return {"ok": False, "name": name, "safety_stop": str(e)}
        raise e
        
    # 만약 snapshot 내부나 외부에서 check_stop_ui 등이 SafetyStop을 던지는 경우 처리
    # 설계서 상 run_check는 snapshot_fn이 SafetyStop을 발생시킬 수 있음
    return evaluate(snap, chk)


def main():
    parser = argparse.ArgumentParser(description="Dive Check CLI")
    parser.add_argument("--check", help="Check name")
    parser.add_argument("--title", help="Window title override")
    parser.add_argument("--list", action="store_true", help="List all check names")
    
    args = parser.parse_args()
    
    checks = load_checks()
    
    if args.list:
        for k in sorted(checks.keys()):
            print(k)
        return 0
        
    if not args.check:
        parser.print_help()
        return 2
        
    if args.check not in checks:
        print(json.dumps({"ok": False, "error": "unknown_check", "name": args.check}, ensure_ascii=False))
        return 2
        
    import bg_backend
    from action_backend import SafetyStop
    
    def snapshot_fn(t):
        snap = bg_backend.uia_snapshot(t)
        bg_backend.check_stop_ui(snap)
        return snap
        
    chk = checks[args.check]
    target_title = args.title if args.title is not None else chk.get("title")
    
    try:
        res = run_check(args.check, checks, snapshot_fn, title=target_title)
    except SafetyStop as e:
        print(json.dumps({"ok": False, "name": args.check, "safety_stop": str(e)}, ensure_ascii=False))
        return 3
    except Exception as e:
        # 기타 예외 시 안전 정지 또는 불합격 처리
        import action_backend as ab
        if isinstance(e, ab.SafetyStop):
            print(json.dumps({"ok": False, "name": args.check, "safety_stop": str(e)}, ensure_ascii=False))
            return 3
        print(json.dumps({"ok": False, "error": str(e), "name": args.check}, ensure_ascii=False))
        return 2
        
    if "safety_stop" in res:
        print(json.dumps(res, ensure_ascii=False))
        return 3
        
    print(json.dumps(res, ensure_ascii=False))
    
    if res.get("ok"):
        return 0
    else:
        return 2


if __name__ == "__main__":
    sys.exit(main())
