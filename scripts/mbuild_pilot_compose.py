import argparse
import tempfile
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--hook', required=True, help='Rendered hook frames directory')
    parser.add_argument('--photos', required=True, help='Real photos directory')
    parser.add_argument('--out', default=r'D:\shorts_preview\test_livingpick_mbuild_v1.mp4', help='Output MP4 path')
    args = parser.parse_args()

    hook_dir = Path(args.hook)
    photos_dir = Path(args.photos)
    out_path = Path(args.out)

    # Parameters
    HOOK_FRAMES = 135
    PHOTO_FRAMES = 48
    NUM_PHOTOS = 4
    TOTAL_FRAMES = HOOK_FRAMES + NUM_PHOTOS * PHOTO_FRAMES  # 327

    photo_specs = [
        (photos_dir / 'c2.jpg', 1.00, 1.08, '위닉스 컴팩트S 4kg', (0.5, 0.5)),
        (photos_dir / 'c9.jpg', 1.50, 1.62, '터치 버튼으로 조작', (0.5, 0.30)),
        (photos_dir / 'c4.jpg', 1.12, 1.06, '콘덴서 관리 필요 없음', (0.5, 0.45)),
        (photos_dir / 'c5.jpg', 1.00, 1.08, '설명란·고정댓글 확인', (0.5, 0.5)),
    ]

    canvas_w, canvas_h = 1080, 1920
    font_path = r'C:/Windows/Fonts/malgunbd.ttf'
    font_size = 76
    caption_color = (255, 255, 255)
    outline_color = (0, 0, 0)
    outline_width = 8
    caption_y_center = 360

    try:
        font = ImageFont.truetype(font_path, font_size)
    except Exception:
        font = ImageFont.load_default()

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)

        for f_idx in range(TOTAL_FRAMES):
            canvas = Image.new('RGB', (canvas_w, canvas_h), (255, 255, 255))

            if f_idx < HOOK_FRAMES:
                # Segment 1: Hook scene
                img_path = hook_dir / f'f_{f_idx+1:04d}.png'
                if img_path.exists():
                    img = Image.open(img_path)
                    if img.size != (canvas_w, canvas_h):
                        img = img.resize((canvas_w, canvas_h), Image.LANCZOS)
                    canvas = img

                # Caption
                if f_idx <= 74:
                    txt = '겨울 빨래 꿉꿉하죠?'
                else:
                    txt = '방 안에 건조기 하나'

                draw = ImageDraw.Draw(canvas)
                bbox = draw.textbbox((0, 0), txt, font=font)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
                tx = (canvas_w - tw) / 2
                ty = caption_y_center - th / 2
                draw.text((tx, ty), txt, font=font, fill=caption_color,
                          stroke_width=outline_width, stroke_fill=outline_color)
            else:
                # Segment 2: Photo segment
                photo_idx = (f_idx - HOOK_FRAMES) // PHOTO_FRAMES
                if photo_idx < NUM_PHOTOS:
                    p_path, s_start, s_end, p_txt, (fx, fy) = photo_specs[photo_idx]
                    if p_path.exists():
                        img = Image.open(p_path).convert('RGB')
                        seg_start = HOOK_FRAMES + photo_idx * PHOTO_FRAMES
                        frame_in_seg = f_idx - seg_start
                        t = frame_in_seg / (PHOTO_FRAMES - 1) if PHOTO_FRAMES > 1 else 0
                        scale = s_start + t * (s_end - s_start)
                        target_w = int(canvas_w * scale)
                        target_h = int((img.height / img.width) * target_w) if img.width else 0
                        resized = img.resize((target_w, target_h), Image.LANCZOS)
                        x_off = canvas_w // 2 - int(fx * target_w)
                        y_off = canvas_h // 2 - int(fy * target_h)
                        canvas.paste(resized, (x_off, y_off))

                    # Caption
                    draw = ImageDraw.Draw(canvas)
                    bbox = draw.textbbox((0, 0), p_txt, font=font)
                    tw = bbox[2] - bbox[0]
                    th = bbox[3] - bbox[1]
                    tx = (canvas_w - tw) / 2
                    ty = caption_y_center - th / 2
                    draw.text((tx, ty), p_txt, font=font, fill=caption_color,
                              stroke_width=outline_width, stroke_fill=outline_color)

            frame_path = tmp / f'f_{f_idx+1:04d}.png'
            canvas.save(frame_path)

        # FFmpeg encode
        input_pat = str(tmp / 'f_%04d.png')
        cmd = [
            'ffmpeg', '-y',
            '-framerate', '30',
            '-i', input_pat,
            '-c:v', 'libx264',
            '-pix_fmt', 'yuv420p',
            '-preset', 'fast',
            '-crf', '18',
            str(out_path)
        ]
        subprocess.run(cmd, check=True)


if __name__ == '__main__':
    main()
