import time, os, json
os.environ["HF_HOME"] = r"D:\shorts-maker\Test\depth_pilot\models"
import numpy as np, torch
from PIL import Image
from scipy.ndimage import gaussian_filter
from transformers import pipeline
t0 = time.time()
img = Image.open("in_bed.jpg").convert("RGB")
pipe = pipeline("depth-estimation", model="depth-anything/Depth-Anything-V2-Small-hf", device=0)
t1 = time.time()
d = pipe(img)["predicted_depth"].reshape(1, 1, *pipe(img)["predicted_depth"].shape[-2:])
d = torch.nn.functional.interpolate(d, size=img.size[::-1], mode="bicubic")[0, 0].float().cpu().numpy()
d = (d - d.min()) / (d.max() - d.min())   # 1 = near
t2 = time.time()
Image.fromarray((d * 255).astype(np.uint8)).save("out/depth_map.png")
g = gaussian_filter(d, 1.5)
dy, dx = np.gradient(g)
k = 6.0
n = np.dstack([-dx * k * 50, dy * k * 50, np.ones_like(g)])  # OpenGL-style (Y up)
n /= np.linalg.norm(n, axis=2, keepdims=True)
Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8)).save("out/normal_map.png")
json.dump({"load_s": t1 - t0, "infer_s": t2 - t1, "total_s": time.time() - t0, "size": img.size}, open("out/timing.json", "w"))
print(open("out/timing.json").read())
