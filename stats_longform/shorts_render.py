"""통계 롱폼 → 본편 유입용 9:16 세로 쇼츠 (1080×1920 30fps, 30~45초) 자동 파생.

DEPRECATED (#201): 이 파일의 렌더 본체(short.mp4 생산)는 폐기됐다. longform_render 가 API 를 바꾸면서
SR·VOICE·_tts_one·fmt_srt·probe·stage_bg·has_nvenc·time_chunks 8개가 사라져 이 경로는 실행되지 않는다.
대체: stats_longform/shorts_issue_json.py (이슈 쇼츠) · 새 통계 쇼츠는 shorts_02.py 기반.
남기는 이유: shorts_02.py·테스트 2개가 카드 레이어(SW/SH/CTA_Y/SUB_*, cta_layer, cta_size_for, teaser_layer,
teaser_for, validate, plan, Frames, rich_segments, top_layer, vlayer, reframe_layer)를 공유한다.
상세: docs/deprecated-shorts-render.md

롱폼(`longform_render.py`)을 돌릴 때 마지막 단계(`shorts`)로 함께 만들어진다. 단독 실행도 된다.

화면 (BRAND_DESIGN_SYSTEM §14)
  상단 25%  y 0~480     시리즈 이름 + 출처 배지 + 강한 훅 타이틀 2줄 (숫자는 골드/코랄), 0초에 한 번 튀어나오고 고정
  중앙 50%  y 480~1440  세로형 차트 카드 (versus·donut·waffle·stat) 또는 본편 16:9 차트를 패널만 잘라 리프레임
  하단 25%  y 1440~1920 큰 자막 78px (한 줄 12자·가급적 한 줄·숫자 골드) + 마지막 3초 CTA '풀영상은 관련 동영상 👇'
소리
  edge-tts(본편과 같은 목소리, 조금 빠르게) + 본편 로파이 BGM 사이드체인 더킹 + 효과음
  (훅 pop · 배지 ding · 큰 전환 whoosh 1회 · CTA pop, earshot VAD 로 말소리 피해 배치, -14~-12 dB) → -14 LUFS
주문서
  episode.json 의 "shorts" 블록 (훅·출처·세로 차트·장면·제목 후보·해시태그).
  없으면 본편 script.json 에서 숫자가 많은 차트/숫자 카드 장면을 골라 자동으로 만든다 (auto_spec).
산출물
  output/stats_longform/<ep>/shorts/shorts.mp4 · meta.txt · shorts.srt
  → shorts-queue/rendered/<prefix>_shorts.mp4 · <prefix>_shorts_meta.txt   (prefix = stats_01)

  python stats_longform/shorts_render.py --ep stats_01_wealth_gap
  python stats_longform/shorts_render.py --ep stats_01_wealth_gap --no-publish
  python stats_longform/shorts_render.py --ep stats_01_wealth_gap --frames 0,5,20,38   # 미리보기 png 만
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chart_animator as ca  # noqa: E402
import longform_render as lr  # noqa: E402
from common import (FPS, PAL, ROOT, bad_numbers, color, ffmpeg_bin, find_queue, font, has_english,  # noqa: E402
                    load_episode, load_script, nchars, tts_text, work_dir)

__deprecated__ = True
DEPRECATED_REASON = ("longform_render API v1 제거(8개): SR, VOICE, _tts_one, fmt_srt, probe, stage_bg, "
                     "has_nvenc, time_chunks")


def _legacy(name: str):
    """사라진 longform_render 이름을 부르면 조용히 죽지 않고 바로 알린다 (#201)."""
    v = getattr(lr, name, None)
    if v is None:
        raise RuntimeError(f"[DEPRECATED] longform_render.{name} 없음 — shorts_issue_json/shorts_02 로 이전 (#201)")
    return v


SW, SH = 1080, 1920
TOP, MID, BOT = (0, 480), (480, 1440), (1440, 1920)
PANEL_V = (40, 500, 1040, 1425)          # 중앙 차트 카드
RATE = "+12%"                             # 본편(+8%)보다 조금 빠르게
LEAD, PAD = 0.15, 0.30
TAIL = 1.0                                # 마지막 말 끝 → 영상 끝
CTA_SEC = 3.0
SUB_SIZE = 78
SUB_LINE = 12                             # 78px → 한 줄 12자 (BRAND §2 넷플릭스 지침, 화면 폭 기준)
SUB_Y = 1565
CTA_Y = 1765
TEASER_SEC = CTA_SEC                      # 다음 편 예고 (#198) — CTA 구간에 얹어 총 길이를 늘리지 않는다
TEASER_Y = CTA_Y - 122
TEASER_SIZE = 44
TEASER_MAX_CHARS = 34
TEASER_LIMIT_SEC = 59.0
MIN_SEC, MAX_SEC = 30.0, 45.0
BGM_GAIN = 0.26
CTA_DEFAULT = "풀영상은 관련 동영상 👇"
NUM_TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?\s?(?:%|배|원|억|만|년)?(?:\s?\d[\d,]*만)?(?:\s?원)?↑?")


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] [shorts] {msg}", flush=True)


# ===================================================================== 주문서
def auto_spec(ep: dict, sc: dict) -> dict:
    """episode.json 에 "shorts" 가 없을 때: 본편 장면 중 숫자가 많은 차트/숫자 카드 3개 + CTA 장면."""
    beats = [b for ch in sc["chapters"] for b in ch["beats"]]
    scored = []
    for i, b in enumerate(beats):
        kind = b["visual"].split(":", 1)[0]
        if kind not in ("chart", "stat"):
            continue
        n = len(set(re.findall(r"\d[\d,.]*", b["text"])))
        if n and nchars(b["text"]) <= 95:
            scored.append((n + (1 if kind == "chart" else 0), i, b))
    pick, used = [], set()
    for _, i, b in sorted(scored, key=lambda x: (-x[0], x[1])):
        if b["visual"] in used:
            continue
        pick.append((i, b))
        used.add(b["visual"])
        if len(pick) == 3:
            break
    th = ep.get("thumb", {})
    return {
        "auto": True,
        "title_candidates": ep.get("title_candidates", [sc.get("title", ep["topic"])]),
        "hook": [f"{th.get('line1', '')} {th.get('big', '')}".strip(), th.get("line2", "")],
        "source_badge": ep["source"].split()[0],
        "bg": ep["outline"][0]["bg"],
        "beats": [{"text": b["text"], "visual": b["visual"]} for _, b in sorted(pick)]
        + [{"text": "자세한 이야기는 풀영상에서 숫자로 읽어 드릴게요.", "visual": pick[0][1]["visual"] if pick else "bg:b01",
            "cta": True}],
        "hashtags": ["#숫자로읽는세상", "#쇼츠"],
    }


