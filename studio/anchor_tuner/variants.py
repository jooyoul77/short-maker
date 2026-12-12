"""#255 A/B/C 시안을 한 명령으로 순차 렌더(드라이빙→MuseTalk→12초 조립) + 결과 JSON.
python -m studio.anchor_tuner.variants [--config <json>] [--only A,B,C]
bbox_shift 는 0 → -2 → +2 순. 하나라도 실패하면 세 시안 모두 같은 shift 로 다시 뽑는다(비교 조건 유지)."""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import mouth_musetalk as MM, schema

ROOT = schema.ROOT
WD = ROOT / "work" / "anchor_studio_255"
OUT = ROOT / "rendered" / "anchor_studio_255"
NAMES = {"A": "anchor_studio_255_A_noblink_12s.mp4", "B": "anchor_studio_255_B_pause_blink_12s.mp4", "C": "anchor_studio_255_C_blink_gaze_12s.mp4"}
CFG = "anchor_tuning_stage3_v1.json"


def apply_variant(cfg, v):
    """시안별 깜빡임 on/off·깊이·시선 on/off. 머리 기준선(nod/tilt=0)은 세 시안 공통."""
    cfg = copy.deepcopy(cfg)
    spec = (cfg.get("mouth") or {}).get("variants", {}).get(v)
    if spec is None:
        from .voice_timeline import VARIANTS
        spec = VARIANTS[v]
    cfg["motion"]["nod_strength"] = 0.0; cfg["motion"]["tilt_strength"] = 0.0
    mc = cfg["mouth"]; mc["blink_curve"] = bool(spec["blink"]); mc["blink_depth"] = float(spec["depth"]) if spec["blink"] else None
    if not spec["blink"]:
        cfg["timeline"]["blinks"] = []
    if not spec["gaze"]:
        cfg["timeline"]["gaze_windows"] = []
    return cfg


def _run_one(cfg, v, bb, audio, wav):
    wd = WD / v; (wd / "logs").mkdir(parents=True, exist_ok=True)
    shutil.rmtree(wd / "musetalk", ignore_errors=True)
    drv = wd / "driving_11s.mp4"
    if not drv.exists():
        info = MM.build_driving(cfg, drv, audio); (wd / "driving_info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    info = json.loads((wd / "driving_info.json").read_text(encoding="utf-8"))
    try:
        res = MM.run(drv, wav, wd, bb, None, wd / "logs" / f"infer_bbox{bb}.log")
    except Exception as e:
        res = {"returncode": -1, "out_path": None, "error": str(e)[:300]}
    res.pop("cmd", None); res["bbox_shift"] = bb
    for k in ("blink_starts", "blink_frames", "outside_mask_max_diff", "driving", "poses_dx_dy_rot_iris", "blink_a"):
        res[k] = info.get(k)
    return res


def run_all(config=CFG, only=("A", "B", "C")):
    cfg0 = schema.load_config(schema.CONFIG_DIR / config)
    audio = ROOT / schema.AUDIO; WD.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    wav = WD / "audio_11s.wav"; subprocess.run(MM.make_wav(audio, wav), check=True)
    cfgs = {v: apply_variant(cfg0, v) for v in only}
    results, hist, t0 = {}, [], time.time()
    for bb in (0, -2, 2):
        results = {v: _run_one(cfgs[v], v, bb, audio, wav) for v in only}
        hist.append({"bbox_shift": bb, "ok": {v: bool(r.get("out_path")) for v, r in results.items()}})
        if all(r.get("out_path") for r in results.values()):
            break
    for v, r in results.items():
        out = OUT / NAMES[v]
        if r.get("out_path"):
            r["final"] = MM.assemble(r["out_path"], audio, out, cfgs[v]["mouth"]["hold_s"])
        else:
            nol = out.with_name(out.stem + "_nolipsync.mp4"); MM.assemble(r["driving"], audio, nol, cfgs[v]["mouth"]["hold_s"]); r["fallback"] = str(nol)
            lg = Path(r.get("log_path", "")); r["error_tail"] = lg.read_text(encoding="utf-8", errors="replace")[-300:] if lg.is_file() else r.get("error", "")
    blinks = cfg0["timeline"].get("blinks") or []
    from . import eyelid_curve as EC
    frames = EC.eye_frame_ids(blinks[0]["t"], 0.8) if blinks else None
    allr = {"results": results, "bbox_history": hist, "eye_frames": frames, "total_s": round(time.time() - t0, 1), "config": config}
    (WD / "variants_result.json").write_text(json.dumps(allr, ensure_ascii=False, indent=1), encoding="utf-8")
    return allr


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--config", default=CFG); ap.add_argument("--only", default="A,B,C")
    a = ap.parse_args()
    r = run_all(a.config, tuple(a.only.split(",")))
    print(json.dumps({v: {k: x.get(k) for k in ("bbox_shift", "elapsed_s", "peak_vram_mib", "returncode", "final", "fallback", "error_tail")} for v, x in r["results"].items()}, ensure_ascii=False, indent=1))
    sys.exit(0 if all(x.get("final") for x in r["results"].values()) else 1)
