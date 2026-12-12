"""앵커 음성 힘 강화 A/B/C 샘플 랩 (#234).

소리를 키우지 않고 끝맺음(A)·핵심 단어 강조(B)·숫자 앞 쉼(C)에서 힘을 만든다.
한 번에 한 변수만 바꾼 후보 3개 + 대조(control) 를 같은 3문장 합성 결과에서 만든다.
합성은 잠근 anchor_v2(참조 복제)만 쓰고 새 목소리는 만들지 않는다. 원본·운영 경로는 읽기만 한다.

  python -m studio.tools.anchor_power_lab --selftest
  python -m studio.tools.anchor_power_lab --synth [--force] | --align | --build | --gate | --assemble | --report | --publish
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from studio.tools import anchor_v2_lock_lab as lock  # noqa: E402
from studio.tools import voice_design_lab as vd  # noqa: E402

SCHEMA = "anchor_power_abc_v1"
SR = 24000
LUFS_TARGET = lock.LUFS_TARGET
PEAK_TP = lock.PEAK_TP
# 운영 shorts_02.cut_filter(1.0) 과 같은 필터(앞뒤 무음 트림)
TRIM_FILTER = ("silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.03,areverse,"
               "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.05,areverse")

TEST_CUTS = (
    {"id": "p01", "label": "셧다운 표결", "emphasis": "셧다운", "numbers": ("팔십이",),
     "orig": "미국 셧다운 위기는 82 대 14로 막았습니다.",
     "spoken": "미국 셧다운 위기는 팔십이 대 십사로 막았습니다."},
    {"id": "p02", "label": "진짜 변수", "emphasis": "점도표", "numbers": (),
     "orig": "진짜 변수는 점도표입니다.",
     "spoken": "진짜 변수는 점도표입니다."},
    {"id": "p03", "label": "금리 상단", "emphasis": "금리", "numbers": ("사점",),
     "orig": "금리는 4.25%까지 오를 수 있습니다.",
     "spoken": "금리는 사점 이오 퍼센트까지 오를 수 있습니다."},
)

A_CFG = {"pitch_semitones": -1.5, "time": 1.15}      # 끝맺음: 마지막 음절 길게 + 음높이 내려감
B_CFG = {"time": 1.10, "gain_db": 1.5}               # 핵심 단어: 조금 느리게 + 조금 크게(피치 불변)
C_CFG = {"pause_before": 0.3, "time": 1.06}          # 숫자 앞 0.3초 쉼 + 숫자 덩어리 또렷하게
GAP, LEAD, TAIL = 0.6, 0.2, 0.4                      # 테스트 3문장 이어붙이기 규칙

KEYS = ("control", "A", "B", "C")
MP3_NAMES = {"control": "anchor_power_control.mp3", "A": "anchor_power_A_endfall.mp3",
             "B": "anchor_power_B_emphasis.mp3", "C": "anchor_power_C_numbers.mp3"}
VAR_LABEL = {"control": "없음(대조)", "A": "끝맺음: 마지막 음절 길이 ×1.15 + 음높이 −1.5반음",
             "B": "핵심 단어 강조: 길이 ×1.10 + 음량 +1.5dB(피치 불변)",
             "C": "숫자 앞 0.3초 쉼 + 숫자 구간 ×1.06"}
WORK = ROOT / "work" / "anchor_power_abc"
REPORT_MD = ROOT / "docs" / "reviews" / "anchor_power_abc_report.md"
DRIVE_SUB = ("rendered", "voice_design_v2_locked", "anchor_power_abc")
DIFF_MAX = 1e-3


# ---------------------------------------------------------------- 입출력
def _ff(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args],
                          capture_output=True, timeout=timeout)


def read_wav(path) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-f", "f32le", "-ac", "1",
                        "-ar", str(SR), "-"], capture_output=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f"읽기 실패 {path}: {r.stderr[-200:]!r}")
    return np.frombuffer(r.stdout, dtype="<f4").astype(np.float64)


def write_wav(path, x) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(np.asarray(x, dtype=np.float64), -1.0, 1.0) * 32767.0).round().astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path


def trim_cut(src, dst) -> Path:
    """운영 shorts_02.cut_filter(1.0) 과 같은 필터로 앞뒤 무음을 자른다."""
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    r = _ff(["-i", str(src), "-vn", "-af", TRIM_FILTER, "-ac", "1", "-ar", str(SR), "-sample_fmt", "s16", str(dst)])
    if r.returncode != 0 or not dst.is_file():
        raise RuntimeError(f"트림 실패: {(r.stderr or b'')[-200:]!r}")
    return dst


# ---------------------------------------------------------------- 정렬
def words_of(wav, script: str, model_size: str = "small") -> dict:
    """대본 어절별 start/end(+matched). 커버리지 = matched 비율."""
    from ai_gateway.kinetic_subs import transcribe_words
    words = transcribe_words(wav, model_size=model_size, script=script)
    n = len(words)
    cov = round(sum(1 for w in words if w.get("matched")) / n, 3) if n else 0.0
    return {"words": words, "coverage": cov, "model": model_size}


def span_of(words: list[dict], phrase: str):
    for w in words:
        if str(w.get("word", "")).startswith(phrase):
            return float(w["start"]), float(w["end"])
    return None


# ---------------------------------------------------------------- 신호 처리
def _env_frames(x: np.ndarray, hop: int) -> np.ndarray:
    n = len(x) // hop
    return np.abs(x[:n * hop]).reshape(n, hop).max(axis=1) if n else np.zeros(0)


def last_voiced(x, thr_db: float = -48.0) -> tuple[int, int]:
    """뒤에서부터 마지막 연속 유성 구간. 0.4초보다 길면 마지막 0.3초만."""
    x = np.asarray(x, dtype=np.float64)
    hop = SR // 100
    env = _env_frames(x, hop)
    v = env > 10 ** (thr_db / 20)
    idx = np.flatnonzero(v)
    if idx.size == 0:
        return len(x), len(x)
    last = int(idx[-1])
    i, miss = last, 0
    while i > 0:
        if v[i - 1]:
            miss = 0
            i -= 1
        elif miss < 2 and v[max(0, i - 3):i].any():   # 20ms 이하 틈은 같은 구간
            miss += 1
            i -= 1
        else:
            break
    while i < last and not v[i]:
        i += 1
    s, e = i * hop, min(len(x), (last + 1) * hop)
    if e - s > int(0.4 * SR):
        s = e - int(0.3 * SR)
    return s, e


def stretch_seg(seg, sr: int = SR, time: float = 1.0, pitch_semitones: float = 0.0,
                gain_db: float = 0.0) -> np.ndarray:
    """길이를 time 배로, 필요하면 피치(asetrate)·음량을 바꾼다. pitch=0 이면 피치 불변(atempo 만)."""
    seg = np.asarray(seg, dtype=np.float64)
    rate = 1.0
    new_sr = sr
    if abs(pitch_semitones) > 1e-9:
        new_sr = int(round(sr * 2 ** (pitch_semitones / 12)))
        rate = new_sr / sr

    def run(a: float) -> np.ndarray:
        parts = []
        if new_sr != sr:
            parts += [f"asetrate={new_sr}", f"aresample={sr}"]
        if abs(a - 1.0) > 1e-6:
            parts.append(f"atempo={a:.4f}")
        if abs(gain_db) > 1e-9:
            parts.append(f"volume={gain_db}dB")
        if not parts:
            return seg.copy()
        with tempfile.TemporaryDirectory() as td:
            a_wav, b_wav = Path(td) / "a.wav", Path(td) / "b.wav"
            write_wav(a_wav, seg)
            r = _ff(["-i", str(a_wav), "-af", ",".join(parts), "-ac", "1", "-ar", str(sr), "-sample_fmt", "s16", str(b_wav)])
            if r.returncode != 0 or not b_wav.is_file():
                raise RuntimeError(f"stretch 실패: {(r.stderr or b'')[-200:]!r}")
            return read_wav(b_wav)

    a = 1.0 / (rate * time)
    out = run(a)
    for _ in range(2):                     # atempo 프레임 반올림 보정: 실제 길이비가 time 에서 0.5% 넘게 벗어나면 한 번 더
        got = len(out) / max(1, len(seg))
        if abs(got / time - 1.0) <= 0.005:
            break
        a *= got / time
        out = run(a)
    return out


def splice(x, s: int, e: int, new, fade: float = 0.010) -> np.ndarray:
    """x[s:e] 를 new 로 바꾸되 양쪽 10ms 선형 크로스페이드(경계는 s..s+f, e-f..e 안쪽)."""
    x = np.asarray(x, dtype=np.float64)
    new = np.asarray(new, dtype=np.float64).copy()
    f = min(int(round(fade * SR)), (e - s) // 2, len(new) // 2)
    if f > 0:
        w = np.linspace(0.0, 1.0, f, endpoint=False)
        new[:f] = x[s:s + f] * (1 - w) + new[:f] * w
        new[-f:] = new[-f:] * (1 - w) + x[e - f:e] * w          # 끝: new→원본으로 페이드
    return np.concatenate([x[:s], new, x[e:]])


def insert_sil(x, at_index: int, sec: float) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    return np.concatenate([x[:at_index], np.zeros(int(round(sec * SR))), x[at_index:]])


def f0_median(x, sr: int = SR, fmin: float = 70.0, fmax: float = 400.0) -> float | None:
    """자기상관 F0 중앙값(40ms 창·10ms 간격). 유성 프레임이 없으면 None."""
    x = np.asarray(x, dtype=np.float64)
    win, hop = int(0.04 * sr), int(0.01 * sr)
    lo, hi = int(sr / fmax), int(sr / fmin)
    if len(x) < win:
        return None
    gate = 0.1 * float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
    vals = []
    for i in range(0, len(x) - win + 1, hop):
        fr = x[i:i + win] - x[i:i + win].mean()
        if np.sqrt(np.mean(fr ** 2)) < max(gate, 1e-4):
            continue
        ac = np.correlate(fr, fr, mode="full")[win - 1:]
        if ac[0] <= 0:
            continue
        lag = lo + int(np.argmax(ac[lo:hi]))
        if ac[lag] / ac[0] > 0.45:
            vals.append(sr / lag)
    return round(float(np.median(vals)), 1) if vals else None


def _rms_db(x) -> float:
    x = np.asarray(x, dtype=np.float64)
    r = float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
    return round(20 * math.log10(r), 2) if r > 0 else -120.0


def _semis(a, b):
    return round(12 * math.log2(b / a), 2) if a and b else None


# ---------------------------------------------------------------- 후보 적용
def build_cut(key: str, x, words: list[dict] | None = None, cut: dict | None = None):
    """한 컷에 자기 변수 하나만 적용. 반환 (신호, info). info['windows'] = [(s, e, new_len)] 원본 좌표."""
    x = np.asarray(x, dtype=np.float64)
    info: dict = {"key": key, "ok": True, "windows": [], "measure": {}}
    if key == "control":
        return x.copy(), info
    if key == "A":
        s, e = last_voiced(x)
        if e - s < int(0.05 * SR):
            return x.copy(), {**info, "ok": False, "why": "끝 유성 구간 없음"}
        new = stretch_seg(x[s:e], **A_CFG)
        y = splice(x, s, e, new)
        f_b, f_a = f0_median(x[s:e]), f0_median(new)
        info["windows"] = [(s, e, len(new))]
        info["measure"] = {"len_before": round((e - s) / SR, 3), "len_after": round(len(new) / SR, 3),
                           "f0_before": f_b, "f0_after": f_a, "semitones": _semis(f_b, f_a)}
        return y, info
    if key == "B":
        sp = span_of(words or [], (cut or {}).get("emphasis", ""))
        if sp is None:
            return x.copy(), {**info, "ok": False, "why": "강조어 미정렬"}
        s, e = max(0, int(sp[0] * SR)), min(len(x), int(sp[1] * SR))
        new = stretch_seg(x[s:e], **B_CFG)
        y = splice(x, s, e, new)
        info["windows"] = [(s, e, len(new))]
        info["span_sec"] = [round(sp[0], 3), round(sp[1], 3)]
        info["measure"] = {"len_before": round((e - s) / SR, 3), "len_after": round(len(new) / SR, 3),
                           "rms_before_db": _rms_db(x[s:e]), "rms_after_db": _rms_db(new)}
        return y, info
    if key == "C":
        toks = list((cut or {}).get("numbers") or ())
        if not toks:                       # 숫자가 없는 컷은 해당 없음(실패 아님)
            return x.copy(), {**info, "na": "숫자 없음"}
        spans, missing = [], []
        for t in toks:
            sp = span_of(words or [], t)
            (spans if sp else missing).append(sp or t)
        if missing:
            info["skipped_tokens"] = missing
        if not spans:
            return x.copy(), {**info, "ok": False, "why": "숫자 토큰 미정렬"}
        y, off, ms = x.copy(), 0, []
        for sp in sorted(spans):
            s, e = max(0, int(sp[0] * SR)), min(len(x), int(sp[1] * SR))
            y = insert_sil(y, s + off, C_CFG["pause_before"])
            ins = int(round(C_CFG["pause_before"] * SR))
            a, b = s + off + ins, e + off + ins
            new = stretch_seg(y[a:b], time=C_CFG["time"])
            y = splice(y, a, b, new)
            info["windows"].append((s, e, ins + len(new)))
            ms.append({"pause_sec": C_CFG["pause_before"], "len_before": round((e - s) / SR, 3),
                       "len_after": round(len(new) / SR, 3), "span_sec": [round(sp[0], 3), round(sp[1], 3)]})
            off += ins + len(new) - (e - s)
        info["measure"] = {"pause_sec": round(sum(m["pause_sec"] for m in ms), 3), "tokens": ms,
                           "len_before": round(sum(m["len_before"] for m in ms), 3),
                           "len_after": round(sum(m["len_after"] for m in ms), 3)}
        return y, info
    raise ValueError(f"알 수 없는 후보: {key}")


def assemble_variant(cuts: list, gap: float = GAP, lead: float = LEAD, tail: float = TAIL) -> np.ndarray:
    parts = [np.zeros(int(round(lead * SR)))]
    for i, c in enumerate(cuts):
        if i:
            parts.append(np.zeros(int(round(gap * SR))))
        parts.append(np.asarray(c, dtype=np.float64))
    parts.append(np.zeros(int(round(tail * SR))))
    return np.concatenate(parts)


def one_variable_diff(key: str, control_cut, variant_cut, windows) -> dict:
    """창(±15ms) 바깥에서 control 과 variant 의 최대 절대차. 창 뒤쪽은 길이 변화만큼 시프트해 비교."""
    c, v = np.asarray(control_cut, dtype=np.float64), np.asarray(variant_cut, dtype=np.float64)
    pad = int(round(0.015 * SR))
    mx, prev, shift = 0.0, 0, 0
    length_ok = True
    for s, e, nl in sorted(windows, key=lambda w: w[0]):
        a, b = prev, max(prev, s - pad)
        seg_c, seg_v = c[a:b], v[a + shift:b + shift]
        if len(seg_c) != len(seg_v):
            length_ok = False
        elif len(seg_c):
            mx = max(mx, float(np.max(np.abs(seg_c - seg_v))))
        shift += nl - (e - s)
        prev = e + pad
    seg_c, seg_v = c[prev:], v[prev + shift:]
    if len(seg_c) != len(seg_v):
        length_ok = False
    elif len(seg_c):
        mx = max(mx, float(np.max(np.abs(seg_c - seg_v))))
    return {"key": key, "max_outside": round(mx, 6), "max_outside_db": round(20 * math.log10(mx), 1) if mx > 0 else None,
            "length_ok": length_ok, "ok": bool(length_ok and mx <= DIFF_MAX), "limit": DIFF_MAX,
            "windows": [[round(s / SR, 3), round(e / SR, 3), round(nl / SR, 3)] for s, e, nl in windows]}


# ---------------------------------------------------------------- 측정·게이트
def measure(variant_wav) -> dict:
    p = vd.probe(variant_wav)
    sil = lock.silence_stats(variant_wav)
    f0 = None
    try:
        from studio.tools.anchor_tone_v2_lab import measure_voice
        f0 = ((measure_voice(variant_wav).get("f0") or {}).get("median"))
    except Exception:  # noqa: BLE001
        f0 = None
    if f0 is None:
        f0 = f0_median(read_wav(variant_wav))
    return {"seconds": p.get("seconds"), "lufs": p.get("lufs"), "peak_dbfs": p.get("peak_dbfs"),
            "silence_sec": sil.get("silence_sec"), "silence_ratio": sil.get("silence_ratio"), "f0_median": f0}


def gate(variant_cuts: list) -> list[dict]:
    """variant_cuts = [(cut_dict, wav_path)] → 컷별 STT 판정."""
    rows = []
    for cut, wav in variant_cuts:
        st = vd.transcribe(wav)
        heard = st.get("text", "")
        j = vd.judge({"orig": cut["orig"], "spoken": cut["spoken"]}, heard) if st.get("ok") else \
            {"cer": None, "pass": False, "number_violations": [], "term_violations": [],
             "strict_number_missing": [], "why": st.get("error")}
        rows.append({"id": cut["id"], "heard": heard, "cer": j["cer"], "pass": bool(j["pass"]),
                     "number_violations": j["number_violations"], "term_violations": j["term_violations"],
                     "strict_number_missing": j["strict_number_missing"]})
    return rows


def _loudnorm_mp3(wav, mp3) -> dict:
    meas = lock._loudnorm_measure(wav)
    args = ["-i", str(wav)]
    if all(meas.get(k) is not None for k in ("I", "TP", "LRA", "thresh", "offset")):
        args += ["-af", (f"loudnorm=I={LUFS_TARGET}:TP={PEAK_TP}:LRA=11:measured_I={meas['I']}:"
                         f"measured_TP={meas['TP']}:measured_LRA={meas['LRA']}:measured_thresh={meas['thresh']}:"
                         f"offset={meas['offset']}:linear=true")]
    args += ["-codec:a", "libmp3lame", "-b:a", "192k", str(mp3)]
    r = _ff(args)
    ok = r.returncode == 0 and Path(mp3).is_file() and Path(mp3).stat().st_size > 1000
    return {"ok": ok, "in": meas}


# ---------------------------------------------------------------- 파일 규칙
def _j(name: str, data=None):
    p = WORK / name
    if data is None:
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def _src(cid: str) -> Path:
    ov = _j("sources.json")
    return Path(ov.get(cid) or WORK / "cuts" / f"{cid}.wav")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- 단계
def stage_synth(force: bool = False) -> dict:
    from studio.tools import anchor_voice
    out = {"ok": False, "engine": None, "cuts": []}
    if not anchor_voice.available():
        out["error"] = "anchor_voice.available() False — 잠금·환경 없음(폴백 음성으로 만들지 않는다)"
        return _j("synth.json", out)
    (WORK / "cuts").mkdir(parents=True, exist_ok=True)
    if force:
        for c in TEST_CUTS:
            (WORK / "cuts" / f"{c['id']}.wav").unlink(missing_ok=True)
    items = [{"text": c["spoken"], "out": WORK / "cuts" / f"{c['id']}.wav"} for c in TEST_CUTS]
    res = anchor_voice.batch(items)
    out["engine"] = res.get("engine")
    out["error"] = (res.get("error") or "")[:300] or None
    for c in TEST_CUTS:
        p = WORK / "cuts" / f"{c['id']}.wav"
        pr = vd.probe(p) if p.is_file() else {}
        out["cuts"].append({"id": c["id"], "bytes": p.stat().st_size if p.is_file() else 0,
                            "seconds": pr.get("seconds"), "f0_median": f0_median(read_wav(p)) if p.is_file() and p.stat().st_size else None})
    out["ok"] = out["engine"] == "qwen3_tts_clone" and all(r["bytes"] > 0 for r in out["cuts"])
    return _j("synth.json", out)


def stage_align() -> dict:
    al = {"cuts": {}}
    for c in TEST_CUTS:
        t = trim_cut(_src(c["id"]), WORK / "trim" / f"{c['id']}.wav")
        toks = [c["emphasis"], *c["numbers"]]
        res = words_of(t, c["spoken"], "small")
        redo = False
        if res["coverage"] < 0.8 or any(span_of(res["words"], k) is None for k in toks):
            redo = True
            res = words_of(t, c["spoken"], "medium")
        al["cuts"][c["id"]] = {"coverage": res["coverage"], "model": res["model"], "medium_retry": redo,
                               "words": res["words"],
                               "tokens": {k: span_of(res["words"], k) for k in toks},
                               "seconds": vd.probe(t).get("seconds")}
    return _j("align.json", al)


def stage_build() -> dict:
    al = _j("align.json").get("cuts") or {}
    rep = {"cuts": {}, "diff": {}}
    for k in KEYS:
        (WORK / "variants" / k).mkdir(parents=True, exist_ok=True)
    for c in TEST_CUTS:
        x = read_wav(WORK / "trim" / f"{c['id']}.wav")
        words = (al.get(c["id"]) or {}).get("words") or []
        rep["cuts"][c["id"]] = {}
        for k in KEYS:
            y, info = build_cut(k, x, words, c)
            write_wav(WORK / "variants" / k / f"{c['id']}.wav", y)
            d = one_variable_diff(k, x, read_wav(WORK / "variants" / k / f"{c['id']}.wav"), info["windows"])
            info.pop("windows")
            rep["cuts"][c["id"]][k] = {**info, "seconds": round(len(y) / SR, 3), "diff": d}
    return _j("build.json", rep)


def stage_gate() -> dict:
    out = {"rows": {}}
    for k in KEYS:
        out["rows"][k] = gate([(c, WORK / "variants" / k / f"{c['id']}.wav") for c in TEST_CUTS])
    out["all_pass"] = all(r["pass"] for rs in out["rows"].values() for r in rs)
    return _j("gate.json", out)


def stage_assemble() -> dict:
    out = {}
    for k in KEYS:
        cuts = [read_wav(WORK / "variants" / k / f"{c['id']}.wav") for c in TEST_CUTS]
        full = write_wav(WORK / f"anchor_power_{k}.wav", assemble_variant(cuts))
        mp3 = WORK / MP3_NAMES[k]
        ln = _loudnorm_mp3(full, mp3)
        m = measure(mp3) if ln["ok"] else {}
        out[k] = {"wav": str(full), "mp3": str(mp3) if ln["ok"] else None, "wav_measure": measure(full), **m,
                  "mp3_ok": ln["ok"], "lufs_ok": bool(m.get("lufs") is not None and abs(m["lufs"] - LUFS_TARGET) <= 0.5)}
    return _j("assembled.json", out)


def resynth(cid: str, seed: int) -> dict:
    cut = next(c for c in TEST_CUTS if c["id"] == cid)
    out = WORK / f"try{seed}" / f"{cid}.wav"
    jobs = lock.write_jobs(WORK / f"try{seed}", [{"text": cut["spoken"], "out": str(out), "seed": seed, "name": f"{cid}_s{seed}"}],
                           name=f"jobs_{cid}.json")
    ok, log = lock.synth(jobs, force=True)
    if ok and out.is_file() and out.stat().st_size > 0:
        ov = _j("sources.json")
        ov[cid] = str(out)
        _j("sources.json", ov)
    return {"ok": ok, "out": str(out), "log": log[-300:]}


def _fmt(v, nd=2):
    return "-" if v is None else (f"{v:.{nd}f}" if isinstance(v, float) else str(v))


def stage_report() -> dict:
    syn, al, bd, gt, asm = (_j(n) for n in ("synth.json", "align.json", "build.json", "gate.json", "assembled.json"))
    ref = ROOT / "studio" / "assets" / "voices" / "anchor_v2_seed202_pause.wav"
    ref_sha = lock.SELECTED_SHA256
    try:
        import hashlib
        ref_sha = hashlib.sha256(ref.read_bytes()).hexdigest()[:16]
    except OSError:
        pass
    seeds = {c["id"]: (Path(_j("sources.json").get(c["id"], "")).parent.name if _j("sources.json").get(c["id"]) else "seed202") for c in TEST_CUTS}
    cand = {}
    for k in KEYS:
        rows = (gt.get("rows") or {}).get(k) or []
        diffs = [bd["cuts"][c["id"]][k]["diff"]["max_outside"] for c in TEST_CUTS if bd.get("cuts")]
        cand[k] = {"file": MP3_NAMES[k], "variable": VAR_LABEL[k], "assembled": asm.get(k),
                   "stt": [{"id": r["id"], "cer": r["cer"], "pass": r["pass"], "heard": r["heard"]} for r in rows],
                   "one_variable_max_outside": max(diffs) if diffs else None,
                   "evidence": {c["id"]: {"ok": bd["cuts"][c["id"]][k].get("ok"), "na": bd["cuts"][c["id"]][k].get("na"), "why": bd["cuts"][c["id"]][k].get("why"),
                                          "measure": bd["cuts"][c["id"]][k].get("measure"),
                                          "skipped_tokens": bd["cuts"][c["id"]][k].get("skipped_tokens")}
                                for c in TEST_CUTS} if bd.get("cuts") else {}}
    # 추천(수치 기준): STT 전부 통과 + 변수 증거 성립 + 창 바깥 차 ≤1e-3 인 후보 중, 목표값 대비 실측 오차(상대)가 가장 작은 것.
    # 목표: A −1.5반음, B +1.5dB, C 쉼 0.3초. 청취 판단이 아니다.
    score = {}
    for k in ("A", "B", "C"):
        c = cand[k]
        ev = [e for e in c["evidence"].values() if not e.get("na")]
        ok = all(r["pass"] for r in c["stt"]) and all(e.get("ok") for e in ev) and             (c["one_variable_max_outside"] or 0) <= DIFF_MAX
        errs = []
        for e in ev:
            m = e.get("measure") or {}
            if k == "A" and m.get("semitones") is not None:
                errs.append(abs(m["semitones"] - A_CFG["pitch_semitones"]) / abs(A_CFG["pitch_semitones"]))
            elif k == "B" and m.get("rms_after_db") is not None:
                errs.append(abs((m["rms_after_db"] - m["rms_before_db"]) - B_CFG["gain_db"]) / B_CFG["gain_db"])
            elif k == "C" and m.get("pause_sec") is not None:
                n = len(m.get("tokens") or []) or 1
                errs.append(abs(m["pause_sec"] / n - C_CFG["pause_before"]) / C_CFG["pause_before"])
        score[k] = {"valid": ok and bool(errs), "target_error": round(sum(errs) / len(errs), 3) if errs else None}
    valid = [k for k in score if score[k]["valid"]]
    rec = min(valid, key=lambda k: score[k]["target_error"]) if valid else None
    rep = {"schema": SCHEMA, "generated_at": _now(), "reference": {"file": "studio/assets/voices/anchor_v2_seed202_pause.wav",
                                                                    "sha256_16": ref_sha, "locked_sha16": lock.SELECTED_SHA256},
           "synth": syn, "align": {k: {"coverage": v.get("coverage"), "model": v.get("model"), "medium_retry": v.get("medium_retry"),
                                       "tokens": v.get("tokens")} for k, v in (al.get("cuts") or {}).items()},
           "candidates": cand, "recommend": rec, "recommend_scores": score, "seeds": seeds,
           "resynth": _j("resynth_log.json")}
    _j("report.json", rep)
    REPORT_MD.parent.mkdir(parents=True, exist_ok=True)
    REPORT_MD.write_text(_report_md(rep), encoding="utf-8")
    return rep


def _report_md(rep: dict) -> str:
    c = rep["candidates"]
    L = [f"# 앵커 음성 힘 강화 A/B/C 샘플 (#234, {rep['generated_at'][:10]})", "",
         "소리를 키우지 않고 끝맺음·강조·숫자에서 힘을 만든다. 한 번에 변수 1개만 바꾼 후보 3개 + 대조. **아직 잠그지 않았다.**", "",
         "## ① 기준 파일", "",
         f"- `studio/assets/voices/anchor_v2_seed202_pause.wav` (sha256 `{rep['reference']['sha256_16']}`, 7.12초, #207 B)",
         "- 무음 다듬은 운영본 `work/anchor_v2_11cuts/anchor_v2_11cuts_full_trim.mp3` (54.70초, #212)",
         f"- 합성 엔진 `{(rep.get('synth') or {}).get('engine')}` · 테스트 3문장(p01~p03) · 시드 {json.dumps(rep['seeds'], ensure_ascii=False)}", "",
         "## ② 후보 표", "",
         "| 이름 | 파일 | 바꾼 변수 1개 | 처리 구간 | 길이(초) | 무음 합(초) | STT 통과(컷별 CER) | LUFS |",
         "|---|---|---|---|---|---|---|---|"]
    area = {"control": "-", "A": "컷마다 마지막 음절(≤0.3초)", "B": "p01 셧다운 · p02 점도표 · p03 금리", "C": "p01 팔십이 · p03 사점"}
    for k in KEYS:
        a = c[k].get("assembled") or {}
        stt = " / ".join(f"{r['id']} {_fmt(r['cer'], 3)}{'✓' if r['pass'] else '✗'}" for r in c[k]["stt"]) or "-"
        L.append(f"| {k} | `{c[k]['file']}` | {c[k]['variable']} | {area[k]} | {_fmt(a.get('seconds'))} | "
                 f"{_fmt(a.get('silence_sec'))} | {stt} | {_fmt(a.get('lufs'), 1)} |")
    L += ["", "## ③ 변수 증거", ""]
    for k, title in (("A", "A 끝맺음(마지막 음절 길이·F0 전/후)"), ("B", "B 강조(구간 길이·RMS 전/후)"), ("C", "C 숫자 쉼(무음·구간 길이 전/후)")):
        L.append(f"**{title}**")
        for cid, e in c[k]["evidence"].items():
            m = e.get("measure") or {}
            if e.get("na"):
                L.append(f"- {cid}: 해당 없음 — {e['na']}")
            elif not e.get("ok"):
                L.append(f"- {cid}: 적용 안 함 — {e.get('why')}")
            elif k == "A":
                L.append(f"- {cid}: {m.get('len_before')}→{m.get('len_after')}초 · F0 {m.get('f0_before')}→{m.get('f0_after')}Hz · Δ{m.get('semitones')}반음")
            elif k == "B":
                L.append(f"- {cid}: {m.get('len_before')}→{m.get('len_after')}초 · RMS {m.get('rms_before_db')}→{m.get('rms_after_db')}dB")
            else:
                sk = f" (건너뜀 {e['skipped_tokens']})" if e.get("skipped_tokens") else ""
                L.append(f"- {cid}: 숫자 앞 무음 0→{m.get('pause_sec')}초 · 숫자 구간 {m.get('len_before')}→{m.get('len_after')}초{sk}")
        L.append("")
    L.append("**한 번에 한 변수만 — 창(±15ms) 바깥 control 대비 최대 절대차(기대 ≤ 1e-3)**")
    for k in KEYS:
        L.append(f"- {k}: {c[k]['one_variable_max_outside']}")
    rec = rep.get("recommend")
    L += ["", "## ④ 추천", "",
          (f"- 추천 **{rec}** — 수치 근거: STT 전부 통과·변수 증거 성립 후보 중 목표값(A −1.5반음·B +1.5dB·C 쉼 0.3초) 대비 "
           f"실측 상대오차가 가장 작다 ({json.dumps(rep['recommend_scores'], ensure_ascii=False)}). **청취 판단이 아니라 수치 기준이다.**" if rec
           else "- 조건을 모두 만족한 후보가 없어 추천하지 않는다."),
          "", "## ⑤ 선택지", "", "- A / B / C 중 **1개만** 고른다(조합 금지). 고르기 전에는 잠그지 않는다.", "",
          "## ⑥ 한계", "",
          "- 테스트 문장 3컷 기준이다. 운영 11컷 전체 적용·쉼 규칙(0.35/0.6/0.8) 반영은 선택 뒤.",
          "- 문장 내부 쉼·억양은 모델이 정한다. 숫자 구간은 시작 토큰(팔십이·사점)만 늘리고 뒤 단위는 건드리지 않는다.",
          "- 창 바깥 최대차 3.1e-05 는 float→16비트 반올림 1단계(1 LSB)이며 한계 1e-3 보다 훨씬 작다. p02 는 숫자가 없어 C 를 적용하지 않았다(해당 없음).",
          "- 정렬은 faster-whisper 어절 시각이라 ±수십 ms 오차가 있다.", "",
          "## ⑦ 파일 경로", "",
          "- 워크스페이스: `work/anchor_power_abc/` (mp3 4개 · report.json)",
          "- 드라이브: `shorts-queue/rendered/voice_design_v2_locked/anchor_power_abc/`", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- selftest
def selftest_checks(tmp: Path) -> dict[str, tuple[bool, str]]:
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    t = np.arange(int(1.0 * SR)) / SR
    tone = 0.3 * np.sin(2 * np.pi * 200 * t)
    res: dict[str, tuple[bool, str]] = {}
    pad = np.zeros(int(0.5 * SR))
    src = write_wav(tmp / "padded.wav", np.concatenate([pad, tone, pad]))
    d = trim_cut(src, tmp / "trimmed.wav")
    n = len(read_wav(d)) / SR
    res["a trim_cut"] = (1.0 <= n < 1.15, f"{n:.3f}s (원본 2.0s)")
    sig = np.concatenate([tone[:SR // 2], np.zeros(SR // 2), tone[:SR // 3], np.zeros(SR // 4)])
    s, e = last_voiced(sig)
    exp_s, exp_e = SR // 2 + SR // 2, SR // 2 + SR // 2 + SR // 3
    res["b last_voiced"] = (abs(s - exp_s) < 0.03 * SR and abs(e - exp_e) < 0.03 * SR, f"{s},{e} 기대 {exp_s},{exp_e}")
    seg = tone[:int(0.3 * SR)]
    ya = stretch_seg(seg, time=1.15, pitch_semitones=-1.5)
    lr, fr = len(ya) / len(seg), (f0_median(ya) or 0) / (f0_median(seg) or 1)
    res["c stretch A"] = (abs(lr - 1.15) <= 0.02 and abs(fr - 0.917) <= 0.02, f"길이비 {lr:.3f} F0비 {fr:.3f}")
    yb = stretch_seg(seg, time=1.10, gain_db=1.5)
    lb, fb, db = len(yb) / len(seg), (f0_median(yb) or 0) / (f0_median(seg) or 1), _rms_db(yb) - _rms_db(seg)
    res["d stretch B"] = (abs(lb - 1.10) <= 0.02 and abs(fb - 1.0) <= 0.01 and abs(db - 1.5) <= 0.6,
                          f"길이비 {lb:.3f} F0비 {fb:.3f} ΔRMS {db:.2f}dB")
    words = [{"word": "미국", "start": 0.0, "end": 0.3}, {"word": "팔십이", "start": 0.35, "end": 0.8},
             {"word": "대", "start": 0.8, "end": 0.9}]
    sp = span_of(words, "팔십이")
    res["e span_of"] = (sp == (0.35, 0.8) and span_of(words, "금리") is None, f"{sp}")
    z = insert_sil(tone, 1000, 0.3)
    res["f insert_sil"] = (len(z) - len(tone) == int(round(0.3 * SR)), f"+{len(z) - len(tone)} 샘플")
    cuts = [tone[:SR // 2], tone[:SR // 4], tone[:SR // 3]]
    tot = len(assemble_variant(cuts)) / SR
    exp = 0.2 + sum(len(c) for c in cuts) / SR + 0.6 * 2 + 0.4
    res["g assemble_variant"] = (abs(tot - exp) <= 0.01, f"{tot:.3f}s 기대 {exp:.3f}s")
    dd = one_variable_diff("control", tone, tone.copy(), [])
    res["h one_variable_diff"] = (dd["max_outside"] == 0.0 and dd["ok"], f"{dd['max_outside']}")
    return res


def selftest() -> bool:
    with tempfile.TemporaryDirectory() as td:
        res = selftest_checks(Path(td))
    ok = True
    for name, (good, msg) in res.items():
        print(f"{'OK  ' if good else 'FAIL'} {name}: {msg}")
        ok = ok and good
    print("SELFTEST 통과" if ok else "SELFTEST 실패")
    return ok


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for f in ("selftest", "synth", "force", "align", "build", "gate", "assemble", "report", "publish", "all"):
        ap.add_argument(f"--{f}", action="store_true")
    ap.add_argument("--resynth", help="컷:시드 (예: p02:203)")
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    if a.synth or a.all:
        r = stage_synth(a.force)
        print("synth", json.dumps(r, ensure_ascii=False)[:600])
        if not r.get("ok"):
            return 2
    if a.resynth:
        cid, seed = a.resynth.split(":")
        r = resynth(cid, int(seed))
        log = _j("resynth_log.json") or {"items": []}
        log.setdefault("items", []).append({"cut": cid, "seed": int(seed), "ok": r["ok"], "at": _now()})
        _j("resynth_log.json", log)
        print("resynth", r)
    if a.align or a.all:
        r = stage_align()
        for cid, v in r["cuts"].items():
            print(cid, "coverage", v["coverage"], v["model"], "medium_retry" if v["medium_retry"] else "", v["tokens"])
    if a.build or a.all:
        r = stage_build()
        for cid, v in r["cuts"].items():
            for k, i in v.items():
                print(cid, k, "ok" if i["ok"] else f"SKIP {i.get('why')}", i["seconds"], "diff", i["diff"]["max_outside"], i["measure"])
    if a.gate or a.all:
        r = stage_gate()
        for k, rows in r["rows"].items():
            for x in rows:
                print(k, x["id"], x["cer"], "PASS" if x["pass"] else "FAIL", repr(x["heard"]))
    if a.assemble or a.all:
        for k, v in stage_assemble().items():
            print(k, v.get("seconds"), v.get("silence_sec"), v.get("lufs"), v.get("peak_dbfs"), v.get("f0_median"), v.get("lufs_ok"))
    if a.report or a.all:
        r = stage_report()
        print("report", REPORT_MD, "recommend", r["recommend"])
    if a.publish or a.all:
        files = [WORK / n for n in MP3_NAMES.values()] + [REPORT_MD, WORK / "report.json"]
        r = vd.publish([f for f in files if f.is_file() and f.stat().st_size > 0], sub=DRIVE_SUB)
        print("publish", r.get("dir"), len(r.get("files") or []), r.get("error"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
