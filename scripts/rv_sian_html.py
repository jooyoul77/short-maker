#!/usr/bin/env python3
"""reverse-video 측정 산출물을 우리 쇼츠 제작용 HTML 시안 1장으로 변환한다.

쓰는 법
  python scripts/rv_sian_html.py --workdir D:/cache/rv_4oO7XWfmYn0 --out sian_4oO7XWfmYn0.html
  python scripts/rv_sian_html.py --index D:/cache/rv_batch_383/sian_index.html --scan D:/cache/rv_batch_383

- 입력: <workdir>/measures.json (reverse-video measure.py 산출). listen.json 은 measures['listen'] 로
  이미 들어 있으나, 없으면 workdir/listen.json 을 읽는다.
- 출력: 외부 CDN 0, 이미지 base64 인라인(최대 900px, JPEG q75) — 파일 하나로 어디서나 열린다.
  컷 썸네일은 <workdir>/video.mp4 에서 잘라 쓴다(영상이 없으면 컷 카드는 배경색 블록으로 대체).
- 클로드 토큰 0: 이 스크립트는 수치만 읽어 HTML 로 옮긴다. 영상·전사문을 해석하지 않는다.
- 우리 기준(컷 리듬·첫 3초 훅·정지 4초)은 리포 STANDARDS.md §1·§4·§7 을 그대로 인용한다.

반환: 0 = 정상, 1 = 입력 없음/읽기 실패, 2 = 인자 오류
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import glob
import html
import json
import math
import os
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------- 우리 기준 (STANDARDS.md)
STD_FIRST_CUT = (0.6, 1.2)      # §1 첫 컷 0.6~1.2초
STD_MEAN_CUT = (0.9, 1.7)       # §1 평균 컷 0.9~1.7초
STD_MEAN_CUT_BLOCK = 1.8        # §1 자동 차단: 평균 > 1.8초
STD_MAX_HOLD = 4.0              # §7 한 화면 정지 최대 4.0초
BRAND = [("#FFE500", "브랜드 옐로", "훅 타이틀·자막 핵심어"), ("#111111", "잉크", "외곽선·배지 글자"),
         ("#FFFFFF", "화이트", "기본 자막"), ("#FF2D55", "액센트 핑크", "가격 배지 전용")]


# ---------------------------------------------------------------- helpers
def secs(t, dash="0.0") -> str:
    try:
        t = float(t)
    except (TypeError, ValueError):
        return dash
    if t < 0:
        t = 0.0
    return f"{int(t // 60)}:{t % 60:04.1f}"


def num(v, fmt="{:.1f}", dash="-"):
    try:
        return fmt.format(float(v))
    except (TypeError, ValueError):
        return dash


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def pct(v) -> str:
    return num(v, "{:.1f}%") if v is not None else "-"


def _b64_jpeg(im, maxw: int, quality: int) -> str | None:
    import cv2
    h, w = im.shape[:2]
    if w > maxw:
        im = cv2.resize(im, (maxw, max(1, int(h * maxw / w))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", im, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        return None
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()


def inline_image(path: Path, maxw: int = 900, quality: int = 75) -> str | None:
    """이미지 파일 1장을 data URI 로. cv2 가 없거나 못 읽으면 원본 바이트로 폴백."""
    if not path or not Path(path).is_file():
        return None
    try:
        import cv2
        import numpy as np
        im = cv2.imdecode(np.frombuffer(Path(path).read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        if im is not None:
            return _b64_jpeg(im, maxw, quality)
    except Exception:
        pass
    try:
        suffix = Path(path).suffix.lower().lstrip(".")
        mime = "png" if suffix == "png" else "jpeg"
        return f"data:image/{mime};base64," + base64.b64encode(Path(path).read_bytes()).decode()
    except Exception:
        return None


def video_thumbs(video: Path, times: list[float], maxw: int = 320, quality: int = 70) -> list[str | None]:
    """video.mp4 에서 시각별 프레임 1장씩 뽑아 data URI 목록으로. 실패하면 None 목록."""
    out: list[str | None] = [None] * len(times)
    if not video or not Path(video).is_file():
        return out
    try:
        import cv2
    except Exception:
        return out
    cap = None
    try:
        cap = cv2.VideoCapture(str(video))
        if not cap.isOpened():
            return out
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        for i, t in enumerate(times):
            try:
                if total and fps:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, min(max(0, int(float(t) * fps)), int(total) - 1))
                else:
                    cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, float(t) * 1000.0))
                ok, frame = cap.read()
                if ok and frame is not None:
                    out[i] = _b64_jpeg(frame, maxw, quality)
            except Exception:
                continue
    except Exception:
        return out
    finally:
        try:
            if cap is not None:
                cap.release()
        except Exception:
            pass
    return out


HANGUL = re.compile(r"[가-힣]")
CJK_IDEOGRAPH = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff]")
LATIN_WORD = re.compile(r"[A-Za-z]{2,}")
TS = re.compile(r"(\d{1,3}):(\d{1,2}(?:\.\d+)?)")
CUT_MARK = re.compile(r"\[#\d+\]")


def clean_text(s: str) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s


def usable_text(s: str, kind: str = "") -> bool:
    """OCR 원문에서 시안에 실을 만한 줄만 남긴다.

    버리는 것: kind=ui/small(작은 UI 글자), 한자·가나(한글 오인식), 메일·URL,
    숫자·기호만 있는 줄, 한 단어짜리 라틴 상호. 남기는 것: 한글이 있는 줄,
    띄어쓰기가 있는 라틴 문구(영문 자막·표기).
    """
    s = clean_text(s)
    if not s or kind == "ui/small":
        return False
    if CJK_IDEOGRAPH.search(s):
        return False
    if any(x in s for x in ("@", "http", "www.", "//")):
        return False
    if HANGUL.search(s):
        return len(HANGUL.findall(s)) >= 1
    return len(LATIN_WORD.findall(s)) >= 2 and " " in s and len(s) <= 60


def texts_in_shot(text_events: list, start: float, end: float, limit: int = 4) -> list[str]:
    picked: list[str] = []
    for e in text_events or []:
        try:
            s, t = float(e.get("start", 0)), float(e.get("end", 0))
        except (TypeError, ValueError):
            continue
        if min(end, t) - max(start, s) < 0.25:
            continue
        txt = clean_text(e.get("text"))
        if not usable_text(txt, e.get("kind") or ""):
            continue
        if any(txt in p or p in txt for p in picked):
            continue
        picked.append(txt)
        if len(picked) >= limit:
            break
    return picked


def sfx_in_shot(events: list, start: float, end: float, limit: int = 3) -> list[dict]:
    out = []
    for e in events or []:
        try:
            t = float(e.get("t"))
        except (TypeError, ValueError):
            continue
        if start <= t < end:
            out.append(e)
        if len(out) >= limit:
            break
    return out


def parse_transcript(path: Path) -> list[tuple[float, float, str]]:
    """transcript.txt 를 (start, end, text) 목록으로. 형식이 다르면 빈 목록(예외 없음).

    받는 형식(측정 도구·whisper 출력 관행):
      `[00:03.22 --> 00:05.10] 말` · `00:03.22 - 00:05.10: 말` · `00:03.22\t말`
    타임스탬프가 없는 줄은 건너뛰고, 끝 시각이 없으면 다음 줄 시작으로 맞춘다.
    """
    try:
        raw = Path(path).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []
    segs: list[list] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        ms = list(TS.finditer(line))
        if not ms:
            continue
        start = int(ms[0].group(1)) * 60 + float(ms[0].group(2))
        if len(ms) >= 2:
            end = int(ms[1].group(1)) * 60 + float(ms[1].group(2))
            txt = line[ms[1].end():]
        else:
            end = None
            txt = line[ms[0].end():]
        txt = txt.strip(" -–—\t:|]>").strip()
        txt = CUT_MARK.sub("", txt).strip()      # 전사에 찍히는 편집 컷 표시([#3]) 제거
        if not txt:
            continue
        segs.append([start, end, txt])
    for i, s in enumerate(segs):
        if s[1] is None:
            s[1] = segs[i + 1][0] if i + 1 < len(segs) else s[0] + 2.0
    return [(float(a), float(b), t) for a, b, t in segs if b > a]


def speech_in_shot(segs: list, start: float, end: float, limit_chars: int = 120,
                   starts_only: bool = True, seen: set | None = None) -> str:
    """샷 구간의 대사. starts_only 면 이 샷에서 **시작하는** 전사 구간만 잡고, seen 에 이미 쓴 구간은
    빼서 1~2초 샷에 같은 문장이 연속 중복되지 않게 한다(대사가 다음 샷까지 걸치면 다음 샷은 빈 줄).
    """
    parts: list[str] = []
    for i, (a, b, t) in enumerate(segs or []):
        if seen is not None and i in seen:
            continue
        if starts_only:
            if not (start - 0.15 <= a < end):
                continue
        elif min(end, b) - max(start, a) < 0.2:
            continue
        if seen is not None:
            seen.add(i)
        parts.append(clean_text(t))
        if sum(len(p) for p in parts) >= limit_chars:
            break
    s = " ".join(parts)
    return s[:limit_chars] + ("…" if len(s) > limit_chars else "")


# ---------------------------------------------------------------- data
def load(workdir: Path) -> dict:
    mp = workdir / "measures.json"
    m = json.loads(mp.read_text(encoding="utf-8"))
    if not m.get("listen"):
        lp = workdir / "listen.json"
        if lp.is_file():
            try:
                m["listen"] = json.loads(lp.read_text(encoding="utf-8"))
            except Exception:
                m["listen"] = {}
    meta = {}
    mp2 = workdir / "meta.json"
    if mp2.is_file():
        try:
            meta = json.loads(mp2.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
    m["_meta"] = meta if isinstance(meta, dict) else {}
    return m


def shots_of(m: dict) -> list[dict]:
    sl = m.get("shot_list") or []
    if sl:
        return sl
    # 폴백: cuts 로 샷을 재구성
    dur = float((m.get("format") or {}).get("duration") or 0)
    ts = [0.0] + [float(c.get("t", 0)) for c in (m.get("cuts") or [])]
    out = []
    for i, s in enumerate(ts):
        e = ts[i + 1] if i + 1 < len(ts) else dur
        out.append({"n": i + 1, "start": s, "end": e, "dur": max(0.0, e - s),
                    "cut_in": "start" if i == 0 else "new", "camera": "", "face_pct": None,
                    "text": [], "ground": None})
    return out


def sure_sfx(m: dict) -> list[dict]:
    out = []
    for e in ((m.get("listen") or {}).get("sfx") or []):
        if e.get("sure") and e.get("call") and e.get("call") != "part of the music":
            out.append(e)
    return out


# ---------------------------------------------------------------- 적용 권장 (규칙 기반)
def advise(m: dict, shots: list[dict]) -> list[dict]:
    f = m.get("format") or {}
    sh = m.get("shots") or {}
    dur = float(f.get("duration") or 0)
    mean = sh.get("mean")
    first = sh.get("first_cut_at")
    rows: list[dict] = []

    def judge(ok: bool, slow: str, good: str) -> str:
        return good if ok else slow

    # 1) 컷 리듬
    if isinstance(mean, (int, float)):
        lo, hi = STD_MEAN_CUT
        ok = lo <= mean <= hi
        be = max(1, round(dur / 1.3)) if dur else 0
        rows.append({
            "item": "컷 리듬(평균 컷)",
            "ref": f"평균 {mean:.2f}초 · 컷 {sh.get('cuts')}개 · 분당 {num(sh.get('cuts_per_min'))}컷",
            "std": f"§1 평균 0.9~1.7초(>1.8초 자동 차단)",
            "act": judge(ok,
                        f"레퍼런스 리듬을 그대로 옮기면 §1 자동 차단. {num(dur,'{:.0f}')}초를 평균 1.3초로 쪼개면 컷 {be}개.",
                        "우리 기준 안. 이 리듬 그대로 사용 가능."),
        })
    # 2) 첫 컷 / 훅
    if isinstance(first, (int, float)):
        lo, hi = STD_FIRST_CUT
        rows.append({
            "item": "첫 컷(훅 길이)",
            "ref": f"첫 컷 {num(first,'{:.2f}')}초 · 첫 5초 컷 {sh.get('cuts_in_first_5s', 0)}개",
            "std": "§1 첫 컷 0.6~1.2초 · §4 첫 3초에 질문·숫자·장면",
            "act": (f"첫 컷 {num(first,'{:.2f}')}초는 기준 밖. 훅 컷을 {lo:.1f}~{hi:.1f}초로 짧게 끊고, "
                    "화면 훅은 2줄×9자(§4) 안으로.") if not (lo <= first <= hi) else "기준 안.",
        })
    # 3) 정지 4초
    if isinstance(sh.get("max"), (int, float)):
        mx = float(sh["max"])
        rows.append({
            "item": "최장 정지",
            "ref": f"최장 컷 {mx:.2f}초 · 4초 초과 컷 {pct(sh.get('over_4s_pct'))}",
            "std": "§7 한 화면 정지 최대 4.0초",
            "act": ("4초 초과 컷은 줌·팬·강조 또는 분할로 쪼갠다." if mx > STD_MAX_HOLD
                    else "4초 이내 — 분할 불필요."),
        })
    # 4) 자막
    cap = (m.get("text") or {}).get("captions") or {}
    if cap:
        rows.append({
            "item": "자막 스타일",
            "ref": (f"자막 {cap.get('count')}개·분당 {num(cap.get('per_min'))} · 단어 중앙 "
                    f"{num(cap.get('words_per_caption_median'))}개 · 유지 {num(cap.get('hold_median_s'),'{:.2f}')}초 · "
                    f"y {num(cap.get('y_centre_pct'))}% · 글자높이 {num(cap.get('text_height_pct_of_frame'),'{:.2f}')}%"),
            "std": "§4 화면 훅 2줄×9자 · §8 자막은 숫자 그대로",
            "act": (f"키워드형 {cap.get('words_per_caption_median') or 2}단어·{num(cap.get('hold_median_s'),'{:.2f}')}초 유지, "
                    f"y {num(cap.get('y_centre_pct'))}% 대역을 그대로 재현."),
        })
    # 5) 사운드
    snd = (m.get("listen") or {}).get("music") or {}
    sure = sure_sfx(m)
    sfx_n = len(sure)
    if snd or sfx_n:
        per_min = (sfx_n / dur * 60) if dur else 0
        rows.append({
            "item": "사운드",
            "ref": (f"음악 {pct(snd.get('present_pct'))} "
                    f"({', '.join(g.get('label','') for g in (snd.get('genres') or [])[:2]) or '장르 미검출'}) · "
                    f"확신 SFX {sfx_n}개({per_min:.1f}/분) · LUFS {num((m.get('loudness') or {}).get('lufs'))}"),
            "std": "자막은 음성과 같은 말(§8) · 컷마다 소리 변화(§7)",
            "act": (f"SFX {per_min:.1f}개/분 밀도를 참고하되 컷이 짧아지면 SFX도 같이 늘린다. "
                    "음악 커버리지에 맞춰 내레이션 구간을 비우지 않는다."),
        })
    # 6) 화면 구성
    faces = m.get("faces") or {}
    cam = (m.get("camera") or {}).get("time_share_pct") or {}
    if faces or cam:
        rows.append({
            "item": "화면 구성",
            "ref": (f"인물 노출 {pct(faces.get('on_screen_pct'))} · 카메라 고정 {pct(cam.get('locked'))} · "
                    f"스냅줌 {pct(cam.get('snap zoom'))}"),
            "std": "§7 4초 정지 금지 · 컷마다 화면 변화",
            "act": "인물·제품 화면 비중을 참고해 촬영 구성(얼굴/손/제품 클로즈업)을 나눈다.",
        })
    # 7) 색
    pal = (m.get("colour") or {}).get("palette") or []
    if pal:
        rows.append({
            "item": "색감",
            "ref": " · ".join(f"{p.get('hex')} {pct((p.get('share') or 0) * 100)}" for p in pal[:4]),
            "std": "BRAND_DESIGN_SYSTEM.md 색 규칙",
            "act": "배경 명도 대비가 큰 팔레트 — 자막 가독성을 위해 배경색에 따라 자막 색을 바꾼다.",
        })
    return rows


import hashlib
import time
import urllib.error
import urllib.request

# ---- #387 컷별 연출 의도 (로컬 Ollama qwen3-vl) ----
INTENT_SCHEMA = "rv_intent_v1"
INTENT_PROMPT_VERSION = "p3"
INTENT_MODEL = "qwen3-vl:8b"
INTENT_HOST = "http://127.0.0.1:11434"
INTENT_NUM_PREDICT = 320
INTENT_RETRY_PREDICT = 400
INTENT_RETRY_LONG_PREDICT = 600
INTENT_NO_THINK_PREFIX = "/no_think\n"
INTENT_NO_THINK_PREDICT = 480
INTENT_NO_THINK_LONG_PREDICT = 700

INTENT_MIN_CHARS = 15
INTENT_NUM_CTX = 8192
INTENT_KEEP_ALIVE = "10m"
INTENT_TIMEOUT = 120
INTENT_MAX_CHARS = 140
INTENT_FRAME_MAXW = 512
INTENT_LABEL = "연출 의도"


def intent_path(workdir: Path) -> Path:
    """컷별 연출 의도 캐시 파일 경로."""
    return workdir / "intent_analysis.json"


def load_intents(path) -> dict:
    """저장된 연출 의도 dict 를 읽는다(없거나 깨졌으면 빈 dict)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def cache_key(video_id: str, shot: dict, speech: str) -> str:
    """영상·컷·전사문·프롬프트 버전 기준 캐시 키."""
    s = (f"{video_id}|{shot.get('n')}|{float(shot.get('start') or 0):.2f}"
         f"|{float(shot.get('end') or 0):.2f}|{INTENT_PROMPT_VERSION}|{speech}")
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- 의도 텍스트 정리 (T1)
INTENT_MAX_CHARS = 140
_INTENT_PREFIX_RE = re.compile(r"^(?:\*\*|[-*•]\s+|\d+[.)]\s+|(?:연출\s*의도|의도|해석)\s*[:：\-—]?\s*)+")
_INTENT_QUOTE_CHARS = "\"'“”‘’「」『』"


