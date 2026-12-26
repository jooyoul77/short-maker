"""UFO² UIA 눈(별도 venv 서브프로세스, VRAM 0): 창 제목 부분일치 → 요소 목록 JSON.
사용: <ufo2 venv python> uia_cli.py <제목조각> <out.json> [--pid N]"""
import json, sys, time

MAX_DEPTH = 30  # 웹 본문(Chrome_RenderWidgetHostHWND 이하)이 12단 넘게 깊음


def main():
    import uiautomation as auto
    sub, out = sys.argv[1], sys.argv[2]
    t0 = time.time()
    w = None
    for top in auto.GetRootControl().GetChildren():
        if sub.lower() in (top.Name or "").lower():
            w = top; break
    if w is None:
        json.dump({"found": False, "elements": []}, open(out, "w", encoding="utf-8")); return
    els = []

    def walk(c, d=0):
        for ch in c.GetChildren():
            r = ch.BoundingRectangle
            els.append({"type": ch.ControlTypeName, "name": ch.Name or "", "id": ch.AutomationId or "",
                        "rect": [r.left, r.top, r.right, r.bottom]})
            if d < MAX_DEPTH:
                walk(ch, d + 1)
    walk(w)
    json.dump({"found": True, "title": w.Name, "elements": els, "walk_s": round(time.time() - t0, 3)},
              open(out, "w", encoding="utf-8"), ensure_ascii=False)


main()
