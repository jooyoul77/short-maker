"""#296 Edge TTS 단어 경계(WordBoundary) 수집 + 자막 시각 계산.

화면 글자는 display 그대로, 시각만 Edge 가 알려 준 단어 경계에서 가져온다(STT 추정 대신).
  synth_with_words(text, voice, rate, out_mp3)  → mp3 + <mp3 이름>.words.json (edge_words_v1)
  retime(words, lead_ms=, speed=)               → 앞 무음 제거·속도 변환 후 시각
  chunk_spans(chunks, display, tokens, words)   → 자막 덩어리별 (start_s, end_s) 또는 None(폴백)
의존성 추가 없음(edge-tts>=7.3.1 이 boundary 인자를 지원). 구버전이면 경계 없이 오디오만 저장한다.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Callable

SCHEMA = "edge_words_v1"
TICKS_PER_MS = 10_000            # 100ns 틱 → ms
MISS_MAX = 0.10                  # 덩어리의 10% 이상 경계를 못 찾으면 기존 정렬기로 폴백
LEAD_TOL_MS = 80                 # 앞 무음 근사 허용 오차 (자막은 align.SNAP=0.15초에 스냅)


def enabled() -> bool:
    return os.environ.get("SHORTS_EDGE_WORDS", "").strip() == "1"


def words_path_for(out: Path) -> Path:
    out = Path(out)
    return out.with_name(out.stem + ".words.json")


def _sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _word_row(ch: dict) -> dict:
    off, dur = int(ch.get("offset", 0)), int(ch.get("duration", 0))
    return {"text": str(ch.get("text", "")), "start_ms": off // TICKS_PER_MS, "end_ms": (off + dur) // TICKS_PER_MS}


async def _drain(stream, out_mp3: Path) -> list[dict]:
    words: list[dict] = []
    with open(out_mp3, "wb") as f:
        async for ch in stream:
            t = ch.get("type")
            if t == "audio":
                f.write(ch["data"])
            elif t == "WordBoundary":
                words.append(_word_row(ch))
    return sorted(words, key=lambda w: (w["start_ms"], w["end_ms"]))


def _real_stream(text, voice, rate, pitch, boundary):
    import edge_tts
    return edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary=boundary).stream()


async def collect(text: str, voice: str, rate: str, out_mp3: Path, *, pitch: str = "+0Hz",
                  boundary: str = "WordBoundary", synth: Callable | None = None, warn=print) -> list[dict]:
    mk = synth or _real_stream
    try:
        stream = mk(text, voice, rate, pitch, boundary)
    except TypeError:                       # 구버전 edge-tts: 경계 인자 없음 → 오디오만 저장
        warn("[edge_words] edge-tts 가 boundary 인자를 지원하지 않음 — 경계 수집 끔(pip install -U edge-tts)")
        import edge_tts
        await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out_mp3))
        return []
    return await _drain(stream, Path(out_mp3))


def synth_with_words(text: str, voice: str, rate: str, out_mp3: Path, *, pitch: str = "+0Hz",
                     boundary: str = "WordBoundary", synth: Callable | None = None, words_path: Path | None = None) -> dict:
    """mp3 와 단어 경계를 함께 저장. 반환 {"audio","words","words_path","duration_ms","engine"}."""
    out_mp3 = Path(out_mp3)
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    words = asyncio.run(collect(text, voice, rate, out_mp3, pitch=pitch, boundary=boundary, synth=synth))
    wp = Path(words_path) if words_path else words_path_for(out_mp3)
    dur = max((w["end_ms"] for w in words), default=0)
    doc = {"schema": SCHEMA, "voice": voice, "rate": rate, "pitch": pitch, "text_sha1": _sha1(text),
           "duration_ms": dur, "words": words}
    wp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8", newline="\n")
    return {"audio": out_mp3, "words": words, "words_path": wp, "duration_ms": dur, "engine": "edge"}


def load(path: Path) -> dict | None:
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return d if d.get("schema") == SCHEMA and d.get("words") else None


def retime(words: list[dict], *, lead_ms: float = 0.0, speed: float = 1.0) -> list[dict]:
    """mp3 기준 경계 → 최종 wav 기준. start' = max(0, start - lead_ms) / speed (끝도 같은 식)."""
    sp = speed if speed and speed > 0 else 1.0
    return [{"text": w["text"], "start_ms": round(max(0.0, w["start_ms"] - lead_ms) / sp, 1),
             "end_ms": round(max(0.0, w["end_ms"] - lead_ms) / sp, 1)} for w in words]


def estimate_lead_ms(words: list[dict], mp3_ms: float | None = None, wav_ms: float | None = None) -> float:
    """앞에서 잘려 나간 무음. 변환 전후 길이 차(속도 1.0일 때)가 있으면 그것, 없으면 첫 단어 시작."""
    if mp3_ms is not None and wav_ms is not None and mp3_ms >= wav_ms:
        return float(mp3_ms - wav_ms)
    return float(words[0]["start_ms"]) if words else 0.0


