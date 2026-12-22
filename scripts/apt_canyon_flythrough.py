"""한국 고층 아파트 협곡 저공 플라이스루 공용 B-roll 1컷 (로컬 ComfyUI: z_image_turbo 스틸 → Wan2.2 5B I2V, 유료 API 없음)."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_gateway import registry
from ai_gateway.adapters import comfyui_video as cv
from ai_gateway.adapters import comfyui_image as ci
from ai_gateway.adapters.base import VideoRequest, ImageRequest

R = Path(__file__).resolve().parents[1]
STILL = R / "work/apt_canyon/start.png"
STILL.parent.mkdir(parents=True, exist_ok=True)
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\shorts_preview\test_apt_canyon_flythrough_v1.mp4")
IMG_PROMPT = ("photorealistic low-altitude drone view looking straight down a canyon between rows of tall Korean "
              "high-rise apartment complexes, identical rectangular concrete towers with balconies on both sides, "
              "symmetrical one-point perspective, tree-lined road below, golden hour sunset warm light, "
              "hazy city air, 35mm lens, sharp, realistic")
VID_PROMPT = ("smooth low FPV drone flying forward through the canyon between tall Korean apartment towers at golden hour, "
              "steady straight forward flight, warm sunset light, buildings stay rigid and perfectly straight, photorealistic")
t0 = time.time()
ir = ci.ComfyImageAdapter().generate(registry.get("z_image_turbo"),
        ImageRequest(model="z_image_turbo", prompt=IMG_PROMPT, seed=11, width=1024, height=576, out_path=str(STILL)))
print("still", ir.ok, ir.error, ir.path, round(time.time() - t0, 1), flush=True)
if not ir.ok: sys.exit(1)
t1 = time.time()
req = VideoRequest(model="wan2_2_5b", start_image=str(STILL), prompt=VID_PROMPT, camera_preset="push_in",
                   duration_sec=3.5, seed=7, width=832, height=480, fps=24, steps=20, out_path=str(OUT), timeout_sec=1800)
res = cv.ComfyVideoAdapter().generate(registry.get("wan2_2_5b"), req)
print({"ok": res.ok, "error": res.error, "video_sec": round(time.time() - t1, 1), "total_sec": round(time.time() - t0, 1),
       "path": res.path, "vram": res.peak_vram_mb, "extra": res.extra})
