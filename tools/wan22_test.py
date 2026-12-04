"""Phase 46→47: Wan 2.2 TI2V 5B 실제 I2V 시험 (작업 지시서 #39·#40).

  기본(Phase 47 HQ): 704x1216(OOM 시 576x1024)·2.5초(61프레임)·28스텝 → wan22_hq_test.mp4
  Phase 46 재현: --name wan22_test --width 480 --height 832 --duration 3.5 --steps 20 --camera static

  studio\\.venv\\Scripts\\python.exe tools\\wan22_test.py              # 기본: cozy_scene z_image_turbo 이미지
  studio\\.venv\\Scripts\\python.exe tools\\wan22_test.py --check-only # 노드·모델 점검만 (GPU 안 씀)

- 라우터(video_motion)로 실행하되 켄번즈 폴백은 끄고 Wan 결과만 본다(실패 원인을 그대로 기록하려고).
- 시작 전 ComfyUI /object_info 로 필요한 노드가 다 있는지 먼저 본다 → 빠진 노드는 report.missing_nodes.
- Phase 47 가드: 깜빡임 단어(twinkling 등) 제거 + 네거티브(flicker·camera shake·warping…) + 고정 삼각대 카메라.
- 결과: output/ai_gateway/<name>.mp4 + <name>_report.json → 드라이브 shorts-queue/rendered/ 로 복사.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_gateway import registry, router  # noqa: E402
from ai_gateway.adapters import comfyui_video as cv  # noqa: E402
from ai_gateway.adapters.base import gpu_used_mb  # noqa: E402

DRIVE_OUT = Path(r"G:\내 드라이브\shorts-queue\rendered")
LOCAL_OUT = ROOT / "output" / "ai_gateway"
NEEDED_NODES = ["UNETLoader", "ModelSamplingSD3", "CLIPLoader", "VAELoader", "CLIPTextEncode", "LoadImage",
                "Wan22ImageToVideoLatent", "KSampler", "VAEDecodeTiled", "CreateVideo", "SaveVideo"]
SCENES = {
    "cozy_scene": "steam slowly rising from the ceramic mug, gentle raindrops sliding down the window glass, "
                  "warm static lamp light, locked-off tripod camera, calm cinematic mood",
    "product_studio": "soft morning sunlight slowly shifting across the table, soft steady highlight on the glass bottle, "
                      "subtle dust particles floating in the sunbeam, calm cinematic product shot",
}


def comfy_nodes(base: str) -> tuple[set[str] | None, str | None]:
    try:
        with urllib.request.urlopen(base.rstrip("/") + "/object_info", timeout=30) as r:
            return set(json.loads(r.read())), None
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {e}"


def video_info(path: Path) -> dict:
    import subprocess
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                        "-show_entries", "stream=width,height,nb_read_frames,r_frame_rate:format=duration",
                        "-of", "json", str(path)], capture_output=True, text=True)
    if p.returncode:
        return {"error": p.stderr[-300:]}
    j = json.loads(p.stdout)
    s = (j.get("streams") or [{}])[0]
    return {"width": s.get("width"), "height": s.get("height"), "frames": int(s.get("nb_read_frames") or 0),
            "fps": s.get("r_frame_rate"), "duration_sec": round(float((j.get("format") or {}).get("duration") or 0), 3)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", default="cozy_scene", choices=list(SCENES))
    ap.add_argument("--name", default="wan22_hq_test")
    ap.add_argument("--width", type=int, default=cv.HQ_DEFAULTS["width"])
    ap.add_argument("--height", type=int, default=cv.HQ_DEFAULTS["height"])
    ap.add_argument("--duration", type=float, default=cv.HQ_DEFAULTS["duration_sec"])
    ap.add_argument("--steps", type=int, default=cv.HQ_DEFAULTS["steps"])
    ap.add_argument("--seed", type=int, default=46)
    ap.add_argument("--camera", default="locked_off")
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args(argv)

    start = ROOT / "output" / "bench" / "img" / f"{a.scene}__z_image_turbo.png"
    LOCAL_OUT.mkdir(parents=True, exist_ok=True)
    out_mp4, out_json = LOCAL_OUT / f"{a.name}.mp4", LOCAL_OUT / f"{a.name}_report.json"
    report = {"phase": 47, "task": "작업 지시서 #40 — Wan 2.2 5B 고화질·깜빡임/일그러짐 억제 재시험",
              "started_at": time.strftime("%Y-%m-%d %H:%M:%S"), "gpu": "RTX 4070 SUPER 12GB",
              "input_image": str(start.relative_to(ROOT)), "input_model": "z_image_turbo",
              "settings": {"width": a.width, "height": a.height, "duration_sec": a.duration, "fps": 24,
                           "frames": cv.frames_for(a.duration, 24), "steps": a.steps, "seed": a.seed,
                           "camera_preset": a.camera, "vae_decode": {"node": "VAEDecodeTiled", **cv.TILED_DECODE},
                           "sampler": "uni_pc/simple, cfg 5, shift 8"},
              "prompt": cv.camera_prompt(SCENES[a.scene], a.camera), "negative": cv.guard_negative(""),
              "resolution_ladder": [f"{w}x{h}" for w, h in cv.RESOLUTION_LADDER]}
    ok = False
    try:
        models = registry.detect_installed()
        wan = registry.get("wan2_2_5b", models)
        report["model"] = {"id": wan["id"], "installed": wan.get("installed"), "license": wan.get("license"),
                           "commercial_ok": wan.get("commercial_ok"), "files": wan.get("resolved_files"),
                           "missing": wan.get("missing")}
        report["route"] = router.resolve("video_motion", models)["order"]
        nodes, err = comfy_nodes(registry.COMFY_URL)
        if nodes is None:
            raise RuntimeError(f"ComfyUI 연결 실패({registry.COMFY_URL}): {err}")
        report["missing_nodes"] = [n for n in NEEDED_NODES if n not in nodes]
        if report["missing_nodes"]:
            raise RuntimeError("ComfyUI 노드 누락: " + ", ".join(report["missing_nodes"]) + " → ComfyUI 업데이트 필요")
        if not wan.get("installed"):
            raise RuntimeError("Wan 2.2 5B 모델 파일 미설치: " + ", ".join(wan.get("missing") or []))
        if not start.is_file():
            raise RuntimeError(f"입력 이미지 없음: {start}")
        if a.check_only:
            report["status"] = "check_only_ok"
            ok = True
        else:
            report["vram_baseline_mb"] = gpu_used_mb()
            payload = {"model": "wan2_2_5b", "start_image": str(start), "prompt": SCENES[a.scene],
                       "camera_preset": a.camera, "duration_sec": a.duration, "seed": a.seed, "steps": a.steps,
                       "width": a.width, "height": a.height, "out_path": str(out_mp4), "timeout_sec": 1800}
            cfg = router.load_config()
            cfg["routes"]["video_motion"].pop("fallback", None)      # 시험이므로 켄번즈 폴백 끔
            t0 = time.time()
            res = router.route_and_run("video_motion", payload, models=models, config=cfg)
            report["wall_sec"] = round(time.time() - t0, 1)
            r = res.get("result") or {}
            report["elapsed_sec"] = r.get("elapsed_sec")
            report["peak_vram_mb"] = r.get("peak_vram_mb")
            report["peak_vram_note"] = "nvidia-smi GPU 전체 사용량 최대값(다른 프로그램 포함, 시작 전 baseline 참고)"
            report["tries"] = (r.get("extra") or {}).get("tries")
            report["oom_fallback"] = (r.get("extra") or {}).get("oom_fallback")
            report["final_size"] = (r.get("extra") or {}).get("size")
            if not res.get("ok"):
                raise RuntimeError(r.get("error") or res.get("error") or "알 수 없는 실패")
            report["output"] = video_info(out_mp4)
            report["status"] = "ok"
            ok = True
    except Exception as e:  # noqa: BLE001
        report["status"] = "error"
        report["error"] = f"{type(e).__name__}: {e}" if not isinstance(e, RuntimeError) else str(e)
    report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if not a.no_upload and not a.check_only:
        try:
            DRIVE_OUT.mkdir(parents=True, exist_ok=True)
            if out_mp4.is_file() and ok:
                shutil.copy2(out_mp4, DRIVE_OUT / out_mp4.name)
            shutil.copy2(out_json, DRIVE_OUT / out_json.name)
            report["uploaded_to"] = str(DRIVE_OUT)
        except Exception as e:  # noqa: BLE001
            report["upload_error"] = str(e)
        out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        if (DRIVE_OUT / out_json.name).exists():
            shutil.copy2(out_json, DRIVE_OUT / out_json.name)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
