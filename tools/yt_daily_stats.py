import argparse
import re
import sys
from pathlib import Path


def parse_stats(text: str) -> dict:
    lines = [line.strip() for line in text.splitlines()]
    
    subs = None
    if "현재 구독자 수" in lines:
        idx = lines.index("현재 구독자 수")
        if idx + 1 < len(lines):
            try:
                subs = int(lines[idx + 1])
            except ValueError:
                pass

    delta28 = None
    for line in lines:
        m = re.search(r"([+-]\d+)\s*\(지난 28일", line)
        if m:
            try:
                delta28 = int(m.group(1))
            except ValueError:
                pass
            break

    views28 = None
    for line in lines:
        if line.startswith("조회수\t"):
            parts = line.split("\t")
            if len(parts) >= 2:
                views28 = parts[1].strip()
            break
        elif "조회수" in line:
            parts = line.split("\t")
            if len(parts) >= 2 and parts[0].strip() == "조회수":
                views28 = parts[1].strip()
                break

    top = []
    if "인기 콘텐츠" in lines:
        try:
            start_idx = lines.index("인기 콘텐츠")
            # "지난 48시간" 줄 찾기
            h48_idx = -1
            for i in range(start_idx, len(lines)):
                if "지난 48시간" in lines[i]:
                    h48_idx = i
                    break
            
            if h48_idx != -1:
                content_lines = lines[h48_idx + 1:]
                # 제목 줄, 공백/탭 줄 건너뛰고 숫자만인 줄을 짝지어 "제목 숫자" 문자열 목록(최대 3개)
                i = 0
                while i < len(content_lines) and len(top) < 3:
                    # 유효한 제목 후보 찾기 (빈 줄이거나 숫자만 있는 줄은 건너뜀)
                    while i < len(content_lines) and (not content_lines[i] or content_lines[i].isdigit()):
                        i += 1
                    if i >= len(content_lines):
                        break
                    title = content_lines[i]
                    i += 1
                    
                    # 다음 숫자 줄 찾기
                    while i < len(content_lines) and not content_lines[i].isdigit():
                        i += 1
                    if i >= len(content_lines):
                        break
                    number = content_lines[i]
                    i += 1
                    
                    top.append(f"{title} {number}")
        except Exception:
            pass

    return {
        "subs": subs,
        "delta28": delta28,
        "views28": views28,
        "top": top
    }


def format_message(stats: dict, goal: int) -> str:
    subs = stats.get("subs")
    if subs is None:
        return "스튜디오 수치 읽기 실패"
    
    delta = stats.get("delta28")
    views = stats.get("views28", "")
    
    if delta is not None:
        delta_str = f"(28일 {delta:+d})"
    else:
        delta_str = ""
        
    remains = goal - subs
    
    # 공백 정돈
    parts = [f"구독자 {subs}명{delta_str}"]
    if views:
        parts.append(f"조회수 {views}")
    parts.append(f"목표 {goal}명까지 {remains}명")
    
    return " · ".join(parts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--goal", type=int, default=50)
    parser.add_argument("--port", type=int, default=9333)
    parser.add_argument("--no-send", action="store_true")
    args = parser.parse_args()

    text = ""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{args.port}")
            context = browser.contexts[0]  # 로그인된 기존 컨텍스트(새 컨텍스트는 로그인 없음)
            page = context.new_page()
            page.goto("https://studio.youtube.com")
            page.wait_for_timeout(7000)
            text = page.locator("body").inner_text()
            page.close()
            context.close()
    except Exception:
        print("디버그 크롬 꺼짐(스튜디오 수치 못 읽음)")
        return 0

    stats = parse_stats(text)
    msg = format_message(stats, args.goal)
    print(msg)

    if not args.no_send:
        try:
            parent_dir = Path(__file__).resolve().parent.parent
            agent_path = parent_dir / "Test" / "gui_agent_v1"
            if agent_path.exists() and str(agent_path) not in sys.path:
                sys.path.insert(0, str(agent_path))
            import dive_notify
            dive_notify.notify(msg)
        except Exception:
            pass

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