def clean_intent(s) -> str:
    """의도 문장의 표지·따옴표를 벗기고 한글 유무와 길이 제한을 적용한다."""
    if s is None:
        return ""
    t = re.sub(r"\s+", " ", str(s)).strip()
    t = _INTENT_PREFIX_RE.sub("", t).strip()
    t = t.strip(_INTENT_QUOTE_CHARS).strip()
    if not re.search(r"[가-힣]", t):
        return ""
    t = re.sub(r"\bCAT\b", "CTA", t)
    if len(t) > INTENT_MAX_CHARS:
        t = t[:INTENT_MAX_CHARS - 1].rstrip() + "…"
    return t


def parse_intent_response(resp: dict) -> tuple[str, str]:
    """클로드 응답 dict 에서 본문과 사고 블록을 분리한다."""
    try:
        msg = (resp or {}).get("message") or {}
        content = str(msg.get("content") or "").strip()
        thinking = str(msg.get("thinking") or "").strip()
    except Exception:
        return "", "empty_content"
    if content:
        return content, ""
    if thinking:
        return "", "think_only"
    return "", "empty_content"


def model_available(host: str, model: str, timeout: int = 10) -> bool | None:
    """올라미 서버에 모델이 있으면 True, 없으면 False, 조회 실패면 None."""
    import urllib.request
    try:
        with urllib.request.urlopen(host.rstrip("/") + "/api/tags", timeout=timeout) as fp:
            data = json.loads(fp.read().decode("utf-8", "replace"))
        names = [str(m.get("name", "")) for m in (data.get("models") or []) if isinstance(m, dict)]
    except Exception:
        return None
    return model in names

