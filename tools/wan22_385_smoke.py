"""#385 Wan2.2 TI2V 5B fp8_e4m3fn 2초 I2V 스모크 실행기."""
from __future__ import annotations
import argparse, hashlib, json, shutil, subprocess, sys, time, urllib.request, uuid
from datetime import datetime
from pathlib import Path
import cv2
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ai_gateway import registry, vram_guard
from ai_gateway.adapters import comfyui_video as cv
from ai_gateway.adapters.base import VramMonitor, Stopwatch, VideoRequest
WORK = Path(r"D:\cache\wan22_385")
START_SRC = WORK / "chibi_kitchen_splash_v3.png"
START_480 = WORK / "chibi_385_start_480x832.png"
OUT_MP4 = WORK / "wan22_385_chibi_kitchen_2s.mp4"
REPORT_JSON = WORK / "wan22_385_report.json"
REPORT_MD = WORK / "wan22_385_report.md"
QC_DIR = WORK / "qc"
DRIVE_REFS = Path(r"G:\내 드라이브\shorts-queue\refs")
DRIVE_IN = DRIVE_REFS / "chibi_kitchen_splash_v3.png"
DRIVE_OUT = Path(r"G:\내 드라이브\shorts-queue\ref_reports\wan22_385")
SRC_BYTES, SRC_MD5 = 1393008, "835ffcb4b671e7afb65c625b6b755f32"
W, H, LENGTH, FPS, STEPS, CFG, SHIFT, SEED = 480, 832, 49, 24, 20, 5.0, 8.0, 385
WEIGHT_DTYPE = "fp8_e4m3fn"
SAMPLER, SCHEDULER = "uni_pc", "simple"
DURATION_SEC = 2.0
CAMERA_PRESET = "push_in"
MODEL_ID = "wan2_2_5b"
TIMEOUT_SEC = 900
PROMPT = ("the tiny white bunny mascot on the wet stainless steel kitchen sink edge shivers and trembles, "
          "its long droopy ears quivering, teary eyes and pouting face, water splashing over the rim of the "
          "washing bowl and droplets bouncing off its head and ears, ripples spreading through the puddle "
          "around its feet, the character keeps its exact shape and colors, the camera slowly dollies in "
          "toward the bunny, photorealistic candid smartphone footage, natural window daylight")
NEGATIVE = ("deformed, text, watermark, static frozen frame, morphing, character changing shape, "
            "face distortion, extra limbs, zoom out, camera rotation, orbit")
def sanitize_ok() -> bool:
    return cv.sanitize_prompt(PROMPT) == PROMPT


def patch_weight_dtype(graph: dict) -> dict:
    patched = json.loads(json.dumps(graph))
    hits = 0
    for node in patched.values():
        if not isinstance(node, dict):
            continue
        if node.get("class_type") == "UNETLoader":
            inputs = node.setdefault("inputs", {})
            inputs["weight_dtype"] = WEIGHT_DTYPE
            hits += 1
    if hits == 0:
        raise ValueError("no UNETLoader")
    return patched


def prepare_start(src: Path, dst: Path, w: int = W, h: int = H) -> dict:
    img = cv2.imread(str(src))
    if img is None:
        raise FileNotFoundError(str(src))
    src_h, src_w = img.shape[:2]
    out = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(dst), out):
        raise RuntimeError("imwrite failed: " + str(dst))
    return {"src_size": [src_w, src_h], "dst_size": [w, h], "bytes": dst.stat().st_size}


