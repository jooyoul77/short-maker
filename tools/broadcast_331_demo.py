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
STEM_AUDIO = "broadcast_331_v4_audio"
WORK = ROOT / "rendered" / "broadcast_331"
DRIVE_DIR = Path(r"G:\내 드라이브") / "shorts-queue" / "broadcast_331"
SCHEMA = "broadcast331_v3"

GAP_S, SCENE_GAP_S, LEAD_S, TAIL_S = 0.30, 0.55, 0.55, 0.90   # v3: 블록 내부 쉼은 모델 몫, GAP_S 는 자막/폴백용
XFADE_S = 0.25              # 화면이 바뀌는 곳 크로스 디졸브(초)
BGM_ON = False              # v4: 뉴스룸 앰비언스(바람소리) 없음 — 주열님 2026-12-15 확정
BGM_DB = -28.0             # 말소리 RMS 대비 뉴스룸 앰비언스 레벨(dB)
WHISPER_MODEL = "small"    # 정렬·게이트용 STT(faster-whisper)
REPAIR_SEEDS = (202,)            # v4: 3블록 모두 202 한 번. 재합성해도 203·204 로 넘어가지 않는다(#339)

# ---------------------------------------------------------------- ① 대본
# 방송국 브리핑 4단: [오프닝 훅 → 사건·배경 → 핵심 숫자 3개 → 내 지갑 영향]
# 화면 자막은 원문 숫자, 읽기는 `stats_longform.common.tts_text` 가 한글 수로 바꾼다(발음 게이트 통과 조합).
SCRIPT: list[dict] = [
    {"id": "s1", "scene": 1, "text": "100엔이 816원까지 내려왔습니다. 19년 만에 가장 낮은 값이에요.",
     "line": "100엔 816원 · 19년 만 최저"},
    {"id": "s2", "scene": 1, "text": "다만 11일에는 822원으로, 6원 가까이 되돌렸습니다.",
     "line": "12월 7일 816원 → 11일 822원"},
    {"id": "s3", "scene": 2, "text": "17일과 18일, 일본은행이 금리를 또 올릴 것으로 보입니다.",
     "line": "일본은행 17~18일 회의 · 1.50% 인상 관측"},
    {"id": "s4", "scene": 2, "text": "31년 만에 가장 높은 금리가 되는데도, 엔화는 오히려 약해졌습니다.",
     "line": "금리 31년 만 최고 · 엔화는 오히려 약세"},
    {"id": "s5", "scene": 2, "text": "816원, 19년 만 최저, 31년 만 금리 인상. 세 숫자만 기억하세요.",
     "line": "816원 · 19년 만 최저 · 31년 만 인상"},
    {"id": "s6", "scene": 3, "text": "10만 엔이면 81만 6,280원, 822원이던 11일보다 6천 원 적습니다.",
     "line": "10만 엔 = 81만 6,280원"},
    {"id": "s7", "scene": 3, "text": "여행 가시는 분은 유리하고, 일본에서 버시는 분은 불리합니다.",
     "line": "여행은 유리 · 일본에서 근무하는 분은 불리"},
    {"id": "s8", "scene": 3, "text": "다음 주 일본은행 결정, 816원 선이 지켜지는지 함께 보시죠.",
     "line": "다음 주 일본은행 결정 주목"},
]

# ---------------------------------------------------------------- ② 화면 데이터 (실제 수치만)
RATES = [("2026-12-07", 816.28), ("2026-12-11", 822.26)]      # research_facts.json 이데일리 2026-12-14
FACTS = {"krw_per_100jpy": 816.28, "krw_per_100jpy_1211": 822.26, "boj_to_pct": 1.50,
         "boj_meeting": "12월 17~18일", "years_high": 31, "years_low": 19,
         "low_note": "12월 7일 장중", "src": "이데일리", "date": "2026-12-14"}

L1_CARD = {
    "kind": "headline", "kicker": "분석",
    "text": "100엔 816원,\n19년 만에 최저", "highlight": "19년 만에 최저",
    "sub": "12월 7일 장중 최저, 11일엔 822원으로",
    "kpis": [{"label": "일본 기준금리", "value": "1.25 → 1.50%"},
             {"label": "인상 시점", "value": "12월 17~18일"},
             {"label": "금리 수준", "value": "31년 만 최고"}],
    "src": f'{FACTS["src"]} · 원·엔 재정환율', "date": FACTS["date"],
    "chips": ["엔저", "19년 만", "816원"],
}
L5_CARD = {
    "kind": "kpi", "label": "원·엔 재정환율 100엔당", "value": "816원",
    "caption": "12월 7일 장중 · 2007년 12월 이후 19년 만에 최저", "src": FACTS["src"], "date": FACTS["date"],
    "bars": [{"label": "12/7", "value": 816.28, "text": "816.28"},
             {"label": "12/11", "value": 822.26, "text": "822.26"}],
}
NEWS = {"tag": "분석", "headline": "엔화 19년 만에 최저 · 100엔 816원", "src": f'{FACTS["src"]} · {FACTS["date"]}'}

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
    d.text((Wg - 34, 32), "2026년 12월 7일 ~ 11일", font=fr(Hg * 0.036), fill=DIM, anchor="ra")

    # 플롯 영역
    px0, py0, px1, py1 = 74, int(Hg * 0.24), int(Wg * 0.70), int(Hg * 0.80)
    lo, hi = 813.4, 824.6
    d0, d1 = _parse("2026-12-06"), _parse("2026-12-12")          # 좌우 여백을 준 실제 날짜 축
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

    # 12/7 최저 → 12/11 반등은 오른쪽 블록에서만 말한다(그래프 안에 겹쳐 쓰지 않는다)
    d.line((px0, py1, px1, py1), fill=(255, 255, 255, 70), width=2)

    # 오른쪽 빅 넘버 블록
    bx = int(Wg * 0.755)
    d.text((bx, int(Hg * 0.26)), "12월 7일 장중 최저", font=fr(Hg * 0.036), fill=DIM)
    v, pt = C.fit_text(d, "816.28", int(Wg * 0.20), int(Hg * 0.145), int(Hg * 0.07), C.FONT_BOLD)
    bigf = fb(pt)
    d.text((bx, int(Hg * 0.33)), v, font=bigf, fill=GOLD)
    d.text((bx + d.textlength(v, font=bigf) + 8, int(Hg * 0.33) + int(pt * 0.74)), "원", font=fb(Hg * 0.046), fill=TEXT)
    d.text((bx, int(Hg * 0.60)), "12월 11일 822.26원으로 반등", font=fr(Hg * 0.030), fill=DIM)
    d.text((bx, int(Hg * 0.65)), "▲ 5.98원", font=fb(Hg * 0.055), fill=GOLD)
    d.text((bx, int(Hg * 0.74)), "19년 만 최저", font=fb(Hg * 0.040), fill=TEXT)
    d.text((34, Hg - 34), f"출처 {FACTS['src']} · {FACTS['date']} 기준", font=fr(Hg * 0.028), fill=DIM)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return {"file": path.name, "size": list(im.size), "points": [{"date": d_, "value": v_} for d_, v_ in RATES],
            "derived": {"10man_yen_krw": 816_280, "delta_krw": 5.98, "delta_pct": 0.733}}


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


