"""경제 쇼츠 변형 차트 5종 (순수 SVG 문자열, 외부 의존 0, 비용 0원).
규격: docs/specs/econ_variant_charts.md. 모든 함수는 viewBox 0 0 800 600 SVG 문자열을 반환한다."""
from __future__ import annotations

import math
from html import escape

PALETTE = {
    "bg": "#0B1220", "panel": "#131C2E", "grid": "#2A3650", "text": "#F4F6FA", "mute": "#8A96AD",
    "red": "#D4162B", "red_dark": "#7A0A16",           # CNN 딥레드
    "blue": "#3B82F6", "teal": "#14B8A6", "amber": "#F5B301", "violet": "#8B5CF6",  # 보조 4색
}
P = PALETTE
FONT = "font-family=\"'Malgun Gothic','Noto Sans KR',sans-serif\""
_W, _H = 800, 600


def _wrap(body: str, defs: str = "", title: str = "") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_W} {_H}" width="{_W}" height="{_H}" {FONT}>'
            f'<defs>{defs}</defs><rect width="{_W}" height="{_H}" rx="28" fill="{P["bg"]}"/>'
            f'{_title(title)}{body}</svg>')


def _title(t: str) -> str:
    return f'<text x="40" y="60" fill="{P["mute"]}" font-size="26" font-weight="700">{escape(t)}</text>' if t else ""


def _txt(x, y, s, size=28, fill=None, anchor="start", weight=700):
    return (f'<text x="{x}" y="{y}" fill="{fill or P["text"]}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(s))}</text>')


def cliff_line(values, label: str, end_text: str, drop_from: int | None = None, title: str = "") -> str:
    """붉은 절벽 꺾은선. values: 숫자 리스트(≥3). drop_from: 낙폭 시작 인덱스(기본=최고점)."""
    if len(values) < 3:
        raise ValueError("cliff_line: values ≥ 3")
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    x0, x1, y0, y1 = 60, 740, 170, 470
    pts = [(x0 + (x1 - x0) * i / (len(values) - 1), y1 - (y1 - y0) * (v - lo) / span) for i, v in enumerate(values)]
    k = values.index(hi) if drop_from is None else drop_from
    k = max(0, min(k, len(values) - 2))
    path = lambda a, b: "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts[a:b + 1])
    ex, ey = pts[-1]
    grid = "".join(f'<line x1="{x0}" x2="{x1}" y1="{y}" y2="{y}" stroke="{P["grid"]}" stroke-dasharray="4 8"/>'
                   for y in (y0, (y0 + y1) / 2, y1))
    defs = (f'<linearGradient id="cl_g" x1="0" x2="1"><stop offset="0" stop-color="{P["red"]}" stop-opacity=".55"/>'
            f'<stop offset="1" stop-color="{P["red"]}"/></linearGradient>')
    body = (grid
            + f'<path d="{path(0, k)}" fill="none" stroke="{P["mute"]}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>'
            + f'<path d="{path(k, len(pts) - 1)}" fill="none" stroke="url(#cl_g)" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/>'
            + f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="26" fill="{P["red"]}" opacity=".25"/>'
            + f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="13" fill="{P["red"]}" stroke="{P["text"]}" stroke-width="4"/>'
            + _txt(740, 100, end_text, 64, P["red"], "end", 900)
            + _txt(40, 540, label, 30, P["mute"]))
    return _wrap(body, defs, title)


def pressure_ring(ratio: float, center_text: str, caption: str = "", title: str = "") -> str:
    """게이지/도넛 압박 링. ratio 0~1 (한계치 대비 채움). 80% 이상이면 붉은색, 미만은 앰버."""
    r = max(0.0, min(1.0, float(ratio)))
    cx, cy, rad, sw = 400, 290, 165, 52
    circ = 2 * math.pi * rad
    col = P["red"] if r >= 0.8 else P["amber"]
    ticks = "".join(
        f'<line x1="{cx + (rad + 44) * math.cos(a):.1f}" y1="{cy + (rad + 44) * math.sin(a):.1f}" '
        f'x2="{cx + (rad + 56) * math.cos(a):.1f}" y2="{cy + (rad + 56) * math.sin(a):.1f}" stroke="{P["mute"]}" stroke-width="3"/>'
        for a in (math.radians(d - 90) for d in range(0, 360, 30)))
    body = (ticks
            + f'<circle cx="{cx}" cy="{cy}" r="{rad}" fill="none" stroke="{P["panel"]}" stroke-width="{sw}"/>'
            + f'<circle cx="{cx}" cy="{cy}" r="{rad}" fill="none" stroke="{col}" stroke-width="{sw}" stroke-linecap="round" '
              f'stroke-dasharray="{circ * r:.1f} {circ:.1f}" transform="rotate(-90 {cx} {cy})"/>'
            + _txt(cx, cy + 28, center_text, 88, P["text"], "middle", 900)
            + (_txt(cx, 565, caption, 30, P["mute"], "middle") if caption else ""))
    return _wrap(body, "", title)


