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
# 뜨하하 채널 톤: 밝고 자연스러운 한국어 쇼츠 내레이터 (스타일 지시는 읽지 않고 톤으로만 반영된다)
DEFAULT_STYLE = ("밝고 자연스러운 한국어 쇼츠 내레이터 톤으로, 친구에게 꿀템을 추천하듯 경쾌하고 약간 빠르게, "
                 "과장된 광고 톤이나 기계적인 억양 없이 말해 주세요")
SAMPLE_RATE = 24000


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
# systemInstruction 도 400 으로 거절한다. 3.x 는 오디오 태그 한 개만 붙이면 대본만 정확히 읽는다.
# gemini-2.5 TTS 는 "지시문:\n대본" 형식을 톤으로만 반영한다.
DEFAULT_TAG = "[bright and cheerful]"


def prompt_mode(model: str) -> str:
    return "style" if model.startswith("gemini-2.5") else "tag"


def build_prompt(text: str, style: str | None = None, model: str = "gemini-2.5-flash-preview-tts",
                 tag: str | None = None) -> str:
    if prompt_mode(model) == "tag":
        return f"{(tag or DEFAULT_TAG).strip()} {text.strip()}"
    return f"{(style or DEFAULT_STYLE).strip()}:\n{text.strip()}"


def synth(text: str, out_wav: Path, voice: str | None = None, style: str | None = None,
          tries: int = 2, wait: float = 3.0, model_list: list[str] | None = None) -> str:
    """text -> out_wav(24kHz mono). 성공한 모델 이름을 돌려준다. 전부 실패하면 GeminiTTSError."""
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    for model in (model_list or models()):
        prompt = build_prompt(text, style, model)
        for k in range(tries):
            try:
                pcm = _call(model, prompt, voice or DEFAULT_VOICE)
                # 지시문을 읽어 버린 사고 방지: 한국어 기준 초당 ~2자보다 훨씬 길면 실패로 본다
                if len(pcm) / (SAMPLE_RATE * 2) > max(4.0, len(text) * 0.35):
                    raise GeminiTTSError(f"{model}: 음성이 대본보다 지나치게 깁니다(지시문 낭독 의심)")
                if len(pcm) < SAMPLE_RATE * 2 * 0.2:      # 0.2초 미만이면 비정상
                    raise GeminiTTSError(f"{model}: 오디오가 너무 짧습니다 ({len(pcm)} bytes)")
                with wave.open(str(out_wav), "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(SAMPLE_RATE)
                    w.writeframes(pcm)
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
    """대본 전체를 한 번에 읽은 16bit mono PCM 을 씬 대본(texts) 개수만큼 자른다.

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
    bounds = [0] + [c * hop for c in cuts] + [len(a)]
    return [a[bounds[i]:bounds[i + 1]].tobytes() for i in range(n)]


def synth_script(texts: list[str], voice: str | None = None, style: str | None = None,
                 model: str | None = None, tries: int = 2) -> tuple[list[bytes], str]:
    """씬 대본 목록 -> (씬별 PCM 목록, 모델). 요청은 모델당 1회 (Phase 24).
    대본은 줄바꿈으로 이어 붙여 씬 사이에 자연스러운 쉼이 생기게 한다."""
    import tempfile
    full = "\n".join(t.strip() for t in texts if t.strip())
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "all.wav"
        used = synth(full, f, voice=voice, style=style, tries=tries, model_list=[model] if model else None)
        pcm = read_pcm(f)
    parts = split_pcm(pcm, texts)
    short = [i for i, p in enumerate(parts) if len(p) < SAMPLE_RATE * 2 * 0.2]
    if short:
        raise GeminiTTSError(f"{used}: 씬 나누기 실패(0.2초 미만 조각 {len(short)}개)")
    return parts, used
