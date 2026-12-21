"""2호기 9:16 쇼츠 (30~45초) — FOMC 전 체크 포인트. 롱폼과 같은 배경·팔레트, Qwen3-TTS 소희, 마지막 3초 CTA.

  python -m stats_longform.shorts_02 [--reuse] [--no-vtuber] [--anchor {none,opening,pip}] [--anchor-loop MP4]
산출: work/stats_02/shorts/stats_02_shorts.mp4 · stats_02_shorts_meta.txt (+ rendered/)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from stats_longform import longform_render as lr  # noqa: E402
from ai_gateway import econ_voice as ev  # noqa: E402
from stats_longform.common import PAL, font, tts_speed, tts_text  # noqa: E402
from studio.tools import anchor_voice as av  # noqa: E402
from ai_gateway.voice_guard import alert, block_fallback, strict_voice, write_voice_sidecar  # noqa: E402

SW, SH, FPS = 1080, 1920, 30
ECON_ENGINE: str | None = None    # #267: 주문서 tts_engine (None → edge_sunhi)
WORK = ROOT / "work" / "stats_02" / "shorts"
LONG_BG = ROOT / "work" / "stats_02" / "bg"
EP_MODE = "02"
SRC_BADGE = "출처 · 연준·FRED"
TEASER: str | None = None      # 다음 편 예고 (#198). None 이면 기존 출력과 같다
CTA_SEC = 3.0
SUB_Y, SUB_SIZE = 1565, 78
SUB_MAXW, SUB_MAX_CHARS = 920, 20      # #222: 글자수 고정 절단 대신 어절·폭 기준
CARD = (50, 520, 1030, 880)
CAM_ZOOM = (1.015, 0.045)     # #308 컷별 Ken Burns: 컷 시작 1.015배 → 컷 끝 +4.5%
CAM_PAN_PX = 16               # #308 컷마다 좌우로 16px 팬(컷 번호 홀짝으로 방향 교대)
CARD_GROW = 0.03              # #308 카드도 컷 동안 3% 커지며 같이 움직인다
GRAIN = 3                     # #308 프레임마다 ±3 그레인 — 어두운 그라데이션 밴딩 제거 + 정지 화면 판정 방지

# (읽을 문장, 카드) — 카드: (칩, 큰 글자, 부제). 숫자는 episodes_02 의 확인된 수치뿐.
BEATS = [
    ("FOMC 결과 전에, 세 가지만 보세요.", ("미리 보기", "체크 3가지", "12월 FOMC · 기준일 2026-12-06")),
    ("하나. 12월 9일 오후 2시, 미국 동부 시간에 결정과 새 점도표가 같이 나와요.", ("체크 1", "12/9(수) 오후 2:00", "결정 + 새 점도표 동시 발표 (미 동부)")),
    ("한국 시간으로는 12월 10일 새벽 4시예요.", ("체크 1", "12/10(목) 새벽 4:00", "한국 시간")),
    ("둘. 지금 금리는 3.75퍼센트에서 4.00퍼센트예요.", ("체크 2", "3.75~4.00%", "현재 정책금리 목표 범위")),
    ("10월 표결은 10 대 2, 두 명은 인상을 원했어요.", ("체크 2", "표결 10-2", "12월에도 의견이 갈리는지")),
    ("셋. 9월 점도표 중간값은 2027년 말 4.1퍼센트예요.", ("체크 3", "4.1%", "9월 점도표 · 2027년 말 중간값")),
    ("이번에 바뀌는지, 2027년 값을 보세요.", ("체크 3", "4.1% → ?", "12월 점도표에서 달라지는지")),
    ("투자 권유가 아닌 정보 제공이고, 책임은 본인에게 있어요.", ("안내", "투자 권유 아님", "정보 제공 · 책임은 본인 · 기준일 2026-12-06")),
    ("자세한 건 풀영상에서 풀어 드릴게요.", ("출처", "연준 · FRED", "federalreserve.gov · 기준일 2026-12-06")),
]
HOOK = ["FOMC 전", "체크 3가지"]
CTA = "풀영상은 관련 동영상 👇"
TITLE = "FOMC 전 체크 포인트 3가지 | 12월 9일 결정·점도표 (2026.12.06 기준)"


def log(m): lr.log(m)


def ease(x): x = min(max(x, 0.0), 1.0); return 1 - (1 - x) ** 3


def back(x):
    x = min(max(x, 0.0), 1.0); c1 = 1.7
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def vbg(path: Path) -> Image.Image:
    im = Image.open(path).convert("RGB")
    w, h = im.size
    cw = int(h * SW / SH)
    im = im.crop(((w - cw) // 2, 0, (w - cw) // 2 + cw, h)).resize((SW, SH), Image.LANCZOS).filter(ImageFilter.GaussianBlur(5))
    a = np.asarray(im).astype(np.float32) * 0.62 + np.array(PAL["navy"], np.float32) * 0.38
    yy = np.linspace(0, 1, SH)[:, None, None]
    a *= 1 - 0.55 * np.clip((0.27 - yy) / 0.27, 0, 1) - 0.6 * np.clip((yy - 0.74) / 0.26, 0, 1)
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


def fit(text, size, weight, maxw):
    while size > 30 and font(size, weight).getlength(text) > maxw:
        size -= 4
    return font(size, weight)


def top_layer(p: float, hook: bool = True) -> Image.Image:
    """상단 레이어. hook=False 면 훅 2줄을 빼고 채널명·출처 배지만 남긴다(그래프 컷 위, #243)."""
    im = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    a = int(255 * min(1, p * 2))
    d.rectangle((60, 92, 68, 132), fill=(*PAL["gold"], a))
    d.text((84, 112), "숫자로 읽는 세상", font=font(38, "bold"), fill=(*PAL["gold"], a), anchor="lm", stroke_width=2, stroke_fill=(0, 0, 0, a))
    src = SRC_BADGE
    fb = font(32, "bold")
    tw = d.textlength(src, font=fb)
    d.rounded_rectangle((SW - 60 - tw - 44, 86, SW - 60, 138), radius=26, fill=(*PAL["navy2"], int(a * .92)), outline=(*PAL["gold"], a), width=3)
    d.text((SW - 60 - 22 - tw, 112), src, font=fb, fill=(*PAL["white"], a), anchor="lm")
    for i, line in enumerate(HOOK if hook else ()):
        q = back((p - 0.1 - 0.25 * i) / 0.6)
        if q <= 0:
            continue
        f = fit(line, int(120 * (0.55 + 0.45 * min(q, 1.1))), "black", SW - 100)
        col = PAL["gold"] if i else PAL["white"]
        d.text((SW / 2, 255 + 140 * i), line, font=f, fill=(*col, int(255 * min(1, q * 1.5))), anchor="mm", stroke_width=9, stroke_fill=(0, 0, 0, int(255 * min(1, q * 1.5))))
    return im


_CARD: dict = {}


def card_layer(card, t: float, *, grow: float = 1.0, dx: float = 0.0) -> Image.Image:
    """t = 카드 등장 후 경과 초. 팝인 후 grow·dx 만큼 계속 움직인다(#308 Ken Burns)."""
    a = ease(t / 0.3)
    s = (0.92 + 0.08 * min(back(t / 0.45), 1.05)) * grow
    key = card
    if key not in _CARD:
        chip, big, sub = card
        im = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        x0, y0, x1, y1 = CARD
        d.rounded_rectangle(CARD, 36, fill=(*PAL["panel"], 232))
        d.rectangle((x0 + 20, y0, x1 - 20, y0 + 10), fill=(*PAL["gold"], 255))
        d.text(((x0 + x1) / 2, y0 + 68), chip, font=font(46, "bold"), fill=(*PAL["gold2"], 255), anchor="mm")
        d.text(((x0 + x1) / 2, (y0 + y1) / 2 + 12), big, font=fit(big, 124, "black", x1 - x0 - 70), fill=(*PAL["gold"], 255), anchor="mm", stroke_width=3, stroke_fill=(5, 10, 25, 255))
        d.text(((x0 + x1) / 2, y1 - 62), sub, font=fit(sub, 40, "bold", x1 - x0 - 70), fill=(*PAL["white"], 255), anchor="mm")
        _CARD[key] = im
    im = _CARD[key]
    cx, cy = (CARD[0] + CARD[2]) / 2, (CARD[1] + CARD[3]) / 2
    if s != 1.0 or dx:
        w, h = int(SW * s), int(SH * s)
        sc = im.resize((w, h), Image.BILINEAR) if s != 1.0 else im
        out = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
        out.alpha_composite(sc, (int(cx - cx * s + dx), int(cy - cy * s)))
        im = out
    if a < 1:
        im = im.copy()
        im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    return im


_SUB: dict = {}


NUM_LINK = {"대", "조", "억", "만", "원", "년", "월", "일", "시", "분", "초", "개", "명", "배", "%", "퍼센트", "포인트", "달러", "엔", "위안", "톤"}


def num_atoms(words: list[str]) -> list[str]:
    """연속된 숫자 덩어리('2조 6,918억원을', '2027년 3월 19일까지', '82 대 14')를 한 어절로 묶는다(#228)."""
    has = lambda x: bool(re.search(r"\d", x))  # noqa: E731
    out, i, n = [], 0, len(words)
    while i < n:
        if not has(words[i]):
            out.append(words[i]); i += 1
            continue
        grp, i = [words[i]], i + 1
        while i < n:
            if has(words[i]):
                grp.append(words[i]); i += 1
            elif words[i] in NUM_LINK and i + 1 < n and has(words[i + 1]):
                grp += [words[i], words[i + 1]]; i += 2
            else:
                break
        out.append(" ".join(grp))
    return out


def sub_lines(text: str, *, maxw: float = SUB_MAXW, size: int = SUB_SIZE, max_chars: int = SUB_MAX_CHARS) -> list[str]:
    """자막 한 문장 → 줄 목록(#222·#228). 어절 단위로만 나누고 숫자 덩어리는 쪼개지 않는다."""
    t = re.sub(r"[\"'“”‘’]", "", text)
    words = num_atoms(t.split())
    if not words:
        return []
    f = font(size, "bold")
    w = lambda s: f.getlength(s)  # noqa: E731
    ok = lambda s: w(s) <= maxw and len(s) <= max_chars  # noqa: E731
    clean = lambda ls: [x.rstrip(".,") for x in ls if x.rstrip(".,")]  # noqa: E731
    # 공백 없는 단어가 혼자 한도를 넘을 때만 강제로 자른다(숫자 덩어리는 그대로)
    fixed = []
    for wd in words:
        while " " not in wd and not ok(wd) and len(wd) > 1:
            k = len(wd)
            while k > 1 and not ok(wd[:k]):
                k -= 1
            fixed.append(wd[:k])
            wd = wd[k:]
        fixed.append(wd)
    words = fixed
    whole = " ".join(words)
    if ok(whole):
        return clean([whole])
    best = None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        if not (ok(a) and ok(b)):
            continue
        sc = (abs(w(a) - w(b))
              + (maxw * 0.6 if len(words[i - 1]) == 1 else 0) + (maxw * 0.6 if len(words[i]) == 1 else 0)
              + (maxw * 0.5 if w(b) < maxw * 0.45 else 0))
        if best is None or sc < best[0]:
            best = (sc, [a, b])
    if best:
        return clean(best[1])
    lines, cur = [], ""
    for wd in words:
        nxt = f"{cur} {wd}".strip()
        if cur and not ok(nxt):
            lines.append(cur)
            cur = wd
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return clean(lines)


def sub_layer(line: str) -> Image.Image:
    if line not in _SUB:
        im = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        if "\n" in line:   # 마무리 블록(#228): 가장 긴 줄 기준 폰트
            longest = max(line.split("\n"), key=len)
            fo = fit(longest, SUB_SIZE, "bold", SUB_MAXW)
            d.multiline_text((SW / 2, SUB_Y), line, font=fo, fill=(255, 255, 255, 255), anchor="mm", align="center",
                             spacing=fo.size * 0.22, stroke_width=8, stroke_fill=(0, 0, 0, 255))
        else:
            d.text((SW / 2, SUB_Y), line, font=fit(line, SUB_SIZE, "bold", SUB_MAXW), fill=(255, 255, 255, 255), anchor="mm", stroke_width=8, stroke_fill=(0, 0, 0, 255))
        _SUB[line] = im
    return _SUB[line]


def cta_layer(t: float) -> Image.Image:
    from stats_longform.shorts_render import cta_layer as cl  # 같은 규칙(흰 알약+👇)
    return cl(CTA, t)


def teaser_layer(text: str, t: float) -> Image.Image:
    from stats_longform.shorts_render import teaser_layer as tl  # 같은 규칙
    return tl(text, t)


# ---------------------------------------------------------------- 음성
def _tts(items: list[dict], state: dict | None = None) -> dict:
    """#267: 기본 edge_sunhi. 주문서 tts_engine=anchor_v2 면 참조 복제(#212, 실패 시 SunHi 폴백), qwen 이면 소희."""
    eng = ECON_ENGINE or ev.ENGINE
    if eng == "edge_sunhi":
        ev.speak_many(items, order={"tts_engine": "edge_sunhi"}, log=log)
        r = {"engine": "edge_sunhi"}
    elif eng == ev.ENGINE:
        r = ev.speak_many(items, log=log)
    elif eng == "anchor_v2":
        no_fb = os.environ.get("TTS_NO_FALLBACK", "").strip() == "1" or strict_voice()      # #300·#408: 폴백 금지
        r = av.batch(items, engine="qwen",
                     fallback=(None if no_fb else (lambda it: ev.speak_many(it, log=log))), log=log)
        if r.get("engine") == "none":
            if strict_voice():
                alert(f"anchor_v2 합성 실패, 폴백 차단: {str(r.get('error'))[:200]}")
            raise RuntimeError(f"TTS 합성 실패: {r.get('error')}")
        if r.get("engine") == "fallback":
            log(f"anchor_v2 미사용({r.get('error') or r.get('reason') or '사유 없음'}) → 경제 기본 성우로 폴백")
            r = {**r, "engine": ev.ENGINE}
    elif eng == "qwen":
        r = {"engine": "qwen3_tts" if lr._tts_batch(items, "qwen") == "qwen3_tts" else "edge_sunhi"}
    else:
        raise ValueError(f"tts_engine 모름: {eng}")
    log(f"TTS 엔진: {r.get('engine')}")
    if state is not None:
        if state.get("engine") and state["engine"] != r.get("engine"):
            log(f"경고: 재합성 엔진이 달라짐({state['engine']} → {r.get('engine')}) — 속도는 첫 엔진 기준")
        else:
            state["engine"] = r.get("engine")
    return r


def cut_filter(speed: float, lead_silence: float = 0.03) -> str:
    """문장 wav 무음 트림(앞·뒤) 필터. speed 가 1.0 이 아닐 때만 atempo 를 덧붙인다. lead_silence: 앞에 남길 무음(초)."""
    f = (f"silenceremove=start_periods=1:start_threshold=-48dB:start_silence={lead_silence:g},areverse,"
         "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.05,areverse")
    return f if abs(speed - 1.0) < 1e-9 else f + f",atempo={speed:.2f}"


def _precheck_beats(items: list[dict], assemble, cues: list[dict], total: float,
                    state: dict | None = None) -> tuple[list[dict], float]:
    """작업 지시서 #184: 조립 직후 비트별 STT 검사. 실패 비트만 1회 다시 합성하고, 그래도 실패면 중단."""
    from studio.pipeline.number_ko import respace_tts_text
    from studio.tools import voice_precheck as vc
    plan = {"cuts": [{"cut": i + 1, "display": t, "spoken": items[i]["text"]} for i, (t, _) in enumerate(BEATS)]}
    # 끝의 CTA 여백(수 초 무음)은 의도한 것이라 뒤 무음은 보지 않는다
    kw = {"instruct": lr.VOICE_INSTRUCT, "work": WORK, "max_tail_silence": float("inf"),
          "critical_terms": None}
    rep = vc.precheck_voice(WORK / "narration_raw.wav", plan, **kw)
    if rep["status"] == "fail" and rep["failed"]:
        redo = []
        for n in rep["failed"]:
            it = items[n - 1]
            text = respace_tts_text(it["text"])
            if text == it["text"]:
                text = text.replace(" ", ", ", 1)
            Path(it["out"]).unlink(missing_ok=True)      # 배치 워커는 있는 파일을 건너뛴다
            redo.append({"text": text, "out": it["out"],
                         **({"emphasis_word": it["emphasis_word"]} if it.get("emphasis_word") else {})})
        log(f"발음 선검증 실패 비트 {rep['failed']} — 다시 합성")
        _tts(redo, state)
        cues, total = assemble()
        rep = vc.precheck_voice(WORK / "narration_raw.wav", plan, **kw)
    if rep["status"] == "skipped":
        log(f"경고: 발음 선검증 건너뜀 ({rep['reason']})")
    elif not rep["ok"]:
        raise RuntimeError(f"발음 선검증 실패: 컷 {rep['failed']} / {rep['reason']}")
    return cues, total


GRAPH: dict | None = None      # #243: render_all 이 넣는다. {"beat":0,"mp4":Path,"duration":2.9}
PAUSES: dict | None = None      # #222: render_all 이 주문서 값(또는 기본 리듬)을 넣는다. None 이면 예전처럼 0.28 고정
DEFAULT_PAUSES = {"base": 0.35, "sentence": 0.6, "topic": 0.8}   # #236 B 잠금: 기본 0.35 · 문장 끝 0.6 · 화제 전환 0.8
EMPHASIS: list | None = None    # #236: BEATS 와 같은 길이·순서의 컷별 강조어(없으면 None)


def set_emphasis(values, beats=None) -> list | None:
    """컷별 강조어 정규화. 문장에 없는 단어는 None 으로 낮춘다. 예외 없음."""
    try:
        if not values or not isinstance(values, (list, tuple)):
            return None
        beats = BEATS if beats is None else beats
        out = []
        for i in range(len(beats)):
            v = values[i] if i < len(values) else None
            v = v.strip() if isinstance(v, str) else None
            if v and v not in str(beats[i][0]):
                log(f"강조어 '{v}' 가 {i + 1}컷 문장에 없음 → 비강조")
                v = None
            out.append(v or None)
        return out
    except Exception:  # noqa: BLE001
        return None


def gaps_for(beats, pauses: dict | None = None) -> list[float]:
    """비트 i 뒤 쉼. 다음 비트 카드 칩이 바뀌면 topic, 같으면 sentence(기본 0.28)."""
    p = pauses or {}
    ps = p.get("sentence") or p.get("base", 0.35)
    pt = p.get("topic") or ps
    out = []
    for i in range(len(beats)):
        if i + 1 < len(beats) and beats[i + 1][1][0] != beats[i][1][0]:
            out.append(pt)
        else:
            out.append(ps)
    return out


def write_voice_meta(final, v: dict) -> None:
    """#408: 업로드 게이트가 읽는 성우 메타(<영상>.voice.json). v = make_voice 결과."""
    eng, got = ECON_ENGINE or ev.ENGINE, v.get("voice") or {}
    if eng == ev.ENGINE and got.get("engine") == "qwen3_tts_clone":
        eng = "qwen3_tts_clone"
    write_voice_sidecar(final, {"engine": eng, "voice_id": ev.VOICE if eng == "edge_sunhi" else None},
                        {"engine": got.get("engine"), "voice_id": got.get("voice")}, audio=v.get("narration"))


def make_voice(reuse: bool, *, pauses: dict | None = None) -> dict:
    from ai_gateway.audio_mastering import master_econ_anchor_voice
    pauses = PAUSES if pauses is None else pauses          # 직접 부르는 호출부 기본 쉼은 0.35(#236)
    WORK.mkdir(parents=True, exist_ok=True)
    lr.WORK = WORK
    lr.EPISODE = EP_MODE
    eng = ECON_ENGINE or ev.ENGINE
    if eng == "anchor_v2" and not av.available():
        if os.environ.get("TTS_NO_FALLBACK", "").strip() == "1":
            raise RuntimeError("anchor_v2 사용 불가 — TTS_NO_FALLBACK=1 이라 폴백하지 않는다")
        block_fallback("anchor_v2", "edge_sunhi", "anchor_v2 사용 불가", log=log)
        eng = "edge_sunhi"
    tag = {"gemini_kore": "econ", "edge_sunhi": "sunhi", "qwen": "qwen"}.get(eng, "clone")
    vd = WORK / "voice" / tag            # #267: 엔진별 폴더 — reuse 때 다른 엔진 wav 를 쓰지 않는다
    vd.mkdir(parents=True, exist_ok=True)
    # 자막 = 원문(숫자 그대로, cues[k]["text"]) / 음성 = _speak(natural=True)
    items = [{"text": lr._speak(t, natural=True), "out": str(vd / f"b{i:02d}.wav")} for i, (t, _) in enumerate(BEATS)]
    if EMPHASIS and eng != "anchor_v2":
        log(f"강조 미적용(engine={eng}): edge_sunhi 는 강조 후처리 없음 — 필요하면 tts_engine=anchor_v2")
    elif EMPHASIS:
        for i, w in enumerate(EMPHASIS[:len(items)]):
            if w:
                items[i]["emphasis_word"] = w
        picked = [f"{i + 1}:{w}" for i, w in enumerate(EMPHASIS[:len(items)]) if w]
        log(f"강조 {len(picked)}컷: " + ", ".join(picked) if picked else "강조 없음")
    else:
        log("강조 없음")
    state: dict = {}
    if not (reuse and all(Path(i["out"]).exists() for i in items)):
        _tts(items, state)
    def assemble():
        rate, lead = 48000, 0.2
        gaps = gaps_for(BEATS, pauses)
        engine = state.get("engine") or {"gemini_kore": "gemini_kore", "edge_sunhi": "edge_sunhi", "qwen": "qwen3_tts", "anchor_v2": "qwen3_tts_clone"}[eng]
        state["engine"] = engine
        lead_sil = 0.0 if engine == "edge_sunhi" else 0.03
        speed = tts_speed(engine)
        log(f"말속도 x{speed:.2f} ({engine}) — " + ("배속 없음" if speed == 1.0 else "ECON_TTS_SPEED"))
        sil = lambda s: b"\x00\x00" * int(rate * s)  # noqa: E731
        frames, t, cues = [sil(lead)], lead, []
        for i, (text, card) in enumerate(BEATS):
            src, pcm = vd / f"b{i:02d}.wav", vd / f"b{i:02d}_48k.wav"
            lr.ff(["-i", str(src), "-af", cut_filter(speed, lead_silence=lead_sil),
                   "-ar", str(rate), "-ac", "1", "-sample_fmt", "s16", str(pcm)])
            with wave.open(str(pcm)) as w:
                data = w.readframes(w.getnframes())
            dur = len(data) / 2 / rate
            cues.append({"text": text, "card": card, "start": t, "end": t + dur})
            frames += [data, sil(gaps[i])]
            t += dur + gaps[i]
        t_end = t
        total = max(t_end + 0.4, 30.5)      # 마지막 3초 = CTA (마지막 말 "풀영상에서…" 과 겹쳐 시작)
        frames.append(sil(total - t_end))
        raw = WORK / "narration_raw.wav"
        with wave.open(str(raw), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
            w.writeframes(b"".join(frames))
        return cues, total

    cues, total = _precheck_beats(items, assemble, *assemble(), state)
    raw = WORK / "narration_raw.wav"
    mastered = WORK / "narration.wav"
    m = master_econ_anchor_voice(raw, mastered)
    final_engine = state.get("engine")
    sun = final_engine == "edge_sunhi"
    info = {"engine": final_engine, "voice": ev.VOICE if sun else None, "rate": ev.RATE if sun else None,
            "pitch": ev.PITCH if sun else None, "speed": tts_speed(final_engine),
            "master": ev.MASTER_VERSION, "lufs": m.get("lufs"), "true_peak": m.get("true_peak")}
    (WORK / "voice_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"cues": cues, "total": round(total * FPS) / FPS, "narration": mastered, "voice": info}


CLOSE_BLOCK: bool = False   # 이슈 쇼츠만 True: 마지막 큐를 한 화면 블록으로(#228)


def chunk_subs(cues, total: float | None = None, *, close_block: bool | None = None):
    if close_block is None:
        close_block = CLOSE_BLOCK
    subs = []
    for ci, c in enumerate(cues):
        lines = sub_lines(c["text"]) or [c["text"]]
        if close_block and ci == len(cues) - 1 and len(lines) >= 2:
            end = max(c["end"] + 0.15, total or 0.0)
            subs.append(("\n".join(lines), c["start"], end))
            continue
        tot = sum(len(x.replace(" ", "")) for x in lines) or 1
        t = c["start"]
        span = c["end"] - c["start"] + 0.15
        for ln in lines:
            d = span * len(ln.replace(" ", "")) / tot
            subs.append((ln, t, t + d))
            t += d
    for k in range(len(subs) - 1):
        if subs[k][2] > subs[k + 1][1]:
            subs[k] = (subs[k][0], subs[k][1], subs[k + 1][1])
    return subs


def _graph_plan(cues, total):
    """#243: GRAPH(그래프 컷) → (구간, 프레임 공급자). 실패하면 조용히 (None, None) = 기존 카드 경로."""
    if not GRAPH:
        return None, None
    try:
        from stats_longform import graph_cut_insert as gci
        sp = gci.span(GRAPH, cues, total, cta_sec=CTA_SEC)
        if not sp:
            log("그래프 컷 생략(폴백 카드): 구간을 잡지 못했습니다")
            return None, None
        return sp, gci.GraphFrames(GRAPH["mp4"], SW, SH, FPS)
    except Exception as e:  # noqa: BLE001 — 폴백이 계약이다
        log(f"그래프 컷 생략(폴백 카드): {type(e).__name__}: {e}")
        return None, None


def _cam(T: float, cues, total: float) -> tuple[float, float, int]:
    """#308 컷별 Ken Burns — (배율, 좌우 이동 px, 컷 번호). 컷마다 리셋해 화면이 멈추지 않는다.

    마지막 CTA 구간(총 길이 - CTA_SEC 이후)은 별도 컷으로 본다. 순수 함수(렌더 없음).
    """
    cues = list(cues or [])
    hit = None
    for k, c in enumerate(cues):
        if T >= float(c["start"]) - 0.05:
            hit = (float(c["start"]), float(c["end"]), k)
    if hit is None:
        hit = (0.0, float(cues[0]["end"]) if cues else float(total), 0)
    a, b, idx = hit
    if T >= total - CTA_SEC:
        a, b, idx = total - CTA_SEC, float(total), len(cues)
    u = min(max((T - a) / max(b - a, 0.6), 0.0), 1.0)
    z = CAM_ZOOM[0] + CAM_ZOOM[1] * u
    dx = (CAM_PAN_PX if idx % 2 == 0 else -CAM_PAN_PX) * (u - 0.5) * 2
    return z, dx, idx


def _grain(im: Image.Image, i: int, amp: int = GRAIN) -> Image.Image:
    """#308 프레임 번호마다 바뀌는 ±amp 그레인. 어두운 배경 밴딩을 없애고 정지 프레임을 막는다."""
    if amp <= 0:
        return im.convert("RGB")
    rng = np.random.default_rng(i)          # 같은 프레임 번호 = 같은 결과(재현성)
    a = np.asarray(im.convert("RGB")).astype(np.int16)
    a += rng.integers(-amp, amp + 1, size=(a.shape[0], a.shape[1], 1), dtype=np.int16)
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


def render(v: dict, bg: Image.Image, out_silent: Path) -> None:
    total, cues, subs = v["total"], v["cues"], chunk_subs(v["cues"], v["total"])
    close = subs[-1] if subs and "\n" in subs[-1][0] else None
    n = int(round(total * FPS))
    gspan, gframes = _graph_plan(cues, total)          # 그래프 컷(없으면 None)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{SW}x{SH}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out_silent)]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cta_start = total - CTA_SEC
    teaser = None
    if TEASER:
        from stats_longform.shorts_render import teaser_for
        teaser = teaser_for(TEASER, total)
    try:
        for i in range(n):
            T = i / FPS
            gimg = None
            if gframes is not None and gspan[0] <= T < gspan[1]:
                try:
                    gimg = gframes.image(int(round((T - gspan[0]) * FPS)))
                except Exception as e:  # noqa: BLE001 — 프레임 실패는 그 프레임만 기존 배경으로
                    log(f"그래프 컷 프레임 실패({T:.2f}s): {type(e).__name__}: {e}")
                    gimg, gframes = None, None
            if gimg is not None:
                # 그래프 컷: 차트가 화면을 쓰므로 카드·훅은 빼고 채널명·출처 배지와 자막만 얹는다
                fr = gimg.convert("RGBA")
                fr.alpha_composite(top_layer(min(T / 1.2, 1.0), hook=False))
            else:
                z, dx, _ci = _cam(T, cues, total)         # #308 컷별 Ken Burns
                hw, hh = SW / (2 * z), SH / (2 * z)
                fr = bg.transform((SW, SH), Image.AFFINE, (1 / z, 0, SW / 2 - hw + dx / 2, 0, 1 / z, SH / 2 - hh), resample=Image.BILINEAR).convert("RGBA")
                fr.alpha_composite(top_layer(min(T / 1.2, 1.0)))
                cur = None
                for c in cues:
                    if T >= c["start"] - 0.05:
                        cur = c
                if cur is not None and T < cta_start + 1.0:
                    # 같은 카드가 이어지면 첫 등장 시각 기준으로 팝(재팝 없음)
                    first = next(c for c in cues if c["card"] == cur["card"])
                    u = min(max((T - float(cur["start"])) / max(float(cur["end"]) - float(cur["start"]), 0.6), 0.0), 1.0)
                    fr.alpha_composite(card_layer(cur["card"], T - first["start"] + 0.05,
                                                  grow=1.0 + CARD_GROW * u, dx=dx))
            if T < cta_start:
                for ln, s, e in subs:
                    if s <= T < e:
                        fr.alpha_composite(sub_layer(ln))
                        break
            else:
                if close is not None and T >= close[1]:
                    fr.alpha_composite(sub_layer(close[0]))
                if teaser:
                    fr.alpha_composite(teaser_layer(teaser, T - cta_start))
                fr.alpha_composite(cta_layer(T - cta_start))
            pr.stdin.write(np.asarray(_grain(fr, i)).tobytes())
    finally:
        if gframes is not None:
            gframes.close()
    pr.stdin.close()
    pr.wait()
    (WORK / "subs.json").write_text(json.dumps([{"t": s, "e": e, "text": ln} for ln, s, e in subs], ensure_ascii=False, indent=1), encoding="utf-8")


def srt(subs, path: Path):
    """SRT 는 항목당 한 줄 유지(parse_srt 가 여러 줄을 합쳐 읽음). 블록('\\n')은 줄별로 시간을 나눈다."""
    def ts(x):
        ms = int(round(x * 1000)); return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    items = []
    for ln, s, e in subs:
        parts = ln.split("\n")
        if len(parts) == 1:
            items.append((ln, s, e)); continue
        tot = sum(len(x.replace(" ", "")) for x in parts) or 1
        t = s
        for x in parts:
            d = (e - s) * len(x.replace(" ", "")) / tot
            items.append((x, t, t + d)); t += d
    path.write_text("".join(f"{i + 1}\n{ts(s)} --> {ts(e)}\n{ln}\n\n" for i, (ln, s, e) in enumerate(items)), encoding="utf-8")


def check_short_facts(episode: str) -> bool:
    """작업 지시서 #111: 쇼츠 문구의 핵심 숫자가 research_facts.json 에 없으면 렌더하지 않는다."""
    from ai_gateway.fact_check import fact_whitelist_check, facts_path, format_report, short_texts
    rep = fact_whitelist_check(short_texts(BEATS, HOOK, TITLE), facts_path(Path(__file__).resolve().parent, episode))
    for line in ([] if rep["ok"] else format_report(rep)):
        log(line)
    return rep["ok"]


def apply_anchor(final: Path, mode: str, loop: Path, src: Path | None = None,
                 hide: list | None = None) -> None:
    """렌더·mux 뒤의 합성 단계. 루프가 없으면 그 자리에서 만든다.

    hide=[(s,e)] 는 PIP 를 잠깐 숨길 구간이다 — 3초 그래프 컷(#243)이 숫자를 가리지 않게.
    """
    from studio.pipeline import anchor_loop as al
    if not loop.exists():
        al.make_loop(src or al.DEFAULT_SRC, loop)
    if mode == "opening":
        log("앵커 오프닝: " + str(al.prepend_opening(final, loop, final, opening_seconds=3.6,
                                                 hook_text=" ".join(HOOK), sub_text="숫자로 읽는 세상")))
    else:
        log("앵커 PIP: " + str(al.compose_pip(final, loop, final, hide=hide)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reuse", action="store_true")
    ap.add_argument("--no-vtuber", action="store_true")
    ap.add_argument("--anchor", choices=("none", "opening", "pip"), default="none", help="실사 앵커 루프 (#185)")
    ap.add_argument("--anchor-loop", default=str(ROOT / "rendered" / "anchor_real_desk_loop_5s.mp4"))
    a = ap.parse_args(argv)
    if not check_short_facts("stats_02_fomc_preview"):
        return 4
    WORK.mkdir(parents=True, exist_ok=True)
    v = make_voice(a.reuse)
    log(f"음성 {v['total']:.1f}초")
    bg = vbg(LONG_BG / "ch1_a.png")
    sil = WORK / "silent.mp4"
    render(v, bg, sil)
    mixed = WORK / "audio.m4a"
    lr.ff(["-i", str(v["narration"]), "-stream_loop", "-1", "-i", str(lr.BGM), "-filter_complex",
           f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.09,afade=t=in:d=1,afade=t=out:st={v['total'] - 2:.2f}:d=2,atrim=0:{v['total']:.2f}[b];"
           f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo[n];[n][b]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
           "-map", "[a]", "-t", f"{v['total']:.2f}", "-c:a", "aac", "-b:a", "192k", str(mixed)])
    final = WORK / "stats_02_shorts.mp4"
    lr.ff(["-i", str(sil), "-i", str(mixed), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart", "-shortest", str(final)])
    if a.anchor == "pip":
        log("앵커 PIP 로 버튜버 PIP 대체")
    elif not a.no_vtuber:
        from vtuber_overlay import overlay_in_place
        log("버튜버 PIP: " + str(overlay_in_place(final, Path(v["narration"]), "shorts", pip=True)))
    if a.anchor != "none":
        apply_anchor(final, a.anchor, Path(a.anchor_loop))
    srt(chunk_subs(v["cues"]), WORK / "stats_02_shorts.srt")
    meta = WORK / "stats_02_shorts_meta.txt"
    meta.write_text(
        f"[제목]\n{TITLE}\n\n[설명]\n12월 FOMC 결과가 나오기 전에 볼 체크 포인트 3가지.\n"
        "1) 12/9(수) 오후 2:00(미 동부) 결정과 새 점도표가 같이 발표 — 한국 시간 12/10(목) 새벽 4:00\n"
        "2) 현재 정책금리 3.75~4.00%. 9월 인상(12-0), 10월 동결(10-2, 2명은 인상 희망)\n"
        "3) 9월 점도표 중간값 2026말 4.1%·2027말 4.1%·2028말 3.9% — 12월에 바뀌는지, 특히 2027년 값\n\n"
        "풀영상은 관련 동영상에서 보세요.\n\n"
        "※ 투자 권유가 아닌 정보 제공이며 책임은 본인에게 있습니다.\n"
        "출처: 연준 FOMC 캘린더 https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm / "
        "9월 결정 https://www.federalreserve.gov/newsevents/pressreleases/monetary20260916a.htm / "
        "10월 결정 https://www.federalreserve.gov/newsevents/pressreleases/monetary20261028a.htm / "
        "9월 점도표 https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20260916.htm · FRED https://fred.stlouisfed.org/series/FEDTARMD\n"
        "기준일: 2026-12-06\n\n[고정댓글]\n출처·기준일(2026-12-06): 연준 공식 페이지, FRED. 투자 권유가 아닌 정보 제공이며 책임은 본인에게 있습니다.\n\n"
        "[해시태그]\n#FOMC #기준금리 #점도표 #숫자로읽는세상 #shorts\n", encoding="utf-8")
    write_voice_meta(final, v)
    rep = lr.publish([final, meta, WORK / "stats_02_shorts.srt", final.with_suffix(".voice.json")], upload=False)
    log(f"완료 {final} {v['total']:.1f}초 {rep}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
