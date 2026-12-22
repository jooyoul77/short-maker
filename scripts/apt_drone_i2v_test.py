"""강남(타워팰리스) 실사 1장 → 로컬 ComfyUI Wan2.2 TI2V 5B I2V 드론 푸시인 테스트 (유료 API 없음, 공개 금지)."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_gateway import registry
from ai_gateway.adapters import comfyui_video as cv
from ai_gateway.adapters.base import VideoRequest

R = Path(__file__).resolve().parents[1]
PROMPT = ("cinematic aerial drone shot slowly pushing forward toward tall luxury skyscraper apartments, "
          "smooth steady forward flight, soft white clouds drifting across the blue sky, gentle sunlight, "
          "trees swaying slightly, buildings stay rigid and perfectly straight, photorealistic")
model = registry.get("wan2_2_5b")
_orig = cv.build_workflow


def _fp8(m, req, image_name):          # 12GB VRAM: UNET fp8
    g = _orig(m, req, image_name)
    for n in g.values():
        if isinstance(n, dict) and n.get("class_type") == "UNETLoader":
            n.setdefault("inputs", {})["weight_dtype"] = "fp8_e4m3fn"
    return g


cv.build_workflow = _fp8
out = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\shorts_preview\test_apt_drone_i2v_v1.mp4")
t0 = time.time()
req = VideoRequest(model="wan2_2_5b", start_image=str(R / "work/jeonse_r4/apt_start.png"), prompt=PROMPT,
                   camera_preset="push_in", duration_sec=3.5, seed=7, width=576, height=1024, fps=24,
                   steps=20, out_path=str(out), timeout_sec=1500)
res = cv.ComfyVideoAdapter().generate(model, req)
print({"ok": res.ok, "error": res.error, "sec": round(time.time() - t0, 1), "path": res.path, "vram": res.peak_vram_mb, "extra": res.extra})
