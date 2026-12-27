"""python -I post_adapt.py OUT_DIR : gary post/params.json 원리 최소 이식 (정지 1장, numpy+PIL).
순서(원본 phone.py 와 동일): lens(왜곡·색수차·비네트·모서리 연화) -> glare(bloom) -> sensor(shot+read 노이즈) -> nr(약) -> tone(ev->code 표) -> color(sat/blue) -> sharpen.
params.json 수치를 그대로 사용(lens/glare.bloom/sensor/nr/tone/color/sharpen). 모션블러(shake 1.1px)는 정지 1장이라 가로 1.1px 박스블러로 대체.
shortcut: ae/ltm/calm/focus/ghost/streak/halo 미이식, 노이즈 ISO 는 고정 gain.  업그레이드: 영상 단계에서 ae.json 노출 곡선 도입."""
import sys, os, json, numpy as np
from PIL import Image, ImageFilter
d = sys.argv[1]; P = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'params.json')))
a = np.load(os.path.join(d, 'after_linear.npy')).astype(np.float32)   # 씬 선형 float
a = a[..., :3]; H, W, _ = a.shape; rng = np.random.default_rng(1)
def blur(x, s):
    s = max(float(s), 0.3); r = int(min(max(3*s, 1), 200)); k = np.exp(-np.arange(-r, r+1)**2/(2*s*s)).astype(np.float32); k /= k.sum()
    def c1(v, ax):
        n = v.shape[ax]; pad = [(0, 0)]*v.ndim; pad[ax] = (r, r); vp = np.pad(v, pad, mode='edge'); o = np.zeros(v.shape, np.float32)
        for i, kv in enumerate(k): o += kv*np.take(vp, range(i, i+n), axis=ax)
        return o
    return c1(c1(x, 0), 1)
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); cx, cy = (W-1)/2, (H-1)/2; rn = np.hypot(xx-cx, yy-cy) / np.hypot(cx, cy)
def warp(ch, k, sc_=1.0):
    r2 = ((xx-cx)**2+(yy-cy)**2)/(cx*cx+cy*cy); f = (1 + k*r2) * sc_
    sx = np.clip(cx+(xx-cx)*f, 0, W-1); sy = np.clip(cy+(yy-cy)*f, 0, H-1)
    x0 = sx.astype(int); y0 = sy.astype(int); x1 = np.minimum(x0+1, W-1); y1 = np.minimum(y0+1, H-1); fx = sx-x0; fy = sy-y0
    return ch[y0,x0]*(1-fx)*(1-fy)+ch[y0,x1]*fx*(1-fy)+ch[y1,x0]*(1-fx)*fy+ch[y1,x1]*fx*fy
L = P['lens']
if L['on']:
    ca = L['ca_px']/ (W/2)    # 색수차: R/B 를 반지름 방향으로 +-ca_px 만큼 스케일
    a = np.stack([warp(a[...,0], L['distort'], 1+ca), warp(a[...,1], L['distort']), warp(a[...,2], L['distort'], 1-ca)], -1)
    a *= (2 ** (-L['vignette_ev'] * rn**2))[..., None]                       # 비네트 0.3EV
    soft = blur(a, 1.2); m = np.clip((rn - .45) / .55, 0, 1)**2 * L['soft_corner'] + L['soft_center']*0.0
    a = a*(1-m[...,None]*.5) + soft*(m[...,None]*.5)                         # 모서리 연화
if P['shake']['on']:
    px = P['shake']['px']; a = (a + np.roll(a, 1, 1)*(px-1 if px>1 else 0) + np.roll(a, -1, 1)*0) / (1+(px-1 if px>1 else 0))
G = P['glare']
if G['on']:    # bloom: 가우시안 4단(px, w) 합산 — 밝은 곳(창)만 번짐. cap 12
    hi = np.minimum(np.maximum(a-1.0, 0), G['cap']); bl = np.zeros_like(a)
    for px, wt in zip(G['bloom_px'], G['bloom_w']): bl += blur(hi, px/6.0) * wt * 14
    a = a + bl * G['strength']
S = P['sensor']
if S['on']:    # 샷+리드 노이즈(선형): var = shot*x*gain_iso + read^2
    iso = 400; k = S['shot'] * (iso/100) * S['iso_k'] * 60
    sig = np.sqrt(np.maximum(a, 0) * k + (S["read_e"]*4e-4*(iso/100)**.5)**2)
    n = rng.normal(0, 1, a.shape).astype(np.float32) * sig * np.array(S['chan'], np.float32)[None,None,:]**0.5
    a = a + n
    a = np.clip(a @ np.array(S['ccm'], np.float32).T, 0, S['clip'])           # 색보정행렬(합 1)
N = P['nr']
if N['on']:    # 약한 NR: 휘도 노이즈를 keep 비율로 섞어 남김
    a = a*N['keep'] + blur(a, 0.9)*(1-N['keep'])
T = P['tone']; ev = np.array(T['ev'], np.float32); code = np.array(T['code'], np.float32)
e = np.log2(np.maximum(a, 1e-6)/0.18); lum_e = np.interp(e, ev, code)
a = np.clip(lum_e, 0, 1)
C = P['color']
if C['on']:
    y = a.mean(-1, keepdims=True); a = y + (a-y)*C['sat']; a[..., 2] *= 1 + (C['blue']-1)*.15
Sh = P['sharpen']
if Sh['on']:
    b1 = blur(a, Sh['r1']); b2 = blur(a, Sh['r2']); a = a + np.clip((a-b1)*Sh['a1']*.5, -Sh['lim_dn'], Sh['lim_up']) + (b1-b2)*Sh['a2']
    a = a + rng.normal(0, .004*Sh['grain'], a.shape).astype(np.float32)
a = np.clip(a, 0, 1)
Image.fromarray((a*255+.5).astype(np.uint8)).save(os.path.join(d, 'after.jpg'), quality=92)
b = Image.open(os.path.join(d, 'before_render.png')).convert('RGB') if False else None
bb = np.asarray(Image.open(os.path.join(d, 'before_render.png'))).astype(np.float32)/255
Image.fromarray((np.clip(bb[..., :3],0,1)*255+.5).astype(np.uint8)).save(os.path.join(d, 'before.jpg'), quality=92)
from PIL import ImageDraw
cv = Image.new('RGB', (W*2+10, H+36), (20,20,20)); cv.paste(Image.open(os.path.join(d,'before.jpg')), (0,36)); cv.paste(Image.open(os.path.join(d,'after.jpg')), (W+10,36))
dr = ImageDraw.Draw(cv); dr.text((10,10), 'BEFORE (pilot orig light, Standard)', fill=(255,255,255)); dr.text((W+20,10), 'AFTER (gary light.py ratio + params.json phone post)', fill=(255,255,255))
cv.save(os.path.join(d, 'compare_before_after.jpg'), quality=90)
st = lambda x: (round(float(x.mean()),3), round(float(x.std()),3)); print('before', st(bb), 'after', st(a)); print('POST_DONE')