def intent_payload(model: str, prompt: str, image_b64: str | None, num_predict: int = INTENT_NUM_PREDICT) -> dict:
    """ollama /api/chat 요청 본문을 만든다."""
    return {"model": model, "stream": False, "think": False, "keep_alive": INTENT_KEEP_ALIVE,
            "options": {"temperature": 0.2, "num_predict": num_predict, "num_ctx": INTENT_NUM_CTX},
            "messages": [{"role": "user", "content": prompt, "images": ([image_b64] if image_b64 else [])}]}


def build_intent_prompt(ctx: dict) -> str:
    """한 컷의 측정 맥락으로 연출 의도 질문 프롬프트를 만든다."""

    def pick(o: object, k: str, d: object = None) -> object:
        if isinstance(o, dict):
            return o.get(k, d)
        return getattr(o, k, d)

    def fnum(v: object) -> float:
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0

    lines: list[str] = []
    overview = ctx.get("overview")
    if overview:
        lines.append(f"영상 전체 대사 흐름: {overview}")
    total = ctx.get("total")
    if total is None:
        total = ctx.get("total_dur")
    lines.append(f"영상: {ctx.get('title') or ''} ({ctx.get('video_id') or ''}) 총 {total}컷")
    face = ctx.get("face")
    camera = ctx.get("camera")
    face_s = "-" if face is None else f"{face}"
    camera_s = "-" if camera is None else f"{camera}"
    lines.append(f"이 컷: #{ctx.get('n')} {fnum(ctx.get('start')):.2f}~{fnum(ctx.get('end')):.2f}초 "
                 f"(길이 {fnum(ctx.get('dur')):.2f}초), 인물 {face_s}%, 카메라 {camera_s}")
    speech = ctx.get("speech") or ""
    overlap = ctx.get("overlap") or ""
    lines.append(f'대사(이 컷 구간): "{overlap or speech or "대사 없음(무음 컷)"}"')
    if speech:
        lines.append(f'이 컷에서 시작한 대사: "{speech}"')
    texts = ctx.get("texts") or []
    lines.append(f'화면 글자: {" / ".join(str(t) for t in texts) if texts else "없음"}')
    sfx = ctx.get("sfx") or []
    lines.append(f'효과음: {", ".join(str(s) for s in sfx) if sfx else "없음"}')
    prev = ctx.get("prev")
    if prev is None:
        lines.append("앞 컷: 첫 컷")
    else:
        lines.append(f'앞 컷: #{pick(prev, "n")} ({fnum(pick(prev, "dur")):.1f}초) 대사 "{pick(prev, "speech") or "없음"}"')
    nxt = ctx.get("next")
    if nxt is None:
        lines.append("다음 컷: 마지막 컷")
    else:
        lines.append(f'다음 컷: #{pick(nxt, "n")} ({fnum(pick(nxt, "dur")):.1f}초) 대사 "{pick(nxt, "speech") or "없음"}"')
    lines.append("질문: 왜 이 대사에서 이 화면·행동을 썼는가? 시청자 심리와 전개 역할(훅/공감/증거/반전/CTA)로 1~2문장.")
    lines.append("규칙: 한국어만. 머리말·따옴표 없이 결론만. 100자 이내. 화면에 보이는 것과 대사가 어떻게 맞물리는지.")
    return "\n".join(lines)


