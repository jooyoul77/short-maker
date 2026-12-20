"""Gemini TTS (Phase 23) — 무료 티어 GEMINI_API_KEY 로 감정/스타일 프롬프트 한국어 내레이션.

- 표준 라이브러리(urllib)만 사용. 키는 절대 로그에 남기지 않는다(에러 메시지에서도 마스킹).
- 응답은 24kHz/16bit/mono PCM(base64) -> wav 로 저장. 이후 tts.py 가 48kHz 스테레오로 변환한다.
- 한도 초과(429)·모델 없음(404)·네트워크 오류 시 다음 모델로, 전부 실패하면 GeminiTTSError
  -> tts.py 가 edge-tts 로 자동 폴백한다.

Phase 24 (chopper_v2 가 edge 로 폴백된 원인): 키·모델명은 정상이었고, 무료 티어 한도가
  GenerateRequestsPerDayPerProjectPerModel-FreeTier = 모델당 하루 10회 인데 씬마다 1회씩 요청(11씬 = 11회)해서
  어느 모델이든 영상 1편을 끝까지 만들 수 없었다(세 모델 모두 429).
  -> 영상 전체 대본을 '요청 1회'로 합성하고 split_pcm() 으로 씬 경계(말 사이 쉼)에서 잘라 씬별 wav 를 만든다.
     (모델당 하루 10편, 세 모델이면 30편)
  -> 하루 한도(PerDay) 429 를 받은 모델은 retryDelay 동안 studio/state/gemini_quota.json 에 기록해 다시 두드리지 않는다.
     분당 한도(PerMinute)는 retryDelay(<=65초)만큼 기다렸다가 한 번 더 시도한다.
"""
from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# 위에서부터 시도. GEMINI_TTS_MODEL 환경변수(쉼표 구분)로 바꿀 수 있다.
# 무료 티어 실측(2026-12-03): 2.5-flash-preview-tts 는 하루 10회(영상 1편) 한도 -> 3.8-flash 를 먼저 쓴다.
MODELS = ["gemini-3.8-flash-tts", "gemini-2.5-flash-preview-tts", "gemini-3.8-flash-lite-tts"]
DEFAULT_VOICE = "Kore"
# 스타일은 "태그 고르기" 에만 쓴다(#148). 이 문장도 프롬프트에 들어가지 않는다 — 3.x 와 2.5 모두 지시문을 소리 내 읽은 사고가 있었다.
DEFAULT_STYLE = "밝고 경쾌하게"
SAMPLE_RATE = 24000

def parallel_limit() -> int:
    try: n = int(os.environ.get("GEMINI_TTS_PARALLEL", "3"))
    except ValueError: n = 3
    return max(1, min(4, n))

def synth_many(texts, out_paths, *, voice=None, style=None, max_workers=None, synth_fn=None, model_list=None) -> dict:
    from concurrent.futures import ThreadPoolExecutor
    fn, abort, t0 = synth_fn or synth, threading.Event(), time.time()
    def job(i):
        p = str(out_paths[i])
        if abort.is_set(): return {"i": i, "path": p, "ok": False, "model": "", "error": "cancelled"}
        kw = {"voice": voice, "style": style, **({"model_list": model_list} if model_list else {})}
        try: return {"i": i, "path": p, "ok": True, "model": fn(texts[i], out_paths[i], **kw), "error": ""}
        except Exception as e:
            if isinstance(e, GeminiQuotaError) and e.per_day: abort.set()
            return {"i": i, "path": p, "ok": False, "model": "", "error": str(e)[:200]}
    with ThreadPoolExecutor(max_workers=max_workers or parallel_limit()) as ex: results = list(ex.map(job, range(len(texts))))
    ok = sum(r["ok"] for r in results)
    return {"results": results, "ok": ok, "failed": len(results) - ok, "aborted": abort.is_set(), "seconds": round(time.time() - t0, 2)}


class GeminiTTSError(RuntimeError):
    pass


class GeminiQuotaError(GeminiTTSError):
    def __init__(self, msg: str, per_day: bool = False, retry: float | None = None):
        super().__init__(msg)
        self.per_day, self.retry = per_day, retry


