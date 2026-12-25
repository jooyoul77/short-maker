"""raw.png → froggie_style_test.png : 중앙 웜/외곽 쿨 그라데이션 + 블룸 + 필름 노이즈(컴포지팅 보강)"""
import sys, numpy as np
from PIL import Image, ImageFilter
raw, outp = sys.argv[1:3]
im = Image.open(raw).convert("RGB"); a = np.asarray(im).astype(np.float32) / 255
h, w, _ = a.shape; y, x = np.mgrid[0:h, 0:w]; r = np.sqrt(((x - w/2)/(w/2))**2 + ((y - h*0.55)/(h/2))**2)
t = np.clip(r, 0, 1.2)[..., None]
warm = np.array([1.12, 1.0, 0.82]); cool = np.array([0.72, 0.88, 1.15])
a = a * (warm * (1 - np.clip(t, 0, 1)) + cool * np.clip(t, 0, 1)) * (1.08 - 0.35 * t ** 2)
b = np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(28))).astype(np.float32) / 255
a = a + np.clip(b - 0.55, 0, 1) * 0.6
a = a + np.random.default_rng(3).normal(0, 0.025, a.shape[:2])[..., None]
Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(outp)