def ollama_chat(host: str, payload: dict, timeout: int = INTENT_TIMEOUT) -> dict:
    """로컬 ollama /api/chat 을 호출해 JSON 응답 dict 를 돌려준다."""
    import urllib.error
    import urllib.request

    url = host.rstrip("/") + "/api/chat"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        body = e.read()[:200].decode("utf-8", "replace")
        raise RuntimeError(f"http {e.code}: {body}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise RuntimeError(f"unreachable: {str(e)[:120]}") from e
    except Exception as e:
        raise RuntimeError(f"error: {str(e)[:120]}") from e


def shot_frame_b64(video: Path, t: float, maxw: int = INTENT_FRAME_MAXW, quality: int = 70) -> str | None:
    """영상에서 t 초 지점 프레임을 JPEG base64(data: 접두사 없음)로 돌려준다."""
    try:
        if not video.is_file():
            return None
        import cv2

        cap = cv2.VideoCapture(str(video))
        cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, float(t)) * 1000)
        ok, fr = cap.read()
        cap.release()
        if not ok or fr is None:
            return None
        h, w = fr.shape[:2]
        if w > maxw:
            fr = cv2.resize(fr, (maxw, int(h * maxw / w)), interpolation=cv2.INTER_AREA)
        ok2, buf = cv2.imencode(".jpg", fr, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if not ok2:
            return None
        return base64.b64encode(buf.tobytes()).decode("ascii")
    except Exception:
        return None


def shot_speech_list(segs: list, shots: list[dict]) -> list[str]:
    """샷별 대표 대사를 build_html 카드와 같은 규칙으로 모은다."""
    seen: set = set()
    out: list[str] = []
    for s in shots:
        st = float(s.get("start") or 0)
        en = float(s.get("end") or 0)
        out.append(speech_in_shot(segs, st, en, seen=seen))
    return out


def intent_context(m: dict, shots: list[dict], segs: list, i: int, speeches: list[str]) -> dict:
    """의도 분석에 줄 컷 정보 사방을 모은다."""
    s = shots[i]
    st = float(s.get("start") or 0)
    en = float(s.get("end") or 0)
    dur = float(s.get("dur") or en - st)
    n = s.get("n") or i + 1
    src = m.get("source") or {}
    video_id = src.get("id") or ""
    sure_by_t = {round(float(e.get("t", 0)), 2): e.get("call") for e in sure_sfx(m)}
    sfx: list[str] = []
    for e in sfx_in_shot((m.get("sfx") or {}).get("events") or [], st, en, limit=3):
        t = float(e.get("t", 0))
        line = f"{t:.1f}s {e.get('kind') or ''}"
        call = sure_by_t.get(round(t, 2))
        if call:
            line += f" ({call})"
        sfx.append(line)

    def nb(j: int) -> dict:
        return {
            "n": shots[j].get("n") or j + 1,
            "dur": float(shots[j].get("dur") or 0),
            "speech": speeches[j] if j < len(speeches) else "",
        }

    return {
        "n": n,
        "start": st,
        "end": en,
        "dur": dur,
        "total": len(shots),
        "video_id": video_id,
        "title": src.get("title") or video_id,
        "speech": speeches[i] if i < len(speeches) else "",
        "overlap": speech_in_shot(segs, st, en, starts_only=False)[:120],
        "overview": (" ".join(x for x in speeches if x))[:300],
        "prev": nb(i - 1) if i > 0 else None,
        "next": nb(i + 1) if i + 1 < len(shots) else None,
        "texts": texts_in_shot(m.get("text_events") or [], st, en, limit=3),
        "sfx": sfx,
        "face": s.get("face_pct"),
        "camera": s.get("camera"),
    }


SENT_END = (".", "!", "?", "…", "”", "’", ")", "다", "요", "죠", "음", "임", "함", "까", "네", "지")


def looks_complete(s: str) -> bool:
    """문장이 끝맺음으로 끝나는가."""
    t = (s or "").rstrip()
    return bool(t) and t.endswith(SENT_END)


def trim_to_last_sentence(s: str) -> str:
    """마지막 문장 끝(. ! ? …)까지만 남긴다. 15자 미만이면 빈 문자열."""
    t = (s or "").rstrip()
    idx = max(t.rfind(c) for c in ".!?…")
    if idx < 0:
        return ""
    t = t[:idx + 1].strip()
    return t if len(t) >= INTENT_MIN_CHARS else ""


def _ask_one(prompt: str, image_b64: str | None, model: str, host: str, chat) -> dict:
    """의도 분석 요청을 재시도 사다리(320, 600, /no_think, thinking 추출)로 보낸다."""
    t0 = time.time()
    steps = [(INTENT_NO_THINK_PREDICT, INTENT_NO_THINK_PREFIX + prompt),
             (INTENT_NO_THINK_LONG_PREDICT, INTENT_NO_THINK_PREFIX + prompt),
             (INTENT_RETRY_PREDICT, prompt)]
    thinkings: list[str] = []
    saw_short = False
    np_, raw, attempts = INTENT_NUM_PREDICT, 0, 0

    def result(intent: str, ok: bool, error: str, source: str, trimmed: bool = False) -> dict:
        return {"intent": intent, "ok": ok, "error": error, "raw_len": raw, "num_predict": np_,
                "elapsed_sec": round(time.time() - t0, 2), "image": bool(image_b64),
                "source": source, "attempts": attempts, "trimmed": trimmed}

    for np_, p in steps:
        attempts += 1
        resp = chat(host, intent_payload(model, p, image_b64, num_predict=np_))
        content, _err = parse_intent_response(resp)
        th = str(((resp or {}).get("message") or {}).get("thinking") or "")
        if th:
            thinkings.append(th)
        if content:
            raw = len(content)
            intent = clean_intent(content)
            was_trimmed = False
            if intent and not looks_complete(intent):
                intent = trim_to_last_sentence(intent)
                was_trimmed = bool(intent)
            if len(intent) >= INTENT_MIN_CHARS:
                return result(intent, True, "", "content", was_trimmed)
            saw_short = True
    if thinkings:
        th = max(thinkings, key=len)
        sents = []
        for x in re.split(r"(?<=[.!?])\s+|\n+", th):
            q = re.findall(r"[\"“]([^\"”]*[가-힣][^\"”]*)[\"”]", x)
            x = max(q, key=len) if q else x
            if len(re.findall(r"[가-힣]", x)) >= 0.5 * max(1, len(re.findall(r"[A-Za-z가-힣]", x))):
                sents.append(x.strip())
        intent = clean_intent(" ".join(sents[-2:]))
        if len(intent) >= INTENT_MIN_CHARS:
            return result(intent, True, "", "thinking")
    err = "too_short" if saw_short else ("think_only" if thinkings else "empty_content")
    return result("", False, err, "")


def analyze_intents(m: dict, workdir: Path, model: str = INTENT_MODEL, host: str | None = None,
                    force: bool = False, limit: int = 0, chat_fn=None, frame_fn=None) -> dict:
    """샷별 의도 분석 결과를 workdir/intents.json 에 캐시와 함께 저장해 반환한다."""
    host = host or os.environ.get("RV_OLLAMA") or INTENT_HOST
    chat = chat_fn or ollama_chat
    frame = frame_fn or shot_frame_b64
    shots = shots_of(m)
    segs = parse_transcript(workdir / "transcript.txt")
    speeches = shot_speech_list(segs, shots)
    old = load_intents(intent_path(workdir))
    existing = dict(old.get("shots") or {})
    video_id = (m.get("source") or {}).get("id") or workdir.name.replace("rv_", "")
    state = "ok"
    asked = cached = 0
    out = dict(existing)
    target = shots[:limit] if limit > 0 else shots
    for i, s in enumerate(target):
        n = s.get("n") or i + 1
        st = float(s.get("start") or 0.0)
        en = float(s.get("end") or st)
        sp = speeches[i] if i < len(speeches) else ""
        key = cache_key(video_id, {"n": n, "start": st, "end": en}, sp)
        prev = existing.get(str(n))
        if state != "ok":
            out[str(n)] = {"n": n, "start": st, "end": en, "dur": round(en - st, 2),
                           "speech": sp, "overlap": 0.0, "intent": "", "ok": False,
                           "error": "skipped_unreachable", "raw_len": 0,
                           "num_predict": INTENT_NUM_PREDICT, "elapsed_sec": 0.0,
                           "image": False, "key": key}
            continue
        if (not force and isinstance(prev, dict) and prev.get("key") == key
                and (prev.get("intent") or "").strip()):
            cached += 1
            out[str(n)] = prev
            continue
        ctx = intent_context(m, shots, segs, i, speeches)
        img = frame(workdir / "video.mp4", st + (en - st) * 0.35)
        prompt = build_intent_prompt(ctx)
        asked += 1
        try:
            r = _ask_one(prompt, img, model, host, chat)
        except Exception as e:
            msg = str(e)
            state = "model_missing" if msg.startswith("http 404") else "unreachable"
            r = {"intent": "", "ok": False, "error": "ollama_error: " + msg[:160], "raw_len": 0,
                 "num_predict": INTENT_NUM_PREDICT, "elapsed_sec": 0.0, "image": bool(img)}
        entry = {"n": n, "start": st, "end": en, "dur": round(en - st, 2), "speech": sp,
                 "overlap": ctx["overlap"], **r, "key": key}
        out[str(n)] = entry
    filled = 0
    for i, s in enumerate(target):
        got = out.get(str(s.get("n") or i + 1))
        if isinstance(got, dict) and got.get("ok") is True:
            filled += 1
    failed = len(target) - filled
    src = {"content": 0, "thinking": 0}
    for got in out.values():
        if isinstance(got, dict) and got.get("ok") is True and got.get("source") in src:
            src[got["source"]] += 1
    meta = {"shots": len(shots), "asked": asked, "filled": filled, "failed": failed,
            "cached": cached, "model": model, "prompt_version": INTENT_PROMPT_VERSION, "sources": src}
    doc = {"schema": INTENT_SCHEMA, "model": model, "prompt_version": INTENT_PROMPT_VERSION,
           "video_id": video_id,
           "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
           "host": host, "host_state": state, "shots": out, "meta": meta}
    p = intent_path(workdir)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:
        print(f"warn intent save failed: {e}")
    return doc


# ---------------------------------------------------------------- HTML
CSS = """
:root{--bg:#0d0f12;--card:#171b21;--line:#2a313b;--fg:#e8edf3;--dim:#9aa6b4;--acc:#ffd166;--ok:#7bd88f;--bad:#ff8f8f}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.55 -apple-system,'Malgun Gothic','Apple SD Gothic Neo',sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:18px 16px 80px}
h1{font-size:22px;margin:6px 0 8px;line-height:1.3}
h2{font-size:16px;margin:26px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--line)}
h3{font-size:14px;margin:14px 0 6px;color:var(--dim)}
.tag{display:inline-block;font-size:11px;letter-spacing:.04em;color:#0d0f12;background:var(--acc);padding:2px 8px;border-radius:99px;font-weight:700}
.meta{color:var(--dim);font-size:13px}
.meta a{color:#8ecbff}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.chip{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px 12px;min-width:104px}
.chip b{display:block;font-size:18px;line-height:1.2}
.chip span{font-size:11px;color:var(--dim)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.card .ph{position:relative;aspect-ratio:9/16;background:#000;display:flex;align-items:center;justify-content:center}
.card .ph img{width:100%;height:100%;object-fit:cover;display:block}
.card .ph .noimg{color:#3b444f;font-size:11px;text-align:center;padding:8px}
.card .ph .n{position:absolute;top:6px;left:6px;background:#000a;border-radius:6px;padding:1px 6px;font-size:12px;font-weight:700}
.card .ph .dur{position:absolute;bottom:6px;right:6px;background:#000a;border-radius:6px;padding:1px 6px;font-size:11px}
.card .bd{padding:8px 9px 10px;font-size:12px}
.card .bd .row{color:var(--dim);font-size:11px}
.card .bd .txt{margin-top:5px}
.card .bd .say{margin-top:5px;color:#cfd8e3;font-size:11.5px;border-left:2px solid #3a4756;padding-left:6px}
.card .bd .txt em{font-style:normal;background:#23303f;border-radius:4px;padding:0 4px;display:inline-block;margin:1px 2px 1px 0;font-size:11px}
.card .bd .sfx{color:var(--acc);font-size:11px;margin-top:4px}
.card .bd .intent{margin-top:6px;color:#ffe6a8;background:#241f10;border:1px solid #4a3d18;border-radius:6px;padding:5px 6px;font-size:11.5px;line-height:1.45}
.card .bd .intent .lbl{display:block;font-size:10px;letter-spacing:.04em;color:#c9a94a;margin-bottom:2px}
.bars{display:flex;height:46px;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:#11151a}
.bars div{position:relative;border-right:1px solid #0d0f12;font-size:10px;color:#0d0f12;display:flex;align-items:center;justify-content:center;overflow:hidden;white-space:nowrap}
.bars div:last-child{border-right:0}
.legend{display:flex;gap:14px;color:var(--dim);font-size:11px;margin-top:6px}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th,td{border:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}
th{background:#12161b;color:var(--dim);font-weight:600}
td.num{text-align:right;font-variant-numeric:tabular-nums}
.sw{display:flex;gap:0;height:26px;border-radius:6px;overflow:hidden;border:1px solid var(--line);max-width:620px}
.sw div{flex:1}
.swx{display:flex;flex-wrap:wrap;gap:10px;margin-top:6px;font-size:11px;color:var(--dim)}
.imgrow{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:8px}
.imgrow figure{margin:0;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px}
.imgrow img{width:100%;display:block;border-radius:6px}
.imgrow figcaption{color:var(--dim);font-size:11px;margin-top:6px}
.bad{color:var(--bad)}.ok{color:var(--ok)}
ul.pts{margin:6px 0 0 18px;padding:0}
ul.pts li{margin:3px 0}
button{font-size:15px;font-weight:700;padding:12px 20px;border-radius:10px;border:0;background:var(--acc);color:#0d0f12;cursor:pointer}
.foot{color:var(--dim);font-size:11.5px;margin-top:26px;border-top:1px solid var(--line);padding-top:12px}
.warn{background:#2a1414;border:1px solid #5b2a2a;color:#ffb3b3;border-radius:8px;padding:8px 10px;font-size:12px;margin-top:8px}
"""


def build_html(m: dict, workdir: Path, url: str = "", intents: dict | None = None) -> str:
    src = m.get("source") or {}
    f = m.get("format") or {}
    sh = m.get("shots") or {}
    vid = src.get("id") or workdir.name.replace("rv_", "")
    title = src.get("title") or vid
    channel = src.get("channel") or src.get("uploader") or ""
    url = url or src.get("source") or f"https://youtube.com/shorts/{vid}"
    dur = float(f.get("duration") or 0)
    shots = shots_of(m)
    sfx_events = (m.get("sfx") or {}).get("events") or []
    listen_sfx = ((m.get("listen") or {}).get("sfx")) or []
    text_events = m.get("text_events") or []
    segs = parse_transcript(workdir / "transcript.txt")
    sure = sure_sfx(m)
    intents = intents if intents is not None else (m.get("_intents") or load_intents(intent_path(workdir)))
    intent_note = (f" · 연출 의도 = 로컬 {(intents or {}).get('model') or INTENT_MODEL} 자동 해석(오차 있음)" if intents else "")
    gen_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M")

    # 컷 썸네일: 각 샷의 35% 지점
    times = []
    for s in shots:
        st, d = float(s.get("start") or 0), float(s.get("dur") or 0)
        times.append(st + max(0.05, d * 0.35))
    thumbs = video_thumbs(workdir / "video.mp4", times)

    # 확신 SFX 시각 -> 설명 문자열
    sure_by_t = {round(float(e.get("t", 0)), 2): e.get("call") for e in sure}

    chips = [("길이", f"{num(dur,'{:.1f}')}초"), ("샷", f"{len(shots)}개"), ("컷", f"{sh.get('cuts', len(shots) - 1)}개"),
             ("분당 컷", num(sh.get("cuts_per_min"))), ("평균 컷", f"{num(sh.get('mean'),'{:.2f}')}초"),
             ("첫 컷", f"{num(sh.get('first_cut_at'),'{:.2f}')}초"),
             ("자막", f"{((m.get('text') or {}).get('captions') or {}).get('count', 0)}개"),
             ("대사", f"{len(segs)}줄"),
             ("확신 SFX", f"{len(sure)}개"),
             ("음악", pct(((m.get("listen") or {}).get("music") or {}).get("present_pct")))]
    if intents and (intents.get("shots") or {}):
        n_ok = sum(1 for v in intents["shots"].values() if isinstance(v, dict) and clean_intent(v.get("intent")))
        chips.append((INTENT_LABEL, f"{n_ok}/{len(shots)}"))
    chips_html = "".join(f'<div class="chip"><b>{esc(v)}</b><span>{esc(k)}</span></div>' for k, v in chips)

    # 훅(첫 5초)
    hook_txt = texts_in_shot(text_events, 0.0, 5.0, limit=4)
    hook_img = inline_image(workdir / "img" / "hook_5s.jpg", 760, 76)
    hook_html = (f'<figure><img src="{hook_img}"><figcaption>hook_5s.jpg · 첫 5초</figcaption></figure>'
                 if hook_img else "")
    first_cut = sh.get("first_cut_at")
    hook_pts = [f"첫 컷 <b>{num(first_cut,'{:.2f}')}초</b>, 첫 5초 컷 <b>{sh.get('cuts_in_first_5s', 0)}개</b>",
                f"첫 3초 화면 텍스트: {' · '.join(esc(t) for t in hook_txt) if hook_txt else '검출 없음'}",
                f"첫 단어 <b>{num((m.get('speech') or {}).get('first_word_at'),'{:.2f}')}초</b>, "
                f"첫 3초 단어 <b>{(m.get('speech') or {}).get('words_first_3s', 0)}개</b>"]

    # 컷 카드
    cards = []
    seen_speech: set = set()
    for i, s in enumerate(shots):
        st, en = float(s.get("start") or 0), float(s.get("end") or 0)
        d = float(s.get("dur") or (en - st))
        n = s.get("n") or i + 1
        ground = s.get("ground") or "#000000"
        full = s.get("cut_in") or ""
        cam = s.get("camera") or ""
        face = s.get("face_pct")
        face_s = "" if face in (None, 0) else f" · 인물 {face}%"
        th = thumbs[i] if i < len(thumbs) else None
        ph = (f'<img src="{th}" alt="cut {n}">' if th
              else f'<div class="noimg" style="background:{esc(ground)};color:#889">{esc(ground)}</div>')
        txts = texts_in_shot(text_events, st, en, limit=3)
        txt_html = "".join(f"<em>{esc(t)}</em>" for t in txts)
        say = speech_in_shot(segs, st, en, seen=seen_speech)
        say_html = f'<div class="say">{esc(say)}</div>' if say else ""
        sf = sfx_in_shot(sfx_events, st, en, limit=3)
        sf_line = ""
        if sf:
            parts = []
            for e in sf:
                call = sure_by_t.get(round(float(e.get("t", 0)), 2))
                parts.append(f'{num(e.get("t"), "{:.1f}", "?")}s {esc(e.get("kind") or "")}'
                             + (f' ({esc(call)})' if call else ""))
            sf_line = f'<div class="sfx">SFX ' + " · ".join(parts) + "</div>"
        it = clean_intent((((intents or {}).get("shots") or {}).get(str(n)) or {}).get("intent"))
        intent_html = (f'<div class="intent"><span class="lbl">{INTENT_LABEL}</span>{esc(it)}</div>' if it else "")
        cards.append(
            f'<div class="card"><div class="ph">{ph}<div class="n">#{n}</div>'
            f'<div class="dur">{d:.2f}s</div></div>'
            f'<div class="bd"><div>{secs(st)}–{secs(en)}</div>'
            f'<div class="row">{esc(full)} · {esc(cam)}{esc(face_s)}</div>'
            + say_html
            + (f'<div class="txt">{txt_html}</div>' if txt_html else "")
            + sf_line + intent_html + "</div></div>")

    # 페이싱 바
    bars = []
    palette_cycle = ["#ffd166", "#8ecbff", "#7bd88f", "#ffb4a2", "#c3a6ff", "#ffe08a"]
    for i, s in enumerate(shots):
        d = float(s.get("dur") or 0)
        w = (d / dur * 100) if dur else 0
        col = palette_cycle[i % len(palette_cycle)]
        label = f"{d:.1f}" if w > 5 else ""
        over = " box-shadow:inset 0 -4px 0 #ff8f8f" if d > STD_MAX_HOLD else ""
        bars.append(f'<div style="flex:{max(w,0.4):.3f};background:{col};{over}" title="#{s.get("n")} {d:.2f}s">{label}</div>')

    # 색 팔레트
    pal = (m.get("colour") or {}).get("palette") or []
    sw_html = ""
    if pal:
        sw_html = ('<div class="sw">' + "".join(
            f'<div style="background:{esc(p.get("hex"))}" title="{esc(p.get("hex"))}"></div>' for p in pal) + "</div>"
            + '<div class="swx">' + "".join(
                f'<span>{esc(p.get("hex"))} {pct((p.get("share") or 0) * 100)} {esc(p.get("role") or "")}</span>'
                for p in pal) + "</div>")

    # 자막 색
    cap = (m.get("text") or {}).get("captions") or {}
    kinds = (m.get("text") or {}).get("kinds") or {}
    # 브랜드 색 대조(BRAND_DESIGN_SYSTEM)
    sw_brand = ('<div class="sw">' + "".join(
        f'<div style="background:{esc(h)}" title="{esc(h)}"></div>' for h, _, _ in BRAND) + "</div>"
        + '<div class="swx">' + "".join(
            f'<span>{esc(h)} {esc(n)} · {esc(u)}</span>' for h, n, u in BRAND) + "</div>")
    kind_line = (" (" + " · ".join(f"{esc(k)} {esc(v)}" for k, v in kinds.items()) + ")") if kinds else ""
    cap_col = cap.get("colours") or []
    cap_sw = ('<div class="sw" style="height:18px;max-width:420px">' + "".join(
        f'<div style="background:{esc(c.get("hex"))}"></div>' for c in cap_col) + "</div>") if cap_col else ""

    # 사운드 표
    music = (m.get("listen") or {}).get("music") or {}
    loud = m.get("loudness") or {}
    tempo = (m.get("audio") or {}).get("tempo") or {}
    bed = (m.get("audio") or {}).get("bed") or {}
    sfx_rows = "".join(
        f'<tr><td class="num">{num(e.get("t"),"{:.2f}")}s</td><td>{esc(e.get("measured_kind"))}</td>'
        f'<td>{esc(e.get("call"))}</td><td class="num">{num(((e.get("clap") or [{}])[0]).get("p"),"{:.2f}")}</td></tr>'
        for e in sorted(sure, key=lambda x: float(x.get("t") or 0)))
    sound_rows = [
        ("음악 존재", pct(music.get("present_pct"))),
        ("장르", ", ".join(f"{g.get('label')} ({num(g.get('score'),'{:.3f}')})" for g in (music.get("genres") or [])[:3]) or "-"),
        ("분위기", ", ".join(f"{g.get('label')}" for g in (music.get("moods") or [])[:3]) or "-"),
        ("스타일 추정", ", ".join(f"{g.get('label')} {num(g.get('p'),'{:.2f}')}" for g in (music.get("clap_style") or [])[:3]) or "-"),
        ("재생 구간", ", ".join(f"{secs(a)}~{secs(b)}" for a, b in (music.get("plays") or [])) or "-"),
        ("템포", f"{num(tempo.get('bpm'))} BPM (신뢰 {num(tempo.get('confidence'),'{:.2f}')}) · 컷이 박자에 {pct(tempo.get('cuts_on_beat_pct'))}"),
        ("음성 아래 소리", f"{esc(bed.get('verdict') or '-')} · 음악 커버리지 {pct(bed.get('coverage_pct'))}"),
        ("라우드니스", f"{num(loud.get('lufs'))} LUFS · LRA {num(loud.get('lra'))} · true peak {num(loud.get('true_peak'))}"),
    ]
    sound_html = "".join(f"<tr><th style='width:120px'>{esc(k)}</th><td>{v}</td></tr>" for k, v in sound_rows)

    # 권장 표
    adv = advise(m, shots)
    adv_html = "".join(
        f'<tr><td><b>{esc(r["item"])}</b></td><td>{esc(r["ref"])}</td><td>{esc(r["std"])}</td><td>{esc(r["act"])}</td></tr>'
        for r in adv)

    # 기타 이미지
    def fig(name, cap_txt, maxw=760):
        d = inline_image(workdir / "img" / name, maxw, 76)
        return f'<figure><img src="{d}"><figcaption>{esc(cap_txt)}</figcaption></figure>' if d else ""

    figs = "".join([
        fig("shots_01.jpg", "shots_01.jpg · 샷 보드"),
        fig("pacing_map.png", "pacing_map.png · 페이싱 맵"),
        fig("text_crops.jpg", "text_crops.jpg · 화면 텍스트 크롭"),
        fig("palette.jpg", "palette.jpg · 팔레트"),
    ])
    errors = m.get("errors") or []
    err_html = ("".join(f'<div class="warn">{esc(e)}</div>' for e in errors[:3]) if errors else "")

    ack = {"schema": "ack_v1", "kind": "rv_sian", "id": vid, "source": url,
           "approved_at": "", "approver": "주열", "notes": "reverse-video HTML 시안 승인"}
    ack_js = json.dumps(ack, ensure_ascii=False)

    w, h = f.get("width"), f.get("height")
    meta_line = " · ".join(x for x in [
        esc(channel),
        f"조회 {src.get('view_count')}" if src.get("view_count") is not None else "",
        f"좋아요 {src.get('like_count')}" if src.get("like_count") is not None else "",
        f"{w}x{h}" if w and h else "",
        f"{num(f.get('fps'),'{:.0f}')}fps" + (f" (실 프레임 {num(f.get('real_fps'),'{:.1f}')})" if f.get("real_fps") else ""),
        esc(f.get("vcodec") or ""),
    ] if x)

    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(vid)} 쇼츠 시안 — {esc(title)}</title><style>{CSS}</style></head><body><div class="wrap">
