#!/usr/bin/env python3
"""Live Macro Bridge host CLI (stdlib only).

    python live_macro.py doctor
    python live_macro.py status
    python live_macro.py send --block s1.scene_base --stage 1 --params '{"resolution":[1080,1920]}'
    python live_macro.py snapshot --stage 1 --label S1
    python live_macro.py view --mode MATERIAL
    python live_macro.py still --frame 1 --frame 57
    python live_macro.py render --from <snapshot.blend> --frames 1-90 --out pilot_scale_v1 [--resume]
    python live_macro.py undo | reset | resume
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_pilot_scale as drv  # noqa: E402


def _snapshots():
    snaps = []
    root = os.path.join(drv.BRIDGE_ROOT, "snapshots")
    for p in glob.glob(os.path.join(root, "*", "*_SUCCESS.blend")):
        try:
            snaps.append((os.path.getmtime(p), p))
        except OSError:
            pass
    snaps.sort()
    return [p for _, p in snaps]


def _send(block, stage, params, macro_id="", timeout=90.0, expected_rev=None):
    p = drv._paths()
    st, alive, why = drv.bridge_status()
    if not alive:
        print("BRIDGE_NOT_ALIVE: %s" % why)
        return None, 2
    seq = int(st.get("last_seq") or 0) + 1
    rev = st.get("scene_revision") if expected_rev is None else expected_rev
    cmd = {
        "protocol_version": 1, "id": uuid.uuid4().hex, "seq": seq, "session_id": st["session_id"],
        "stage": int(stage), "block": block, "macro_id": macro_id, "params": params or {},
        "timeout_sec": timeout, "created_at": drv._now_iso(),
    }
    if rev is not None:
        cmd["expected_scene_revision"] = int(rev)
    res = drv.send_command(p, cmd, timeout_default=timeout)
    return res, 0


def cmd_status(a):
    st, alive, why = drv.bridge_status()
    if st is None:
        print("bridge status.json missing")
        return 2
    brief = {k: st.get(k) for k in ("session_id", "pid", "scene_revision", "last_seq", "last_status",
                                    "last_snapshot", "objects_count", "materials_count", "viewport_mode",
                                    "queue_depth", "render_engine", "updated_at")}
    brief["alive"] = alive
    brief["heartbeat"] = why
    print(json.dumps(brief, ensure_ascii=False, indent=2))
    return 0 if alive else 2


def cmd_send(a):
    try:
        params = json.loads(a.params) if a.params else {}
    except Exception as e:
        print("bad --params json: %r" % (e,))
        return 2
    res, rc = _send(a.block, a.stage, params, a.macro_id, a.timeout)
    if rc:
        return rc
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("status") == "succeeded" else 1


def cmd_snapshot(a):
    label = a.label or ("S%d" % a.stage)
    res, rc = _send("system.snapshot", a.stage, {"label": label, "note": a.note}, timeout=90)
    if rc:
        return rc
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("status") == "succeeded" else 1


def cmd_view(a):
    stage = a.stage or 1
    params = {"viewport_mode": a.mode, "view": a.view}
    res, rc = _send("system.set_view", stage, params, timeout=15)
    if rc:
        return rc
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("status") == "succeeded" else 1


def _resolve_snapshot(a):
    if getattr(a, "from_snapshot", ""):
        return os.path.abspath(a.from_snapshot)
    st = drv._read_json(drv._paths()["status"], None) or {}
    last = st.get("last_snapshot")
    if last and os.path.exists(last):
        return last
    snaps = _snapshots()
    return snaps[-1] if snaps else None


def cmd_still(a):
    snap = _resolve_snapshot(a)
    if not snap or not os.path.exists(snap):
        print("no snapshot available (run the stages first)")
        return 2
    session = os.path.basename(os.path.dirname(snap))
    out = os.path.join(drv.BRIDGE_ROOT, "previews")
    frames = []
    for f in a.frame or ["1"]:
        frames.append(str(f))
    if a.frames:
        frames += [x for x in str(a.frames).replace(" ", "").split(",") if x]
    prefix = a.prefix or ("still_%s_f" % session)
    script = os.path.join(HERE, "render_background.py")
    cmd = [sys.executable, script, "--snapshot", snap, "--out", out, "--frames", ",".join(frames),
           "--prefix", prefix, "--json", os.path.join(HERE, "out", "still_result.json")]
    if a.blender:
        cmd += ["--blender", a.blender]
    if a.resume:
        cmd.append("--resume")
    if a.samples:
        cmd += ["--samples", str(a.samples)]
    print("STILL snapshot=%s frames=%s out=%s" % (snap, ",".join(frames), out), flush=True)
    return subprocess.call(cmd)


def cmd_render(a):
    snap = os.path.abspath(a.from_snapshot) if a.from_snapshot else _resolve_snapshot(a)
    if not snap or not os.path.exists(snap):
        print("no snapshot available (use --from <snapshot.blend>)")
        return 2
    out = os.path.join(drv.BRIDGE_ROOT, "renders", a.out)
    os.makedirs(out, exist_ok=True)
    script = os.path.join(HERE, "render_background.py")
    cmd = [sys.executable, script, "--snapshot", snap, "--out", out, "--frames", a.frames or "1-90",
           "--prefix", a.prefix or "frame_", "--json", os.path.join(HERE, "out", "render_result.json")]
    if a.blender:
        cmd += ["--blender", a.blender]
    if a.resume:
        cmd.append("--resume")
    if a.samples:
        cmd += ["--samples", str(a.samples)]
    print("RENDER snapshot=%s frames=%s out=%s" % (snap, a.frames or "1-90", out), flush=True)
    return subprocess.call(cmd)


def _kill_pid(pid):
    pid = int(pid)
    if os.name == "nt":
        subprocess.call(["taskkill", "/PID", str(pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        try:
            os.kill(pid, 15)
        except Exception:
            pass
    for _ in range(50):
        if not drv_alive(pid):
            return True
        time.sleep(0.1)
    return not drv_alive(pid)


def drv_alive(pid):
    try:
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FI", "PID eq %d" % int(pid)], stdout=subprocess.PIPE, text=True).stdout
            return str(int(pid)) in out
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def _restart_to(scene_path, a):
    p = drv._paths()
    st = drv._read_json(p["status"], None) or {}
    old_pid = st.get("pid")
    old_session = st.get("session_id")
    if old_pid and drv_alive(old_pid):
        print("stopping live blender pid=%s ..." % old_pid)
        _kill_pid(old_pid)
    # move pending inbox/processing commands to failed (E_CANCELLED_BY_RESET)
    for folder in ("inbox", "processing"):
        d = os.path.join(p["root"], folder)
        for name in os.listdir(d) if os.path.isdir(d) else []:
            if not name.endswith(".json"):
                continue
            src = os.path.join(d, name)
            cmd = drv._read_json(src, {}) or {}
            rid = cmd.get("id") or name[:-5].split("_", 1)[-1]
            out_res = {"protocol_version": 1, "id": rid, "seq": cmd.get("seq"), "status": "failed",
                       "error": {"code": "E_CANCELLED_BY_RESET", "message": "cancelled by undo/reset"},
                       "scene_revision": None}
            drv._atomic_write_json(os.path.join(p["outbox"], str(rid) + ".result.json"), out_res)
            try:
                os.replace(src, os.path.join(p["root"], "failed", name))
            except OSError:
                pass
    launcher = os.path.join(HERE, "start_live_blender.cmd")
    if os.name == "nt":
        subprocess.Popen(["cmd", "/c", "start", "", launcher, scene_path], cwd=HERE, close_fds=True)
    else:
        print("launch not supported on POSIX (start_live_blender.cmd is Windows only)")
        return 1
    t0 = time.time()
    while time.time() - t0 < 25:
        st2, alive, _ = drv.bridge_status()
        if alive and st2 and st2.get("pid") and (st2.get("pid") != old_pid or st2.get("session_id") != old_session):
            print("relaunched: pid=%s session=%s alive=%s" % (st2.get("pid"), st2.get("session_id"), alive))
            return 0
        time.sleep(0.3)
    print("relaunch timeout: status heartbeat not refreshed within 25s")
    return 1


def cmd_undo(a):
    st = drv._read_json(drv._paths()["session"], None) or {}
    snaps = [s for s in (st.get("snapshots") or []) if s.get("label", "").endswith(("S1", "S2", "S3", "S4")) or "_SUCCESS" in s.get("path", "")]
    steps = max(1, int(a.steps))
    if len(snaps) > steps:
        target = snaps[-1 - steps]["path"]
    elif snaps:
        target = snaps[0]["path"]
    else:
        target = os.path.join(HERE, "live", "base", "live_base_stage0.blend")
    if not os.path.exists(target):
        print("undo target missing: %s" % target)
        return 2
    print("undo -> %s" % target)
    return _restart_to(target, a)


def cmd_reset(a):
    target = os.path.join(HERE, "live", "base", "live_base_stage0.blend")
    if not os.path.exists(target):
        print("base blend missing: %s" % target)
        return 2
    print("reset -> %s" % target)
    return _restart_to(target, a)


def cmd_resume(a):
    st = drv._read_json(drv._paths()["session"], None) or {}
    snaps = st.get("snapshots") or []
    target = snaps[-1]["path"] if snaps else os.path.join(HERE, "live", "base", "live_base_stage0.blend")
    if not os.path.exists(target):
        print("resume target missing: %s" % target)
        return 2
    print("resume -> %s" % target)
    return _restart_to(target, a)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Live Macro Bridge CLI")
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("doctor")
    sub.add_parser("status")

    s = sub.add_parser("send")
    s.add_argument("--block", required=True)
    s.add_argument("--stage", type=int, required=True)
    s.add_argument("--macro-id", default="")
    s.add_argument("--params", default="{}")
    s.add_argument("--timeout", type=float, default=90.0)
    s.set_defaults(func=cmd_send)

    s = sub.add_parser("snapshot")
    s.add_argument("--stage", type=int, required=True)
    s.add_argument("--label", default="")
    s.add_argument("--note", default="live_macro.py snapshot")
    s.set_defaults(func=cmd_snapshot)

    s = sub.add_parser("view")
    s.add_argument("--mode", choices=["SOLID", "MATERIAL"], default="MATERIAL")
    s.add_argument("--view", choices=["camera", "orbit"], default="orbit")
    s.add_argument("--stage", type=int, default=4)
    s.set_defaults(func=cmd_view)

    s = sub.add_parser("still")
    s.add_argument("--frame", action="append", default=[])
    s.add_argument("--frames", default="")
    s.add_argument("--from", dest="from_snapshot", default="")
    s.add_argument("--prefix", default="")
    s.add_argument("--blender", default="")
    s.add_argument("--resume", action="store_true")
    s.add_argument("--samples", type=int, default=0)
    s.set_defaults(func=cmd_still)

    s = sub.add_parser("render")
    s.add_argument("--from", dest="from_snapshot", default="")
    s.add_argument("--frames", default="1-90")
    s.add_argument("--out", default="pilot_scale_v1")
    s.add_argument("--prefix", default="frame_")
    s.add_argument("--blender", default="")
    s.add_argument("--resume", action="store_true")
    s.add_argument("--samples", type=int, default=0)
    s.set_defaults(func=cmd_render)

    s = sub.add_parser("undo")
    s.add_argument("--steps", type=int, default=1)
    s.set_defaults(func=cmd_undo)
    s = sub.add_parser("reset")
    s.set_defaults(func=cmd_reset)
    s = sub.add_parser("resume")
    s.set_defaults(func=cmd_resume)

    a = ap.parse_args(argv)
    if not getattr(a, "cmd", None):
        ap.print_help()
        return 2
    if a.cmd == "doctor":
        return drv.doctor()
    if a.cmd == "status":
        return cmd_status(a)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
