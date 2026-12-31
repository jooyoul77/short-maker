from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def get_font(path, size):
    return ImageFont.truetype(str(path), size)


def wrap_text(draw, text, font, max_width):
    lines = []
    for paragraph in text.split("\n"):
        if not paragraph:
            lines.append("")
            continue
        words = paragraph.split(" ")
        current_line = []
        for word in words:
            test_line = " ".join(current_line + [word])
            bbox = draw.textbbox((0, 0), test_line, font=font)
            if bbox[2] - bbox[0] <= max_width or not current_line:
                current_line.append(word)
            else:
                lines.append(" ".join(current_line))
                current_line = [word]
        if current_line:
            lines.append(" ".join(current_line))
    return lines


def cover_crop(img, target_w, target_h):
    iw, ih = img.size
    target_ratio = target_w / target_h
    img_ratio = iw / ih

    if img_ratio > target_ratio:
        new_w = int(ih * target_ratio)
        new_h = ih
        left = (iw - new_w) // 2
        top = 0
        right = left + new_w
        bottom = ih
    else:
        new_w = iw
        new_h = int(iw / target_ratio)
        left = 0
        top = (ih - new_h) // 2
        right = iw
        bottom = top + new_h

    return img.crop((left, top, right, bottom)).resize(
        (target_w, target_h), Image.Resampling.LANCZOS
    )


def square_crop(img, size):
    iw, ih = img.size
    min_side = min(iw, ih)
    left = (iw - min_side) // 2
    top = (ih - min_side) // 2
    return img.crop((left, top, left + min_side, top + min_side)).resize(
        (size, size), Image.Resampling.LANCZOS
    )


def draw_header(draw, font_note, font_date, color_accent, color_sub):
    draw.text((72, 50), "FOOD WARMER NOTE", fill=color_accent, font=font_note)
    date_bbox = draw.textbbox((0, 0), "2027.01.01", font=font_date)
    draw.text(
        (1080 - 72 - (date_bbox[2] - date_bbox[0]), 50),
        "2027.01.01",
        fill=color_sub,
        font=font_date,
    )
    draw.rectangle([72, 90, 1080 - 72, 95], fill=color_accent)


