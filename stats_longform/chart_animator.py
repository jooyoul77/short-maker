"""chart_animator — matplotlib 프레임 시퀀스 → 1920x1080 30fps 차트 클립 (다크 네이비 + 골드).

종류: bars(막대 증가) · donut(도넛 점유율) · gauge(반원 게이지) · line(꺾은선 추이) · kpis(숫자 카드).
데이터는 호출자가 준 spec 그대로만 그린다(임의 보정 없음). 배경 이미지를 주면 어둡게 깔고 그 위에 반투명 패널로 합성한다.
애니메이션은 anim_sec(기본 4.5초)만 렌더하고, 나머지 시간은 render 단계에서 마지막 프레임을 유지(tpad)해 가볍게 처리한다.

  python -m stats_longform.chart_animator --demo   # 시험 클립 → work/stats_01/charts/demo_*.mp4
"""
from __future__ import annotations

import argparse
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

W, H, FPS = 1920, 1080, 30
NAVY, PANEL, GOLD, BLUE, TEXT, DIM = "#0B1630", "#0F1E3F", "#F2B84B", "#5B7BB8", "#EAF0FF", "#8FA3C9"
FONT = "Malgun Gothic"


def _mpl():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager as fm
    for f in ("malgun.ttf", "malgunbd.ttf"):
        p = Path(r"C:\Windows\Fonts") / f
        if p.exists():
            fm.fontManager.addfont(str(p))
    plt.rcParams["font.family"] = FONT
    plt.rcParams["axes.unicode_minus"] = False
    return plt


def ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return min(max(x, lo), hi)


def load_bg(path: str | Path | None) -> np.ndarray:
    from PIL import Image, ImageEnhance, ImageFilter
    if path and Path(path).exists():
        im = Image.open(path).convert("RGB").resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(3))
        im = ImageEnhance.Brightness(im).enhance(0.66)
    else:
        im = Image.new("RGB", (W, H), NAVY)
    return np.asarray(im, dtype=np.float32)


class Canvas:
    """픽셀 좌표(왼쪽 위 원점) 로 그리는 얇은 래퍼."""

    def __init__(self):
        plt = _mpl()
        self.plt = plt
        self.fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
        self.fig.patch.set_alpha(0.0)
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(H, 0)
        self.ax.axis("off")
        self.ax.patch.set_alpha(0.0)

    def clear(self):
        self.ax.cla()
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(H, 0)
        self.ax.axis("off")
        self.ax.patch.set_alpha(0.0)

    def rect(self, x, y, w, h, color, alpha=1.0, r=0):
        from matplotlib.patches import FancyBboxPatch
        self.ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=color, ec="none", alpha=alpha))

    def text(self, x, y, s, size=30, color=TEXT, ha="center", va="center", bold=False, alpha=1.0):
        self.ax.text(x, y, s, fontsize=size, color=color, ha=ha, va=va, fontweight="bold" if bold else "normal", alpha=alpha)

    def frame(self) -> np.ndarray:
        self.fig.canvas.draw()
        return np.asarray(self.fig.canvas.buffer_rgba()).copy()

    def close(self):
        self.plt.close(self.fig)


def _panel(c: Canvas, spec: dict):
    c.rect(120, 90, W - 240, H - 180, PANEL, alpha=0.66, r=36)
    c.rect(120, 90, 14, H - 180, GOLD, alpha=1.0, r=7)
    c.text(190, 165, spec.get("title", ""), size=40, ha="left", bold=True)
    if spec.get("source"):
        if spec.get("right_pad"):      # 우측 하단 캐릭터 오버레이를 피해 출처를 왼쪽에 (2호기~)
            c.text(190, H - 135, "출처 " + spec["source"], size=20, color=DIM, ha="left")
        else:
            c.text(W - 190, H - 135, "출처 " + spec["source"], size=20, color=DIM, ha="right")


def draw_bars(c: Canvas, spec: dict, p: float):
    items = spec["items"]
    n = len(items)
    vmax = max(i["value"] for i in items) * 1.12
    x0, x1, base, top = 260, W - 260 - spec.get("right_pad", 0), H - 290, 300
    slot = (x1 - x0) / n
    bw = min(230, slot * 0.55)
    fmt = spec.get("fmt", "{:.1f}")
    c.ax.plot([x0 - 30, x1 + 30], [base, base], color=DIM, lw=2, alpha=0.6)
    for k, it in enumerate(items):
        pk = ease(p * (1 + 0.35 * (n - 1)) - 0.35 * k)       # 막대마다 약간 늦게 시작
        v = it["value"] * pk
        hgt = (base - top) * v / vmax
        cx = x0 + slot * (k + 0.5)
        col = GOLD if it.get("hi") else BLUE
        c.rect(cx - bw / 2, base - hgt, bw, max(hgt, 1), col, r=14)
        if pk > 0.02:
            c.text(cx, base - hgt - 42, fmt.format(v), size=34, color=GOLD if it.get("hi") else TEXT, bold=True)
        c.text(cx, base + 52, it["label"], size=30, color=TEXT)


