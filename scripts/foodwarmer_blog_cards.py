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


def render_card7(progress, bg_color, text_color, color_accent, color_sub, font_note, font_date, font_bold_path, font_reg_path, draw_header):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1080, 1080), bg_color)
    d = ImageDraw.Draw(img)
    draw_header(d, font_note, font_date, color_accent, color_sub)
    f_num = ImageFont.truetype(font_bold_path, 150)
    f_lbl = ImageFont.truetype(font_reg_path, 40)
    f_foot = ImageFont.truetype(font_reg_path, 34)
    v1 = "1,000+" if progress >= 1.0 else f"{int(1000 * progress):,}+"
    d.text((72, 150), v1, fill=text_color, font=f_num)
    d.text((72, 340), "한 달간 구매한 사람", fill=text_color, font=f_lbl)
    d.rounded_rectangle([72, 410, 1008, 436], radius=13, fill="#E2D4BC")
    if progress > 0:
        w1 = 72 + int((1008 - 72) * progress)
        d.rounded_rectangle([72, 410, w1, 436], radius=13, fill=color_accent)
    d.line([(72, 500), (1008, 500)], fill="#E2D4BC", width=3)
    v2 = f"{int(round(1783 * progress)):,}"
    d.text((72, 550), v2, fill=text_color, font=f_num)
    d.text((72, 740), "상품평 개수", fill=text_color, font=f_lbl)
    d.rounded_rectangle([72, 810, 1008, 836], radius=13, fill="#E2D4BC")
    if progress > 0:
        w2 = 72 + int((1008 - 72) * progress)
        d.rounded_rectangle([72, 810, w2, 836], radius=13, fill=text_color)
    d.text((72, 920), "골라 본 사람의 기록", fill=color_sub, font=f_foot)
    return img


