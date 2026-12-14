"""자막 타이밍 — Qwen3 강제정렬 우선, 안 되면 faster-whisper (스펙 §5-5, #146).  타이밍은 정렬기에서, 글자는 대본에서.

Qwen3-ForcedAligner(align_qwen)를 못 쓰거나 검증에 걸리면 이번 실행 전체를 whisper 로 한다.
whisper를 못 쓰는 환경(모델 다운로드 실패 등)이면 글자 수 비례 타이밍으로 폴백하고
subtitles[].timing_source 를 "proportional" 로 남긴 뒤, 큰 경고를 출력한다.
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from pathlib import Path

from studio.core import project as proj
from studio.core.cuda_dlls import enable_nvidia_dlls

enable_nvidia_dlls()  # 스펙 §4-3: faster_whisper import 전에 DLL 경로 등록

from studio.core.paths import ROOT, KitPaths  # noqa: E402
from studio.pipeline import align_qwen  # noqa: E402
from studio.pipeline.number_ko import apply_pronunciation, normalize_tts_text  # noqa: E402

MAX_CHUNK = 16     # 한 덩어리 최대 글자(공백 제외)
MIN_CHUNK = 5      # 이보다 짧으면 이웃과 병합
MIN_DUR = 0.6
MIN_GAP = 0.05
SNAP = 0.15


def _n(s: str) -> int:
    return len(re.sub(r"\s", "", s))


# --------------------------------------------------------------------- 자막 덩어리
# Phase 23 (넷플릭스 지침 '어색한 위치에서 끊지 않기'): 연결어미 뒤는 끊기 좋고, 의존명사/보조 표현 앞은 끊지 않는다
GOOD_END = ("면", "고", "서", "데", "니까", "지만", "요", "다", "죠", "며", "니", "게", "는", ",", "?", "!")
BAD_START = ("만에", "수", "것", "거", "때", "중", "번", "만큼", "뿐", "정도", "동안", "이상", "이하", "같은", "있어요", "있습니다",
             "없어요", "주세요", "줘요", "보세요", "봐요", "드려요", "드립니다")


def break_cost(left: str, right: str) -> float:
    c = 0.0 if left.endswith(GOOD_END) else 1.0
    if right.startswith(BAD_START):
        c += 3.0
    if re.fullmatch(r"[\d,]+\S{0,2}", left) and not left.endswith(GOOD_END):
        c += 1.0                    # "3초 | 만에" 처럼 숫자 뒤에서 끊기
    return c


def natural_split(words: list[str], parts: int, limit: int) -> list[str] | None:
    """words 를 parts 덩어리(각 공백 제외 limit 자 이하)로: 끊는 위치 비용 + 길이 불균형 최소. 불가능하면 None."""
    from functools import lru_cache
    n = len(words)
    total = sum(_n(w) for w in words)
    target = total / parts

    @lru_cache(maxsize=None)
    def go(i: int, k: int):
        if k == 1:
            seg = _n("".join(words[i:]))
            return (abs(seg - target) / 4, [n]) if 0 < seg <= limit else None
        best = None
        for j in range(i + 1, n - k + 2):
            seg = _n("".join(words[i:j]))
            if seg > limit:
                break
            rest = go(j, k - 1)
            if rest is None:
                continue
            cost = abs(seg - target) / 4 + break_cost(words[j - 1], words[j]) + rest[0]
            if best is None or cost < best[0]:
                best = (cost, [j] + rest[1])
        return best

    if parts < 1 or n < parts:
        return None
    r = go(0, parts)
    if r is None:
        return None
    out, prev = [], 0
    for j in r[1]:
        out.append(" ".join(words[prev:j]))
        prev = j
    return out


def chunk_text(text: str, smart: bool = False) -> list[str]:
    # 1) [.?!,] 뒤 공백에서 1차 분할
    chunks = [c.strip() for c in re.split(r"(?<=[.?!,])\s+", text.strip()) if c.strip()]
    # 2) 16자 초과면 어절 경계에서 균등 분할 (smart: 자연스러운 끊김 위치 우선)
    out: list[str] = []
    for c in chunks:
        if _n(c) <= MAX_CHUNK:
            out.append(c)
            continue
        words = c.split()
        if smart:
            sp = natural_split(words, math.ceil(_n(c) / MAX_CHUNK), MAX_CHUNK)
            if sp:
                out += sp
                continue
        parts = math.ceil(_n(c) / MAX_CHUNK)
        target = _n(c) / parts
        cur: list[str] = []
        for w in words:
            cur.append(w)
            if _n(" ".join(cur)) >= target:
                out.append(" ".join(cur))
                cur = []
        if cur:
            if out and _n(" ".join(cur)) < MIN_CHUNK:
                out[-1] += " " + " ".join(cur)
            else:
                out.append(" ".join(cur))
    # 3) 5자 미만은 앞(없으면 뒤)과 병합
    merged: list[str] = []
    for c in out:
        if merged and (_n(c) < MIN_CHUNK or _n(merged[-1]) < MIN_CHUNK):
            merged[-1] += " " + c
        else:
            merged.append(c)
    if len(merged) > 1 and _n(merged[0]) < MIN_CHUNK:
        merged[1] = merged[0] + " " + merged[1]
        merged.pop(0)
    return merged


# --------------------------------------------------------------------- Phase 23: 넷플릭스 한국어 자막 지침
NF_LINE_MAX = 16      # 한 줄 16자 이내
NF_CPS_MAX = 12.0     # 초당 12자 이하 (공백 제외)


def netflix_line_chars(style: dict, width: int = 1080) -> int:
    """한 줄 글자 수 = min(16, 화면 폭에 실제로 들어가는 글자 수). 한글 한 글자 폭 ≈ 폰트 크기 × 0.95."""
    avail = width - int(style.get("margin_l", 60)) - int(style.get("margin_r", 60)) - 2 * int(style.get("outline", 6))
    fit = int(avail // (float(style.get("size", 80)) * 0.95))
    return max(6, min(NF_LINE_MAX, fit))


def strip_line_periods(text: str) -> str:
    """줄 끝 마침표 제거 (물음표·느낌표·말줄임표는 유지)."""
    return re.sub(r"(?<!\.)\.(?=\n|$)", "", text)


def cps(text: str, start: float, end: float) -> float:
    return _n(text) / max(0.01, end - start)


def wrap_lines(text: str, max_chars: int = 10, max_lines: int = 2, smart: bool = False) -> str:
    """어절 경계에서 줄바꿈. 줄당 max_chars 이내, 최대 max_lines줄 (넘치면 마지막 줄에 합침).
    smart: 한 줄에 들어가면 한 줄, 아니면 자연스러운 위치(break_cost)에서 2줄."""
    words = text.split()
    if smart:   # 폭 = 글자 + 공백 0.35자 (한글 글리프 대비 공백 폭)
        def wid(s: str) -> float:
            return _n(s) + 0.35 * s.count(" ")
        if wid(text) <= max_chars or len(words) < 2:
            return text
        best = None
        for k in range(1, len(words)):
            a, b = " ".join(words[:k]), " ".join(words[k:])
            over = max(0.0, wid(a) - max_chars) + max(0.0, wid(b) - max_chars)
            cost = over * 5 + break_cost(words[k - 1], words[k]) + abs(wid(a) - wid(b)) / 4
            if best is None or cost < best[0]:
                best = (cost, a + "\n" + b)
        return best[1]
    lines: list[str] = []
    cur = ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines - 1] + [" ".join(lines[max_lines - 1:])]
    # 2줄이면 길이를 비슷하게 맞춘다
    if len(lines) == 2:
        ws = " ".join(lines).split()
        best, best_diff = lines, 10**9
        for k in range(1, len(ws)):
            a, b = " ".join(ws[:k]), " ".join(ws[k:])
            if len(a) <= max_chars + 2 and len(b) <= max_chars + 2 and abs(len(a) - len(b)) < best_diff:
                best, best_diff = [a, b], abs(len(a) - len(b))
        lines = best
    return "\n".join(lines)


# --------------------------------------------------------------------- whisper
def _load_16k(wav_path: str):
    """narration.wav(48kHz 스테레오) -> 16kHz 모노 float32 numpy 배열 (ffmpeg로 변환 후 wave로 읽는다)."""
    import wave
    import numpy as np
    from studio.pipeline import ffmpeg as ff
    src = Path(wav_path)
    tmp = src.with_name("narration_16k.wav")
    ff.run_ffmpeg(["-i", src.name, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", tmp.name], cwd=src.parent)
    try:
        with wave.open(str(tmp), "rb") as w:
            raw = w.readframes(w.getnframes())
    finally:
        tmp.unlink(missing_ok=True)
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe(wav_path: str, model_size: str, log=print) -> tuple[list[tuple[str, float, float]], str]:
    from faster_whisper import WhisperModel

    audio = _load_16k(wav_path)  # av(PyAV) 디코더를 거치지 않는다 (av 19 + faster-whisper 충돌 회피)

    def go(device: str, ctype: str):
        m = WhisperModel(model_size, device=device, compute_type=ctype)
        segs, _ = m.transcribe(audio, language="ko", word_timestamps=True, vad_filter=True)
        return [(w.word.strip(), float(w.start), float(w.end)) for s in segs for w in (s.words or [])]

    try:
        return go("cuda", "int8_float16"), f"cuda/int8_float16/{model_size}"
    except Exception as e:  # CUDA 라이브러리 누락 등 -> CPU 폴백
        log(f"  [align] CUDA 실패 -> CPU(int8)로 재시도: {str(e)[:100]}")
        return go("cpu", "int8"), f"cpu/int8/{model_size}"


# --------------------------------------------------------------------- 배분
def _snap(t: float, starts: list[float]) -> float:
    if not starts:
        return t
    c = min(starts, key=lambda s: abs(s - t))
    return c if abs(c - t) <= SNAP else t


def distribute(chunks: list[str], win_start: float, win_end: float, word_starts: list[float],
               scene_start: float, scene_end: float) -> list[tuple[float, float]]:
    weights = [max(1, _n(c)) for c in chunks]
    total = sum(weights)
    span = max(0.2, win_end - win_start)
    bounds = [win_start]
    acc = 0
    for w in weights[:-1]:
        acc += w
        bounds.append(_snap(win_start + span * acc / total, word_starts))
    bounds.append(win_end)
    res: list[list[float]] = []
    for i in range(len(chunks)):
        s = bounds[i]
        e = bounds[i + 1] - (MIN_GAP if i < len(chunks) - 1 else 0.0)
        res.append([s, e])
    for i, r in enumerate(res):               # 최소 표시 시간
        nxt = res[i + 1][0] - MIN_GAP if i + 1 < len(res) else scene_end
        if r[1] - r[0] < MIN_DUR:
            r[1] = min(max(r[1], r[0] + MIN_DUR), nxt)
    for i in range(1, len(res)):              # 시작이 앞 자막 끝보다 빠르면 밀어낸다
        if res[i][0] < res[i - 1][1] + MIN_GAP:
            res[i][0] = res[i - 1][1] + MIN_GAP
    out = []
    for s, e in res:                          # 씬 구간으로 클램프
        s = min(max(s, scene_start), scene_end - 0.05)
        e = min(max(e, s + 0.05), scene_end)
        out.append((round(s, 3), round(e, 3)))
    return out


# --------------------------------------------------------------------- Qwen3 강제정렬 (#146)
ANCHOR = 0.15      # 변형(V1·사전형·V3)으로 통과한 씬은 첫·끝 unit 이 음성 가장자리 0.15초 안이어야 한다


def _plain(text: str) -> str:
    """V1: 문장부호 제거형."""
    return " ".join(re.sub(r"[,.?!~…\"'()\[\]]", " ", align_qwen.spoken_form(text)).split())


def _cut_silence(wav: str, ss: float, se: float, wsec: float, iid: str) -> tuple[str, float] | None:
    """V3: 앞뒤 무음을 잘라낸 임시 wav. (경로, 시작 오프셋). 실패하면 None."""
    from studio.pipeline import ffmpeg as ff
    st, en = max(0.0, ss - 0.05), min(wsec, se + 0.05)
    if en - st < 0.2:
        return None
    out_dir = ROOT / "work" / "qwen146" / "cut"
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"{iid}_{os.getpid()}.wav"
        ff.run_ffmpeg(["-ss", f"{st:.3f}", "-t", f"{en - st:.3f}", "-i", wav, str(out)], cwd=ROOT)
        return str(out), st
    except Exception:
        return None


def _qwen_pass(items: list[dict], anchor: bool = False) -> tuple[dict, list[str], set, dict]:
    """정렬 1회 -> ({id: (토큰, 스팬, unit 수)}, 거부 사유, 거부된 id, {id: 사유}). 실행 자체가 실패하면 예외.
    item: id·wav·text (+ speech=(시작, 끝, 길이) 원본 음성 창, offset=잘라낸 wav 의 시작 오프셋)."""
    req = [{k: v for k, v in it.items() if k in ("id", "wav", "text")} for it in items]
    res = align_qwen.run(ROOT, req)
    if not res.get("ok"):
        raise RuntimeError(res.get("error") or "정렬기 실패")
    got = {x["id"]: x for x in res.get("items") or []}
    errors = {x["id"]: x["error"] for x in res.get("errors") or []}
    good, reasons, bad, why_by = {}, [], set(), {}
    for it in items:
        iid = it["id"]
        r = got.get(iid)
        if r is None:
            why = [f"{iid}: {errors.get(iid, '결과 없음')}"]
        else:
            off = float(it.get("offset") or 0.0)
            units = [dict(u, start=round(u["start"] + off, 3), end=round(u["end"] + off, 3)) for u in r["units"]]
            tokens = it["text"].split()
            spans, miss = align_qwen.merge_units(tokens, units)
            sp = it.get("speech")
            row = {"id": iid, "wav_sec": float(sp[2]) if sp and sp[2] > 0 else r["wav_sec"], "tokens": len(tokens),
                   "token_miss": miss, "units": units}
            if sp and sp[2] > 0:
                row.update(speech_start=sp[0], speech_end=sp[1])
            why = align_qwen.validate([row])
            if not why and anchor and sp and sp[2] > 0:
                if units[0]["start"] > sp[0] + ANCHOR:
                    why = [f"{iid}: 앵커 벗어남(첫 {units[0]['start']:.2f} > {sp[0]:.2f}+{ANCHOR})"]
                elif units[-1]["end"] < sp[1] - ANCHOR:
                    why = [f"{iid}: 앵커 벗어남(끝 {units[-1]['end']:.2f} < {sp[1]:.2f}-{ANCHOR})"]
        if why:
            reasons += why
            bad.add(iid)
            why_by[iid] = why
        else:
            good[iid] = (tokens, spans, len(r["units"]))
    return good, reasons, bad, why_by


def guard_scores(project: dict, words: list, ids: set | None = None) -> dict:
    """씬 wav(=narration.wav 의 씬 구간)를 whisper 로 받아쓴 단어 ↔ 대본 겹침 (#148).
    반환 {"asr": {id: 겹침|None}, "shift": {id: (이웃 id, 겹침)}}. 씬 구간 = [start-0.05, start+duration+0.15]."""
    scenes = [(n["id"], n["text"], float(n["start"]), float(n["duration"])) for n in project["narration"]]
    asr: dict = {}
    shift: dict = {}
    for sid, text, st, du in scenes:
        if ids is not None and sid not in ids:
            continue
        lo, hi = st - 0.05, st + du + 0.15
        heard = align_qwen._heard_in(words, lo, hi)
        ov = align_qwen.overlap(text, heard)
        asr[sid] = ov
        if ov is not None and ov < align_qwen.ASR_MIN:
            hint = align_qwen.shift_hint(words, (lo, hi), scenes, own_id=sid)
            if hint[0]:
                shift[sid] = hint
    return {"asr": asr, "shift": shift}


def guard_summary(asr: dict | None, off: bool = False, mismatch: bool = False) -> dict:
    """record_report 용: {"min","below","mismatch","asr"[, "off"]}."""
    vals = [v for v in (asr or {}).values() if v is not None]
    d = {"min": round(min(vals), 3) if vals else None,
         "below": sum(1 for v in vals if v < align_qwen.ASR_MIN), "mismatch": mismatch, "asr": asr is not None}
    if off:
        d["off"] = True
    return d


def guard_lines(g: dict | None) -> list[str]:
    if not g:
        return ["== TTS 대본 일치 ==", "  (ASR 없음 또는 SHORTS_TTS_GUARD=off — 검사 안 함)", ""]
    out = [f"== TTS 대본 일치 (기준 {align_qwen.ASR_MIN:.2f}) ==", "  씬  | 겹침 | 판정 | 밀림의심"]
    for sid, ov in g["asr"].items():
        verdict = "제외(비교 토큰 없음)" if ov is None else ("불일치" if ov < align_qwen.ASR_MIN else "통과")
        sh = g["shift"].get(sid)
        out.append(f"  {sid} | {'-' if ov is None else f'{ov:.2f}'} | {verdict} | "
                   + (f"{sh[0]} 대본과 {sh[1]:.2f}" if sh else "-"))
    return out + [""]


def transcribe_qwen(kp, project, log=print, model_size: str = "large-v3",
                    cache: dict | None = None) -> tuple[list[tuple[str, float, float]], str, dict, dict]:
    """대본 강제정렬 -> (단어(절대초), engine, {나레이션 id: 덩어리 시각}, 정보). 안 되면 예외.
    #148: 정렬 전에 narration.wav 를 whisper 로 1회 받아써 씬별 대본 일치를 검사한다. 전사 결과는 cache["words"]·["engine"]
    ·["guard"] 에 남겨 qwen 전체 실패 시 whisper 폴백이 재사용한다(두 번 전사하지 않는다)."""
    cache = cache if cache is not None else {}
    netflix = bool(project["subtitle_styles"]["shorts"].get("netflix", False))
    scenes: dict[str, dict] = {}
    items: list[dict] = []
    windows: dict[str, tuple[float, float, float]] = {}
    for n in project["narration"]:
        wav = ROOT / n["audio"] if n.get("audio") else kp.narration_scene_wav(n["id"])
        text = align_qwen.spoken_form(n["text"])
        if not wav.is_file() or not text:
            log(f"  [align] {n['id']}: 씬 음성이 없어 강제정렬에서 제외")
            continue
        scenes[n["id"]] = n
        windows[n["id"]] = align_qwen.speech_window(wav)
        items.append({"id": n["id"], "wav": str(wav), "text": text, "speech": windows[n["id"]]})
    if not items:
        raise RuntimeError("씬 음성(wav)이 하나도 없음")

    guard = None
    if align_qwen.guard_enabled():
        try:
            cache["words"], cache["engine"] = transcribe(str(kp.narration_wav), model_size, log)
            guard = guard_scores(project, cache["words"], set(scenes))
            cache["guard"] = guard
        except Exception as e:
            log(f"  [align] 대본 일치 검사용 ASR 실패 -> 게이트 건너뜀: {type(e).__name__}: {str(e)[:100]}")
    good, reasons, bad, why_by = _qwen_pass(items)
    stage_of: dict[str, str] = {iid: "V0" for iid in good}
    by_id = {it["id"]: it for it in items}

    def retry(name: str, make) -> None:
        nonlocal reasons
        again = [x for x in (make(by_id[i]) for i in sorted(bad)) if x]
        if not again:
            return
        log(f"  [align] qwen 재시도({name}): {' | '.join(reasons[:3])}")
        g2, r2, b2, w2 = _qwen_pass(again, anchor=True)
        for iid, v in g2.items():
            good[iid] = v
            stage_of[iid] = name
            bad.discard(iid)
            why_by.pop(iid, None)
        for iid, w in w2.items():
            why_by[iid] = w
        reasons = [x for w in why_by.values() for x in w]

    retry("V1", lambda it: dict(it, text=_plain(scenes[it["id"]]["text"])))
    retry("사전형", lambda it: dict(it, text=normalize_tts_text(apply_pronunciation(scenes[it["id"]]["text"]))))

    def v3(it):
        if not any("시작이 늦음" in w for w in why_by.get(it["id"], [])):
            return None
        ss, se, wsec = windows[it["id"]]
        cut = _cut_silence(it["wav"], ss, se, wsec, it["id"])
        return dict(it, wav=cut[0], offset=cut[1]) if cut else None

    if bad:
        retry("V3", v3)
    if guard:
        low = [(iid, ov) for iid, ov in guard["asr"].items() if ov is not None and ov < align_qwen.ASR_MIN]
        limit = max(2, math.ceil(0.3 * len(scenes)))
        if len(low) >= limit:       # 체계적 불일치: whisper 로 조용히 넘어가지 않고 멈춘다
            cache["guard_mismatch"] = True
            raise align_qwen.TTSScriptMismatch(
                f"TTS 음성과 대본이 다릅니다({len(low)}/{len(scenes)}씬): "
                + " · ".join(f"{i} {v:.2f}" for i, v in low[:6]) + (" …" if len(low) > 6 else "")
                + f" → studio.cli tts {kp.kit} 로 다시 합성하세요")
        for iid, ov in low:         # 1~소수 씬: 이 씬을 거부로 내려 기존 폴백(whisper)으로 간다
            sh = guard["shift"].get(iid)
            why = [f"{iid}: 대본 불일치(ASR 겹침 {ov:.2f} < {align_qwen.ASR_MIN:.2f})"]
            if sh:
                why.append(f"{iid}: 씬 밀림 의심({sh[0]} 대본과 {sh[1]:.2f})")
            good.pop(iid, None)
            bad.add(iid)
            why_by[iid] = why
            reasons += why
    if bad:
        more = f" 외 {len(reasons) - 3}건" if len(reasons) > 3 else ""
        raise RuntimeError(" | ".join(reasons[:3]) + more)
    retried = [f"{i}: {st}" for i, st in stage_of.items() if st != "V0"]

    words: list[tuple[str, float, float]] = []
    chunk_spans: dict[str, list[tuple[float, float]]] = {}
    for nid, n in scenes.items():
        tokens, spans, _ = good[nid]
        offset = float(n["start"]) - float(n.get("trim_in") or 0)
        placed = [(round(max(0.0, s + offset), 3), round(max(0.0, e + offset), 3)) for s, e in spans]
        words += [(t, s, e) for t, (s, e) in zip(tokens, placed)]
        if tokens != align_qwen.spoken_form(n["text"]).split():   # 사전형 등은 토큰이 달라 distribute() 로 넘긴다
            continue
        chunks = chunk_text(n["text"], smart=netflix)
        ranges = align_qwen.map_chunk_tokens(chunks, n["text"])
        if ranges is None or ranges[-1][1] != len(tokens):
            raise RuntimeError(f"{nid}: 자막 덩어리와 읽기형 토큰이 어긋남")
        chunk_spans[nid] = align_qwen.spans_from_tokens(ranges, placed, n["start"], n["start"] + n["duration"])
    info = {"scenes": len(scenes), "units": sum(g[2] for g in good.values()), "retried": retried,
            "ids": set(scenes), "windows": windows, "stage": stage_of, "guard": guard}
    return words, align_qwen.ENGINE, chunk_spans, info


def _qwen_source_label() -> str:
    """timing_source 값. schema.json 이 "qwen" 을 허용하지 않으면 "whisper" (build·render 검증이 막히지 않게)."""
    try:
        schema = json.loads(proj.SCHEMA_PATH.read_text(encoding="utf-8"))
        allowed = schema["properties"]["subtitles"]["items"]["properties"]["timing_source"]["enum"]
    except (OSError, ValueError, KeyError):
        return "whisper"
    return "qwen" if "qwen" in allowed else "whisper"


def run(kit: str, model_size: str = "large-v3", report: bool = False, log=print, aligner=None) -> dict:
    t0 = time.time()
    kp = KitPaths(kit)
    project = proj.load(kit)
    if not kp.narration_wav.exists():
        raise FileNotFoundError(f"{kp.narration_wav} 가 없습니다. 먼저 tts 단계를 실행하세요.")

    style = project["subtitle_styles"]["shorts"]
    netflix = bool(style.get("netflix", False))
    line_chars = netflix_line_chars(style, project["meta"]["width"]) if netflix else style["max_chars_per_line"]
    words: list[tuple[str, float, float]] = []
    engine = "proportional"
    note = ""
    aligner = (aligner or os.environ.get("SHORTS_ALIGNER") or "auto").lower()
    if aligner not in ("auto", "qwen", "whisper", "edge_words"):
        aligner = "auto"
    edge_on = aligner == "edge_words"      # #296: 씬별 .words.json(Edge 단어 경계)이 있는 덩어리만 그 시각을 쓴다. 없거나 안 맞으면 기존 정렬기
    if edge_on:
        aligner = "auto"
    qwen_spans: dict[str, list[tuple[float, float]]] = {}
    qwen_info: dict = {}
    qwen_line = ""
    cache: dict = {}
    guard_on = align_qwen.guard_enabled()
    mismatch: align_qwen.TTSScriptMismatch | None = None
    if aligner != "whisper":
        try:
            ok, why = align_qwen.available(ROOT)
            if not ok:
                raise RuntimeError(why)
            words, engine, qwen_spans, qwen_info = transcribe_qwen(kp, project, log, model_size, cache)
            retried = qwen_info["retried"]
            qwen_line = (f"qwen: 씬 {qwen_info['scenes']}개 · unit {qwen_info['units']} · 실패 0 · 검증 통과"
                         + (f" (재시도 채택: {', '.join(retried)})" if retried else ""))
        except align_qwen.TTSScriptMismatch as e:
            mismatch = e
        except Exception as e:
            qwen_line = f"qwen: 건너뜀 — {str(e)[:300]}"
            log(f"  [align] {qwen_line} -> faster-whisper 로 진행")
    if mismatch is not None:
        g = cache.get("guard")
        proj.record_report(kit, "align", time.time() - t0, tts_guard=guard_summary(g["asr"] if g else None, mismatch=True),
                           note=str(mismatch)[:300])
        if report:
            kp.align_report.write_text("\n".join(guard_lines(g) + [f"중단: {mismatch}"]) + "\n", encoding="utf-8")
        raise mismatch          # subtitles 는 건드리지 않는다
    if not qwen_info:
        try:
            if "words" in cache:     # 게이트가 이미 받아쓴 결과 재사용 (두 번 전사하지 않는다)
                words, engine = cache["words"], cache["engine"]
            else:
                words, engine = transcribe(str(kp.narration_wav), model_size, log)
        except Exception as e:
            note = f"{type(e).__name__}: {str(e)[:160]}"
            log("\n  " + "!" * 60)
            log(f"  [경고] faster-whisper를 쓸 수 없어 글자 수 비례 타이밍으로 대체합니다.\n  원인: {note}")
            log("  자막 싱크가 어긋날 수 있습니다. 모델/네트워크/CUDA 문제를 해결한 뒤 align을 다시 실행하세요.")
            log("  " + "!" * 60 + "\n")
    label = _qwen_source_label() if qwen_info else "whisper"
    # #148 대본 일치: qwen 경로는 transcribe_qwen 이 이미 계산·적용했다. whisper 가 곧 타이밍 소스인 경로
    # (SHORTS_ALIGNER=whisper·qwen 미설치·폴백)에서는 판정이 달라지므로 값만 남기고 막지는 않는다.
    guard = cache.get("guard") or (qwen_info.get("guard") if qwen_info else None)
    if guard is None and guard_on and words and engine != "proportional":
        try:
            guard = guard_scores(project, words)
        except Exception:
            guard = None

    subs: list[dict] = []
    lines_report: list[str] = [f"engine: {engine}"] + ([qwen_line] if qwen_line else [])
    lines_report += [f"model: {model_size}", f"note: {note}", ""]
    if qwen_info and label != "qwen":
        lines_report.insert(2, f'timing_source: "{label}" 로 기록 (schema.json 허용값에 "qwen" 없음)')
    lines_report.append("== qwen 단어 ==" if qwen_info else "== whisper 원문 ==")
    lines_report += [f"{s:7.2f} {e:7.2f}  {w}" for w, s, e in words] or ["(없음)"]
    lines_report += guard_lines(guard) if guard_on else guard_lines(None)
    if qwen_info:
        lines_report.append("== 음성 구간 ==")
        for iid, (ss, se, wsec) in qwen_info["windows"].items():
            lines_report.append(f"  {iid} speech {ss:.2f}~{se:.2f} / {wsec:.2f}  (trail {max(0.0, wsec - se):.2f})")
    lines_report.append("")
    k = 0
    for n in project["narration"]:
        a, b = n["start"], n["start"] + n["duration"]
        in_scene = [(w, s, e) for w, s, e in words if a - 0.05 <= (s + e) / 2 <= b + 0.05]
        if qwen_info and n["id"] not in qwen_info["ids"]:
            in_scene = []                      # 정렬하지 않은 씬은 이웃 씬 단어를 쓰지 않는다
        if in_scene:
            ws, we = in_scene[0][1], min(b, in_scene[-1][2] + 0.1)
            src = label
        else:
            ws, we = a, b
            src = "proportional"
        chunks = chunk_text(n["text"], smart=netflix)
        if n["id"] in qwen_spans:
            spans, src = qwen_spans[n["id"]], label
        else:
            spans = distribute(chunks, ws, we, [s for _, s, _ in in_scene], a, b)
        if edge_on:
            from studio.pipeline import edge_words as _ew
            es = _ew.scene_spans(kp.tts / f"{n['id']}.words.json", n["text"], chunks, a, b)
            if es:
                spans, src = es, "edge_words"
            else:
                log(f"  [align] {n['id']}: Edge 단어 경계 없음/불일치 → {src} 로 정렬")
        lines_report.append(f"== {n['scene_id']} 구간 {a:.2f}~{b:.2f}  ({src}) ==")
        for c, (s, e) in zip(chunks, spans):
            k += 1
            text = wrap_lines(c.rstrip(",.").strip(), line_chars, style["max_lines"], smart=netflix)
            if netflix:
                text = strip_line_periods(text)
            subs.append({"id": f"t{k:03d}", "start": s, "end": e, "text": text, "style": "shorts",
                         "timing_source": src})
            lines_report.append(f"  t{k:03d} {s:7.2f}~{e:7.2f}  글자 {_n(c):2d}  {c}")

    cps_over: list[str] = []
    if netflix:   # 초당 12자 초과면 다음 자막 직전(또는 영상 끝)까지 표시 시간을 늘려 본다
        dur = project["meta"]["duration"]
        for i, sub in enumerate(subs):
            if cps(sub["text"], sub["start"], sub["end"]) <= NF_CPS_MAX:
                continue
            limit = subs[i + 1]["start"] - MIN_GAP if i + 1 < len(subs) else dur
            need = sub["start"] + _n(sub["text"]) / NF_CPS_MAX
            sub["end"] = round(max(sub["end"], min(need, limit)), 3)
            v = cps(sub["text"], sub["start"], sub["end"])
            if v > NF_CPS_MAX + 0.05:
                cps_over.append(f"{sub['id']} {v:.1f}자/초: {sub['text'].replace(chr(10), ' ')}")
        if cps_over:
            log(f"  [자막] 초당 {NF_CPS_MAX:g}자 초과 {len(cps_over)}개 (대본을 줄이거나 나레이션 속도를 낮추세요): "
                + " | ".join(cps_over[:3]))
        lines_report.append(f"== 넷플릭스 규칙: 한 줄 {line_chars}자, 초당 {NF_CPS_MAX:g}자 초과 {len(cps_over)}개 ==")
        lines_report += ["  " + x for x in cps_over]

    project["subtitles"] = subs
    proj.save(kit, project)
    if report:
        kp.align_report.write_text("\n".join(lines_report) + "\n", encoding="utf-8")
    secs = time.time() - t0
    if qwen_info and qwen_info["retried"] and not note:
        note = "qwen 변형 채택 " + ", ".join(qwen_info["retried"])
    proj.record_report(kit, "align", secs, engine=engine, subtitles=len(subs), note=note, cps_over=len(cps_over),
                       tts_guard=guard_summary(guard["asr"] if guard else None, off=not guard_on))
    return {"subtitles": len(subs), "engine": engine, "seconds": secs, "fallback": engine == "proportional",
            "cps_over": cps_over}
