"""스틸 렌더 QA 어댑터 (Code2Video 'Critic' 루프의 로컬·무토큰 버전).
LLM 을 부르지 않고 숫자로 먼저 걸러, 통과한 스틸만 사람/LLM 이 본다.
검사: 타일 픽셀(죽은 검정·번짐·평탄·마젠타, cinematic_city_pilot/scripts/post_haze_qa.py 와 동일 기준),
      피사체 가림 비율, 3분할 구도.
"""
from __future__ import annotations
import numpy as np
from PIL import Image


def _load(p) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGB")).astype(np.float32) / 255


def tile_flags(img: np.ndarray, nx=4, ny=3) -> dict[str, list[str]]:
    H, W = img.shape[:2]
    res = {}
    for j in range(ny):
        for i in range(nx):
            t = img[j * H // ny:(j + 1) * H // ny, i * W // nx:(i + 1) * W // nx]
            lum = t.mean(-1)
            f = []
            if (lum < .01).mean() > .02: f.append("dead-black")
            if (lum > .98).mean() > .02: f.append("blown")
            if lum.std() < .02: f.append("flat")
            if ((t[..., 0] > .9) & (t[..., 2] > .9) & (t[..., 1] < .1)).mean() > 1e-4: f.append("magenta")
            res[f"t{j}{i}"] = f
    return res


def occlusion_ratio(subject_mask: np.ndarray, occluder_mask: np.ndarray) -> float:
    """피사체 영역 중 가림막이 덮은 비율 (Blender Object Index 패스로 만든 bool 마스크 입력)."""
    s = subject_mask.astype(bool)
    n = s.sum()
    return 0.0 if n == 0 else float((s & occluder_mask.astype(bool)).sum() / n)


def thirds_offset(subject_mask: np.ndarray) -> float:
    """피사체 무게중심과 가장 가까운 3분할 교점 사이 거리(대각선 대비 0~1). 작을수록 좋음."""
    ys, xs = np.nonzero(subject_mask)
    if len(xs) == 0:
        return 1.0
    H, W = subject_mask.shape
    cx, cy = xs.mean() / W, ys.mean() / H
    d = min(((cx - a) ** 2 + (cy - b) ** 2) ** .5 for a in (1 / 3, 2 / 3) for b in (1 / 3, 2 / 3))
    return float(d / 2 ** .5)


def check_still(path, subject_mask=None, occluder_mask=None, max_occl=0.15, max_thirds=0.12) -> dict:
    img = _load(path)
    issues = []
    for k, f in tile_flags(img).items():
        issues += [f"{k}:{x}" for x in f]
    if subject_mask is not None:
        if occluder_mask is not None:
            o = occlusion_ratio(subject_mask, occluder_mask)
            if o > max_occl: issues.append(f"occluded:{o:.2f}")
        t = thirds_offset(subject_mask)
        if t > max_thirds: issues.append(f"composition:{t:.2f}")
    return {"pass": not issues, "issues": issues}
