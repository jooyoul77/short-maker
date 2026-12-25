from PIL import Image, ImageDraw
P = "D:/shorts_preview/blender_froggie_8step/"
ref = Image.open("D:/shorts-maker/Test/blender_froggie_study/deep_analysis/keyframes/k12_t110.jpg").convert("RGB").crop((0, 492, 1011, 1196))
bo = Image.open(P+"01b_blockout.png").convert("RGB").resize(ref.size)
ov = Image.blend(ref, bo, 0.5)
w, h = ref.size; s = 0.62; tw, th = int(w*s), int(h*s)
im = Image.new("RGB", (tw*3+40, th+50), (20, 20, 20)); d = ImageDraw.Draw(im)
for i, (t, p) in enumerate([("1. ORIGINAL final shot", ref), ("2. ORIGINAL + silhouette 50% overlay", ov), ("3. SILHOUETTE blockout only", bo)]):
    im.paste(p.resize((tw, th)), (10+i*(tw+10), 40)); d.text((12+i*(tw+10), 14), t, fill=(255, 255, 255))
im.save(P+"01b_blockout_overlay.png"); print(im.size)
