"""layouts — 롱폼 1920x1080 레이아웃 좌표 단일 원본(#313 설계 · #319 1단계 = L1·L5)."""
from __future__ import annotations

import math
import os

LAYOUTS_ON = False           # 기본 OFF. 켜는 법: 환경변수 LAYOUTS_ON=1 또는 longform_render --layouts
W, H = 1920, 1080
NAVY, PANEL, GOLD, CORAL, TEXT, DIM = "#0B1630", "#0F1E3F", "#F2B84B", "#FF6B6B", "#EAF0FF", "#8FA3C9"
ZONES = {"tag": (36, 24, 290, 80), "watermark": (1600, 24, 1872, 84),
         "content": (60, 104, 1860, 880), "subtitle": (528, 897, 1392, 962),
         "lower_third": (0, 984, 1920, 1080), "pip": (1580, 664, 1880, 964)}
PIP_CIRCLE = (1730, 814, 150)   # 중심 x, y, 반지름
LOWER_H = 96                  # 2단 로어서드 높이(현행 78 → 96)
LAYOUTS = {"L1", "L5", "L2", "L3", "L4", "chart"}
COORDS = {
    "L1": {"card": (60, 120, 1160, 780), "kicker": (96, 148, 300, 200), "headline": (96, 232, 1124, 392),
           "highlight": (96, 392, 1124, 414), "sub": (96, 420, 1124, 520), "src": (96, 700, 1124, 748),
           "kpis": [(1200, 120, 1860, 288), (1200, 304, 1860, 472), (1200, 488, 1860, 656)],
           "chips": (60, 800, 1160, 860)},
    "L5": {"chip": (660, 200, 1260, 262), "number": (210, 290, 1710, 590), "caption": (360, 610, 1560, 690),
           "spark": (760, 712, 1360, 852), "src": (60, 832, 700, 876)},
}
# 글자 크기(px). 원본 지시서의 이름은 TEXT 였으나 색 상수 TEXT 와 충돌해 TEXT_PT 로 둔다.
TEXT_PT = {"L1": {"kicker": 32, "headline": 64, "headline_line": 80, "sub": 36, "src": 28,
                  "kpi_label": 28, "kpi_value": 76, "kpi_value_min": 52, "chip": 32},
           "L5": {"chip": 38, "number": 320, "number_min": 200, "caption": 52, "src": 28}}
LIMITS = {"L1": {"headline_line": 15, "headline_lines": 2, "sub": 40, "src": 28, "chip": 8, "chips": 3,
                 "kpi_label": 10, "kpi_value": 9},
          "L5": {"chip": 10, "number": 8, "caption": 24, "src": 28}}


def layouts_on() -> bool:
    return LAYOUTS_ON or os.environ.get("LAYOUTS_ON", "0") == "1"


def route(scene: dict, sentence: str = "") -> str:
    """장면 → 레이아웃. 1단계는 card.kind 로만 판단(핵심 숫자 자동 라우팅은 2단계)."""
    if scene.get("layout"):
        if scene["layout"] not in LAYOUTS:
            raise ValueError(f"알 수 없는 layout: {scene['layout']}")
        return scene["layout"]
    kind = (scene.get("card") or {}).get("kind")
    if scene.get("split") is not None:
        return "L3"
    if kind == "kpi":
        return "L5"
    if kind == "headline":
        return "L1"
    if kind == "callout":
        return "L4"
    if scene.get("chart") is not None:
        return "chart"
    return "L2"


def boxes_for(layout: str, card: dict | None = None) -> list[dict]:
    card = card or {}
    c = COORDS[layout]
    out: list[dict] = []

    def add(kind, name, box):
        out.append({"kind": kind, "name": name, "box": list(box)})

    if layout == "L1":
        add("card", "card_bg", c["card"])
        add("text", "kicker", c["kicker"])
        add("text", "headline", c["headline"])
        add("text", "src", c["src"])
        for i, _ in enumerate((card.get("kpis") or [])[:3]):
            add("kpi", f"kpi{i + 1}", c["kpis"][i])
        if card.get("chips"):
            add("chips", "chips", c["chips"])
    elif layout == "L5":
        add("text", "chip", c["chip"])
        add("number", "number", c["number"])
        add("text", "caption", c["caption"])
        add("text", "src", c["src"])
        if card.get("spark") or card.get("bars"):
            add("spark", "spark", c["spark"])
    else:
        raise ValueError(f"1단계는 L1·L5 만 지원: {layout}")
    return out


def overlap(a, b) -> tuple[int, int]:
    return (min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1]))


def _hits_circle(box, circle=PIP_CIRCLE) -> bool:
    cx, cy, r = circle
    nx = min(max(cx, box[0]), box[2])
    ny = min(max(cy, box[1]), box[3])
    return math.hypot(nx - cx, ny - cy) < r


def check_boxes(boxes, zones=None) -> list[str]:
    """위반 사유 목록(빈 리스트 = 통과). 예외를 던지지 않는다."""
    z = zones or ZONES
    bad: list[str] = []
    try:
        cx0, cy0, cx1, cy1 = z["content"]
        for b in boxes:
            x0, y0, x1, y1 = b["box"]
            nm = b.get("name", b.get("kind", "?"))
            if x0 < cx0 or y0 < cy0 or x1 > cx1 or y1 > cy1:
                bad.append(f"{nm}: content 영역 밖 {b['box']}")
            if _hits_circle(b["box"]):
                bad.append(f"{nm}: PIP 원과 겹침")
            w, h = overlap(b["box"], z["subtitle"])
            if w > 0 and h > 0:
                bad.append(f"{nm}: 자막 영역과 겹침")
    except Exception as e:  # noqa: BLE001
        bad.append(f"check_boxes 오류: {e}")
    return bad
