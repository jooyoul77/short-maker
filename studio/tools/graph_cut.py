#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""경제 채널 3초 그래프 컷 — Manim(MIT) 렌더러 (#241 · 파이프라인 연결 #243).

'숫자로 읽는 세상' 이슈 쇼츠에 얹는 1080x1920 세로 그래프 컷 1개를 뽑는다.
쓰는 곳은 두 군데다.
  1) 단독 실행 — `python studio/tools/graph_cut.py --out output/graph_cut_243`
  2) 파이프라인 삽입 — `stats_longform/graph_cut_insert.py` 가 주문서(`issue_short`)의
     `graph_cut` 블록으로 이 파일을 불러 렌더한 뒤 지정한 컷의 배경 영상으로 깐다.

원칙
- 숫자는 주문서(`graph_cut` 블록 / `--data` JSON)에서만 온다. 화면 표시값은 전부 그 숫자로 계산한
  문자열이고, 계산·반올림이 선언값과 어긋나면 **렌더 전에** 멈춘다(효과 때문에 숫자를 바꾸지 않는다).
- 자막·음성은 이 컷에 넣지 않는다(자막/음성 분리 유지). 무음 영상만 만든다.
- 하단 y 1500 아래는 쇼츠 자막 띠 자리로 비운다.
- 색은 BRAND_DESIGN_SYSTEM 한국식 등락색: 상승 `#FF5A5F` · 하락 `#3D8FEF` · 골드 `#FFC857` · 차트 바탕 `#0F172A`.

사용(리포 루트에서)
  python studio/tools/graph_cut.py --check                      # 기본값(코스피 #241) 숫자 검증 — manim 불필요
  python studio/tools/graph_cut.py --data spec.json --check     # 주문서 데이터 숫자 검증 — manim 불필요
  python studio/tools/graph_cut.py --data spec.json --out output/graph_cut_243 [--out-name graph_cut]

종료 코드: 0 성공 · 2 데이터 오류 · 3 길이·해상도 불합격 · 4 숫자 게이트 불일치
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

W, H, FPS = 1080, 1920, 30
SECONDS = 2.9          # 총 길이(3.0초 이내). 앞 0.25초가 화면전환 몫.
PX_PER_UNIT = W / 8.0  # 세로 프레임도 x 8 units = 1080px 로 잡아 정사각 스케일
STEM = "graph_cut_241_kospi"   # #241/#242 산출 파일 이름(기본값)

DATA_KEYS = ("title", "subtitle", "date_label", "close_label", "prev", "close", "delta", "pct", "source", "unit")

# ── 기본값: #241 코스피 컷(주문서 direct_run_222_2_econ_kospi_1212_v3b) ──────────────
DEFAULT_DATA = {
    "title": "코스피",
    "subtitle": "12월 11일 마감",
    "date_label": "전일",
    "close_label": "종가",
    "prev": 5351.09,       # 전일 종가
    "close": 5064.32,      # 종가
    "delta": -286.77,      # 전일 대비(pt)
    "pct": -5.36,          # 전일 대비 %
    "source": "출처 · 연합뉴스 2026.12.11",
    "unit": "p",
}
# #241 승인본 잠금값 — 기본값으로 뽑을 때 화면 글자가 이 값과 다르면 실패한다(회귀 방지).
DEFAULT_EXPECTED = {"prev": "5,351.09", "close": "5,064.32", "delta": "-286.77p", "pct": "-5.36%"}


class NumberGate(ValueError):
    """화면 숫자·선언 숫자가 어긋남 — 렌더하지 않는다(호출부는 이 예외를 잡아 카드로 폴백)."""


# ── 주문서 데이터 → 화면 숫자 ────────────────────────────────────────────────
def _text(v, what: str, limit: int, *, required: bool = False) -> str:
    if v is None:
        v = ""
    if not isinstance(v, str):
        raise ValueError(f"{what}: 문자열이어야 합니다")
    s = v.strip().replace("\n", " ")
    if required and not s:
        raise ValueError(f"{what}: 비어 있습니다")
    if len(s) > limit:
        raise ValueError(f"{what}: {limit}자를 넘습니다({len(s)}자)")
    return s


def _num(v, what: str, *, required: bool = True) -> float | None:
    if v is None or v == "":
        if required:
            raise ValueError(f"{what}: 숫자가 필요합니다")
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"{what}: 숫자여야 합니다({v!r})")
    f = float(v)
    if not math.isfinite(f):
        raise ValueError(f"{what}: 유한한 숫자여야 합니다")
    return f