# ---------------------------------------------------------------- 자막 덩어리 ↔ 단어 경계
def _nonspace_index(s: str) -> list[int]:
    """각 위치 앞까지의 공백 제외 글자 수 (길이 len(s)+1)."""
    out, n = [0], 0
    for c in s:
        n += 0 if c.isspace() else 1
        out.append(n)
    return out


def chunk_spans(chunks: list[str], display: str, tokens: list[dict], words: list[dict], spoken: str
                ) -> list[tuple[float, float]] | None:
    """자막 덩어리(display 글자 그대로)별 (start_s, end_s). 경계를 못 찾은 덩어리가 10% 이상이면 None(폴백)."""
    from studio.phonetic_normalizer import spoken_offset
    if not chunks or not words or not tokens:
        return None
    wcum, c = [], 0
    for w in words:
        n = len(re.sub(r"\s", "", w["text"]))
        wcum.append((c, c + n))
        c += n
    sp_nonspace = _nonspace_index(spoken)
    if abs(c - sp_nonspace[-1]) > max(2, 0.1 * sp_nonspace[-1]):
        return None                                    # 합성된 글과 spoken 이 크게 다르면 매핑 불가
    # display 의 공백 제외 글자 k 가 있는 위치
    pos_of = [i for i, ch in enumerate(display) if not ch.isspace()]
    res: list[tuple[float, float] | None] = []
    cur = 0
    for ch in chunks:
        n = len(re.sub(r"\s", "", ch))
        a_k, b_k = cur, cur + n
        cur = b_k
        if n == 0 or b_k > len(pos_of):
            res.append(None)
            continue
        a_pos, b_pos = pos_of[a_k], pos_of[b_k - 1] + 1
        s0, s1 = spoken_offset(tokens, a_pos), spoken_offset(tokens, b_pos)
        i0, i1 = sp_nonspace[min(s0, len(spoken))], sp_nonspace[min(s1, len(spoken))]
        first = next((j for j, (x, y) in enumerate(wcum) if x <= i0 < y), None)
        last = next((j for j, (x, y) in enumerate(wcum) if x < max(i1, i0 + 1) <= y), None)
        if first is None or last is None or last < first:
            res.append(None)
            continue
        res.append((words[first]["start_ms"] / 1000.0, words[last]["end_ms"] / 1000.0))
    miss = sum(1 for r in res if r is None)
    if miss / len(chunks) >= MISS_MAX:
        return None
    # 빠진 덩어리는 이웃 사이로 보간
    out: list[tuple[float, float]] = []
    for i, r in enumerate(res):
        if r is None:
            prev_e = out[-1][1] if out else words[0]["start_ms"] / 1000.0
            nxt = next((x[0] for x in res[i + 1:] if x), words[-1]["end_ms"] / 1000.0)
            r = (prev_e, max(prev_e + 0.05, nxt))
        out.append((round(r[0], 3), round(r[1], 3)))
    return out


def _map_for(display: str, text_sha1: str) -> dict | None:
    """합성에 실제 들어간 글(sha1 일치)에 맞는 display↔spoken 매핑. 표기 그대로 합성했으면 항등."""
    from studio import phonetic_normalizer as pn
    if _sha1(display) == text_sha1:
        n = len(display)
        return {"spoken": display, "tokens": [{"src": [0, n], "out": [0, n], "kind": "word"}]}
    for mode in dict.fromkeys((pn.default_mode(), *pn.MODES)):
        m = pn.to_spoken_with_map(display, mode=mode)
        if _sha1(m["spoken"]) == text_sha1:
            return m
    return None


def scene_spans(words_json: Path, display: str, chunks: list[str], scene_start: float, scene_end: float,
                *, lead_ms: float = 0.0, speed: float = 1.0) -> list[tuple[float, float]] | None:
    """align 연결용: 씬 하나의 .words.json → 덩어리 시각(전체 나레이션 기준 초). 없거나 안 맞으면 None.
    lead_ms: mp3 앞에서 잘라 낸 무음(kit tts 는 자르지 않으므로 0), speed: 이후 atempo 배수."""
    doc = load(words_json)
    if not doc:
        return None
    m = _map_for(display, doc.get("text_sha1", ""))
    if m is None:
        return None
    words = retime(doc["words"], lead_ms=lead_ms, speed=speed)
    sp = chunk_spans(chunks, display, m["tokens"], words, m["spoken"])
    if sp is None:
        return None
    return [(round(min(max(s + scene_start, scene_start), scene_end - 0.05), 3),
             round(min(max(e + scene_start, scene_start + 0.05), scene_end), 3)) for s, e in sp]