def build_graph(model: dict, image_name: str, seed: int = SEED) -> dict:
    # 1) (ROOT/"ai_gateway"/"workflows"/"wan2_2_5b.json").is_file() 이면 raise RuntimeError("override workflow exists")
    if (ROOT / "ai_gateway" / "workflows" / "wan2_2_5b.json").is_file():
        raise RuntimeError("override workflow exists")
    # 2) req = VideoRequest(...)
    req = VideoRequest(
        model=MODEL_ID,
        start_image=str(START_480),
        prompt=PROMPT,
        camera_preset=CAMERA_PRESET,
        duration_sec=DURATION_SEC,
        seed=seed,
        width=W,
        height=H,
        fps=FPS,
        steps=STEPS,
        negative=NEGATIVE,
        out_path=str(OUT_MP4),
        timeout_sec=TIMEOUT_SEC,
    )
    # 3) graph = patch_weight_dtype(cv.build_workflow(model, req, image_name))
    graph = patch_weight_dtype(cv.build_workflow(model, req, image_name))
    # 4) assert node types
    def _find_node(class_type: str):
        for n in graph.values():
            if isinstance(n, dict) and n.get("class_type") == class_type:
                return n
        raise AssertionError(f"graph mismatch: missing {class_type}")
    # UNETLoader
    unet = _find_node("UNETLoader")
    assert unet["inputs"].get("weight_dtype") == WEIGHT_DTYPE, "graph mismatch: UNETLoader weight_dtype"
    # Wan22ImageToVideoLatent
    img2vid = _find_node("Wan22ImageToVideoLatent")
    assert img2vid["inputs"].get("width") == W, "graph mismatch: Wan22ImageToVideoLatent width"
    assert img2vid["inputs"].get("height") == H, "graph mismatch: Wan22ImageToVideoLatent height"
    assert img2vid["inputs"].get("length") == LENGTH, "graph mismatch: Wan22ImageToVideoLatent length"
    # KSampler
    ks = _find_node("KSampler")
    assert ks["inputs"].get("steps") == STEPS, "graph mismatch: KSampler steps"
    assert ks["inputs"].get("cfg") == CFG, "graph mismatch: KSampler cfg"
    assert ks["inputs"].get("sampler_name") == SAMPLER, "graph mismatch: KSampler sampler_name"
    assert ks["inputs"].get("scheduler") == SCHEDULER, "graph mismatch: KSampler scheduler"
    # ModelSamplingSD3
    ms = _find_node("ModelSamplingSD3")
    assert ms["inputs"].get("shift") == SHIFT, "graph mismatch: ModelSamplingSD3 shift"
    # CreateVideo
    cv_node = _find_node("CreateVideo")
    assert float(cv_node["inputs"].get("fps")) == FPS, "graph mismatch: CreateVideo fps"
    # 5) return graph
    return graph

def ffprobe_info(path: Path) -> dict:
    if not path.is_file():
        return {"error": "file not found"}
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-count_frames",
                "-show_entries",
                "stream=codec_name,width,height,nb_read_frames,r_frame_rate:format=duration,size",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except Exception as e:
        return {"error": str(e)}
    if result.returncode != 0:
        return {"error": result.stderr[:300]}
    try:
        j = json.loads(result.stdout)
        s = j["streams"][0]
        return {
            "codec_name": s.get("codec_name"),
            "width": s.get("width"),
            "height": s.get("height"),
            "nb_read_frames": int(s.get("nb_read_frames", 0)),
            "r_frame_rate": s.get("r_frame_rate"),
            "duration": float(j["format"]["duration"]),
            "size": int(j["format"]["size"]),
            "bytes": path.stat().st_size,
        }
    except Exception as e:
        return {"error": str(e)}

def frame_diff_mean(frames: list) -> float:
    if len(frames) <= 1:
        return 0.0
    diffs = []
    for a, b in zip(frames, frames[1:]):
        diff = np.abs(a.astype(np.int16) - b.astype(np.int16)).mean()
        diffs.append(diff)
    return float(np.mean(diffs))

