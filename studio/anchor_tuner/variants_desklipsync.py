"""#259 데스크 정지 + MuseTalk 1.5 입 싱크만(깜빡임·시선·고개 0). python -m studio.anchor_tuner.variants_desklipsync"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys

import numpy as np

from . import mouth_musetalk as MM, render, schema, stage7_gates as G
from . import motion as M

ROOT = schema.ROOT
CFG = ROOT / "studio/anchor_tuner/configs/anchor_tuning_stage7_v1.json"
WD = ROOT / "work/anchor_studio_259"
OUT = ROOT / "rendered/anchor_studio_259"
DRV = WD / "driving_259_1080x1920.mp4"
FINAL = OUT / "anchor_studio_259_12s.mp4"
FACE_SHA16 = "f7585b74e3cc7d67"
BBOX_ORDER = (0, -2, 2)


def sha16(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:16]


def check_cfg(cfg):
    assert cfg["motion"]["nod_strength"] == 0.0 and cfg["motion"]["tilt_strength"] == 0.0
    assert cfg["motion"]["pupil_motion"] is False and cfg["mouth"]["blink_curve"] is False
    assert cfg["timeline"]["blinks"] == [] and cfg["timeline"]["gaze_windows"] == []
    assert "blink_depth" not in cfg["mouth"]


def motion_state_max(cfg) -> dict:
    ev = M.shift_events(cfg["timeline"]["auto"], cfg["timeline"]["manual_offsets"])
    mx = {}
    for i in range(int(round(MM.CLIP * MM.FPS))):
        for k, v in MM.motion_state(cfg, ev, i / MM.FPS).items():
            if isinstance(v, (int, float)):
                mx[k] = max(mx.get(k, 0.0), abs(float(v)))
    return mx


def main() -> int:
    if sha16((ROOT / schema.BASE_SOURCE).read_bytes()) != FACE_SHA16:
        raise RuntimeError("얼굴 PNG sha 불일치 — 중단")
    cfg = schema.load_config(CFG); check_cfg(cfg)
    (WD / "logs").mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    info = MM.build_driving(cfg, DRV, ROOT / schema.AUDIO)   # eyelid_curve 직접 호출 없음
    cfg_state = render.ensure_timeline(cfg)
    ms = motion_state_max(cfg_state)
    fr = {n: G.extract_frame(DRV, n) for n in (0, 100, 275)}
    md = [int(np.abs(fr[a].astype(np.int16) - fr[b].astype(np.int16)).max()) for a, b in ((0, 100), (0, 275), (100, 275))]
    res = {"config": json.loads(CFG.read_text(encoding="utf-8")), "face_sha16": FACE_SHA16, "audio": schema.AUDIO, "driving": str(DRV),
           "static_maxdiff": md, "blink_starts": info["blink_starts"], "blink_a_max": max(info["blink_a"]), "motion_state_max": ms,
           "bbox_history": [], "elapsed_s": 0.0, "peak_vram_mib": None, "returncode": None, "final": None, "musetalk_out": None}
    ok = max(md) == 0 and res["blink_a_max"] == 0.0 and info["blink_starts"] == [] and all(v == 0.0 for k, v in ms.items() if k in ("dx", "dy", "rot", "iris"))
    (WD / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if not ok:
        print("정지 확인 실패 — MuseTalk 미실행", md, res["blink_a_max"], ms); return 3
    wav = WD / "audio_11s.wav"
    r = subprocess.run(MM.make_wav(ROOT / schema.AUDIO, wav), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-300:])
    for bb in BBOX_ORDER:
        o = MM.run(DRV, wav, WD, bb, None, WD / "logs" / f"infer_bbox{bb}.log")
        res["bbox_history"].append({k: o[k] for k in ("bbox_shift", "returncode", "out_path", "elapsed_s", "peak_vram_mib")})
        res["elapsed_s"] = round(res["elapsed_s"] + o["elapsed_s"], 1)
        res["peak_vram_mib"] = max(res["peak_vram_mib"] or 0, o["peak_vram_mib"] or 0) or None
        res["returncode"] = o["returncode"]
        if o["out_path"]:
            res["musetalk_out"] = o["out_path"]; break
    if res["musetalk_out"]:
        res["final"] = MM.assemble(res["musetalk_out"], ROOT / schema.AUDIO, FINAL, cfg["mouth"]["hold_s"])
    else:
        tail = open(WD / "logs" / f"infer_bbox{BBOX_ORDER[-1]}.log", encoding="utf-8", errors="replace").read()[-300:]
        res["fallback"] = MM.assemble(DRV, ROOT / schema.AUDIO, OUT / "anchor_studio_259_12s_nolipsync.mp4", cfg["mouth"]["hold_s"]); res["error_tail"] = tail
    (WD / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if res["final"]:
        keys = ("config", "driving", "static_maxdiff", "blink_starts", "blink_a_max", "motion_state_max", "bbox_history", "elapsed_s", "peak_vram_mib")
        (OUT / "config_259.json").write_text(json.dumps({k: res[k] for k in keys}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("static_maxdiff", "bbox_history", "elapsed_s", "peak_vram_mib", "final")}, ensure_ascii=False))
    return 0 if res["final"] else 1


if __name__ == "__main__":
    sys.exit(main())