def waterfall_drop(start: float, end: float, unit: str = "p", title: str = "") -> str:
    """워터폴 낙차 기둥. 기준선(점선)에서 start→end 낙차 강조. 낙차 텍스트는 자동 계산."""
    top, bot = max(start, end), min(start, end)
    lo = bot - (top - bot) * 0.6
    sy = lambda v: 480 - 340 * (v - lo) / ((top - lo) or 1)
    ys, ye = sy(start), sy(end)
    diff = end - start
    sign = "+" if diff > 0 else "-"
    d_col = P["teal"] if diff > 0 else P["red"]
    body = (f'<line x1="40" x2="760" y1="{ys:.1f}" y2="{ys:.1f}" stroke="{P["mute"]}" stroke-width="3" stroke-dasharray="10 8"/>'
            + f'<rect x="110" y="{ys:.1f}" width="170" height="{480 - ys:.1f}" rx="10" fill="{P["blue"]}"/>'
            + f'<rect x="520" y="{ye:.1f}" width="170" height="{480 - ye:.1f}" rx="10" fill="{P["red"] if diff < 0 else P["teal"]}"/>'
            + f'<rect x="300" y="{min(ys, ye):.1f}" width="200" height="{abs(ye - ys):.1f}" fill="{d_col}" opacity=".22"/>'
            + f'<line x1="310" x2="310" y1="{ys:.1f}" y2="{ye:.1f}" stroke="{d_col}" stroke-width="8"/>'
            + _txt(410, (ys + ye) / 2 + 20, f"{sign}{abs(diff):.1f}{unit}", 56, d_col, "middle", 900)
            + _txt(195, ys - 16, f"{start:g}", 40, P["text"], "middle")
            + _txt(605, ye - 16, f"{end:g}", 40, P["text"], "middle")
            + f'<line x1="40" x2="760" y1="480" y2="480" stroke="{P["grid"]}" stroke-width="3"/>')
    return _wrap(body, "", title)


def impact_treemap(items, title: str = "") -> str:
    """비율 트리맵. items: [(라벨, 값), ...] 2~4개. 가장 큰 항목=딥레드, 나머지 보조색. 좌→우 슬라이스 배치."""
    if not 2 <= len(items) <= 4:
        raise ValueError("impact_treemap: items 2~4")
    items = sorted(items, key=lambda t: -t[1])
    total = sum(v for _, v in items) or 1
    X, Y, W, H, gap = 40, 90, 720, 450, 8
    cols = [P["red"], P["blue"], P["teal"], P["amber"]]
    big = items[0]
    bw = (W - gap) * big[1] / total if len(items) > 1 else W
    rects = [(X, Y, bw, H, big, cols[0])]
    rest = items[1:]
    rtot = sum(v for _, v in rest) or 1
    ry, rx, rw = Y, X + bw + gap, W - bw - gap
    for i, (lab, v) in enumerate(rest):
        h = (H - gap * (len(rest) - 1)) * v / rtot
        rects.append((rx, ry, rw, h, (lab, v), cols[i + 1]))
        ry += h + gap
    out = []
    for x, y, w, h, (lab, v), c in rects:
        pct = f"{v / total * 100:.0f}%"
        fs = 64 if w * h > 60000 else 34
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="14" fill="{c}"/>'
                   + _txt(x + w / 2, y + h / 2 + fs * 0.1, pct, fs, "#fff", "middle", 900)
                   + _txt(x + w / 2, y + h / 2 + fs * 0.1 + max(26, fs * .55), lab, max(22, fs * .45), "#fff", "middle"))
    return _wrap("".join(out), "", title)


def timeline_pin(events, deadline_label: str, title: str = "") -> str:
    """타임라인 핀 카운트다운. events: 사건 라벨 1~3개(순서대로), deadline_label: 마지막 마감 핀(예: 'D+150')."""
    if not 1 <= len(events) <= 3:
        raise ValueError("timeline_pin: events 1~3")
    n = len(events) + 1
    xs = [90 + (540 * i / (n - 1)) for i in range(n)]
    y = 330
    defs = (f'<radialGradient id="tp_s"><stop offset="0" stop-color="{P["red"]}" stop-opacity=".7"/>'
            f'<stop offset="1" stop-color="{P["red"]}" stop-opacity="0"/></radialGradient>')
    body = f'<line x1="{xs[0]}" x2="{xs[-1]}" y1="{y}" y2="{y}" stroke="{P["grid"]}" stroke-width="8" stroke-linecap="round"/>'
    body += f'<line x1="{xs[0]}" x2="{xs[-1]}" y1="{y}" y2="{y}" stroke="{P["mute"]}" stroke-width="8" stroke-linecap="round" stroke-dasharray="{xs[-2] - xs[0]:.0f} 9999"/>'
    for i, (x, lab) in enumerate(zip(xs, list(events) + [deadline_label])):
        last = i == n - 1
        if last:
            body += f'<ellipse cx="{x:.0f}" cy="{y}" rx="110" ry="140" fill="url(#tp_s)"/>'
        c = P["red"] if last else P["blue"]
        r = 30 if last else 20
        body += (f'<line x1="{x:.0f}" x2="{x:.0f}" y1="{y - 90 if last else y - 60}" y2="{y}" stroke="{c}" stroke-width="5"/>'
                 f'<circle cx="{x:.0f}" cy="{y}" r="{r}" fill="{c}" stroke="{P["text"]}" stroke-width="4"/>'
                 + _txt(x, y - (110 if last else 76), lab, 60 if last else 30, P["red"] if last else P["text"], "middle", 900 if last else 700))
        if 0 < i < n - 1:
            pass
    return _wrap(body, defs, title)


CHARTS = {"cliff_line": cliff_line, "pressure_ring": pressure_ring, "waterfall_drop": waterfall_drop,
          "impact_treemap": impact_treemap, "timeline_pin": timeline_pin}


def render_svg(kind: str, **kw) -> str:
    if kind not in CHARTS:
        raise KeyError(f"unknown chart: {kind}")
    return CHARTS[kind](**kw)


def check_no_repeat(kinds: list[str]) -> list[int]:
    """한 쇼츠 안 동일 차트 2회 연속 금지. 위반 인덱스(뒤쪽 컷) 리스트 반환 — 빈 리스트면 통과."""
    return [i for i in range(1, len(kinds)) if kinds[i] == kinds[i - 1]]
