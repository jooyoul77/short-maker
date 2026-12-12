"""#256 A(위꺼풀만 80%)/B(100%) 시안을 한 명령으로 순차 렌더(드라이빙→MuseTalk→12초 조립) + 결과 JSON.
python -m studio.anchor_tuner.variants_upper
bbox_shift 0 → -2 → +2. 한 시안이라도 실패하면 둘 다 같은 shift 로 다시 뽑는다. variants._run_one 재사용(WD 만 교체)."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time

from . import eyelid_curve as EC, mouth_musetalk as MM, schema, variants

ROOT = schema.ROOT
WD = ROOT / "work" / "anchor_studio_256"; OUT = ROOT / "rendered" / "anchor_studio_256"
NAMES = {"A": "anchor_studio_256_A_upper80_12s.mp4", "B": "anchor_studio_256_B_upper100_12s.mp4"}
CFG = "anchor_tuning_stage4_v1.json"
LOCKED = ["anchor_studio_stage1_v1.json", "anchor_tuning_stage2_v1.json", "anchor_tuning_stage3_v1.json", "anchor_tuning_config.json"]


def lock_hashes():
    out = {}
    for n in LOCKED:
        p = schema.CONFIG_DIR / n
        if not p.exists():
            out[n] = None; continue
        rel = f"studio/anchor_tuner/configs/{n}"
        same = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", rel], cwd=ROOT).returncode == 0
        out[n] = {"sha256_16": hashlib.sha256(p.read_bytes()).hexdigest()[:16], "git_diff_vs_HEAD_empty": same}
    return out


def run_all(only=("A", "B")):
    cfg0 = schema.load_config(schema.CONFIG_DIR / CFG)
    audio = ROOT / schema.AUDIO; variants.WD = WD; WD.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    wav = WD / "audio_11s.wav"; subprocess.run(MM.make_wav(audio, wav), check=True)
    cfgs = {v: variants.apply_variant(cfg0, v) for v in only}
    for v in only:   # 코드가 바뀌었을 수 있으니 드라이빙은 항상 새로 만든다
        for n in ("driving_11s.mp4", "driving_info.json"):
            (WD / v / n).unlink(missing_ok=True)
    results, hist, t0 = {}, [], time.time()
    for bb in (0, -2, 2):
        results = {v: variants._run_one(cfgs[v], v, bb, audio, wav) for v in only}
        hist.append({"bbox_shift": bb, "ok": {v: bool(r.get("out_path")) for v, r in results.items()}})
        if all(r.get("out_path") for r in results.values()):
            break
    for v, r in results.items():
        out = OUT / NAMES[v]
        if r.get("out_path"):
            r["final"] = MM.assemble(r["out_path"], audio, out, cfgs[v]["mouth"]["hold_s"])
        else:
            nol = out.with_name(out.stem + "_nolipsync.mp4"); MM.assemble(r["driving"], audio, nol, cfgs[v]["mouth"]["hold_s"]); r["fallback"] = str(nol)
            from pathlib import Path
            lg = Path(r.get("log_path", "")); r["error_tail"] = lg.read_text(encoding="utf-8", errors="replace")[-300:] if lg.is_file() else r.get("error", "")
    blinks = cfg0["timeline"].get("blinks") or []
    frames = {v: EC.eye_frame_ids(blinks[0]["t"], cfgs[v]["mouth"]["blink_depth"]) for v in only} if blinks else None
    allr = {"results": results, "bbox_history": hist, "eye_frames": frames, "total_s": round(time.time() - t0, 1), "config": CFG, "locks": lock_hashes()}
    (WD / "variants_result.json").write_text(json.dumps(allr, ensure_ascii=False, indent=1), encoding="utf-8")
    return allr


if __name__ == "__main__":
    r = run_all()
    print(json.dumps({v: {k: x.get(k) for k in ("bbox_shift", "elapsed_s", "peak_vram_mib", "returncode", "final", "fallback", "error_tail")} for v, x in r["results"].items()}, ensure_ascii=False, indent=1))
    print(json.dumps(r["locks"], ensure_ascii=False))
    sys.exit(0 if all(x.get("final") for x in r["results"].values()) else 1)