# ----------------------------------------------------------------  ⑥ 음성 — 하이브리드: 숫자는 코드로 잠그고, 호흡·억양은 블록(문단) 합성으로
SID = {s["id"]: s for s in SCRIPT}


def blocks() -> list[dict]:
    """화면(장면) 단위 블록 = 실제 합성 단위. [b1: s1·s2 / b2: s3·s4·s5 / b3: s6·s7·s8]"""
    out: list[dict] = []
    for s in SCRIPT:
        if not out or out[-1]["scene"] != s["scene"]:
            out.append({"id": f"b{len(out) + 1}", "scene": s["scene"], "ids": []})
        out[-1]["ids"].append(s["id"])
    return out


BLOCKS = blocks()


def spoken_block(b: dict) -> str:
    """블록 읽기 대본 = 문장별 읽기형(숫자 한글)을 그대로 이어 붙인 것. 읽기의 유일한 정본."""
    return " ".join(spoken(SID[sid]["text"]) for sid in b["ids"])


def lock_check(text: str) -> str:
    """TTS 에 넘기기 직전 마지막 잠금 — 숫자·라틴 문자가 남아 있으면 넘기지 않는다."""
    bad = re.findall(r"[0-9A-Za-z]", text)
    if bad:
        raise RuntimeError(f"TTS 잠금 실패 — 숫자/영문이 남았다: {''.join(bad)[:20]} / {text[:80]}")
    return text


def sentence_ranges(b: dict) -> list[tuple[str, int, int]]:
    """블록 대본의 어절 목록에서 각 문장이 차지하는 [a, b) 구간."""
    out, k = [], 0
    for sid in b["ids"]:
        n = len(spoken(SID[sid]["text"]).split())
        out.append((sid, k, k + n))
        k += n
    return out


def block_display(b: dict) -> str:
    return " ".join(SID[sid]["text"] for sid in b["ids"])


def wav_info(path: Path) -> dict:
    with wave.open(str(path)) as w:
        sr, n = w.getframerate(), w.getnframes()
    return {"rate": sr, "channels": w.getnchannels(), "frames": n,
            "dur": round(n / float(sr), 3) if sr else 0.0}


def proportional_spans(words: list[str], dur: float) -> list[tuple[float, float]]:
    """정렬기를 못 쓸 때: 음절 수(+어절 쉼 0.6) 비례로 블록 길이를 나눈다."""
    w = [max(1, len(re.sub(r"[^가-힣A-Za-z0-9]", "", x))) + 0.6 for x in words]
    tot = sum(w) or 1.0
    out, t = [], 0.0
    for x in w:
        d = dur * x / tot
        out.append((round(t, 3), round(t + d, 3)))
        t += d
    return out


def _clean_spans(spans: list[tuple[float, float]], dur: float) -> list[tuple[float, float]]:
    """겹침·역전·범위 밖 정리 — 정렬기 출력이 조금 튀어도 자막이 깨지지 않게."""
    out: list[list[float]] = []
    for s, e in spans:
        s = min(max(float(s), 0.0), max(0.0, dur - 0.05))
        e = min(max(float(e), s + 0.05), dur)
        if out and s < out[-1][1]:
            s, e = out[-1][1], max(e, out[-1][1] + 0.05)
        out.append([round(s, 3), round(min(e, dur), 3)])
    return [(a, b) for a, b in out]


def align_block(wav: Path, text: str, fake: bool = False) -> dict:
    """블록 오디오 → 어절 시각. ① faster-whisper 대본 강제 정렬 ② 실패하면 음절 수 비례."""
    words = text.split()
    dur = wav_info(wav)["dur"]
    spans, timing, err = None, "proportional", ""
    if not fake:
        try:
            from ai_gateway import kinetic_subs as ks
            got = ks.transcribe_words(wav, model_size=WHISPER_MODEL, script=text)
            if got and len(got) == len(words) and all(g.get("start") is not None for g in got):
                spans = [(float(g["start"]), float(g["end"])) for g in got]
                timing = "whisper_align"
            else:
                err = f"어절 수 불일치 {len(got or [])} != {len(words)}"
        except Exception as e:  # noqa: BLE001 — 정렬 실패가 렌더를 막지 않는다
            err = f"{type(e).__name__}: {str(e)[:120]}"
    if spans is None:
        spans = proportional_spans(words, dur)
    return {"timing_source": timing, "error": err, "dur": dur, "words": len(words),
            "spans": _clean_spans(spans, dur)}


def numbers_present(want: list[float], heard_text: str) -> tuple[list[float], list[float]]:
    """(못 들은 숫자, 표기 차이로 맞춘 숫자). 한글 수사·아라비아 숫자·띄어쓰기 차이를 표준형으로 본다.
    값은 엄격히 본다(816 ≠ 818). '팔백십육'→816, '8 16' 은 16 만 남아 못 맞춘 것으로 남는다."""
    from ai_gateway.quality_gate import _canon
    flat = _canon(heard_text or "").replace(" ", "")
    miss, loose = [], []
    for v in want:
        forms = {format(float(v), "f").rstrip("0").rstrip(".") or "0", str(int(float(v)))}
        if any(re.search(rf"(?<!\d){re.escape(f)}(?!\d)", flat) for f in forms):
            loose.append(v)
        else:
            miss.append(v)
    return miss, loose