def normalize(data: dict | None = None) -> dict:
    """주문서/`--data` 값 검증 + 기본값 채우기. 렌더에 쓰는 정규화 dict 를 돌려준다.

    delta·pct 를 주지 않으면 close·prev 로 계산한다. 준 값이 계산값과 다르면 NumberGate(렌더 중단).
    """
    d = dict(DEFAULT_DATA if data is None else data)
    if not isinstance(d, dict):
        raise ValueError("데이터는 JSON 객체여야 합니다")
    unknown = sorted(set(d) - set(DATA_KEYS))
    if unknown:
        raise ValueError(f"모르는 키 '{unknown[0]}' (허용: {', '.join(DATA_KEYS)})")
    out = {
        "title": _text(d.get("title"), "title", 24, required=True),
        "subtitle": _text(d.get("subtitle"), "subtitle", 40),
        "date_label": _text(d.get("date_label"), "date_label", 12) or "전일",
        "close_label": _text(d.get("close_label"), "close_label", 12) or "종가",
        "source": _text(d.get("source"), "source", 60),
        "unit": _text(d.get("unit"), "unit", 4) or "p",
    }
    prev = _num(d.get("prev"), "prev")
    close = _num(d.get("close"), "close")
    if prev == 0:
        raise ValueError("prev: 0 은 쓸 수 없습니다(등락률 계산 불가)")
    calc_delta = round(close - prev, 2)
    calc_pct = round((close - prev) / prev * 100.0, 2)
    delta = _num(d.get("delta"), "delta", required=False)
    pct = _num(d.get("pct"), "pct", required=False)
    bad = {}
    if delta is not None and abs(delta - calc_delta) > 0.005:
        bad["delta"] = {"선언": f"{delta:+,.2f}", "계산": f"{calc_delta:+,.2f}"}
    if pct is not None and abs(pct - calc_pct) > 0.005:
        bad["pct"] = {"선언": f"{pct:+.2f}%", "계산": f"{calc_pct:+.2f}%"}
    if bad:
        raise NumberGate("숫자 불일치 — 렌더 중단: " + json.dumps(bad, ensure_ascii=False))
    out.update({"prev": prev, "close": close,
                "delta": calc_delta if delta is None else delta,
                "pct": calc_pct if pct is None else pct})
    return out


def figures(d: dict) -> dict:
    """정규화 dict → 화면에 찍을 문자열. 반올림으로 선언값이 사라지면 NumberGate."""
    fig = {
        "prev": f"{d['prev']:,.2f}",
        "close": f"{d['close']:,.2f}",
        "delta": f"{d['delta']:+,.2f}{d['unit']}",
        "pct": f"{d['pct']:+.2f}%",
    }
    bad = {}
    for k in ("prev", "close"):            # 화면 문자열이 값을 그대로 되돌리는지(반올림 손실 없음)
        if abs(float(fig[k].replace(",", "")) - d[k]) > 0.005:
            bad[k] = {"화면": fig[k], "값": d[k]}
    if abs(round(d["delta"], 2) - d["delta"]) > 0.005:
        bad["delta"] = {"화면": fig["delta"], "값": d["delta"]}
    if bad:
        raise NumberGate("숫자 불일치 — 렌더 중단: " + json.dumps(bad, ensure_ascii=False))
    return fig


def check(data: dict | None = None) -> tuple[dict, dict]:
    """주문서 데이터 → (정규화 dict, 화면 문자열). 기본값이면 #241 잠금값과 대조한다."""
    d = normalize(data)
    fig = figures(d)
    if data is None:
        bad = {k: {"계산": fig[k], "기대": v} for k, v in DEFAULT_EXPECTED.items() if fig[k] != v}
        if bad:
            raise NumberGate("숫자 불일치 — 렌더 중단: " + json.dumps(bad, ensure_ascii=False))
    return d, fig


