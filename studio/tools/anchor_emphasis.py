"""B안 잠금(#236) — 운영 shorts_02 음성 후처리, 피치 불변.

컷당 핵심 단어 1개를 길이 x1.10 · 음량 +1.5dB 로 강조한다(atempo 만, 피치 불변, 10ms 크로스페이드).
처리는 항상 24000Hz mono 로 하고(ffmpeg 리샘플), 결과는 **원본 컷과 같은 형식**(sample_rate·channels·sample_fmt)으로 되쓴다.
클론 워커는 `soundfile.write(wavs[0], sr)` 로 float wav 를 쓰므로 s16 만 받으면 운영에서 한 컷도 강조되지 않는다.
모델·네트워크 없음. 정렬(faster-whisper)만 apply_cut 안에서 부른다. 렌더를 막지 않는다(예외 없음).
  python -m studio.tools.anchor_emphasis --selftest
신호 처리 헬퍼는 studio.tools.anchor_power_lab 것을 그대로 쓴다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio.tools.anchor_power_lab import (  # noqa: E402
    _rms_db, _semis, f0_median, read_wav, span_of, splice, stretch_seg, words_of, write_wav)

SCHEMA = "anchor_emphasis_v1"
SR = 24000
TIME = 1.10
GAIN_DB = 1.5
PITCH_TOL_SEMITONES = 0.3
RMS_TOL_DB = 0.5
LEN_TOL = 0.02
MODEL_SIZE = "small"
CROSSFADE_MS = 10
CONFIG_REL = "docs/reviews/voice_design_config.json"
DEFAULT_PAUSES = {"base": 0.35, "sentence": 0.6, "topic": 0.8}
DEFAULT_STT = {"jamo_cer_max": 0.18, "number_omission_max": 0.0}


def lock_values(root=ROOT) -> dict:
    """config anchor_v2.emphasis_lock → 정규화 dict. 없거나 못 읽으면 기본 상수. 예외 없음."""
    d = {"time": TIME, "gain_db": GAIN_DB, "pitch_tol_semitones": PITCH_TOL_SEMITONES, "rms_tol_db": RMS_TOL_DB,
         "len_tol": LEN_TOL, "pauses": dict(DEFAULT_PAUSES), "stt_gate": dict(DEFAULT_STT)}
    try:
        cfg = json.loads((Path(root) / CONFIG_REL).read_text(encoding="utf-8"))
        lk = cfg["anchor_v2"]["emphasis_lock"]
        m = lk.get("method") or {}
        d["time"] = float(m.get("time_ratio", d["time"]))
        d["gain_db"] = float(m.get("gain_db", d["gain_db"]))
        d["pitch_tol_semitones"] = float(m.get("pitch_tol_semitones", d["pitch_tol_semitones"]))
        d["pauses"] = {**d["pauses"], **{k: float(v) for k, v in (lk.get("pauses_sec") or {}).items()}}
        d["stt_gate"] = {**d["stt_gate"], **{k: float(v) for k, v in (lk.get("stt_gate") or {}).items()
                                              if k in DEFAULT_STT}}
    except Exception:  # noqa: BLE001  기본값으로 계속
        pass
    return d


CODEC = {"u8": "pcm_u8", "s16": "pcm_s16le", "s32": "pcm_s32le", "flt": "pcm_f32le", "dbl": "pcm_f64le"}


def _probe(path):
    """컷의 원본 형식. 디코딩 가능한 mono/stereo 오디오면 무엇이든 받는다(없으면 None)."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                            "stream=sample_rate,channels,sample_fmt", "-of", "json", str(path)],
                           capture_output=True, text=True, timeout=60)
        s = json.loads(r.stdout)["streams"][0]
        sr, ch = int(s["sample_rate"]), int(s["channels"])
        if sr <= 0 or ch not in (1, 2):
            return None
        return {"sample_rate": sr, "channels": ch, "sample_fmt": str(s.get("sample_fmt") or "s16")}
    except Exception:  # noqa: BLE001
        return None


def _write_like(fmt: dict, y, dst: Path) -> None:
    """24k mono 처리 결과 y 를 원본과 같은 sample_rate·channels·sample_fmt 로 dst 에 쓴다."""
    with tempfile.TemporaryDirectory() as td:
        t = Path(td) / "t.wav"
        write_wav(t, y)
        fmt_name = fmt.get("sample_fmt") if fmt.get("sample_fmt") in CODEC else "s16"
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(t), "-ar", str(fmt["sample_rate"]),
                            "-ac", str(fmt["channels"]), "-c:a", CODEC[fmt_name], str(dst)],
                           capture_output=True, timeout=300)
        if r.returncode != 0 or not Path(dst).is_file():
            raise RuntimeError(f"쓰기 실패: {(r.stderr or b'')[-160:]!r}")


