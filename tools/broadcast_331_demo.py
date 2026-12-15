#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""broadcast_331 — '경제 방송국 연출 시스템' 1단계 시범편 (45초 · 유음 · 격리).

방송국 화면 구성을 그대로 따라 만든 16:9 브리핑 영상 1편을 뽑는다.
  ① A안 야경 뉴스룸 데스크(#328 확정) + L1 헤드라인 카드            — 오프닝
  ② 대형 LED 스크린 뉴스룸 + 실제 원·엔 하락 그래프(실제 수치)      — 핵심 브리핑
  ③ L5 빅넘버(816원) + 비교 막대 + 하단 뉴스 티커                  — 내 지갑 영향
성우는 주열님이 확정한 `anchor_v2_seed202_pause`(로컬 Qwen3-TTS 복제, 폴백 없음).

## 격리 원칙
- 기존 정식 파이프라인(`stats_longform/longform_render.py`·`blog_auto`·`LAYOUTS_ON` 기본값)을 건드리지 않는다.
  이 파일은 **읽기 전용으로만** 그 부품을 가져다 쓴다(L1/L5 카드·로어서드·자막 줄바꿈·성우 어댑터).
- 산출물은 전부 `rendered/broadcast_331/` 아래에만 쓴다. 유튜브 업로드 없음.

## 실행
  python tools/broadcast_331_demo.py --selftest                  # GPU·네트워크·TTS 없이 순수 함수만 검사
  python tools/broadcast_331_demo.py --graph                    # LED 스크린용 그래프 PNG 만
  python tools/broadcast_331_demo.py --frames                   # 배경·패널·화면 8장 PNG
  python tools/broadcast_331_demo.py --tts                      # 성우 8문장 합성 + 타이밍
  python tools/broadcast_331_demo.py --render                   # 컷 렌더 + 자막 + 오디오 → mp4
  python tools/broadcast_331_demo.py --all --upload --report    # 전체 → 드라이브 → 보고서
  python tools/broadcast_331_demo.py --all --fake-tts --report  # (로컬 점검) 음성 없이 무음으로 전체 경로
종료 코드: 0 성공 / 2 인자·자산 없음 / 3 결과 불합격(길이·해상도) / 4 생성·합성 실패

## 숫자 출처
- `stats_longform/episodes_auto_jp_rates.py` FACTS: `krw_per_100jpy` 816.28(12-14) ·
  `krw_per_100jpy_1211` 822.26(12-11) · `boj.to_pct` 1.50 · `boj.meeting` 2026-12-17~18 ·
  `boj.years_high` 31 · `years_high` 근거 1995년.
- 파생값 2개만 계산해 쓴다: 10만 엔 = 816.28×1,000 = 816,280원 / 822.26−816.28 = 5.98원(≈6원, −0.727%).
- 그래프에 찍히는 점은 위 **실제 값 3개(12/7·12/11·12/14)** 뿐이다. 없는 날짜 값을 지어내지 않는다.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import wave
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

W, H, FPS = 1920, 1080, 30
STEM = "broadcast_331_demo"
WORK = ROOT / "rendered" / "broadcast_331"
DRIVE_DIR = Path(r"G:\내 드라이브") / "shorts-queue" / "broadcast_331"
SCHEMA = "broadcast331_v1"

GAP_S, SCENE_GAP_S, LEAD_S, TAIL_S = 0.30, 0.55, 0.55, 0.90

# ---------------------------------------------------------------- ① 대본
# 방송국 브리핑 4단: [오프닝 훅 → 사건·배경 → 핵심 숫자 3개 → 내 지갑 영향]
# 화면 자막은 원문 숫자, 읽기는 `stats_longform.common.tts_text` 가 한글 수로 바꾼다(발음 게이트 통과 조합).
SCRIPT: list[dict] = [
    {"id": "s1", "scene": 1, "text": "100엔이 816원까지 내려왔습니다. 19년 만에 가장 낮은 값이에요.",
     "line": "100엔 816원 · 19년 만 최저"},
    {"id": "s2", "scene": 1, "text": "사흘 만에 822원에서 816원으로, 6원 가까이 빠졌습니다.",
     "line": "12월 11일 822원 → 14일 816원"},
    {"id": "s3", "scene": 2, "text": "17일과 18일, 일본은행이 금리를 또 올릴 것으로 보입니다.",
     "line": "일본은행 17~18일 회의 · 1.50% 인상 관측"},
    {"id": "s4", "scene": 2, "text": "31년 만에 가장 높은 금리가 되는데도, 엔화는 오히려 약해졌습니다.",
     "line": "금리 31년 만 최고 · 엔화는 오히려 약세"},
    {"id": "s5", "scene": 2, "text": "816원, 19년 만 최저, 31년 만 금리 인상. 세 숫자만 기억하세요.",
     "line": "816원 · 19년 만 최저 · 31년 만 인상"},
    {"id": "s6", "scene": 3, "text": "10만 엔을 바꾸면 81만 6,280원, 지난주보다 6천 원쯤 덜 듭니다.",
     "line": "10만 엔 = 81만 6,280원"},
    {"id": "s7", "scene": 3, "text": "여행 가시는 분은 유리하고, 일본에서 버시는 분은 불리합니다.",
     "line": "여행은 유리 · 일본에서 근무하는 분은 불리"},
    {"id": "s8", "scene": 3, "text": "다음 주 일본은행 결정, 816원 선이 지켜지는지 함께 보시죠.",
     "line": "다음 주 일본은행 결정 주목"},
]

# ---------------------------------------------------------------- ② 화면 데이터 (실제 수치만)
RATES = [("2026-12-07", 816.28), ("2026-12-11", 822.26), ("2026-12-14", 816.28)]
FACTS = {"krw_per_100jpy": 816.28, "krw_per_100jpy_1211": 822.26, "boj_to_pct": 1.50,
         "boj_meeting": "12월 17~18일", "years_high": 31, "years_low": 19,
         "src": "한국은행 ECOS · 이데일리", "date": "2026-12-14"}

L1_CARD = {
    "kind": "headline", "kicker": "분석",
    "text": "100엔 816원,\n19년 만에 최저", "highlight": "19년 만에 최저",
    "sub": "사흘 만에 822원대에서 816원으로",
    "kpis": [{"label": "일본 기준금리", "value": "1.25 → 1.50%"},
             {"label": "인상 시점", "value": "12월 17~18일"},
             {"label": "금리 수준", "value": "31년 만 최고"}],
    "src": FACTS["src"], "date": FACTS["date"],
    "chips": ["엔저", "19년 만", "816원"],
}
L5_CARD = {
    "kind": "kpi", "label": "원·엔 재정환율 100엔당", "value": "816원",
    "caption": "2007년 12월 이후 19년 만에 최저", "src": FACTS["src"], "date": FACTS["date"],
    "bars": [{"label": "12/11", "value": 822.26, "text": "822.26"},
             {"label": "12/14", "value": 816.28, "text": "816.28"}],
}
NEWS = {"tag": "분석", "headline": "엔화 19년 만에 최저 · 100엔 816원", "src": FACTS["src"]}

# LED 패널이 놓이는 자리(1920x1080). 배경이 화면을 정확히 가운데 두지 못해도 이 사각형에 우리가
# 직접 '스크린'을 그려 넣으므로 합성 결과가 흔들리지 않는다. `--screen-box` 로 바꿀 수 있다.
SCREEN_BOX = (310, 110, 1610, 841)


# ---------------------------------------------------------------- 유틸
def log(m: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {m}", flush=True)


def run(cmd: list[str], cwd: Path | None = None, quiet: bool = True) -> str:
    r = subprocess.run([str(c) for c in cmd], cwd=str(cwd or WORK), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"{Path(str(cmd[0])).name} 실패({r.returncode}): {(r.stderr or r.stdout or '')[-600:]}")
    return r.stdout if not quiet else ""


def probe(path: Path) -> dict:
    out = run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path], cwd=path.parent,
              quiet=False)
    j = json.loads(out)
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), {})
    return {"duration": round(float(j.get("format", {}).get("duration", 0)), 3),
            "bytes": int(j.get("format", {}).get("size", 0)),
            "vcodec": v.get("codec_name"), "width": v.get("width"), "height": v.get("height"),
            "fps": v.get("r_frame_rate"), "frames": v.get("nb_frames"),
            "acodec": a.get("codec_name"), "sample_rate": a.get("sample_rate"), "channels": a.get("channels")}


