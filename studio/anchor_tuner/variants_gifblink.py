"""#258 GIF 자연 깜빡임 베이스(driving_258) + MuseTalk 1.5 입 싱크만 → 12초 1편.
python -m studio.anchor_tuner.variants_gifblink
드라이빙은 저장소 자산 그대로 쓴다(재생성·eyelid_curve·cfg['mouth'] 호출 없음)."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import mouth_musetalk as MM, schema

ROOT = schema.ROOT
DRV = ROOT / "assets/anchor/blink_gif_258/driving_258_1080x1920.mp4"
DRV_SHA16 = "0e3bbbe1e517f80f"
WD = ROOT / "work/anchor_studio_258"
OUT = ROOT / "rendered/anchor_studio_258"
OUT_MP4 = OUT / "anchor_studio_258_12s.mp4"
BBOX_ORDER = (0, -2, 2)


def sha16(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def preflight() -> dict:
    """MuseTalk 없이: 뜬 프레임(20)·닫힘 피크(46·138·230)의 눈 밴드 dark_ratio 확인. 다르면 자산이 바뀐 것."""
    from . import stage6_gates as G
    vals = {n: round(G.dark_ratio(G.extract_frame(DRV, n)), 4) for n in (20, 46, 138, 230)}
    ok = vals[20] >= 0.12 and all(vals[n] <= 0.10 for n in (46, 138, 230))
    if not ok:
        raise RuntimeError(f"preflight 실패(자산이 바뀜?): {vals}")
    return vals


def _tail(p, n=300):
    try:
        return Path(p).read_text(encoding="utf-8", errors="replace")[-n:]
    except Exception as e:  # noqa: BLE001
        return f"(로그 없음: {e})"


def main() -> int:
    (WD / "logs").mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    if not DRV.exists():
        raise RuntimeError(f"드라이빙 없음: {DRV}")
    got = sha16(DRV)
    if got != DRV_SHA16:
        raise RuntimeError(f"드라이빙 sha256_16 불일치 {got} != {DRV_SHA16}")
    pre = preflight()
    print("preflight", pre, flush=True)
    audio = ROOT / schema.AUDIO
    wav = WD / "audio_11s.wav"
    subprocess.run(MM.make_wav(audio, wav), check=True)
    hist, res, last_log = [], {}, None
    for bb in BBOX_ORDER:
        last_log = WD / "logs" / f"infer_bbox{bb}.log"
        try:
            res = MM.run(DRV, wav, WD, bb, None, last_log)
        except Exception as e:  # noqa: BLE001
            res = {"returncode": -1, "out_path": None, "elapsed_s": None, "peak_vram_mib": None, "error": repr(e)}
        hist.append({"bbox_shift": bb, "returncode": res.get("returncode"), "ok": bool(res.get("out_path")), "elapsed_s": res.get("elapsed_s")})
        print("bbox", bb, hist[-1], flush=True)
        if res.get("out_path"):
            break
    out = {"asset_sha16": got, "preflight_dark_ratio": pre, "frames": 276, "bbox_history": hist,
           "elapsed_s": res.get("elapsed_s"), "peak_vram_mib": res.get("peak_vram_mib"),
           "returncode": res.get("returncode"), "audio": schema.AUDIO}
    if res.get("out_path"):
        out["final"] = MM.assemble(res["out_path"], audio, OUT_MP4, 0.95)
        out["musetalk_out"] = res["out_path"]
        (WD / "result.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print("OK", out["final"])
        return 0
    nolip = OUT / "anchor_studio_258_12s_nolipsync.mp4"
    out["fallback"] = MM.assemble(DRV, audio, nolip, 0.95)
    out["error_tail"] = _tail(last_log)
    out["final"] = None
    (WD / "result.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("MuseTalk 3회 실패 → nolipsync 만 생성", file=sys.stderr)
    return 1


if __name__ == "__main__":
    t = time.time()
    rc = main()
    print(f"done rc={rc} {time.time() - t:.0f}s")
    sys.exit(rc)
