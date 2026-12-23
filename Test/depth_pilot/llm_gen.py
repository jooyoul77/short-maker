import json, re, sys, time, urllib.request
MODEL = "my-coder:latest"
def ask(prompt):
    body = {"model": MODEL, "prompt": prompt, "stream": False, "keep_alive": 0,
            "options": {"num_ctx": 8192, "temperature": 0.2, "num_predict": 3000}}
    r = urllib.request.Request("http://localhost:11434/api/generate", json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=900))["response"]
def code(txt):
    m = re.search(r"```(?:python)?\n(.*?)```", txt, re.S)
    return (m.group(1) if m else txt).strip() + "\n"
t0 = time.time()
d1 = open("depth_run.py", encoding="utf-8").read()
p1 = f"""Modify this Python script (Depth Anything V2 -> depth map + normal map). Output ONLY the full new script in one ```python block.
Changes:
1. Save depth as 16-bit PNG `out/depth_disp16.png` (mode 'I;16', values d*65535 as uint16) using PIL or cv2. Also keep depth_map.png 8-bit.
2. Before saving the 16-bit depth apply a weak gaussian blur (scipy gaussian_filter sigma=2.0) to remove stair-step banding.
3. Also save an edge mask `out/edge_mask.png` (8-bit): compute gradient magnitude of the blurred depth, normalize by its 99th percentile, clip 0..1, then mask = 1 - smoothstep(0.15,0.5,grad) smoothed with gaussian sigma=3 (1 = safe flat area, 0 = sharp depth discontinuity). Save as 8-bit.
4. Also save `out/depth_disp16_masked.png` (16-bit): blurred depth blended toward a heavily blurred version (gaussian sigma=12) where mask is low: out = mask*blurred + (1-mask)*heavy. 
5. Keep normal map computation; paths relative as before; keep timing.json.
Script:
```python
{d1}```"""
open("out/v2_depth_run.py", "w", encoding="utf-8").write(code(ask(p1)))
d2 = open("blender_depth.py", encoding="utf-8").read()
p2 = f"""Modify this Blender bpy script. Output ONLY the full new script in one ```python block.
Changes:
1. Displace texture file -> "out/depth_disp16_masked.png"; lower displace strength from 0.22 to 0.12.
2. Stronger backlight: add a second SUN lamp behind/above the plane window-like: rotation_euler=(math.radians(60), 0, math.radians(200)), energy=8.0, color (1.0,0.85,0.6) warm. Keep existing raking sun but energy 4.0 and color (1.0,0.9,0.75).
3. World background strength 0.8, color (0.9,0.75,0.55,1) warm.
4. Add a weak glare/bloom via compositor: sc.use_nodes=True; clear nodes; create CompositorNodeRLayers, CompositorNodeGlare (glare_type='FOG_GLOW', threshold=0.9, size=6 (int), mix=-0.7), CompositorNodeComposite, link Image->Glare->Composite. Wrap in try/except so failure just prints.
5. Use Cycles samples 96. Output path comes from argv after "--" as before; also print render seconds with time.time().
Script:
```python
{d2}```"""
open("out/v2_blender_depth.py", "w", encoding="utf-8").write(code(ask(p2)))
print("gen_s", round(time.time() - t0, 1))
