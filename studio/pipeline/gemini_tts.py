"""Gemini TTS (Phase 23) — 무료 티어 GEMINI_API_KEY 로 감정/스타일 프롬프트 한국어 내레이션.

- 표준 라이브러리(urllib)만 사용. 키는 절대 로그에 남기지 않는다(에러 메시지에서도 마스킹).
- 응답은 24kHz/16bit/mono PCM(base64) -> wav 로 저장. 이후 tts.py 가 48kHz 스테레오로 변환한다.
- 한도 초과(429)·모델 없음(404)·네트워크 오류 시 다음 모델로, 전부 실패하면 GeminiTTSError
  -> tts.py 가 edge-tts 로 자동 폴백한다.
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
    pass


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
        detail = _scrub(e.read().decode("utf-8", "replace")[:300])
        if e.code == 429:
            raise GeminiQuotaError(f"{model}: 한도 초과(429) {detail}") from e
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
                break                                   # 한도 초과: 같은 모델 재시도 없이 다음 모델
            except GeminiTTSError as e:
                errors.append(str(e))
                if "HTTP 404" in str(e) or "HTTP 400" in str(e):
                    break
                if k < tries - 1:
                    time.sleep(wait)
    raise GeminiTTSError("Gemini TTS 실패:\n  " + "\n  ".join(errors[-4:]))