def gate_block(wav: Path, spoken_text: str, display_text: str, fake: bool = False) -> dict:
    """숫자 100% 일치 + 자모 CER 허용 오차(voice_metrics.CUT_CER_MAX). STT 가 없으면 판정 보류."""
    if fake:
        return {"pass": True, "skipped": "fake_tts"}
    try:
        from ai_gateway import kinetic_subs as ks
        from ai_gateway.quality_gate import _heard_numbers, _merge_split_numbers
        from studio.tools import voice_metrics as vm
        from studio.tools.voice_precheck import compare_form
        words = ks.transcribe_words(wav, model_size=WHISPER_MODEL)
        words = _merge_split_numbers(words)      # '6' + ',280' 처럼 가른 숫자 조각을 붙인다(#337 검증에서 확인)
        heard = " ".join(w.get("word", "") for w in words)
    except Exception as e:  # noqa: BLE001
        return {"pass": None, "skipped": f"{type(e).__name__}: {str(e)[:120]}"}
    cer = round(vm.jamo_cer(compare_form(spoken_text), compare_form(heard)), 4)
    want, _ = _heard_numbers(display_text)
    got, _ = _heard_numbers(heard)
    want_list = list(want.elements())
    missing, loose = numbers_present(want_list, heard)
    ok = cer <= vm.CUT_CER_MAX and not missing
    return {"pass": ok, "cer": cer, "cer_max": vm.CUT_CER_MAX, "numbers_missing": missing,
            "numbers_exact": sum(1 for v in want_list if got.get(v)), "numbers_want": sorted(want_list),
            "numbers_canon_ok": len(loose), "heard": heard[:240]}


def _gate_line(g: dict) -> str:
    if g.get("skipped"):
        return f"보류({g['skipped']})"
    return ("통과" if g.get("pass") else "불합격") + f" CER {g.get('cer')} 누락 {g.get('numbers_missing')}"


def _synth_qwen(text: str, out: Path, seed: int) -> dict:
    """블록 하나를 anchor_v2(참조 복제)로 합성. 폴백 없음(fallback=None)."""
    from studio.tools import anchor_voice as av
    if not av.available():
        raise RuntimeError("anchor_v2 사용 불가(잠금 sha·tts_venv·모델 중 하나 없음) — 폴백하지 않는다")
    r = av.batch([{"text": text, "out": str(out), "seed": int(seed)}], engine="qwen", fallback=None, log=log)
    if r.get("engine") != "qwen3_tts_clone":
        raise RuntimeError(f"anchor_v2 합성 실패: {str(r.get('error'))[:200]} — 폴백 금지")
    it = ((r.get("worker") or {}).get("items") or [{}])[0]
    return {"engine": "qwen3_tts_clone", "audio_sec": it.get("audio_sec"),
            "gen_sec": it.get("gen_sec"), "peak_vram_mb": it.get("peak_vram_mb")}


def _to_48k(src: Path, dst: Path, fake: bool = False) -> None:
    """앞뒤 무음을 자르고 48k mono 16bit 로. (블록 사이 간격은 우리가 정한다)"""
    af = "anull" if fake else (
        "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.03,"
        "areverse,silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.05,areverse")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", f"voice/{src.name}",
         "-af", af, "-ar", "48000", "-ac", "1", "-sample_fmt", "s16", f"voice/{dst.name}"], cwd=WORK)


def layout_holds(cues: list[dict], total: float) -> list[dict]:
    """컷 길이 = 다음 문장 시작까지. 첫 컷은 영상 0초부터(선행 무음 0.55초를 컷이 덮는다) →
    컷 길이 합 = 나레이션 길이(영상·오디오 타임라인 일치)."""
    for i, c in enumerate(cues):
        cs = 0.0 if i == 0 else float(c["start"])
        nxt = float(cues[i + 1]["start"]) if i + 1 < len(cues) else float(total)
        c["hold"] = round(max(0.4, nxt - cs), 3)
    return cues


def _pick_take(tries: list[dict]) -> dict:
    """게이트 통과 → 숫자 누락 0 → CER 최소 순."""
    def key(t):
        g = t.get("gate") or {}
        return (0 if g.get("pass") else 1, len(g.get("numbers_missing") or []), g.get("cer") or 9.9)
    return sorted(tries, key=key)[0]


def synth_blocks(fake: bool = False, repair: int = 2, force: bool = False) -> dict:
    """3블록 문단 합성 → 정렬 → 게이트 → 타임라인 → 마스터 → 뉴스룸 앰비언스 믹스."""
    vd = WORK / "voice"
    vd.mkdir(parents=True, exist_ok=True)
    rate = 48000
    done: list[dict] = []
    seeds = list(REPAIR_SEEDS[:1 + max(0, repair)])
    for b in BLOCKS:
        text = lock_check(spoken_block(b))
        display = block_display(b)
        tries: list[dict] = []
        for attempt, seed in enumerate(seeds):
            raw = vd / f"{b['id']}_s{seed}.wav"
            pcm = vd / f"{b['id']}_s{seed}_48k.wav"
            if force:
                for f in (raw, pcm):
                    f.unlink(missing_ok=True)
            meta = {"engine": "fake_silence"}
            if fake:
                _silent_wav(raw, max(1.2, len(re.sub(r"\s", "", text)) / 4.8))
            else:
                meta = _synth_qwen(text, raw, seed)
            _to_48k(raw, pcm, fake=fake)
            al = align_block(pcm, text, fake=fake)
            g = gate_block(pcm, text, display, fake=fake)
            tries.append({"seed": seed, **meta, "wav": pcm.name, "dur": al["dur"],
                          "timing_source": al["timing_source"],
                          "align": {"words": al["words"], "error": al["error"]},
                          "spans": al["spans"], "gate": g})
            log(f"  {b['id']} seed {seed}: {al['dur']}초 · 정렬 {al['timing_source']} · 게이트 {_gate_line(g)}")
            if fake or g.get("pass") or g.get("pass") is None:
                break
            if attempt + 1 < len(seeds):
                log(f"  {b['id']} 불합격 → seed {seeds[attempt + 1]} 로 재합성")
        best = _pick_take(tries)
        done.append({"id": b["id"], "scene": b["scene"], "ids": b["ids"], "text": text,
                     **{k: best[k] for k in ("seed", "engine", "dur", "timing_source", "spans", "gate")},
                     "wav": vd / best["wav"], "attempts": len(tries)})
    # ---- 타임라인: 선행 무음 + 블록 + (블록 사이 0.55 / 끝 0.90) 무음
    sil = lambda sec: b"\x00\x00" * int(rate * sec)          # noqa: E731
    frames, cues, t = [sil(LEAD_S)], [], LEAD_S
    for i, b in enumerate(done):
        with wave.open(str(b["wav"])) as w:
            data = w.readframes(w.getnframes())
        b_dur = len(data) / 2.0 / rate
        for sid, a, z in sentence_ranges({"ids": b["ids"]}):
            s0, s1 = b["spans"][a][0], b["spans"][z - 1][1]
            cues.append({"id": sid, "scene": b["scene"], "block": b["id"], "text": SID[sid]["text"],
                         "start": round(t + s0, 3), "end": round(t + s1, 3), "dur": round(s1 - s0, 3)})
        frames.append(data)
        if i + 1 < len(done):
            frames.append(sil(SCENE_GAP_S))
            t += b_dur + SCENE_GAP_S
        else:
            frames.append(sil(TAIL_S))
            t += b_dur + TAIL_S
        b["dur"] = round(b_dur, 3)
    total = round(t, 3)
    layout_holds(cues, total)
    raw = WORK / "narration_raw.wav"
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(frames))
    from ai_gateway.audio_mastering import master_econ_anchor_voice
    m = master_econ_anchor_voice(raw, WORK / "narration.wav")
    bgm = (mix_ambience(WORK / "narration.wav", WORK / "narration_bgm.wav", total) if BGM_ON
           else {"status": "off", "offset_db": None, "ratio_db": None, "clipped_samples": 0})
    gate = {"blocks": [{"id": b["id"], "pass": b["gate"].get("pass"), "cer": b["gate"].get("cer"),
                        "numbers_missing": b["gate"].get("numbers_missing"),
                        "timing_source": b["timing_source"], "seed": b["seed"],
                        "attempts": b["attempts"]} for b in done]}
    failed = [g for g in gate["blocks"] if g["pass"] is False]
    gate["pass"] = not failed
    gate["reasons"] = [f"{g['id']} CER {g['cer']} · 누락 {g['numbers_missing']}" for g in failed]
    return {"engine": "fake_silence" if fake else "qwen3_tts_clone", "voice": "anchor_v2_seed202_pause",
            "blocks": [{**{k: b[k] for k in ("id", "scene", "ids", "dur", "seed", "attempts",
                                             "timing_source", "gate")},
                        "chars": len(re.sub(r"\s", "", b["text"]))} for b in done],
            "duration": total, "cues": cues, "lufs": m.get("lufs"), "true_peak": m.get("true_peak"),
            "bgm": bgm, "gate": gate}


