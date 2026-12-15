"""#341b — #340 확장: Gemini 한 요청판 + 강조 DSP + CosyVoice2 변형 + 4+1지표 모니터. 영상·재합성 없음(이미 만든 wav 만 쓴다).

  python tools/voice_compare_341b.py --all | --build | --monitor | --upload | --selftest
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import voice_compare_340 as v  # noqa: E402

WORK, BLOCKS = v.WORK, v.BLOCKS
KEYWORD = {"b1": "팔백십육 원", "b2": "팔백이십이 원"}
ALT = {"b1": ["팔백십육"], "b2": ["팔백이십이"]}   # 정렬은 어절 단위 — 숫자 어절만 강조(단위 "원" 은 제외)
SCRIPT = [t for _, t in BLOCKS]
# 변형 이름 -> (블록 wav 패턴, 합본 mp3)
VARIANTS = {
    "gemini_2calls": ("{b}.gemini.wav", "sample_340_gemini_tts.mp3"),
    "gemini_oneshot": ("oneshot_{b}.wav", "sample_341_gemini_oneshot.mp3"),
    "gemini_oneshot_emph": ("{b}.gemini.emph.wav", "sample_341_gemini_oneshot_emph.mp3"),
    "cosy": ("{b}.cosy.wav", "sample_340_cosyvoice2.mp3"),
    "cosy_emph": ("{b}.cosy.emph.wav", "sample_340_cosyvoice2_emph.mp3"),
    "cosy_instruct": ("{b}.cosyinst.wav", "sample_340_cosyvoice2_instruct.mp3"),
}


def srcs(name):
    pat = VARIANTS[name][0]
    return [WORK / pat.format(b=b) for b, _ in BLOCKS]


def build_mp3(name: str) -> bool:
    ss = srcs(name)
    if not all(s.is_file() for s in ss):
        return False
    mp3 = WORK / VARIANTS[name][1]
    if mp3.is_file() and name == "gemini_2calls":
        return True
    gap = WORK / "gap.wav"
    v._silence(gap, v.GAP_S)
    parts = []
    for (b, _), s in zip(BLOCKS, ss):
        d = WORK / f"{name}.{b}.48k.wav"
        v._norm_wav(s, d)
        parts.append(d)
    lst = WORK / f"concat_{name}.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\nfile '{gap.as_posix()}'\n" for p in parts[:-1])
                   + f"file '{parts[-1].as_posix()}'\n", encoding="utf-8")
    joined = WORK / f"joined_{name}.wav"
    r = v.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
    if r.returncode:
        raise RuntimeError(r.stderr[-300:])
    m = v._measure(joined)
    r = v.run(["ffmpeg", "-y", "-v", "error", "-i", str(joined), "-af", v.loudnorm_filter(m), "-ar", "48000", "-ac", "1",
               "-c:a", "libmp3lame", "-b:a", "192k", str(mp3)])
    if r.returncode:
        raise RuntimeError(r.stderr[-300:])
    return True


def emphasize(src_pat: str, dst_pat: str, label: str) -> dict:
    from studio.tools import anchor_emphasis as ae
    out = {}
    for b, text in BLOCKS:
        src, dst = WORK / src_pat.format(b=b), WORK / dst_pat.format(b=b)
        res = None
        for w in ALT[b]:
            res = ae.apply_cut(src, dst, w, spoken=text)
            if res.get("applied"):
                res["word_used"] = w
                break
        out[b] = res
        print(label, b, res.get("why"), {k: res["measure"].get(k) for k in ("ratio", "gain_db", "semitones", "word")}, flush=True)
    return out


def kw_stats(path: Path, b: str, text: str) -> dict | None:
    """원본 파일에서 핵심어 구간 RMS−블록 RMS(dB)·구간 길이/블록 길이·F0 를 잰다(instruct 판정용)."""
    import numpy as np
    from studio.tools import anchor_emphasis as ae
    from studio.tools.anchor_power_lab import read_wav, f0_median, _rms_db
    info = ae.words_of(path, text, ae.MODEL_SIZE)
    words = info["words"] if isinstance(info, dict) else info
    span = None
    for w in ALT[b]:
        span = ae.span_of(words, w)
        if span is None:
            hit = next((x for x in words if str(x.get("word", "")).startswith(w)), None)
            span = (float(hit["start"]), float(hit["end"])) if hit else None
        if span:
            break
    if not span:
        return None
    x = read_wav(path)
    s, e = int(span[0] * ae.SR), int(span[1] * ae.SR)
    seg = x[s:e]
    return {"rel_rms_db": round(_rms_db(seg) - _rms_db(x), 2), "dur_frac": round((e - s) / len(x), 4),
            "f0": f0_median(seg), "span": [round(span[0], 2), round(span[1], 2)]}


def semis(a, b):
    import math
    return None if not a or not b else round(12 * math.log2(b / a), 2)


def judge_emphasis(emph: dict, instruct_stats: dict) -> list[dict]:
    rows = []
    for eng, key in (("gemini(one-shot)", "gemini_dsp"), ("cosy2", "cosy_dsp")):
        for b, r in emph[key].items():
            m = r.get("measure") or {}
            if not r.get("applied"):
                rows.append({"engine": eng, "method": "DSP", "block": b, "keyword": KEYWORD[b],
                             "rms_db": None, "semitones": None, "ratio": m.get("ratio"),
                             "verdict": f"fail — 강조가 안 걸렸다({r.get('why')})"})
                continue
            ok = abs(m["gain_db"] - 1.5) <= 0.5 and abs(m["semitones"]) <= 0.3 and abs(m["ratio"] - 1.1) <= 0.1
            rows.append({"engine": eng, "method": "DSP", "block": b, "keyword": KEYWORD[b], "rms_db": m["gain_db"],
                         "semitones": m["semitones"], "ratio": m["ratio"],
                         "verdict": "ok" if ok else "fail — 목표 밖"})
    for b, st in instruct_stats.items():
        if not st:
            rows.append({"engine": "cosy2", "method": "instruct", "block": b, "keyword": KEYWORD[b], "rms_db": None,
                         "semitones": None, "ratio": None, "verdict": "fail — 핵심어 미정렬"})
            continue
        d_rms = round(st["inst"]["rel_rms_db"] - st["base"]["rel_rms_db"], 2)
        d_semi = semis(st["base"]["f0"], st["inst"]["f0"])
        ratio = round(st["inst"]["dur_frac"] / st["base"]["dur_frac"], 3) if st["base"]["dur_frac"] else None
        ok = abs(d_rms - 1.5) <= 0.5 and (d_semi is None or abs(d_semi) <= 0.3) and ratio and abs(ratio - 1.1) <= 0.1
        rows.append({"engine": "cosy2", "method": "instruct", "block": b, "keyword": KEYWORD[b], "rms_db": d_rms,
                     "semitones": d_semi, "ratio": ratio, "verdict": "ok" if ok else "fail — 강조가 안 걸렸다(목표 밖)"})
    return rows


def do_all() -> dict:
    from studio.tools import voice_monitor as vm
    summ_p = WORK / "summary_340.json"
    summ = json.loads(summ_p.read_text(encoding="utf-8"))
    emph = {"gemini_dsp": emphasize("oneshot_{b}.wav", "{b}.gemini.emph.wav", "gemini"),
            "cosy_dsp": emphasize("{b}.cosy.wav", "{b}.cosy.emph.wav", "cosy")}
    inst = {}
    for b, text in BLOCKS:
        try:
            inst[b] = {"base": kw_stats(WORK / f"{b}.cosy.wav", b, text), "inst": kw_stats(WORK / f"{b}.cosyinst.wav", b, text)}
            if not inst[b]["base"] or not inst[b]["inst"]:
                inst[b] = None
        except Exception as ex:  # noqa: BLE001
            print("kw_stats FAIL", b, ex)
            inst[b] = None
    rows = judge_emphasis(emph, inst)
    built = {n: build_mp3(n) for n in VARIANTS}
    mon = {}
    for n, (_, mp3) in VARIANTS.items():
        if not built[n]:
            continue
        mon[n] = vm.measure(srcs(n), WORK / mp3, SCRIPT)
        # 블록별 아티팩트(귀로 확인한 위치와 대조용)
        mon[n]["block_artifacts"] = {b: {k: a[k] for k in ("count", "clicks", "frames", "tail_exceed", "tail_frames", "over_frames")}
                                     for (b, _), s in zip(BLOCKS, srcs(n)) for a in [vm.artifacts(s)]}
        print(n, mon[n]["verdict"], mon[n]["warnings"], flush=True)
    summ["monitor"] = mon
    summ["emphasis"] = {"rows": rows, "raw": {k: {b: (r.get("measure") or {}) for b, r in d.items()} for k, d in emph.items()}}
    summ["emphasis"]["instruct_stats"] = inst
    for f, k in (("oneshot_info.json", "oneshot_info"), ("cosy_instruct_error.txt", "cosy_instruct_error")):
        if (WORK / f).is_file():
            t = (WORK / f).read_text(encoding="utf-8")
            summ[k] = json.loads(t) if f.endswith(".json") else t
    summ_p.write_text(json.dumps(summ, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return summ


DRIVE_DIR = v.DRIVE_DIR


def do_upload() -> list[str]:
    DRIVE_DIR.mkdir(parents=True, exist_ok=True)
    names = [m for _, m in VARIANTS.values()] + ["summary_340.json"]
    names += [f"oneshot_{b}.wav" for b, _ in BLOCKS] + [f"{b}.cosy.wav" for b, _ in BLOCKS]
    done = []
    for n in names:
        s = WORK / n
        d = DRIVE_DIR / n
        if s.is_file() and not (d.is_file() and n.startswith("sample_340_gemini")):   # 기존 파일은 덮어쓰지 않는다
            if d.is_file() and n != "summary_340.json":
                continue
            shutil.copy2(s, d)
            done.append(n)
    if v.REPORT.is_file():
        shutil.copy2(v.REPORT, DRIVE_DIR / v.REPORT.name)
        done.append(v.REPORT.name)
    return done


def selftest() -> int:
    bad = []
    if semis(100, 100) != 0.0 or semis(None, 1) is not None:
        bad.append("semis")
    if set(KEYWORD) != {b for b, _ in BLOCKS}:
        bad.append("kw")
    rows = judge_emphasis({"gemini_dsp": {"b1": {"applied": True, "measure": {"gain_db": 1.5, "semitones": 0.1, "ratio": 1.1}}},
                           "cosy_dsp": {"b1": {"applied": False, "why": "미정렬", "measure": {}}}}, {})
    if rows[0]["verdict"] != "ok" or not rows[1]["verdict"].startswith("fail"):
        bad.append("judge")
    print("selftest", "FAIL " + ",".join(bad) if bad else "OK")
    return 2 if bad else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--upload", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    if a.all:
        do_all()
    if a.upload:
        print("uploaded", do_upload())
