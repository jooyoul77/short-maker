import sys
sys.path.insert(0, r"D:\shorts-maker\Test\design_engines\sphyrex-vox-skill")
from PIL import ImageFont
import vox_kit.palette as P, vox_kit.elements as E
from vox_kit import *
mode = sys.argv[1]
if mode == "kr":
    orig = P.get_font
    def gf(key, size):
        return ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", size)
    P.get_font = gf; E.get_font = gf
w, h = 1080, 1920
board = build_cream_board(w, h)
tex, dusts = build_paper_overlay(w, h, seed=42)
fr = board.convert("RGBA")
f = 30
rows = [("美 10년물 5.03%", 0.22), ("PCE 3.8%", 0.40), ("삼전 +3.1%", 0.58), ("하이닉스 -3.8%", 0.76)]
for i, (t, y) in enumerate(rows):
    s = make_torn_strip(t, bg=C_INK if i % 2 == 0 else C_YELLOW, fg=C_YELLOW if i % 2 == 0 else C_INK, font_size=62, seed=11 + i)
    composite_smooth(fr, s, w * 0.5, h * y, f, 0, 100, fps=24, rot=-1.2 + i * 0.8)
st = make_red_stamp_on_slip("-3.8%", font_size=80, seed=21, with_slip=True)
composite_smooth(fr, st, w * 0.5, h * 0.90, f, 0, 100, fps=24, rot=-2.5)
out = apply_paper_overlay(fr, tex, dusts, f)
from PIL import Image
Image.fromarray(out[..., :3]).save(f"vox_{mode}.jpg", quality=90)
print("ok", mode)
