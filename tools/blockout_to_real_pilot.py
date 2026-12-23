"""블렌더 뼈대 스틸 -> ComfyUI(SD1.5 RealVis + ControlNet depth/canny) 실사 리터칭 파일럿. 0원 로컬."""
import json, sys, time, urllib.request, subprocess, shutil, threading
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
OUT = Path(r"D:\shorts_preview\blockout_to_real_pilot")
CUI = Path(r"D:\ComfyUI\ComfyUI_windows_portable\ComfyUI")
API = "http://127.0.0.1:8188"

def prep():
    t = Image.open(OUT / "blockout_afternoon_1_bed_tile.png").convert("RGB").crop((0, 60, 960, 540))  # 라벨 제거 960x480
    t.save(OUT / "blockout_input.png")
    import torch
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    p = AutoImageProcessor.from_pretrained(OUT / "_depth_model"); m = AutoModelForDepthEstimation.from_pretrained(OUT / "_depth_model").cuda().eval()
    with torch.no_grad():
        o = m(**{k: v.cuda() for k, v in p(images=t, return_tensors="pt").items()}).predicted_depth
    d = torch.nn.functional.interpolate(o[None], size=t.size[::-1], mode="bicubic")[0, 0].cpu().numpy()
    d = (d - d.min()) / (d.max() - d.min()); Image.fromarray((d * 255).astype("uint8")).convert("RGB").save(OUT / "depth_map.png")
    del m; torch.cuda.empty_cache()
    for n in ("blockout_input.png", "depth_map.png"): shutil.copy(OUT / n, CUI / "input" / ("bp_" + n))

def post(path, data=None):
    r = urllib.request.Request(API + path, data=json.dumps(data).encode() if data else None, headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r))

POS = ("professional interior photography of a real master bedroom, natural linen duvet with soft realistic wrinkles and folds, "
       "wooden slatted headboard, solid oak herringbone-free plank hardwood floor with visible plank seams and grain, "
       "potted fiddle-leaf fig plant with real detailed leaves, large tall window on the left wall showing blue sky and green trees outside, "
       "warm side light from the window casting soft shadows into the fabric folds, concrete plaster wall, tall flat white matte wardrobe doors on the right wall, "
       "bedside lamps, 35mm lens, photorealistic, sharp focus, natural color grading, 8k raw photo")
NEG = "cgi, 3d render, cartoon, illustration, plastic, blurry, lowres, deformed, text, watermark, extra furniture, oversaturated"

def wf(seed=7, dw=0.85, cw=0.45):
    return {
 "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "Realistic_Vision_V5.1_fp16-no-ema.safetensors"}},
 "2": {"class_type": "CLIPTextEncode", "inputs": {"text": POS, "clip": ["1", 1]}},
 "3": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["1", 1]}},
 "4": {"class_type": "LoadImage", "inputs": {"image": "bp_blockout_input.png"}},
 "5": {"class_type": "LoadImage", "inputs": {"image": "bp_depth_map.png"}},
 "6": {"class_type": "Canny", "inputs": {"image": ["4", 0], "low_threshold": 0.15, "high_threshold": 0.4}},
 "7": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "control_v11f1p_sd15_depth_fp16.safetensors"}},
 "8": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "control_v11p_sd15_canny_fp16.safetensors"}},
 "9": {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["2", 0], "negative": ["3", 0], "control_net": ["7", 0], "image": ["5", 0], "strength": dw, "start_percent": 0.0, "end_percent": 0.8, "vae": ["1", 2]}},
 "10": {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["9", 0], "negative": ["9", 1], "control_net": ["8", 0], "image": ["6", 0], "strength": cw, "start_percent": 0.0, "end_percent": 0.6, "vae": ["1", 2]}},
 "11": {"class_type": "VAEEncode", "inputs": {"pixels": ["4", 0], "vae": ["1", 2]}},
 "12": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["10", 0], "negative": ["10", 1], "latent_image": ["11", 0], "seed": seed, "steps": 30, "cfg": 6.5, "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 0.72}},
 "13": {"class_type": "VAEDecode", "inputs": {"samples": ["12", 0], "vae": ["1", 2]}},
 "14": {"class_type": "SaveImage", "inputs": {"images": ["13", 0], "filename_prefix": "blockout_real"}}}

def vram_peak(stop, box):
    while not stop.is_set():
        o = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.strip()
        box[0] = max(box[0], int(o)); time.sleep(0.5)

def run(seed, dw, cw):
    box = [0]; stop = threading.Event(); th = threading.Thread(target=vram_peak, args=(stop, box)); th.start()
    t0 = time.time(); pid = post("/prompt", {"prompt": wf(seed, dw, cw)})["prompt_id"]
    while True:
        h = json.load(urllib.request.urlopen(f"{API}/history/{pid}"))
        if pid in h: break
        time.sleep(1)
    sec = time.time() - t0; stop.set(); th.join()
    f = h[pid]["outputs"]["14"]["images"][0]
    img = Image.open(CUI / "output" / f["subfolder"] / f["filename"]).convert("RGB")
    return img, sec, box[0]

if __name__ == "__main__":
    if sys.argv[1] == "prep": prep()
    else:
        seed, dw, cw = int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
        img, sec, vram = run(seed, dw, cw); img.save(OUT / f"try_s{seed}_d{dw}_c{cw}.png")
        print(json.dumps({"sec": round(sec, 1), "vram_peak_mib": vram}))
