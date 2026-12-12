#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""#241 경제 채널 3초 그래프 컷 — Manim(MIT) 독립 렌더러.

'숫자로 읽는 세상' 쇼츠에 얹을 1080x1920 세로 그래프 컷 1개를 뽑는 새 도구다.
기존 파이프라인(focus_short · econ_cartoon · stats_longform · worker)은 건드리지 않는다 — 이 파일 하나뿐.

원칙
- 숫자는 아래 DATA 한 곳에서만 온다. 화면 표시값은 전부 DATA 로 계산한 문자열이고,
  EXPECTED 와 한 글자라도 다르면 **렌더 전에** 멈춘다(효과 때문에 숫자를 바꾸지 않는다).
- 자막·음성은 이 컷에 넣지 않는다(자막/음성 분리 유지). 무음 영상만 만든다.
- 색은 BRAND_DESIGN_SYSTEM 한국식 등락색: 상승 #FF5A5F · 하락 #3D8FEF · 골드 #FFC857 · 차트 바탕 #0F172A.

사용(리포 루트에서)
  python studio/tools/graph_cut.py --check                    # 숫자·포맷만 검증(manim 없이 동작)
  python studio/tools/graph_cut.py --out output/graph_cut_241 # mp4 + 대표 프레임 png (+ ffprobe json)
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

W, H, FPS = 1080, 1920, 30
SECONDS = 2.9          # 총 길이(3.0초 이내). 앞 0.25초가 화면전환 몫.
PX_PER_UNIT = W / 8.0  # 세로 프레임도 x 8 units = 1080px 로 잡아 정사각 스케일

# ── 숫자(주문서 direct_run_222_2_econ_kospi_1212_v3b 기준) ─────────────────────
DATA = {
    "label": "코스피",
    "asof": "12월 11일 마감",
    "close": 5064.32,      # 종가
    "delta": -286.77,      # 전일 대비(pt)
    "source": "출처 · 연합뉴스 2026.12.11",
}
EXPECTED = {"prev": "5,351.09", "close": "5,064.32", "delta": "-286.77p", "pct": "-5.36%"}


def figures() -> dict:
    """DATA → 화면에 찍을 문자열. EXPECTED 와 다르면 SystemExit."""
    prev = round(DATA["close"] - DATA["delta"], 2)          # 5,351.09
    pct = (DATA["close"] - prev) / prev * 100.0             # -5.3586…
    fig = {
        "prev": f"{prev:,.2f}",
        "close": f"{DATA['close']:,.2f}",
        "delta": f"{DATA['delta']:+,.2f}p",
        "pct": f"{pct:+.2f}%",
    }
    bad = {k: {"계산": fig[k], "기대": v} for k, v in EXPECTED.items() if fig[k] != v}
    if bad:
        raise SystemExit("숫자 불일치 — 렌더 중단: " + json.dumps(bad, ensure_ascii=False))
    return fig