_FONTS_READY = False


def font_guard() -> str:
    """윈도우 맑은 고딕이 없는 환경(로컬 점검)에서만 대체 폰트로 바꾼다. 리포 기본값은 건드리지 않는다."""
    global _FONTS_READY
    from studio.pipeline import cards as C
    if _FONTS_READY:
        return C.FONT_BOLD
    if not Path(C.FONT_BOLD).exists():
        for cand in ("/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
                     "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
                     "/System/Library/Fonts/AppleSDGothicNeo.ttc"):
            if Path(cand).exists():
                C.FONT_BOLD = C.FONT_REG = cand
                log(f"폰트 대체(로컬 점검용): {cand}")
                break
    _FONTS_READY = True
    return C.FONT_BOLD


def spoken(text: str) -> str:
    """화면 문장 → 읽기 문장(숫자 한글화 + 발음 사전). #110·#80 경로 그대로."""
    from stats_longform.common import tts_text
    return tts_text(text)


# ---------------------------------------------------------------- ③ 그래프 (PIL만, 외부 라이브러리 0)
def _parse(d: str) -> date:
    return datetime.strptime(d, "%Y-%m-%d").date()


def render_graph(path: Path, size: tuple[int, int] = (1200, 600)) -> dict:
    """LED 스크린에 올릴 원·엔 하락 그래프. 점은 실제 값 3개뿐(12/7·12/11·12/14)."""
    from PIL import Image, ImageDraw, ImageFilter

    Wg, Hg = size
    BG, PANEL, GRID = (5, 9, 19), (10, 18, 38), (255, 255, 255, 26)
    GOLD, CORAL, TEXT, DIM = (242, 184, 75), (255, 107, 107), (234, 240, 255), (143, 163, 201)
    im = Image.new("RGB", (Wg, Hg), BG)
    d = ImageDraw.Draw(im, "RGBA")
    C = __import__("studio.pipeline.cards", fromlist=["cards"])   # 폰트 캐시·fit_text 재사용
    fb = lambda s: C._font(C.FONT_BOLD, max(10, int(s)))          # noqa: E731
    fr = lambda s: C._font(C.FONT_REG, max(10, int(s)))           # noqa: E731

    # 바탕 결(스크린 유리 느낌)
    for y in range(0, Hg, 3):
        d.line((0, y, Wg, y), fill=(255, 255, 255, 8))
    d.rectangle((0, 0, Wg, 6), fill=(*GOLD, 200))
    d.text((34, 26), "원·엔 재정환율 · 100엔당", font=fb(Hg * 0.050), fill=GOLD)
    d.text((Wg - 34, 32), "2026년 12월 7일 ~ 14일", font=fr(Hg * 0.036), fill=DIM, anchor="ra")

    # 플롯 영역
    px0, py0, px1, py1 = 74, int(Hg * 0.24), int(Wg * 0.70), int(Hg * 0.80)
    lo, hi = 813.4, 824.6
    d0, d1 = _parse("2026-12-05"), _parse("2026-12-16")          # 좌우 여백을 준 실제 날짜 축
    span = max(1, (d1 - d0).days)

    def X(day: date) -> float:
        return px0 + (px1 - px0) * ((day - d0).days / span)

    def Y(v: float) -> float:
        return py1 - (py1 - py0) * ((v - lo) / (hi - lo))

    for tick in (814, 816, 818, 820, 822, 824):
        y = Y(tick)
        d.line((px0, y, px1, y), fill=GRID, width=1)
        d.text((px0 - 12, y), str(tick), font=fr(Hg * 0.030), fill=DIM, anchor="rm")

    # 19년 만 최저 기준선
    ylow = Y(FACTS["krw_per_100jpy"])
    for x in range(px0, px1, 26):
        d.line((x, ylow, x + 13, ylow), fill=(*GOLD, 190), width=2)
    d.text((34, 74), "● 2007년 12월 이후 최저 816.28", font=fb(Hg * 0.032), fill=GOLD)

    pts = [(X(_parse(ds)), Y(v), _parse(ds), v) for ds, v in RATES]
    # 아래 면 채우기(옅은 붉은 면)
    d.polygon([(pts[0][0], py1), *[(x, y) for x, y, *_ in pts], (pts[-1][0], py1)], fill=(*CORAL, 70))
    d.line([(x, y) for x, y, *_ in pts], fill=CORAL, width=6, joint="curve")
    # 마지막 점 강조(글로우)
    gx, gy = pts[-1][0], pts[-1][1]
    glow = Image.new("RGBA", (Wg, Hg), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((gx - 42, gy - 42, gx + 42, gy + 42), fill=(*CORAL, 120))
    im.paste(Image.new("RGB", (Wg, Hg), CORAL), (0, 0), glow.filter(ImageFilter.GaussianBlur(18)).split()[3])
    for x, y, day, v in pts:
        d.ellipse((x - 11, y - 11, x + 11, y + 11), fill=PANEL, outline=CORAL, width=4)
        below = (x > px1 - 40)                      # 마지막 점은 라벨을 아래로(오른쪽 블록과 겹치지 않게)
        d.text((x, y + 26 if below else y - 24), f"{v:,.2f}", font=fb(Hg * 0.038), fill=TEXT,
               anchor="mt" if below else "mb")
    for x, y, day, v in pts:
        d.text((x, py1 + 18), f"{day.month}/{day.day}", font=fr(Hg * 0.034), fill=DIM, anchor="ma")

    # 12/11 → 12/14 하락 강조
    xa, ya = pts[1][0], pts[1][1]
    xb, yb = pts[2][0], pts[2][1]
    d.line((xa, ya, xb, yb), fill=(*GOLD, 255), width=2)
    d.text(((xa + xb) / 2, max(ya, yb) + 46), "▼ 5.98원 (-0.73%)", font=fb(Hg * 0.034), fill=CORAL, anchor="ma")
    d.line((px0, py1, px1, py1), fill=(255, 255, 255, 70), width=2)

    # 오른쪽 빅 넘버 블록
    bx = int(Wg * 0.755)
    d.text((bx, int(Hg * 0.26)), "지금 100엔", font=fr(Hg * 0.036), fill=DIM)
    v, pt = C.fit_text(d, "816.28", int(Wg * 0.20), int(Hg * 0.145), int(Hg * 0.07), C.FONT_BOLD)
    bigf = fb(pt)
    d.text((bx, int(Hg * 0.33)), v, font=bigf, fill=GOLD)
    d.text((bx + d.textlength(v, font=bigf) + 8, int(Hg * 0.33) + int(pt * 0.74)), "원", font=fb(Hg * 0.046), fill=TEXT)
    d.text((bx, int(Hg * 0.60)), "12월 11일 822.26원 대비", font=fr(Hg * 0.030), fill=DIM)
    d.text((bx, int(Hg * 0.65)), "▼ 5.98원", font=fb(Hg * 0.055), fill=CORAL)
    d.text((bx, int(Hg * 0.74)), "19년 만 최저", font=fb(Hg * 0.040), fill=TEXT)
    d.text((34, Hg - 34), f"출처 {FACTS['src']} · {FACTS['date']} 기준", font=fr(Hg * 0.028), fill=DIM)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return {"file": path.name, "size": list(im.size), "points": [{"date": d_, "value": v_} for d_, v_ in RATES],
            "derived": {"10man_yen_krw": 816_280, "delta_krw": 5.98, "delta_pct": -0.727}}


# ---------------------------------------------------------------- ④ 하단 뉴스 티커
def ticker(line: str, chips: list[str], tag: str = "리포트"):
    """하단 뉴스 티커 — 방송국 로어서드. (news_frame.lower_third 는 96px 안에서 글자가 아래로 붙어
    폰트에 따라 잘리므로, 시범편은 여기서 세로 중앙 정렬로 직접 그린다.)"""
    from PIL import Image, ImageDraw
    from studio.pipeline import cards as C
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    y0 = H - 96
    d.rectangle((0, y0, W, H), fill=(7, 14, 36, 240))
    d.rectangle((0, y0, W, y0 + 3), fill=C._rgba(C.GOLD))
    x = 56
    d.rounded_rectangle((x, y0 + 28, x + 150, y0 + 68), 8, fill=(196, 28, 44, 255))
    d.text((x + 75, y0 + 48), tag, font=C._font(C.FONT_BOLD, 30), fill=(255, 255, 255, 255), anchor="mm")
    x += 168
    for c in chips[:2]:
        cw = max(96, 30 + 26 * len(c))
        im.alpha_composite(C.pill(c, "navy", (cw, 40), 28), (x, y0 + 28))
        x += cw + 14
    t, pt = C.fit_text(d, line, W - x - 250, 38, 28)
    d.text((x, y0 + 49), t, font=C._font(C.FONT_BOLD, pt), fill=C._rgba(C.TEXT), anchor="lm")
    d.text((W - 52, y0 + 49), "숫자로 읽는 세상", font=C._font(C.FONT_BOLD, 26),
           fill=C._rgba(C.GOLD, 0.92), anchor="rm")
    return im


# ---------------------------------------------------------------- ④ 화면 합性 (plate + UI 분리)
def _fit_full(im):
    """배경을 1920x1080 으로 cover-fit."""
    from PIL import Image
    im = im.convert("RGB")
    if im.size != (W, H):
        r = max(W / im.width, H / im.height)
        im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
        l, t = (im.width - W) // 2, (im.height - H) // 2
        im = im.crop((l, t, l + W, t + H))
    return im


def _save_pair(plate, ui, out_dir: Path, sid: str) -> dict:
    """plate(배경·세트)는 켄번즈로 움직이고, ui(카드·티커·뱃지)는 흔들리지 않게 위에 얹는다."""
    from PIL import Image
    out_dir.mkdir(parents=True, exist_ok=True)
    pp, up, vp = out_dir / f"plate_{sid}.png", out_dir / f"ui_{sid}.png", out_dir / f"frame_{sid}.png"
    plate.convert("RGB").save(pp)
    ui.save(up)
    Image.alpha_composite(plate.convert("RGBA"), ui).convert("RGB").save(vp)
    return {"file": vp.name, "plate": pp.name, "ui": up.name}


def scene_led(bg_path: Path, graph_path: Path, out_dir: Path, sid: str, box=SCREEN_BOX, line: str = "") -> dict:
    """대형 LED 스크린 세트(plate) + 뉴스 뱃지·티커(ui)."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
    from studio.pipeline import news_frame as NF

    base = ImageEnhance.Brightness(_fit_full(Image.open(bg_path))).enhance(0.94).convert("RGBA")
    x0, y0, x1, y1 = box
    pw, ph = x1 - x0, y1 - y0

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle((x0 - 22, y0 - 22, x1 + 22, y1 + 22), 30, fill=(242, 184, 75, 90))
    base = Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(30)))

    panel = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    dp = ImageDraw.Draw(panel)
    dp.rounded_rectangle((0, 0, pw - 1, ph - 1), 16, fill=(4, 8, 16, 255))
    g = Image.open(graph_path).convert("RGB").resize((pw - 24, ph - 24), Image.LANCZOS)
    panel.paste(g, (12, 12))
    scan = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    ds = ImageDraw.Draw(scan)
    for y in range(0, ph, 3):
        ds.line((0, y, pw, y), fill=(255, 255, 255, 9))
    dp.rounded_rectangle((0, 0, pw - 1, ph - 1), 16, outline=(242, 184, 75, 210), width=3)
    panel = Image.alpha_composite(panel, scan)
    base.alpha_composite(panel, (x0, y0))

    d = ImageDraw.Draw(base, "RGBA")
    from studio.pipeline import cards as C
    d.ellipse((x1 - 132, y0 + 26, x1 - 110, y0 + 48), fill=(226, 43, 43, 255))
    d.text((x1 - 100, y0 + 37), "LIVE", font=C._font(C.FONT_BOLD, 28), fill=(255, 255, 255, 255), anchor="lm")

    ui = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ui.alpha_composite(NF.issue_badge(NEWS["tag"], NEWS["headline"]))
    if line:
        ui.alpha_composite(ticker(line, ["원·엔", "19년 만"]))
    info = _save_pair(base, ui, out_dir, sid)
    return {"id": sid, "scene": 2, "screen_box": list(box), **info}


def l5_ui(card: dict):
    """L5 빅넘버 화면(ui) — 숫자 300px + 단위 '원' 140px. 좌표는 `stats_longform.layouts.COORDS['L5']`."""
    from PIL import Image, ImageDraw
    from studio.pipeline import cards as C
    from stats_longform import layouts as L
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = L.COORDS["L5"]["chip"]
    im.alpha_composite(C.pill(card.get("label", ""), "gold", (x1 - x0, y1 - y0), 38), (x0, y0))
    val = str(card["value"]).replace("원", "")
    nf = C._font(C.FONT_BOLD, 300)
    uf = C._font(C.FONT_BOLD, 140)
    wn = d.textlength(val, font=nf)
    wu = d.textlength("원", font=uf)
    bx = (W - (wn + 26 + wu)) / 2
    ty = 296
    d.text((bx, ty), val, font=nf, fill=C._rgba(C.GOLD), stroke_width=8, stroke_fill=C._rgba(C.NAVY))
    d.text((bx + wn + 26 + wu / 2, ty + 232), "원", font=uf, fill=C._rgba(C.GOLD), anchor="ms",
           stroke_width=5, stroke_fill=C._rgba(C.NAVY))
    x0, y0, x1, y1 = L.COORDS["L5"]["caption"]
    t, pt = C.fit_text(d, card["caption"], x1 - x0 + 400, 52, 40)
    d.text((W / 2, (y0 + y1) / 2), t, font=C._font(C.FONT_BOLD, pt), fill=C._rgba(C.TEXT),
           anchor="mm", stroke_width=3, stroke_fill=(0, 0, 0, 255))
    bars = card.get("bars") or []
    if bars:
        x0, y0, x1, y1 = L.COORDS["L5"]["spark"]
        im.alpha_composite(C.spark_bars([b["value"] for b in bars], [b["label"] for b in bars],
                                        (x1 - x0, y1 - y0), [b.get("text") for b in bars]), (x0, y0))
    x0, y0, x1, y1 = L.COORDS["L5"]["src"]
    src = " · ".join(x for x in (card.get("src"), card.get("date")) if x)
    d.text((x0, (y0 + y1) // 2), src, font=C._font(C.FONT_REG, 28), fill=C._rgba(C.DIM), anchor="lm")
    return im


def scene_card(layout: str, bg_path: Path, out_dir: Path, sid: str, line: str) -> dict:
    """L1·L5 카드 화면 — 배경(plate) + 카드·티커(ui). 자막은 굽지 않는다(ASS 로 따로 태운다)."""
    from PIL import Image, ImageDraw, ImageEnhance
    from studio.pipeline import news_frame as NF
    from studio.pipeline import cards as C

    base = _fit_full(Image.open(bg_path))
    if layout == "L5":                            # 다른 카메라 컷처럼: 가운데를 당겨 크롭
        cw, chh = int(W * 0.80), int(H * 0.80)
        top = int((H - chh) * 0.55)
        base = base.crop(((W - cw) // 2, top, (W + cw) // 2, top + chh)).resize((W, H), Image.LANCZOS)
    base = ImageEnhance.Brightness(base).enhance(0.72)
    ramp = Image.linear_gradient("L").resize((W, round(H * 0.42))).point(lambda v: int(v * 0.55))
    base.paste(Image.new("RGB", ramp.size, (0, 0, 0)), (0, H - ramp.height), ramp)
    base = base.convert("RGBA")

    card = dict(L1_CARD if layout == "L1" else L5_CARD)
    chips = ["원·엔", "19년 만"] if layout == "L1" else ["816원", "19년 만"]
    kept, dropped = C.split_chips(card.get("chips") or [], chips)
    card["chips"] = kept
    ui = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ui.alpha_composite(NF.compose_frame("L1", card, {"news": NEWS, "subtitle": ""}) if layout == "L1" else l5_ui(card))
    ui.alpha_composite(NF.issue_badge(NEWS["tag"], NEWS["headline"]))
    if line:
        ui.alpha_composite(ticker(line, chips))
    info = _save_pair(base, ui, out_dir, sid)
    return {"id": sid, "layout": layout, "dropped_chips": dropped, **info}


# ---------------------------------------------------------------- ⑤ 배경 (ComfyUI · 선택)
BG_LED_PROMPT = (
    "photorealistic wide interior photograph of a dark navy television news studio at night, a single very large "
    "flat LED video wall fills the centre of the back wall, the screen surface is completely dark charcoal with a "
    "faint blue sheen and is empty, a thin brushed-gold frame runs around the wall, a low dark anchor desk sits at "
    "the bottom edge, soft cool key light from the left, warm gold rim light, shallow depth of field, 35mm lens, "
    "deep navy and bronze-gold palette, calm empty middle of the frame, no people, no text, no letters, no numbers, "
    "no logos, no watermark")
BG_LED_NEG = ("people, person, anchor, presenter, hands, faces, text, letters, numbers, korean text, english text, "
              "signage, on-screen graphics, charts, graphs, watermark, logo, caption, bright white wall, "
              "cluttered, oversaturated, cartoon, illustration, 3d render, blurry, low quality")


def ensure_bg_led(force: bool = False) -> dict:
    """대형 LED 스크린 스튜디오 배경 1장. 이미 있으면 재사용. 실패해도 A안으로 계속 갈 수 있게 예외를 올리지 않는다."""
    from PIL import Image
    dst = WORK / "assets" / "studio_led_331.png"
    if dst.exists() and not force:
        return {"status": "exists", "file": str(dst), "size": list(Image.open(dst).size)}
    try:
        from ai_gateway import registry
        from ai_gateway.router import route_and_run
        from tools.studio_bg_328 import comfy_free, ensure_comfy, cover_fit, _is_oom
        models = {m["id"]: m for m in registry.detect_installed()}
        if not models.get("z_image_turbo", {}).get("installed"):
            return {"status": "skipped", "reason": "z_image_turbo 미설치"}
        if not ensure_comfy():
            return {"status": "skipped", "reason": "ComfyUI 무응답"}
        raw = WORK / "assets" / "_led_raw.png"
        res, w, h = None, 1344, 768
        for attempt in range(2):
            res = route_and_run("image_product", {"model": "z_image_turbo", "prompt": BG_LED_PROMPT,
                                                  "negative": BG_LED_NEG, "seed": 3311, "width": w, "height": h,
                                                  "out_path": str(raw)}, models=list(models.values()))
            if res.get("ok"):
                break
            if attempt == 0 and _is_oom(str((res.get("attempts") or [{}])[-1].get("error", ""))):
                comfy_free()
                raw, w, h = WORK / "assets" / "_led_raw2.png", 1216, 704
                continue
            break
        if not res or not res.get("ok"):
            return {"status": "failed", "error": str((res or {}).get("attempts"))[:200]}
        dst.parent.mkdir(parents=True, exist_ok=True)
        cover_fit(Image.open(raw)).save(dst)
        r = res.get("result") or {}
        try:
            comfy_free()
        except Exception:
            pass
        return {"status": "ok", "file": str(dst), "elapsed_sec": r.get("elapsed_sec"),
                "peak_vram_mb": r.get("peak_vram_mb"), "gen_size": [w, h]}
    except Exception as e:  # noqa: BLE001
        return {"status": "failed", "error": f"{type(e).__name__}: {str(e)[:200]}"}


def find_bg_a(explicit: str | None) -> Path | None:
    cands = [explicit] if explicit else []
    cands += [str(WORK / "assets" / "studio_a_328.png"),
              str(ROOT / "rendered" / "studio_328" / "studio328_a_z_image_turbo_3281_1920x1080.png"),
              str(DRIVE_DIR.parent / "studio_328" / "studio328_a_z_image_turbo_3281_1920x1080.png")]
    for c in cands:
        if c and Path(c).is_file():
            return Path(c)
    return None


# ---------------------------------------------------------------- ⑥ 음성
def synth_voice(fake: bool = False) -> dict:
    """anchor_v2_seed202_pause 로 8문장 합성 → 48k mono 이어붙이기 + 마스터링. 문장 타이밍 반환."""
    vd = WORK / "voice"
    vd.mkdir(parents=True, exist_ok=True)
    items = [{"text": spoken(s["text"]), "out": str(vd / f"{s['id']}.wav")} for s in SCRIPT]
    engine, meta = "fake", {}
    if fake:
        for it in items:
            _silent_wav(Path(it["out"]), max(1.6, len(re.sub(r"[^가-힣]", "", it["text"])) / 6.0))
        engine = "fake_silence"
    else:
        from studio.tools import anchor_voice as av
        if not av.available():
            raise RuntimeError("anchor_v2 사용 불가(잠금 sha·tts_venv·모델 중 하나 없음) — 폴백하지 않는다")
        r = av.batch(items, engine="qwen", fallback=None, log=log)
        if r.get("engine") != "qwen3_tts_clone":
            raise RuntimeError(f"anchor_v2 합성 실패: {str(r.get('error'))[:200]} — 폴백 금지")
        engine = "qwen3_tts_clone"
        meta = {"worker": {k: (r.get("worker") or {}).get(k) for k in ("sec", "items", "ok")}}

    rate = 48000
    sil = lambda sec: b"\x00\x00" * int(rate * sec)          # noqa: E731
    frames, cues, t = [sil(LEAD_S)], [], LEAD_S
    for i, s in enumerate(SCRIPT):
        src = vd / f"{s['id']}.wav"
        pcm = vd / f"{s['id']}_48k.wav"
        af = "anull" if fake else (
            "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.03,"
            "areverse,silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.05,areverse")
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", f"voice/{src.name}",
             "-af", af, "-ar", str(rate), "-ac", "1", "-sample_fmt", "s16", f"voice/{pcm.name}"], cwd=WORK)
        with wave.open(str(pcm)) as w:
            data = w.readframes(w.getnframes())
        dur = len(data) / 2 / rate
        cues.append({"id": s["id"], "scene": s["scene"], "text": s["text"], "start": round(t, 3),
                     "end": round(t + dur, 3), "dur": round(dur, 3)})
        nxt = SCRIPT[i + 1]["scene"] if i + 1 < len(SCRIPT) else None
        gap = SCENE_GAP_S if (nxt is not None and nxt != s["scene"]) else GAP_S
        frames += [data, sil(gap)]
        t += dur + gap
    frames.append(sil(TAIL_S))
    total = t + TAIL_S
    for i, c in enumerate(cues):                      # 컷 길이 = 다음 문장 시작까지(마지막은 꼬리 포함)
        c["hold"] = round((cues[i + 1]["start"] - c["start"]) if i + 1 < len(cues) else (TAIL_S + c["dur"]), 3)
    raw = WORK / "narration_raw.wav"
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(frames))
    from ai_gateway.audio_mastering import master_econ_anchor_voice
    m = master_econ_anchor_voice(raw, WORK / "narration.wav")
    return {"engine": engine, "voice": "anchor_v2_seed202_pause", "samples_meta": meta,
            "duration": round(total, 3), "cues": cues, "lufs": m.get("lufs"), "true_peak": m.get("true_peak")}


def _silent_wav(path: Path, sec: float) -> None:
    rate = 48000
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * sec))


# ---------------------------------------------------------------- ⑦ 자막 (16자·티커 위)
def build_ass(cues: list[dict], path: Path) -> dict:
    def ts(x: float) -> str:
        cs = int(round(x * 100))
        return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"

    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n"
            "ScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,"
            "Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,"
            "MarginV,Encoding\n"
            "Style: Default,Malgun Gothic,54,&H00FFFFFF,&H000000FF,&H00120A06,&H8C000000,-1,0,0,0,100,100,0,0,1,4,2,"
            "2,80,80,124,1\n\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    from stats_longform.longform_render import cue_lines
    ev, max_len, n = [], 0, 0
    for c in cues:
        lines = cue_lines(c["text"])
        tot = sum(len(x) for x in lines) or 1
        t = c["start"]
        span = c["dur"] + GAP_S * 0.6
        for ln in lines:
            d = span * len(ln) / tot
            ev.append(f"Dialogue: 0,{ts(t)},{ts(t + d)},Default,,0,0,0,,{ln}")
            max_len = max(max_len, len(ln))
            n += 1
            t += d
    path.write_text(head + "\n".join(ev) + "\n", encoding="utf-8")
    return {"lines": n, "max_line_chars": max_len}


# ---------------------------------------------------------------- ⑧ 프레임·클립·조립
def build_frames(bg_a: Path, bg_led: Path, box=SCREEN_BOX) -> dict:
    font_guard()
    fd = WORK / "frames"
    fd.mkdir(parents=True, exist_ok=True)
    graph = fd / "led_graph.png"
    gmeta = render_graph(graph)
    out = []
    for s in SCRIPT:
        if s["scene"] == 2:
            info = scene_led(bg_led, graph, fd, s["id"], box=box, line=s["line"])
        else:
            info = scene_card("L1" if s["scene"] == 1 else "L5", bg_a, fd, s["id"], s["line"])
        out.append(info)
    return {"graph": gmeta, "frames": out}


def render_clips(cues: list[dict]) -> dict:
    """plate(세트)만 켄번즈로 움직이고 ui(카드·티커)는 고정으로 얹는다 — 티커가 확대에 잘리지 않게."""
    cd = WORK / "clips"
    cd.mkdir(parents=True, exist_ok=True)
    parts = []
    for i, c in enumerate(cues):
        dur = c.get("hold") or (c["dur"] + GAP_S)
        n = max(2, int(round(dur * FPS)))
        src_p, src_u = f"../frames/plate_{c['id']}.png", f"../frames/ui_{c['id']}.png"
        dst = f"c_{c['id']}.mp4"
        z = f"1.0+0.04*on/{n}"
        dx = "50" if i % 2 == 0 else "-50"
        fc = (f"[0:v]scale=3840:2160:flags=lanczos,zoompan=z='{z}':x='iw/2-(iw/zoom/2)+({dx})*on/{n}'"
              f":y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={FPS}[bg];"
              f"[1:v]format=rgba[ui];[bg][ui]overlay=0:0:format=auto,format=yuv420p[v]")
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-loop", "1", "-i", src_p,
             "-loop", "1", "-i", src_u, "-filter_complex", fc, "-map", "[v]", "-t", f"{dur:.3f}",
             "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", dst],
            cwd=cd)
        parts.append(dst)
    (cd / "list.txt").write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "list.txt",
         "-c", "copy", "video.mp4"], cwd=cd)
    return {"clips": len(parts), "video": str(cd / "video.mp4")}


def assemble(cues: list[dict], total: float) -> dict:
    ass = WORK / "subs.ass"
    sinfo = build_ass(cues, ass)
    fonts = WORK / "fonts"
    if fonts.exists():
        shutil.rmtree(fonts)
    fonts.mkdir(parents=True)
    from studio.pipeline import cards as C
    shutil.copy2(C.FONT_BOLD, fonts / "malgunbd.ttf")
    (fonts / "malgun.ttf").write_bytes(Path(C.FONT_BOLD).read_bytes())
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", "clips/video.mp4",
         "-vf", "subtitles=subs.ass:fontsdir=fonts,format=yuv420p", "-t", f"{total:.3f}", "-r", str(FPS),
         "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-an", "video_sub.mp4"])
    out = WORK / f"{STEM}.mp4"
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", "video_sub.mp4", "-i", "narration.wav",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart",
         out.name])
    return {"subs": sinfo, "video": str(out), "probe": probe(out)}


def pick_frames(cues: list[dict]) -> list[str]:
    """대표 프레임 3장(장면별 첫 문장)."""
    ids = []
    seen = set()
    for c in cues:
        if c["scene"] not in seen:
            seen.add(c["scene"])
            ids.append(c["id"])
    return ids


# ---------------------------------------------------------------- ⑨ 드라이브·보고서
def upload(files: list[Path]) -> dict:
    try:
        if not DRIVE_DIR.parent.parent.exists():
            return {"status": "skipped", "reason": "G: 드라이브 없음"}
        DRIVE_DIR.mkdir(parents=True, exist_ok=True)
        res = []
        for f in files:
            dst = DRIVE_DIR / f.name
            shutil.copy2(f, dst)
            if dst.stat().st_size != f.stat().st_size:
                return {"status": "failed", "reason": f"바이트 불일치 {f.name}"}
            res.append({"name": dst.name, "bytes": dst.stat().st_size})
        return {"status": "copied", "dir": str(DRIVE_DIR), "files": res}
    except Exception as e:  # noqa: BLE001
        return {"status": "failed", "reason": f"{type(e).__name__}: {str(e)[:150]}"}


def write_report(man: dict) -> Path:
    p = ROOT / "docs" / "reports" / "331_broadcast_system_demo_report.md"
    pr = (man.get("render") or {}).get("probe") or {}
    v = man.get("voice") or {}
    L = ["# #331 방송국 연출 시스템 1단계 — 대형 LED 그래프 + 45초 시범편", "",
         f"- 만든 때: {man['created_at']} · 도구 `tools/broadcast_331_demo.py` · 스키마 `{SCHEMA}`",
         f"- 산출물: `rendered/broadcast_331/{STEM}.mp4` ({pr.get('bytes', 0):,}B · {pr.get('duration')}초 · "
         f"{pr.get('width')}x{pr.get('height')} · {pr.get('fps')}fps · 오디오 {pr.get('acodec')} {pr.get('sample_rate')}Hz)",
         "- 업로드: **하지 않음**(시범편). 정식 파이프라인·`LAYOUTS_ON` 기본값·`longform_render` 수정 없음.", "",
         "## 1. 화면 구성(방송국 3화면)", "",
         "| 컷 | 화면 | 쓰는 문장 |", "|---|---|---|",
         "| ① | A안 야경 뉴스룸 데스크 + L1 헤드라인 카드 | s1·s2 (오프닝 훅) |",
         "| ② | 대형 LED 스크린 + 실제 원·엔 그래프 | s3·s4·s5 (배경·핵심 숫자 3개) |",
         "| ③ | L5 빅넘버 816원 + 비교 막대 + 하단 티커 | s6·s7·s8 (내 지갑 영향) |", "",
         "## 2. 숫자 (전부 실제 값)", ""]
    g = man.get("frames", {}).get("graph", {})
    for pt in g.get("points", []):
        L.append(f"- {pt['date']}: **{pt['value']}원** (100엔당)")
    d = g.get("derived", {})
    L += [f"- 파생: 10만 엔 = {d.get('10man_yen_krw', 0):,}원 · 12/11→12/14 {d.get('delta_krw')}원 "
          f"({d.get('delta_pct')}%)",
          "- 출처: `stats_longform/episodes_auto_jp_rates.py` FACTS(한국은행·이데일리 2026-12-14). "
          "**그래프에 찍히는 점은 실제 값 3개뿐**이고 없는 날짜 값을 만들지 않았다.", "",
          "## 3. 대본(8문장 · 방송국 브리핑 4단)", "",
          "| # | 문장 | 읽기(발음 게이트) |", "|---|---|---|"]
    for s, c in zip(SCRIPT, man.get("voice", {}).get("cues", [])):
        L.append(f"| {s['id']} | {s['text']} | {spoken(s['text'])} |")
    L += ["", f"- 성우: `{v.get('voice')}` ({v.get('engine')}) · LUFS {v.get('lufs')} · true peak {v.get('true_peak')}",
          f"- 총 길이 {v.get('duration')}초 · 자막 {man.get('render', {}).get('subs', {}).get('lines')}줄 "
          f"(최대 {man.get('render', {}).get('subs', {}).get('max_line_chars')}자)", "",
          "## 4. 배경 생성", "",
          f"- LED 스튜디오: {json.dumps(man.get('bg_led', {}), ensure_ascii=False)}",
          f"- A안: {man.get('bg_a')}", "",
          "## 5. 다음 단계(정식 편성 시)", "",
          "- 배경 LED 벽 위치는 `SCREEN_BOX` 상수 하나로 잠겨 있다(합성 흔들림 없음).",
          "- 정식편은 이 도구를 `stats_longform`의 챕터 렌더에 2번째 화면 유형으로 붙이면 된다(현재는 격리).",
          ""]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(L), encoding="utf-8")
    return p


# ---------------------------------------------------------------- 셀프테스트
def selftest() -> bool:
    res = {}
    res["스크립트 8문장·3장면"] = len(SCRIPT) == 8 and {s["scene"] for s in SCRIPT} == {1, 2, 3}
    res["문장 길이 45자 이하"] = all(len(s["text"]) <= 45 for s in SCRIPT)
    res["티커 30자 이하"] = all(len(s["line"]) <= 30 for s in SCRIPT)
    sp = [spoken(s["text"]) for s in SCRIPT]
    res["읽기에 숫자 없음"] = all(not re.search(r"[0-9]", x) for x in sp)
    res["100엔 함정 처리"] = "백 엔" in sp[0] and "816" not in sp[0]
    res["점 3개·실제값"] = [v for _, v in RATES] == [816.28, 822.26, 816.28]
    res["파생 10만엔"] = round(816.28 * 1000) == 816_280
    res["파생 6원"] = round(822.26 - 816.28, 2) == 5.98
    from stats_longform.longform_render import cue_lines
    res["자막 16자"] = all(len(x) <= 16 for s in SCRIPT for x in cue_lines(s["text"]))
    res["빅넘버 8자"] = len(L5_CARD["value"]) <= 8
    tmp = WORK / "_selftest"
    tmp.mkdir(parents=True, exist_ok=True)
    font_guard()
    g = render_graph(tmp / "g.png")
    res["그래프 1200x600"] = g["size"] == [1200, 600]
    from PIL import Image
    res["그래프 픽셀"] = Image.open(tmp / "g.png").size == (1200, 600)
    res["화면박스 16:9 근사"] = 0.55 < (SCREEN_BOX[3] - SCREEN_BOX[1]) / (SCREEN_BOX[2] - SCREEN_BOX[0]) < 0.58
    shutil.rmtree(tmp, ignore_errors=True)
    for k, ok in res.items():
        print(("OK   " if ok else "FAIL ") + k)
    print("SELFTEST 통과" if all(res.values()) else "SELFTEST 실패")
    return all(res.values())


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--graph", action="store_true")
    ap.add_argument("--frames", action="store_true")
    ap.add_argument("--tts", action="store_true")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--upload", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--fake-tts", action="store_true", help="로컬 점검: 무음 음성으로 전체 경로만 확인")
    ap.add_argument("--bg-a", default=None)
    ap.add_argument("--bg-led", default=None)
    ap.add_argument("--force-bg", action="store_true")
    ap.add_argument("--screen-box", default=None, help="x0,y0,x1,y1")
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    if not (a.all or a.graph or a.frames or a.tts or a.render):
        ap.print_usage()
        return 2
    t0 = time.time()
    WORK.mkdir(parents=True, exist_ok=True)
    font_guard()
    box = tuple(int(x) for x in a.screen_box.split(",")) if a.screen_box else SCREEN_BOX
    man: dict = {"schema": SCHEMA, "created_at": datetime.now().isoformat(timespec="seconds"),
                 "python": sys.version.split()[0], "screen_box": list(box)}

    bg_a = find_bg_a(a.bg_a)
    if a.graph:
        font_guard()
        (WORK / "frames").mkdir(parents=True, exist_ok=True)
        man["graph"] = render_graph(WORK / "frames" / "led_graph.png")
        print(json.dumps(man["graph"], ensure_ascii=False, indent=2))
        return 0

    if a.all or a.frames or a.render:
        if bg_a is None:
            print("[ALERT:blocked] A안 배경을 찾지 못했습니다 (#328 PNG). --bg-a 로 지정하거나 "
                  "G:\\내 드라이브\\shorts-queue\\studio_328\\ 에서 복사하세요.")
            return 2
        man["bg_a"] = str(bg_a)
        (WORK / "assets").mkdir(parents=True, exist_ok=True)
        dst_a = WORK / "assets" / "studio_a_328.png"
        if bg_a.resolve() != dst_a.resolve():
            shutil.copy2(bg_a, dst_a)

    if a.all or a.frames:
        man["bg_led"] = ({"status": "given", "file": str(a.bg_led)} if a.bg_led else
                         ensure_bg_led(force=a.force_bg))
        log(f"LED 배경: {man['bg_led'].get('status')}")
        bg_led = Path(a.bg_led) if a.bg_led else Path(man["bg_led"].get("file") or bg_a)
        if not bg_led.is_file():
            bg_led = bg_a
        man["bg_led"]["used"] = str(bg_led)
        man["frames"] = build_frames(bg_a, bg_led, box=box)
        for f in man["frames"]["frames"]:
            log(f"  frame {f['id']} → {f['file']}")

    cues = None
    if a.all or a.tts or a.render:
        vpath = WORK / "voice_timing.json"
        if a.tts or a.all:
            man["voice"] = synth_voice(fake=a.fake_tts)
            vpath.write_text(json.dumps(man["voice"], ensure_ascii=False, indent=2), encoding="utf-8")
            log(f"음성: {man['voice']['engine']} · {man['voice']['duration']}초 · LUFS {man['voice']['lufs']}")
        elif vpath.exists():
            man["voice"] = json.loads(vpath.read_text(encoding="utf-8"))
        if "voice" not in man:
            print("[ALERT:blocked] 음성 타이밍이 없습니다. --tts 를 먼저 실행하세요.")
            return 2
        cues = man["voice"]["cues"]

    if a.all or a.render:
        man["clips"] = render_clips(cues)
        man["render"] = assemble(cues, man["voice"]["duration"])
        pr = man["render"]["probe"]
        log(f"영상: {pr['duration']}초 {pr['width']}x{pr['height']} {pr['bytes']:,}B audio={pr['acodec']}")
        # 대표 프레임 3장 복사
        fd = WORK / "frames"
        for i, sid in enumerate(pick_frames(cues), 1):
            shutil.copy2(fd / f"frame_{sid}.png", WORK / f"{STEM}_frame{i}_{sid}.png")
        bad = []
        if not pr["acodec"]:
            bad.append("오디오 없음")
        if not (30 <= pr["duration"] <= 60):
            bad.append(f"길이 {pr['duration']}초 (30~60초 목표)")
        if (pr["width"], pr["height"]) != (W, H):
            bad.append("1920x1080 아님")
        man["checks"] = {"pass": not bad, "reasons": bad}
        log(f"검사: {'통과' if not bad else bad}")

    files = []
    if a.all or a.render:
        files = [WORK / f"{STEM}.mp4"] + sorted(WORK.glob(f"{STEM}_frame*.png"))
    if a.upload and files:
        man["upload"] = upload([f for f in files if f.is_file()])
        log(f"드라이브: {man['upload'].get('status')}")
    if a.report and "render" in man:
        p = write_report(man)
        log(f"보고서: {p}")
        man["report"] = str(p)
    (WORK / "manifest_331.json").write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"끝 · {time.time() - t0:.1f}초")
    if "checks" in man and not man["checks"]["pass"]:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