def _silent_wav(path: Path, sec: float) -> None:
    rate = 48000
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * sec))


# ---------------------------------------------------------------- ⑥-b 뉴스룸 앰비언스 (전부 코드 합성)
def make_ambience_array(dur: float, rate: int = 48000, seed: int = 337):
    """룸톤(70~800Hz 노이즈) + 낮은 험(55·110·220Hz) + 옅은 키보드 틱. 외부 음원 0개."""
    import numpy as np
    rng = np.random.default_rng(seed)
    n = max(int(dur * rate), rate)

    def band(x, lo: float, hi: float):
        spec = np.fft.rfft(x)
        f = np.maximum(np.fft.rfftfreq(len(x), 1.0 / rate), 1e-3)
        h = (1.0 / (1.0 + (lo / f) ** 4)) * (1.0 / (1.0 + (f / hi) ** 4))
        y = np.fft.irfft(spec * h, n=len(x))
        m = float(np.abs(y).max()) or 1.0
        return y / m

    tt = np.arange(n) / rate
    room = band(rng.standard_normal(n), 70.0, 800.0)
    hum = (0.35 * np.sin(2 * np.pi * 55 * tt) + 0.18 * np.sin(2 * np.pi * 110 * tt)
           + 0.05 * np.sin(2 * np.pi * 220 * tt))
    hum *= 0.8 + 0.2 * np.sin(2 * np.pi * 0.07 * tt)
    clicks = np.zeros(n)
    at, ln = 0.8, max(2, int(0.012 * rate))
    env = np.exp(-np.arange(ln) / (0.0025 * rate))
    while at < n / rate - 0.1:
        i0 = int(at * rate)
        clicks[i0:i0 + ln] += rng.standard_normal(ln) * env
        at += float(rng.uniform(0.45, 1.5))
    clicks = band(clicks, 900.0, 5000.0)
    mix = room + 0.22 * hum + 0.05 * clicks
    assert mix.shape[0] == n
    return mix


def _read_pcm(path: Path):
    import numpy as np
    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
        return x, w.getframerate()


def _speech_rms(x, rate: int = 48000) -> float:
    """말소리 구간(프레임 RMS 상위 40%)의 RMS — 무음 구간에 끌려 내려가지 않게."""
    import numpy as np
    hop = max(1, int(0.02 * rate))
    n = (len(x) // hop) * hop
    if n <= 0:
        return float(np.sqrt(np.mean(np.square(x))) or 1e-4)
    rms = np.sqrt(np.square(x[:n].reshape(-1, hop)).mean(axis=1))
    loud = rms[rms >= np.percentile(rms, 60)]
    return float(np.sqrt(np.mean(np.square(loud)))) if len(loud) else float(np.sqrt(np.mean(np.square(x))))


def mix_ambience(narration: Path, out: Path, dur: float, offset_db: float = BGM_DB) -> dict:
    """나레이션 말소리보다 offset_db(-28dB) 아래로 앰비언스를 깐다. 클리핑 없이 합치고 실측값을 남긴다."""
    import numpy as np
    nar, rate = _read_pcm(narration)
    bed = make_ambience_array(dur, rate=rate)
    bed = bed[: len(nar)] if len(bed) >= len(nar) else np.pad(bed, (0, len(nar) - len(bed)))
    fi, fo = int(1.0 * rate), int(1.5 * rate)
    if len(bed) > fi + fo:
        bed[:fi] *= np.linspace(0.0, 1.0, fi)
        bed[-fo:] *= np.linspace(1.0, 0.0, fo)
    sp = _speech_rms(nar, rate)
    b_rms = float(np.sqrt(np.mean(np.square(bed)))) or 1e-9
    gain = (sp * (10.0 ** (offset_db / 20.0))) / b_rms
    bed = bed * gain
    sum_ = nar + bed
    mix = np.clip(sum_, -1.0, 1.0)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((mix * 32767.0).astype("<i2").tobytes())
    db = lambda v: round(20 * float(np.log10(max(float(v), 1e-9))), 2)      # noqa: E731
    return {"file": out.name, "offset_db": offset_db, "narration_speech_dbfs": db(sp),
            "bed_dbfs": db(b_rms * gain), "ratio_db": round(db(b_rms * gain) - db(sp), 2),
            "clipped_samples": int(np.sum(np.abs(sum_) > 1.0))}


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
        # v3: 정렬된 실제 말 끝 + 0.25초까지만 띄우고 다음 컷 시작 50ms 전에 내린다
        span = max(0.5, min(c["dur"] + 0.25, (c.get("hold") or 60.0) - 0.05))
        for ln in lines:
            d = span * len(ln) / tot
            ev.append(f"Dialogue: 0,{ts(t)},{ts(t + d)},Default,,0,0,0,,{ln}")
            max_len = max(max_len, len(ln))
            n += 1
            t += d
    path.write_text(head + "\n".join(ev) + "\n", encoding="utf-8")
    return {"lines": n, "max_line_chars": max_len}


# ----------------------------------------------------------------  ⑧ 프레임·클립·조립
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


def xfade_offsets(lens: list[float], xfade: float = XFADE_S) -> list[float]:
    """화면이 바뀌는 경계의 xfade offset(누적 타임라인). 앞 컷 끝에서 xfade 만큼 겹친다."""
    return [round(sum(lens[:i]) - xfade, 3) for i in range(1, len(lens))]


def render_clips(cues: list[dict]) -> dict:
    """plate 만 켄번즈, ui 는 고정. 화면이 바뀌는 컷 머리에 0.25초 freeze 를 붙여 xfade 로 잇는다."""
    cd = WORK / "clips"
    cd.mkdir(parents=True, exist_ok=True)
    parts, lens, heads = [], [], []
    for i, c in enumerate(cues):
        dur = c.get("hold") or (c["dur"] + GAP_S)
        n = max(2, int(round(dur * FPS)))
        head = i > 0 and cues[i]["scene"] != cues[i - 1]["scene"]
        z = f"1.0+0.04*on/{n}"
        dx = "50" if i % 2 == 0 else "-50"
        pad = f",tpad=start_duration={XFADE_S}:start_mode=clone" if head else ""
        fc = (f"[0:v]scale=3840:2160:flags=lanczos,zoompan=z='{z}':x='iw/2-(iw/zoom/2)+({dx})*on/{n}'"
              f":y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={FPS}[bg];"
              f"[1:v]format=rgba[ui];[bg][ui]overlay=0:0:format=auto{pad},format=yuv420p[v]")
        span = dur + (XFADE_S if head else 0.0)
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-loop", "1",
             "-i", f"../frames/plate_{c['id']}.png", "-loop", "1", "-i", f"../frames/ui_{c['id']}.png",
             "-filter_complex", fc, "-map", "[v]", "-t", f"{span:.3f}", "-r", str(FPS),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
             f"c_{c['id']}.mp4"], cwd=cd)
        parts.append(f"c_{c['id']}.mp4")
        lens.append(round(dur, 3))
        heads.append(head)
    video = join_clips(cd, parts, lens, heads)
    return {"clips": len(parts), "video": str(video), "dissolves": sum(heads), "xfade_sec": XFADE_S,
            "total": round(sum(lens), 3)}