def get_spec(ep: dict, sc: dict | None) -> dict:
    spec = ep.get("shorts") or auto_spec(ep, sc or {"chapters": []})
    spec = {"cta_text": CTA_DEFAULT, "hook_colors": {}, "charts": {}, "next_teaser": None, **spec}
    return spec


def screen_texts(spec: dict, ep: dict) -> list[str]:
    """화면에 뜨는 차트·숫자 카드 글자 (영어·숫자 검사 대상)."""
    out = []
    for b in spec["beats"]:
        try:
            cs = resolve_visual(b["visual"], spec, ep)[1]
        except (KeyError, ValueError):
            continue                                   # 알 수 없는 장면은 validate 가 따로 잡는다
        for k, v in (cs or {}).items():
            if k in ("title", "label", "rest_label", "sub", "value", "text", "center", "rest_text", "badge") and isinstance(v, str):
                out.append(v)
        for it in (cs or {}).get("items", []):
            out += [str(it.get("label", "")), str(it.get("text", ""))]
    return out


def validate(spec: dict, ep: dict) -> list[str]:
    """사실 조작 방지·브랜드 규칙: 숫자 허용 목록, 영어 혼입, '링크', 번역투, 장면 id."""
    errs = []
    al = ep["allowed_numbers"]
    texts = [b["text"] for b in spec["beats"]] + list(spec["hook"])
    for t in texts + screen_texts(spec, ep):
        bn = bad_numbers(t, al)
        if bn:
            errs.append(f"허용 목록 밖 숫자 {bn}: {t}")
        if has_english(t):
            errs.append(f"영어 혼입: {t}")
        if "링크" in t:
            errs.append(f"'링크' 금지: {t}")
    try:
        from studio import guards
        tr = guards.translationese(*texts)
        if tr:
            errs.append(f"번역투: {tr}")
    except Exception:
        pass
    for b in spec["beats"]:
        kind, vid = b["visual"].split(":", 1)
        src = {"v": spec["charts"], "chart": ep["charts"], "stat": ep["stats"], "bg": {x["id"]: x for x in ep["backgrounds"]}}
        if kind not in src or vid not in src[kind]:
            errs.append(f"알 수 없는 장면: {b['visual']}")
    if has_english(spec["cta_text"]) or "링크" in spec["cta_text"]:
        errs.append(f"CTA 문구 규칙 위반: {spec['cta_text']}")
    t = spec.get("next_teaser")
    if t:
        if len(t) > TEASER_MAX_CHARS:
            errs.append(f"다음 편 예고 {TEASER_MAX_CHARS}자 초과: {t}")
        if has_english(t):
            errs.append(f"영어 혼입: {t}")
        if "링크" in t:
            errs.append(f"'링크' 금지: {t}")
        bn = bad_numbers(t, al)
        if bn:
            errs.append(f"허용 목록 밖 숫자 {bn}: {t}")
    return errs