# ── 렌더 ────────────────────────────────────────────────────────────────
def render(out_dir: Path, fig: dict, data: dict, stem: str = STEM) -> Path:
    import numpy as np
    from manim import (
        UP, Create, DashedLine, Dot, FadeIn, FadeOut, GrowFromCenter, Line, Rectangle, Scene,
        Text, ValueTracker, tempconfig,
    )

    BG, CHART_BG = "#0B1220", "#0F172A"     # econ_cartoon/render.py 와 같은 값
    UP_RED, DOWN_BLUE, GOLD = "#FF5A5F", "#3D8FEF", "#FFC857"   # 한국식 등락색
    WHITE_C, MUTED = "#F8FAFC", "#8FA3C8"
    FONT = "Malgun Gothic"                  # 윈도우 기본 한글 폰트(없으면 manim 기본 폰트로 폴백)
    rising = data["delta"] > 0
    flat = abs(data["delta"]) < 0.005
    trend = GOLD if flat else (UP_RED if rising else DOWN_BLUE)
    TOP_Y, BOT_Y, MID_Y = 452, 985, 718

    def p(x, y):  # 픽셀 좌표(좌상단 원점) → manim 좌표
        return np.array([(x - W / 2) / PX_PER_UNIT, (H / 2 - y) / PX_PER_UNIT, 0.0])

    def txt(s, px, color=WHITE_C, size=48, bold=False, fit_w=None, fit_h=None, max_w=None):
        t = Text(s, font=FONT, color=color, font_size=size,
                 weight=("BOLD" if bold else "NORMAL"), disable_ligatures=True)
        if fit_h:
            t.scale_to_fit_height(fit_h)
        if fit_w:
            t.scale_to_fit_width(fit_w)
        if max_w and t.width > max_w:
            t.scale_to_fit_width(max_w)
        return t.move_to(p(*px))

    class GraphCut(Scene):
        def construct(self):
            self.camera.background_color = BG

            panel = Rectangle(
                width=(984 - 96) / PX_PER_UNIT, height=(1120 - 380) / PX_PER_UNIT,
                fill_color=CHART_BG, fill_opacity=1.0,
                stroke_color=MUTED, stroke_width=2, stroke_opacity=0.28,
            ).move_to(p(540, 750))

            title = txt(data["title"], (540, 205), WHITE_C, 96, bold=True, fit_h=0.86, max_w=6.4)
            asof = txt(data["subtitle"], (540, 300), MUTED, 44, fit_h=0.40, max_w=6.4)
            # 값 라벨은 선 진행 방향 반대쪽에 붙인다(상승=아래, 하락=위) — 점과 겹치지 않게
            prev_y = MID_Y if flat else (BOT_Y if rising else TOP_Y)
            close_y = MID_Y if flat else (TOP_Y if rising else BOT_Y)
            prev_lb_y = prev_y + (45 if rising else -45)
            close_lb_y = close_y + (-97 if rising else 97)
            prev_lb = txt(f"{data['date_label']} {fig['prev']}", (430, prev_lb_y), MUTED, 40, fit_h=0.30)
            close_lb = txt(f"{data['close_label']} {fig['close']}", (930, close_lb_y), WHITE_C, 62,
                           bold=True, fit_h=0.46)
            close_lb.move_to(p(930, close_lb_y), aligned_edge=np.array([1.0, 0.0, 0.0]))
            pct = txt(fig["pct"], (540, 1245), trend, 170, bold=True, fit_w=6.2)
            delta = txt(fig["delta"], (540, 1415), MUTED, 58, bold=True, fit_h=0.52)
            source = txt(data["source"], (540, 1492), MUTED, 34, fit_h=0.34) if data["source"] else None

            start, end = p(150, prev_y), p(932, close_y)
            base = DashedLine(p(150, prev_y), p(960, prev_y), dash_length=0.12,
                              color=MUTED, stroke_width=3, stroke_opacity=0.22)
            line = Line(start, end, color=trend, stroke_width=14)
            pen = Dot(radius=0.085, color=WHITE_C).move_to(start)
            end_dot = Dot(radius=0.115, color=GOLD).move_to(end)
            tr = ValueTracker(0.0)
            pen.add_updater(lambda m: m.move_to(start + (end - start) * tr.get_value()))

            # 0.00~0.25 : 화면전환 몫(패널·제목 페이드인)
            self.add(panel)
            first = [FadeIn(title, shift=0.10 * UP), FadeIn(asof), FadeIn(prev_lb), FadeIn(base)]
            if source is not None:
                first.append(FadeIn(source))
            self.play(*first, run_time=0.25)
            self.add(pen)
            # 0.25~2.00 : 그래프가 왼쪽→오른쪽으로 그려짐(펜 끝 흰 점)
            self.play(Create(line), tr.animate.set_value(1.0), run_time=1.75)
            pen.clear_updaters()
            # 2.00~2.30 : 끝 점(골드) + 종가
            self.play(GrowFromCenter(end_dot), FadeIn(close_lb, shift=0.10 * UP),
                      FadeOut(pen), run_time=0.30)
            # 2.30~2.60 : 등락률 · 등락폭
            self.play(FadeIn(pct, shift=0.12 * UP), FadeIn(delta), run_time=0.30)
            # 2.60~2.90 : 여운
            self.wait(0.30)

    media = out_dir / "media"
    with tempconfig({
        "pixel_width": W, "pixel_height": H, "frame_rate": FPS,
        "frame_width": 8.0, "frame_height": 8.0 * H / W,
        "background_color": BG,
        "media_dir": str(media),
        "output_file": stem,
        "verbosity": "WARNING",
        "progress_bar": "none",
        "save_last_frame": False,
        "write_to_movie": True,
    }):
        GraphCut().render()

    mp4s = sorted(media.rglob(f"{stem}.mp4"), key=lambda f: f.stat().st_mtime)
    if not mp4s:
        raise SystemExit("렌더 결과 mp4 를 찾지 못했습니다: " + str(media))
    dst = out_dir / f"{stem}.mp4"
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


