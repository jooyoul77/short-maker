from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(r"D:/shorts-maker")
SCRIPT_PATH = ROOT / "work" / "cupwarmer_foodwarmer" / "short_script_v3.txt"
IMG_DIR = ROOT / "work" / "cupwarmer_foodwarmer" / "img"
OUT_DIR = Path("D:/shorts_preview/foodwarmer_v4")

FONT_PATH = "C:/Windows/Fonts/malgunbd.ttf"

CUT_CONFIGS = [
    (1, "p2", (0, 0, 1, 1)),
    (2, "p4", (0, 0.25, 0.55, 1)),
    (3, "p2", (0.05, 0.15, 0.6, 0.7)),
    (4, "p4", (0.35, 0.3, 1, 1)),
    (5, "p2", (0.4, 0.3, 1, 0.95)),
    (6, "p0", (0, 0.22, 0.78, 0.95)),
    (7, "p4", (0.2, 0.2, 0.8, 0.8)),
    (8, "p1", (0.0, 0.35, 0.85, 1.0)),
    (9, "p4", (0, 0, 0.5, 0.55)),
]


def wrap_text(text, max_chars=12):
    """공백 단위로 줄바꿈(단어 중간에서 끊지 않는다)."""
    lines, cur = [], ""
    for w in text.strip().split():
        if cur and len(cur) + 1 + len(w) > max_chars:
            lines.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def draw_outlined_text(draw, xy, text, font, fill="white", outline="black", width=6):
    x, y = xy
    for dx in range(-width, width + 1):
        for dy in range(-width, width + 1):
            if dx * dx + dy * dy <= width * width + 2:
                draw.text((x + dx, y + dy), text, font=font, fill=outline, align="center")
    draw.text((x, y), text, font=font, fill=fill, align="center")


