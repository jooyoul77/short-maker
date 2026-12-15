"""cards — 롱폼 카드·빅넘버·KPI 타일·스파크 막대를 PIL 로 그린다(#319). 외부 이미지·네트워크 0, 전부 RGBA."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

__all__ = ["fit_text", "pill", "kpi_tile", "headline_card", "split_chips", "big_number", "spark_bars", "FONT_BOLD", "FONT_REG"]

FONT_BOLD = r"C:\Windows\Fonts\malgunbd.ttf"
FONT_REG = r"C:\Windows\Fonts\malgun.ttf"
NAVY, PANEL, GOLD, CORAL, TEXT, DIM = "#0B1630", "#0F1E3F", "#F2B84B", "#FF6B6B", "#EAF0FF", "#8FA3C9"
FORBIDDEN_KEYS = ("logo", "image", "capture", "screenshot")


def _rgba(hexcolor: str, a: float = 1.0) -> tuple[int, int, int, int]:
    h = hexcolor.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), round(255 * a))


@lru_cache(maxsize=256)
def _font(path: str | None, size: int):
    for p in (path, FONT_BOLD, FONT_REG):
        if p and Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def _len(draw, text, font, stroke=0) -> float:
    return draw.textlength(text, font=font) + 2 * stroke


def fit_text(draw, text: str, max_px: int, pt_max: int, pt_min: int, font: str | None = FONT_BOLD) -> tuple[str, int]:
    """폭이 넘으면 pt_max → pt_min 으로 2px 씩 줄이고, 그래도 넘으면 어절 단위로 잘라 … 를 붙인다."""
    for pt in range(pt_max, pt_min - 1, -2):
        if _len(draw, text, _font(font, pt)) <= max_px:
            return text, pt
    f = _font(font, pt_min)
    words = text.split(" ")
    while len(words) > 1:
        words.pop()
        cand = " ".join(words) + "…"
        if _len(draw, cand, f) <= max_px:
            return cand, pt_min
    cand = text
    while len(cand) > 1 and _len(draw, cand + "…", f) > max_px:
        cand = cand[:-1]
    return cand + "…", pt_min


def _new(size) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def pill(text: str, tone: str = "gold", size: tuple[int, int] = (204, 52), pt: int = 32) -> Image.Image:
    im, d = _new(size)
    fill, fg, outline = {"gold": (GOLD, NAVY, None), "coral": (CORAL, "#FFFFFF", None),
                         "navy": (PANEL, "#FFFFFF", GOLD)}[tone]
    d.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=10, fill=_rgba(fill),
                        outline=_rgba(outline) if outline else None, width=2 if outline else 0)
    t, s = fit_text(d, text, size[0] - 20, pt, 18)
    d.text((size[0] / 2, size[1] / 2), t, font=_font(FONT_BOLD, s), fill=_rgba(fg), anchor="mm")
    return im


def kpi_tile(label: str, value: str, size: tuple[int, int] = (660, 168), accent: str = GOLD) -> Image.Image:
    im, d = _new(size)
    d.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=8, fill=_rgba(PANEL, 0.88))
    d.rectangle((0, 0, 11, size[1] - 1), fill=_rgba(accent))
    d.text((40, 18), label, font=_font(FONT_REG, 28), fill=_rgba(DIM))
    v, s = fit_text(d, value, size[0] - 40 - 24, 76, 52)
    d.text((40, 64), v, font=_font(FONT_BOLD, s), fill=_rgba(TEXT))
    return im


def _wrap(draw, text: str, max_px: int, pt: int, max_lines: int) -> list[str]:
    f = _font(FONT_BOLD, pt)
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if cur and _len(draw, t, f) > max_px:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = fit_text(draw, lines[-1] + " …", max_px, pt, pt)[0]
    return lines


def headline_card(card: dict, size: tuple[int, int] = (1100, 660)) -> Image.Image:
    """313 L1 카드. 캔버스는 항상 size. chips(최대 3)는 카드 안 부제(300~396)와 출처(580) 사이, 로컬 y=480 에 그린다."""
    bad = [k for k in FORBIDDEN_KEYS if k in card]
    if bad:
        raise ValueError(f"카드에 쓸 수 없는 키(언론사 로고·캡처 금지): {bad}")
    chips = (card.get("chips") or [])[:3]
    w, h = size
    im, d = _new((w, h))
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=8, fill=_rgba(PANEL, 0.88))
    d.rectangle((0, 0, 11, h - 1), fill=_rgba(GOLD))
    tw = w - 72   # 본문 폭 1028
    if card.get("kicker"):
        im.alpha_composite(pill(card["kicker"].strip("[] "), "gold", (204, 52), 32), (36, 28))
    # 헤드라인 2줄(줄간 80)
    text = card.get("text", "")
    raw = text.split("\n") if "\n" in text else _wrap(d, text, tw, 64, 2)
    lines = [fit_text(d, ln, tw, 64, 44)[0:2] for ln in raw[:2]]
    hl = card.get("highlight")
    for i, (t, pt) in enumerate(lines):
        y = 112 + i * 80
        f = _font(FONT_BOLD, pt)
        if hl and hl in t:
            x0 = 36 + _len(d, t[:t.index(hl)], f)
            x1 = x0 + _len(d, hl, f)
            d.rectangle((x0, y + 50, x1, y + 72), fill=_rgba(GOLD, 0.85))     # 형광펜 밑줄(글자 뒤)
        d.text((36, y), t, font=f, fill=_rgba(TEXT))
    if card.get("sub"):
        for i, ln in enumerate(_wrap(d, card["sub"], tw, 36, 2)):
            d.text((36, 300 + i * 48), ln, font=_font(FONT_REG, 36), fill=_rgba(TEXT))
    src = " · ".join(x for x in (card.get("src"), card.get("date")) if x)
    if src:
        s, pt = fit_text(d, src, tw, 28, 22, FONT_REG)
        d.text((36, 580), s, font=_font(FONT_REG, pt), fill=_rgba(DIM))
    cx = 36
    for c in chips:
        pw = max(120, 40 + 30 * len(c))
        im.alpha_composite(pill(c, "navy", (pw, 52), 32), (cx, 480))
        cx += pw + 16
    return im


def split_chips(card_chips, chapter_chips):
    """카드 칩 중 로어서드 칩과 같은 문구는 뺀다(같은 말이 화면에 두 번 나오지 않게).
    비교는 공백 제거 + 소문자. 반환: (남길 칩 리스트, 뺀 칩 리스트)"""
    def norm(s):
        return "".join(str(s).split()).lower()
    seen = {norm(c) for c in (chapter_chips or [])}
    kept, dropped = [], []
    for c in card_chips or []:
        if not norm(c):
            continue
        (dropped if norm(c) in seen else kept).append(c)
    return kept, dropped


def big_number(card: dict, size: tuple[int, int] = (1500, 300)) -> Image.Image:
    v = str(card.get("value", ""))
    if len(v) > 8 or not v:
        raise ValueError(f"빅넘버는 1~8자: {v!r}")
    im, d = _new(size)
    for pt in range(320, 198, -2):
        f = _font(FONT_BOLD, pt)
        b = d.textbbox((0, 0), v, font=f, stroke_width=8)
        if b[2] - b[0] <= size[0] and b[3] - b[1] <= size[1]:
            break
    else:
        pt, f = 200, _font(FONT_BOLD, 200)
        b = d.textbbox((0, 0), v, font=f, stroke_width=8)
        if b[2] - b[0] > size[0]:
            raise ValueError(f"빅넘버가 200px 에서도 폭 초과: {v!r}")
    d.text((size[0] / 2 - (b[0] + b[2]) / 2, size[1] / 2 - (b[1] + b[3]) / 2), v, font=f, fill=_rgba(GOLD),
           stroke_width=8, stroke_fill=_rgba(NAVY))
    return im


def spark_bars(values: list[float], labels: list[str], size: tuple[int, int] = (600, 180),
               value_labels: list[str] | None = None) -> Image.Image:
    """세로 막대 2~6개 + 막대 위 수치 라벨. 높이는 최소~최대를 45~100% 로 사상(전부 같으면 100%) — 추세 표시용."""
    n = len(values)
    if not 2 <= n <= 6 or len(labels) != n:
        raise ValueError("막대는 2~6개, 라벨 수 일치")
    im, d = _new(size)
    val_h, lab_h, gap = 34, 36, 24
    area = size[1] - lab_h - val_h
    bw = min(120, (size[0] - gap * (n - 1)) // n)
    x0 = (size[0] - (bw * n + gap * (n - 1))) // 2
    lo, hi = min(values), max(values)
    base = val_h + area
    for i, (v, lb) in enumerate(zip(values, labels)):
        frac = 1.0 if hi == lo else 0.45 + 0.55 * (v - lo) / (hi - lo)
        bh = round(area * frac)
        x = x0 + i * (bw + gap)
        last = i == n - 1
        d.polygon([(x, base), (x, base - bh), (x + bw, base - bh), (x + bw, base)], fill=_rgba(GOLD if last else DIM))
        vt = value_labels[i] if value_labels and i < len(value_labels) and value_labels[i] else f"{v:,.2f}"
        d.text((x + bw / 2, base - bh - 4), vt, font=_font(FONT_BOLD, 30), fill=_rgba(GOLD if last else TEXT), anchor="ms")
        d.text((x + bw / 2, size[1] - 2), lb, font=_font(FONT_REG, 28), fill=_rgba(TEXT), anchor="ms")
    return im