GRAPH_ONLY_KEYS = frozenset({"beat"})       # 파이프라인 전용(어느 컷에 깔지) — 렌더 데이터가 아니다


def _load_data(path: str | None) -> dict | None:
    """`--data` → 렌더 데이터. 같은 모양의 JSON, `graph_cut` 블록, 주문서 전체를 모두 받는다."""
    if not path:
        return None
    p = Path(path)
    raw = p.read_text(encoding="utf-8-sig") if p.is_file() else path     # 파일 또는 JSON 문자열
    try:
        d = json.loads(raw)
    except ValueError as e:
        raise ValueError(f"--data 를 JSON 으로 읽지 못했습니다: {e}")
    payload = d.get("payload") if isinstance(d, dict) else None
    for cand in (d.get("graph_cut") if isinstance(d, dict) else None,
                 payload.get("graph_cut") if isinstance(payload, dict) else None):
        if isinstance(cand, dict):
            d = cand
            break
    if isinstance(d, dict):          # 어느 컷에 깔지는 렌더와 무관 — 떼어 내고 나머지는 엄격히 본다
        d = {k: v for k, v in d.items() if k not in GRAPH_ONLY_KEYS}
    return d


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="숫자·포맷만 검증(manim 불필요)")
    ap.add_argument("--data", default=None, help="주문서 graph_cut 블록 / 같은 모양의 JSON 파일·문자열")
    ap.add_argument("--out", default="output/graph_cut_241")
    ap.add_argument("--out-name", default=STEM, help="산출 파일 이름(확장자 제외)")
    args = ap.parse_args()

    try:
        data, fig = check(_load_data(args.data))
    except NumberGate as e:
        print(str(e))
        return 4
    except (ValueError, OSError) as e:
        print(f"[데이터 오류] {e}")
        return 2
    print("figures " + json.dumps(fig, ensure_ascii=False))
    if args.check:
        print("OK 숫자 일치 · 총 " + str(SECONDS) + "초 · " + str(W) + "x" + str(H) + " @" + str(FPS) + "fps")
        return 0

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    stem = args.out_name.strip() or STEM
    import time
    t0 = time.monotonic()
    mp4 = render(out, fig, data, stem)
    render_s = round(time.monotonic() - t0, 1)
    png = out / f"{stem}_frame.png"
    info = probe(mp4, png)
    info["figures"] = fig
    info["data"] = {k: data[k] for k in ("title", "subtitle", "prev", "close", "delta", "pct")}
    info["render_seconds"] = render_s
    info["seconds_planned"] = SECONDS
    (out / f"{stem}_probe.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print("RESULT " + json.dumps(info, ensure_ascii=False))
    d = info.get("duration_s")
    ok = (d is not None and d <= 3.0 and info.get("width") == W and info.get("height") == H)
    print("VERDICT " + ("PASS 3초 이내 · 1080x1920 · 숫자 일치" if ok else "CHECK 길이/해상도 확인 필요"))
    return 0 if ok else 3


if __name__ == "__main__":
    raise SystemExit(main())