<div class="tag">reverse-video → HTML 시안 · rv_batch_383</div>
<h1>{esc(title)}</h1>
<div class="meta">{meta_line} · <a href="{esc(url)}" target="_blank" rel="noopener">{esc(url)}</a></div>
<div class="chips">{chips_html}</div>

<h2>1. 훅 (첫 5초)</h2>
<div class="imgrow" style="grid-template-columns:1fr 1fr">
{hook_html}
<figure style="margin:0;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px">
<h3 style="margin-top:0">첫 5초 실측</h3><ul class="pts">{''.join(f'<li>{p}</li>' for p in hook_pts)}</ul>
<div class="meta" style="margin-top:8px">우리 기준: §1 첫 컷 0.6~1.2초 · §4 첫 3초에 질문·숫자·장면</div></figure>
</div>

<h2>2. 샷 스토리보드 (샷 {len(shots)}개 · 컷 {sh.get('cuts', max(0, len(shots) - 1))}개)</h2>
<div class="grid">{''.join(cards)}</div>
<div class="meta" style="margin-top:8px">썸네일은 video.mp4 의 각 컷 35% 지점 프레임. 화면 텍스트는 OCR 원문(오인식 포함).{intent_note}</div>

<h2>3. 페이싱</h2>
<div class="bars">{''.join(bars)}</div>
<div class="legend"><span>컷 길이 비례 · 숫자는 초</span><span class="bad">빨간 밑줄 = 4초 초과(§7)</span>
<span>평균 {num(sh.get('mean'),'{:.2f}')}초 · 중앙 {num(sh.get('median'),'{:.2f}')}초 · p10 {num(sh.get('p10'),'{:.2f}')} · p90 {num(sh.get('p90'),'{:.2f}')} · 최단 {num(sh.get('min'),'{:.2f}')} · 최장 {num(sh.get('max'),'{:.2f}')}</span></div>
{err_html}

