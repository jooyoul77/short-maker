"""차트 애니메이션 (PIL 프레임 시퀀스 → FFmpeg). 1920×1080, 투명(RGBA) 레이어 또는 다크네이비 배경 영상.

차트 종류 (episode.json "charts"):
  stack_bar   가로 누적 막대 (평균 자산 = 순자산 + 부채)
  hbar        가로 막대 증가율 비교
  line        꺾은선 추이 (증가율 반복 가정, 기준연도 = 100)
  ratio_bars  세로 막대 2개 비율 (소득 5분위 배율)
  gauge       반원 게이지 (지니계수 0~1)
  donut       도넛 점유율
  waffle      10×10 와플 (100원 중 몫)
  stat        큰 숫자 카드 (episode.json "stats")

모든 모션은 약 3초 안에 한 번 그려지고 멈춘다 (무한 반복 애니메이션 금지 — BRAND_DESIGN_SYSTEM §10).
화면 아래 자막 띠(y ≥ 880)는 비워 둔다.

  python stats_longform/chart_animator.py --ep stats_01_wealth_gap            # 차트별 4초 미리보기 mp4 + 마지막 프레임 png
  python stats_longform/chart_animator.py --ep stats_01_wealth_gap --alpha    # 투명 배경 .mov (qtrle) 도 같이
"""
from __future__ import annotations

import argparse
import math
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FPS, H, PAL, W, color, ffmpeg_bin, font, load_episode, work_dir  # noqa: E402

SS = 2                 # 초표본화 배율 (안티앨리어싱)
ANIM_END = 3.2         # 이 시각 이후 프레임은 모두 같다 (렌더러가 캐시)
PANEL = (130, 80, 1790, 860)