def _copy(src, dst) -> None:
    try:
        if Path(src).resolve() != Path(dst).resolve():
            shutil.copyfile(src, dst)
    except OSError:
        pass


def apply_cut(src, dst, word, *, spoken=None, model_size: str = MODEL_SIZE, time=None, gain_db=None) -> dict:
    """src 의 `word` 어절을 강조해 dst 에 쓴다. 실패는 모두 원본 복사 + ok/applied False(예외 없음)."""
    src, dst = Path(src), Path(dst)
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    word = (word or "").strip() if isinstance(word, str) or word is None else str(word).strip()
    if not word:
        _copy(src, dst)
        return {"ok": True, "applied": False, "why": "강조어 없음", "measure": {}}
    lv = lock_values()
    T = float(time if time is not None else lv["time"])
    G = float(gain_db if gain_db is not None else lv["gain_db"])
    ptol = lv["pitch_tol_semitones"]

    def fail(why, measure=None):
        _copy(src, dst)
        return {"ok": False, "applied": False, "why": why, "measure": measure or {}}
    try:
        fmt = _probe(src)
        if fmt is None:
            return fail("형식 불일치")
        info = words_of(src, spoken or word, model_size)
        words = info["words"] if isinstance(info, dict) else info
        span = span_of(words, word)
        if span is None:
            hit = next((w for w in words if str(w.get("word", "")).startswith(word)), None)
            span = (float(hit["start"]), float(hit["end"])) if hit else None
        if span is None:
            return fail("미정렬")
        ambiguous = sum(1 for w in words if str(w.get("word", "")).startswith(word)) > 1
        x = read_wav(src)
        s, e = int(round(span[0] * SR)), int(round(span[1] * SR))
        s, e = max(0, s), min(len(x), e)
        if e - s < int(0.05 * SR):
            return fail("미정렬")
        seg = x[s:e]
        new = stretch_seg(seg, time=T, gain_db=G, pitch_semitones=0.0)
        y = splice(x, s, e, new)
        ratio = len(new) / (e - s)
        rb, ra = _rms_db(seg), _rms_db(new)
        f0b, f0a = f0_median(seg), f0_median(new)
        semi = _semis(f0b, f0a)
        m = {"word": word, "span_sec": [round(span[0], 3), round(span[1], 3)],
             "len_before": round((e - s) / SR, 3), "len_after": round(len(new) / SR, 3), "ratio": round(ratio, 3),
             "rms_before_db": rb, "rms_after_db": ra, "gain_db": round(ra - rb, 2),
             "f0_before": f0b, "f0_after": f0a, "semitones": semi if semi is not None else 0.0,
             "ambiguous": ambiguous}
        if abs(ratio - T) > LEN_TOL:
            return fail("검증 실패:길이", m)
        if abs((ra - rb) - G) > RMS_TOL_DB:
            return fail("검증 실패:음량", m)
        if semi is not None and abs(semi) > ptol:
            return fail("검증 실패:피치", m)
        tmp = dst.with_name(dst.name + ".tmp.wav")
        _write_like(fmt, y, tmp)
        os.replace(tmp, dst)
        return {"ok": True, "applied": True, "why": "적용",
                "measure": {**m, "src_format": fmt}}
    except Exception as ex:  # noqa: BLE001  렌더를 막지 않는다
        return fail(f"오류:{type(ex).__name__}")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def emphasize_items(items: list, *, log=print) -> list:
    """emphasis_word 가 있는 컷만 처리. raw 스냅샷으로 멱등(재실행해도 강조가 누적되지 않는다)."""
    res, n = [], len(items)
    for i, it in enumerate(items):
        w = it.get("emphasis_word")
        if not w:
            continue
        out = Path(it["out"])
        try:
            raw = out.with_name(out.stem + ".raw.wav")
            mark = out.with_name(out.stem + ".emph.sha")
            # 방금 합성한 소리 = raw. 단, 우리가 만든 강조본을 워커가 건너뛴 경우(sha 일치)엔 기존 raw 를 유지
            if not (raw.is_file() and mark.is_file() and out.is_file() and mark.read_text().strip() == _sha(out)):
                shutil.copyfile(out, raw)
            r = apply_cut(raw, out, w, spoken=it.get("text"))
            if r["applied"]:
                mark.write_text(_sha(out))
            else:
                mark.unlink(missing_ok=True)
        except Exception as ex:  # noqa: BLE001
            r = {"ok": False, "applied": False, "why": f"오류:{type(ex).__name__}", "measure": {}}
        r = {**r, "cut": i + 1, "out": str(out)}
        m = r["measure"]
        if r["applied"]:
            log(f"강조 {i + 1}/{n} {w} ×{m['ratio']:.2f} {m['gain_db']:+.1f}dB ({m['len_before']}→{m['len_after']}초, "
                f"{m['rms_before_db']}→{m['rms_after_db']}dB, 피치 Δ{m['semitones']:+.1f}반음)")
        else:
            log(f"강조 건너뜀({r['why']}) {i + 1}/{n} {w}")
        res.append(r)
    return res


