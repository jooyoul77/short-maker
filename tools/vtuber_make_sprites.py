"""vtuber_base.jpg -> 배경 투명 상반신 + 4장 스프라이트(assets/vtuber/). 실행: python tools/vtuber_make_sprites.py [--src 경로]"""
import argparse, json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "vtuber"
SRC = Path(r"G:\내 드라이브\shorts-queue\vtuber_base.jpg")


def cutout(src: Path) -> Image.Image:
    from rembg import remove, new_session
    im = Image.open(src).convert("RGB")
    # 인물 영역만 남기기 위해 좌측 글씨·책상 서류·우측 모니터는 마스크 후 제거
    out = remove(im, session=new_session("isnet-anime"), alpha_matting=False)
    return out


CROP = (455, 15, 935, 705)          # 인물(상반신+태블릿)만 남기는 상자 (x0,y0,x1,y1) — 4장 모두 같은 크기
SS = 4                               # 얼굴 보정은 4배 확대 캔버스에서 그린 뒤 축소(계단 현상 방지)
# 원본(1408x768) 좌표
MOUTH = (708.5, 262.0)
EYES = [((660.0, 193.0), 21, 12), ((752.0, 190.0), 22, 14)]


def clean(rgba: Image.Image) -> Image.Image:
    """의자·책상·서류·잔여 번짐 제거 + 하단 페더."""
    from scipy import ndimage
    a = np.array(rgba)
    al = a[:, :, 3].astype(np.float32)
    # 의자(인물 왼쪽 뒤) 다각형 지우기
    m = Image.new("L", rgba.size, 255)
    d = ImageDraw.Draw(m)
    d.polygon([(430, 370), (524, 380), (516, 450), (500, 520), (481, 600), (478, 660), (430, 720)], fill=0)
    d.polygon([(880, 690), (1100, 690), (1100, 768), (880, 768)], fill=0)      # 오른쪽 아래 의자 팔걸이
    al = np.minimum(al, np.array(m, np.float32))
    al[al < 40] = 0                                                           # 어두운 잔여 번짐
    rgb = a[:, :, :3].astype(np.float32)                                      # 머리 틈 사이 하늘(흰·청백) 제거
    mx, mn = rgb.max(2), rgb.min(2)
    sky = (mx > 165) & ((mx - mn) < 55)
    yy, xx = np.mgrid[0:al.shape[0], 0:al.shape[1]]
    sky &= (yy < 300) & ((xx < 600) | (xx > 800))
    al[sky] = 0
    mask = al > 128
    lab, n = ndimage.label(mask)
    if n > 1:                                                                 # 3000px 미만 잔여물 제거(태블릿·팔은 유지)
        sizes = ndimage.sum(mask, lab, range(1, n + 1))
        mask = np.isin(lab, [i + 1 for i, z in enumerate(sizes) if z >= 3000])
    mask = ndimage.binary_fill_holes(mask)
    mask = ndimage.binary_dilation(mask, iterations=1)
    soft = ndimage.gaussian_filter(mask.astype(np.float32), 0.8)
    # 하단(책상 위) 페더: y 660~700 선형 투명
    ys = np.arange(al.shape[0], dtype=np.float32)[:, None]
    fade = np.clip((700 - ys) / 40.0, 0, 1)
    a[:, :, 3] = (soft * fade * 255).astype(np.uint8)
    return Image.fromarray(a)


def _face_layer(base: Image.Image, draw_fn) -> Image.Image:
    """얼굴 영역(원본 좌표 bx)을 SS배 확대 → draw_fn(ImageDraw, to_ss) → 축소 → 원위치 합성."""
    bx = (600, 150, 820, 300)
    reg = base.crop(bx)
    big = reg.resize((reg.width * SS, reg.height * SS), Image.LANCZOS)
    d = ImageDraw.Draw(big, "RGBA")
    draw_fn(d, lambda x, y: ((x - bx[0]) * SS, (y - bx[1]) * SS), big)
    small = big.resize(reg.size, Image.LANCZOS)
    out = base.copy()
    out.paste(small, bx[:2])          # 얼굴 영역은 전부 불투명이라 alpha 그대로 유지됨
    return out


def _inpaint(base, polys_fn):
    """얼굴 영역에서 마스크(원본 좌표 도형)를 cv2.inpaint 로 주변 피부색에 맞춰 메운다."""
    import cv2
    bx = (600, 150, 820, 300)
    reg = np.array(base.crop(bx).convert("RGB").resize(((bx[2] - bx[0]) * SS, (bx[3] - bx[1]) * SS), Image.LANCZOS))
    m = Image.new("L", (reg.shape[1], reg.shape[0]), 0)
    polys_fn(ImageDraw.Draw(m), lambda x, y: ((x - bx[0]) * SS, (y - bx[1]) * SS))
    m = np.array(m)
    m = cv2.dilate(m, np.ones((3, 3), np.uint8))
    out = cv2.inpaint(reg, m, 6, cv2.INPAINT_TELEA)
    out = cv2.GaussianBlur(out, (0, 0), 1.2 * SS / 4)
    soft = cv2.GaussianBlur(m, (0, 0), 2.0 * SS / 4)[:, :, None] / 255.0
    blend = (out * soft + reg * (1 - soft)).astype(np.uint8)
    small = Image.fromarray(blend).resize((bx[2] - bx[0], bx[3] - bx[1]), Image.LANCZOS)
    res = base.copy()
    a = res.crop(bx).split()[3]
    rgb = small.convert("RGBA")
    rgb.putalpha(a)
    res.paste(rgb, bx[:2])
    return res