# ===================================================================== 세로 차트 카드 (1080×1920)
class VCanvas(ca.Canvas):
    def __init__(self):
        self.im = Image.new("RGBA", (SW * ca.SS, SH * ca.SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def done(self) -> Image.Image:
        return self.im.resize((SW, SH), Image.LANCZOS)


def _cue(spec: dict, cues: list[float], key: str, default: float) -> float:
    i = spec.get(key)
    return cues[i] if (i is not None and i < len(cues)) else default


def _vpanel(c: VCanvas, spec: dict, t: float) -> float:
    a = ca.ease(ca.phase(t, 0, 0.4))
    x0, y0, x1, y1 = PANEL_V
    c.rect(PANEL_V, "panel", r=36, alpha=int(225 * a))
    c.rect((x0, y0, x1, y0 + 10), "gold", r=4, alpha=int(255 * a))
    if spec.get("title"):
        c.text((SW / 2, y0 + 80), spec["title"], 56, anchor="mm", alpha=255 * a)
    if spec.get("note"):
        c.text((SW / 2, y1 - 38), spec["note"], 27, fill="muted", weight="regular", anchor="mm",
               alpha=255 * ca.ease(ca.phase(t, 1.0, 0.6)))
    return a


def _vbadge(c: VCanvas, xy, text: str, t: float, at: float, size: int = 52, fill: str = "coral") -> None:
    b = ca.ease_back(ca.phase(t, at, 0.5))
    if b > 0:
        c.badge(xy, text, size=int(size * max(0.6, b)), fill=fill, alpha=int(255 * ca.clamp(b * 1.6)))


def draw_versus(c: VCanvas, s: dict, t: float, cues: list[float]) -> None:
    """세로 막대 2개 비교 + 배수 배지. 막대 k 는 내레이션 k 번째 문장 시작에 자란다."""
    _vpanel(c, s, t)
    items = s["items"]
    vmax = max(i["value"] for i in items)
    base, hmax, bw = 1265, 500, 270
    xs = [300, 780] if len(items) == 2 else [SW * (k + 1) / (len(items) + 1) for k in range(len(items))]
    c.line([(110, base), (970, base)], "grid", 4, alpha=int(255 * ca.ease(ca.phase(t, 0.1, 0.4))))
    for k, (it, x) in enumerate(zip(items, xs)):
        st = (cues[k] if k < len(cues) else 0.4 + 1.2 * k) + 0.15
        g = ca.ease(ca.phase(t, st, 1.2))
        h = hmax * it["value"] / vmax * g
        col = it.get("color", "gold")
        c.rect((x - bw / 2, base - max(h, 3), x + bw / 2, base), col, r=18, alpha=int(255 * min(1, g * 4)))
        a = 255 * ca.ease(ca.phase(t, st, 0.4))
        c.text((x, base + 34), it["label"], 50, fill="white", anchor="ma", alpha=a)
        c.text((x, base - h - 26), ca.count_text(it["text"], g), 92, fill=col, weight="black", anchor="ms", alpha=a, stroke=2)
    if s.get("badge"):
        _vbadge(c, (xs[0], 830), s["badge"], t, _cue(s, cues, "badge_cue", 3.0), size=64)


def draw_vdonut(c: VCanvas, s: dict, t: float, cues: list[float]) -> None:
    _vpanel(c, s, t)
    cx, cy, r, w = SW / 2, 880, 225, 92
    a = 255 * ca.ease(ca.phase(t, 0.15, 0.4))
    c.arc((cx, cy), r, -90, 270, "navy2", w, alpha=int(a))
    g = ca.ease(ca.phase(t, 0.3, 1.8))
    c.arc((cx, cy), r, -90, -90 + 360 * s["value"] / 100 * g, "gold", w)
    rest = ca.ease(ca.phase(t, 1.5, 0.9))
    a0 = -90 + 360 * s["value"] / 100 + 1.5
    c.arc((cx, cy), r, a0, a0 + (360 * (100 - s["value"]) / 100 - 3) * rest, "muted", w)
    c.text((cx, cy + 4), ca.count_text(s["center"], g), 120, fill="gold", weight="black", anchor="mm", alpha=a)
    a1 = 255 * ca.ease(ca.phase(t, 0.8, 0.5))
    c.circle((250, 1185), 18, "gold", alpha=int(a1))
    c.text((285, 1185), s["label"], 48, anchor="lm", alpha=a1)
    c.text((900, 1185), ca.count_text(s["center"], g), 60, fill="gold", weight="black", anchor="rm", alpha=a1)
    a2 = 255 * ca.ease(ca.phase(t, 1.6, 0.5))
    c.circle((250, 1260), 18, "muted", alpha=int(a2))
    c.text((285, 1260), s["rest_label"], 48, anchor="lm", alpha=a2)
    c.text((900, 1260), s["rest_text"], 60, fill="white", weight="black", anchor="rm", alpha=a2)
    if s.get("badge"):
        _vbadge(c, (SW / 2, 1338), s["badge"], t, _cue(s, cues, "badge_cue", 2.4), size=40)


def draw_vwaffle(c: VCanvas, s: dict, t: float, cues: list[float]) -> None:
    _vpanel(c, s, t)
    cell, gap = 56, 8
    gw = 10 * cell + 9 * gap
    gx, gy = (SW - gw) / 2, 640
    a = 255 * ca.ease(ca.phase(t, 0.15, 0.4))
    g = ca.ease(ca.phase(t, 0.4, 1.8))
    filled = int(round(s["value"] * g))
    for k in range(100):
        row, col = divmod(k, 10)
        x, y = gx + col * (cell + gap), gy + row * (cell + gap)
        if k < filled:
            c.rect((x, y, x + cell, y + cell), "gold", r=8)
        else:
            c.rect((x, y, x + cell, y + cell), "navy2", r=8, alpha=int(a), outline="grid", width=1)
    a1 = 255 * ca.ease(ca.phase(t, 0.9, 0.5))
    c.text((SW / 2, 1300), s["label"], 50, fill="gold", weight="black", anchor="mm", alpha=a1)
    a2 = 255 * ca.ease(ca.phase(t, _cue(s, cues, "rest_cue", 2.0), 0.5))
    c.text((SW / 2, 1362), s["rest_label"], 40, fill="white", anchor="mm", alpha=a2)


def draw_vstat(c: VCanvas, s: dict, t: float, cues: list[float]) -> None:
    a = ca.ease(ca.phase(t, 0, 0.4))
    x0, y0, x1, y1 = PANEL_V
    box = (x0, y0 + 120, x1, y1 - 120)
    c.rect(box, "panel", r=36, alpha=int(225 * a))
    c.rect((box[0], box[1], box[2], box[1] + 10), "gold", r=4, alpha=int(255 * a))
    c.text((SW / 2, box[1] + 120), s["label"], 50, fill="muted", anchor="mm", alpha=255 * a)
    g = ca.ease(ca.phase(t, 0.2, 1.3))
    pop = ca.ease_back(ca.phase(t, 0.2, 0.6))
    c.text((SW / 2, (box[1] + box[3]) / 2 + 10), ca.count_text(s["value"], g), int(200 * (0.85 + 0.15 * pop)),
           fill="gold", weight="black", anchor="mm", alpha=255 * a)
    c.text((SW / 2, box[3] - 120), s.get("sub", ""), 50, fill="white", anchor="mm",
           alpha=255 * ca.ease(ca.phase(t, 1.2, 0.5)))


VDRAW = {"versus": draw_versus, "donut": draw_vdonut, "waffle": draw_vwaffle, "stat": draw_vstat}


def reframe_layer(spec: dict, t: float) -> Image.Image:
    """세로형이 없는 본편 차트(stack_bar·hbar·line·ratio_bars·gauge): 16:9 레이어에서 패널만 잘라 중앙 50% 에 맞춘다."""
    L = ca.layer(spec, t).crop(ca.PANEL)
    pw = PANEL_V[2] - PANEL_V[0]
    L = L.resize((pw, int(L.height * pw / L.width)), Image.LANCZOS)
    out = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    out.alpha_composite(L, (PANEL_V[0], int((MID[0] + MID[1]) / 2 - L.height / 2)))
    return out


def vlayer(spec: dict, t: float, cues: list[float]) -> Image.Image:
    kind = spec.get("type", "stat")
    if kind in VDRAW:
        c = VCanvas()
        VDRAW[kind](c, spec, t, cues)
        return c.done()
    return reframe_layer(spec, t)


def anim_end(spec: dict, cues: list[float]) -> float:
    last = max([_cue(spec, cues, k, 0) for k in ("badge_cue", "rest_cue")] + [cues[min(1, len(cues) - 1)] if cues else 0])
    return max(ca.ANIM_END, last + 1.3)


# ===================================================================== 글자 레이어 (훅 · 자막 · CTA)
def rich_segments(line: str, colors: dict[str, str], default: str = "white") -> list[tuple[str, str]]:
    """숫자 토큰은 골드(또는 hook_colors 지정 색), 나머지는 기본색."""
    out, pos = [], 0
    for m in NUM_TOKEN.finditer(line):
        if m.start() > pos:
            out.append((line[pos:m.start()], default))
        tok = m.group(0)
        out.append((tok, colors.get(tok.rstrip("↑"), colors.get(tok, "gold"))))
        pos = m.end()
    if pos < len(line):
        out.append((line[pos:], default))
    return out


def draw_rich(d: ImageDraw.ImageDraw, cx: float, cy: float, line: str, f: ImageFont.FreeTypeFont, colors: dict,
              stroke: int, alpha: int = 255, max_w: float | None = None) -> None:
    segs = rich_segments(line, colors)
    tw = sum(d.textlength(s, font=f) for s, _ in segs)
    x = cx - tw / 2
    for s, col in segs:
        d.text((x, cy), s, font=f, fill=(*color(col), alpha), anchor="lm", stroke_width=stroke, stroke_fill=(0, 0, 0, alpha))
        x += d.textlength(s, font=f)


def fit_font(text: str, size: int, weight: str, max_w: float) -> ImageFont.FreeTypeFont:
    d = ImageDraw.Draw(Image.new("L", (8, 8)))
    while size > 40 and d.textlength(text, font=font(size, weight)) > max_w:
        size -= 4
    return font(size, weight)


def top_layer(spec: dict, p: float) -> Image.Image:
    """상단 25%: 시리즈 이름 + 출처 배지 + 훅 2줄. p = 등장 진행도 (0→1, 한 번 튀고 멈춤)."""
    im = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    a = int(255 * ca.clamp(p * 2))
    d.rectangle((60, 92, 68, 132), fill=(*PAL["gold"], a))
    d.text((84, 112), "숫자로 읽는 세상", font=font(38, "bold"), fill=(*PAL["gold"], a), anchor="lm",
           stroke_width=2, stroke_fill=(0, 0, 0, a))
    src = f"출처 · {spec['source_badge']}"
    fb = font(32, "bold")
    tw = d.textlength(src, font=fb)
    d.rounded_rectangle((SW - 60 - tw - 44, 86, SW - 60, 138), radius=26, fill=(*PAL["navy2"], int(a * 0.92)),
                        outline=(*PAL["gold"], a), width=3)
    d.text((SW - 60 - 22 - tw, 112), src, font=fb, fill=(*PAL["white"], a), anchor="lm")
    for i, line in enumerate(spec["hook"][:2]):
        q = ca.ease_back(ca.phase(p, 0.1 + 0.25 * i, 0.6))
        if q <= 0:
            continue
        f = fit_font(line, int(104 * (0.55 + 0.45 * q)), "black", SW - 100)
        draw_rich(d, SW / 2, 255 + 130 * i, line, f, spec["hook_colors"], stroke=9, alpha=int(255 * ca.clamp(q * 1.5)))
    return im


_SUBC: dict = {}


def sub_layer(text: str) -> Image.Image:
    if text not in _SUBC:
        lines = text.split("\n")
        im = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        f = font(SUB_SIZE, "bold")
        lh = int(SUB_SIZE * 1.3)
        y0 = SUB_Y - lh * (len(lines) - 1) / 2
        for i, ln in enumerate(lines):
            draw_rich(d, SW / 2, y0 + lh * i, ln, f, {}, stroke=7)
        _SUBC[text] = im
    return _SUBC[text]


def _emoji(size: int) -> ImageFont.FreeTypeFont | None:
    p = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "seguiemj.ttf"
    return ImageFont.truetype(str(p), size) if p.exists() else None


CTA_SIZE, CTA_SIZE_MIN = 58, 30


def cta_size_for(text: str, draw) -> int:
    """CTA 글자 크기 — 알약이 화면 밖으로 잘리지 않게 글자를 줄인다 (작업 지시서 #174).

    기존에는 58px 고정이라 긴 CTA("…받아보실 수 있습니다")가 좌우로 잘렸다(161·172번 실측).
    """
    body = text.replace("👇", "").strip()
    emo_w = 76 if "👇" in text else 0
    size = CTA_SIZE
    while size > CTA_SIZE_MIN:
        if draw.textlength(body, font=font(size, "black")) + emo_w <= SW - 88:
            return size
        size -= 2
    return CTA_SIZE_MIN


def cta_layer(text: str, t: float) -> Image.Image:
    """흰 알약 + 검정 글자, 아래에서 올라오며 등장, 👇 는 두 번만 콕콕 (BRAND §5)."""
    im = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    a = ca.ease(t / 0.35)
    y = CTA_Y + 60 * (1 - a)
    emo = "👇" if "👇" in text else ""
    body = text.replace("👇", "").strip()
    size = cta_size_for(text, d)
    f = font(size, "black")
    ef = _emoji(size) if emo else None
    tw = d.textlength(body, font=f) + (76 if emo else 0)
    x0 = SW / 2 - tw / 2 - 44
    d.rounded_rectangle((x0 + 6, y - 52 + 10, SW - x0 + 6, y + 52 + 10), radius=52, fill=(0, 0, 0, int(85 * a)))
    d.rounded_rectangle((x0, y - 52, SW - x0, y + 52), radius=52, fill=(255, 255, 255, int(255 * a)))
    d.text((x0 + 44, y), body, font=f, fill=(*PAL["ink"], int(255 * a)), anchor="lm")
    if emo:
        bob = sum(14 * math.sin(math.pi * ca.clamp((t - s) / 0.3)) for s in (0.5, 0.95))   # 두 번만
        ex, ey = x0 + 44 + d.textlength(body, font=f) + 12, y + bob
        if ef:
            e = Image.new("RGBA", (90, 90), (0, 0, 0, 0))
            ImageDraw.Draw(e).text((45, 45), emo, font=ef, embedded_color=True, anchor="mm")
            if a < 1:
                e.putalpha(Image.eval(e.getchannel("A"), lambda v: int(v * a)))
            im.alpha_composite(e, (int(ex), int(ey - 45)))
        else:
            d.polygon([(ex, ey - 16), (ex + 44, ey - 16), (ex + 22, ey + 22)], fill=(*PAL["coral"], int(255 * a)))
    return im


def teaser_layer(text: str, t: float) -> Image.Image:
    """CTA 알약 위 남색 반투명 띠 + 골드 한 줄 (#198). 폭을 넘으면 글자를 줄인다(잘림 금지)."""
    im = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    a = ca.ease(t / 0.28)
    y = TEASER_Y + 16 * (1 - a)
    size = TEASER_SIZE
    while size > 12 and d.textlength(text, font=font(size, "bold")) > SW - 160:
        size -= 2
    f = font(size, "bold")
    half = d.textlength(text, font=f) / 2 + 30
    d.rounded_rectangle((SW / 2 - half, y - 22, SW / 2 + half, y + 22), radius=22, fill=(*PAL["navy"], int(220 * a)))
    d.text((SW / 2, y), text, font=f, fill=(*PAL["gold"], int(255 * a)), anchor="mm")
    return im


def teaser_for(text: str | None, total: float) -> str | None:
    if text and total > TEASER_LIMIT_SEC:
        log(f"다음 편 예고 생략: 총 길이 {total:.1f}초 > {TEASER_LIMIT_SEC:.0f}초")
        return None
    return text or None


# ===================================================================== 배경 (FLUX 16:9 → 9:16)
def vbg(path: Path) -> Image.Image:
    """가운데 608×1080 을 잘라 1080×1920 으로 키우고 흐림+어둡게+네이비 톤 + 위·아래 글자 띠 어둡게."""
    im = Image.open(path).convert("RGB")
    w, h = im.size
    cw = int(h * SW / SH)
    im = im.crop(((w - cw) // 2, 0, (w - cw) // 2 + cw, h)).resize((SW, SH), Image.LANCZOS).filter(ImageFilter.GaussianBlur(6))
    a = np.asarray(im).astype(np.float32) * 0.62 + np.array(PAL["navy"], np.float32) * 0.38
    yy = np.linspace(0, 1, SH)[:, None, None]
    shade = 1 - 0.55 * np.clip((0.27 - yy) / 0.27, 0, 1) - 0.6 * np.clip((yy - 0.74) / 0.26, 0, 1)
    return Image.fromarray(np.clip(a * shade, 0, 255).astype(np.uint8), "RGB")


def kenburns_v(im: Image.Image, p: float, zin: bool) -> Image.Image:
    z = 1.0 + 0.05 * (p if zin else 1 - p)
    hw, hh = SW / (2 * z), SH / (2 * z)
    return im.transform((SW, SH), Image.AFFINE, (1 / z, 0, SW / 2 - hw, 0, 1 / z, SH / 2 - hh), resample=Image.BILINEAR)


# ===================================================================== 타임라인
def resolve_visual(visual: str, spec: dict, ep: dict) -> tuple[str, dict | None, str]:
    """→ (종류, 차트 spec, 배경 id)"""
    kind, vid = visual.split(":", 1)
    if kind == "v":
        sp = spec["charts"][vid]
        return "chart", sp, sp.get("bg", spec.get("bg", "b01"))
    if kind == "chart":
        return "chart", ep["charts"][vid], spec.get("bg", "b01")
    if kind == "stat":
        st = ep["stats"][vid]
        return "chart", {**st, "type": "stat"}, st.get("bg", spec.get("bg", "b01"))
    return "bg", None, vid


def plan(spec: dict, ep: dict, beats: list[dict]) -> dict:
    """beats 에 audio_sec·sentences 가 채워져 있어야 한다. 장면 길이 = 말 + 여백, 같은 차트가 이어지면 한 번만 그린다."""
    t, segs = 0.0, []
    for i, b in enumerate(beats):
        dur = LEAD + b["audio_sec"] + PAD + (TAIL - PAD if i == len(beats) - 1 else 0)
        kind, cs, bg = resolve_visual(b["visual"], spec, ep)
        subs = [(c, t + LEAD + s, t + LEAD + e) for c, s, e in _legacy('time_chunks')(b["text"], b["sentences"], b["audio_sec"], SUB_LINE)]
        sent_starts = [t + LEAD + a for a, _ in b["sentences"]] or [t + LEAD]
        if segs and segs[-1]["visual"] == b["visual"]:
            run = segs[-1]
            run["end"] = t + dur
            run["cues"] += [s - run["start"] for s in sent_starts]
        else:
            segs.append({"visual": b["visual"], "kind": kind, "spec": cs, "bg": bg, "start": t, "end": t + dur,
                         "cues": [s - t for s in sent_starts]})
        b.update(start=t, dur=dur, subs=subs)
        t += dur
    total = round(t * FPS) / FPS
    segs[-1]["end"] = total
    subs = [s for b in beats for s in b["subs"]]
    for k in range(len(subs) - 1):                       # 다음 자막과 겹치지 않게
        if subs[k][2] > subs[k + 1][1] - 0.02:
            subs[k] = (subs[k][0], subs[k][1], subs[k + 1][1] - 0.02)
    subs[-1] = (subs[-1][0], subs[-1][1], min(subs[-1][2], total - 0.05))
    return {"segs": segs, "subs": subs, "total": total, "cta_start": total - CTA_SEC, "beats": beats,
            "teaser_sec": TEASER_SEC if spec.get("next_teaser") and total <= TEASER_LIMIT_SEC else 0}


def sfx_events(pl: dict, narration: Path) -> list[dict]:
    """훅 pop(0초) · 배지 ding · 큰 전환 whoosh(1회) · CTA pop. 최대 6개, 1.2초 간격, earshot 으로 말소리 피하기."""
    from studio.pipeline import sfx
    ev = [{"kind": "pop", "t": 0.03, "why": "hook", "prio": 0}]
    for sg in pl["segs"]:
        sp = sg["spec"] or {}
        if sp.get("badge") and sg["kind"] == "chart":
            k = sp.get("badge_cue")
            rel = sg["cues"][k] if (k is not None and k < len(sg["cues"])) else (3.0 if sp.get("type") == "versus" else 2.4)
            ev.append({"kind": "ding", "t": round(sg["start"] + rel, 3), "why": "number", "prio": 1})
    ev.append({"kind": "pop", "t": round(pl["cta_start"], 3), "why": "cta", "prio": 1})
    if len(pl["segs"]) >= 3:                              # 가운데쯤의 차트 전환 한 번만 whoosh
        mid = pl["segs"][len(pl["segs"]) // 2]
        ev.append({"kind": "whoosh", "t": round(max(0, mid["start"] - 0.12), 3), "why": "transition", "prio": 3})
    mask = sfx.speech_mask(narration)
    if mask:
        scores, hop = mask
        for e in ev:
            if e["why"] == "transition":
                e["t"] = sfx.nudge(scores, hop, e["t"], sfx.LENGTH["whoosh"] * 0.6, -0.3, 0.15, pl["total"])
    chosen: list[dict] = []
    for e in sorted(ev, key=lambda x: (x["prio"], x["t"])):
        if len(chosen) >= 6 or e["t"] > pl["total"] - 0.2:
            continue
        if any(abs(e["t"] - c["t"]) < 1.2 for c in chosen):
            continue
        chosen.append(e)
    gains = sfx.DEFAULTS["gains"]
    return [{**e, "gain_db": sfx.clamp_gain(gains[e["kind"]]), "src": str(sfx.ensure_sfx(e["kind"])), "vad": bool(mask)}
            for e in sorted(chosen, key=lambda x: x["t"])]


# ===================================================================== 프레임
class Frames:
    def __init__(self, pl: dict, spec: dict, bgs: dict[str, Path]):
        self.pl, self.spec = pl, spec
        self.bg = {k: vbg(Path(p)) for k, p in bgs.items() if any(s["bg"] == k for s in pl["segs"])}
        self.top_final = top_layer(spec, 1.0)
        self.final: dict[int, Image.Image] = {}
        self.teaser = teaser_for(spec.get("next_teaser"), pl["total"])

    def chart(self, i: int, sg: dict, t: float) -> Image.Image | None:
        if sg["kind"] != "chart":
            return None
        if t >= anim_end(sg["spec"], sg["cues"]):
            if i not in self.final:
                self.final[i] = vlayer(sg["spec"], 99.0, sg["cues"])
            return self.final[i]
        return vlayer(sg["spec"], t, sg["cues"])

    def at(self, T: float) -> Image.Image:
        pl = self.pl
        i, sg = next((k, s) for k, s in enumerate(pl["segs"]) if s["start"] <= T < s["end"] or k == len(pl["segs"]) - 1)
        t = T - sg["start"]
        fr = kenburns_v(self.bg[sg["bg"]], t / max(0.1, sg["end"] - sg["start"]), i % 2 == 0).convert("RGBA")
        L = self.chart(i, sg, t)
        if L is not None:
            fr.alpha_composite(L)
        fr.alpha_composite(self.top_final if T >= 1.2 else top_layer(self.spec, T / 1.0))
        teasing = self.teaser is not None and T >= pl["cta_start"]
        for txt, s, e in pl["subs"]:
            if s <= T < e:
                layer = sub_layer(txt)
                if teasing and "\n" in txt:            # 두 줄 자막은 예고 줄과 겹치지 않게 올린다
                    up = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
                    up.paste(layer, (0, -int(SUB_SIZE * 1.3) // 2))
                    layer = up
                fr.alpha_composite(layer)
                break
        if T >= pl["cta_start"]:
            if teasing:
                fr.alpha_composite(teaser_layer(self.teaser, T - pl["cta_start"]))
            fr.alpha_composite(cta_layer(self.spec["cta_text"], T - pl["cta_start"]))
        if T < 0.12:                                   # 첫 프레임 검은 화면 방지 + 짧은 페이드 인
            fr = Image.blend(Image.new("RGBA", (SW, SH), (*PAL["navy"], 255)), fr, 0.4 + 0.6 * T / 0.12)
        return fr


# ===================================================================== 오디오
def tts(beats: list[dict], d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    jobs = []
    for i, b in enumerate(beats):
        key = hashlib.sha1(f"{_legacy('VOICE')}|{RATE}|{tts_text(b['text'])}".encode()).hexdigest()[:10]
        b["wav"], b["meta"] = str(d / f"s{i:02d}_{key}.wav"), str(d / f"s{i:02d}_{key}.json")
        if not Path(b["wav"]).exists():
            jobs.append(b)

    async def go():
        sem = asyncio.Semaphore(4)
        res = await asyncio.gather(*[_legacy('_tts_one')(b["text"], Path(b["wav"]).with_suffix(".mp3"), sem, rate=RATE) for b in jobs])
        for b, sents in zip(jobs, res):
            Path(b["meta"]).write_text(json.dumps({"sentences": sents}), encoding="utf-8")
    if jobs:
        log(f"edge-tts {_legacy('VOICE')} {RATE} {len(jobs)}개 합성")
        asyncio.run(go())
        for b in jobs:
            mp3 = Path(b["wav"]).with_suffix(".mp3")
            lr.run([ffmpeg_bin(), "-hide_banner", "-y", "-i", str(mp3), "-ac", "1", "-ar", str(_legacy('SR')), b["wav"]])
            mp3.unlink()
    for b in beats:
        with wave.open(b["wav"]) as w:
            b["audio_sec"] = w.getnframes() / w.getframerate()
        b["sentences"] = json.loads(Path(b["meta"]).read_text(encoding="utf-8"))["sentences"]


def narration(pl: dict, out: Path) -> Path:
    n = int(round(pl["total"] * _legacy('SR')))
    nar = np.zeros(n + _legacy('SR'), np.float32)
    for b in pl["beats"]:
        with wave.open(b["wav"]) as w:
            a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        st = int(round((b["start"] + LEAD) * _legacy('SR')))
        nar[st:st + len(a)] += a
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(_legacy('SR'))
        w.writeframes((np.clip(nar[:n], -1, 1) * 32767).astype(np.int16).tobytes())
    return out


def bgm_source(ep_wd: Path, sd: Path) -> tuple[Path, float]:
    """본편 BGM 을 그대로 잘라 쓴다 (같은 분위기). 없으면 1분짜리 합성."""
    have = sorted(ep_wd.glob("bgm_*min.mp3"))
    if have:
        return have[0], 45.0
    out = sd / "bgm_1min.mp3"
    if not out.exists():
        log("로파이 BGM 합성 (1분)")
        lr.run([sys.executable, str(ROOT / "cozy_lofi" / "audio" / "make_lofi_bgm.py"), "--minutes", "1",
                "--seed", "2612", "--bpm", "70", "--no-drums", "--rain", "0", "--fire", "0", "--vinyl", "0.35",
                "--lufs", "-16", "--out", str(out)])
    return out, 0.0


def mix(pl: dict, nar: Path, bgm: tuple[Path, float], events: list[dict], out: Path) -> Path:
    total = pl["total"]
    args = [ffmpeg_bin(), "-hide_banner", "-y", "-i", str(nar), "-ss", f"{bgm[1]:.2f}", "-stream_loop", "-1", "-i", str(bgm[0])]
    fc = [f"[1:a]aresample={_legacy('SR')},aformat=channel_layouts=stereo,atrim=0:{total:.3f},volume={BGM_GAIN},"
          f"afade=t=in:d=1,afade=t=out:st={max(0, total - 2.5):.3f}:d=2.5[bg]",
          "[0:a]aformat=channel_layouts=stereo,asplit=2[v][sc]",
          "[bg][sc]sidechaincompress=threshold=0.02:ratio=4:attack=60:release=600:makeup=1[duck]"]
    labels = ["[v]", "[duck]"]
    for k, e in enumerate(events):
        args += ["-i", e["src"]]
        ms = int(round(e["t"] * 1000))
        fc.append(f"[{k + 2}:a]aresample={_legacy('SR')},aformat=channel_layouts=stereo,adelay={ms}|{ms},volume={e['gain_db']}dB[s{k}]")
        labels.append(f"[s{k}]")
    fc.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[out]")
    lr.run(args + ["-filter_complex", ";".join(fc), "-map", "[out]", "-ar", str(_legacy('SR')), "-c:a", "pcm_s16le", str(out)])
    return out


# ===================================================================== 메타 (제목·설명·해시태그·본편 연결)
def pick_title(cands: list[str]) -> tuple[str, list]:
    try:
        from studio import guards
        return guards.pick_title(cands)
    except Exception:
        return cands[0], []


def write_meta(spec: dict, ep: dict, sc: dict | None, pl: dict, out: Path) -> str:
    title, scores = pick_title(spec["title_candidates"])
    title = spec.get("title") or title             # 주문서에 "title" 이 있으면 그것으로 고정
    tags = spec.get("hashtags", ["#숫자로읽는세상"])
    long_title = (sc or {}).get("title") or ep["title_candidates"][0]
    lines = [
        f"[제목] {title}", "",
        "[제목 후보 점수]", *[f"  {s:.1f}  {t}" for s, t in scores], "",
        "[설명]",
        f"{ep['series']} — {spec['hook'][0]} {spec['hook'][1]}".strip(),
        "",
        *[b["text"] for b in spec["beats"] if not b.get("cta")],
        "",
        f"▶ 풀영상: 「{long_title}」",
        "   숫자 뒤의 이야기 15분 풀버전은 이 쇼츠 아래 '관련 동영상'에서 바로 볼 수 있어요.",
        f"출처: {ep['source']}",
        "※ 투자 권유가 아닌 통계 해설 영상입니다.", "",
        " ".join(tags), "",
        "[본편 연결 안내 — 업로드할 때]",
        "1. 본편(16:9)을 먼저 올린다.",
        "2. 이 쇼츠를 올릴 때 '관련 동영상'에 본편을 고른다 (화면 하단 CTA '풀영상은 관련 동영상 👇' 과 짝).",
        "3. 고정댓글: 「풀영상은 위 '관련 동영상'을 눌러 주세요. 통계 원문 출처는 설명란에 있어요」",
        f"4. 길이 {pl['total']:.1f}초 · 1080×1920 30fps · 자막 번인(별도 .srt 도 함께 있음)",
    ]
    text = "\n".join(lines) + "\n"
    out.write_text(text, encoding="utf-8")
    return title


def write_srt(pl: dict, out: Path) -> None:
    out.write_text("\n".join(f"{i}\n{_legacy('fmt_srt')(s)} --> {_legacy('fmt_srt')(e)}\n{t}\n" for i, (t, s, e) in enumerate(pl["subs"], 1)),
                   encoding="utf-8-sig")


# ===================================================================== 렌더
def verify(path: Path) -> dict:
    v = _legacy('probe')(path, "stream=codec_type,width,height,r_frame_rate").split()
    dur = float(_legacy('probe')(path))
    return {"duration_sec": round(dur, 2), "streams": v,
            "ok": "1080" in v and "1920" in v and "30/1" in v and "audio" in v and MIN_SEC <= dur <= MAX_SEC}


def prefix_of(ep_id: str) -> str:
    return "_".join(ep_id.split("_")[:2])


def publish(ep_id: str, sd: Path) -> list[Path]:
    q = find_queue()
    if not q:
        log("shorts-queue 폴더를 찾지 못해 복사를 건너뜁니다.")
        return []
    r = q / "rendered"
    r.mkdir(exist_ok=True)
    px = prefix_of(ep_id)
    out = []
    for a, b in [(sd / "shorts.mp4", r / f"{px}_shorts.mp4"), (sd / "meta.txt", r / f"{px}_shorts_meta.txt"),
                 (sd / "shorts.srt", r / f"{px}_shorts.srt")]:
        tmp = b.with_name(b.name + ".part")
        shutil.copyfile(a, tmp)
        os.replace(tmp, b)
        out.append(b)
        log(f"publish {b}")
    return out


def prepare(ep_id: str) -> tuple[dict, dict, dict | None, Path, dict]:
    ep = load_episode(ep_id)
    try:
        sc = load_script(ep_id)
    except FileNotFoundError:
        sc = None
    spec = get_spec(ep, sc)
    errs = validate(spec, ep)
    if errs:
        raise ValueError("쇼츠 주문서 규칙 위반:\n  " + "\n  ".join(errs))
    sd = work_dir(ep_id) / "shorts"
    sd.mkdir(parents=True, exist_ok=True)
    bgs = _legacy('stage_bg')(ep, work_dir(ep_id))
    beats = [dict(b) for b in spec["beats"]]
    tts(beats, sd / "tts")
    pl = plan(spec, ep, beats)
    return ep, spec, sc, sd, {"pl": pl, "bgs": bgs}


def render(ep_id: str, do_publish: bool = True) -> dict:
    t0 = time.time()
    ep, spec, sc, sd, ctx = prepare(ep_id)
    pl, bgs = ctx["pl"], ctx["bgs"]
    log(f"장면 {len(pl['beats'])}개 · 차트 {len(pl['segs'])}개 · 자막 {len(pl['subs'])}개 · 길이 {pl['total']:.1f}초"
        + (" (자동 선택)" if spec.get("auto") else ""))
    if not (MIN_SEC <= pl["total"] <= MAX_SEC):
        log(f"경고: 길이 {pl['total']:.1f}초가 {MIN_SEC:.0f}~{MAX_SEC:.0f}초 밖입니다 — 쇼츠 대본(beats)을 조정하세요.")
    nar = narration(pl, sd / "narration.wav")
    events = sfx_events(pl, nar)
    log("효과음 " + ", ".join(f"{e['kind']}@{e['t']:.2f}s({e['gain_db']:.0f}dB)" for e in events))
    audio = mix(pl, nar, bgm_source(work_dir(ep_id), sd), events, sd / "mix.wav")

    venc = (["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "10M", "-maxrate", "16M",
             "-bufsize", "20M", "-g", "60", "-bf", "2"] if _legacy('has_nvenc')()
            else ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-g", "60"])
    out = sd / "shorts.mp4"
    tmp = sd / "shorts.tmp.mp4"
    nf = int(round(pl["total"] * FPS))
    p = subprocess.Popen([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-y",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{SW}x{SH}", "-r", str(FPS), "-i", "-",
                          "-i", str(audio), "-map", "0:v", "-map", "1:a", *venc, "-pix_fmt", "yuv420p", "-r", str(FPS),
                          "-c:a", "aac", "-b:a", "192k", "-ar", str(_legacy('SR')), "-shortest", "-movflags", "+faststart",
                          "-metadata", f"title={spec.get('title') or spec['title_candidates'][0]}",
                          "-metadata", "comment=숫자로 읽는 세상 · stats_longform shorts", str(tmp)], stdin=subprocess.PIPE)
    fr = Frames(pl, spec, bgs)
    for i in range(nf):
        p.stdin.write(fr.at(i / FPS).convert("RGB").tobytes())
        if i and i % 300 == 0:
            log(f"프레임 {i}/{nf} ({time.time() - t0:.0f}s)")
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("쇼츠 인코딩 실패")
    os.replace(tmp, out)
    write_srt(pl, sd / "shorts.srt")
    title = write_meta(spec, ep, sc, pl, sd / "meta.txt")
    fr.at(min(pl["total"] - 0.5, pl["cta_start"] + 1.0)).convert("RGB").save(sd / "preview_cta.png")
    fr.at(min(8.0, pl["total"] / 3)).convert("RGB").save(sd / "preview_mid.png")
    vrep = {"status": "skipped"}
    try:
        from stats_longform.shorts_issue_json import precheck_and_lock
        # SRT 파일을 다시 읽으면 두 줄 자막이 한 줄로 합쳐져 폭 오탐이 난다 → 같은 내용을 목록으로 넘긴다
        cues = [{"text": t, "start": s, "end": e} for t, s, e in pl["subs"]]
        vrep = precheck_and_lock(out, lambda vpc: vpc.shots_from_segs(pl["segs"]), cues, sd, log)
    except Exception as e:  # noqa: BLE001 — 검사 때문에 렌더를 깨지 않는다
        log(f"영상 선검증 건너뜀: {e}")
    rep = {"ep": ep_id, "title": title, "verify": verify(out), "sfx": events, "auto": bool(spec.get("auto")),
           "video_precheck": vrep,
           "subs": {"count": len(pl["subs"]),
                    "max_line_chars": max(nchars(l) for t, _, _ in pl["subs"] for l in t.split("\n")),
                    "over_cps12": sum(1 for t, s, e in pl["subs"] if nchars(t) / max(0.01, e - s) > 12.0)}}
    if do_publish:
        rep["published"] = [str(x) for x in publish(ep_id, sd)]
    rep["elapsed_sec"] = round(time.time() - t0, 1)
    (sd / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"완료 {out} {rep['verify']} 자막 {rep['subs']} ({rep['elapsed_sec']}s)")
    return rep


def main() -> None:
    print("[DEPRECATED] shorts_render 는 실행 불가 경로입니다 — stats_longform.shorts_issue_json / shorts_02 "
          "를 쓰세요. (" + DEPRECATED_REASON + ")")
    raise SystemExit(2)


if __name__ == "__main__":
    main()
