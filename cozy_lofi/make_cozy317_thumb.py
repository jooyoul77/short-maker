"""#317 숲길 시안 썸네일 1장 (1280x720, PIL). 글자는 영문 3단어(소문자 감성 문구는 6단어) 타이틀 한 줄뿐.

  studio\\.venv\\Scripts\\python.exe -m cozy_lofi.make_cozy317_thumb [--crop cx,cy,w] [--title "Silent Forest Path"] [--selftest]
  studio\\.venv\\Scripts\\python.exe -m cozy_lofi.make_cozy317_thumb --scene rain_attic            # 벤치마크 A안: 소문자 `rainy attic`
  studio\\.venv\\Scripts\\python.exe -m cozy_lofi.make_cozy317_thumb --scene rain_attic --print-scene   # 장면 프롬프트·시드(JSON)만 출력
  studio\\.venv\\Scripts\\python.exe -m cozy_lofi.make_cozy317_thumb --scene rain_attic --src 내그림.png --title "rain on glass" --lower

벤치마크 A안(2026-12-18) 반영
  · 썸네일 문구는 **소문자 2단어 감성 문구**(`rainy attic`) — 픽셀·복셀 계열 상위 채널의 공통 규칙.
  · 장면은 `rain_attic` 하나로 고정: `SCENES["rain_attic"]` 의 prompt·negative·seed 로 1920x1080 정지 이미지를 만들고
    (로컬 ComfyUI z_image_turbo, 1344x768 → 1920x1080), 그 이미지를 이 스크립트로 잘라 문구를 얹는다.
    I2V 로 8초 루프를 뽑을 때도 같은 이미지·같은 시드를 쓴다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "output"
SRC = OUT_DIR / "cozy315_concepts" / "cozy315_1_forest_z_image_turbo_09befb1e1c67_1920x1080.png"
OUT = OUT_DIR / "cozy317" / "cozy317_thumb.png"
TITLE = "Silent Forest Path"
CROP_W, CROP_CX, CROP_CY = 0.78, 0.42, 0.60     # 고양이(1920 좌표 x1065~1310,y750~885)가 크롭 안 오른쪽 아래 1/3 에 오도록(왼쪽 아래 타이틀과 겹치지 않게)
CAT_BBOX_SRC = (1065, 750, 1310, 885)            # 원본 1920x1080 좌표의 고양이 bbox (눈으로 확인한 값)
FONTS = [r"C:\Windows\Fonts\georgiab.ttf", r"C:\Windows\Fonts\seguisb.ttf",
         r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\malgunbd.ttf",
         # 리눅스·맥에서도 같은 크기로 보이게(테스트·미리보기)
         "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
TW, TH = 1280, 720
X, BASE_Y, MAX_W, START_PX, STROKE = 72, 720 - 96, 780, 88, 4
MAX_WORDS_TITLE = 3        # Title Case 기본값
MAX_WORDS_LOWER = 6        # 소문자 감성 문구는 조금 더 길어도 된다 (픽셀 계열 상위 채널도 4~6단어)

# ---------------------------------------------------------------- 장면(시안) 정의 — 프롬프트·시드까지 여기서 관리
STYLE_VOXEL = (
    "Blocky voxel 3D art, sandbox block-building game look: everything built from small cubes\n"
    "with soft bevels and chunky pixel-textured surfaces, painterly cinematic lighting, poetic\n"
    "quiet fantasy mood, deep atmospheric layers, cinematic 16:9 widescreen composition, a fixed\n"
    "camera view of one calm scene, softly out-of-focus background, no people, no hands, no text,\n"
    "no letters, no watermark, no logo."
)
SCENES = {
    "forest": {
        "title": "Silent Forest Path",
        "lower": False,
        "src": SRC,
        "out": OUT,
        "crop": (CROP_CX, CROP_CY, CROP_W),
        "cat_bbox": CAT_BBOX_SRC,
        "prompt": None,      # #315 `generate_cozy315_concepts.py --theme forest` 가 이미 만든다
        "negative": None,
        "seed": None,
    },
    # 벤치마크 A안 「비 오는 다락방 창가」 — 8시간 수면 편의 장면·썸네일 원본
    "rain_attic": {
        "title": "rainy attic",
        "lower": True,
        "src": OUT_DIR / "rain_attic" / "cozy_rain_attic.png",
        "out": OUT_DIR / "rain_attic" / "cozy_rain_attic_thumb.png",
        "crop": (0.50, 0.54, 0.80),
        "cat_bbox": None,    # 새로 그리는 장면이라 고양이 좌표를 미리 알 수 없다 — 겹침 검사는 생략
        "generate": {
            "backend": "comfyui",
            "model": "z_image_turbo",
            "size": [1344, 768],
            "seed": 318,
            "out_png": str(OUT_DIR / "rain_attic" / "cozy_rain_attic.png"),
        },
        "negative": "",
        "prompt": STYLE_VOXEL + "\n\n" + (
            "A rainy attic bedroom at night seen from one fixed point of view, the big window taking up\n"
            "about a third of the frame: rain streaks running down the glass in thin lines, drops beaded on\n"
            "the panes, a low heavy cloud bank and a faint wet blue town roof glow outside, cool blue-grey\n"
            "night beyond the window against warm amber lamplight inside. Inside: a sloped wooden attic\n"
            "ceiling with exposed beams, one small warm desk lamp on a low table, a low fireplace ember glow\n"
            "on the left wall, a bed with a thick quilt pushed back, a worn rug, a few stacked books and a\n"
            "mug, dust motes in the lamplight, raindrop shadows drifting slowly on the floor and on the\n"
            "blanket. In the middle foreground a small grey voxel cat sleeps curled on the quilt near the\n"
            "window, tail wrapped around its body, its flank slowly rising and falling. Warm orange inside,\n"
            "cold rain blue outside, everything else perfectly still, no candles blowing out, no curtains\n"
            "moving, no people."
        ),
    },
}


def crop_box(w: int, h: int, cx: float, cy: float, cw: float) -> tuple[int, int, int, int]:
    """16:9 크롭 (x0,y0,x1,y1). 중심 (cx,cy) 비율, 폭 비율 cw. 경계 안으로 clamp."""
    bw = min(w, round(cw * w))
    bh = min(h, round(bw * 9 / 16))
    bw = round(bh * 16 / 9)
    x0 = int(min(max(round(cx * w - bw / 2), 0), w - bw))
    y0 = int(min(max(round(cy * h - bh / 2), 0), h - bh))
    return x0, y0, x0 + bw, y0 + bh


def title_words(t: str, max_words: int = MAX_WORDS_TITLE) -> int:
    n = len(t.split())
    if n >= max_words + 1:
        raise ValueError(f"타이틀은 {max_words}단어 이하: {n}단어")
    return n


def scene_spec(name: str) -> dict:
    """--print-scene 용: 장면 프롬프트·네거티브·시드·크기·출력 경로를 한 덩어리로."""
    s = SCENES[name]
    return {"scene": name, "prompt": s["prompt"], "negative": s["negative"], "seed": (s.get("generate") or {}).get("seed"),
            "size": (s.get("generate") or {}).get("size"), "model": (s.get("generate") or {}).get("model"),
            "out_png": (s.get("generate") or {}).get("out_png"), "thumbnail_title": s["title"],
            "crop": list(s["crop"]),
            "next": ("로컬 ComfyUI 의 이미지 생성기에 이 prompt·negative·seed·size 를 그대로 넣어 1344x768 PNG 를 만들고, "
                     "1920x1080 으로 키운 뒤 `--scene rain_attic --src <png>` 로 썸네일을 뽑는다. "
                     "같은 이미지를 I2V 8초 루프의 입력으로 쓰면 화면과 썸네일이 같은 장면이 된다.")}


def _font(px: int) -> tuple[ImageFont.ImageFont, str]:
    for p in FONTS:
        try:
            return ImageFont.truetype(p, px), Path(p).name
        except OSError:
            continue
    try:                                   # PIL 10+: 기본 폰트도 크기 지정 가능
        return ImageFont.load_default(px), "default"
    except TypeError:                      # 구버전 PIL
        return ImageFont.load_default(), "default"


def fit_title(draw: ImageDraw.ImageDraw, text: str, max_w: int = MAX_W, start: int = START_PX):
    """textlength ≤ max_w 가 되도록 2px 씩 줄인다. (font, 폰트 파일명, px)"""
    px = start
    while True:
        f, name = _font(px)
        if draw.textlength(text, font=f) <= max_w or px <= 24:
            return f, name, px
        px -= 2


def build(crop=(CROP_CX, CROP_CY, CROP_W), title: str = TITLE, src: Path = SRC, out: Path = OUT,
          cat_bbox: tuple[int, int, int, int] | None = CAT_BBOX_SRC, lower: bool = False) -> dict:
    title = title.lower() if lower else title
    title_words(title, MAX_WORDS_LOWER if lower else MAX_WORDS_TITLE)
    notes: list[str] = []
    im = Image.open(src).convert("RGB").resize((1920, 1080), Image.LANCZOS)
    x0, y0, x1, y1 = crop_box(1920, 1080, crop[0], crop[1], crop[2])
    im = im.crop((x0, y0, x1, y1)).resize((TW, TH), Image.LANCZOS)
    # 스크림: 아래 35% 위→아래 0→0.45 검정
    top = int(TH * 0.65)
    a = np.zeros((TH, 1), np.float32)
    a[top:, 0] = np.linspace(0, 0.45, TH - top)
    arr = np.asarray(im).astype(np.float32) * (1 - a[:, :, None])
    im = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    f, fname, px = fit_title(d, title)
    # 고양이 bbox (썸네일 좌표) — 장면마다 위치가 달라 모르면 None(검사 생략)
    sx = TW / (x1 - x0)
    cat = None
    if cat_bbox:
        cat = ((cat_bbox[0] - x0) * sx, (cat_bbox[1] - y0) * sx, (cat_bbox[2] - x0) * sx, (cat_bbox[3] - y0) * sx)
    y = BASE_Y

    def bbox(yy):
        return d.textbbox((X, yy), title, font=f, anchor="ls", stroke_width=STROKE)

    def overlaps(b):
        if cat is None:
            return False
        return not (b[2] < cat[0] or b[0] > cat[2] or b[3] < cat[1] or b[1] > cat[3])

    b = bbox(y)
    if overlaps(b):
        y -= 40
        b = bbox(y)
        notes.append("고양이와 겹쳐 타이틀을 40px 위로 올림")
    inside = 48 <= b[0] and b[2] <= 1232 and 40 <= b[1] and b[3] <= 700
    if not inside:
        notes.append(f"글자 bbox 가 안전영역 밖: {b}")
    if overlaps(b):
        notes.append("고양이와 여전히 겹침")
    d.text((X, y), title, font=f, fill=(255, 255, 255), anchor="ls", stroke_width=STROKE, stroke_fill=(20, 20, 20))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "PNG")
    return {"out": str(out), "size": list(im.size), "crop": [crop[0], crop[1], crop[2]], "crop_px": [x0, y0, x1, y1],
            "font": fname, "font_px": px, "title": title, "lower": lower,
            "title_bbox": list(map(int, b)), "cat_bbox": [round(v) for v in cat] if cat else None,
            "overlap": overlaps(b), "bytes": out.stat().st_size, "notes": notes}


def selftest() -> int:
    b = crop_box(1920, 1080, 0.5, 0.6, 0.78)
    assert abs((b[2] - b[0]) * 9 - (b[3] - b[1]) * 16) <= 32, b
    assert 0 <= b[0] and b[2] <= 1920 and 0 <= b[1] and b[3] <= 1080
    c = crop_box(1920, 1080, 1.0, 1.0, 0.78)
    assert c[2] <= 1920 and c[3] <= 1080
    assert title_words(TITLE) == 3
    assert title_words("rainy attic", MAX_WORDS_LOWER) == 2
    try:
        title_words("rain on the attic glass at night", MAX_WORDS_LOWER)
    except ValueError:
        pass
    else:
        raise AssertionError("소문자 문구도 6단어를 넘으면 거부해야 한다")
    im = Image.new("RGB", (10, 10))
    _, _, px = fit_title(ImageDraw.Draw(im), TITLE)
    assert px <= START_PX
    # A안 장면 정의: 소문자 문구·프롬프트·시드가 실제로 들어 있는지
    ra = SCENES["rain_attic"]
    assert ra["lower"] and ra["title"] == ra["title"].lower()
    assert ra["title"].isascii() and len(ra["title"].split()) <= MAX_WORDS_LOWER
    p = scene_spec("rain_attic")
    assert p["seed"] and p["size"] == [1344, 768] and p["out_png"]
    for w in ("rain", "window", "voxel", "no text", "no people", "no hands"):
        assert w in (p["prompt"] or "").lower(), f"프롬프트에 '{w}' 없음"
    assert SCENES["forest"]["title"] == TITLE
    print("selftest ok")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scene", choices=sorted(SCENES), default=None, help="장면 프리셋 (기본: forest = #317 숲길)")
    ap.add_argument("--crop", default=None, help="cx,cy,w (비율)")
    ap.add_argument("--title", default=None)
    ap.add_argument("--lower", action="store_true", help="문구를 소문자로 (A안 감성 문구)")
    ap.add_argument("--src", type=Path, default=None, help="원본 이미지 경로 (기본: 장면 프리셋 값)")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--print-scene", action="store_true", help="장면 프롬프트·시드 JSON 만 출력하고 종료")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.print_scene:
        print(json.dumps(scene_spec(a.scene or "rain_attic"), ensure_ascii=False, indent=2))
        return 0
    s = SCENES[a.scene] if a.scene else None
    crop = tuple(float(v) for v in a.crop.split(",")) if a.crop else (s["crop"] if s else (CROP_CX, CROP_CY, CROP_W))
    title = a.title or (s["title"] if s else TITLE)
    lower = a.lower or bool(s and s["lower"])
    src = a.src or (s["src"] if s else SRC)
    out = a.out or (s["out"] if s else OUT)
    if not Path(src).exists():
        print(f"입력 이미지 없음: {src}")
        if s and s.get("prompt"):
            print("장면 프롬프트로 먼저 그림을 만들어 주세요: --print-scene 로 prompt·seed 출력")
        else:
            print("#315 output 재생성 필요")
        return 3
    print(json.dumps(build(crop, title, Path(src), Path(out), s["cat_bbox"] if s else CAT_BBOX_SRC, lower),
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