# --------------------------------------------------------------------- 보조
def clamp(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return max(a, min(b, x))


def ease(t: float) -> float:           # easeOutCubic
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_back(t: float) -> float:      # 살짝 튀었다가 멈춤 (한 번)
    t = clamp(t)
    c1, c3 = 1.4, 2.4
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def phase(t: float, start: float, dur: float) -> float:
    return clamp((t - start) / dur)


def fmt_manwon(v: float) -> str:
    v = int(round(v))
    eok, man = divmod(v, 10000)
    if eok and man:
        return f"{eok}억 {man:,}만 원"
    if eok:
        return f"{eok}억 원"
    return f"{man:,}만 원"


_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def count_text(text: str, p: float) -> str:
    """'4억 9,700만 원'·'0.633'·'5.8배'·'47%' 의 숫자를 p(0~1) 만큼만 센 문자열. p=1 이면 원문 그대로."""
    if p >= 1:
        return text
    m = re.search(r"(\d+)억\s?([\d,]+)만", text)
    if m:
        total = int(m.group(1)) * 10000 + int(m.group(2).replace(",", ""))
        return text[:m.start()] + fmt_manwon(total * p).replace(" 원", "") + text[m.end():]

    def one(mm: re.Match) -> str:
        s = mm.group(0)
        dec = len(s.split(".")[1]) if "." in s else 0
        v = float(s.replace(",", "")) * p
        out = f"{v:,.{dec}f}" if "," in s else f"{v:.{dec}f}"
        return out
    return _NUM.sub(one, text)


class Canvas:
    """1080p 좌표로 그리고 내부는 SS 배율로 그린다."""

    def __init__(self):
        self.im = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    @staticmethod
    def s(v):
        return [x * SS for x in v] if isinstance(v, (list, tuple)) else v * SS

    def rect(self, box, fill, r=0, alpha=255, outline=None, width=0):
        x0, y0, x1, y1 = box
        if x1 <= x0 or y1 <= y0:
            return
        f = (*color(fill), alpha) if fill is not None else None
        o = (*color(outline), alpha) if outline is not None else None
        self.d.rounded_rectangle(self.s(box), radius=r * SS, fill=f, outline=o, width=width * SS)

    def text(self, xy, txt, size, fill="white", weight="bold", anchor="la", alpha=255, stroke=0):
        if alpha <= 0:
            return
        self.d.text(self.s(xy), txt, font=font(size * SS, weight), fill=(*color(fill), int(alpha)), anchor=anchor,
                    stroke_width=stroke * SS, stroke_fill=(*PAL["ink"], int(alpha)))

    def text_w(self, txt, size, weight="bold") -> float:
        return self.d.textlength(txt, font=font(size * SS, weight)) / SS

    def arc(self, center, r, a0, a1, fill, width, alpha=255):
        if a1 - a0 <= 0.05:
            return
        cx, cy = center
        self.d.arc(self.s((cx - r, cy - r, cx + r, cy + r)), a0, a1, fill=(*color(fill), alpha), width=int(width * SS))

    def circle(self, center, r, fill, alpha=255):
        cx, cy = center
        self.d.ellipse(self.s((cx - r, cy - r, cx + r, cy + r)), fill=(*color(fill), alpha))

    def line(self, pts, fill, width, alpha=255):
        if len(pts) >= 2:
            self.d.line([tuple(self.s(p)) for p in pts], fill=(*color(fill), alpha), width=int(width * SS), joint="curve")

    def badge(self, xy, txt, size=34, fill="coral", alpha=255, anchor="center"):
        tw = self.text_w(txt, size)
        pw, ph = tw + size * 1.2, size * 1.75
        x, y = xy
        x0 = x - pw / 2 if anchor == "center" else x
        self.rect((x0, y - ph / 2, x0 + pw, y + ph / 2), fill, r=int(ph / 2), alpha=alpha)
        self.text((x0 + pw / 2, y), txt, size, fill="white", anchor="mm", alpha=alpha)

    def done(self) -> Image.Image:
        return self.im.resize((W, H), Image.LANCZOS)


def _panel(c: Canvas, spec: dict, t: float) -> float:
    """반투명 패널 + 제목 + 출처 주석. 반환: 패널 등장 진행도."""
    a = ease(phase(t, 0, 0.45))
    c.rect(PANEL, "panel", r=28, alpha=int(222 * a))
    c.rect((PANEL[0] + 70, PANEL[1] + 66, PANEL[0] + 78, PANEL[1] + 118), "gold", alpha=int(255 * a))
    c.text((PANEL[0] + 100, PANEL[1] + 92), spec.get("title", ""), 54, anchor="lm", alpha=255 * a)
    if spec.get("note"):
        c.text((PANEL[0] + 72, PANEL[3] - 42), spec["note"], 26, fill="muted", weight="regular", anchor="lm",
               alpha=255 * ease(phase(t, 1.2, 0.6)))
    return a


# --------------------------------------------------------------------- 차트별 그리기
def draw_stack_bar(c: Canvas, s: dict, t: float) -> None:
    _panel(c, s, t)
    x0, x1, y0, y1 = 250, 1670, 420, 560
    tot = s["total"]["value"]
    g = ease(phase(t, 0.3, 0.8))
    c.rect((x0, y0, x0 + (x1 - x0) * g, y1), "navy2", r=18, outline="grid", width=2)
    c.text((x0, y0 - 52), f"{s['total']['label']}  ", 40, fill="muted", anchor="ls", alpha=255 * g)
    lw = c.text_w(f"{s['total']['label']}  ", 40)
    c.text((x0 + lw, y0 - 50), count_text(s["total"]["text"], ease(phase(t, 0.3, 1.4))), 58, fill="white",
           weight="black", anchor="ls", alpha=255 * g)
    cur = x0
    for i, p in enumerate(s["parts"]):
        span = (x1 - x0) * p["value"] / tot
        k = ease(phase(t, 0.9 + i * 0.7, 1.0))
        c.rect((cur, y0, cur + span * k, y1), p.get("color", "gold"), r=18)
        a = 255 * ease(phase(t, 1.2 + i * 0.7, 0.6))
        cx = cur + span / 2 if span > 360 else cur + span - 4
        anc_l, anc_v = ("ma", "ma") if span > 360 else ("ra", "ra")
        c.text((cx, y1 + 34), p["label"], 38, fill="muted", anchor=anc_l, alpha=a)
        c.text((cx, y1 + 86), count_text(p["text"], ease(phase(t, 1.0 + i * 0.7, 1.4))), 54,
               fill=p.get("color", "gold") if p.get("color") != "muted" else "white", weight="black", anchor=anc_v, alpha=a)
        cur += span


def draw_hbar(c: Canvas, s: dict, t: float) -> None:
    _panel(c, s, t)
    items = s["items"]
    vmax = max(i["value"] for i in items) * 1.18
    lx, bx, bw = 250, 560, 1000
    top, step = 260, 132
    for k, it in enumerate(items):
        y = top + k * step
        a = 255 * ease(phase(t, 0.3 + k * 0.22, 0.5))
        c.text((lx, y + 34), it["label"], 46, fill="white", anchor="lm", alpha=a)
        c.rect((bx, y, bx + bw, y + 68), "navy2", r=14, alpha=int(a))
        g = ease(phase(t, 0.5 + k * 0.28, 1.3))
        L = bw * it["value"] / vmax * g
        c.rect((bx, y, bx + max(L, 1), y + 68), it.get("color", "gold"), r=14)
        unit = s.get("unit", "")
        c.text((bx + L + 22, y + 34), count_text(f"{it['value']}{unit}", g), 50, fill=it.get("color", "gold"),
               weight="black", anchor="lm", alpha=a)


def draw_line(c: Canvas, s: dict, t: float) -> None:
    _panel(c, s, t)
    y0yr, y1yr = s["years"]
    n = y1yr - y0yr
    series = [(sr, [100 * (1 + sr["rate"] / 100) ** i for i in range(n + 1)]) for sr in s["series"]]
    vmin, vmax = 90, max(v[-1] for _, v in series) * 1.08
    gx0, gx1, gy0, gy1 = 330, 1280, 240, 700

    def X(i):
        return gx0 + (gx1 - gx0) * i / n

    def Y(v):
        return gy1 - (gy1 - gy0) * (v - vmin) / (vmax - vmin)
    ga = 255 * ease(phase(t, 0.2, 0.5))
    for gv in range(100, int(vmax) + 1, 25):
        c.line([(gx0, Y(gv)), (gx1, Y(gv))], "grid", 2, alpha=int(ga))
        c.text((gx0 - 20, Y(gv)), str(gv), 30, fill="muted", weight="regular", anchor="rm", alpha=ga)
    for i in (0, n // 2, n):
        c.text((X(i), gy1 + 40), f"{y0yr + i}년", 32, fill="muted", weight="regular", anchor="ma", alpha=ga)
    g = ease(phase(t, 0.5, 2.0))
    for k, (sr, vals) in enumerate(series):
        upto = g * n
        pts = [(X(i), Y(vals[i])) for i in range(int(upto) + 1)]
        if upto < n:
            i = int(upto)
            f = upto - i
            pts.append((X(i + f), Y(vals[i] + (vals[i + 1] - vals[i]) * f)))
        c.line(pts, sr["color"], 9)
        ex, ey = pts[-1]
        c.circle((ex, ey), 13, sr["color"])
        if g >= 1:
            a = 255 * ease(phase(t, 2.5, 0.5))
            mult = vals[-1] / 100
            lab = f"{sr['label']}  약 {mult:.2f}배" if mult < 1.5 else f"{sr['label']}  약 {mult:.1f}배"
            c.text((ex + 30, ey), lab, 42, fill=sr["color"], weight="black", anchor="lm", alpha=a)


def draw_ratio_bars(c: Canvas, s: dict, t: float) -> None:
    _panel(c, s, t)
    items = s["items"]
    vmax = max(i["value"] for i in items)
    base, hmax, bw = 690, 400, 230
    xs = [700, 1220]
    for k, (it, x) in enumerate(zip(items, xs)):
        g = ease(phase(t, 0.4 + k * 0.5, 1.4))
        h = hmax * it["value"] / vmax * g
        c.rect((x - bw / 2, base - max(h, 2), x + bw / 2, base), it.get("color", "gold"), r=16)
        a = 255 * ease(phase(t, 0.3 + k * 0.4, 0.5))
        c.text((x, base + 30), it["label"], 44, fill="white", anchor="ma", alpha=a)
        c.text((x, base - h - 24), count_text(it["text"], g), 64, fill=it.get("color", "gold") if it.get("color") != "muted" else "white",
               weight="black", anchor="ms", alpha=a)
    c.line([(520, base), (1400, base)], "grid", 3, alpha=int(255 * ease(phase(t, 0.2, 0.4))))


def draw_gauge(c: Canvas, s: dict, t: float) -> None:
    _panel(c, s, t)
    cx, cy, r, w = 960, 700, 400, 70
    a = 255 * ease(phase(t, 0.2, 0.5))
    c.arc((cx, cy), r, 180, 360, "navy2", w, alpha=int(a))
    g = ease(phase(t, 0.5, 2.0))
    v = s["value"] * g
    c.arc((cx, cy), r, 180, 180 + 180 * v, "gold", w)
    ang = math.radians(180 + 180 * v)
    nx, ny = cx + (r - w / 2) * math.cos(ang), cy + (r - w / 2) * math.sin(ang)
    c.circle((nx, ny), 22, "white", alpha=int(a))
    c.text((cx, cy - 40), count_text(s["text"], g), 150, fill="gold", weight="black", anchor="ms", alpha=a)
    c.text((cx - r, cy + 40), s["min_label"], 32, fill="muted", weight="regular", anchor="ma", alpha=a)
    c.text((cx + r, cy + 40), s["max_label"], 32, fill="muted", weight="regular", anchor="ma", alpha=a)
    if s.get("badge"):
        b = ease_back(phase(t, 2.5, 0.5))
        if b > 0:
            c.badge((cx, cy + 70), s["badge"], size=int(36 * max(0.6, b)), alpha=int(255 * clamp(b)))


def draw_donut(c: Canvas, s: dict, t: float) -> None:
    _panel(c, s, t)
    cx, cy, r, w = 720, 505, 240, 96
    a = 255 * ease(phase(t, 0.2, 0.5))
    c.arc((cx, cy), r, -90, 270, "navy2", w, alpha=int(a))
    g = ease(phase(t, 0.5, 2.0))
    sweep = 360 * s["value"] / 100 * g
    c.arc((cx, cy), r, -90, -90 + sweep, "gold", w)
    rest = ease(phase(t, 1.8, 1.0))
    c.arc((cx, cy), r, -90 + 360 * s["value"] / 100 + 1.5, -90 + 360 * s["value"] / 100 + 1.5 + (360 * (100 - s["value"]) / 100 - 3) * rest,
          "muted", w)
    c.text((cx, cy + 6), count_text(s["center"], g), 100, fill="gold", weight="black", anchor="mm", alpha=a)
    lx = 1170
    a1 = 255 * ease(phase(t, 1.0, 0.6))
    c.circle((lx, 380), 18, "gold", alpha=int(a1))
    c.text((lx + 40, 380), s["label"], 46, anchor="lm", alpha=a1)
    c.text((lx + 40, 440), count_text(s["center"], g), 60, fill="gold", weight="black", anchor="lm", alpha=a1)
    a2 = 255 * ease(phase(t, 2.0, 0.6))
    c.circle((lx, 560), 18, "muted", alpha=int(a2))
    c.text((lx + 40, 560), s["rest_label"], 46, anchor="lm", alpha=a2)
    c.text((lx + 40, 620), s["rest_text"], 60, fill="white", weight="black", anchor="lm", alpha=a2)
    if s.get("badge"):
        b = ease_back(phase(t, 2.6, 0.5))
        if b > 0:
            c.badge((lx + 40, 735), s["badge"], size=int(34 * max(0.6, b)), alpha=int(255 * clamp(b)), anchor="left")


def draw_waffle(c: Canvas, s: dict, t: float) -> None:
    _panel(c, s, t)
    gx, gy, cell, gap = 300, 222, 46, 8
    a = 255 * ease(phase(t, 0.2, 0.5))
    g = ease(phase(t, 0.5, 2.2))
    filled = int(round(s["value"] * g))
    for k in range(100):
        row, col = divmod(k, 10)
        x, y = gx + col * (cell + gap), gy + row * (cell + gap)
        if k < filled:
            c.rect((x, y, x + cell, y + cell), "gold", r=8)
        else:
            c.rect((x, y, x + cell, y + cell), "navy2", r=8, alpha=int(a), outline="grid", width=1)
    lx = 1000
    a1 = 255 * ease(phase(t, 0.9, 0.6))
    c.rect((lx, 330, lx + 44, 374), "gold", r=8, alpha=int(a1))
    c.text((lx + 70, 352), s["label"], 50, fill="gold", weight="black", anchor="lm", alpha=a1)
    a2 = 255 * ease(phase(t, 2.2, 0.6))
    c.rect((lx, 470, lx + 44, 514), "navy2", r=8, alpha=int(a2), outline="grid", width=1)
    c.text((lx + 70, 492), s["rest_label"], 50, fill="white", weight="black", anchor="lm", alpha=a2)
    c.text((lx, 620), f"{filled}", 120, fill="gold", weight="black", anchor="lm", alpha=a)
    c.text((lx + c.text_w(f"{filled}", 120, "black") + 16, 640), "/ 100", 48, fill="muted", anchor="lm", alpha=a)


def draw_stat(c: Canvas, s: dict, t: float) -> None:
    """큰 숫자 카드: 라벨 → 숫자 카운트업(튀어나오고 멈춤) → 보조 문구."""
    a = ease(phase(t, 0, 0.4))
    box = (360, 220, 1560, 800)
    c.rect(box, "panel", r=36, alpha=int(200 * a))
    c.rect((box[0], box[1], box[2], box[1] + 10), "gold", r=4, alpha=int(255 * a))
    c.text((960, 330), s["label"], 52, fill="muted", anchor="mm", alpha=255 * a)
    g = ease(phase(t, 0.25, 1.4))
    pop = ease_back(phase(t, 0.25, 0.6))
    size = int(190 * (0.85 + 0.15 * pop))
    c.text((960, 520), count_text(s["value"], g), size, fill="gold", weight="black", anchor="mm", alpha=255 * a)
    c.text((960, 700), s.get("sub", ""), 46, fill="white", anchor="mm", alpha=255 * ease(phase(t, 1.3, 0.6)))


DRAW = {"stack_bar": draw_stack_bar, "hbar": draw_hbar, "line": draw_line, "ratio_bars": draw_ratio_bars,
        "gauge": draw_gauge, "donut": draw_donut, "waffle": draw_waffle, "stat": draw_stat}


def layer(spec: dict, t: float) -> Image.Image:
    """t 초 시점의 차트 레이어 (1920×1080 RGBA, 배경 투명)."""
    kind = spec.get("type", "stat")
    if kind not in DRAW:
        raise ValueError(f"알 수 없는 차트 종류: {kind}")
    c = Canvas()
    DRAW[kind](c, spec, min(t, ANIM_END))
    return c.done()


class LayerCache:
    """ANIM_END 이후 프레임은 하나만 그려 재사용."""

    def __init__(self, spec: dict):
        self.spec, self._final = spec, None

    def at(self, t: float) -> Image.Image:
        if t >= ANIM_END:
            if self._final is None:
                self._final = layer(self.spec, ANIM_END)
            return self._final
        return layer(self.spec, t)


def navy_bg() -> Image.Image:
    """기본 다크네이비 그라데이션 배경 (RGB)."""
    import numpy as np
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(0, 1, W)[None, :]
    top, bot = np.array(PAL["navy2"], float), np.array(PAL["navy"], float)
    k = np.clip(y * 0.8 + (np.abs(x - 0.5)) * 0.4, 0, 1)[..., None]
    arr = top * (1 - k) + bot * k
    return Image.fromarray(arr.astype("uint8"), "RGB")


# --------------------------------------------------------------------- 미리보기 / 단독 렌더
def render_clip(spec: dict, out: Path, seconds: float = 4.0, alpha: bool = False, bg: Image.Image | None = None) -> Path:
    nf = int(round(seconds * FPS))
    out.parent.mkdir(parents=True, exist_ok=True)
    if alpha:
        args = ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                "-c:v", "qtrle", str(out.with_suffix(".mov"))]
    else:
        args = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", str(out)]
    p = subprocess.Popen([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-y", *args], stdin=subprocess.PIPE)
    base = (bg or navy_bg()).convert("RGBA")
    lc = LayerCache(spec)
    for i in range(nf):
        L = lc.at(i / FPS)
        fr = L if alpha else Image.alpha_composite(base, L).convert("RGB")
        p.stdin.write(fr.tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError(f"ffmpeg 실패: {out}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="통계 롱폼 차트 애니메이션 미리보기")
    ap.add_argument("--ep", required=True)
    ap.add_argument("--only", default=None, help="차트 id (쉼표)")
    ap.add_argument("--seconds", type=float, default=4.0)
    ap.add_argument("--alpha", action="store_true", help="투명 배경 .mov 도 출력")
    ap.add_argument("--png-only", action="store_true")
    a = ap.parse_args()
    ep = load_episode(a.ep)
    d = work_dir(a.ep) / "charts"
    d.mkdir(parents=True, exist_ok=True)
    items = [(k, v) for k, v in ep["charts"].items()] + [(f"stat_{k}", {**v, "type": "stat"}) for k, v in ep["stats"].items()]
    only = set(a.only.split(",")) if a.only else None
    for cid, spec in items:
        if only and cid not in only:
            continue
        Image.alpha_composite(navy_bg().convert("RGBA"), layer(spec, ANIM_END)).convert("RGB").save(d / f"{cid}.png")
        if not a.png_only:
            render_clip(spec, d / f"{cid}.mp4", a.seconds)
            if a.alpha:
                render_clip(spec, d / f"{cid}.mov", a.seconds, alpha=True)
        print(f"[chart] {cid} -> {d / cid}.png")


if __name__ == "__main__":
    main()
