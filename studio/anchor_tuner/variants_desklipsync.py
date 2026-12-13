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


def motion_state_max(cfg) -> float:
    """276프레임 전수 |dx|+|dy|+|rot|+|iris| 최대값(정확한 0 이어야 함)"""
    ev = M.shift_events(cfg["timeline"]["auto"], cfg["timeline"]["manual_offsets"])
    mx = 0.0
    for i in range(276):
        st = MM.motion_state(cfg, ev, i / MM.FPS)
        mx = max(mx, abs(st["dx"]) + abs(st["dy"]) + abs(st["rot"]) + abs(st["iris"]))
    return float(mx)


def static_check(info, ms) -> dict:
    """두 층: ⑴ 코드 수준 정확한 0 ⑵ 디코드 수준 인코딩 노이즈 범위"""
    fr = {n: G.extract_frame(DRV, n) for n in (0, 50, 100, 150, 200, 250, 275)}
    def df(a, b):
        d = np.abs(fr[a].astype(np.int16) - fr[b].astype(np.int16)); return round(float(d.mean()), 4), int(d.max())
    d100, d275 = df(0, 100), df(0, 275)
    dk = {n: round(G.dark_ratio(fr[n]), 4) for n in (0, 50, 100, 150, 200, 250)}
    sc = {"code_ok": bool(info["blink_starts"] == [] and max(info["blink_a"]) == 0.0 and ms == 0.0), "motion_state_max": ms,
          "mean_f0_f100": d100[0], "max_f0_f100": d100[1], "mean_f0_f275": d275[0], "max_f0_f275": d275[1],
          "mean_f100_f275": df(100, 275)[0], "max_f100_f275": df(100, 275)[1], "mean_f0_f150": df(0, 150)[0], "max_f0_f150": df(0, 150)[1],
          "eye_dark": dk, "eye_dark_range": round(max(dk.values()) - min(dk.values()), 4)}
    sc["decode_ok"] = bool(d100[0] <= 0.15 and d275[0] <= 1.5 and d100[1] <= 12 and d275[1] <= 20 and sc["eye_dark_range"] <= 0.005)
    return sc


def main() -> int:
    if sha16((ROOT / schema.BASE_SOURCE).read_bytes()) != FACE_SHA16:
        raise RuntimeError("얼굴 PNG sha 불일치 — 중단")
    cfg = schema.load_config(CFG); check_cfg(cfg)
    (WD / "logs").mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    info = MM.build_driving(cfg, DRV, ROOT / schema.AUDIO)   # eyelid_curve 직접 호출 없음
    cfg_state = render.ensure_timeline(cfg)
    ms = motion_state_max(cfg_state)
    sc = static_check(info, ms)
    res = {"config": json.loads(CFG.read_text(encoding="utf-8")), "face_sha16": FACE_SHA16, "audio": schema.AUDIO, "driving": str(DRV),
           "static_check": sc, "blink_starts": info["blink_starts"], "blink_a_max": max(info["blink_a"]), "motion_state_max": ms,
           "bbox_history": [], "elapsed_s": 0.0, "peak_vram_mib": None, "returncode": None, "final": None, "musetalk_out": None}
    ok = sc["code_ok"] and sc["decode_ok"]
    (WD / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if not ok:
        print("정지 확인 실패 — MuseTalk 미실행", json.dumps(sc, ensure_ascii=False)); return 3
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
        keys = ("config", "driving", "static_check", "blink_starts", "blink_a_max", "motion_state_max", "bbox_history", "elapsed_s", "peak_vram_mib")
        (OUT / "config_259.json").write_text(json.dumps({k: res[k] for k in keys}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("static_check", "bbox_history", "elapsed_s", "peak_vram_mib", "final")}, ensure_ascii=False))
    return 0 if res["final"] else 1


if __name__ == "__main__":
    sys.exit(main())