def _tone(path, n_pre=0.3, n_tone=0.5, n_post=0.3, hz=220.0):
    t = np.arange(int(n_tone * SR)) / SR
    x = np.concatenate([np.zeros(int(n_pre * SR)), 0.3 * np.sin(2 * np.pi * hz * t), np.zeros(int(n_post * SR))])
    return write_wav(path, x)


def selftest() -> bool:
    import studio.tools.anchor_emphasis as me
    res: dict[str, bool] = {}
    ow, osp = me.words_of, me.span_of
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        src = _tone(td / "a.wav")
        try:
            me.words_of = lambda *a, **k: {"words": [{"word": "점도표", "start": 0.30, "end": 0.80}]}
            me.span_of = lambda words, ph: (0.30, 0.80) if ph == "점도표" else None
            r = me.apply_cut(src, td / "o.wav", "점도표")
            m = r["measure"]
            res["적용 ×1.10±0.02"] = r["applied"] and abs(m["ratio"] - TIME) <= LEN_TOL
            res["+1.5±0.5dB"] = abs(m["gain_db"] - GAIN_DB) <= RMS_TOL_DB
            res["피치 Δ≤0.3반음"] = abs(m["semitones"]) <= PITCH_TOL_SEMITONES
            a, b = read_wav(src), read_wav(td / "o.wav")
            pre = np.abs(a[int(.05 * SR):int(.25 * SR)] - b[int(.05 * SR):int(.25 * SR)]).max()
            post = np.abs(a[int(.85 * SR):] - b[len(b) - len(a[int(.85 * SR):]):]).max()
            res["창 밖 최대차≤1e-3"] = pre <= 1e-3 and post <= 1e-3
            r2 = me.apply_cut(src, td / "o2.wav", "점도표")
            res["멱등(같은 입력 2회=1회)"] = np.abs(read_wav(td / "o2.wav") - b).max() <= 1e-3
            raw = src.read_bytes()
            for name, w in (("강조어 없음", None), ("미정렬", "없는말")):
                d = td / f"{name}.wav"
                r = me.apply_cut(src, d, w)
                res[name + "→원본 동일"] = (not r["applied"]) and d.read_bytes() == raw
            bad = td / "bad.wav"                     # 오디오가 아닌 파일 → 원본 그대로
            bad.write_bytes(b"not audio")
            d = td / "bad_o.wav"
            r = me.apply_cut(bad, d, "점도표")
            res["형식 불일치→원본 동일"] = (not r["applied"]) and r["why"] == "형식 불일치" and d.read_bytes() == bad.read_bytes()
            flt = td / "flt.wav"                     # 클론 워커 실제 출력 형식(24k mono float)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c:a", "pcm_f32le", str(flt)], check=True)
            r = me.apply_cut(flt, td / "flt_o.wav", "점도표")
            res["float 컷도 적용(운영 형식)"] = r["applied"] and r["measure"].get("src_format", {}).get("sample_fmt") == "flt"
            st16 = td / "16k.wav"                    # 다른 샘플레이트도 처리해 원본 레이트로 되쓴다
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ar", "16000", str(st16)], check=True)
            r = me.apply_cut(st16, td / "16k_o.wav", "점도표")
            res["16k 컷도 적용·레이트 유지"] = r["applied"] and abs(r["measure"]["ratio"] - TIME) <= LEN_TOL
            it = [{"text": "점도표", "out": str(td / "c.wav"), "emphasis_word": "점도표"}]
            shutil.copyfile(src, it[0]["out"])
            me.emphasize_items(it, log=lambda m: None)
            one = read_wav(it[0]["out"])
            me.emphasize_items(it, log=lambda m: None)          # 워커가 강조본을 건너뛴 재실행
            res["items 재실행 누적 없음"] = len(read_wav(it[0]["out"])) == len(one)
        finally:
            me.words_of, me.span_of = ow, osp
    for k, v in res.items():
        print(("OK   " if v else "FAIL ") + k)
    ok = all(res.values())
    print("SELFTEST 통과" if ok else "SELFTEST 실패")
    return ok


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    print(json.dumps({"schema": SCHEMA, **lock_values()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