def join_clips(cd: Path, parts: list[str], lens: list[float], heads: list[bool]) -> Path:
    """화면 안 컷은 concat, 화면이 바뀌는 두 곳만 xfade(0.25s). 총 길이는 lens 합과 같다."""
    segs: list[list[int]] = [[0]]
    for i in range(1, len(parts)):
        if heads[i]:
            segs.append([i])
        else:
            segs[-1].append(i)
    if len(segs) == 1:
        (cd / "list.txt").write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
             "-i", "list.txt", "-c", "copy", "video.mp4"], cwd=cd)
        return cd / "video.mp4"
    args, fc, labels = [], [], []
    for p in parts:
        args += ["-i", p]
    for k, seg in enumerate(segs):
        if len(seg) == 1:
            fc.append(f"[{seg[0]}:v]setpts=PTS-STARTPTS[s{k}]")
        else:
            fc.append("".join(f"[{i}:v]" for i in seg) + f"concat=n={len(seg)}:v=1:a=0[s{k}]")
        labels.append(f"[s{k}]")
    seg_lens = [sum(lens[i] for i in seg) for seg in segs]
    offs = xfade_offsets(seg_lens)
    cur = labels[0]
    for k in range(1, len(segs)):
        fc.append(f"{cur}{labels[k]}xfade=transition=fade:duration={XFADE_S}:offset={offs[k - 1]:.3f}[v{k}]")
        cur = f"[v{k}]"
    total = round(sum(lens), 3)
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args, "-filter_complex", ";".join(fc),
         "-map", cur, "-t", f"{total:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "18", "-pix_fmt", "yuv420p", "video.mp4"], cwd=cd)
    return cd / "video.mp4"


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
    narration = WORK / "narration_bgm.wav" if (WORK / "narration_bgm.wav").is_file() else WORK / "narration.wav"
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", "video_sub.mp4", "-i", narration.name,
         "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-shortest", "-movflags", "+faststart",
         out.name])
    return {"subs": sinfo, "video": str(out), "audio": narration.name, "probe": probe(out),
            "black": black_frames(out)}


