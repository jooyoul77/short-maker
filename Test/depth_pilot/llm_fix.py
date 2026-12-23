import sys; sys.argv=['x']
exec(open("llm_gen.py").read().split("t0 = time.time()")[0])
src = open("out/v2_depth_run.py", encoding="utf-8").read()
err = "ValueError: Invalid mode for data type, at Image.fromarray(d_16bit, mode='I;16').save(...)  (Pillow in this venv; cv2 may be missing; use imageio or PIL without mode arg)"
p = f"""Fix this script's error: {err}
Fix: write 16-bit PNGs with a helper save16(arr_uint16, path) that tries `import cv2; cv2.imwrite(path, arr)`, falling back to `Image.fromarray(arr.astype('uint16')).save(path)` (no mode argument). Use it for both 16-bit saves. Output ONLY the full script in one ```python block.
```python
{src}```"""
open("out/v2_depth_run.py", "w", encoding="utf-8").write(code(ask(p)))
