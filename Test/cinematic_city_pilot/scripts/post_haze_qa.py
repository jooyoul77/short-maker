"""python -I post_haze_qa.py OUT_DIR : Ch9 식 안개(깊이 기반)+빛줄기(해 방향 방사 블러, 노이즈 0) + Ch10 식 타일 픽셀 QA"""
import sys, os, numpy as np
from PIL import Image
d = sys.argv[1]
rd = lambda n: np.asarray(Image.open(os.path.join(d, n))).astype(np.float32) / (65535 if Image.open(os.path.join(d, n)).mode.startswith('I') else 255)
a = rd('beauty.png')[..., :3]; z = rd('depth.png')[..., 0]
if a.ndim == 2: a = np.stack([a]*3, -1)
H, W = z.shape; zz = np.clip(z, 0, 1) * 400
# Ch9-1 거리 안개: 가까우면 투명, 멀수록 따뜻한 안개색으로 (Beer-Lambert)
t = 1 - np.exp(-zz / 140.0)[..., None]; fog = np.array([1.0, .80, .62], np.float32)
b = a * (1 - t) + fog * .55 * t
# Ch9-2 빛줄기: 밝은 부분(창·하늘)을 해 위치(화면 상단 우측)로 방사 번짐. 결정론적, 샘플 노이즈 없음
cx, cy = .72 * W, .15 * H; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
bright = np.clip(a.mean(-1) - .55, 0, 1)[..., None] * (z > .95)[..., None]  # 하늘만 광원
acc = np.zeros_like(a)
for k in range(1, 33):
    s = 1 - k * 0.018; sx = np.clip((cx + (xx - cx) * s).astype(int), 0, W-1); sy = np.clip((cy + (yy - cy) * s).astype(int), 0, H-1)
    acc += bright[sy, sx] * (0.93 ** k)
b = b + acc / 14 * np.array([1, .85, .6], np.float32)
b = np.clip(b, 0, 1) ** (1/1.0)
Image.fromarray((b * 255 + .5).astype(np.uint8)).save(os.path.join(d, 'final.jpg'), quality=92)
# Ch10 타일 QA: 4x3 타일을 100% 로 잘라 각각 실제 픽셀 통계 (죽은 검정·번짐·마젠타·평탄도)
nx, ny = 4, 3; rep = []; os.makedirs(os.path.join(d, 'tiles'), exist_ok=True)
for j in range(ny):
    for i in range(nx):
        t_ = b[j*H//ny:(j+1)*H//ny, i*W//nx:(i+1)*W//nx]; Image.fromarray((t_*255).astype(np.uint8)).save(os.path.join(d, 'tiles', f't{j}{i}.png'))
        lum = t_.mean(-1); f = []
        if (lum < .01).mean() > .02: f.append('dead-black')
        if (lum > .98).mean() > .02: f.append('blown')
        if lum.std() < .02: f.append('flat')
        if ((t_[..., 0] > .9) & (t_[..., 2] > .9) & (t_[..., 1] < .1)).mean() > 1e-4: f.append('magenta')
        rep.append((f't{j}{i}', round(float(lum.mean()), 3), round(float(lum.std()), 3), f or ['ok']))
for r in rep: print(r)
print('QA_FAIL' if any(r[3] != ['ok'] for r in rep) else 'QA_PASS')