def _skin(base, x, y):
    px = base.getpixel((int(x), int(y)))
    return px[:3]


def make_open(base, level):
    """level 0=닫음, 2=크게 열림. (1=반 열림은 원본)"""
    lip = (214, 130, 124)
    cx, cy = MOUTH

    def hole(d, T):
        x0, y0 = T(cx - 30, cy - 9); x1, y1 = T(cx + 30, cy + 13)
        d.ellipse([x0, y0, x1, y1], fill=255)
    base = _inpaint(base, hole)                          # 원래 입(미소+치아) 지우기 → 피부 복원

    def fn(d, T, big):
        if level == 0:                                   # 닫힌 입꼬리 올린 미소
            pts = [T(cx - 27 + i * 54 / 20, cy - 2 + 4.2 * np.sin(np.pi * i / 20) - 2.2 * abs(i - 10) / 10 + 1.8) for i in range(21)]
            d.line(pts, fill=(150, 78, 78, 255), width=int(1.6 * SS), joint="curve")
            pts2 = [(x, y + 1.2 * SS) for x, y in pts[4:17]]
            d.line(pts2, fill=lip + (200,), width=int(2.4 * SS))
        else:                                            # 크게 열림: 짙은 입속 + 윗니 + 혀
            w, h = 21, 11
            x0, y0 = T(cx - w, cy - h * .45); x1, y1 = T(cx + w, cy + h * 1.15)
            d.ellipse([x0, y0, x1, y1], fill=(112, 38, 44, 255), outline=(150, 78, 78, 255), width=int(1.3 * SS))
            tx0, ty0 = T(cx - w * .55, cy + h * .45); tx1, ty1 = T(cx + w * .55, cy + h * 1.1)
            d.ellipse([tx0, ty0, tx1, ty1], fill=(226, 120, 118, 255))
            d.chord([*T(cx - w * .72, cy - h * .42), *T(cx + w * .72, cy + h * .35)], 0, 180, fill=(250, 248, 246, 255))
            d.arc([x0, y0, x1, y1], 200, 340, fill=(180, 100, 100, 255), width=int(1.6 * SS))
    return _face_layer(base, fn)


def make_eyes_closed(base):
    """눈 영역을 렌즈 안 피부색(눈 아래 볼 샘플)으로 부드럽게 덮고 감은 눈 선을 그린다."""
    def fn(d, T, big):
        for (cx, cy), rx, ry in EYES:
            sk = tuple(int(v) for v in np.median(np.array([base.getpixel((int(cx + dx), int(cy + 17 + dy)))[:3]
                                                          for dx in range(-8, 9, 4) for dy in range(0, 5)]), axis=0)) + (255,)
            x0, y0 = T(cx - rx, cy - ry - 3); x1, y1 = T(cx + rx, cy + ry)
            d.ellipse([x0, y0, x1, y1], fill=sk)
        # 부드러운 가장자리: 이후 face_layer 단계에서 축소되며 약간 번짐 + 아래 감은 눈 선
        for (cx, cy), rx, ry in EYES:
            pts = [T(cx - rx + 1 + i * (2 * rx - 2) / 24, cy + 1.5 + 4.2 * np.sin(np.pi * i / 24)) for i in range(25)]
            d.line(pts, fill=(70, 44, 44, 255), width=int(2.2 * SS), joint="curve")
            for sgn, ex in ((-1, cx - rx + 1), (1, cx + rx - 1)):          # 눈꼬리 속눈썹 살짝
                d.line([T(ex, cy + 1.5), T(ex + sgn * 3, cy - 0.5)], fill=(70, 44, 44, 255), width=int(1.6 * SS))
    return _face_layer(base, fn)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(SRC))
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    base = clean(cutout(Path(a.src)))
    sp = {
        "mouth_half": base,
        "mouth_closed": make_open(base, 0),
        "mouth_open": make_open(base, 2),
    }
    sp["eyes_closed"] = make_eyes_closed(sp["mouth_closed"])   # 눈 깜빡임 = 입 닫은 상태 기준
    meta = {"crop_from_source": CROP, "size": None}
    for k, im in sp.items():
        c = im.crop(CROP)
        c.save(OUT / f"{k}.png")
        meta["size"] = list(c.size)
        print(k, c.size, c.getbbox())
    (OUT / "sprites.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
