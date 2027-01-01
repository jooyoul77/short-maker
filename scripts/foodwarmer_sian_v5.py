import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps
import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
MODULE_DIR = SCRIPT_DIR / "foodwarmer_sian"
sys.path.append(str(MODULE_DIR))

from foodwarmer_sian import render_cut, wrap_text, draw_outlined_text, FONT_PATH, IMG_DIR

OUT = Path("D:/shorts_preview/foodwarmer_v5")
OUT.mkdir(parents=True, exist_ok=True)
SCRIPT_PATH = Path(r"D:/shorts-maker/work/cupwarmer_foodwarmer/short_script_v5.txt")

CUTS = [
    (1, "p2", (0, 0, 1, 1), ["cool"]),
    (2, "p2", (0.0, 0.3, 0.55, 0.85), ["cool"]),
    (3, "p1", (0.0, 0.35, 0.85, 1.0), ["cool"]),
    (4, "p4", (0.2, 0.2, 0.8, 0.8), ["warm", "glow"]),
    (5, "p4", (0, 0.25, 0.55, 1), ["warm", "glow", "temp"]),
    (6, "p2", (0.4, 0.3, 1, 0.95), ["warm", "steam"]),
    (7, "p2", (0.05, 0.15, 0.6, 0.7), ["warm", "glow"]),
    (8, "p4", (0, 0, 0.5, 0.55), ["warm"]),
    (9, "p2", (0, 0, 1, 1), ["warm", "steam", "glow"]),
    (10, "p2", (0, 0, 1, 1), ["warm", "dim"]),
]

def apply_cool(img):
    enhancer = ImageEnhance.Color(img)
    img = enhancer.enhance(0.75)
    arr = np.array(img, dtype=np.float32)
    arr[:, :, 0] *= 0.88
    arr[:, :, 1] *= 0.95
    arr[:, :, 2] *= 1.08
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr)
    w, h = img.size
    mask = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(mask)
    for i in range(50):
        alpha = int(255 * (i / 50) ** 2 * 0.3)
        draw.rectangle([i, i, w - i, h - i], outline=255 - alpha)
    img = Image.composite(img, Image.new("RGB", (w, h), (20, 30, 50)), mask)
    return img

def apply_warm(img):
    enhancer = ImageEnhance.Brightness(img)
    img = enhancer.enhance(1.05)
    overlay = Image.new("RGBA", img.size, (255, 165, 70, 38))
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

