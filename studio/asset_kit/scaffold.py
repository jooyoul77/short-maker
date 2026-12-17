"""#393 고정 자산 자리 만들기 — 새 캐릭터·세트장·소품 폴더와 빈 슬롯 이미지.

`python scripts/asset_kit.py new character --id mini_rabbit --name "미니토끼" --sentence "..."`

- `bible.json` 골격을 쓰고, 이미지 자리(`sheet.png`/`plate.png`/`product.png`)에 **PLACEHOLDER** 라고
  찍힌 빈 슬롯 PNG 를 만든다. 승인 시트가 아니다 — 사람이 실제 그림으로 바꾸고 `image.status` 를
  `approved` 로 바꿔야 `--strict-assets` 가 통과한다.
- 그림 자체는 생성하지 않는다(bang-film 과 같은 경계). 구도·비율만 맞춰 둔다.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import kit as kitmod

#: kind → 자리 PNG 크기(px). 시트는 3면(가로), plate 는 9:16 세로, 제품은 정사각.
SLOT_SIZE = {"character": (1536, 1024), "set": (1080, 1920), "prop": (1024, 1024)}
FONT_CANDIDATES = (
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/malgunbd.ttf",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
)


def _font(size: int):
    from PIL import ImageFont
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size)
    except TypeError:  # 아주 옛 Pillow
        return ImageFont.load_default()


def _panels(kind: str) -> list[tuple[str, float]]:
    if kind == "character":
        return [("클로즈업", 0.36), ("전신 정면", 0.32), ("전신 후면", 0.32)]
    if kind == "set":
        return [("빈 세트장 plate", 1.0)]
    return [("제품 사진", 1.0)]


def placeholder_png(kind: str, asset_id: str, name: str) -> bytes:
    """결정적으로 같은 바이트가 나오는 빈 슬롯 PNG."""
    import io

    from PIL import Image, ImageDraw

    width, height = SLOT_SIZE[kind]
    background = (238, 236, 231) if kind != "prop" else (245, 245, 245)
    line = (176, 170, 162)
    image = Image.new("RGB", (width, height), background)
    draw = ImageDraw.Draw(image)

    x = 0
    for label, ratio in _panels(kind):
        w = int(width * ratio)
        draw.rectangle([x + 12, height - int(height * 0.16), x + w - 12, height - 12],
                       outline=line, width=3)
        draw.text((x + 24, height - int(height * 0.145)), label, fill=(120, 115, 108), font=_font(int(height * 0.026)))
        if x + w < width:
            draw.line([(x + w, 0), (x + w, height)], fill=line, width=2)
        x += w

    draw.rectangle([0, 0, width - 1, height - 1], outline=line, width=2)
    draw.text((24, 20), "PLACEHOLDER — 승인 자산 아님", fill=(196, 90, 58), font=_font(int(height * 0.028)))
    draw.text((24, 20 + int(height * 0.036)), f"{name} ({asset_id})", fill=(60, 57, 52),
              font=_font(int(height * 0.030)))
    draw.text((24, 20 + int(height * 0.080)), kindmod_label(kind), fill=(120, 115, 108),
              font=_font(int(height * 0.022)))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=False)
    return buffer.getvalue()


def kindmod_label(kind: str) -> str:
    return {"character": "character · 3면 기준 시트", "set": "set · 빈 plate",
            "prop": "prop · 제품 사진"}[kind]


def new_bible(kind: str, asset_id: str, name: str, sentence: str, *, short: str = "",
              fixed=(), forbidden=(), lighting: str = "", color_grade: str = "",
              product: dict | None = None, notes: str = "") -> dict:
    if kind not in kitmod.KINDS:
        raise kitmod.KitError(f"알 수 없는 자산 종류 '{kind}' — {', '.join(kitmod.KINDS)}")
    bible = {
        "id": asset_id,
        "kind": kind,
        "name": name,
        "token": kitmod.token(asset_id),
        "sentence": sentence,
        "short": short or sentence[:80],
        "fixed": [str(x) for x in fixed],
        "forbidden": [str(x) for x in forbidden],
        "image": {"path": kitmod.IMAGE_NAME[kind], "status": "placeholder",
                  "slot": kitmod.IMAGE_SLOT[kind]},
    }
    if kind == "set":
        bible["lighting"] = lighting
        if color_grade:
            bible["color_grade"] = color_grade
    if kind == "prop":
        bible["product"] = dict(product or {})
    if notes:
        bible["notes"] = notes
    return bible


def new_asset(root, kind: str, asset_id: str, name: str, sentence: str, *, short: str = "",
              fixed=(), forbidden=(), lighting: str = "", color_grade: str = "",
              product: dict | None = None, notes: str = "", force: bool = False) -> dict:
    """폴더·bible.json·빈 슬롯 PNG 를 만든다. 이미 있으면 force 없이는 거부."""
    root = Path(root)
    folder = root / kitmod.FOLDER[kind] / asset_id
    bible_file = folder / "bible.json"
    if bible_file.exists() and not force:
        raise kitmod.KitError(f"이미 있다: {kitmod.rel(bible_file)} (--force 로 덮어쓴다)")
    bible = new_bible(kind, asset_id, name, sentence, short=short, fixed=fixed, forbidden=forbidden,
                      lighting=lighting, color_grade=color_grade, product=product, notes=notes)
    errors = kitmod.check_bible(kind, asset_id, bible)
    if errors:
        raise kitmod.KitError("\n".join(errors))
    folder.mkdir(parents=True, exist_ok=True)
    with bible_file.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(bible, ensure_ascii=False, indent=2) + "\n")
    image = folder / kitmod.IMAGE_NAME[kind]
    if force or not image.exists():
        image.write_bytes(placeholder_png(kind, asset_id, name))
    return {"bible": kitmod.rel(bible_file), "image": kitmod.rel(image),
            "lock": kitmod.lock_id(kind, asset_id), "token": kitmod.token(asset_id)}