def draw_donut(c: Canvas, spec: dict, p: float):
    from matplotlib.patches import Wedge
    cx, cy, R, rw = 640, 610, 330, 105
    v = spec["value"] * ease(p)
    ang = 360 * v / 100
    ax = c.ax
    # y축이 뒤집혀 있어 각도 방향이 반대 → 시계 방향으로 12시에서 시작하도록 theta 변환
    ax.add_patch(Wedge((cx, cy), R, 0, 360, width=rw, fc=BLUE, alpha=0.35, ec="none"))
    ax.add_patch(Wedge((cx, cy), R, -90, -90 + ang, width=rw, fc=GOLD, ec="none"))
    c.text(cx, cy - 15, spec.get("center") or f"{v:.0f}%", size=84, color=GOLD, bold=True)
    c.text(cx, cy + 75, spec.get("label", ""), size=30, color=TEXT)
    c.rect(1130, 480, 22, 22, GOLD, r=5)
    c.text(1175, 491, spec.get("label", "") if spec.get("center") else f"{spec.get('label', '')}  {spec['value']:g}%", size=34, ha="left")
    c.rect(1130, 560, 22, 22, BLUE, alpha=0.6, r=5)
    c.text(1175, 571, spec.get("rest_label", "나머지") if spec.get("center") else f"{spec.get('rest_label', '나머지')}  {100 - spec['value']:g}%", size=34, ha="left")


def draw_gauge(c: Canvas, spec: dict, p: float):
    from matplotlib.patches import Wedge
    cx, cy, R, rw = W / 2, 730, 360, 95
    vmax = spec.get("max", 1.0)
    v = spec["value"] * ease(p)
    ang = 180 * v / vmax
    c.ax.add_patch(Wedge((cx, cy), R, 180, 360, width=rw, fc=BLUE, alpha=0.35, ec="none"))
    c.ax.add_patch(Wedge((cx, cy), R, 180, 180 + ang, width=rw, fc=GOLD, ec="none"))
    c.text(cx, cy - 70, f"{v:.3f}", size=96, color=GOLD, bold=True)
    c.text(cx - R + rw / 2, cy + 40, "0", size=26, color=DIM)
    c.text(cx + R - rw / 2, cy + 40, f"{vmax:g}", size=26, color=DIM)
    if spec.get("note"):
        c.text(cx, cy + 105, spec["note"], size=34, alpha=ease(p * 2 - 0.8))


def draw_line(c: Canvas, spec: dict, p: float):
    pts = spec["points"]            # [{"x": "2020", "y": 1.2}, ...]
    x0, x1, base, top = 280, W - 280 - spec.get("right_pad", 0), H - 290, 320
    ys = [q["y"] for q in pts]
    lo, hi = min(ys + [0]), max(ys) * 1.15
    xy = [(x0 + (x1 - x0) * i / (len(pts) - 1), base - (base - top) * (q["y"] - lo) / (hi - lo)) for i, q in enumerate(pts)]
    c.ax.plot([x0 - 30, x1 + 30], [base, base], color=DIM, lw=2, alpha=0.6)
    seg = (len(pts) - 1) * ease(p)
    full = int(seg)
    px, py = [q[0] for q in xy[:full + 1]], [q[1] for q in xy[:full + 1]]
    if full < len(pts) - 1:
        f = seg - full
        px.append(xy[full][0] + (xy[full + 1][0] - xy[full][0]) * f)
        py.append(xy[full][1] + (xy[full + 1][1] - xy[full][1]) * f)
    c.ax.plot(px, py, color=GOLD, lw=7, solid_capstyle="round")
    for i, (x, y) in enumerate(xy):
        c.text(x, base + 50, pts[i]["x"], size=26, color=DIM)
        if x <= px[-1] + 0.5:
            c.ax.plot([x], [y], "o", color=GOLD, ms=14)
            c.text(x, y - 40, spec.get("fmt", "{:g}").format(pts[i]["y"]), size=28, bold=True)