def render(out_dir: Path, fig: dict) -> Path:
    import numpy as np
    from manim import (
        UP, Create, DashedLine, Dot, FadeIn, FadeOut, GrowFromCenter, Line, Rectangle, Scene,
        Text, ValueTracker, config, tempconfig,
    )

    BG, CHART_BG = "#0B1220", "#0F172A"     # econ_cartoon/render.py 와 같은 값
    DOWN, GOLD = "#3D8FEF", "#FFC857"       # 한국식 하락 파랑 · 시그니처 골드
    WHITE_C, MUTED = "#F8FAFC", "#8FA3C8"
    FONT = "Malgun Gothic"                  # 윈도우 기본 한글 폰트(없으면 manim 기본 폰트로 폴백)

    def p(x, y):  # 픽셀 좌표(좌상단 원점) → manim 좌표
        return np.array([(x - W / 2) / PX_PER_UNIT, (H / 2 - y) / PX_PER_UNIT, 0.0])

    def txt(s, px, color=WHITE_C, size=48, bold=False, fit_w=None, fit_h=None):
        t = Text(s, font=FONT, color=color, font_size=size,
                 weight=("BOLD" if bold else "NORMAL"), disable_ligatures=True)
        if fit_w:
            t.scale_to_fit_width(fit_w)
        if fit_h:
            t.scale_to_fit_height(fit_h)
        return t.move_to(p(*px))

    class GraphCut(Scene):
        def construct(self):
            self.camera.background_color = BG

            panel = Rectangle(
                width=(984 - 96) / PX_PER_UNIT, height=(1120 - 380) / PX_PER_UNIT,
                fill_color=CHART_BG, fill_opacity=1.0,
                stroke_color=MUTED, stroke_width=2, stroke_opacity=0.28,
            ).move_to(p(540, 750))

            title = txt(DATA["label"], (540, 205), WHITE_C, 96, bold=True, fit_h=0.86)
            asof = txt(DATA["asof"], (540, 300), MUTED, 44, fit_h=0.40)
            prev_lb = txt(f"전일 {fig['prev']}", (430, 405), MUTED, 40, fit_h=0.30)
            close_lb = txt(f"종가 {fig['close']}", (930, 1082), WHITE_C, 62, bold=True, fit_h=0.46)
            close_lb.move_to(p(930, 1082), aligned_edge=np.array([1.0, 0.0, 0.0]))
            pct = txt(fig["pct"], (540, 1245), DOWN, 170, bold=True, fit_w=6.2)
            delta = txt(fig["delta"], (540, 1415), MUTED, 58, bold=True, fit_h=0.52)
            source = txt(DATA["source"], (540, 1492), MUTED, 34, fit_h=0.34)

            start, end = p(150, 452), p(932, 985)
            base = DashedLine(p(150, 452), p(960, 452), dash_length=0.12,
                              color=MUTED, stroke_width=3, stroke_opacity=0.22)
            line = Line(start, end, color=DOWN, stroke_width=14)
            pen = Dot(radius=0.085, color=WHITE_C).move_to(start)
            end_dot = Dot(radius=0.115, color=GOLD).move_to(end)
            tr = ValueTracker(0.0)
            pen.add_updater(lambda m: m.move_to(start + (end - start) * tr.get_value()))

            # 0.00~0.25 : 화면전환 몫(패널·제목 페이드인)
            self.add(panel)
            self.play(FadeIn(title, shift=0.10 * UP), FadeIn(asof), FadeIn(prev_lb),
                      FadeIn(source), FadeIn(base), run_time=0.25)
            self.add(pen)
            # 0.25~2.00 : 그래프가 왼쪽→오른쪽으로 그려짐(펜 끝 흰 점)
            self.play(Create(line), tr.animate.set_value(1.0), run_time=1.75)
            pen.clear_updaters()
            # 2.00~2.30 : 끝 점(골드) + 종가
            self.play(GrowFromCenter(end_dot), FadeIn(close_lb, shift=0.10 * UP),
                      FadeOut(pen), run_time=0.30)
            # 2.30~2.60 : -5.36% · -286.77p
            self.play(FadeIn(pct, shift=0.12 * UP), FadeIn(delta), run_time=0.30)
            # 2.60~2.90 : 여운
            self.wait(0.30)

    media = out_dir / "media"
    with tempconfig({
        "pixel_width": W, "pixel_height": H, "frame_rate": FPS,
        "frame_width": 8.0, "frame_height": 8.0 * H / W,
        "background_color": BG,
        "media_dir": str(media),
        "output_file": "graph_cut_241_kospi",
        "verbosity": "WARNING",
        "progress_bar": "none",
        "save_last_frame": False,
        "write_to_movie": True,
    }):
        GraphCut().render()

    mp4s = sorted(media.rglob("graph_cut_241_kospi.mp4"), key=lambda f: f.stat().st_mtime)
    if not mp4s:
        raise SystemExit("렌더 결과 mp4 를 찾지 못했습니다: " + str(media))
    dst = out_dir / "graph_cut_241_kospi.mp4"
    shutil.copy2(mp4s[-1], dst)
    return dst


def probe(mp4: Path, png: Path) -> dict:
    """ffprobe 로 길이·해상도·프레임 수, ffmpeg 로 대표 프레임(2.6초)."""
    info = {"file": mp4.name, "bytes": mp4.stat().st_size}
    exe = shutil.which("ffprobe")
    if exe:
        r = subprocess.run([exe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(mp4)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode == 0:
            d = json.loads(r.stdout)
            v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
            info.update({
                "duration_s": round(float(d.get("format", {}).get("duration", 0)), 3),
                "width": v.get("width"), "height": v.get("height"),
                "fps": v.get("r_frame_rate"), "frames": v.get("nb_frames"),
                "pix_fmt": v.get("pix_fmt"),
            })
    else:
        info["ffprobe"] = "not found"
    exe = shutil.which("ffmpeg")
    if exe:
        subprocess.run([exe, "-y", "-loglevel", "error", "-ss", "2.6", "-i", str(mp4),
                        "-frames:v", "1", str(png)], check=False)
        info["frame_png"] = str(png) if png.exists() else "failed"
    return info


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="숫자·포맷만 검증(manim 불필요)")
    ap.add_argument("--out", default="output/graph_cut_241")
    args = ap.parse_args()

    fig = figures()
    print("figures " + json.dumps(fig, ensure_ascii=False))
    if args.check:
        print("OK 숫자 일치 · 총 " + str(SECONDS) + "초 · " + str(W) + "x" + str(H) + " @" + str(FPS) + "fps")
        return 0

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    import time
    t0 = time.monotonic()
    mp4 = render(out, fig)
    render_s = round(time.monotonic() - t0, 1)
    png = out / "graph_cut_241_kospi_frame.png"
    info = probe(mp4, png)
    info["figures"] = fig
    info["render_seconds"] = render_s
    info["seconds_planned"] = SECONDS
    (out / "graph_cut_241_probe.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print("RESULT " + json.dumps(info, ensure_ascii=False))
    d = info.get("duration_s")
    ok = (d is not None and d <= 3.0 and info.get("width") == W and info.get("height") == H)
    print("VERDICT " + ("PASS 3초 이내 · 1080x1920 · 숫자 일치" if ok else "CHECK 길이/해상도 확인 필요"))
    return 0 if ok else 3


if __name__ == "__main__":
    raise SystemExit(main())
