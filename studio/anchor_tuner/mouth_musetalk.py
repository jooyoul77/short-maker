"""MuseTalk 1.5 입 모듈 어댑터(#253). work/anchor_lipsync 의 기존 설치를 그대로 호출한다(재설치·다운로드 없음).
python -m studio.anchor_tuner.mouth_musetalk --config <json> --audio <mp3> --out rendered/anchor_studio_stage1_12s.mp4 [--dry-run|--check]"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

from . import schema

ROOT = schema.ROOT
LIP = ROOT / "work" / "anchor_lipsync"
FPS, TOTAL, CLIP = 25, 12.0, 11.05
WORK = ROOT / "work" / "anchor_studio_253"


def discover(root: Path | None = None) -> dict:
    lip = Path(root) if root else LIP
    want = {"install_root": lip / "MuseTalk", "script": lip / "MuseTalk" / "scripts" / "inference.py",
            "inference_config": lip / "MuseTalk" / "configs" / "inference" / "test.yaml",
            "python": lip / "venv" / "Scripts" / "python.exe", "pip": lip / "venv" / "Scripts" / "pip.exe",
            "unet": lip / "MuseTalk" / "models" / "musetalkV15" / "unet.pth",
            "unet_config": lip / "MuseTalk" / "models" / "musetalkV15" / "musetalk.json"}
    ff = shutil.which("ffmpeg")
    miss = [f"{k}: {v}" for k, v in want.items() if not v.exists()]
    if not ff:
        miss.append("ffmpeg: PATH 에 없음")
    if miss:
        raise FileNotFoundError("MuseTalk 설치를 못 찾음 — 찾아본 후보: " + " | ".join(miss))
    out = {k: str(v) for k, v in want.items()}
    out["ffmpeg"] = ff; out["ffmpeg_dir"] = str(Path(ff).parent)
    return out


def check_ready(root: Path | None = None) -> dict:
    d = discover(root)
    r = subprocess.run([d["pip"], "list"], capture_output=True, text=True)
    names = [ln.split()[0].lower() for ln in r.stdout.splitlines()[2:] if ln.strip()]
    bad = [n for n in names if "insightface" in n]
    if bad:
        raise RuntimeError(f"비상업 부품 insightface 설치됨: {bad}")
    return {"ok": True, "insightface_in_venv": 0, "packages": len(names), **d}


def motion_state(cfg, events, t):
    """고개·시선(눈꺼풀은 eyelid_curve 가 따로 맡으므로 blink 는 끈다)."""
    from . import motion as M
    m = dict(cfg["motion"]); m["blink_interval_s"] = None; m["pupil_motion"] = False
    return M.state(min(t, CLIP), m, events)


def blink_start(cfg, audio=None):
    from . import eyelid_curve as EC, voice_timeline
    mc = cfg.get("mouth") or schema.MOUTH_DEFAULT
    if not mc.get("blink_curve", True):
        return None
    if mc.get("blink_at_s") is not None:
        return float(mc["blink_at_s"])
    try:
        an = voice_timeline.analyze(audio or cfg["timeline"]["audio"])
        return EC.pick_blink_start([tuple(x) for x in an["silences"]])
    except Exception:
        return EC.pick_blink_start([])      # 5.0초


def blink_starts(cfg, audio=None):
    """timeline.blinks 가 있으면 그 t 목록, 없으면 pick_blink_starts(쉼 기반 2~3개). mouth.blink_curve=false 면 []."""
    from . import eyelid_curve as EC, voice_timeline
    mc = cfg.get("mouth") or schema.MOUTH_DEFAULT
    if not mc.get("blink_curve", True):
        return []
    if cfg["timeline"].get("blinks"):
        return [float(b["t"]) for b in cfg["timeline"]["blinks"]]
    try:
        an = voice_timeline.analyze(audio or cfg["timeline"]["audio"])
        return EC.pick_blink_starts([tuple(x) for x in an["silences"]])
    except Exception:
        return EC.pick_blink_starts([])


def blink_frames(avals, starts):
    """깜빡임별 프레임: open=시작-1, half=a 가 처음 0.5 이상, closed=구간 내 argmax."""
    out = []
    for t0 in starts:
        i0 = int(round(t0 * FPS)); seg = avals[i0:i0 + 18]
        k = i0 + int(np.argmax(seg)); half = next((i for i in range(i0, k + 1) if avals[i] >= 0.5), k)
        out.append({"start_s": t0, "open": max(i0 - 1, 0), "half": half, "closed": k})
    return out


def build_driving(cfg, out_mp4, audio=None, log=print) -> dict:
    """face.apply_face + 다중 곡선 눈꺼풀 + (#254) 시선=얼굴 마스크 워프·홍채 이동 → 11.05초 무음 1080x1920 25fps crf16.
    timeline.gaze_windows 가 없으면 #253 경로(전체 프레임 워프)를 그대로 쓴다."""
    import cv2
    from . import eyelid_curve as EC, face as F, landmarks as L, motion as M, render
    out_mp4 = Path(out_mp4); out_mp4.parent.mkdir(parents=True, exist_ok=True)
    render.ensure_timeline(cfg)
    img, P2, _ = F.apply_face(cfg["face"])
    ev = M.shift_events(cfg["timeline"]["auto"], cfg["timeline"]["manual_offsets"])
    center = (float(P2[168][0]), float(P2[168][1]))
    starts = blink_starts(cfg, audio)
    FF = {"upper": EC.frame_for_upper, "upper257": EC.frame_for_upper257}.get((cfg.get("mouth") or {}).get("eyelid_mode"), EC.frame_for)   # #256·#257
    windows = cfg["timeline"].get("gaze_windows")
    stage2 = bool(windows)
    if stage2:
        eyes = [M.Eye(img, P2, L.EYE_L), M.Eye(img, P2, L.EYE_R)]
        mask = M.head_mask(P2); outside = ~(mask > 0)
    n = int(round(CLIP * FPS))
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L.W}x{L.H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an", str(out_mp4)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cache, avals, out_diff, poses = {}, [], 0, []
    for i in range(n):
        t = i / FPS
        depth = (cfg.get("mouth") or {}).get("blink_depth")   # #255: 있으면 비대칭 곡선 blink_a3, 없으면 #254 곡선
        a = round(EC.multi_a3(t, starts, depth=float(depth)) if depth is not None else EC.multi_a(t, starts), 4); avals.append(a)
        if stage2:
            ps = M.pose2(t, cfg["motion"], ev, windows); io = round(ps["iris"], 1)
            if depth is not None and a > 0:
                io = 0.0     # #255: 깜빡임 동안 눈동자 고정
            poses.append([round(ps[k], 3) for k in ("dx", "dy", "rot", "iris")])
            if (a, io) not in cache:
                f = img.copy()
                if abs(io) >= 0.05:
                    for e in eyes:
                        M.iris_shift(e, f, img, io)
                cache[(a, io)] = FF(f, P2, a)
            fr = cache[(a, io)]
            fr = M.warp_head(fr, fr, center, ps["rot"], ps["dx"], ps["dy"], mask)
            out_diff = max(out_diff, int(np.abs(fr.astype(np.int16) - img.astype(np.int16)).max(axis=2)[outside].max()))
        else:
            if a not in cache:
                cache[a] = FF(img, P2, a)
            fr = cache[a]
            s = motion_state(cfg, ev, t)
            if abs(s["dx"]) + abs(s["dy"]) + abs(s["rot"]) > 1e-4:
                Mx = cv2.getRotationMatrix2D(center, s["rot"], 1.0); Mx[0, 2] += s["dx"]; Mx[1, 2] += s["dy"]
                fr = cv2.warpAffine(fr, Mx, (L.W, L.H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        p.stdin.write(np.ascontiguousarray(fr).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("드라이빙 영상 ffmpeg 실패")
    bf = blink_frames(avals, starts)
    info = {"driving": str(out_mp4), "frames": n, "blink_start_s": starts[0] if starts else None, "blink_starts": starts, "blink_a": avals,
            "blink_frames": bf, "eye_frames": {k: bf[0][k] for k in ("open", "half", "closed")} if bf else {"open": 0, "half": 0, "closed": 0},
            "outside_mask_max_diff": out_diff if stage2 else None, "poses_dx_dy_rot_iris": poses if stage2 else None,
            "gesture": "unsupported(손 에셋 없음)"}
    log(f"드라이빙 완료 {out_mp4.name} 프레임 {n} 깜빡임 {starts} 마스크 밖 최대차 {info['outside_mask_max_diff']}")
    return info


def make_wav(audio_mp3, out_wav, clip=CLIP):
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", "0", "-t", str(clip), "-i", str(audio_mp3),
           "-af", f"afade=out:st={clip - 0.2}:d=0.2", "-ar", "16000", "-ac", "1", str(out_wav)]
    return cmd


def musetalk_cmd(d, result_dir, bbox_shift=0, extra=None):
    c = [d["python"], "-m", "scripts.inference", "--inference_config", d["inference_config"], "--result_dir", str(result_dir),
         "--unet_model_path", d["unet"], "--unet_config", d["unet_config"], "--version", "v15",
         "--bbox_shift", str(bbox_shift), "--ffmpeg_path", d["ffmpeg_dir"]]
    return c + list(extra or [])


def _vram_poll(stop, peak):
    while not stop.is_set():
        try:
            v = int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.split()[0])
            peak[0] = max(peak[0], v)
        except Exception:
            pass
        stop.wait(1.0)


def run(driving, audio_wav, out_dir, bbox_shift=0, extra=None, log_path=None, timeout=1800) -> dict:
    d = discover()
    out_dir = Path(out_dir).resolve(); out_dir.mkdir(parents=True, exist_ok=True)
    yml = out_dir / "task.yaml"
    yml.write_text(f'task_0:\n video_path: "{Path(driving).resolve().as_posix()}"\n audio_path: "{Path(audio_wav).resolve().as_posix()}"\n bbox_shift: {bbox_shift}\n', encoding="utf-8")
    d = dict(d); d["inference_config"] = str(yml)
    cmd = musetalk_cmd(d, out_dir / "musetalk", bbox_shift, extra)
    log_path = Path(log_path or out_dir / f"infer_bbox{bbox_shift}.log")
    stop, peak = threading.Event(), [0]
    th = threading.Thread(target=_vram_poll, args=(stop, peak), daemon=True); th.start()
    t0 = time.time()
    env = {**__import__("os").environ, "PYTHONUTF8": "1"}
    with open(log_path, "w", encoding="utf-8") as lf:
        r = subprocess.run(cmd, cwd=d["install_root"], stdout=lf, stderr=subprocess.STDOUT, timeout=timeout, env=env)
    stop.set(); th.join(2)
    res = sorted((out_dir / "musetalk").rglob("*.mp4"), key=lambda p: p.stat().st_mtime)
    res = [p for p in res if "temp" not in p.name.lower() and p.parent.name == "v15"]
    return {"engine": "MuseTalk", "version": "1.5", "bbox_shift": bbox_shift, "install_root": d["install_root"],
            "elapsed_s": round(time.time() - t0, 1), "peak_vram_mib": peak[0] or None, "returncode": r.returncode,
            "out_path": str(res[-1]) if res and r.returncode == 0 else None, "log_path": str(log_path), "cmd": cmd}


def assemble_cmd(video_in, audio_mp3, out_mp4, hold_s=0.95, clip=CLIP, total=TOTAL):
    """1080x1920 25fps crf18 +faststart aac192k, 12.00초. 마지막 프레임 hold_s 유지 + 끝 0.25초 페이드."""
    fc = (f"[0:v]scale=1080:1920:flags=lanczos,fps={FPS},tpad=stop_mode=clone:stop_duration={hold_s + 1.0},trim=duration={total},"
          f"setpts=PTS-STARTPTS,fade=t=out:st={total - 0.25}:d=0.25,format=yuv420p[v];"
          f"[1:a]atrim=0:{clip},afade=out:st={clip - 0.2}:d=0.2,apad=whole_dur={total}[a]")
    return ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_in), "-ss", "0", "-t", str(clip), "-i", str(audio_mp3),
            "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", str(total), str(out_mp4)]


