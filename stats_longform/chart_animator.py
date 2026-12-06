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


def load_bg(path: str | Path | None) -> np.ndarray:
    from PIL import Image, ImageEnhance, ImageFilter
    if path and Path(path).exists():
        im = Image.open(path).convert("RGB").resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(6))
        im = ImageEnhance.Brightness(im).enhance(0.38)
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
    c.rect(120, 90, W - 240, H - 180, PANEL, alpha=0.88, r=36)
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
    c.text(cx, cy - 15, f"{v:.0f}%", size=84, color=GOLD, bold=True)
    c.text(cx, cy + 75, spec.get("label", ""), size=30, color=TEXT)
    c.rect(1130, 480, 22, 22, GOLD, r=5)
    c.text(1175, 491, f"{spec.get('label', '')}  {spec['value']:g}%", size=34, ha="left")
    c.rect(1130, 560, 22, 22, BLUE, alpha=0.6, r=5)
    c.text(1175, 571, f"{spec.get('rest_label', '나머지')}  {100 - spec['value']:g}%", size=34, ha="left")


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
        c.text(x + cw / 2, y + 168, it["value"], size=68, color=GOLD, bold=True, alpha=a)


DRAW = {"bars": draw_bars, "donut": draw_donut, "gauge": draw_gauge, "line": draw_line, "kpis": draw_kpis}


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
