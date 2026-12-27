import sys
sys.path.insert(0, r"D:\shorts-maker\Test\design_engines\sphyrex-vox-skill")
from PIL import ImageFont, Image
import vox_kit.palette as P, vox_kit.elements as E
from vox_kit import *
orig = P.get_font
def gf(key, size): return ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", size)
P.get_font = gf; E.get_font = gf   # Korean glyph font only; no engine code edited
w, h = 1080, 1920
board = build_cream_board(w, h)
tex, dusts = build_paper_overlay(w, h, seed=42)
fr = board.convert("RGBA"); f = 30
t = make_torn_strip("美 GDPNow 4분기 추정치", bg=C_INK, fg=C_YELLOW, font_size=58, seed=11)
composite_smooth(fr, t, w*.5, h*.10, f, 0, 100, fps=24, rot=-1.2)
card = make_bar_chart_card("GDPNow 4분기 추정치 (%)", [("12/1","3.1%",1.0,C_YELLOW),("12/23","0.8%",0.8/3.1,C_RED)], progress=1.0, width=860, height=520)
composite_smooth(fr, card, w*.5, h*.36, f, 0, 100, fps=24, rot=0.8)
rows=[("1월 인상 확률 85%",.58),("美 10년물 5.03%",.70),("한미 금리차 1.00%p",.82)]
for i,(s,y) in enumerate(rows):
    st = make_torn_strip(s, bg=C_YELLOW if i!=1 else C_INK, fg=C_INK if i!=1 else C_YELLOW, font_size=60, seed=21+i)
    composite_smooth(fr, st, w*.5, h*y, f, 0, 100, fps=24, rot=-1+i*.9)
sm = make_red_stamp_on_slip("0.8%", font_size=80, seed=21, with_slip=True)
composite_smooth(fr, sm, w*.5, h*.93, f, 0, 100, fps=24, rot=-2.5)
out = apply_paper_overlay(fr, tex, dusts, f)
Image.fromarray(out[..., :3]).save(r"D:\shorts_preview\real_oss_engine_compare_20261227\sphyrex-vox-skill_vox_kit.png")
print("ok")
