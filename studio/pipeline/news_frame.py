"""news_frame — 2단 로어서드(96px) · 이슈 뱃지 · L1/L5 프레임 합성(#319 1단계). RGBA 1920x1080, 외부 이미지 0."""
from __future__ import annotations

from PIL import Image, ImageDraw

from stats_longform import layouts as L
from studio.pipeline import cards as C

__all__ = ["lower_third", "issue_badge", "compose_frame", "density"]
WM_TEXT = "숫자로 읽는 세상"


def _canvas():
    im = Image.new("RGBA", (L.W, L.H), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def lower_third(chips: list[str], line: str) -> Image.Image:
    im, d = _canvas()
    y0 = L.H - L.LOWER_H     # 984
    d.rectangle((0, y0, L.W, L.H), fill=(7, 14, 36, 238))
    d.rectangle((0, y0, L.W, y0 + 3), fill=C._rgba(C.GOLD))
    ay = y0 + 5                                       # A단(984~1030) 안에서 높이 36 칩
    x = 60
    if chips:
        im.alpha_composite(C.pill("리포트", "coral", (170, 36), 32), (x, ay))
        x += 170 + 12
        for c in chips[:3]:
            w = max(100, 24 + 28 * len(c[:8]))
            im.alpha_composite(C.pill(c[:8], "navy", (w, 36), 28), (x, ay))
            x += w + 12
    if line:
        t, pt = C.fit_text(d, line, L.W - 120, 34, 30)
        if len(line) > 32:
            t, pt = C.fit_text(d, line[:32], L.W - 120, 30, 30)
        d.text((60, 1030 + 25), t, font=C._font(C.FONT_BOLD, pt), fill=C._rgba(C.TEXT), anchor="lm")
    return im


def issue_badge(kind: str, issue: str) -> Image.Image:
    if kind not in ("속보", "분석", "전망"):
        raise ValueError(f"뱃지 종류는 속보|분석|전망: {kind}")
    im, d = _canvas()
    f = C._font(C.FONT_BOLD, 34)
    issue = issue[:12] if len(issue) > 12 else issue
    tw = int(d.textlength(issue, font=f))
    right = max(456, 36 + 110 + 14 + tw + 20)         # 이슈 글자가 길면 배경만 늘린다(태그 영역 안)
    d.rounded_rectangle((36, 24, right, 84), radius=10, fill=(7, 14, 36, 200))
    im.alpha_composite(C.pill(kind, "coral", (100, 48), 30), (42, 30))
    d.text((156, 54), issue, font=f, fill=(255, 255, 255, 255), anchor="lm")
    d.text((1872, 52), WM_TEXT, font=C._font(C.FONT_BOLD, 30), fill=C._rgba(C.GOLD), anchor="rm")
    return im


def _subtitle(im, d, text):
    zx0, zy0, zx1, zy1 = L.ZONES["subtitle"]
    t, pt = C.fit_text(d, text, 1200, 54, 40)         # 16자 초과 자막은 줄지 않고 폭만 줄여 한 줄 유지
    d.text(((zx0 + zx1) / 2, (zy0 + zy1) / 2), t, font=C._font(C.FONT_BOLD, pt), fill=(255, 255, 255, 255),
           anchor="mm", stroke_width=4, stroke_fill=(0, 0, 0, 255))


def compose_frame(layout: str, card: dict, chapter: dict) -> Image.Image:
    im, d = _canvas()
    co = L.COORDS[layout]
    news = chapter.get("news")
    if news:
        im.alpha_composite(issue_badge(news.get("tag", "분석"), news.get("headline", "")))
    if layout == "L1":
        kept, dropped = C.split_chips(card.get("chips") or [], chapter.get("chips") or [])
        hc = C.headline_card({**card, "chips": kept})
        im.info["dropped_chips"] = dropped
        im.alpha_composite(hc, (co["card"][0], co["card"][1]))
        for i, k in enumerate((card.get("kpis") or [])[:3]):
            x0, y0, x1, y1 = co["kpis"][i]
            im.alpha_composite(C.kpi_tile(k["label"], k["value"], (x1 - x0, y1 - y0)), (x0, y0))
    elif layout == "L5":
        x0, y0, x1, y1 = co["chip"]
        im.alpha_composite(C.pill(card.get("label", ""), "gold", (x1 - x0, y1 - y0), 38), (x0, y0))
        x0, y0, x1, y1 = co["number"]
        im.alpha_composite(C.big_number(card, (x1 - x0, y1 - y0)), (x0, y0))
        if card.get("caption"):
            x0, y0, x1, y1 = co["caption"]
            t, pt = C.fit_text(d, card["caption"], x1 - x0, 52, 40)
            d.text(((x0 + x1) / 2, (y0 + y1) / 2), t, font=C._font(C.FONT_BOLD, pt), fill=C._rgba(C.TEXT),
                   anchor="mm", stroke_width=3, stroke_fill=(0, 0, 0, 255))
        bars = card.get("bars")
        if bars:
            x0, y0, x1, y1 = co["spark"]
            vl = [b.get("text") for b in bars]
            im.alpha_composite(C.spark_bars([b["value"] for b in bars], [b["label"] for b in bars],
                                            (x1 - x0, y1 - y0), vl), (x0, y0))
        if card.get("src") or card.get("date"):
            x0, y0, x1, y1 = co["src"]
            s = " · ".join(x for x in (card.get("src"), card.get("date")) if x)
            d.text((x0, (y0 + y1) / 2), s, font=C._font(C.FONT_REG, 28), fill=C._rgba(C.DIM), anchor="lm")
    else:
        raise ValueError(f"1단계는 L1·L5 만 지원: {layout}")
    if chapter.get("chips") or chapter.get("line"):
        im.alpha_composite(lower_third(chapter.get("chips") or [], chapter.get("line", "")))
    if chapter.get("subtitle"):
        _subtitle(im, d, chapter["subtitle"])
    im.info["layout"] = layout
    return im


def density(boxes) -> float:
    """sum(면적)/(1920*1080). 겹침은 단순 합(근사) — 313 §E 지표 1 과 같은 정의."""
    return sum((b["box"][2] - b["box"][0]) * (b["box"][3] - b["box"][1]) for b in boxes) / (L.W * L.H)