def main():
    ROOT = Path(__file__).resolve().parents[1]
    out_dir = Path(r"D:/shorts_preview/foodwarmer_v5/blog")
    out_dir.mkdir(parents=True, exist_ok=True)

    img_dir = Path(r"D:/shorts-maker/work/cupwarmer_foodwarmer/img")
    p2 = Image.open(img_dir / "p2.jpg").convert("RGB")
    p4 = Image.open(img_dir / "p4.jpg").convert("RGB")
    p1 = Image.open(img_dir / "p1.jpg").convert("RGB")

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

    cropped_p2_c1 = cover_crop(p2, 936, 520)
    c1.paste(cropped_p2_c1, (72, 130))

    font_title1 = get_font(font_bold_path, 64)
    t1 = "한 달 1,000명 넘게 산\n보온 패드, 후기 10개\n읽고 정리했어요"
    y1 = 690
    for line in wrap_text(d1, t1, font_title1, 936):
        d1.text((72, y1), line, fill=text_color, font=font_title1)
        y1 += 84

    cards.append(c1)
    c1.save(out_dir / "card1.png")

    # Card 2: 질문+장면
    c2 = Image.new("RGB", (1080, 1080), bg_color)
    d2 = ImageDraw.Draw(c2)
    draw_header(d2, font_note, font_date, color_accent, color_sub)

    font_title2 = get_font(font_bold_path, 56)
    t2 = "식사 중에 음식이\n왜 빨리 식을까요?"
    y2 = 140
    for line in wrap_text(d2, t2, font_title2, 936):
        d2.text((72, y2), line, fill=text_color, font=font_title2)
        y2 += 70

    cropped_p4_c2 = cover_crop(p4, 936, 560)
    c2.paste(cropped_p4_c2, (72, 330))

    font_sub2 = get_font(font_bold_path, 36)
    d2.text(
        (72, 930),
        "국은 미지근, 고기 기름은 하얗게",
        fill=color_accent,
        font=font_sub2,
    )

    cards.append(c2)
    c2.save(out_dir / "card2.png")

    # Card 3: "후기에서 겹친 4가지"
    c3 = Image.new("RGB", (1080, 1080), bg_color)
    d3 = ImageDraw.Draw(c3)
    draw_header(d3, font_note, font_date, color_accent, color_sub)

    font_title3 = get_font(font_bold_path, 54)
    d3.text((72, 140), "후기에서 겹친 4가지", fill=color_accent, font=font_title3)

    features = [
        "전체 실리콘이라 안 밀려요",
        "터치로 저온·고온을 바꿔요",
        "두 시간 뒤 자동으로 꺼져요",
        "돌돌 말아 보관할 수 있어요",
    ]
    font_feat = get_font(font_reg_path, 42)
    y3 = 250
    for feat in features:
        d3.rectangle([72, y3 + 16, 72 + 14, y3 + 30], fill=color_accent)
        d3.text((110, y3), feat, fill=text_color, font=font_feat)
        y3 += 110

    cropped_p2_c3 = cover_crop(p4.crop((0, 0, 492, 295)), 936, 300)
    c3.paste(cropped_p2_c3, (72, 700))

    cards.append(c3)
    c3.save(out_dir / "card3.png")

    # Card 4: "이럴 때 꺼내 써요"
    c4 = Image.new("RGB", (1080, 1080), bg_color)
    d4 = ImageDraw.Draw(c4)
    draw_header(d4, font_note, font_date, color_accent, color_sub)

    font_title4 = get_font(font_bold_path, 54)
    d4.text((72, 140), "이럴 때 꺼내 써요", fill=text_color, font=font_title4)

    chips = ["아이 밥", "구운 고기", "찌개·국", "매운탕", "배달 피자", "혼술 안주"]
    font_chip = get_font(font_bold_path, 36)

    cx, cy = 72, 240
    max_w = 1080 - 72
    for chip in chips:
        bbox = d4.textbbox((0, 0), chip, font=font_chip)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        padding_x, padding_y = 36, 18
        chip_w = tw + padding_x * 2
        chip_h = th + padding_y * 2

        if cx + chip_w > max_w:
            cx = 72
            cy += chip_h + 20

        d4.rounded_rectangle(
            [cx, cy, cx + chip_w, cy + chip_h],
            radius=chip_h // 2,
            outline=color_accent,
            width=3,
        )
        d4.text(
            (cx + padding_x, cy + padding_y - 4),
            chip,
            fill=text_color,
            font=font_chip,
        )
        cx += chip_w + 20

    desc_y = cy + chip_h + 60
    font_desc4 = get_font(font_bold_path, 40)
    d4.text(
        (72, desc_y),
        "로제 소스 요리도 안 굳어요",
        fill=color_accent,
        font=font_desc4,
    )

    cropped_p4_c4 = cover_crop(p1.crop((0, 172, 418, 492)), 936, 340)
    c4.paste(cropped_p4_c4, (72, 660))

    cards.append(c4)
    c4.save(out_dir / "card4.png")

    # Card 5: 스펙표
    c5 = Image.new("RGB", (1080, 1080), bg_color)
    d5 = ImageDraw.Draw(c5)
    draw_header(d5, font_note, font_date, color_accent, color_sub)

    font_title5 = get_font(font_bold_path, 54)
    d5.text((72, 140), "한눈에 보는 특징", fill=text_color, font=font_title5)

    specs = [
        ("소재", "전체 실리콘"),
        ("조작", "터치 저온·고온 2단계"),
        ("자동 종료", "켜고 두 시간 뒤"),
        ("전원선", "길어서 자리 잡기 편함"),
        ("보관", "돌돌 말아 접어 둠"),
    ]
    font_spec_lbl = get_font(font_bold_path, 40)
    font_spec_val = get_font(font_reg_path, 40)

    sy = 260
    row_h = 120
    for label, val in specs:
        d5.text((72, sy + 35), label, fill=color_accent, font=font_spec_lbl)
        d5.text((360, sy + 35), val, fill=text_color, font=font_spec_val)
        sy += row_h
        d5.line([72, sy, 1080 - 72, sy], fill="#E2D4BC", width=2)

    cards.append(c5)
    c5.save(out_dir / "card5.png")

    # Card 6: 주의점 체크
    c6 = Image.new("RGB", (1080, 1080), bg_color)
    d6 = ImageDraw.Draw(c6)
    draw_header(d6, font_note, font_date, color_accent, color_sub)

    font_title6 = get_font(font_bold_path, 54)
    d6.text((72, 140), "써 보기 전에 체크", fill=color_accent, font=font_title6)

    warnings = [
        ("콘센트 자리 확인", "후기 2건"),
        ("패드가 뜨거워질 수 있어요", "후기 3건"),
        ("세게 데우는 제품은 아니에요", "후기 3건"),
        ("털·먼지가 붙어요", "후기 1건"),
    ]
    font_warn_main = get_font(font_bold_path, 40)
    font_warn_sub = get_font(font_reg_path, 30)

    wy = 250
    box_h = 150
    gap = 30
    for main_t, sub_t in warnings:
        d6.rounded_rectangle(
            [72, wy, 1080 - 72, wy + box_h],
            radius=20,
            outline="#E2D4BC",
            width=2,
            fill="#FAF3E3",
        )
        # 체크박스
        d6.rectangle(
            [112, wy + (box_h - 36) // 2, 112 + 36, wy + (box_h - 36) // 2 + 36],
            outline=color_accent,
            width=3,
        )
        d6.text(
            (170, wy + (box_h - 40) // 2),
            main_t,
            fill=text_color,
            font=font_warn_main,
        )

        sub_bbox = d6.textbbox((0, 0), sub_t, font=font_warn_sub)
        sub_w = sub_bbox[2] - sub_bbox[0]
        d6.text(
            (1080 - 72 - 40 - sub_w, wy + (box_h - 30) // 2),
            sub_t,
            fill=color_sub,
            font=font_warn_sub,
        )

        wy += box_h + gap

    cards.append(c6)
    c6.save(out_dir / "card6.png")

    # Card 7: 수치 (막대 0→목표, 정지 이미지는 최종 프레임 + GIF)
    args7 = (bg_color, text_color, color_accent, color_sub, font_note, font_date, font_bold_path, font_reg_path, draw_header)
    c7 = render_card7(1.0, *args7)
    cards.append(c7)
    c7.save(out_dir / "card7.png")
    frames = [render_card7(i / 20, *args7) for i in range(21)] + [c7] * 15
    frames[0].save(out_dir / "card7.gif", save_all=True, append_images=frames[1:], duration=[70] * 21 + [100] * 15, loop=0)

    # Card 8: 마무리
    c8 = Image.new("RGB", (1080, 1080), bg_color)
    d8 = ImageDraw.Draw(c8)
    draw_header(d8, font_note, font_date, color_accent, color_sub)
    f_t8 = get_font(font_bold_path, 60)
    f_b8 = get_font(font_reg_path, 42)
    y8 = 160
    for line in "이런 집엔\n덜 맞을 수 있어요".split("\n"):
        d8.text((72, y8), line, fill=text_color, font=f_t8)
        y8 += 80
    y8 = 420
    for line in "밥을 빨리 먹고\n바로 치우는 집은\n쓸 일이 적을 수 있어요".split("\n"):
        d8.text((72, y8), line, fill=text_color, font=f_b8)
        y8 += 70
    d8.text((72, 860), "우리 집 식사 속도를 떠올려 보세요", fill=color_accent, font=get_font(font_bold_path, 40))
    cards.append(c8)
    c8.save(out_dir / "card8.png")

    sheet = Image.new("RGB", (1650, 850), "#EDE4D0")
    for n, card in enumerate(cards):
        sheet.paste(card.resize((400, 400), Image.Resampling.LANCZOS), (10 + (n % 4) * 410, 10 + (n // 4) * 410))
    sheet_path = out_dir / "blog_cards_sheet.jpg"
    sheet.save(sheet_path, quality=95)
    for n in range(1, 9):
        print(out_dir / f"card{n}.png")
    print(sheet_path)


if __name__ == "__main__":
    raise SystemExit(main())
