"""Qwen3-ForcedAligner 판단·매핑·검증 (작업 지시서 #146) — 순수 파이썬.

정렬기는 `.venv-align` 에서 따로 도는 `tools/qwen_align_batch.py` 를 subprocess 로만 부른다.
이 모듈에서 torch·qwen_asr·numpy·whisper 를 import 하지 않는다.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from array import array
from pathlib import Path

from ai_gateway.tts_numbers import int_to_ko
from studio.core.paths import ROOT
from studio.pipeline.number_ko import normalize_tts_text

ALIGNER = "qwen-align"
MODEL = "Qwen/Qwen3-ForcedAligner-0.6B"
ENGINE = f"{ALIGNER}/{MODEL.split('/')[-1]}"
MAX_SCENE_SEC = 240.0
MIN_DUR, MIN_GAP = 0.60, 0.05          # align.py 와 같은 값
BRIDGE = Path("tools") / "qwen_align_batch.py"
MAX_SKIP = 2
ASR_MIN = float(os.environ.get("SHORTS_ASR_MIN", "0.5"))     # 씬 wav ASR 전사 ↔ 대본 겹침 하한 (#148)


class TTSScriptMismatch(RuntimeError):
    """TTS 음성이 대본과 체계적으로 다르다 — whisper 로 조용히 폴백하지 않고 align 을 멈춘다."""


def venv_python(root=ROOT) -> Path | None:
    env = os.environ.get("QWEN_ALIGN_PYTHON")
    if env:
        p = Path(env)
    else:
        sub = ("Scripts", "python.exe") if sys.platform == "win32" else ("bin", "python")
        p = Path(root).joinpath(".venv-align", *sub)
    return p if p.is_file() else None


def available(root=ROOT) -> tuple[bool, str]:
    if venv_python(root) is None:
        return False, "QWEN_ALIGN_PYTHON 파일 없음" if os.environ.get("QWEN_ALIGN_PYTHON") else ".venv-align 없음"
    if not (Path(root) / BRIDGE).is_file():
        return False, f"{BRIDGE.as_posix()} 없음"
    return True, ""


# --------------------------------------------------------------------- 토큰 매핑
def _norm(s: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", s.lower())


def _related(token: str, unit: str) -> bool:
    return token[:2] == unit[:2] or unit in token or token in unit


def merge_units(tokens: list[str], units: list[dict]) -> tuple[list[tuple[float, float] | None], int]:
    """대본 토큰마다 (시작, 끝). 토큰 하나가 unit 여러 개로 쪼개질 수 있다. (스팬 목록, miss 수)"""
    spans: list[tuple[float, float] | None] = []
    skippable: list[bool] = []          # 글자가 없는 토큰(문장부호)은 miss 로 세지 않는다
    miss, i = 0, 0
    for tok in tokens:
        nt = _norm(tok)
        if not nt:
            spans.append(None)
            skippable.append(True)
            continue
        skippable.append(False)
        acc, start, end, skipped, j = "", 0.0, 0.0, 0, i
        while j < len(units) and acc != nt:
            nu = _norm(str(units[j]["w"]))
            if not nu:
                j += 1
                continue
            if not acc and not _related(nt, nu):
                if skipped >= MAX_SKIP:
                    break
                skipped += 1
                j += 1
                continue
            joined = acc + nu
            if len(joined) > len(nt) or (acc and nt.startswith(acc) and not nt.startswith(joined)):
                break                   # 이 unit 은 다음 토큰 몫
            if not acc:
                start = float(units[j]["start"])
            acc, end = joined, float(units[j]["end"])
            j += 1
        if acc == nt:
            spans.append((start, end))
            miss += skipped
            i = j
        else:
            spans.append(None)
            miss += 1
            if acc:                     # 일부만 맞은 unit 은 버리고, 하나도 안 맞았으면 자리를 그대로 둔다
                i = j
    _fill_gaps(spans, units)
    prev = None
    for k, sp in enumerate(spans):      # 단조성 보정
        if sp is None:
            continue
        s, e = sp
        if prev is not None and s < prev - 0.02:
            s = prev
        e = max(e, s)
        spans[k] = (round(s, 3), round(e, 3))
        prev = e
    return spans, miss


def _fill_gaps(spans: list, units: list[dict]) -> None:
    """None 인 토큰은 앞뒤 이웃 사이를 균등하게 나눠 채운다."""
    if not units:
        return
    k = 0
    while k < len(spans):
        if spans[k] is not None:
            k += 1
            continue
        j = k
        while j < len(spans) and spans[j] is None:
            j += 1
        left = spans[k - 1][1] if k else float(units[0]["start"])
        right = spans[j][0] if j < len(spans) else float(units[-1]["end"])
        step = max(0.0, right - left) / (j - k)
        for n in range(k, j):
            spans[n] = (left + step * (n - k), left + step * (n - k + 1))
        k = j


# --------------------------------------------------------------------- 대본
def spoken_form(text: str) -> str:
    """TTS 가 실제로 읽는 소리 모양. 발음 사전은 씌우지 않는다."""
    t = normalize_tts_text(text)
    t = re.sub(r"\d+", lambda m: int_to_ko(int(m.group(0))), t)
    t = t.replace("%", " 퍼센트")
    return " ".join(t.split())


def map_chunk_tokens(chunks: list[str], display_text: str) -> list[tuple[int, int]] | None:
    """표시용 덩어리 → 읽기형 토큰 인덱스 구간 [a, b). 단어가 어긋나면 None."""
    words = display_text.split()
    out: list[tuple[int, int]] = []
    w = offset = 0
    for chunk in chunks:
        first = offset
        for part in chunk.split():
            if w >= len(words) or _norm(part) != _norm(words[w]):
                return None
            offset += len(spoken_form(words[w]).split())
            w += 1
        out.append((first, offset))
    return out if w == len(words) else None


def spans_from_tokens(chunk_ranges: list[tuple[int, int]], token_spans: list, scene_start: float,
                      scene_end: float) -> list[tuple[float, float]]:
    """덩어리 스팬 = [첫 토큰 start, 마지막 토큰 end] + align.distribute() 와 같은 최소 길이·간격·클램프."""
    res: list[list[float]] = []
    for a, b in chunk_ranges:
        got = [s for s in token_spans[a:b] if s is not None]
        if not got:
            raise ValueError(f"덩어리 토큰 {a}~{b} 의 시각이 없음")
        res.append([got[0][0], got[-1][1]])
    for i, r in enumerate(res):
        nxt = res[i + 1][0] - MIN_GAP if i + 1 < len(res) else scene_end
        if i + 1 < len(res):                  # 덩어리 사이 간격 (다음 시작은 실제 발화에 둔다)
            r[1] = max(r[0], min(r[1], nxt))
        if r[1] - r[0] < MIN_DUR:
            r[1] = max(r[1], min(r[0] + MIN_DUR, nxt))
    for i in range(1, len(res)):
        if res[i][0] < res[i - 1][1] + MIN_GAP:
            res[i][0] = res[i - 1][1] + MIN_GAP
    out = []
    for s, e in res:
        s = min(max(s, scene_start), scene_end - 0.05)
        e = min(max(e, s + 0.05), scene_end)
        out.append((round(s, 3), round(e, 3)))
    return out


# --------------------------------------------------------------------- 대본 일치 (#148)
_DIGIT_OR_LATIN = re.compile(r"[0-9A-Za-z%]")


def guard_enabled() -> bool:
    return os.environ.get("SHORTS_TTS_GUARD", "").strip().lower() != "off"


def cmp_tokens(text: str) -> list[str]:
    """ASR 과 비교할 한글 토큰. 숫자에서 온 토큰·라틴 문자가 섞인 토큰은 뺀다
    (숫자는 #110·#111 게이트가, 라틴 표기는 ASR 마다 달라 오탐만 만든다)."""
    out: list[str] = []
    for w in str(text).split():
        if _DIGIT_OR_LATIN.search(w):
            continue
        out += [t for t in spoken_form(w).split() if _norm(t) and not _DIGIT_OR_LATIN.search(t)]
    return out


def overlap(script: str, heard: list[str]) -> float | None:
    """대본 비교 토큰 중 heard 에서 순서대로 찾은 비율(LCS). 비교 토큰이 없으면 None(검사 제외)."""
    toks = [_norm(t) for t in cmp_tokens(script)]
    if not toks:
        return None
    hs = [_norm(h) for h in heard if _norm(h)]
    prev = [0] * (len(hs) + 1)
    for t in toks:
        cur = [0]
        for j, h in enumerate(hs):
            cur.append(prev[j] + 1 if _related(t, h) else max(prev[j + 1], cur[j]))
        prev = cur
    return round(prev[-1] / len(toks), 3)


def _heard_in(heard_words, lo: float, hi: float) -> list[str]:
    out = []
    for w in heard_words:
        if isinstance(w, str):
            out.append(w)
            continue
        word, s, e = (w["w"], w["start"], w["end"]) if isinstance(w, dict) else w
        if lo <= (float(s) + float(e)) / 2 <= hi:
            out.append(str(word))
    return out


def shift_hint(heard_words, window: tuple[float, float], scenes: list[tuple], own_id: str | None = None):
    """씬 밀림 근거: window 안의 단어가 이웃 씬 대본과 자기 씬보다 0.25 이상 더 잘 맞고 0.5 이상이면 (그 씬 id, 겹침).
    scenes=[(id, text, start, duration)], own_id 가 없으면 start 가 window 시작에 가장 가까운 씬을 자기 씬으로 본다."""
    heard = _heard_in(heard_words, window[0], window[1])
    if own_id is None and scenes:
        own_id = min(scenes, key=lambda x: abs(float(x[2]) - (window[0] + 0.05)))[0]
    own = next((overlap(t, heard) for i, t, *_ in scenes if i == own_id), None) or 0.0
    best_id, best = None, 0.0
    for sid, text, *_ in scenes:
        if sid == own_id:
            continue
        v = overlap(text, heard) or 0.0
        if v > best:
            best_id, best = sid, v
    if best_id is not None and best >= 0.5 and best - own >= 0.25:
        return best_id, best
    return None, best


# --------------------------------------------------------------------- 음성 구간 (#147)
def speech_window(wav, ratio: float = 0.05, min_voiced: float = 0.03) -> tuple[float, float, float]:
    """(speech_start, speech_end, wav_sec). 20ms 창·10ms 이동 평균 절대진폭, 임계 = 99퍼센타일*ratio.
    임계 이상이 min_voiced 연속인 첫·마지막 지점. 읽기 실패·전부 무음이면 (0, wav_sec, wav_sec)."""
    wav_sec = 0.0
    try:
        with wave.open(str(wav), "rb") as w:
            rate, ch, width, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
            raw = w.readframes(n)
        wav_sec = n / rate if rate else 0.0
        if width != 2 or not rate or n == 0:
            return 0.0, wav_sec, wav_sec
        a = array("h")
        a.frombytes(raw[: len(raw) - len(raw) % 2])
        if sys.byteorder == "big":
            a.byteswap()
        win, hop = max(1, int(rate * 0.02)), max(1, int(rate * 0.01))
        amp = []
        for st in range(0, max(1, n - win + 1), hop):
            seg = a[st * ch:(st + win) * ch]
            amp.append(sum(abs(x) for x in seg) / max(1, len(seg)))
        if not amp:
            return 0.0, wav_sec, wav_sec
        peak = sorted(amp)[min(len(amp) - 1, int(len(amp) * 0.99))]
        if peak <= 0:
            return 0.0, wav_sec, wav_sec
        thr = peak * ratio
        need = max(1, round(min_voiced / 0.01))
        first = last = None
        run_n = 0
        for i, v in enumerate(amp):
            if v >= thr:
                run_n += 1
                if run_n >= need:
                    if first is None:
                        first = i - need + 1
                    last = i
            else:
                run_n = 0
        if first is None:
            return 0.0, wav_sec, wav_sec
        s0 = first * hop / rate
        e0 = min(wav_sec, last * hop / rate + 0.02)
        return round(s0, 3), round(e0, 3), round(wav_sec, 3)
    except Exception:
        return 0.0, wav_sec, wav_sec


# --------------------------------------------------------------------- 검증
def clustered(units: list[dict]) -> bool:
    """qwen-asr fix_timestamp 가 이상치를 한 시각에 몰아넣은 흔적: 0.02초 미만 unit 3개↑ 또는 같은 시작 3개↑."""
    if sum(1 for u in units if u["end"] - u["start"] < 0.02) >= 3:
        return True
    cnt: dict[int, int] = {}
    for u in units:
        k = round(u["start"] / 0.02)
        cnt[k] = cnt.get(k, 0) + 1
    return any(c >= 3 for c in cnt.values())


def validate(items: list[dict]) -> list[str]:
    """항목: {id, wav_sec, tokens(개수), token_miss, units, [speech_start, speech_end]}. 빈 리스트면 통과."""
    bad: list[str] = []
    for it in items:
        iid, wav, units = it["id"], float(it["wav_sec"]), it.get("units") or []
        if wav > MAX_SCENE_SEC:
            bad.append(f"{iid}: 너무 김({wav:.0f}s > {MAX_SCENE_SEC:.0f}s)")
        if not units:
            bad.append(f"{iid}: unit 없음")
            continue
        limit = max(1, math.ceil(0.10 * it["tokens"]))
        if it["token_miss"] > limit:
            bad.append(f"{iid}: 토큰 불일치 과다({it['token_miss']} > {limit})")
        ss, se = it.get("speech_start"), it.get("speech_end")
        has_speech = ss is not None and se is not None
        first, last = float(units[0]["start"]), float(units[-1]["end"])
        if first - (ss if has_speech else 0.0) > 0.35:
            bad.append(f"{iid}: 시작이 늦음({first:.2f} > {(ss if has_speech else 0.0):.2f}+0.35)")
        if has_speech:
            tol = max(0.30, 0.15 * (se - ss))
            if last < se - tol:
                bad.append(f"{iid}: 끝이 늦음({last:.2f} < 음성끝 {se:.2f}-{tol:.2f})")
            if last > se + 1.0:
                bad.append(f"{iid}: 끝이 음성 밖({last:.2f} > {se:.2f}+1.0)")
        elif last < 0.85 * wav:
            bad.append(f"{iid}: 끝이 늦음({last:.2f} < 0.85×{wav:.2f})")
        if any(b["start"] < a["start"] - 0.05 for a, b in zip(units, units[1:])):
            bad.append(f"{iid}: 시각이 거꾸로 감")
        if clustered(units):
            bad.append(f"{iid}: 시각 뭉침")
    return bad


# --------------------------------------------------------------------- 실행
def run(root, items: list[dict], timeout: int = 900) -> dict:
    """브리지를 1회 부른다. 실패는 예외 대신 {"ok": False, "error": ...}."""
    tmp = None
    try:
        py = venv_python(root)
        if py is None:
            return {"ok": False, "error": ".venv-align 없음"}
        base = Path(root) / "work" / "qwen146" / "tmp"
        base.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(dir=base))
        req, res = tmp / "req.json", tmp / "res.json"
        req.write_text(json.dumps({"model": MODEL, "language": "Korean", "device": "cuda", "items": items},
                                  ensure_ascii=False), encoding="utf-8")
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        # 전역 HF_HOME 에는 정렬 모델이 없을 수 있어 .venv-align\hf 가 있으면 그것을 우선한다 (재다운로드 방지)
        local_hf = Path(root) / ".venv-align" / "hf"
        if os.environ.get("QWEN_ALIGN_HF_HOME"):
            env["HF_HOME"] = os.environ["QWEN_ALIGN_HF_HOME"]
        elif local_hf.is_dir() or not env.get("HF_HOME"):
            env["HF_HOME"] = str(local_hf)
        p = subprocess.run([str(py), str(Path(root) / BRIDGE), "--in", str(req), "--out", str(res)],
                           cwd=str(root), env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        data = json.loads(res.read_text(encoding="utf-8")) if res.is_file() else None
        if p.returncode != 0 or not data or not data.get("ok"):
            tail = (p.stderr or p.stdout or "").strip().splitlines()[-1:]
            why = (data or {}).get("error") or (tail[0] if tail else "결과 JSON 없음")
            return {"ok": False, "error": f"정렬기 종료코드 {p.returncode}: {why[:200]}"}
        return data
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"정렬기 시간 초과({timeout}s)"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
