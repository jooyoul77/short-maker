import argparse
import json
import re
import sys
import subprocess
from pathlib import Path

PAGE_TYPES = {
    "TextControl",
    "HyperlinkControl",
    "ButtonControl",
    "EditControl",
    "CheckBoxControl",
    "RadioButtonControl",
    "ListItemControl",
    "HeaderControl",
    "ComboBoxControl",
    "TabItemControl",
}


def mask(text: str) -> str:
    # 이메일 주소 가리기
    text = re.sub(r'[\w\.-]+@[\w\.-]+\.\w+', '***', text)
    # 11자리 이상 숫자열 가리기
    text = re.sub(r'\d{11,}', '***', text)
    return text


def page_elements(snap: dict) -> list[dict]:
    elements = snap.get("elements", [])
    doc_index = -1
    for i, el in enumerate(elements):
        if el.get("type") == "DocumentControl":
            doc_index = i
            break
    if doc_index != -1:
        return elements[doc_index + 1:]
    return elements


def visible_lines(snap: dict, limit: int = 60, page: bool = False) -> list[str]:
    elements = page_elements(snap) if page else snap.get("elements", [])
    seen = set()
    result = []
    
    for el in elements:
        control_type = el.get("type", "")
        if page and control_type not in PAGE_TYPES:
            continue
            
        name = el.get("name")
        if not name:
            continue
            
        # 줄바꿈 및 연속 공백 정리
        trimmed_name = re.sub(r'\s+', ' ', name).strip()
        if not trimmed_name:
            continue
        
        if control_type.endswith("Control"):
            control_type = control_type[:-7]
            
        line = f"{control_type}: {trimmed_name}"
        line = mask(line)
        
        prefix = f"{control_type}: "
        max_name_len = 80
        if len(trimmed_name) > max_name_len:
            trimmed_name = trimmed_name[:max_name_len]
            line = f"{prefix}{trimmed_name}"
            line = mask(line)
            
        if line not in seen:
            seen.add(line)
            result.append(line)
            if len(result) >= limit:
                break
                
    return result


def has_text(snap: dict, needle: str, page: bool = False) -> bool:
    if not needle:
        return False
    needle_lower = needle.lower()
    elements = page_elements(snap) if page else snap.get("elements", [])
    for el in elements:
        control_type = el.get("type", "")
        if page and control_type not in PAGE_TYPES:
            continue
        name = el.get("name", "")
        if name and needle_lower in name.lower():
            return True
    return False


def report(snap: dict, needle: str = None, limit: int = 60, page: bool = False) -> dict:
    found = snap.get("found", False)
    title = snap.get("title", "")
    
    if not found:
        has_n = False if needle is not None else None
        return {
            "found": False,
            "title": title,
            "lines": [],
            "needle": needle,
            "has_needle": has_n
        }
        
    lines = visible_lines(snap, limit=limit, page=page)
    has_n = has_text(snap, needle, page=page) if needle is not None else None
    
    return {
        "found": True,
        "title": title,
        "lines": lines,
        "needle": needle,
        "has_needle": has_n
    }


def main():
    parser = argparse.ArgumentParser(description="Dive See CLI")
    parser.add_argument("--title", required=True, help="Window title")
    parser.add_argument("--needle", help="Search text")
    parser.add_argument("--shot", action="store_true", help="Capture screenshot")
    parser.add_argument("--send", action="store_true", help="Send preview via telegram")
    parser.add_argument("--limit", type=int, default=60, help="Line limit")
    parser.add_argument("--page", action="store_true", help="Page mode filtering")
    
    args = parser.parse_args()
    
    # 지연 import
    import bg_backend
    import perception
    from action_backend import SafetyStop
    
    snap = bg_backend.uia_snapshot(args.title)
    
    try:
        bg_backend.check_stop_ui(snap)
    except SafetyStop as e:
        print(json.dumps({"safety_stop": str(e)}, ensure_ascii=False))
        return 3
        
    rep = report(snap, needle=args.needle, limit=args.limit, page=args.page)
    
    shot_path = None
    if args.shot or args.send:
        try:
            png_path, meta = perception.capture(args.title)
            shot_path = str(png_path)
            rep["shot"] = shot_path
        except Exception as e:
            rep["shot_error"] = str(e)
            
    if args.send:
        # 저장소 루트: 이 파일(Test/gui_agent_v1/dive_see.py) 기준 parents[2]
        repo_root = Path(__file__).resolve().parents[2]
        script_path = repo_root / "scripts" / "send_preview_tg.py"
        
        # 요약 3줄 생성
        lines_summary = "\n".join(rep.get("lines", [])[:3])
        caption = f"Title: {rep.get('title')}\nFound: {rep.get('found')}\n{lines_summary}"
        if not shot_path:
            shot_path = ""
            
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            subprocess.run(
                [sys.executable, str(script_path), caption, str(shot_path)],
                creationflags=creationflags,
                check=False
            )
        except Exception:
            pass
            
    print(json.dumps(rep, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