def _fit_pt(text: str, max_px: float, pt: int, min_pt: int = 34) -> int:
    """카드 폭(px)에 맞게 글자 크기(pt, dpi100)를 줄인다 — 한글≈1em, 숫자·영문≈0.58em, 공백≈0.3em."""
    em = sum(0.3 if ch == " " else (1.0 if ord(ch) > 0x2E80 else 0.58) for ch in text) or 1
    while pt > min_pt and em * pt * 100 / 72 * 1.05 > max_px:
        pt -= 2
    return pt


def draw_kpis(c: Canvas, spec: dict, p: float):
    items = spec["items"]
    cols = 3
    cw, ch, gap = 500, 250, 40
    x0 = (W - (cols * cw + (cols - 1) * gap)) / 2
    for k, it in enumerate(items):
        a = ease(p * (1 + 0.6 * (len(items) - 1)) - 0.6 * k)
        if a <= 0:
            continue
        x = x0 + (k % cols) * (cw + gap)
        y = 290 + (k // cols) * (ch + gap) + (1 - a) * 30
        c.rect(x, y, cw, ch, "#16295A", alpha=0.95 * a, r=24)
        c.text(x + cw / 2, y + 80, it["label"], size=30, color=DIM, alpha=a)
        c.text(x + cw / 2, y + 168, it["value"], size=_fit_pt(it["value"], cw - 50, 68), color=GOLD, bold=True, alpha=a)


def draw_table(c: Canvas, spec: dict, p: float):
    """가격표형 비교표(작업 지시서 #108): cols=[왼쪽 제목, 오른쪽 제목], rows=[[왼, 오, 'hi'?], ...] — 행이 위에서 차례로 나타난다."""
    rows = spec["rows"]
    x0, x1 = 200, W - 200 - spec.get("right_pad", 0) + 200
    y0, rh = 270, 112
    c.rect(x0, y0, x1 - x0, 84, "#1B3270", alpha=0.95, r=18)
    c.text(x0 + 40, y0 + 42, spec["cols"][0], size=30, color=DIM, ha="left", bold=True)
    c.text(x1 - 40, y0 + 42, spec["cols"][1], size=30, color=DIM, ha="right", bold=True)
    for k, r in enumerate(rows):
        a = ease(p * (1 + 0.5 * (len(rows) - 1)) - 0.5 * k)
        if a <= 0:
            continue
        hi = len(r) > 2 and r[2] == "hi"
        y = y0 + 100 + k * rh + (1 - a) * 24
        c.rect(x0, y, x1 - x0, rh - 14, "#2A1F3F" if hi else "#16295A", alpha=0.95 * a, r=18)
        if hi:
            c.rect(x0, y, 10, rh - 14, GOLD, alpha=a, r=5)
        c.text(x0 + 40, y + (rh - 14) / 2, r[0], size=33, color=TEXT, ha="left", alpha=a)
        c.text(x1 - 40, y + (rh - 14) / 2, r[1], size=40, color=GOLD if hi else TEXT, ha="right", bold=True, alpha=a)


DRAW = {"table": draw_table, "bars": draw_bars, "donut": draw_donut, "gauge": draw_gauge, "line": draw_line, "kpis": draw_kpis}


def _composite(bg: np.ndarray, rgba: np.ndarray) -> np.ndarray:
    a = rgba[..., 3:4].astype(np.float32) / 255.0
    return (bg * (1 - a) + rgba[..., :3].astype(np.float32) * a).clip(0, 255).astype(np.uint8)


def render_chart_clip(spec: dict, out_mp4: str | Path, bg_path: str | Path | None = None,
                      anim_sec: float = 4.5, fps: int = FPS, still_png: str | Path | None = None) -> dict:
    """차트 애니메이션 anim_sec 초 클립(마지막 프레임까지) 생성. 반환: {path, frames, last_frame_png}"""
    from PIL import Image
    out = Path(out_mp4)
    out.parent.mkdir(parents=True, exist_ok=True)
    bg = load_bg(bg_path)
    c = Canvas()
    draw = DRAW[spec["kind"]]
    n = max(2, int(anim_sec * fps))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", str(out)]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    last = None
    try:
        for i in range(n):
            t = i / (n - 1)
            c.clear()
            _panel(c, spec)
            draw(c, spec, t)
            last = _composite(bg, c.frame())
            pr.stdin.write(last.tobytes())
    finally:
        pr.stdin.close()
        pr.wait()
        c.close()
    still = Path(still_png) if still_png else out.with_suffix(".png")
    Image.fromarray(last).save(still)
    if pr.returncode:
        raise RuntimeError("ffmpeg 차트 인코딩 실패")
    return {"path": str(out), "frames": n, "last_frame_png": str(still)}


def number_boxes(spec: dict) -> list[dict]:
    """완성 상태 차트에서 숫자가 든 글자(출처 제외)의 화면 좌표 → [{name, box: [x0,y0,x1,y1]}] (UI 겹침 검사, #111)."""
    c = Canvas()
    try:
        c.clear()
        _panel(c, spec)
        DRAW[spec["kind"]](c, spec, 1.0)
        c.fig.canvas.draw()
        r = c.fig.canvas.get_renderer()
        out = []
        for t in c.ax.texts:
            s = t.get_text()
            if not any(ch.isdigit() for ch in s) or s.startswith("출처 "):
                continue
            b = t.get_window_extent(r)          # matplotlib 좌표는 아래가 0
            out.append({"name": s, "box": [round(b.x0), round(H - b.y1), round(b.x1), round(H - b.y0)]})
        return out
    finally:
        c.close()


def split_number_boxes(spec: dict) -> list[dict]:
    """render_split_clip 의 큰 숫자(y=520)·부제(y=690) 좌표."""
    from stats_longform.common import font
    half, out = W // 2, []
    for k, key in enumerate(("left", "right")):
        s, cx = spec[key], k * half + half // 2
        if s.get("num") is not None:
            big = s.get("fmt", "{:,.0f}").format(s["num"]) + " " + s.get("unit", "")
        else:
            big = s.get("text", "")
        sz = 150
        while sz > 56 and font(sz, "black").getlength(big) > half - 190:
            sz -= 6
        for text, y, f in ((big, 520, font(sz, "black")), (s.get("sub", ""), 690, font(42, "bold"))):
            if any(ch.isdigit() for ch in text):
                w = f.getlength(text)
                out.append({"name": text, "box": [round(cx - w / 2), round(y - f.size * 0.6),
                                                  round(cx + w / 2), round(y + f.size * 0.6)]})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args(argv)
    if a.demo:
        root = Path(__file__).resolve().parent.parent
        sys.path.insert(0, str(root))
        from stats_longform.episodes_01 import CHAPTERS
        out = root / "work" / "stats_01" / "charts"
        for ch in CHAPTERS:
            for i, s in enumerate(x for x in ch["scenes"] if x["type"] == "chart"):
                r = render_chart_clip(s["chart"], out / f"demo_{ch['id']}_{i}.mp4", anim_sec=1.0)
                print(r["path"])
    return 0


if __name__ == "__main__":
    sys.exit(main())


# ---------------------------------------------------------------- 풀스크린 대비 장면 (작업 지시서 #96)
_TONES = {"up": (1.0, (255, 214, 140), 0.10), "down": (0.78, (255, 70, 70), 0.22), "cold": (0.85, (90, 150, 255), 0.18), "neutral": (0.9, (0, 0, 0), 0.0)}


def _side_frame(im, z: float, size: tuple[int, int], tone: str):
    """im(RGB PIL, 가로 1920) → 가운데 기준 줌(z) 크롭 size, 톤 보정(밝기·색 틴트)."""
    from PIL import Image
    w, h = im.size
    cw, ch = size
    sc = max(cw / w, ch / h) * z
    nw, nh = max(cw, int(w * sc)), max(ch, int(h * sc))
    a = im.resize((nw, nh), Image.BILINEAR)
    l, t = (nw - cw) // 2, (nh - ch) // 2
    a = np.asarray(a.crop((l, t, l + cw, t + ch)), dtype=np.float32)
    br, tint, k = _TONES.get(tone, _TONES["neutral"])
    a = a * br * (1 - k) + np.array(tint, np.float32) * k * 0.9
    return a


def render_split_clip(spec: dict, bgs: dict, out_mp4: str | Path, dur: float, t0: float = 0.0, flip: bool = False,
                      fps: int = FPS, still_png: str | Path | None = None) -> dict:
    """좌우 풀스크린 이미지 대비(8만 달러 vs 4만 달러 등). 이미지는 계속 천천히 줌, 숫자는 t0 기준 1.6초 카운트업.

    spec = {title, left:{bg,tone,chip,label,num?,fmt?,unit?,text?,sub}, right:{...}}. 두 칸 사이 금색 구분선 + VS 배지.
    프레임 시각은 t0 + i/fps — 4초로 쪼갠 이어지는 조각이 같은 줌·같은 숫자 상태로 이어진다.
    """
    from PIL import Image, ImageDraw
    from stats_longform.common import font
    out = Path(out_mp4)
    out.parent.mkdir(parents=True, exist_ok=True)
    half = W // 2
    sides = []
    for key in ("left", "right"):
        s = spec[key]
        sides.append((s, Image.open(bgs[s["bg"]]).convert("RGB")))
    n = max(2, int(round(dur * fps)))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", str(out)]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    f_title, f_chip, f_lab, f_sub = font(46, "bold"), font(38, "bold"), font(52, "bold"), font(42, "bold")
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    shade = 1 - 0.55 * np.clip((yy - 0.66) / 0.34, 0, 1) - 0.45 * np.clip((0.2 - yy) / 0.2, 0, 1)   # 위 제목·아래 자막 가독
    last = None
    try:
        for i in range(n):
            t = t0 + i / fps
            z = 1.0 + 0.018 * t
            frame = np.zeros((H, W, 3), np.float32)
            for k, (s, im) in enumerate(sides):
                frame[:, k * half:(k + 1) * half] = _side_frame(im, z if (k == 0) != flip else 1.0 + 0.018 * t, (half, H), s.get("tone", "neutral"))
            frame *= shade
            img = Image.fromarray(frame.clip(0, 255).astype("uint8"))
            d = ImageDraw.Draw(img, "RGBA")
            p = ease(t / 0.5)
            d.rectangle((0, 0, W, 128), fill=(6, 12, 30, int(190 * p)))
            d.text((W // 2, 66), spec.get("title", ""), font=f_title, fill=(*(242, 184, 75), int(255 * p)), anchor="mm", stroke_width=3, stroke_fill=(5, 10, 25, 255))
            for k, (s, _) in enumerate(sides):
                cx = k * half + half // 2
                pk = ease((t - 0.2 * k) / 0.45)
                chip = s.get("chip", "")
                if chip:
                    cw_ = d.textlength(chip, font=f_chip) + 52
                    col = (255, 107, 107) if s.get("tone") == "down" else (242, 184, 75)
                    d.rounded_rectangle((cx - cw_ / 2, 200 - 8 + (1 - pk) * 30, cx + cw_ / 2, 262 + (1 - pk) * 30), 30, fill=(6, 12, 30, int(215 * pk)),
                                        outline=(*col, int(255 * pk)), width=3)
                    d.text((cx, 231 + (1 - pk) * 30), chip, font=f_chip, fill=(244, 246, 251, int(255 * pk)), anchor="mm")
                d.text((cx, 330 + (1 - pk) * 20), s.get("label", ""), font=f_lab, fill=(244, 246, 251, int(255 * pk)), anchor="mm", stroke_width=4, stroke_fill=(5, 10, 25, 255))
                if s.get("num") is not None:
                    v = s["num"] * ease((t - 0.35) / 1.6)
                    big = s.get("fmt", "{:,.0f}").format(v) + (s.get("unit", "") and " " + s["unit"])
                else:
                    big = s.get("text", "")
                col = (255, 107, 107, 255) if s.get("tone") == "down" else (242, 184, 75, 255)
                fin = (s.get("fmt", "{:,.0f}").format(s["num"]) + " " + s.get("unit", "")) if s.get("num") is not None else big
                sz = 150
                while sz > 56 and font(sz, "black").getlength(fin) > half - 190:
                    sz -= 6
                fb = font(sz, "black")
                d.text((cx, 520), big, font=fb, fill=col, anchor="mm", stroke_width=8, stroke_fill=(5, 10, 25, 255))
                if s.get("sub"):
                    d.text((cx, 690), s["sub"], font=f_sub, fill=(244, 246, 251, int(255 * ease((t - 0.8) / 0.5))), anchor="mm", stroke_width=4, stroke_fill=(5, 10, 25, 255))
            d.rectangle((half - 3, 128, half + 3, H), fill=(242, 184, 75, 235))
            r = 54 + 4 * math.sin(t * 4)
            d.ellipse((half - r, 540 - r, half + r, 540 + r), fill=(6, 12, 30, 245), outline=(242, 184, 75, 255), width=5)
            d.text((half, 540), "VS", font=font(46, "black"), fill=(242, 184, 75, 255), anchor="mm")
            last = np.asarray(img)
            pr.stdin.write(last.tobytes())
    finally:
        pr.stdin.close()
        pr.wait()
    if still_png and last is not None:
        from PIL import Image as _I
        _I.fromarray(last).save(still_png)
    if pr.returncode:
        raise RuntimeError("ffmpeg 스플릿 인코딩 실패")
    return {"path": str(out), "frames": n}