<h2>4. 화면 텍스트 · 자막</h2>
<table><tbody>
<tr><th style="width:170px">텍스트 있는 프레임</th><td>{pct((m.get('text') or {}).get('frames_with_text_pct'))} · 총 {(m.get('text') or {}).get('events')}개{kind_line}</td></tr>
<tr><th>자막</th><td>{cap.get('count')}개 · 분당 {num(cap.get('per_min'))} · 화면 점유 {pct(cap.get('on_screen_pct'))} · 단어 중앙 {num(cap.get('words_per_caption_median'))}개(최대 {cap.get('words_per_caption_max')}) · 유지 중앙 {num(cap.get('hold_median_s'),'{:.2f}')}초 · y {num(cap.get('y_centre_pct'))}% · 글자 높이 {num(cap.get('text_height_pct_of_frame'),'{:.2f}')}% ({cap.get('letter_height_px_at_1080w')}px@1080)</td></tr>
<tr><th>자막 색</th><td>{cap_sw}{(' · '.join(esc(c.get('hex')) for c in cap_col)) if cap_col else '-'}</td></tr>
</tbody></table>

<h2>5. 사운드</h2>
<table><tbody>{sound_html}</tbody></table>
<h3>확신 효과음 {len(sure)}개</h3>
<table><thead><tr><th>시각</th><th>측정 종류</th><th>CLAP 판정</th><th>p</th></tr></thead><tbody>{sfx_rows or '<tr><td colspan=4>-</td></tr>'}</tbody></table>