def apply_glow(img):
    w, h = img.size
    glow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(glow_layer)
    draw.ellipse([w // 2 - 300, 900, w // 2 + 300, 1150], fill=(255, 150, 50, 110))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(90))
    base = img.convert("RGBA")
    return Image.alpha_composite(base, glow_layer).convert("RGB")

def apply_steam(img, phase=0.0):
    w, h = img.size
    steam_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(steam_layer)
    np.random.seed(42)
    for i in range(6):
        x_base = w // 2 + (i - 2.5) * 60
        points = []
        for y in range(780 - int(phase * 140), 380 - int(phase * 140), -20):
            offset = int(25 * np.sin(y * 0.02 + i))
            points.append((x_base + offset, y))
        if len(points) >= 2:
            alpha = int((120 + np.random.randint(0, 40)) * (0.6 + 0.4 * abs(np.sin(np.pi * (phase + i / 6)))))
            thickness = int(30 + np.random.randint(0, 12))
            draw.line(points, fill=(255, 255, 255, alpha), width=thickness, joint="curve")
    steam_layer = steam_layer.filter(ImageFilter.GaussianBlur(20))
    base = img.convert("RGBA")
    return Image.alpha_composite(base, steam_layer).convert("RGB")

def apply_temp(img):
    base = img.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    badge_box = [700, 130, 1020, 260]
    draw.rounded_rectangle(badge_box, radius=20, fill=(0, 0, 0, 150))
    try:
        font = ImageFont.truetype(FONT_PATH, 44)
    except:
        font = ImageFont.load_default()
    draw.text((720, 145), "저온 ▶ 고온", fill="white", font=font)
    colors = [(255, 255, 0), (255, 165, 0), (255, 69, 0)]
    for i, col in enumerate(colors):
        bx = 720 + i * 95
        draw.rounded_rectangle([bx, 210, bx + 80, 240], radius=5, fill=col)
    return Image.alpha_composite(base, overlay).convert("RGB")

EFFECT_MAP = {
    "cool": apply_cool,
    "warm": apply_warm,
    "glow": apply_glow,
    "steam": apply_steam,
    "temp": apply_temp,
}

def apply_dim(img):
    return ImageEnhance.Brightness(img.filter(ImageFilter.GaussianBlur(6))).enhance(0.6)


def apply_effects(img, effects, phase=0.0):
    for eff in effects:
        if eff == "steam":
            img = apply_steam(img, phase)
        elif eff == "dim":
            img = apply_dim(img)
        elif eff in EFFECT_MAP:
            img = EFFECT_MAP[eff](img)
    return img

def custom_render_cut(n, text, photo_path, crop, effects, phase=0.0):
    photo_file = IMG_DIR / f"{photo_path}.jpg"
    img = Image.open(photo_file).convert("RGB")
    w, h = img.size
    cx1, cy1, cx2, cy2 = crop
    box = (int(cx1 * w), int(cy1 * h), int(cx2 * w), int(cy2 * h))
    cropped = img.crop(box)
    
    bg = cropped.resize((1080, 1920), Image.Resampling.LANCZOS)
    bg = bg.filter(ImageFilter.GaussianBlur(25))
    enhancer = ImageEnhance.Brightness(bg)
    bg = enhancer.enhance(0.5)
    
    cw, ch = 960, int(960 * cropped.height / cropped.width)
    if ch > 1200:
        ch = 1200
        cw = int(1200 * cropped.width / cropped.height)
    card = cropped.resize((cw, ch), Image.Resampling.LANCZOS)
    
    paste_x = (1080 - cw) // 2
    paste_y = 640 - ch // 2
    bg.paste(card, (paste_x, paste_y))
    
    img_eff = apply_effects(bg, effects, phase)
    
    draw = ImageDraw.Draw(img_eff)
    try:
        font = ImageFont.truetype(FONT_PATH, 92)
    except:
        font = ImageFont.load_default()
        
    limit = 12
    wrapped = wrap_text(text, limit)
    
    bbox = draw.multiline_textbbox((0, 0), wrapped, font=font, align="center")
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    
    tx = (1080 - text_w) // 2
    ty = 1300 - text_h // 2
    
    draw_outlined_text(draw, (tx, ty), wrapped, font, fill="white", outline="black", width=6)
    return img_eff

def main():
    script_lines = [line.strip() for line in SCRIPT_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    
    for idx, (n, photo_name, crop, effects) in enumerate(CUTS):
        text = script_lines[idx] if idx < len(script_lines) else ""
        cut_img = custom_render_cut(n, text, photo_name, crop, effects)
        out_path = OUT / f"cut_{n:02d}.png"
        cut_img.save(out_path)
        
    thumb_w, thumb_h = 216, 384
    cols, rows = 5, 2
    gap = 12
    header_h = 60
    
    sheet_w = cols * thumb_w + (cols + 1) * gap
    sheet_h = header_h + rows * thumb_h + (rows + 1) * gap
    
    sheet = Image.new("RGB", (sheet_w, sheet_h), (17, 17, 17))
    sheet_draw = ImageDraw.Draw(sheet)
    try:
        header_font = ImageFont.truetype(FONT_PATH, 28)
        num_font = ImageFont.truetype(FONT_PATH, 36)
    except:
        header_font = ImageFont.load_default()
        num_font = ImageFont.load_default()
        
    sheet_draw.text((gap, 15), "푸드워머 쇼츠 시안 v5 · 10컷 · 하단 380px 안전선", fill="white", font=header_font)
    
    for idx, (n, _, _, effects) in enumerate(CUTS):
        r = idx // cols
        c = idx % cols
        x = gap + c * (thumb_w + gap)
        y = header_h + gap + r * (thumb_h + gap)
        
        cut_img = Image.open(OUT / f"cut_{n:02d}.png")
        
        overlay = Image.new("RGBA", cut_img.size, (0, 0, 0, 0))
        ov_draw = ImageDraw.Draw(overlay)
        ov_draw.rectangle([0, 1540, 1080, 1920], fill=(255, 0, 0, 40))
        for sx in range(0, 1080, 40):
            ov_draw.line([(sx, 1540), (sx + 20, 1540)], fill=(255, 0, 0, 200), width=4)
            
        combined = Image.alpha_composite(cut_img.convert("RGBA"), overlay).convert("RGB")
        thumb = combined.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        
        t_draw = ImageDraw.Draw(thumb)
        t_draw.text((10, 10), str(n), fill="white", font=num_font, stroke_width=2, stroke_fill="black")
        
        sheet.paste(thumb, (x, y))
        
    sheet.save(OUT / "contact_sheet.jpg")
    print(f"모든 작업 완료. 출력 폴더: {OUT.resolve()}")

if __name__ == "__main__":
    main()
