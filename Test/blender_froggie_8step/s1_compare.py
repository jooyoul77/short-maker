from PIL import Image, ImageDraw
ref = Image.open("D:/shorts-maker/Test/blender_froggie_study/deep_analysis/keyframes/k12_t110.jpg").crop((0,492,1011,1196))
bo = Image.open("D:/shorts_preview/blender_froggie_8step/01_blockout.png").convert("RGB")
h = 704; bo = bo.resize((int(bo.width*h/bo.height), h)); 
W = ref.width + bo.width + 30
im = Image.new("RGB", (W, h+50), (20,20,20)); im.paste(ref,(10,40)); im.paste(bo,(ref.width+20,40))
d = ImageDraw.Draw(im); d.text((12,12),"ORIGINAL (final composition)",fill=(255,255,255)); d.text((ref.width+22,12),"1. BLOCKOUT (boxes only)",fill=(255,255,255))
ox=ref.width+20
for t,(sx,sy) in {"FROG SLOT":(0.5,0.20),"LOG":(0.42,0.77),"LEAVES":(0.12,0.52),"BRANCH":(0.2,0.14),"FLOWER":(0.7,0.42)}.items(): d.text((ox+sx*bo.width,40+sy*h),t,fill=(255,230,0))
d.rectangle((ox+0.44*bo.width,40+0.25*h,ox+0.56*bo.width,40+0.42*h),outline=(0,255,255),width=3)
im.save("D:/shorts_preview/blender_froggie_8step/01_blockout_compare.png")