def render_cut(i, text, photo_path, crop, show_safe_area=False, show_number=True):
    canvas = Image.new("RGB", (1080, 1920), (30, 30, 30))

    # 1. 배경 처리
    if photo_path and Path(photo_path).exists():
        try:
            bg_img = Image.open(photo_path).convert("RGB")
            # cover resizing
            bg_w, bg_h = bg_img.size
            target_ratio = 1080 / 1920
            bg_ratio = bg_w / bg_h
            if bg_ratio > target_ratio:
                new_h = 1920
                new_int_w = int(new_h * bg_ratio)
                bg_img = bg_img.resize((new_int_w, new_h), Image.Resampling.LANCZOS)
                left = (new_int_w - 1080) // 2
                bg_img = bg_img.crop((left, 0, left + 1080, 1920))
            else:
                new_w = 1080
                new_int_h = int(new_w / bg_ratio)
                bg_img = bg_img.resize((new_w, new_int_h), Image.Resampling.LANCZOS)
                top = (new_int_h - 1920) // 2
                bg_img = bg_img.crop((0, top, 1080, top + 1920))

            bg_img = bg_img.filter(ImageFilter.GaussianBlur(radius=28))
            # 어둡게 (0.55 밝기)
            enhancer = Image.eval(bg_img, lambda px: int(px * 0.55))
            canvas.paste(enhancer, (0, 0))
        except Exception:
            pass

    # 2. 카드 영역
    if photo_path and Path(photo_path).exists():
        try:
            img = Image.open(photo_path).convert("RGB")
            iw, ih = img.size
            l, t, r, b = crop
            cropped = img.crop((int(l * iw), int(t * ih), int(r * iw), int(b * ih)))
            
            # 가로 960px로 확대 (비율 유지)
            cw, ch = cropped.size
            new_w = 960
            new_h = int(ch * (new_w / cw))
            cropped = cropped.resize((new_w, new_h), Image.Resampling.LANCZOS)

            # 둥근 모서리 (반경 36)
            mask = Image.new("L", (new_w, new_h), 0)
            draw_mask = ImageDraw.Draw(mask)
            draw_mask.rounded_rectangle([0, 0, new_w, new_h], radius=36, fill=255)

            # 세로 중앙 y=640 기준 배치(자막은 카드 아래)
            card_y = 640 - (new_h // 2)
            card_x = (1080 - new_w) // 2

            canvas.paste(cropped, (card_x, card_y), mask)
        except Exception:
            pass

    draw = ImageDraw.Draw(canvas)

    # 3. 자막 (y=1180~1420 사이 중앙)
    if text:
        wrapped_text = wrap_text(text, 12 if "설명란" in text else 14)
        try:
            font = ImageFont.truetype(FONT_PATH, 92)
        except Exception:
            font = ImageFont.load_default()

        # 멀티라인 텍스트 바운딩 박스 계산
        bbox = draw.multiline_textbbox((0, 0), wrapped_text, font=font, align="center", spacing=10)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]

        tx = (1080 - tw) // 2
        ty = 1300 - (th // 2)  # 1180~1420의 중심인 1300을 기준으로 정렬

        draw_outlined_text(draw, (tx, ty), wrapped_text, font, fill="white", outline="black", width=6)

    # 4. 좌상단 컷 번호
    try:
        num_font = ImageFont.truetype(FONT_PATH, 48)
    except Exception:
        num_font = ImageFont.load_default()
    if show_number:
        draw.text((60, 60), f"{i:02d}", font=num_font, fill="white")

    # 5. 안전선 (contact_sheet용)
    if show_safe_area:
        overlay = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        ov_draw = ImageDraw.Draw(overlay)
        # 하단 380px (y=1540 아래) 반투명 빨강 틴트 (알파 40)
        ov_draw.rectangle([0, 1540, 1080, 1920], fill=(255, 0, 0, 40))
        # y=1540 위치에 빨간 점선
        for x in range(0, 1080, 20):
            ov_draw.line([(x, 1540), (x + 10, 1540)], fill="red", width=4)
        canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")

    return canvas


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 스크립트 읽기
    lines = []
    if SCRIPT_PATH.exists():
        with open(SCRIPT_PATH, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip()]

    cuts_data = []
    for idx in range(1, 10):
        text = lines[idx - 1] if idx - 1 < len(lines) else ""
        cfg_idx, photo_name, crop = CUT_CONFIGS[idx - 1]
        photo_path = IMG_DIR / f"{photo_name}.jpg"
        cuts_data.append((idx, text, photo_path, crop))

    # 개별 컷 생성 및 저장 (안전선 없음)
    for i, text, p_path, crop in cuts_data:
        cut_img = render_cut(i, text, p_path, crop, show_safe_area=False)
        cut_img.save(OUT_DIR / f"cut_{i:02d}.png")

    # contact_sheet 생성 (안전선 있음, 3x3, 썸네일 270x480)
    # 썸네일 크기 270x480은 원본 1080x1920의 정확히 0.25 배
    thumb_w, thumb_h = 270, 480
    gap = 12
    cols = 3
    rows = 3
    header_h = 60

    sheet_w = cols * thumb_w + (cols + 1) * gap
    sheet_h = header_h + rows * thumb_h + (rows + 1) * gap

    sheet = Image.new("RGB", (sheet_w, sheet_h), (17, 17, 17))
    sheet_draw = ImageDraw.Draw(sheet)

    # 제목 띠
    try:
        title_font = ImageFont.truetype(FONT_PATH, 28)
    except Exception:
        title_font = ImageFont.load_default()
    sheet_draw.text((gap, 15), "푸드워머 쇼츠 시안 v4 · 9컷 · 하단 380px 안전선", font=title_font, fill="white")

    for i, text, p_path, crop in cuts_data:
        # 안전선이 표시된 컷 생성
        cut_img = render_cut(i, text, p_path, crop, show_safe_area=True)
        thumb = cut_img.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)

        r_idx = (i - 1) // cols
        c_idx = (i - 1) % cols

        x = gap + c_idx * (thumb_w + gap)
        y = header_h + gap + r_idx * (thumb_h + gap)

        sheet.paste(thumb, (x, y))

    sheet_path = OUT_DIR / "contact_sheet.jpg"
    sheet.save(sheet_path, "JPEG", quality=88)

    print(str(OUT_DIR / "contact_sheet.jpg"))
    print(str(OUT_DIR / "cut_01.png"))
    print(str(OUT_DIR / "cut_09.png"))


if __name__ == "__main__":
    raise SystemExit(main())
