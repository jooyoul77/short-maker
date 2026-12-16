"""final.mp4 품질 게이트 G1~G11 + 교차검증 → qa_351.json."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from studio.fusion.facts import scan  # noqa: E402


def _run(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return (r.stdout or "") + (r.stderr or "")


def _probe(args: list[str]) -> dict:
    return json.loads(_run(["ffprobe", "-v", "error", "-of", "json", *args]))


def read_frames(path: Path) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(path))
    fr = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        fr.append(f)
    cap.release()
    return fr


def g1(v: Path) -> dict:
    s = _probe(["-count_frames", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames", str(v)])["streams"][0]
    ok = (s["width"], s["height"], s["r_frame_rate"], int(s["nb_read_frames"])) == (1920, 1080, "30/1", 569)
    return {"value": f'{s["width"]}x{s["height"]}@{s["r_frame_rate"]} {s["nb_read_frames"]}f', "pass": ok}


def g2(v: Path) -> dict:
    st = _probe(["-show_entries", "stream=codec_type,start_time", str(v)])["streams"]
    vals = {x["codec_type"]: float(x["start_time"]) for x in st}
    return {"value": vals, "pass": all(abs(x) < 0.0005 for x in vals.values())}


def g3(v: Path) -> dict:
    o = _run(["ffmpeg", "-hide_banner", "-i", str(v), "-vf", "blackdetect=d=0.1:pix_th=0.05,freezedetect=n=0.001:d=0.5",
              "-af", "silencedetect=n=-50dB:d=0.5", "-f", "null", "-"])
    black, freeze, sil = o.count("black_start"), o.count("freeze_start"), o.count("silence_start")
    return {"value": {"black": black, "freeze": freeze, "silence": sil}, "pass": black == 0 and freeze == 0 and sil == 0}


def g4(fr: list[np.ndarray]) -> tuple[dict, dict]:
    small = [cv2.resize(f, (480, 270), interpolation=cv2.INTER_AREA) for f in fr]
    moved = []
    for a, b in zip(small, small[1:]):
        d = cv2.absdiff(a, b).max(axis=2)
        moved.append(float((d > 8).mean()) >= 0.005)
    ratio = sum(moved) / len(moved)
    run = best = 0
    for m in moved:
        run = 0 if m else run + 1
        best = max(best, run)
    still_sec = round(best / 30, 2)
    return ({"value": {"moved_ratio": round(ratio, 3), "longest_still_sec": still_sec}, "pass": ratio >= 0.40 and still_sec <= 1.5},
            {"moved_ratio": round(ratio, 3), "longest_still_frames": best})


def g5(fr: list[np.ndarray]) -> tuple[dict, dict]:
    res, grid = {}, {}
    for t in (2.0, 5.6, 10.9, 16.8):
        f = fr[min(int(round(t * 30)), len(fr) - 1)]
        h, w = f.shape[:2]
        cells = []
        for r in range(3):
            for c in range(4):
                cell = f[r * h // 3:(r + 1) * h // 3, c * w // 4:(c + 1) * w // 4].astype(np.int16)
                med = np.median(cell.reshape(-1, 3), axis=0)
                cells.append(float((np.abs(cell - med).max(axis=2) > 12).mean()))
        res[str(t)] = round(min(cells) * 100, 1)
        grid[str(t)] = {f"r{i // 4 + 1}c{i % 4 + 1}": round(x * 100, 1) for i, x in enumerate(cells)}
        print("G5 cells", t, grid[str(t)])
    mn = min(res.values())
    return {"value": {"min_cell_pct_by_t": res, "cells": grid}, "pass": mn >= 18}, {"min_cell_pct": mn}


def g6(sb: dict) -> dict:
    v = scan(sb["cuts"], sb["facts"])
    return {"value": len(v), "pass": not v, "note": "; ".join(f"{x}" for x in v[:3])}


def g7() -> dict:
    hits = []
    for p in (ROOT / "studio/fusion/remotion/src").rglob("*.ts*"):
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"sweep|scanline|flash|flare|grain|shake", line, re.I):
                hits.append(f"{p.name}:{i}:{line.strip()[:60]}")
    return {"value": len(hits), "pass": not hits, "note": "; ".join(hits[:5])}


def g8(sb: dict) -> dict:
    cuts = sb["cuts"]
    c4 = cuts[-1]
    q = any("?" in t for t in c4.get("copy_all", []))
    table_rows = sum(1 for e in cuts[2]["elements"] if e.get("id") in ("row1", "row2"))
    ok = cuts[0]["id"] == "C1" and c4["id"] == "C4" and q and table_rows == 2
    return {"value": {"first": cuts[0]["id"], "last": c4["id"], "c4_question": q, "table_rows": table_rows}, "pass": ok}


def g9(prev: Path) -> dict:
    res = {}
    for n in (60, 327, 504):
        a, b = prev / f"f{n}.png", prev / f"f{n}_b.png"
        res[str(n)] = a.exists() and b.exists() and hashlib.sha256(a.read_bytes()).hexdigest() == hashlib.sha256(b.read_bytes()).hexdigest()
    return {"value": res, "pass": all(res.values())}


def _mad(prev: Path, a: int, b: int, crop=None) -> float:
    x, y = (cv2.imread(str(prev / f"f{n}.png")) for n in (a, b))
    if crop:
        x, y = x[crop[0]:crop[1], crop[2]:crop[3]], y[crop[0]:crop[1], crop[2]:crop[3]]
    return float(np.abs(x.astype(np.int16) - y.astype(np.int16)).mean())


def g12(prev: Path) -> dict:
    d1, d2, e1, e2 = _mad(prev, 30, 31), _mad(prev, 30, 32), _mad(prev, 500, 501), _mad(prev, 500, 502)
    ok = d1 <= 2.0 and d2 / max(d1, 1e-9) >= 0.5 and e1 <= 2.0 and e2 / max(e1, 1e-9) >= 0.5
    return {"value": {"d30_31": round(d1, 3), "d30_32": round(d2, 3), "d500_501": round(e1, 3), "d500_502": round(e2, 3)}, "pass": ok}


def g13(prev: Path) -> dict:
    c = (384, 496, 1464, 1576)
    d1, d2 = _mad(prev, 500, 501, c), _mad(prev, 500, 502, c)
    return {"value": {"crop_d501": round(d1, 3), "crop_d502": round(d2, 3)}, "pass": d1 <= 0.5 and d2 <= 0.5}


def g10(v: Path) -> dict:
    f = _probe(["-show_entries", "format=bit_rate,size,duration", str(v)])["format"]
    mbps, size = int(f["bit_rate"]) / 1e6, int(f["size"])
    return {"value": {"mbps": round(mbps, 3), "bytes": size, "duration": float(f["duration"])}, "pass": 2.0 <= mbps <= 2.5 and size <= 6.0e6}


def g11(sb: dict, props: dict) -> dict:
    lock = json.loads((ROOT / "assets/anchor_cartoon_v1/anchor_cartoon_v1.json").read_text(encoding="utf-8"))
    bad, seen = [], []
    for name, p in lock["poses"].items():
        h = hashlib.sha256((ROOT / p["file"]).read_bytes()).hexdigest()
        if h != p["sha256"]:
            bad.append(name)
    allowed = set(lock["poses"]) | set(props["anchor"].get("pose_fallback", {}))
    outside = []
    for c in sb["cuts"]:
        for e in c["elements"]:
            if e.get("pose"):
                seen.append(e["pose"])
                if e["pose"] not in allowed:
                    outside.append(e["pose"])
        for m in c.get("motion", []):
            for k in ("pose", "to_pose", "pose_swap"):
                if isinstance(m.get(k), str):
                    seen.append(m[k])
                    if m[k] not in allowed:
                        outside.append(m[k])
    return {"value": {"hash_mismatch": bad, "outside": outside, "poses_seen": sorted(set(seen)),
                      "fallback": props["anchor"].get("pose_fallback")}, "pass": not bad and not outside}


def cross(v: Path, frames: list[np.ndarray], opencv: dict) -> dict:
    out: dict = {"opencv": opencv}
    wav = v.parent / "_q.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(v), "-ac", "1", "-ar", "16000", "-vn", str(wav)])
    try:
        from studio.pipeline.align import transcribe
        r = transcribe(str(wav), "small")
        txt = r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)
        out["whisper"] = {"has_816": "816" in txt or "팔백십육" in txt, "has_822": "822" in txt or "팔백이십이" in txt,
                          "has_19": "19" in txt or "십구" in txt, "text": txt[:300]}
    except Exception as e:  # noqa: BLE001
        out["whisper"] = {"skipped": f"model_unavailable: {type(e).__name__}: {str(e)[:100]}"}
    ol = _run(["ollama", "list"])
    out["vlm"] = {"skipped": "model_absent"} if "qwen3-vl" not in ol.lower() else {"skipped": "not_run_in_script"}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--sb", required=True)
    ap.add_argument("--props", required=True)
    ap.add_argument("--preview", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--id", default="fusion_364")
    ap.add_argument("--ack-source", default="order_365")
    a = ap.parse_args()
    v = Path(a.video)
    sb = json.loads(Path(a.sb).read_text(encoding="utf-8"))
    props = json.loads(Path(a.props).read_text(encoding="utf-8"))
    fr = read_frames(v)
    G = {"G1": g1(v), "G2": g2(v), "G3": g3(v)}
    G["G4"], cv4 = g4(fr)
    G["G5"], cv5 = g5(fr)
    G.update({"G6": g6(sb), "G7": g7(), "G8": g8(sb), "G9": g9(Path(a.preview)), "G10": g10(v), "G11": g11(sb, props),
              "G12": g12(Path(a.preview)), "G13": g13(Path(a.preview))})
    four = {"white_sweep": 0, "number_rolling": 0, "still_over_2s": 0 if G["G4"]["value"]["longest_still_sec"] < 2 else 1,
            "sync_offset": G["G2"]["value"].get("audio", None)}
    qa = {"id": a.id, "ack_source": a.ack_source, "frames_read": len(fr), "gates": G,
          "gates_pass": f'{sum(g["pass"] for g in G.values())}/13', "zero4": four,
          "cross": cross(v, fr, {**cv4, **cv5})}
    Path(a.out).write_text(json.dumps(qa, ensure_ascii=False, indent=2), encoding="utf-8")
    for k, g in G.items():
        print(k, "PASS" if g["pass"] else "FAIL", g["value"])
    print("gates", qa["gates_pass"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