def _quota_info(raw: str) -> tuple[bool, float | None, str]:
    """429 본문 -> (하루 한도인가, retryDelay 초, quotaId)."""
    try:
        err = json.loads(raw).get("error", {})
    except Exception:
        return ("PerDay" in raw), None, ""
    qid, retry = "", None
    for d in err.get("details", []) or []:
        for v in d.get("violations", []) or []:
            qid = qid or str(v.get("quotaId") or "")
        if d.get("retryDelay"):
            m = re.match(r"([\d.]+)s", str(d["retryDelay"]))
            retry = float(m.group(1)) if m else None
    return ("PerDay" in qid), retry, qid


# ---- 하루 한도 기록 (한도 초과 모델을 같은 날 다시 두드리지 않는다) ----
def _quota_file() -> Path:
    from studio.core.paths import STATE
    return STATE / "gemini_quota.json"


def quota_load() -> dict:
    f = _quota_file()
    try:
        d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except Exception:
        d = {}
    now = time.time()
    return {m: u for m, u in d.items() if isinstance(u, (int, float)) and u > now}


def quota_mark(model: str, seconds: float | None) -> None:
    d = quota_load()
    d[model] = time.time() + (seconds if seconds and seconds > 0 else 6 * 3600)
    f = _quota_file()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(d, indent=2), encoding="utf-8")
    except OSError:
        pass


def available_models(order: list[str]) -> tuple[list[str], list[str]]:
    """(쓸 수 있는 모델, 오늘 한도가 끝나 건너뛰는 모델)."""
    q = quota_load()
    return [m for m in order if m not in q], [m for m in order if m in q]


def _key() -> str:
    from studio import env
    k = env.get("GEMINI_API_KEY")
    if not k:
        raise GeminiTTSError("GEMINI_API_KEY 가 없습니다 (studio/.env).")
    return k


def _scrub(msg: str) -> str:
    return re.sub(r"key=[A-Za-z0-9._-]+", "key=***", msg)


def models() -> list[str]:
    env_m = os.environ.get("GEMINI_TTS_MODEL", "").strip()
    return [m.strip() for m in env_m.split(",") if m.strip()] or list(MODELS)


