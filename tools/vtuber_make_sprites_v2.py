"""Gemini 입 모양 시트(vtuber_mouth_sheet_v1.png) -> assets/vtuber/ 스프라이트 4장 (480x690 투명 PNG).
닫힘 패널=기준 프레임. 반쯤/크게는 패널 2·3 을 눈·안경 기준으로 정렬한 뒤 입 주변만 feather 합성(--mode patch)
하거나 통째로 사용(--mode whole). 눈 감은 프레임은 기준 프레임에 눈꺼풀 합성.
실행: python tools/vtuber_make_sprites_v2.py [--mode patch|whole] [--out DIR] [--debug]"""
import argparse, json, sys
from pathlib import Path
import numpy as np
import cv2
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SHEET = Path(r"G:\내 드라이브\shorts-queue\vtuber_mouth_sheet_v1.png")
PW, PH_TEXT = 400, 830          # 패널 폭 / 하단 글자 시작 직전 y(글자는 y>=834)
OUT_W, OUT_H = 480, 690
CROP_H = 575                    # 패널 폭 400 -> 480 (x1.2), 높이 690/1.2=575
SC = OUT_W / PW


def key_panel(rgb: np.ndarray) -> np.ndarray:
    """#00FF00 크로마키 + despill -> RGBA(float 계산 후 uint8)."""
    f = rgb.astype(np.float32)
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    spill = g - np.maximum(r, b)                      # 초록 우세도
    alpha = 1.0 - np.clip((spill - 25) / 70.0, 0, 1)  # 25 이하=완전 불투명, 95 이상=투명
    # 반투명 가장자리 despill: g 를 r,b 최대값 이하로 눌러 녹색 번짐 제거
    lim = np.maximum(r, b) + 4
    g2 = np.where(alpha < 1.0, np.minimum(g, lim), g)
    g2 = np.minimum(g2, np.maximum(r, b) + 12)        # 전체 약한 despill(안경 렌즈·피부는 영향 거의 없음)
    out = np.dstack([r, g2, b, alpha * 255])
    # 잔여 섬(초록 배경 속 작은 점) 제거 + 1px 침식으로 초록 테두리 줄이기
    a8 = out[..., 3].astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats((a8 > 128).astype(np.uint8), connectivity=4)
    keep = np.zeros(n, bool)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] > 3000
    a8 = np.where(keep[lab], a8, 0).astype(np.uint8)
    # 가장자리 4px 안쪽은 강한 despill(g<=평균(r,b)) + 알파 1px 침식으로 올리브색 테두리 제거
    ring = cv2.dilate((a8 == 0).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    out[..., 1] = np.where(ring, np.minimum(out[..., 1], (out[..., 0] + out[..., 2]) / 2 + 2), out[..., 1])
    a8 = cv2.erode(a8, np.ones((3, 3), np.uint8))
    a8 = cv2.GaussianBlur(a8, (0, 0), 0.6)
    out[..., 3] = a8
    return np.clip(out, 0, 255).astype(np.uint8)


def load_panels(sheet: Path):
    im = Image.open(sheet).convert("RGB")
    if im.size != (1200, 896):
        raise SystemExit(f"시트 크기가 예상(1200x896)과 다름: {im.size}")
    a = np.array(im)
    return [a[:PH_TEXT, i * PW:(i + 1) * PW] for i in range(3)]   # 글자 영역(y>=834) 제외


FACE = (60, 110, 340, 330)      # x0,y0,x1,y1 정렬에 쓰는 얼굴(안경·눈·머리 앞쪽) 영역
MOUTH_BOX = (150, 255, 255, 345)  # 입 합성 영역(코 아래~턱 위) — 패널 좌표 (x0,y0,x1,y1)


def align(ref_rgb: np.ndarray, mov_rgb: np.ndarray) -> np.ndarray:
    """mov 를 ref 에 맞추는 2x3 어파인(스케일+이동, 회전 없음=MOTION_TRANSLATION 대신 EUCLIDEAN 아님) — 안경·눈 영역 기준, 입 제외."""
    g1 = cv2.cvtColor(ref_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    g2 = cv2.cvtColor(mov_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    # 안경·눈·눈썹 밴드만 사용 (y 150~300), 머리카락 제외하고 얼굴 중앙
    mask = np.zeros(g1.shape, np.uint8)
    mask[165:285, 95:320] = 255
    g1b, g2b = cv2.GaussianBlur(g1, (0, 0), 1.5), cv2.GaussianBlur(g2, (0, 0), 1.5)
    best = None
    # 스케일+이동만 허용: 매개변수 s,tx,ty 를 ECC(AFFINE)로 풀고 회전/전단은 무시하지 않고 결과 보고
    warp = np.eye(2, 3, dtype=np.float32)
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 400, 1e-7)
    cc, warp = cv2.findTransformECC(g1b, g2b, warp, cv2.MOTION_AFFINE, crit, mask, 5)
    return warp, cc


def warp_rgba(rgba: np.ndarray, warp) -> np.ndarray:
    h, w = rgba.shape[:2]
    return cv2.warpAffine(rgba, warp, (w, h), flags=cv2.INTER_LANCZOS4 + cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_REPLICATE)


def feather_mask(shape, box, feather=14):
    m = np.zeros(shape[:2], np.float32)
    x0, y0, x1, y1 = box
    # 타원형 마스크: 입 영역 중심, 가장자리 가우시안 페더
    cv2.ellipse(m, ((x0 + x1) / 2, (y0 + y1) / 2), ((x1 - x0) / 2, (y1 - y0) / 2), 0, 0, 360, 1.0, -1)
    return cv2.GaussianBlur(m, (0, 0), feather / 2)


def to_sprite(rgba: np.ndarray) -> Image.Image:
    """패널(400x830 RGBA) -> 480x690: x1.2 확대 후 위 575 행만, 하단·좌우 하단부 페더."""
    im = Image.fromarray(rgba, "RGBA")
    big = im.resize((OUT_W, int(round(PH_TEXT * SC))), Image.LANCZOS).crop((0, 0, OUT_W, OUT_H))
    a = np.array(big).astype(np.float32)
    ys = np.arange(OUT_H, dtype=np.float32)[:, None]
    a[..., 3] *= np.clip((OUT_H - ys) / 60.0, 0, 1)          # 하단 60px 투명 페더
    return Image.fromarray(a.astype(np.uint8), "RGBA")


MOUTH_C, MOUTH_R = (205.0, 328.0), (54.0, 36.0)
EYE_L = ((153.0, 241.0), 29, 14)
EYE_R = ((264.0, 235.0), 30, 14)


def make_mouth(base_rgba, aligned_rgb, feather=10, c=MOUTH_C, r=MOUTH_R):
    m = np.zeros(base_rgba.shape[:2], np.float32)
    cv2.ellipse(m, (int(c[0] * 8), int(c[1] * 8)), (int(r[0] * 8), int(r[1] * 8)), 0, 0, 360, 1.0, -1, shift=3)
    m = cv2.GaussianBlur(m, (0, 0), feather / 2)[..., None]
    out = base_rgba.copy().astype(np.float32)
    out[..., :3] = out[..., :3] * (1 - m) + aligned_rgb.astype(np.float32) * m
    return np.clip(out, 0, 255).astype(np.uint8)


def make_eyes_closed(base_rgba):
    """눈동자·흰자 영역을 렌즈 안 피부색(눈 아래 샘플)으로 덮고 감은 눈 선(∪)을 그린다.
    4배 캔버스에서 그린 뒤 '눈 주변 소프트 마스크' 안에서만 원본과 섞는다(머리·안경테 불변)."""
    from PIL import ImageDraw
    SS = 4
    x0, y0, x1, y1 = 100, 200, 320, 280
    w, h = (x1 - x0) * SS, (y1 - y0) * SS
    orig = Image.fromarray(base_rgba[y0:y1, x0:x1, :3])
    big = orig.resize((w, h), Image.LANCZOS)
    d = ImageDraw.Draw(big, "RGBA")
    ink = (62, 42, 46, 255)
    zone = Image.new("L", (w, h), 0)
    zd = ImageDraw.Draw(zone)
    T = lambda x, y: ((x - x0) * SS, (y - y0) * SS)
    for (cx, cy), rx, ry in (EYE_L, EYE_R):
        patch = base_rgba[int(cy + 15):int(cy + 20), int(cx - 8):int(cx + 9), :3].reshape(-1, 3)
        sk = tuple(int(v) for v in np.median(patch, axis=0)) + (255,)
        d.ellipse([*T(cx - rx, cy - ry + 1), *T(cx + rx, cy + ry)], fill=sk)
        zd.ellipse([*T(cx - rx - 3, cy - ry - 2), *T(cx + rx + 3, cy + ry + 3)], fill=255)
    for (cx, cy), rx, ry in (EYE_L, EYE_R):
        pts = [T(cx - rx + 2 + (i / 30) * (2 * rx - 4), cy - 2 + 4.5 * np.sin(np.pi * i / 30)) for i in range(31)]
        d.line(pts, fill=ink, width=int(2.4 * SS), joint="curve")
        for ex, sg in ((cx - rx + 2, -1), (cx + rx - 2, 1)):
            d.line([T(ex, cy - 2), T(ex + sg * 4, cy - 5)], fill=ink, width=int(1.8 * SS))
    small = np.array(big.resize((x1 - x0, y1 - y0), Image.LANCZOS)).astype(np.float32)
    zm = cv2.GaussianBlur(np.array(zone.resize((x1 - x0, y1 - y0), Image.LANCZOS)).astype(np.float32) / 255.0, (0, 0), 1.6)[..., None]
    out = base_rgba.copy()
    cur = out[y0:y1, x0:x1, :3].astype(np.float32)
    out[y0:y1, x0:x1, :3] = np.clip(small * zm + cur * (1 - zm), 0, 255).astype(np.uint8)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", default=str(SHEET))
    ap.add_argument("--out", default=str(ROOT / "assets" / "vtuber"))
    ap.add_argument("--mode", choices=["patch", "whole"], default="patch")
    ap.add_argument("--debug", default=None, help="디버그 PNG 저장 폴더")
    a = ap.parse_args(argv)
    sheet = Path(a.sheet)
    if not sheet.exists():
        raise SystemExit(f"시트를 읽을 수 없음: {sheet}")
    P = load_panels(sheet)
    K = [key_panel(p) for p in P]
    base = K[0]
    sp = {"mouth_closed": base}
    for name, i in (("mouth_half", 1), ("mouth_open", 2)):
        w, cc = align(P[0], P[i])
        print(name, "ECC", round(float(cc), 4), "warp", np.round(w, 4).tolist())
        if a.mode == "patch":
            al = cv2.warpAffine(P[i], w, (PW, PH_TEXT), flags=cv2.INTER_LANCZOS4 + cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
            sp[name] = make_mouth(base, al)
        else:
            sp[name] = warp_rgba(K[i], w)
    sp["eyes_closed"] = make_eyes_closed(base)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for k, arr in sp.items():
        im = to_sprite(arr)
        im.save(out / f"{k}.png")
        print(k, im.size, im.getbbox())
    (out / "sprites.json").write_text(json.dumps({"source": "vtuber_mouth_sheet_v1.png", "mode": a.mode, "size": [OUT_W, OUT_H]}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