<h2>6. 색감</h2>
{sw_html}
<h3 style="margin-top:16px">우리 브랜드 색(BRAND_DESIGN_SYSTEM)</h3>
{sw_brand}
<div class="meta" style="margin-top:8px">어두운 배경 컷은 옐로 강조, 밝은 배경 컷은 잉크 외곽선으로 자막 가독성을 확보한다.</div>
<div class="meta">밝기 {num((m.get('colour') or {}).get('luma_mean'),'{:.3f}')} · 채도 {num((m.get('colour') or {}).get('saturation'),'{:.3f}')} · 따뜻함 {(m.get('colour') or {}).get('warmth')} · 어두운 프레임 {pct((m.get('colour') or {}).get('dark_frames_pct'))}</div>

<h2>7. 우리 기준 대비 · 적용 권장</h2>
<table><thead><tr><th style="width:120px">항목</th><th>레퍼런스 실측</th><th style="width:210px">우리 기준</th><th style="width:290px">적용 권장</th></tr></thead>
<tbody>{adv_html}</tbody></table>

<h2>8. 원본 측정 이미지</h2>
<div class="imgrow">{figs}</div>

<h2>9. 승인</h2>
<div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap">
<button onclick="var a={ack_js};a.approved_at=new Date().toISOString();var b=new Blob([JSON.stringify(a,null,1)],{{type:'application/json'}});var l=document.createElement('a');l.href=URL.createObjectURL(b);l.download='ack_sian_{esc(vid)}.json';l.click()">이 시안으로 제작</button>
<span class="meta">버튼은 ack_sian_{esc(vid)}.json 을 내려받는다(승인 기록용).</span>
</div>