def _call(model: str, prompt: str, voice: str, timeout: float = 90) -> bytes:
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }
    req = urllib.request.Request(API.format(model=model), data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": _key()})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        detail = _scrub(raw[:300])
        if e.code == 429:
            per_day, retry, qid = _quota_info(raw)
            raise GeminiQuotaError(f"{model}: 한도 초과(429 {qid or 'RESOURCE_EXHAUSTED'}"
                                   + (f", {retry:.0f}초 뒤 재시도 가능" if retry else "") + ")",
                                   per_day=per_day, retry=retry) from e
        raise GeminiTTSError(f"{model}: HTTP {e.code} {detail}") from e
    except Exception as e:  # 네트워크
        raise GeminiTTSError(f"{model}: {type(e).__name__}: {_scrub(str(e))[:200]}") from e
    try:
        for part in d["candidates"][0]["content"]["parts"]:
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                return base64.b64decode(inline["data"])
    except (KeyError, IndexError, TypeError):
        pass
    raise GeminiTTSError(f"{model}: 오디오가 없는 응답 {_scrub(json.dumps(d, ensure_ascii=False))[:200]}")


# Phase 23 실측(Whisper 받아쓰기): gemini-3.x TTS 는 자연어 스타일 지시문(한국어·영어 모두)을 그대로 읽어 버리고
# systemInstruction 도 400 으로 거절한다.
# #148: 2.5 로 폴백하면 "지시문: 대본" 형식(줄바꿈 포함)의 한국어 지시문이 contents 에 그대로 들어가 읽힐 수 있었다
#   (bag_sealer_v1 n01 에서 whisper 가 "밝고 친절하게" 를 들었다). 그래서 모든 모델이 같은 `"{tag} {대본}"` 한 가지만 쓴다.
#   gemini_style 은 STYLE_TAGS 키워드로 tag 를 고르는 데만 쓰고, 문장은 절대 프롬프트에 넣지 않는다.
DEFAULT_TAG = "[bright and cheerful]"
CALM_TAG = "[calm and clear]"
WARM_TAG = "[warm and friendly]"
STYLE_TAGS: list[tuple[tuple[str, ...], str]] = [
    (("밝", "경쾌", "신나", "활기", "홈쇼핑", "아나운서"), DEFAULT_TAG),
    (("차분", "정중", "뉴스", "단호"), CALM_TAG),
    (("따뜻", "포근"), WARM_TAG),
]
_TAG_RE = re.compile(r"^\[[a-z][a-z ]{0,30}\]$")


def prompt_mode(model: str) -> str:
    return "tag"


def pick_tag(style: str | None) -> tuple[str, bool]:
    """gemini_style -> (오디오 태그, 문장을 버렸는가). 표 밖의 문장은 버리고 기본 태그를 쓴다."""
    st = (style or "").strip()
    if not st:
        return DEFAULT_TAG, False
    if _TAG_RE.match(st):
        return st, False
    for keys, tag in STYLE_TAGS:
        if any(k in st for k in keys):
            return tag, False
    return DEFAULT_TAG, True


def build_prompt(text: str, style: str | None = None, model: str = "gemini-2.5-flash-preview-tts",
                 tag: str | None = None, info: dict | None = None) -> str:
    """모든 모델 공통: `"{tag} {대본}"`. style 문장은 들어가지 않는다. info 가 있으면 style_dropped 를 남긴다."""
    t, dropped = (tag.strip(), False) if tag else pick_tag(style)
    if info is not None:
        info["style_dropped"] = dropped
        info["tag"] = t
    return f"{t} {text.strip()}"


# 길이 가드(요청 1건 기준 글자/초). 지시문 낭독은 이 식으로 잡히지 않는다(앞 2초 정도는 비율을 거의 못 바꾼다).
# 지시문 낭독을 잡는 것은 split_by_words 의 프리앰블 제거와 align_qwen 의 대본 일치 게이트다.
CPS_MIN, CPS_MAX = 2.3, 8.5


def synth(text: str, out_wav: Path, voice: str | None = None, style: str | None = None,
          tries: int = 2, wait: float = 3.0, model_list: list[str] | None = None,
          info: dict | None = None) -> str:
    """text -> out_wav(24kHz mono). 성공한 모델 이름을 돌려준다. 전부 실패하면 GeminiTTSError.
    info 가 있으면 model·prompt_mode·prompt_head(앞 40자)·chars·audio_sec·style_dropped 를 채운다(키 원문 없음)."""
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    chars = _weight(text)
    for model in (model_list or models()):
        meta: dict = {}
        prompt = build_prompt(text, style, model, info=meta)
        for k in range(tries):
            try:
                pcm = _call(model, prompt, voice or DEFAULT_VOICE)
                sec = len(pcm) / (SAMPLE_RATE * 2)
                if len(pcm) < SAMPLE_RATE * 2 * 0.2:      # 0.2초 미만이면 비정상
                    raise GeminiTTSError(f"{model}: 오디오가 너무 짧습니다 ({len(pcm)} bytes)")
                if chars >= 6 and not (CPS_MIN <= chars / sec <= CPS_MAX):
                    raise GeminiTTSError(f"{model}: 글자/초 {chars / sec:.1f} 가 {CPS_MIN}~{CPS_MAX} 밖입니다"
                                         f"(대본 {chars}자, 음성 {sec:.1f}초)")
                write_pcm(out_wav, pcm)
                if info is not None:
                    info.update(model=model, prompt_mode=prompt_mode(model), prompt_head=prompt[:40], chars=chars,
                                audio_sec=round(sec, 2), style_dropped=meta.get("style_dropped", False))
                return model
            except GeminiQuotaError as e:
                errors.append(str(e))
                if e.per_day:
                    quota_mark(model, e.retry)          # 하루 한도: 오늘은 이 모델을 다시 두드리지 않는다
                elif e.retry and e.retry <= 65 and k < tries - 1:
                    time.sleep(e.retry + 1)             # 분당 한도: 잠깐 기다렸다가 한 번 더
                    continue
                break                                   # 한도 초과: 같은 모델 재시도 없이 다음 모델
            except GeminiTTSError as e:
                errors.append(str(e))
                if "HTTP 404" in str(e) or "HTTP 400" in str(e):
                    break
                if k < tries - 1:
                    time.sleep(wait)
    raise GeminiTTSError("Gemini TTS 실패:\n  " + "\n  ".join(errors[-4:]))


# --------------------------------------------------------------------- Phase 24: 한 번에 합성 -> 씬별로 자르기
def read_pcm(wav_path: Path) -> bytes:
    with wave.open(str(wav_path), "rb") as w:
        return w.readframes(w.getnframes())


def write_pcm(wav_path: Path, pcm: bytes, sr: int = SAMPLE_RATE) -> None:
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)


