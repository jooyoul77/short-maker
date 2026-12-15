"""#341d 강조판 mp3 꼬리 클릭 수리 — 후처리만(재합성 0회). voice_compare_340 의 trim_tail_burst/defuse_block 을 그대로 호출."""
from __future__ import annotations
import json, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tools"))
import voice_compare_340 as v
import voice_compare_341b as b41

WORK = v.WORK
BLOCKS = v.BLOCKS
SETS = {
    "gemini_oneshot_emph": {"src": ["b1.gemini.emph.wav", "b2.gemini.emph.wav"], "orig": "sample_341_gemini_oneshot_emph.mp3",
                            "out": "sample_341_gemini_oneshot_emph_fixed.mp3"},
    "cosy_emph": {"src": ["b1.cosy.emph.wav", "b2.cosy.emph.wav"], "orig": "sample_340_cosyvoice2_emph.mp3",
                  "out": "sample_340_cosyvoice2_emph_fixed.mp3"},
}


def stats(mp3):
    import numpy as np
    from studio.tools import voice_monitor as vm
    from studio.pipeline.align import transcribe
    from studio.tools import voice_metrics
    from studio.tools.voice_metrics import jamo_cer, missing_values
    import re
    x = vm.load(mp3)
    seam = vm.find_seam(x)
    a = vm.artifacts(None, seam=seam, x=x)
    n = int(0.1 * 48000)
    segs, _ = transcribe(str(mp3), "small", log=lambda *a_, **k: None)
    heard = " ".join(t for t, _s, _e in segs).strip()
    nums = [float(q) for q in re.findall(r"\d+(?:\.\d+)?", voice_metrics.canon(heard))]
    full = " ".join(t for _, t in BLOCKS)
    return {"tail100_max_step": round(float(np.max(np.abs(np.diff(x[-n:])))), 3), "head100_max_step": round(float(np.max(np.abs(np.diff(x[:n])))), 3),
            "last_sample": round(float(x[-1]), 3), "seam_max_step": a["seam_max_step"], "seconds": v._dur(mp3), "lufs": v._lufs(mp3),
            "cer": round(jamo_cer(voice_metrics.canon(full), voice_metrics.canon(heard)), 4), "missing_numbers": missing_values(v.WANT_NUMBERS, nums)}


def main():
    out = {}
    gap = WORK / "gap.wav"
    for key, cfg in SETS.items():
        orig = WORK / cfg["orig"]; dst = WORK / cfg["out"]
        before = stats(orig)
        r = {"before": before}
        if before["tail100_max_step"] <= 0.05 and before["seam_max_step"] <= 0.05:
            shutil.copy2(orig, dst)
            r["status"] = "skipped: already clean"
            r["after"] = dict(before)
        else:
            parts, faded, cuts = [], [], []
            for i, n in enumerate(cfg["src"]):
                y, f, c = v.defuse_block(v._read48(WORK / n)); faded.append(f); cuts.append(c)
                p = WORK / f"{key}.fixed.b{i + 1}.48k.wav"; v._write48(p, y); parts.append(p)
            lst = WORK / f"concat_{key}_fixed.txt"
            lst.write_text("".join(f"file '{p.as_posix()}'\nfile '{gap.as_posix()}'\n" for p in parts[:-1]) + f"file '{parts[-1].as_posix()}'\n", encoding="utf-8")
            joined = WORK / f"joined_{key}_fixed.wav"
            rr = v.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
            assert not rr.returncode, rr.stderr[-300:]
            m = v._measure(joined)
            rr = v.run(["ffmpeg", "-y", "-v", "error", "-i", str(joined), "-af", v.loudnorm_filter(m), "-ar", "48000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k", str(dst)])
            assert not rr.returncode, rr.stderr[-300:]
            r.update(status="fixed", faded=faded, tail_cut_s=cuts, after=stats(dst))
            # 강조 수치 유지: 수리 전 블록 vs 수리 후 블록의 핵심어 RMS(상대)·F0·길이
            kw = {}
            for i, (b, text) in enumerate(BLOCKS):
                a_ = b41.kw_stats(WORK / cfg["src"][i], b, text); z = b41.kw_stats(parts[i], b, text)
                if a_ and z:
                    kw[b] = {"rel_rms_db": [a_["rel_rms_db"], z["rel_rms_db"]], "d_rms_db": round(z["rel_rms_db"] - a_["rel_rms_db"], 2),
                             "semitones": b41.semis(a_["f0"], z["f0"]), "span": [a_["span"], z["span"]],
                             "dur_ratio": round((z["span"][1] - z["span"][0]) / (a_["span"][1] - a_["span"][0]), 3)}
            r["emph_keep"] = kw
        r["duration_change"] = round(r["after"]["seconds"] - before["seconds"], 2)
        out[key] = r
        print(key, json.dumps(r, ensure_ascii=False), flush=True)
    sp = WORK / "summary_340.json"
    sm = json.loads(sp.read_text(encoding="utf-8"))
    sm["emph_fix_341d"] = out
    sp.write_text(json.dumps(sm, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
