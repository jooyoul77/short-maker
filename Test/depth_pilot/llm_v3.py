exec(open("llm_gen.py").read().split("t0 = time.time()")[0])
src = open("D:/shorts_preview/depth_pilot_v2/v2_blender_depth.py", encoding="utf-8").read()
p = f"""Modify this Blender 5.2 bpy script (v2 -> v3). Output ONLY the full new script in one ```python block. Keep everything else identical.
Changes:
1. Glare (fog glow, compositor node group already built): Threshold 0.9 -> 2.5, Strength 0.3 -> 0.06 (only very bright window edges glow).
2. Black level: set sc.view_settings.view_transform='AgX' and wrap in try: sc.view_settings.look='AgX - Punchy' except: pass; sc.view_settings.exposure=-0.3. World Background strength 0.8 -> 0.25. Backlight energy 8.0 -> 6.0.
3. Fill the frame: cam.data.ortho_scale 3.6 -> 2.8 (plane is 3x2, frame 16:9, no beige border).
4. Sharpen: in the compositor, add node CompositorNodeFilter with filter_type='SHARPEN' (set inputs['Factor'].default_value=0.35 if exists) between Glare and output: RLayers->Glare->Filter->output.
5. Denoise: keep sc.cycles.use_denoising=True, sc.cycles.denoiser='OPENIMAGEDENOISE', sc.cycles.denoising_prefilter='FAST' ; samples 128.
6. Save the final image to path from argv after "--" as before.
```python
{src}```"""
open("out/v3_blender_depth.py", "w", encoding="utf-8").write(code(ask(p)))
print("gen_s", round(time.time()-t0,1))