def _weight(text: str) -> int:
    return max(1, len(re.sub(r"[\s.,?!~…·'\"]", "", text)))


def split_pcm(pcm: bytes, texts: list[str], sr: int = SAMPLE_RATE, hop_ms: int = 10,
              window: float = 0.9) -> list[bytes]:
    """[에너지 방식 — ASR(whisper)을 못 쓸 때만 쓴다. 기본은 split_by_words] 대본 전체를 한 번에 읽은 16bit mono PCM 을 씬 대본(texts) 개수만큼 자른다.

    1) 말소리 구간(처음~끝 유성음) 길이를 씬 글자 수 비율로 나눠 경계 예상 위치(target)를 잡고
    2) target ±window 초(단, 이웃 경계 예상 위치와의 가운데를 넘지 않음) 안에서 조용한 구간을 찾는다.
       점수 = 쉼 길이(최대 0.4초) - 0.25 x 예상 위치와의 거리 -> 문장 사이 '진짜 쉼'을 어절 사이 짧은 틈보다 우선,
       쉼이 없으면(문장 중간에서 씬이 나뉜 경우) 가장 작은 소리 프레임.
    항상 len(texts) 조각을 돌려준다. 앞뒤 무음은 tts.trim_silence 가 정리한다.
    """
    from array import array
    n = len(texts)
    if n <= 1:
        return [pcm]
    a, bounds = _energy_bounds(pcm, texts, sr, hop_ms, window)
    return [a[bounds[i]:bounds[i + 1]].tobytes() for i in range(n)]


