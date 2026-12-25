"""layout_safe_gate (#8065319076 코드화): 1080x1920 안전 영역 침범·박스/텍스트 클리핑 검사.
입력 요소: {"id","kind"(subtitle|title|box|...),"x","y","w","h","text"?,"font_px"?,"text_w"?,"text_h"?}
 (x,y 는 좌상단 px). 규칙:
  - 캔버스 밖으로 나감 → clip_canvas
  - 상단 TOP_UNSAFE 미만 / 하단 BOTTOM_UNSAFE 초과 영역 침범 → unsafe_top / unsafe_bottom
    (자막 y≈1425 중심은 하단 한계 안쪽. 플랫폼 UI 가림 영역 = 하단 1500 이후, 상단 220 이전)
  - 우측 UI 버튼 열: x > RIGHT_UI_X 이고 y 가 RIGHT_UI_Y 범위인 요소 → unsafe_right (full-bleed 배경 kind=bg 는 제외)
  - 텍스트가 박스보다 큼(text_w/h 실측 또는 글자수×font_px 추정) → clip_text
사용: python tools/layout_safe_gate.py layout.json  (요소 리스트 또는 {"elements":[...]}), FAIL 이면 종료코드 1."""
import json, sys

CW, CH = 1080, 1920
TOP_UNSAFE = 220
BOTTOM_UNSAFE = 1500
RIGHT_UI_X = 960
RIGHT_UI_Y = (900, 1500)
EXEMPT_KINDS = {"bg", "background"}


def _est_text(el):
    t = el.get("text")
    fp = el.get("font_px")
    if not t or not fp:
        return el.get("text_w"), el.get("text_h")
    lines = str(t).split("\n")
    wide = lambda s: sum(fp if ord(c) > 0x2E80 else fp * 0.55 for c in s)
    tw = el.get("text_w") or max(wide(s) for s in lines)
    th = el.get("text_h") or len(lines) * fp * 1.2
    return tw, th


def check(elements):
    issues = []
    for el in elements:
        if el.get("kind") in EXEMPT_KINDS:
            continue
        i, x, y, w, h = el.get("id", "?"), el["x"], el["y"], el["w"], el["h"]
        add = lambda rule, msg: issues.append({"id": i, "rule": rule, "msg": msg})
        if x < 0 or y < 0 or x + w > CW or y + h > CH:
            add("clip_canvas", f"캔버스 밖 ({x},{y},{w}x{h})")
        if y < TOP_UNSAFE:
            add("unsafe_top", f"상단 안전선 {TOP_UNSAFE} 침범 (y={y})")
        if y + h > BOTTOM_UNSAFE:
            add("unsafe_bottom", f"하단 안전선 {BOTTOM_UNSAFE} 침범 (하단={y + h})")
        if x + w > RIGHT_UI_X and y < RIGHT_UI_Y[1] and y + h > RIGHT_UI_Y[0]:
            add("unsafe_right", f"우측 UI 열 {RIGHT_UI_X}px 침범")
        tw, th = _est_text(el)
        if (tw and tw > w) or (th and th > h):
            add("clip_text", f"텍스트 {tw and round(tw)}x{th and round(th)} > 박스 {w}x{h}")
    return {"verdict": "FAIL" if issues else "PASS", "issues": issues}


def main(argv):
    data = json.load(open(argv[0], encoding="utf-8"))
    r = check(data["elements"] if isinstance(data, dict) else data)
    print(r["verdict"], f'{len(r["issues"])}건')
    for it in r["issues"]:
        print(f'  [{it["id"]}] {it["rule"]}: {it["msg"]}')
    return 0 if r["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