def qc_frames(mp4: Path, out_dir: Path) -> dict:
    cap = cv2.VideoCapture(str(mp4))
    frames = []
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frames.append(frame)
    finally:
        cap.release()
    out_dir.mkdir(parents=True, exist_ok=True)
    n = len(frames)
    if n == 0:
        return {"frames": 0, "adjacent_diff_mean": 0.0, "first_last_diff": 0.0, "files": []}
    picks = [(0, "qc_f00.png"), (n // 2, "qc_f24.png"), (n - 1, "qc_f48.png")]
    files = []
    for idx, name in picks:
        p = out_dir / name
        cv2.imwrite(str(p), frames[idx])
        files.append(str(p))
    return {
        "frames": n,
        "adjacent_diff_mean": frame_diff_mean(frames),
        "first_last_diff": frame_diff_mean([frames[0], frames[-1]]),
        "files": files,
    }


def drive_copy(report: dict, drive_dir: Path = DRIVE_OUT, files: list | None = None) -> dict:
    if files is None:
        files = [OUT_MP4, REPORT_JSON, REPORT_MD, QC_DIR / "qc_f00.png", QC_DIR / "qc_f24.png", QC_DIR / "qc_f48.png"]
    try:
        parent = drive_dir.parent
        if not parent.exists():
            out = {"status": "skipped", "reason": "drive parent missing", "files": []}
            report["drive"] = out
            return out
        drive_dir.mkdir(exist_ok=True)
        copied, missing = [], []
        for src in files:
            p = Path(src)
            if not p.exists():
                missing.append(p.name)
                continue
            dst = drive_dir / p.name
            shutil.copy2(str(p), str(dst))
            size = p.stat().st_size
            if dst.stat().st_size != size:
                raise RuntimeError("size mismatch: " + p.name)
            copied.append({"name": p.name, "bytes": size})
        out = {"status": "copied", "files": copied, "missing": missing}
        report["drive"] = out
        return out
    except Exception as e:
        out = {"status": "skipped", "reason": str(e)[:200], "files": []}
        report["drive"] = out
        return out

def write_md(report: dict) -> Path:
    probe = report.get("video") or {}
    qc = report.get("qc") or {}
    job = report.get("job") or {}
    drive = report.get("drive") or {}
    lines = ["# Wan2.2 TI2V 5B 2초 I2V 스모크 리포트", ""]
    if drive.get("status") == "skipped":
        lines = ["드라이브 실패 - 폰 전달 불가", ""] + lines
    names = ", ".join(str(f.get("name", "")) for f in drive.get("files", []))
    lines += [
        f"- 설정: {W}x{H} / {LENGTH}f / {FPS}fps / steps {STEPS} / cfg {CFG} / {SAMPLER} / shift {SHIFT}",
        f"- weight_dtype: {report.get('weight_dtype', WEIGHT_DTYPE)}",
        f"- 소요: {job.get('elapsed_sec', 0)}초",
        f"- VRAM: peak {job.get('peak_vram_mb')}MB / baseline {job.get('baseline_vram_mb')}MB",
        f"- ffprobe: {probe.get('codec_name', '?')} {probe.get('width', '?')}x{probe.get('height', '?')} {probe.get('nb_read_frames', '?')}f {probe.get('duration', '?')}s",
        f"- QC: frames {qc.get('frames', 0)} / adjacent {float(qc.get('adjacent_diff_mean', 0.0)):.3f} / first_last {float(qc.get('first_last_diff', 0.0)):.3f}",
        f"- 드라이브: {drive.get('status', '?')} {names}",
        f"- PROMPT: {PROMPT}",
    ]
    REPORT_MD.parent.mkdir(parents=True, exist_ok=True)
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return REPORT_MD

def find_mp4(outputs: dict) -> tuple | None:
    for node in outputs.values():
        for key in ("videos", "gifs", "images"):
            for it in node.get(key, []):
                if str(it.get("filename", "")).endswith(".mp4"):
                    return it["filename"], it.get("subfolder", ""), it.get("type", "output")
    return None
def run_job(graph: dict, report: dict) -> dict:
    import urllib.parse
    adp = cv.ComfyVideoAdapter(registry.COMFY_URL)
    res = {"ok": False, "prompt_id": None, "elapsed_sec": 0.0, "peak_vram_mb": None, "baseline_vram_mb": None, "error": None}
    with VramMonitor() as vm, Stopwatch() as sw:
        try:
            graph["7"]["inputs"]["image"] = adp._upload_image(START_480)
            r = adp._http_json("/prompt", {"prompt": graph, "client_id": uuid.uuid4().hex})
            if r.get("node_errors"):
                raise RuntimeError("node_errors: " + json.dumps(r["node_errors"])[:300])
            pid = r["prompt_id"]
            res["prompt_id"] = pid
            deadline = time.time() + TIMEOUT_SEC
            entry = None
            while time.time() < deadline:
                h = adp._http_json("/history/" + pid)
                if pid in h:
                    entry = h[pid]
                    st = entry.get("status", {})
                    if st.get("status_str") == "error":
                        raise RuntimeError(str(cv._exec_error(st.get("messages", [])))[:300])
                    if entry.get("outputs"):
                        break
                time.sleep(2)
            if not entry or not entry.get("outputs"):
                raise RuntimeError("timeout")
            found = find_mp4(entry["outputs"])
            if not found:
                raise RuntimeError("no mp4 in outputs")
            fn, sub, typ = found
            q = "/view?filename=%s&subfolder=%s&type=%s" % (urllib.parse.quote(fn), urllib.parse.quote(sub), typ)
            OUT_MP4.parent.mkdir(parents=True, exist_ok=True)
            OUT_MP4.write_bytes(adp._http_bytes(q))
        except Exception as e:
            res["error"] = str(e)[:300]
    res["elapsed_sec"] = sw.sec
    res["peak_vram_mb"] = vm.peak_mb
    res["baseline_vram_mb"] = vm.baseline_mb
    res["ok"] = res["error"] is None and OUT_MP4.is_file() and OUT_MP4.stat().st_size > 0
    return res
NODES = ["UNETLoader", "ModelSamplingSD3", "CLIPLoader", "VAELoader", "CLIPTextEncode", "LoadImage", "Wan22ImageToVideoLatent", "KSampler", "VAEDecodeTiled", "CreateVideo", "SaveVideo"]
def check_env() -> dict:
    info = {"rc": 0, "notes": []}
    m = registry.get(MODEL_ID, registry.detect_installed())
    info.update(model=m, installed=m.get("installed"), resolved_files=m.get("resolved_files"), missing=m.get("missing"))
    if not m.get("installed"):
        info["rc"] = 3
    def get(path):
        with urllib.request.urlopen(registry.COMFY_URL + path, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    oi, launched = None, False
    for _ in range(37):
        try:
            oi = get("/object_info")
            break
        except Exception:
            if not launched:
                subprocess.Popen(["cmd", "/c", "start", "", "5_start_comfyui.bat"], cwd=str(ROOT))
                launched = True
            time.sleep(5)
    if oi is None:
        info["rc"] = 3
        info["notes"].append("ComfyUI off")
        return info
    info["missing_nodes"] = [n for n in NODES if n not in oi]
    ch = oi.get("UNETLoader", {}).get("input", {}).get("required", {}).get("weight_dtype", [[]])[0]
    info["vram_dtype_choices"] = ch
    if info["missing_nodes"] or WEIGHT_DTYPE not in ch:
        info["rc"] = 3
    try:
        info["gpu_name"] = get("/system_stats")["devices"][0]["name"]
    except Exception:
        info["gpu_name"] = None
    info["disk_free_gb"] = {"C": round(shutil.disk_usage("C:/").free / 1e9, 1), "D": round(shutil.disk_usage("D:/").free / 1e9, 1)}
    if info["disk_free_gb"]["D"] < 5.0:
        info["rc"] = 3
    for k in ("installed", "resolved_files", "missing", "missing_nodes", "vram_dtype_choices", "gpu_name", "disk_free_gb", "rc"):
        print(k, "=", info.get(k))
    return info
def _wj(report: dict) -> None:
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    t0 = datetime.now().isoformat(timespec="seconds")
    info = check_env()
    if a.check_only:
        return 0
    if info["rc"] == 3:
        return 3
    for _ in range(5):
        if DRIVE_IN.is_file():
            break
        time.sleep(15)
    if not DRIVE_IN.is_file() or DRIVE_IN.stat().st_size != SRC_BYTES or hashlib.md5(DRIVE_IN.read_bytes()).hexdigest() != SRC_MD5:
        print("input image missing or mismatch")
        return 3
    WORK.mkdir(parents=True, exist_ok=True)
    shutil.copy2(DRIVE_IN, START_SRC)
    prepare_start(START_SRC, START_480)
    image_name = cv.ComfyVideoAdapter(registry.COMFY_URL)._upload_image(START_480)
    try:
        graph = build_graph(info["model"], image_name)
    except RuntimeError as e:
        print(e)
        return 2
    if a.dry_run:
        (WORK / "graph_preview.json").write_text(json.dumps(graph, indent=1), encoding="utf-8")
        return 0
    vram_guard.free_gpu(comfy=False)
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT), capture_output=True, text=True).stdout.strip()
    report = {"task": "385", "started_at": t0, "head": head, "model_id": MODEL_ID, "installed": info["installed"], "resolved_files": info["resolved_files"],
              "unet_name": graph["1"]["inputs"]["unet_name"], "weight_dtype": graph["1"]["inputs"]["weight_dtype"], "clip_name": graph["3"]["inputs"]["clip_name"], "vae_name": graph["4"]["inputs"]["vae_name"],
              "settings": {"width": W, "height": H, "length": LENGTH, "fps": FPS, "steps": STEPS, "cfg": CFG, "sampler": SAMPLER, "scheduler": SCHEDULER, "shift": SHIFT, "seed": SEED, "camera_preset": CAMERA_PRESET, "duration_sec": DURATION_SEC},
              "prompt_sent": graph["5"]["inputs"]["text"], "negative_sent": graph["6"]["inputs"]["text"], "vram_dtype_choices": info["vram_dtype_choices"], "gpu_name": info["gpu_name"], "disk_free_gb": info["disk_free_gb"]}
    report["job"] = run_job(graph, report)
    report["finished_at"] = datetime.now().isoformat(timespec="seconds")
    if not report["job"]["ok"]:
        report["rc"] = 4
        _wj(report)
        return 4
    report["video"] = ffprobe_info(OUT_MP4)
    report["qc"] = qc_frames(OUT_MP4, QC_DIR)
    report["rc"] = 5 if "error" in report["video"] else 0
    _wj(report)
    write_md(report)
    report["drive"] = drive_copy(report)
    _wj(report)
    return report["rc"]


if __name__ == "__main__":
    raise SystemExit(main())