def draw_footer(draw, font_sub, color_sub):
    footer_text = "후기 10개 읽고 정리"
    bbox = draw.textbbox((0, 0), footer_text, font=font_sub)
    w = bbox[2] - bbox[0]
    draw.text(((1080 - w) // 2, 1020), footer_text, fill=color_sub, font=font_sub)


def main():
    ROOT = Path(__file__).resolve().parents[1]
    out_dir = Path(r"D:/shorts_preview/foodwarmer_v3/blog")
    out_dir.mkdir(parents=True, exist_ok=True)

    img_dir = ROOT / "work/cupwarmer_foodwarmer/img"
    p2 = Image.open(img_dir / "p2.jpg").convert("RGB")
    p4 = Image.open(img_dir / "p4.jpg").convert("RGB")

    bg_color = "#FAF3E3"
    text_color = "#2B2118"
    color_accent = "#B5532B"
    color_sub = "#7A6A58"

    font_bold_path = "C:/Windows/Fonts/malgunbd.ttf"
    font_reg_path = "C:/Windows/Fonts/malgun.ttf"

    font_note = get_font(font_bold_path, 26)
    font_date = get_font(font_reg_path, 26)
    font_sub = get_font(font_reg_path, 24)

    cards = []

    # Card 1: 표지
    c1 = Image.new("RGB", (1080, 1080), bg_color)
    d1 = ImageDraw.Draw(c1)
    draw_header(d1, font_note, font_date, color_accent, color_sub)
    draw_footer(d1, font_sub, color_sub)

    cropped_p2 = cover_crop(p2, 936, 520)
    c1.paste(cropped_p2, (72, 130))

    font_title1 = get_font(font_bold_path, 64)
    t1 = "식은 음식 걱정\n줄이는 보온 패드\n후기 읽고 골라 봤어요"
    y1 = 690
    for line in t1.split("\n"):
        d1.text((72, y1), line, fill=text_color, font=font_title1)
        y1 += 84

    cards.append(c1)
    c1.save(out_dir / "card1.png")

    # Card 2: 특징
    c2 = Image.new("RGB", (1080, 1080), bg_color)
    d2 = ImageDraw.Draw(c2)
    draw_header(d2, font_note, font_date, color_accent, color_sub)
    draw_footer(d2, font_sub, color_sub)

    font_title2 = get_font(font_bold_path, 54)
    d2.text((72, 150), "후기에서 겹친 4가지", fill=color_accent, font=font_title2)

    features = [
        "전체 실리콘이라 안 밀려요",
        "터치로 저온·고온을 바꿔요",
        "두 시간 뒤 자동으로 꺼져요",
        "돌돌 말아 보관할 수 있어요",
    ]
    font_feat = get_font(font_reg_path, 40)
    y2 = 250
    for feat in features:
        d2.rectangle([72, y2 + 16, 72 + 14, y2 + 30], fill=color_accent)
        d2.text((106, y2), feat, fill=text_color, font=font_feat)
        y2 += 80

    cropped_p4 = square_crop(p4, 360)
    c2.paste(cropped_p4, (648, 620))

    cards.append(c2)
    c2.save(out_dir / "card2.png")

    # Card 3: 쓰임새
    c3 = Image.new("RGB", (1080, 1080), bg_color)
    d3 = ImageDraw.Draw(c3)
    draw_header(d3, font_note, font_date, color_accent, color_sub)
    draw_footer(d3, font_sub, color_sub)

    d3.text((72, 150), "이럴 때 꺼내 써요", fill=text_color, font=font_title2)

    chips = ["아이 밥", "구운 고기", "찌개·국", "매운탕", "배달 피자", "혼술 안주"]
    font_chip = get_font(font_bold_path, 36)

    cx, cy = 72, 260
    max_w = 1080 - 72
    for chip in chips:
        bbox = d3.textbbox((0, 0), chip, font=font_chip)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        padding_x, padding_y = 36, 20
        chip_w = tw + padding_x * 2
        chip_h = th + padding_y * 2

        if cx + chip_w > max_w:
            cx = 72
            cy += chip_h + 24

        d3.rounded_rectangle(
            [cx, cy, cx + chip_w, cy + chip_h],
            radius=chip_h // 2,
            outline=color_accent,
            width=3,
        )
        d3.text(
            (cx + padding_x, cy + padding_y - 4),
            chip,
            fill=text_color,
            font=font_chip,
        )
        cx += chip_w + 20

    font_desc3 = get_font(font_bold_path, 44)
    d3.text((72, 750), "식사가 길어져도 식지 않아요", fill=color_accent, font=font_desc3)

    cards.append(c3)
    c3.save(out_dir / "card3.png")

    # Card 4: 수치
    c4 = Image.new("RGB", (1080, 1080), bg_color)
    d4 = ImageDraw.Draw(c4)
    draw_header(d4, font_note, font_date, color_accent, color_sub)
    draw_footer(d4, font_sub, color_sub)

    font_num = get_font(font_bold_path, 180)
    font_label = get_font(font_reg_path, 40)
    font_last = get_font(font_reg_path, 34)

    # 첫 번째 수치
    d4.text((72, 160), "1,000+", fill=color_accent, font=font_num)
    d4.text((72, 355), "한 달간 구매한 사람", fill=text_color, font=font_label)

    # 구분선
    d4.rectangle([72, 450, 1080 - 72, 453], fill="#E2D4BC")

    # 두 번째 수치
    d4.text((72, 490), "1,783", fill=text_color, font=font_num)
    d4.text((72, 685), "상품평 개수", fill=text_color, font=font_label)

    # 마지막 줄
    d4.text((72, 850), "골라 본 사람의 기록", fill=color_sub, font=font_last)

    cards.append(c4)
    c4.save(out_dir / "card4.png")

    # 미리보기 시트 (2x2, 각 540x540, 여백 10, 배경 #EDE4D0)
    sheet_bg = "#EDE4D0"
    sheet = Image.new("RGB", (1100, 1100), sheet_bg)
    positions = [(10, 10), (550, 10), (10, 550), (550, 550)]

    for card, pos in zip(cards, positions):
        resized_card = card.resize((540, 540), Image.Resampling.LANCZOS)
        sheet.paste(resized_card, pos)

    sheet_path = out_dir / "blog_cards_sheet.jpg"
    sheet.save(sheet_path, quality=95)

    print(out_dir / "card1.png")
    print(out_dir / "card2.png")
    print(out_dir / "card3.png")
    print(out_dir / "card4.png")
    print(sheet_path)


if __name__ == "__main__":
    raise SystemExit(main())
