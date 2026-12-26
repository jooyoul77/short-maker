"""마크다운 파이프 표 → 모바일 가독성 PNG 표 이미지.

네이버 스마트에디터 ONE 은 `| 구분 | ... |` 를 원문 글자 그대로 붙인다.
naver_blog_poster.build_blocks 가 표 블록을 감지하면 render_table_png 로 이미지를 만들어 삽입한다.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\malgun.ttf", r"C:\Windows\Fonts\NanumGothic.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf", "/System/Library/Fonts/AppleSDGothicNeo.ttc",
]
BOLD_CANDIDATES = [r"C:\Windows\Fonts\malgunbd.ttf", r"C:\Windows\Fonts\NanumGothicBold.ttf"]

SCALE = 2                # 2x 선명도
BASE_W = 720             # 논리 폭(px) → 실제 1440
PAD_X, PAD_Y, MARGIN = 20, 16, 24
FONT_PT = 26
HEADER_BG, ROW_BG, ALT_BG = (232, 240, 254), (255, 255, 255), (247, 249, 252)
LINE, TEXT, HEAD_TEXT = (205, 212, 224), (33, 37, 41), (20, 50, 110)


def is_table_line(ln: str) -> bool:
    s = ln.strip()
    return s.startswith("|") and s.count("|") >= 2


def parse_table(lines: list[str]) -> list[list[str]]:
    """파이프 표 줄들 → 행 목록(구분선 제외). 열 수는 헤더에 맞춘다."""
    rows = []
    for ln in lines:
        if SEP_RE.match(ln):
            continue
        s = ln.strip().strip("|")
        rows.append([c.strip().replace("**", "").replace("`", "") for c in s.split("|")])
    if not rows:
        return rows
    n = len(rows[0])
    return [(r + [""] * n)[:n] for r in rows]


def _font(cands: list[str], size: int):
    for c in cands:
        if Path(c).exists():
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def _wrap(draw, text: str, font, max_w: int) -> list[str]:
    """띄어쓰기 단위로 줄바꿈하고, 한 단어가 칸보다 길 때만 글자 단위로 자른다."""
    out: list[str] = []
    for para in (text or " ").split("\n"):
        cur = ""
        for word in para.split(" "):
            cand = f"{cur} {word}" if cur else word
            if draw.textlength(cand, font=font) <= max_w:
                cur = cand
                continue
            if cur:
                out.append(cur)
                cur = ""
            for ch in word:
                if cur and draw.textlength(cur + ch, font=font) > max_w:
                    out.append(cur)
                    cur = ch
                else:
                    cur += ch
        out.append(cur)
    return out


def render_table_png(rows: list[list[str]], out_path: Path) -> Path:
    if not rows:
        raise ValueError("빈 표")
    s = SCALE
    tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    ncol = len(rows[0])
    total_w = (BASE_W - 2 * MARGIN) * s
    # 열 너비: 열마다 "가장 긴 띄어쓰기 단위(단어)" 폭은 반드시 보장(한 글자 줄바꿈 방지) 후,
    # 남는 폭을 내용 길이 비례로 배분한다. 단어 최소폭 합이 폭을 넘으면 글자·여백을 줄여(최소 17pt) 맞춘다.
    pt = FONT_PT
    while True:
        font = _font(FONT_CANDIDATES, pt * s)
        bold = _font(BOLD_CANDIDATES or FONT_CANDIDATES, pt * s)
        pad = 2 * min(PAD_X, max(8, pt - 6)) * s
        mins = [max(tmp.textlength(tok, font=bold if ri == 0 else font)
                    for ri, r in enumerate(rows) for tok in (r[i].split() or [" "])) + pad
                for i in range(ncol)]
        if sum(mins) <= total_w or pt <= 17:
            break
        pt -= 1
    if sum(mins) > total_w:  # shortcut: 17pt 에서도 초과하는 극단 표는 비례 축소(단어 줄바꿈 허용), 필요 시 열 수 제한으로 업그레이드
        k = total_w / sum(mins)
        mins = [m * k for m in mins]
    want = [max(tmp.textlength(r[i], font=font) for r in rows) + pad for i in range(ncol)]
    extra = total_w - sum(mins)
    need = [max(w - m, 0) for w, m in zip(want, mins)]
    tot_need = sum(need) or 1
    widths = [int(m + extra * n / tot_need) for m, n in zip(mins, need)]
    widths[-1] += total_w - sum(widths)
    pad_x = pad // (2 * s)

    line_h = int(pt * s * 1.35)
    wrapped, heights = [], []
    for ri, r in enumerate(rows):
        f = bold if ri == 0 else font
        cells = [_wrap(tmp, c, f, widths[i] - 2 * pad_x * s) for i, c in enumerate(r)]
        wrapped.append(cells)
        heights.append(max(len(c) for c in cells) * line_h + 2 * PAD_Y * s)

    W, H = BASE_W * s, sum(heights) + 2 * MARGIN * s
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    y = MARGIN * s
    for ri, cells in enumerate(wrapped):
        x = MARGIN * s
        bg = HEADER_BG if ri == 0 else (ROW_BG if ri % 2 else ALT_BG)
        d.rectangle([x, y, x + total_w, y + heights[ri]], fill=bg)
        for ci, lines in enumerate(cells):
            f = bold if (ri == 0 or ci == 0) else font
            for li, t in enumerate(lines):
                tw = d.textlength(t, font=f)
                tx = x + (widths[ci] - tw) / 2 if ri == 0 else x + pad_x * s
                d.text((tx, y + PAD_Y * s + li * line_h), t, font=f, fill=HEAD_TEXT if ri == 0 else TEXT)
            x += widths[ci]
        y += heights[ri]
    # 격자선
    x0, y0 = MARGIN * s, MARGIN * s
    yy = y0
    for h in [0] + heights:
        yy += h
        d.line([x0, yy, x0 + total_w, yy], fill=LINE, width=s)
    d.line([x0, y0, x0 + total_w, y0], fill=LINE, width=s)
    xx = x0
    for w in [0] + widths:
        xx += w
        d.line([xx, y0, xx, y0 + sum(heights)], fill=LINE, width=s)
    d.line([x0, y0, x0, y0 + sum(heights)], fill=LINE, width=s)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")
    return out_path


def table_to_png(lines: list[str], out_dir: Path) -> Path:
    """표 줄 목록 → out_dir/table_<해시>.png (같은 표는 같은 파일명)."""
    rows = parse_table(lines)
    key = hashlib.sha1("\n".join(lines).encode("utf-8")).hexdigest()[:10]
    return render_table_png(rows, Path(out_dir) / f"table_{key}.png")
