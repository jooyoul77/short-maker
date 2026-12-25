"""visual_analyzer — 화면 초기 분석 전략 툴 (0원 오픈소스, 전 채널 공용).

gemma4 주관 평가 전에 참조 이미지(원작 샷·썸네일·영화 컷)를 숫자와 맵으로 뜯어본다.

모드
  1) 초기 분석 : python -m studio.blender_kit.visual_analyzer --input ref.png
  2) 1:1 비교  : python -m studio.blender_kit.visual_analyzer --ref ref.png --cand out.png

측정 6종: 해상도·선명도 / 구조·구도(SSIM) / 깊이(Depth Anything V2 Small) /
         채도·명암 / 5색 팔레트(K-means, CIEDE2000) / 시선 포인트·대비.

no_substitution: 깊이 모델·실행 환경이 없으면 다른 방식으로 대체하지 않고 DepthUnavailable 로 중단한다.
(--no-depth 를 명시했을 때만 깊이 항목을 건너뛰며 JSON 에 skipped 로 남긴다.)
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DEPTH_MODEL = ROOT / "models_depth" / "Depth-Anything-V2-Small-hf"
DEFAULT_DEPTH_PYTHON = ROOT / "tts_venv" / "Scripts" / "python.exe"  # torch+transformers 보유(읽기 전용 사용)
ANALYSIS_LONG_SIDE = 1280  # 선명도·SSIM 등 비교 가능성을 위해 긴 변 기준 정규화


class DepthUnavailable(RuntimeError):
    """깊이 모델/환경 부재 — 임의 대체 없이 중단."""


# ───────────────────────── 입출력 ─────────────────────────
def load_bgr(path):
    import cv2
    import numpy as np
    data = np.fromfile(str(path), dtype=np.uint8)  # 한글 경로 안전
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"이미지를 읽을 수 없음: {path}")
    return img


def crop_xywh(img, crop):
    """crop='x,y,w,h' (픽셀). 화면녹화 레터박스·UI·자막 제거용. None 이면 그대로."""
    if not crop:
        return img
    x, y, w, h = (int(v) for v in (crop.split(",") if isinstance(crop, str) else crop))
    H, W = img.shape[:2]
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > W or y + h > H:
        raise ValueError(f"crop 범위 오류: {crop} (이미지 {W}x{H})")
    return img[y:y + h, x:x + w].copy()


def save_png(path, img_bgr):
    import cv2
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(img_bgr, "save"):  # PIL 보드
        img_bgr.save(path, "PNG")
        return
    ok, buf = cv2.imencode(".png", img_bgr)
    if not ok:
        raise ValueError("PNG 인코딩 실패")
    buf.tofile(str(path))


def _norm_size(img, long_side=ANALYSIS_LONG_SIDE):
    import cv2
    h, w = img.shape[:2]
    s = long_side / max(h, w)
    if s >= 1:  # 업스케일은 선명도·엣지를 왜곡하므로 하지 않는다(축소만)
        return img
    return cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)


# ───────────────────────── 1. 해상도·선명도 ─────────────────────────
def measure_resolution(img):
    import cv2
    h, w = img.shape[:2]
    gray = cv2.cvtColor(_norm_size(img), cv2.COLOR_BGR2GRAY)
    lap = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    label = "흐림" if lap < 50 else ("보통" if lap < 300 else "선명")
    return {"width": w, "height": h, "megapixels": round(w * h / 1e6, 3),
            "aspect_ratio": round(w / h, 4),
            "orientation": "가로" if w > h else ("세로" if h > w else "정사각"),
            "laplacian_var": round(lap, 2), "sharpness_label": label}


# ───────────────────────── 2. 구조·구도 ─────────────────────────
def measure_structure(img):
    import cv2
    import numpy as np
    g = cv2.cvtColor(_norm_size(img), cv2.COLOR_BGR2GRAY)
    g = cv2.GaussianBlur(g, (3, 3), 0)
    edges = cv2.Canny(g, 100, 200) > 0
    h, w = edges.shape
    density = float(edges.mean())
    total = float(edges.sum()) or 1.0
    # 중앙 1/3 박스 집중도 (균등이면 ≈0.111)
    cx = edges[h // 3: 2 * h // 3, w // 3: 2 * w // 3].sum() / total
    # 삼분할 교차점 4곳 주변(반경 = 짧은 변의 1/10) 엣지 비율
    yy, xx = np.mgrid[0:h, 0:w]
    r = min(h, w) / 10
    mask = np.zeros_like(edges)
    for px in (w / 3, 2 * w / 3):
        for py in (h / 3, 2 * h / 3):
            mask |= (xx - px) ** 2 + (yy - py) ** 2 <= r * r
    thirds = float(edges[mask].sum() / total)
    thirds_area = float(mask.mean())
    return {"edge_density": round(density, 4), "center_third_edge_share": round(float(cx), 4),
            "thirds_points_edge_share": round(thirds, 4),
            "thirds_points_area_share": round(thirds_area, 4),
            "composition_hint": "중앙 집중" if cx > 0.22 else ("삼분할 지향" if thirds > thirds_area * 1.5 else "분산")}


def measure_ssim(ref, cand):
    import cv2
    from skimage.metrics import structural_similarity
    a = cv2.cvtColor(_norm_size(ref), cv2.COLOR_BGR2GRAY)
    b = cv2.cvtColor(cv2.resize(cand, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    score = float(structural_similarity(a, b, data_range=255))
    return round(score, 4)


# ───────────────────────── 3. 깊이 (Depth Anything V2 Small) ─────────────────────────
def _has_torch_stack(py):
    try:
        r = subprocess.run([str(py), "-c", "import torch, transformers"], capture_output=True, timeout=120)
        return r.returncode == 0
    except Exception:
        return False


def resolve_depth_python(explicit=None):
    cands = [explicit, os.environ.get("VISUAL_ANALYZER_DEPTH_PYTHON"), DEFAULT_DEPTH_PYTHON, sys.executable]
    for c in cands:
        if c and Path(c).exists() and _has_torch_stack(c):
            return str(c)
    raise DepthUnavailable("torch+transformers 가 있는 파이썬을 찾지 못함 (VISUAL_ANALYZER_DEPTH_PYTHON 지정 또는 격리 venv 설치 필요)")


def resolve_depth_model(explicit=None):
    m = Path(explicit or os.environ.get("VISUAL_ANALYZER_DEPTH_MODEL") or DEFAULT_DEPTH_MODEL)
    if not (m / "config.json").exists():
        raise DepthUnavailable(f"Depth Anything V2 Small 모델 없음: {m}")
    return m


def _depth_worker(img_path, out_npy, model_dir):
    """깊이 전용 프로세스(torch 환경)에서 실행. cv2 불필요."""
    import numpy as np
    import torch
    from PIL import Image
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    proc = AutoImageProcessor.from_pretrained(model_dir)
    model = AutoModelForDepthEstimation.from_pretrained(model_dir).to(dev).eval()
    im = Image.open(img_path).convert("RGB")
    inp = proc(images=im, return_tensors="pt").to(dev)
    with torch.no_grad():
        pred = model(**inp).predicted_depth
    pred = torch.nn.functional.interpolate(pred.unsqueeze(1), size=im.size[::-1], mode="bicubic", align_corners=False)
    np.save(out_npy, pred.squeeze().float().cpu().numpy())
    print("device", dev)


def estimate_depth(img, depth_python=None, depth_model=None):
    """상대 깊이 0..1 (1=가까움). 실패 시 DepthUnavailable."""
    import numpy as np
    py = resolve_depth_python(depth_python)
    model = resolve_depth_model(depth_model)
    with tempfile.TemporaryDirectory() as td:
        ip, op = Path(td) / "in.png", Path(td) / "depth.npy"
        save_png(ip, img)
        r = subprocess.run([py, "-I", str(Path(__file__).resolve()), "--_depth-worker", str(ip), str(op), str(model)],
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0 or not op.exists():
            raise DepthUnavailable("깊이 추론 실패: " + (r.stderr or r.stdout)[-600:])
        d = np.load(op).astype("float32")
    lo, hi = float(d.min()), float(d.max())
    return (d - lo) / (hi - lo + 1e-9)


def measure_depth(depth):
    import numpy as np
    hist, _ = np.histogram(depth, bins=16, range=(0, 1))
    hist = hist / hist.sum()
    fg, mid, bg = float((depth >= 2 / 3).mean()), float(((depth >= 1 / 3) & (depth < 2 / 3)).mean()), float((depth < 1 / 3).mean())
    spread = float(depth.std())
    h = depth.shape[0]
    return {"foreground_share": round(fg, 4), "midground_share": round(mid, 4), "background_share": round(bg, 4),
            "depth_mean": round(float(depth.mean()), 4), "depth_std": round(spread, 4),
            "histogram16": [round(float(x), 4) for x in hist],
            "top_third_mean": round(float(depth[: h // 3].mean()), 4),
            "bottom_third_mean": round(float(depth[2 * h // 3:].mean()), 4),
            "layering_label": "층 분리 뚜렷" if spread > 0.27 else ("보통" if spread > 0.18 else "평면적")}


def depth_heatmap(depth):
    import cv2
    return cv2.applyColorMap((depth * 255).astype("uint8"), cv2.COLORMAP_INFERNO)


# ───────────────────────── 4. 채도·명암 ─────────────────────────
def measure_tone(img):
    import cv2
    import numpy as np
    hsv = cv2.cvtColor(_norm_size(img), cv2.COLOR_BGR2HSV).astype("float32")
    s, v = hsv[..., 1], hsv[..., 2]
    return {"saturation_mean": round(float(s.mean()), 2), "saturation_std": round(float(s.std()), 2),
            "value_mean": round(float(v.mean()), 2), "value_std": round(float(v.std()), 2),
            "overexposed_ratio": round(float((v > 245).mean()), 4),
            "underexposed_ratio": round(float((v < 15).mean()), 4),
            "hue_mean_deg": round(float(np.degrees(np.arctan2(np.sin(np.radians(hsv[..., 0] * 2)).mean(),
                                                              np.cos(np.radians(hsv[..., 0] * 2)).mean())) % 360), 1)}


# ───────────────────────── 5. 팔레트 ─────────────────────────
def _bgr_to_lab(bgr):
    from skimage import color
    rgb = bgr[..., ::-1].astype("float64") / 255.0
    return color.rgb2lab(rgb)


def measure_palette(img, k=5):
    import cv2
    import numpy as np
    small = cv2.resize(img, (160, round(160 * img.shape[0] / img.shape[1])), interpolation=cv2.INTER_AREA)
    lab = _bgr_to_lab(small).reshape(-1, 3).astype("float32")
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 50, 0.1)
    _, labels, centers = cv2.kmeans(lab, k, None, crit, 5, cv2.KMEANS_PP_CENTERS)  # seed 고정 불가 → 5회 시도 최선
    counts = np.bincount(labels.ravel(), minlength=k) / len(labels)
    from skimage import color
    order = np.argsort(-counts)
    out = []
    for i in order:
        rgb = np.clip(color.lab2rgb(centers[i].reshape(1, 1, 3).astype("float64")).reshape(3), 0, 1)
        r, g, b = (int(round(x * 255)) for x in rgb)
        out.append({"hex": f"#{r:02X}{g:02X}{b:02X}", "share_pct": round(float(counts[i]) * 100, 1),
                    "lab": [round(float(x), 1) for x in centers[i]]})
    return out


def palette_delta_e(pa, pb):
    """CIEDE2000: 팔레트 간 최적 매칭(헝가리안) 평균 ΔE (점유율 가중)."""
    import numpy as np
    from scipy.optimize import linear_sum_assignment
    from skimage.color import deltaE_ciede2000
    la = np.array([p["lab"] for p in pa], dtype=float)
    lb = np.array([p["lab"] for p in pb], dtype=float)
    cost = np.array([[float(deltaE_ciede2000(a, b)) for b in lb] for a in la])
    ri, ci = linear_sum_assignment(cost)
    w = np.array([pa[i]["share_pct"] for i in ri])
    pairs = [{"ref": pa[i]["hex"], "cand": pb[j]["hex"], "delta_e": round(float(cost[i, j]), 1)} for i, j in zip(ri, ci)]
    return round(float((cost[ri, ci] * w).sum() / (w.sum() or 1)), 2), pairs


def mean_color_delta_e(ref, cand):
    import cv2
    import numpy as np
    from skimage.color import deltaE_ciede2000
    a = _bgr_to_lab(cv2.resize(ref, (64, 64), interpolation=cv2.INTER_AREA)).reshape(-1, 3).mean(0)
    b = _bgr_to_lab(cv2.resize(cand, (64, 64), interpolation=cv2.INTER_AREA)).reshape(-1, 3).mean(0)
    return round(float(deltaE_ciede2000(a, b)), 2)


# ───────────────────────── 6. 시선·대비 ─────────────────────────
def measure_attention(img):
    import cv2
    import numpy as np
    n = _norm_size(img, 640)
    h, w = n.shape[:2]
    L = cv2.cvtColor(n, cv2.COLOR_BGR2LAB)[..., 0].astype("float32")
    mu = cv2.blur(L, (25, 25))
    var = cv2.blur(L * L, (25, 25)) - mu * mu
    local = np.sqrt(np.maximum(var, 0))
    yy, xx = np.mgrid[0:h, 0:w]

    def centroid(wm):
        s = float(wm.sum()) or 1.0
        return [round(float((xx * wm).sum() / s / w), 3), round(float((yy * wm).sum() / s / h), 3)]

    bright = np.clip(L - np.percentile(L, 70), 0, None)
    thr = np.percentile(local, 90)
    py, px = np.unravel_index(int(local.argmax()), local.shape)
    return {"local_contrast_mean": round(float(local.mean()), 2),
            "local_contrast_p90": round(float(thr), 2),
            "contrast_centroid_xy": centroid(local),
            "brightness_centroid_xy": centroid(bright),
            "peak_contrast_xy": [round(px / w, 3), round(py / h, 3)]}


# ───────────────────────── 종합 ─────────────────────────
def analyze_image(img, depth_enabled=True, depth_python=None, depth_model=None):
    res = {"resolution": measure_resolution(img), "structure": measure_structure(img),
           "tone": measure_tone(img), "palette": measure_palette(img), "attention": measure_attention(img)}
    depth = None
    if depth_enabled:
        depth = estimate_depth(img, depth_python, depth_model)
        res["depth"] = measure_depth(depth)
    else:
        res["depth"] = {"skipped": "--no-depth 명시"}
    return res, depth


def compare(ref_a, cand_a, ref_img, cand_img, ref_d, cand_d):
    import numpy as np
    de_pal, pairs = palette_delta_e(ref_a["palette"], cand_a["palette"])
    c = {"ssim": measure_ssim(ref_img, cand_img),
         "palette_delta_e2000": de_pal, "palette_pairs": pairs,
         "mean_color_delta_e2000": mean_color_delta_e(ref_img, cand_img),
         "sharpness_ratio_cand_over_ref": round(cand_a["resolution"]["laplacian_var"] / (ref_a["resolution"]["laplacian_var"] or 1), 3),
         "saturation_diff": round(cand_a["tone"]["saturation_mean"] - ref_a["tone"]["saturation_mean"], 2),
         "value_diff": round(cand_a["tone"]["value_mean"] - ref_a["tone"]["value_mean"], 2),
         "edge_density_diff": round(cand_a["structure"]["edge_density"] - ref_a["structure"]["edge_density"], 4)}
    if ref_d is not None and cand_d is not None:
        import cv2
        cd = cv2.resize(cand_d, (ref_d.shape[1], ref_d.shape[0]), interpolation=cv2.INTER_AREA)
        c["depth_mae"] = round(float(np.abs(ref_d - cd).mean()), 4)
        corr = np.corrcoef(cv2.resize(ref_d, (64, 64)).ravel(), cv2.resize(cd, (64, 64)).ravel())[0, 1]
        c["depth_corr"] = round(float(corr), 4)
        c["depth_layer_diff"] = {k: round(cand_a["depth"][k] - ref_a["depth"][k], 4)
                                 for k in ("foreground_share", "midground_share", "background_share")}
    return c


def caption_3lines(a):
    """텔레그램용 3줄: ① 핵심 수치 ② 전략 시사점 ③ 다음 단계."""
    d, t, p = a["depth"], a["tone"], a["palette"]
    hexes = " ".join(f"{x['hex']}({x['share_pct']:.0f}%)" for x in p[:3])
    if "skipped" in d:
        l1 = f"채도 {t['saturation_mean']:.0f}·명도 {t['value_mean']:.0f} | 색 {hexes}"
    else:
        l1 = (f"깊이 전/중/원 {d['foreground_share']*100:.0f}/{d['midground_share']*100:.0f}/{d['background_share']*100:.0f}% | "
              f"채도 {t['saturation_mean']:.0f}·명도 {t['value_mean']:.0f} | 색 {hexes}")
    tips = []
    if "skipped" not in d:
        tips.append(f"깊이 {d['layering_label']}(σ{d['depth_std']:.2f})")
    tips.append("채도 낮은 톤" if t["saturation_mean"] < 90 else "채도 높은 톤")
    tips.append(a["structure"]["composition_hint"])
    l2 = "시사점: " + " · ".join(tips) + " → 3D 재현 시 이 층 비율·팔레트를 목표값으로 고정"
    l3 = "다음: 내 샷을 --ref/--cand 비교 모드로 돌려 ΔE·SSIM·깊이 차이부터 줄인다"
    return "\n".join([l1, l2, l3])


# ───────────────────────── 보드 ─────────────────────────
def _font(size):
    from PIL import ImageFont
    for f in ("C:/Windows/Fonts/malgun.ttf", "C:/Windows/Fonts/malgunbd.ttf", "C:/Windows/Fonts/arial.ttf"):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def _fit(pil, w, h):
    from PIL import Image
    im = pil.copy()
    im.thumbnail((w, h))
    canvas = Image.new("RGB", (w, h), (24, 24, 28))
    canvas.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return canvas


def _to_pil(bgr):
    from PIL import Image
    return Image.fromarray(bgr[..., ::-1])


def _palette_strip(draw, x, y, w, pal, font):
    bw = w // len(pal)
    for i, p in enumerate(pal):
        c = tuple(int(p["hex"][j:j + 2], 16) for j in (1, 3, 5))
        draw.rectangle([x + i * bw, y, x + (i + 1) * bw - 4, y + 70], fill=c)
        draw.text((x + i * bw + 4, y + 74), f"{p['hex']}\n{p['share_pct']:.1f}%", fill=(230, 230, 230), font=font)


def _rows_single(a):
    r, s, t, d, at = a["resolution"], a["structure"], a["tone"], a["depth"], a["attention"]
    rows = [f"해상도 {r['width']}x{r['height']} ({r['aspect_ratio']}, {r['orientation']})",
            f"선명도 Laplacian {r['laplacian_var']} [{r['sharpness_label']}]",
            f"엣지 밀도 {s['edge_density']} · 중앙1/3 {s['center_third_edge_share']} · {s['composition_hint']}"]
    if "skipped" in d:
        rows.append("깊이: 건너뜀(--no-depth)")
    else:
        rows += [f"깊이 전/중/원 {d['foreground_share']*100:.0f}/{d['midground_share']*100:.0f}/{d['background_share']*100:.0f}%  σ{d['depth_std']} [{d['layering_label']}]"]
    rows += [f"채도 {t['saturation_mean']}±{t['saturation_std']} · 명도 {t['value_mean']}±{t['value_std']}",
             f"과노출 {t['overexposed_ratio']*100:.1f}% · 암부 {t['underexposed_ratio']*100:.1f}%",
             f"대비 중심 {at['contrast_centroid_xy']} · 밝기 중심 {at['brightness_centroid_xy']}"]
    return rows


def make_board_single(img, a, depth, title):
    from PIL import Image, ImageDraw
    W, H, P = 1920, 1080, 20
    board = Image.new("RGB", (W, H), (16, 16, 20))
    dr = ImageDraw.Draw(board)
    dr.text((P, 10), f"visual_analyzer · {title}", fill=(255, 255, 255), font=_font(30))
    pw, ph = (W - 3 * P) // 2, 520
    board.paste(_fit(_to_pil(img), pw, ph), (P, 60))
    if depth is not None:
        board.paste(_fit(_to_pil(depth_heatmap(depth)), pw, ph), (2 * P + pw, 60))
        dr.text((2 * P + pw + 8, 66), "depth (밝을수록 가까움)", fill=(255, 255, 255), font=_font(20))
    f = _font(24)
    y = 60 + ph + 20
    dr.text((P, y), "5색 팔레트", fill=(255, 220, 120), font=f)
    _palette_strip(dr, P, y + 34, 900, a["palette"], _font(18))
    for i, line in enumerate(_rows_single(a)):
        dr.text((960, y + i * 34), line, fill=(235, 235, 235), font=_font(22))
    return board


def make_board_compare(ref, cand, ra, ca, rd, cd, cmp, title):
    from PIL import Image, ImageDraw
    W, H, P = 2560, 1080, 16
    board = Image.new("RGB", (W, H), (16, 16, 20))
    dr = ImageDraw.Draw(board)
    dr.text((P, 8), f"visual_analyzer 비교 · {title}", fill=(255, 255, 255), font=_font(30))
    pw, ph = (W - 5 * P) // 4, 560
    heads = ["원작(ref)", "내 샷(cand)", "깊이 ref | cand", "팔레트 / 수치 차이"]
    for i, h in enumerate(heads):
        dr.text((P + i * (pw + P), 48), h, fill=(255, 220, 120), font=_font(22))
    board.paste(_fit(_to_pil(ref), pw, ph), (P, 80))
    board.paste(_fit(_to_pil(cand), pw, ph), (2 * P + pw, 80))
    x3 = 3 * P + 2 * pw
    if rd is not None and cd is not None:
        half = pw // 2 - 4
        board.paste(_fit(_to_pil(depth_heatmap(rd)), half, ph // 2 + 60), (x3, 80))
        board.paste(_fit(_to_pil(depth_heatmap(cd)), half, ph // 2 + 60), (x3 + half + 8, 80))
        import cv2
        import numpy as np
        cdr = cv2.resize(cd, (rd.shape[1], rd.shape[0]), interpolation=cv2.INTER_AREA)
        diff = cv2.applyColorMap((np.abs(rd - cdr) * 255).clip(0, 255).astype("uint8"), cv2.COLORMAP_MAGMA)
        board.paste(_fit(_to_pil(diff), pw, ph // 2 - 80), (x3, 80 + ph // 2 + 70))
        dr.text((x3 + 6, 80 + ph // 2 + 74), "|depth 차이|", fill=(255, 255, 255), font=_font(18))
    else:
        dr.text((x3, 90), "깊이 건너뜀", fill=(200, 200, 200), font=_font(22))
    x4 = 4 * P + 3 * pw
    f = _font(18)
    dr.text((x4, 80), "ref", fill=(255, 255, 255), font=f)
    _palette_strip(dr, x4, 104, pw, ra["palette"], _font(15))
    dr.text((x4, 220), "cand", fill=(255, 255, 255), font=f)
    _palette_strip(dr, x4, 244, pw, ca["palette"], _font(15))
    rows = [f"SSIM  {cmp['ssim']}", f"팔레트 ΔE2000  {cmp['palette_delta_e2000']}",
            f"평균색 ΔE2000  {cmp['mean_color_delta_e2000']}",
            f"채도 차 {cmp['saturation_diff']:+} · 명도 차 {cmp['value_diff']:+}",
            f"선명도비 {cmp['sharpness_ratio_cand_over_ref']}",
            f"엣지밀도 차 {cmp['edge_density_diff']:+}"]
    if "depth_mae" in cmp:
        rows += [f"깊이 MAE {cmp['depth_mae']} · 상관 {cmp['depth_corr']}",
                 "전/중/원 차 " + "/".join(f"{v*100:+.0f}" for v in cmp["depth_layer_diff"].values()) + "%p"]
    for i, line in enumerate(rows):
        dr.text((x4, 400 + i * 32), line, fill=(235, 235, 235), font=_font(20))
    # 하단: 양쪽 요약표
    y = 80 + ph + 30
    for k, (lab, a_) in enumerate((("ref", ra), ("cand", ca))):
        dr.text((P, y + k * 190), f"[{lab}]", fill=(255, 220, 120), font=_font(22))
        for i, line in enumerate(_rows_single(a_)):
            dr.text((P + 90, y + k * 190 + i * 26), line, fill=(220, 220, 220), font=_font(18))
    return board


# ───────────────────────── CLI ─────────────────────────
def run_single(path, out_dir, name=None, depth=True, depth_python=None, depth_model=None, crop=None):
    img = crop_xywh(load_bgr(path), crop)
    a, d = analyze_image(img, depth, depth_python, depth_model)
    name = name or Path(path).stem
    out = Path(out_dir)
    a["source"] = str(path)
    a["crop_xywh"] = crop
    a["caption_3lines"] = caption_3lines(a)
    board = make_board_single(img, a, d, name)
    save_png(out / f"{name}_board.png", board)
    (out / f"{name}_analysis.json").write_text(json.dumps(a, ensure_ascii=False, indent=2), encoding="utf-8")
    return a, out / f"{name}_board.png"


def run_compare(ref_path, cand_path, out_dir, name=None, depth=True, depth_python=None, depth_model=None,
                ref_crop=None, cand_crop=None):
    ref, cand = crop_xywh(load_bgr(ref_path), ref_crop), crop_xywh(load_bgr(cand_path), cand_crop)
    ra, rd = analyze_image(ref, depth, depth_python, depth_model)
    ca, cd = analyze_image(cand, depth, depth_python, depth_model)
    cmp = compare(ra, ca, ref, cand, rd, cd)
    name = name or f"{Path(ref_path).stem}_vs_{Path(cand_path).stem}"
    out = Path(out_dir)
    res = {"ref": ra, "cand": ca, "compare": cmp, "ref_crop_xywh": ref_crop, "cand_crop_xywh": cand_crop, "ref_path": str(ref_path), "cand_path": str(cand_path)}
    save_png(out / f"{name}_compare.png", make_board_compare(ref, cand, ra, ca, rd, cd, cmp, name))
    (out / f"{name}_compare.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return res, out / f"{name}_compare.png"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--_depth-worker":  # torch 전용 하위 프로세스
        _depth_worker(argv[1], argv[2], argv[3])
        return 0
    ap = argparse.ArgumentParser(description="화면 초기 분석 전략 툴 (0원 오픈소스)")
    ap.add_argument("--input", help="초기 분석 모드: 참조 이미지")
    ap.add_argument("--ref", help="비교 모드: 원작 이미지")
    ap.add_argument("--cand", help="비교 모드: 내 샷")
    ap.add_argument("--out-dir", default=str(Path("D:/shorts_preview/visual_analyzer")))
    ap.add_argument("--name")
    ap.add_argument("--crop", help="x,y,w,h — 입력/ref 영역만 분석(레터박스·UI 제거)")
    ap.add_argument("--cand-crop", help="x,y,w,h — cand 영역")
    ap.add_argument("--no-depth", action="store_true", help="깊이 분석을 명시적으로 건너뜀(대체 아님)")
    ap.add_argument("--depth-python")
    ap.add_argument("--depth-model")
    a = ap.parse_args(argv)
    try:
        if a.input:
            res, board = run_single(a.input, a.out_dir, a.name, not a.no_depth, a.depth_python, a.depth_model, a.crop)
            print(res["caption_3lines"])
        elif a.ref and a.cand:
            res, board = run_compare(a.ref, a.cand, a.out_dir, a.name, not a.no_depth, a.depth_python, a.depth_model, a.crop, a.cand_crop)
            print(json.dumps(res["compare"], ensure_ascii=False))
        else:
            ap.error("--input 또는 --ref + --cand 필요")
    except DepthUnavailable as e:
        print(f"[DEPTH_UNAVAILABLE] 중단(대체 안 함): {e}", file=sys.stderr)
        return 3
    print("board:", board)
    return 0


if __name__ == "__main__":
    sys.exit(main())