def assemble(musetalk_out, audio_mp3, out_mp4, hold_s=0.95):
    Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(assemble_cmd(musetalk_out, audio_mp3, out_mp4, hold_s), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-300:])
    return str(out_mp4)


def _fmt(c):
    return " ".join(f'"{x}"' if " " in str(x) else str(x) for x in c)


def main(argv=None):
    ap = argparse.ArgumentParser(description="MuseTalk 1.5 입 모듈(#253)")
    ap.add_argument("--config"); ap.add_argument("--audio", default=schema.AUDIO)
    ap.add_argument("--out", default="rendered/anchor_studio_stage1_12s.mp4")
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--check", action="store_true")
    ap.add_argument("--bbox-shift", type=int, default=None); ap.add_argument("--extra", nargs="*", default=[])
    ap.add_argument("--workdir", default=str(WORK)); ap.add_argument("--variant", choices=["A", "B", "C"], default=None)
    a = ap.parse_args(argv)
    if a.check:
        print(json.dumps(check_ready(), ensure_ascii=False, indent=1)); return 0
    cfg = schema.load_config(a.config) if a.config else schema.default_config()
    if a.variant:
        from . import variants
        cfg = variants.apply_variant(cfg, a.variant)
    mc = cfg.get("mouth") or schema.MOUTH_DEFAULT
    bs = mc["bbox_shift"] if a.bbox_shift is None else a.bbox_shift
    wd = Path(a.workdir); audio = Path(a.audio) if Path(a.audio).is_absolute() else ROOT / a.audio
    drv, wav, out = wd / "driving_11s.mp4", wd / "audio_11s.wav", Path(a.out)
    if a.dry_run:
        d = discover()
        for c in (make_wav(audio, wav), musetalk_cmd(d, wd / "musetalk", bs, a.extra), assemble_cmd(wd / "musetalk" / "v15" / "result.mp4", audio, out, mc["hold_s"])):
            print(_fmt(c))
        return 0
    wd.mkdir(parents=True, exist_ok=True)
    info = build_driving(cfg, drv, audio)
    subprocess.run(make_wav(audio, wav), check=True)
    res = None
    for k, bb in enumerate([bs, -2, 2][:3]):
        try:
            res = run(drv, wav, wd, bb, a.extra, wd / "logs" / f"infer_bbox{bb}.log")
        except Exception as e:
            res = {"returncode": -1, "out_path": None, "error": str(e)[:300]}
        if res.get("out_path") or a.bbox_shift is not None or k >= 2:
            break
    if res and res.get("out_path"):
        res["out_path"] = assemble(res["out_path"], audio, out, mc["hold_s"])
    else:
        nolip = out.with_name(out.stem + "_nolipsync.mp4")
        assemble(drv, audio, nolip, mc["hold_s"]); res["fallback"] = str(nolip)
        log = Path(res.get("log_path", "")); res["error_tail"] = (log.read_text(encoding="utf-8", errors="replace")[-300:] if log.is_file() else res.get("error", ""))
    res["eye_frames"] = info["eye_frames"]; res["blink_start_s"] = info["blink_start_s"]; res.pop("cmd", None)
    for k in ("blink_starts", "blink_frames", "outside_mask_max_diff", "driving", "poses_dx_dy_rot_iris"):
        res[k] = info[k]
    if cfg["timeline"].get("gaze_windows"):
        tl = cfg["timeline"]
        (out.parent / "timeline_stage2.json").write_text(json.dumps({"blinks": tl.get("blinks"), "gaze_windows": tl["gaze_windows"], "auto": tl["auto"],
                                                                      "warnings": tl.get("stage2_warnings", [])}, ensure_ascii=False, indent=1), encoding="utf-8")
    (wd / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res.get("out_path") else 1


if __name__ == "__main__":
    sys.exit(main())
