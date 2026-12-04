"""Phase 52: 로컬 35mm 필름 후보정 (작업 지시서 #45).

AI 이미지 1장에 실제 필름 카메라 느낌 3종을 0.5초 안에 얹는다 (GPU·네트워크 불필요, OpenCV+numpy).
  a) 할레이션: 밝은 영역만 뽑아 가우시안 블러 + 오렌지-레드 틴트 → Screen 블렌딩(기본 12% × strength 비율)
  b) 필름 S-커브 + 블랙 리프트(어두운 구석 디테일 보존) + 따뜻한 코닥 톤
  c) 미세 그레인(밝기 의존) + 엣지 선명도 유지(그레인 전 약한 언샤프)

  from ai_gateway.postprocess import apply_film_finish, get_ffmpeg_film_filter
  apply_film_finish("in.png", "out.png", strength=0.6)
  ffmpeg -i wan.mp4 -vf "<get_ffmpeg_film_filter()>" -c:a copy out.mp4   # 영상(Wan 2.2) 용
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np

HALATION_MIX = 0.12          # strength=0.6 기준 Screen 블렌딩 비율 12%
HALATION_THRESHOLD = 0.78    # 이 밝기(0~1) 이상만 빛 번짐 대상
HALATION_TINT = (1.0, 0.42, 0.18)   # RGB, 오렌지-레드
BLACK_LIFT = 0.035           # 섀도우 바닥을 3.5% 들어 올려 검정이 뭉개지지 않게
GRAIN_SIGMA = 0.022          # 그레인 표준편차(0~1 스케일, strength=0.6 기준)


def _s_curve(x: np.ndarray, amount: float) -> np.ndarray:
    """0~1 입력에 부드러운 필름 S-커브(smoothstep 혼합) + 블랙 리프트."""
    smooth = x * x * (3.0 - 2.0 * x)
    y = x + (smooth - x) * amount
    lift = BLACK_LIFT * amount / 0.6
    return lift + y * (1.0 - lift)


def film_finish_array(rgb: np.ndarray, strength: float = 0.6, seed: int = 52) -> np.ndarray:
    """uint8 RGB(H,W,3) → 필름 후보정된 uint8 RGB. strength 0 이면 원본 그대로."""
    import cv2

    s = float(np.clip(strength, 0.0, 1.0))
    if s == 0.0:
        return rgb.copy()
    k = s / 0.6                                   # 기본값(0.6) 대비 배율
    img = rgb.astype(np.float32) / 255.0
    h, w = img.shape[:2]

    # c-1) 엣지 선명도 유지: 그레인·블러 전에 약한 언샤프로 윤곽 보강
    soft = cv2.GaussianBlur(img, (0, 0), 1.2)
    img = np.clip(img + (img - soft) * 0.35 * k, 0.0, 1.0)

    # a) 할레이션
    luma = img @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    mask = np.clip((luma - HALATION_THRESHOLD) / (1.0 - HALATION_THRESHOLD), 0.0, 1.0)
    sigma = max(h, w) * 0.012
    glow = cv2.GaussianBlur(mask, (0, 0), sigma)
    glow = np.clip(glow / max(float(glow.max()), 1e-6), 0.0, 1.0)[..., None] * np.array(HALATION_TINT, np.float32)
    screen = 1.0 - (1.0 - img) * (1.0 - glow)
    mix = HALATION_MIX * k
    img = img * (1.0 - mix) + screen * mix

    # b) S-커브 + 블랙 리프트 + 코닥 웜 톤 (하이라이트 노랑·주황, 섀도우는 살짝 청록 억제)
    img = _s_curve(img, 0.6 * k)
    warm_hi = np.array([1.035, 1.005, 0.94], np.float32)
    warm_lo = np.array([1.0, 0.995, 0.985], np.float32)
    lum = (img @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
    gain = warm_lo + (warm_hi - warm_lo) * lum
    img = img * (1.0 + (gain - 1.0) * k)
    gray = lum
    img = gray + (img - gray) * (1.0 - 0.06 * k)   # 필름 특유의 살짝 낮은 채도

    # c-2) 미세 그레인: 중간 톤에서 가장 강하고 아주 밝거나 어두운 곳은 약하게
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal((h, w), dtype=np.float32)
    noise = cv2.GaussianBlur(noise, (0, 0), 0.6)   # 디지털 노이즈가 아닌 은염 입자 크기로
    noise /= max(float(noise.std()), 1e-6)
    lum = img @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    weight = 0.35 + 0.65 * (4.0 * lum * (1.0 - lum))
    img = img + (noise * weight * GRAIN_SIGMA * k)[..., None]

    return (np.clip(img, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)


def apply_film_finish(image_path, out_path, strength: float = 0.6, seed: int = 52) -> dict:
    """이미지 파일에 필름 후보정을 적용해 저장. 소요 시간(ms)·크기를 돌려준다."""
    from PIL import Image

    t0 = time.perf_counter()
    src, dst = Path(image_path), Path(out_path)
    rgb = np.asarray(Image.open(src).convert("RGB"))
    t1 = time.perf_counter()
    out = film_finish_array(rgb, strength=strength, seed=seed)
    t2 = time.perf_counter()
    dst.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out).save(dst)
    return {"ok": True, "input": str(src), "output": str(dst), "strength": strength,
            "size": f"{rgb.shape[1]}x{rgb.shape[0]}", "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
            "process_ms": round((t2 - t1) * 1000, 1),   # 파일 읽기·PNG 저장 제외 순수 보정 시간
            "steps": ["halation", "s_curve_black_lift", "kodak_warm", "grain_edge_keep"]}


def get_ffmpeg_film_filter(strength: float = 0.6) -> str:
    """영상(Wan 2.2 등)용 FFmpeg -vf 문자열: 언샤프 → 커브(S·블랙 리프트·웜) → eq(채도) → 시간 그레인.

    할레이션은 영상에선 split/gblur/blend 로 근사한다 (밝은 영역만 번지게 lutyuv 로 하이라이트 추출).
    """
    k = max(0.0, min(1.0, float(strength))) / 0.6
    lift = round(BLACK_LIFT * k, 3)
    lo, hi = round(0.25 - 0.03 * k, 3), round(0.75 + 0.03 * k, 3)
    curve = f"0/{lift} 0.25/{lo} 0.75/{hi} 1/1"
    r_hi, b_hi = round(min(1.0, 0.75 + 0.05 * k), 3), round(0.75 + 0.01 * k - 0.05 * k, 3)
    thr = int(HALATION_THRESHOLD * 255)
    mix = round(HALATION_MIX * k, 3)
    noise = max(1, int(round(6 * k)))
    return (
        f"unsharp=5:5:{round(0.35 * k, 2)}:5:5:0,"
        f"format=gbrp,split[base][hl];"
        f"[hl]lutrgb=r='if(gte(val,{thr}),val,0)':g='if(gte(val,{thr}),val*0.42,0)'"
        f":b='if(gte(val,{thr}),val*0.18,0)',gblur=sigma=12[glow];"
        f"[base][glow]blend=all_mode=screen:all_opacity={mix},"
        f"curves=master='{curve}':red='0/0 0.75/{r_hi} 1/1':blue='0/0 0.75/{b_hi} 1/0.96',"
        f"eq=saturation={round(1 - 0.06 * k, 3)},"
        f"noise=alls={noise}:allf=t+u,format=yuv420p"
    )


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 3:
        print("사용법: python -m ai_gateway.postprocess in.png out.png [strength]")
        sys.exit(2)
    print(json.dumps(apply_film_finish(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 0.6),
                     ensure_ascii=False, indent=2))