<div class="foot">생성 {gen_at} · 작업폴더 {esc(workdir)} · 측정 reverse-video(measure.py·listen.py) · 수치는 자동 측정값이며 OCR·음악 장르는 오차가 있다.
이 문서는 외부 요청 없이 열린다(CDN 0·이미지 인라인).</div>
</div></body></html>"""


def build_index(scan_dir: Path, out: Path) -> int:
    files = sorted(glob.glob(str(scan_dir / "sian_*.html")))
    files = [f for f in files if Path(f).name != out.name]
    if not files:
        print(f"실패: {scan_dir} 에 sian_*.html 없음", file=sys.stderr)
        return 1
    cards = []
    for fp in files:
        p = Path(fp)
        txt = p.read_text(encoding="utf-8", errors="replace")
        mt = re.search(r"<h1>(.*?)</h1>", txt, re.S)
        title = re.sub(r"<[^>]+>", "", mt.group(1)).strip() if mt else p.stem
        chips = re.findall(r'<div class="chip"><b>(.*?)</b><span>(.*?)</span></div>', txt)
        chip_html = "".join(f'<span style="margin-right:10px;color:#9aa6b4;font-size:11.5px">{esc(k)} <b style="color:#e8edf3">{esc(v)}</b></span>'
                            for v, k in chips[:6])
        cards.append(f'<div class="card" style="padding:14px"><h3 style="margin:0 0 4px"><a href="{esc(p.name)}" style="color:#8ecbff">{esc(title)}</a></h3>'
                     f'<div style="color:#9aa6b4;font-size:11.5px">{esc(p.stem)} · {p.stat().st_size // 1024} KB</div>'
                     f'<div style="margin-top:8px">{chip_html}</div></div>')
    doc = (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>수집본 3편 시안 묶음</title>'
           f'<style>{CSS}</style></head><body><div class="wrap">'
           f'<div class="tag">rv_batch_383</div><h1>수집본 3편 — reverse-video 측정 · HTML 시안</h1>'
           f'<div class="meta">각 편을 눌러 컷 스토리보드·자막·사운드·적용 권장을 본다.</div>'
           f'<div class="grid" style="grid-template-columns:1fr;margin-top:16px">{"".join(cards)}</div>'
           f'<div class="foot">생성 {dt.datetime.now().strftime("%Y-%m-%d %H:%M")} · 파일 {len(files)}개</div></div></body></html>')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(doc, encoding="utf-8")
    print("ok index", out, out.stat().st_size, "bytes", len(files), "sians")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="reverse-video 측정 → 쇼츠 HTML 시안")
    ap.add_argument("--workdir", help="reverse-video 작업폴더(measures.json 이 있는 곳)")
    ap.add_argument("--out", required=True, help="출력 HTML 경로")
    ap.add_argument("--url", default="", help="원본 URL(없으면 measures.json source)")
    ap.add_argument("--index", action="store_true", help="--scan 폴더의 sian_*.html 로 묶음 페이지 생성")
    ap.add_argument("--scan", help="묶음 페이지로 묶을 폴더")
    ap.add_argument("--analyze-intent", action="store_true", help="Ollama 로 컷별 연출 의도 분석")
    ap.add_argument("--intent", default="", help="렌더에 쓸 intent JSON 경로(기본 <workdir>/intent_analysis.json)")
    ap.add_argument("--no-intent", action="store_true", help="연출 의도를 렌더하지 않는다")
    ap.add_argument("--intent-model", default=INTENT_MODEL)
    ap.add_argument("--intent-host", default="")
    ap.add_argument("--intent-force", action="store_true")
    ap.add_argument("--intent-limit", type=int, default=0)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    if a.index:
        scan = Path(a.scan or out.parent)
        return build_index(scan, out)

    if not a.workdir:
        print("실패: --workdir 필요", file=sys.stderr)
        return 2
    wd = Path(a.workdir)
    mp = wd / "measures.json"
    if not mp.is_file():
        print(f"실패: {mp} 없음", file=sys.stderr)
        return 1
    try:
        m = load(wd)
    except Exception as e:
        print(f"실패: measures.json 읽기 오류 {e}", file=sys.stderr)
        return 1
    try:
        if a.analyze_intent:
            idoc = analyze_intents(m, wd, model=a.intent_model or INTENT_MODEL,
                                   host=(a.intent_host or None), force=a.intent_force, limit=a.intent_limit)
            print(f"intent {idoc['meta']['filled']}/{idoc['meta']['shots']} filled cached={idoc['meta']['cached']} "
                  f"failed={idoc['meta']['failed']} host={idoc['host_state']}")
            m["_intents"] = idoc
        intents = {} if a.no_intent else (m.get("_intents") or load_intents(Path(a.intent) if a.intent else intent_path(wd)))
        doc = build_html(m, wd, a.url, intents=intents)
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"실패: HTML 생성 오류 {e}", file=sys.stderr)
        return 1
    out.write_text(doc, encoding="utf-8")
    print(f"ok html {out} {out.stat().st_size} bytes shots={len(shots_of(m))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