def _energy_bounds(pcm: bytes, texts: list[str], sr: int = SAMPLE_RATE, hop_ms: int = 10, window: float = 0.9):
    """(샘플 배열, 경계 샘플 인덱스 [0, c1, …, 끝]) — split_pcm 의 본체."""
    from array import array
    n = len(texts)
    a = array("h")
    a.frombytes(pcm[: len(pcm) // 2 * 2])
    hop = max(1, sr * hop_ms // 1000)
    nf = len(a) // hop
    if nf < n * 4:
        raise GeminiTTSError(f"오디오가 너무 짧아 {n}씬으로 나눌 수 없습니다 ({len(a) / sr:.2f}s)")
    eng = [sum(abs(x) for x in a[i * hop:(i + 1) * hop]) / hop for i in range(nf)]
    peak = sorted(eng)[int(nf * 0.95)] or 1.0
    thr = max(peak * 0.06, 60.0)
    voiced = [i for i, e in enumerate(eng) if e > thr]
    first, last = (voiced[0], voiced[-1]) if voiced else (0, nf - 1)
    w = [_weight(t) for t in texts]
    tot = float(sum(w))
    span = max(1, last - first)
    targets, cum = [], 0
    for i in range(n - 1):
        cum += w[i]
        targets.append(first + int(span * cum / tot))
    win = max(3, int(window * 1000 / hop_ms))
    min_seg = max(2, int(0.25 * 1000 / hop_ms))
    sec = hop_ms / 1000
    cuts: list[int] = []
    for i, target in enumerate(targets):
        prev_t = targets[i - 1] if i > 0 else first
        next_t = targets[i + 1] if i + 1 < len(targets) else last
        lo = max((cuts[-1] if cuts else first) + min_seg, target - win, (prev_t + target) // 2)
        hi = min(last - min_seg * (len(targets) - i - 1) - 1, target + win, (target + next_t + 1) // 2)
        if hi <= lo:
            lo, hi = max((cuts[-1] if cuts else first) + 1, target - 1), max((cuts[-1] if cuts else first) + 2, target + 1)
        best, best_score = None, None
        j = lo
        while j < hi:                                 # 조용한 구간(run) 찾기
            if eng[j] <= thr:
                k = j
                while k < hi and eng[k] <= thr:
                    k += 1
                mid = (j + k) // 2
                score = min((k - j) * sec, 0.4) - 0.25 * abs(mid - target) * sec
                if best_score is None or score > best_score:
                    best, best_score = mid, score
                j = k
            else:
                j += 1
        if best is None:                              # 쉼이 없다: 가장 작은 소리 프레임(3프레임 합)
            def sm(x):
                return sum(eng[max(0, x - 1):x + 2])
            best = min(range(lo, max(lo + 1, hi)), key=lambda x: (sm(x), abs(x - target)))
        cuts.append(best)
    return a, [0] + [c * hop for c in cuts] + [len(a)]


# --------------------------------------------------------------------- #148: ASR 기반 씬 분할
ASR_MAP_MIN = 0.60          # 매핑된 토큰이 이보다 적으면 에너지 방식으로 되돌린다
PREAMBLE_MIN_SEC = 0.30
PREAMBLE_OVERLAP_MAX = 0.30
_MAX_SKIP = 2               # align_qwen.MAX_SKIP 과 같은 값 (이 모듈은 표준 라이브러리만 쓴다)
_FIRST_SKIP = 10            # 첫 토큰만은 앞머리 낭독(프리앰블) 때문에 더 멀리서 찾는다


def _norm(s: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", str(s).lower())


def _related(token: str, unit: str) -> bool:
    """align_qwen._related 와 같은 규칙(접두 2자 일치/포함)."""
    return token[:2] == unit[:2] or unit in token or token in unit


def _map_tokens(tokens: list[str], heard: list[str]) -> list[int | None]:
    """대본 토큰 -> heard 단어 인덱스(순서 보존, heard 쪽 skip 최대 2. 아직 매핑이 없을 때는 앞머리 낭독을 위해 더 멀리)."""
    out: list[int | None] = []
    j = 0
    mapped = False
    for tok in tokens:
        nt = _norm(tok)
        if not nt:
            out.append(None)
            continue
        limit = _MAX_SKIP if mapped else _FIRST_SKIP
        hit = None
        k, skipped = j, 0
        while k < len(heard) and skipped <= limit:
            nu = _norm(heard[k])
            if nu and (_related(nt, nu) and (skipped <= _MAX_SKIP or len(nt) >= 2)):
                hit = k
                break
            if nu:
                skipped += 1
            k += 1
        if hit is None:
            out.append(None)
        else:
            out.append(hit)
            j = hit + 1
            mapped = True
    return out


SNAP_RADIUS = 0.30          # ASR 가운데 경계를 조용한 구간으로 당겨 올 최대 거리(초)


def _snapper(a, sr: int, hop_ms: int = 10):
    """whisper 단어 시각은 쉼 근처에서 0.1~1초 어긋난다(실측: 단어 끝이 쉼을 먹거나 첫 단어 시작이 쉼 앞으로 당겨진다).
    그래서 ASR 로는 '어느 쉼인가'(= 이전 씬 마지막 단어 시작 ~ 다음 씬 첫 단어 끝)만 정하고, 정확한 위치는 그 안에서
    가장 긴 조용한 구간 가운데로 잡는다. 쉼이 없으면 ASR 가운데 ±SNAP_RADIUS, 그래도 없으면 ASR 가운데 그대로."""
    hop = max(1, sr * hop_ms // 1000)
    nf = len(a) // hop
    eng = [sum(abs(x) for x in a[i * hop:(i + 1) * hop]) / hop for i in range(nf)]
    peak = sorted(eng)[int(nf * 0.95)] if eng else 1.0
    thr = max((peak or 1.0) * 0.06, 60.0)
    sec = hop_ms / 1000

    def runs(lo_t: float, hi_t: float, min_run: float):
        lo, hi = max(0, int(lo_t / sec)), min(nf, int(hi_t / sec) + 1)
        out, j = [], lo
        while j < hi:
            if eng[j] <= thr:
                k = j
                while k < hi and eng[k] <= thr:
                    k += 1
                if (k - j) * sec >= min_run:
                    out.append(((k - j) * sec, (j + k) // 2 * sec))
                j = k
            else:
                j += 1
        return out

    def snap(center: float, radius: float = SNAP_RADIUS, lo: float | None = None, hi: float | None = None,
             min_run: float = 0.06) -> float:
        """lo~hi(없으면 center±radius) 안에서 가장 긴 조용한 구간의 가운데. 없으면 center."""
        a_, b_ = (center - radius, center + radius) if lo is None or hi is None else (min(lo, hi), max(lo, hi))
        best = None
        for ln, mid in runs(a_, b_, min_run):
            score = min(ln, 0.6) - 0.1 * abs(mid - center)
            if best is None or score > best[0]:
                best = (score, mid)
        return best[1] if best else center

    return snap


_NUM_FRAG = re.compile(r"^[\d,.%]+")


def merge_numeric_words(words: list[dict]) -> list[dict]:
    """ASR 가 '1', '.46%,' 처럼 쪼개 적은 숫자를 한 단어로 합치고 한글 읽기('일쩜사육퍼센트')로 바꾼다.
    대본(tts_text)은 숫자를 한글로 읽어 적는데 ASR 은 아라비아로 적어 매핑률이 10/66 까지 떨어졌다
    (2026-12-20 nasdaq: 매핑 실패 → 글자 수 비례 에너지 분할 → '1.23퍼센트' 가 다음 컷으로 넘어갔다)."""
    try:
        from ai_gateway.tts_numbers import to_spoken
    except Exception:  # noqa: BLE001
        return list(words or [])
    out: list[dict] = []
    for w in words or []:
        t = str(w.get("w", "")).strip()
        prev = out[-1] if out else None
        if (prev is not None and re.search(r"\d$", str(prev["w"]).rstrip(",.")) and _NUM_FRAG.match(t)
                and re.match(r"^[.,%]|\d", t) and re.search(r"\d|%", str(prev["w"])) and (t[0] in ".,%" or t[0].isdigit())
                and not re.search(r"[가-힣]$", str(prev["w"]))):
            prev["w"] = str(prev["w"]) + t
            prev["end"] = w.get("end", prev["end"])
        else:
            out.append(dict(w))
    for w in out:
        if re.search(r"\d", str(w["w"])):
            w["w"] = to_spoken(str(w["w"]))
    return out


def split_by_words(pcm: bytes, texts: list[str], words: list[dict], sr: int = SAMPLE_RATE) -> tuple[list[bytes], dict]:
    """전체 오디오(pcm)를 단어 시각(words=[{"w","start","end"}])로 씬(texts) 경계에서 자른다. whisper 호출 없음.

    경계 = 씬 i 의 마지막 매핑 단어 end 와 씬 i+1 의 첫 매핑 단어 start 의 가운데.
    프리앰블(대본 앞에 낭독된 지시문)은 잘라낸다. 매핑이 60% 미만이면 에너지 방식(split_pcm)으로 되돌린다(예외 없음).
    반환 (parts, info) — info: source·preamble_sec·mapped·fallback_bounds·suspect·bounds."""
    from array import array
    n = len(texts)
    a = array("h")
    a.frombytes(pcm[: len(pcm) // 2 * 2])
    total = len(a)
    dur = total / sr

    def energy(why: str, mapped: str = "0/0") -> tuple[list[bytes], dict]:
        parts = split_pcm(pcm, texts, sr)
        return parts, {"source": "energy", "preamble_sec": 0.0, "mapped": mapped, "fallback_bounds": [],
                       "suspect": [], "bounds": [], "why": why}

    if n <= 1:
        return [pcm], {"source": "energy", "preamble_sec": 0.0, "mapped": "0/0", "fallback_bounds": [],
                       "suspect": [], "bounds": [], "why": "씬 1개"}
    toks: list[str] = []
    owner: list[int] = []
    for i, t in enumerate(texts):
        for w in t.split():
            if _norm(w):
                toks.append(w)
                owner.append(i)
    words = merge_numeric_words(words)
    heard = [str(w.get("w", "")) for w in words or []]
    if not toks or not heard:
        return energy("ASR 단어 없음")
    idx = _map_tokens(toks, heard)
    got = sum(1 for x in idx if x is not None)
    mapped_s = f"{got}/{len(toks)}"
    if got / len(toks) < ASR_MAP_MIN:
        return energy(f"매핑률 {got / len(toks):.0%} < {ASR_MAP_MIN:.0%}", mapped_s)
    first = [None] * n      # 씬별 첫·마지막 매핑 단어 인덱스
    last = [None] * n
    for tok_i, wi in enumerate(idx):
        if wi is None:
            continue
        o = owner[tok_i]
        first[o] = wi if first[o] is None else min(first[o], wi)
        last[o] = wi if last[o] is None else max(last[o], wi)

    tails_unmapped = [False] * n      # 씬의 마지막/첫 토큰이 ASR 과 매핑되지 않았나
    heads_unmapped = [False] * n
    seen_head: set[int] = set()
    for tok_i, wi in enumerate(idx):
        o = owner[tok_i]
        if o not in seen_head:
            seen_head.add(o)
            heads_unmapped[o] = wi is None
        tails_unmapped[o] = wi is None
    snap = _snapper(a, sr)
    # 프리앰블: 첫 매핑 단어 앞에 대본과 상관없는 단어가 있으면 지시문 낭독으로 본다
    pre_sec = 0.0
    firsts = [f for f in first if f is not None]
    if firsts:
        f0 = min(firsts)
        t0 = float(words[f0]["start"])
        before = [h for h in heard[:f0] if _norm(h)]
        if t0 >= PREAMBLE_MIN_SEC and before:
            head = [t for t in toks[:8]]
            rel = sum(1 for h in before if any(_related(_norm(t), _norm(h)) for t in head if _norm(t)))
            if rel / len(before) < PREAMBLE_OVERLAP_MAX:
                pre_sec = round(max(0.0, min(snap(t0 - 0.08, 0.2), t0)), 3)

    fb_bounds: list[int] = []
    ebounds = None
    cuts: list[float] = []
    for i in range(n - 1):
        e_prev = next((float(words[last[k]]["end"]) for k in range(i, -1, -1) if last[k] is not None
                       and (k == i)), None)
        s_next = next((float(words[first[k]]["start"]) for k in range(i + 1, i + 2) if first[k] is not None), None)
        # 숫자 토큰('일쩜이삼퍼센트')은 ASR 이 '1.23%' 로 적어 매핑이 안 된다. 씬의 꼬리·머리 토큰이 비면
        # 마지막/첫 '매핑된' 단어에서 자르다 숫자를 이웃 씬으로 흘린다(2026-12-20 nasdaq: 1.23퍼센트 올랐습니다 가 다음 컷으로 이동).
        # 비매핑 가장자리는 이웃 씬의 매핑 단어 쪽 경계(= 사이 ASR 단어는 모두 비매핑 가장자리 소유)로 자른다.
        if e_prev is not None and s_next is not None:
            tail_gap = tails_unmapped[i] and first[i + 1] - last[i] > 1
            head_gap = heads_unmapped[i + 1] and first[i + 1] - last[i] > 1
            if tail_gap and not head_gap:
                e_prev = float(words[first[i + 1] - 1]["end"])
            elif head_gap and not tail_gap:
                s_next = float(words[last[i] + 1]["start"])
        if e_prev is None or s_next is None:
            if ebounds is None:
                try:
                    ebounds = _energy_bounds(pcm, texts, sr)[1]
                except GeminiTTSError:
                    ebounds = [round(dur * k / n * sr) for k in range(n + 1)]
            cuts.append(ebounds[i + 1] / sr)
            fb_bounds.append(i)
        else:
            mid = (e_prev + s_next) / 2 if s_next >= e_prev else s_next
            ls = float(words[last[i]]["start"])
            fe = float(words[first[i + 1]]["end"])
            c = snap(mid, lo=ls, hi=fe, min_run=0.08)
            cuts.append(c if c != mid else snap(mid))
    # 단조 보정 + 범위
    lo = pre_sec
    sample_cuts: list[int] = []
    for c in cuts:
        c = min(max(c, lo + 0.05), dur - 0.05)
        sample_cuts.append(int(round(c * sr)))
        lo = c
    bounds = [int(round(pre_sec * sr))] + sample_cuts + [total]
    parts = [a[bounds[i]:bounds[i + 1]].tobytes() for i in range(n)]
    # 씬별 글자/초 점검 (고치지 않고 보고만)
    rates = []
    for i, p in enumerate(parts):
        sec = len(p) / 2 / sr
        rates.append(_weight(texts[i]) / sec if sec > 0 else 0.0)
    med = sorted(rates)[len(rates) // 2] or 1.0
    suspect = [(i, round(r / med, 2)) for i, r in enumerate(rates) if not (0.45 <= r / med <= 2.2)]
    return parts, {"source": "asr", "preamble_sec": pre_sec, "mapped": mapped_s, "fallback_bounds": fb_bounds,
                   "suspect": suspect, "bounds": [round(b / sr, 3) for b in bounds]}


def _asr_words(pcm: bytes, sr: int = SAMPLE_RATE) -> list[dict] | None:
    """전체 오디오의 단어 시각 (studio.pipeline.align.transcribe, 지연 import). 못 쓰면 None -> 에너지 방식."""
    import tempfile
    try:
        from studio.pipeline import align
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "all.wav"
            write_pcm(f, pcm, sr)
            ws, _eng = align.transcribe(str(f), os.environ.get("SHORTS_TTS_ASR_MODEL", "large-v3"), log=lambda *_: None)
        return [{"w": w, "start": float(s), "end": float(e)} for w, s, e in ws]
    except Exception as e:  # faster-whisper 미설치·모델 없음·ffmpeg 실패
        print(f"  [tts] ASR 분할 불가 -> 에너지 방식: {type(e).__name__}: {str(e)[:100]}")
        return None


def synth_script(texts: list[str], voice: str | None = None, style: str | None = None,
                 model: str | None = None, tries: int = 2, cut: str = "asr",
                 asr=None) -> tuple[list[bytes], str, dict]:
    """씬 대본 목록 -> (씬별 PCM 목록, 모델, info). 요청은 모델당 1회 (Phase 24).
    빈 대본 씬은 호출 전에 걸러낸다(info["kept"] = 남은 씬의 원래 인덱스). 대본은 줄바꿈으로 이어 붙인다.
    cut="asr"(기본)은 whisper 단어 시각으로, "energy" 는 조용한 구간으로 자른다. asr 는 테스트용 (pcm)->단어목록 함수."""
    import tempfile
    kept = [i for i, t in enumerate(texts) if t and t.strip()]
    if not kept:
        raise GeminiTTSError("합성할 대본이 없습니다(모든 씬이 빈 문자열)")
    clean = [texts[i].strip() for i in kept]
    full = "\n".join(clean)
    sinfo: dict = {}
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "all.wav"
        used = synth(full, f, voice=voice, style=style, tries=tries, model_list=[model] if model else None, info=sinfo)
        pcm = read_pcm(f)
    words = None
    if cut == "asr":
        words = (asr or _asr_words)(pcm)
    if words:
        parts, info = split_by_words(pcm, clean, words)
    else:
        parts = split_pcm(pcm, clean)
        info = {"source": "energy", "preamble_sec": 0.0, "mapped": "0/0", "fallback_bounds": [], "suspect": [],
                "bounds": [], "why": "ASR 없음" if cut == "asr" else "cut=energy"}
    short = [i for i, p in enumerate(parts) if len(p) < SAMPLE_RATE * 2 * 0.2]
    if short:
        raise GeminiTTSError(f"{used}: 씬 나누기 실패(0.2초 미만 조각 {len(short)}개)")
    info.update(kept=kept, synth=sinfo)
    return parts, used, info