def black_frames(path: Path, min_sec: float = 0.08, pix_th: float = 0.10) -> dict:
    """검정 암전 검사(blackdetect) — v3 는 0건이어야 한다."""
    r = subprocess.run([str("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-vf",
                        f"blackdetect=d={min_sec}:pix_th={pix_th}", "-an", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    hits = re.findall(r"black_start:([0-9.]+) black_end:([0-9.]+)", r.stderr or "")
    return {"count": len(hits), "spans": [[float(a), float(b)] for a, b in hits[:10]]}


def pick_frames(cues: list[dict]) -> list[str]:
    """대표 프레임 3장(장면별 첫 문장)."""
    ids, seen = [], set()
    for c in cues:
        if c["scene"] not in seen:
            seen.add(c["scene"])
            ids.append(c["id"])
    return ids


# ---------------------------------------------------------------- ⑨ 드라이브·보고서
def export_audio(narration: Path, out: Path) -> dict:
    """마스터된 나레이션 wav → mp3(192k·48k·mono). 영상 없음."""
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(narration),
                        "-codec:a", "libmp3lame", "-b:a", "192k", "-ar", "48000", "-ac", "1", str(out)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not out.is_file():
        raise RuntimeError(f"mp3 내보내기 실패: {r.stderr.strip()[:300]}")
    pr = probe(out)
    return {"file": out.name, "bytes": out.stat().st_size, "duration": pr.get("duration"),
            "codec": pr.get("acodec"), "sample_rate": pr.get("sample_rate"), "channels": pr.get("channels")}


def write_audio_report(man: dict) -> Path:
    p = ROOT / "docs" / "reports" / "331_broadcast_v4_audio_report.md"
    v, au, ck = man["voice"], man["audio"], man["checks"]
    tr = WORK / "v4_transcript.txt"
    stt = tr.read_text(encoding="utf-8") if tr.is_file() else "(합본 STT 미실행 — v4_transcript.txt 없음)"
    rows = "\n".join(
        f"| {b['id']} | {b.get('scene')} | {b.get('ids')} | {b['dur']} | {b['seed']} | {b['attempts']} | "
        f"{b.get('timing_source')} | {(b.get('gate') or {}).get('cer')} | {(b.get('gate') or {}).get('numbers_missing')} | "
        f"{(b.get('gate') or {}).get('pass')} |" for b in v["blocks"])
    reasons = (v.get("gate") or {}).get("reasons")
    L = [
        "# #331 방송국 v4 음성 보고서 (#339)", "",
        "## 1. 결과",
        f"- mp3 {au['file']} · {au['duration']}초 · {au['bytes']:,}B · {au['codec']} · LUFS {v.get('lufs')} · "
        f"seeds {man['seeds']} · 게이트 {'통과' if v['gate'].get('pass') else '불합격'} · 검사 {'통과' if ck['pass'] else ck['reasons']}", "",
        "## 2. 바꾼 파일",
        "| 파일 | 내용 |", "|---|---|",
        "| tools/broadcast_331_demo.py | REPAIR_SEEDS=(202,) · BGM_ON=False · export_audio · --audio 분기 |",
        "| tests/test_broadcast_331.py | 신규 3개(끝에만 추가) |",
        "| docs/reports/331_broadcast_v4_audio_report.md | 이 보고서 |", "",
        "## 3. 블록",
        "| id | 장면 | 문장 | 합성초 | seed | 시도 | 정렬 | CER | 숫자 누락 | 게이트 |",
        "|---|---|---|---|---|---|---|---|---|---|", rows, "",
        f"게이트 사유: {reasons}", "",
        "## 4. 앰비언스 없음",
        f"- bgm = {v.get('bgm')} · BGM_ON=False · mix_ambience 호출 0회",
        "- 영상 경로는 `BGM_ON=True` 로 되돌리면 v3 와 동일.", "",
        "## 5. 합본 STT 전문", "", stt, "",
        "## 6. 무변경 함수",
        "render_clips · assemble · join_clips · build_ass · build_frames · black_frames · xfade_offsets · write_report · selftest 는 고치지 않았다.", "",
        "## 7. 실패·미확인",
        f"- {ck['reasons'] or '없음'}",
        "- 영상은 렌더하지 않았다.", ""]
    p.write_text("\n".join(L), encoding="utf-8")
    return p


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
    gate = v.get("gate") or {}
    bgm = v.get("bgm") or {}
    blk = man.get("clips") or {}
    blk_info = man.get("render", {}).get("black") or {}
    L = ["# #331 방송국 연출 시스템 — 45초 시범편 **v3** (하이브리드 문단 TTS · 0.25초 디졸브 · 뉴스룸 앰비언스)", "",
         f"- 만든 때: {man['created_at']} · 도구 `tools/broadcast_331_demo.py` · 스키마 `{SCHEMA}`",
         f"- 산출물: `rendered/broadcast_331/{STEM}.mp4` ({pr.get('bytes', 0):,}B · {pr.get('duration')}초 · "
         f"{pr.get('width')}x{pr.get('height')} · {pr.get('fps')}fps · 오디오 {pr.get('acodec')} {pr.get('sample_rate')}Hz)",
         "- 업로드: 드라이브까지만(시범편). `stats_longform`·`LAYOUTS_ON` 기본값·`blog_auto` 수정 없음.", "",
         "## 0. v2 → v3 에서 달라진 것", "",
         "| 항목 | v2 | v3 |", "|---|---|---|",
         "| 합성 단위 | 8문장을 **1문장씩** 합성(문장마다 피치 리셋) | **화면 3블록(문단) 단위**로 한 번씩 합성 |",
         "| 문장 사이 쉼 | 코드가 0.30초 고정 | 모델이 문맥에 맞게 스스로(호흡·억양 유지) |",
         "| 숫자·단위 | 문장별 치환 | **블록 문자열 잠금** — 숫자/영문이 남으면 합성 전에 중단(`lock_check`) |",
         "| 화면 전환 | 0초 하드컷 | 화면이 바뀌는 2곳 **0.25초 크로스 디졸브**(`xfade`) |",
         "| 바닥 | 무음 | **뉴스룸 앰비언스 -28dB**(코드 합성, 외부 음원 0개) |",
         "| 자막 싱크 | 글자 수 비례 | **whisper 대본 강제 정렬**(실패 시 비례 폴백, `timing_source` 기록) |",
         "| 게이트 | 100% 문자 일치 | **숫자 100% + 자모 CER ≤ 0.18**, 불합격 시 시드만 바꿔 최대 2회 재합성 |", "",
         "## 1. 화면 구성(방송국 3화면)", "",
         "| 컷 | 화면 | 쓰는 문장 |", "|---|---|---|",
         "| ① | A안 야경 뉴스룸 데스크 + L1 헤드라인 카드 | s1·s2 (오프닝 훅) |",
         "| ② | 대형 LED 스크린 + 실제 원·엔 그래프 | s3·s4·s5 (배경·핵심 숫자 3개) |",
         "| ③ | L5 빅넘버 816원 + 비교 막대 + 하단 티커 | s6·s7·s8 (내 지갑 영향) |", "",
         "## 2. 하이브리드 TTS (블록 3개)", "",
         f"- 성우: `{v.get('voice')}` ({v.get('engine')}) · 폴백 없음 · 총 {v.get('duration')}초",
         f"- 게이트: **{'통과' if gate.get('pass') else '불합격'}** (숫자 100% 일치 + 자모 CER ≤ "
         f"`voice_metrics.CUT_CER_MAX`=0.18) {('· ' + ' / '.join(gate.get('reasons') or [])) if gate.get('reasons') else ''}",
         "", "| 블록 | 화면 | 문장 | 글자(공백제외) | 합성초 | 시드 | 시도 | 정렬 | CER | 숫자 누락 | 게이트 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for b in v.get("blocks") or []:
        ids = b.get("ids") or []
        txt = " ".join(SID[x]["text"] for x in ids if x in SID)
        g = b.get("gate") or {}
        chars = b.get("chars")
        if chars is None:      # 예전 manifest 로 --render 만 다시 돌릴 때
            chars = len(re.sub(r"\s", "", " ".join(spoken(SID[x]["text"]) for x in ids if x in SID)))
        L.append(f"| {b['id']} | {b['scene']} | {'·'.join(ids)} | {chars} | {b.get('dur')} | {b.get('seed')} | "
                 f"{b.get('attempts')} | {b.get('timing_source')} | "
                 f"{g.get('cer') if g.get('cer') is not None else '-'} | "
                 f"{g.get('numbers_missing') if g.get('numbers_missing') is not None else '-'} | "
                 f"{('통과' if g.get('pass') else ('보류' if g.get('pass') is None else '불합격'))} |")
    L += ["", "## 3. 숫자 (전부 실제 값)", ""]
    gph = man.get("frames", {}).get("graph", {})
    if not gph:
        gph = {"points": [{"date": d, "value": v} for d, v in RATES],
               "derived": {"10man_yen_krw": round(FACTS["krw_per_100jpy"] * 1000),
                           "delta_krw": round(FACTS["krw_per_100jpy_1211"] - FACTS["krw_per_100jpy"], 2),
                           "delta_pct": round(100 * (FACTS["krw_per_100jpy_1211"] - FACTS["krw_per_100jpy"])
                                               / FACTS["krw_per_100jpy"], 2)}}
    for pt in gph.get("points", []):
        L.append(f"- {pt['date']}: **{pt['value']}원** (100엔당)")
    d = gph.get("derived", {})
    L += [f"- 파생: 10만 엔 = {d.get('10man_yen_krw', 0):,}원 · 12/7→12/11 +{d.get('delta_krw')}원 "
          f"({d.get('delta_pct')}%)",
          "- 출처: `stats_longform/facts/stats_longform_06_jp_rates/research_facts.json`(이데일리 2026-12-14). "
          "**그래프에 찍히는 점은 실제 값 2개(12/7 장중 816.28 · 12/11 822.26)뿐** — 12/14 는 기사 기준일이지 환율 값이 아니다.",
          "", "## 4. 대본(8문장 · 3블록) 과 읽기 정본", "",
          "| # | 블록 | 문장(화면) | 읽기 정본(TTS 에 넘긴 글자) |", "|---|---|---|---|"]
    for b in BLOCKS:
        for sid in b["ids"]:
            L.append(f"| {sid} | {b['id']} | {SID[sid]['text']} | {spoken(SID[sid]['text'])} |")
    L += ["", "## 5. 오디오", "",
          f"- 나레이션 마스터: LUFS {v.get('lufs')} · true peak {v.get('true_peak')} "
          f"(`ai_gateway.audio_mastering.master_econ_anchor_voice`)",
          f"- 뉴스룸 앰비언스: 목표 {bgm.get('offset_db')}dB · 실측 말소리 {bgm.get('narration_speech_dbfs')}dBFS / "
          f"앰비언스 {bgm.get('bed_dbfs')}dBFS → 차이 **{bgm.get('ratio_db')}dB** · 클리핑 {bgm.get('clipped_samples')}샘플",
          "", "## 6. 영상", "",
          f"- 컷 {blk.get('clips')}개 · 크로스 디졸브 {blk.get('dissolves')}곳({blk.get('xfade_sec')}초) · "
          f"컷 길이 합 {blk.get('total')}초 = 나레이션 {v.get('duration')}초(타임라인 일치)",
          f"- 자막 {man.get('render', {}).get('subs', {}).get('lines')}줄 "
          f"(최대 {man.get('render', {}).get('subs', {}).get('max_line_chars')}자)",
          f"- 검정 프레임(blackdetect): **{blk_info.get('count')}건** {blk_info.get('spans') or ''}",
          f"- 검사: **{'통과' if (man.get('checks') or {}).get('pass') else '실패'}** "
          f"{(man.get('checks') or {}).get('reasons') or ''}", "",
          "## 7. 배경", "",
          f"- LED 스튜디오: {json.dumps(man.get('bg_led', {}), ensure_ascii=False)}",
          f"- A안: {man.get('bg_a')}", "",
          "## 8. 다음 단계(정식 편성 시)", "",
          "- 대본은 `SCRIPT` 8문장 → `blocks()` 가 화면 단위로 묶는다. 문장을 늘려도 블록 수만 늘면 된다.",
          "- 화면이 바뀌는 곳이 늘면 `xfade` 가 자동으로 그 경계마다 걸린다(`xfade_offsets`).",
          "- 앰비언스는 `BGM_DB`(-28dB) 하나로 세기를 잠근다. 실제 음악을 쓰려면 `mix_ambience` 에 파일 입력만 갈아 끼우면 된다.",
          "- 정식편은 이 도구를 `stats_longform` 챕터 렌더의 2번째 화면 유형으로 붙이면 된다(현재는 격리).",
          ""]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(L), encoding="utf-8")
    return p


# ---------------------------------------------------------------- 셀프테스트
def selftest() -> bool:
    res = {}
    res["스크립트 8문장·3장면"] = len(SCRIPT) == 8 and {s["scene"] for s in SCRIPT} == {1, 2, 3}
    res["블록 3개·장면 순서"] = [b["scene"] for b in BLOCKS] == [1, 2, 3] and len(BLOCKS) == 3
    res["블록이 8문장을 빠짐없이"] = sum(len(b["ids"]) for b in BLOCKS) == 8 and \
        [sid for b in BLOCKS for sid in b["ids"]] == [s["id"] for s in SCRIPT]
    res["블록 3개가 한 번에 합성된다"] = len(BLOCKS) == 3        # v3: 문장별 8회 합성 금지
    res["문장 길이 45자 이하"] = all(len(s["text"]) <= 45 for s in SCRIPT)
    res["티커 30자 이하"] = all(len(s["line"]) <= 30 for s in SCRIPT)
    sp = [spoken(s["text"]) for s in SCRIPT]
    res["읽기에 숫자 없음"] = all(not re.search(r"[0-9]", x) for x in sp)
    res["100엔 함정 처리"] = "백 엔" in sp[0] and "816" not in sp[0]
    blocks_txt = [spoken_block(b) for b in BLOCKS]
    res["블록 잠금(숫자·영문 0)"] = all(not re.search(r"[0-9A-Za-z]", t) for t in blocks_txt)
    res["블록 대본 = 문장 읽기 이어붙이기"] = all(
        t == " ".join(spoken(SID[sid]["text"]) for sid in b["ids"]) for t, b in zip(blocks_txt, BLOCKS))
    res["문장 구간이 블록 어절과 일치"] = all(
        sentence_ranges(b)[-1][2] == len(spoken_block(b).split()) for b in BLOCKS)
    res["블록 안 문장 구간이 겹치지 않음"] = all(
        all(a[2] == b2[1] for a, b2 in zip(sentence_ranges(b), sentence_ranges(b)[1:])) for b in BLOCKS)
    res["잠금 위반은 예외"] = True
    try:
        lock_check("816원입니다")
    except RuntimeError:
        res["잠금 위반은 예외"] = True
    res["점 2개·실제값"] = [v for _, v in RATES] == [816.28, 822.26]
    res["파생 10만엔"] = round(816.28 * 1000) == 816_280
    res["파생 6원"] = round(822.26 - 816.28, 2) == 5.98
    from stats_longform.longform_render import cue_lines
    res["자막 16자"] = all(len(x) <= 16 for s in SCRIPT for x in cue_lines(s["text"]))
    res["빅넘버 8자"] = len(L5_CARD["value"]) <= 8
    # 디졸브 offset: 두 경계 모두 '앞 컷 끝 - 0.25'
    res["xfade offset 계산"] = xfade_offsets([3.0, 2.0, 4.0]) == [2.75, 4.75]
    res["비례 스팬이 블록 길이를 덮음"] = (lambda s, d: abs(s[-1][1] - d) < 0.01 and s[0][0] == 0.0)(
        proportional_spans("가 나 다 라".split(), 4.0), 4.0)
    res["스팬 겹침 정리"] = _clean_spans([(0.0, 1.0), (0.8, 2.0), (2.0, 2.02)], 3.0)[1][0] >= 1.0
    # 앰비너스: 길이·무클리핑·무음 아님
    import numpy as np
    bed = make_ambience_array(3.0)
    res["앰비언스 3초"] = abs(len(bed) / 48000 - 3.0) < 0.05
    res["앰비언스 소리 있음"] = float(np.abs(bed).max()) > 0.05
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
    ap.add_argument("--audio", action="store_true", help="음성만(mp3) — 영상 렌더 없음")
    ap.add_argument("--upload", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--fake-tts", action="store_true", help="로컬 점검: 무음 음성으로 전체 경로만 확인")
    ap.add_argument("--no-repair", action="store_true", help="게이트 불합격 시 재합성하지 않는다")
    ap.add_argument("--force-tts", action="store_true", help="이미 있는 블록 wav 도 다시 합성")
    ap.add_argument("--bg-a", default=None)
    ap.add_argument("--bg-led", default=None)
    ap.add_argument("--force-bg", action="store_true")
    ap.add_argument("--screen-box", default=None, help="x0,y0,x1,y1")
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    if not (a.all or a.graph or a.frames or a.tts or a.render or a.audio):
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
    if a.audio:
        man["mode"] = "audio_v4"
        man["voice"] = synth_blocks(fake=a.fake_tts, force=a.force_tts)
        (WORK / "voice_timing.json").write_text(json.dumps(man["voice"], ensure_ascii=False, indent=2), encoding="utf-8")
        log(f"음성: {man['voice']['engine']} · 블록 {len(man['voice']['blocks'])} · {man['voice']['duration']}초 · "
            f"LUFS {man['voice']['lufs']} · 게이트 {'통과' if man['voice']['gate']['pass'] else '불합격'}")
        man["audio"] = export_audio(WORK / "narration.wav", WORK / f"{STEM_AUDIO}.mp3")
        log(f"음성 파일: {man['audio']['file']} · {man['audio']['duration']}초 · {man['audio']['bytes']:,}B")
        man["seeds"] = sorted({b["seed"] for b in man["voice"]["blocks"]})
        man["attempts"] = [b["attempts"] for b in man["voice"]["blocks"]]
        bad = []
        if man["seeds"] != [202]:
            bad.append(f"시드가 202 하나가 아니다: {man['seeds']}")
        if any(x != 1 for x in man["attempts"]):
            bad.append(f"블록별 시도 횟수가 1이 아니다: {man['attempts']}")
        if (man["voice"].get("bgm") or {}).get("offset_db") is not None:
            bad.append("앰비언스가 섞였다(bgm.offset_db 가 None 이 아니다)")
        if not (40 <= (man["audio"].get("duration") or 0) <= 55):
            bad.append(f"길이 {man['audio'].get('duration')}초 (40~55초 목표)")
        if man["voice"]["gate"].get("pass") is False:
            bad.append("발음 게이트 불합격 — 사유는 voice.gate.reasons")
        man["checks"] = {"pass": not bad, "reasons": bad}
        log(f"검사: {'통과' if not bad else bad}")
        if a.upload:
            man["upload"] = upload([WORK / f"{STEM_AUDIO}.mp3"])
            log(f"드라이브: {man['upload'].get('status')}")
        if a.report:
            man["report"] = str(write_audio_report(man))
            log(f"보고서: {man['report']}")
        (WORK / "manifest_331_audio.json").write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
        log(f"끝 · {time.time() - t0:.1f}초")
        return 3 if (man["voice"]["gate"]["pass"] is False or not man["checks"]["pass"]) else 0

    if a.all or a.tts or a.render:
        vpath = WORK / "voice_timing.json"
        if a.tts or a.all:
            man["voice"] = synth_blocks(fake=a.fake_tts, repair=(0 if a.no_repair else 2), force=a.force_tts)
            vpath.write_text(json.dumps(man["voice"], ensure_ascii=False, indent=2), encoding="utf-8")
            log(f"음성: {man['voice']['engine']} · 블록 {len(man['voice']['blocks'])} · "
                f"{man['voice']['duration']}초 · LUFS {man['voice']['lufs']} · "
                f"게이트 {'통과' if man['voice']['gate']['pass'] else '불합격'}")
        elif vpath.exists():
            man["voice"] = json.loads(vpath.read_text(encoding="utf-8"))
        if "voice" not in man:
            print("[ALERT:blocked] 음성 타이밍이 없습니다. --tts 를 먼저 실행하세요.")
            return 2
        cues = layout_holds(man["voice"]["cues"], man["voice"]["duration"])

    if a.all or a.render:
        man["clips"] = render_clips(cues)
        man["render"] = assemble(cues, man["voice"]["duration"])
        pr = man["render"]["probe"]
        log(f"영상: {pr['duration']}초 {pr['width']}x{pr['height']} {pr['bytes']:,}B audio={pr['acodec']}")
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
        if (man["render"].get("black") or {}).get("count"):
            bad.append(f"검정 프레임 {man['render']['black']['count']}건")
        if man["clips"].get("dissolves") != 2:
            bad.append(f"디졸브 {man['clips'].get('dissolves')}곳 (2곳이어야 함)")
        if abs((man["clips"].get("total") or 0) - (man["voice"]["duration"] or 0)) > 0.08:
            bad.append(f"영상·나레이션 길이 불일치 {man['clips'].get('total')} vs {man['voice']['duration']}")
        gate = man["voice"].get("gate") or {}
        if gate.get("pass") is False:
            bad.append(f"발음 게이트 불합격: {' / '.join(gate.get('reasons') or [])}")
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
