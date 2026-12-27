"""Minimal scene built ONLY from real vox_kit primitives (sphyrex-vox-skill). Korean font swap = only deviation."""
import sys, wave
from pathlib import Path
sys.path.insert(0, r"D:\shorts-maker\Test\design_engines\sphyrex-vox-skill")
from PIL import ImageFont
import vox_kit.palette as P, vox_kit.elements as E
from vox_kit import *
STATE = {}
def _kr():
    def gf(key, size):
        return ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", max(8, int(size)))
    P.get_font = gf; E.get_font = gf
def get_config(aspect="9:16", fps=24):
    return VideoConfig.from_aspect(aspect=aspect, fps=fps, duration=3.0)
def get_init_args(cfg):
    return {"width": cfg.width, "height": cfg.height, "fps": cfg.fps, "duration": cfg.duration}
def init_worker(d):
    _kr()
    w, h = d["width"], d["height"]
    STATE.clear(); STATE.update(w=w, h=h, fps=d["fps"])
    STATE["board"] = build_cream_board(w, h, grid_step=88)
    STATE["tex"], STATE["dusts"] = build_paper_overlay(w, h, seed=42)
    STATE["strips"] = [make_torn_strip(t, bg=(C_INK if i % 2 == 0 else C_YELLOW), fg=(C_YELLOW if i % 2 == 0 else C_INK), font_size=58, seed=11 + i)
        for i, t in enumerate(["美 GDPNow 4분기 추정치", "1월 인상 확률 85%", "美 10년물 5.03%", "한미 금리차 1.00%p"])]
    STATE["stamp"] = make_red_stamp_on_slip("0.8%", font_size=90, seed=21, with_slip=True)
def render_frame(f):
    w, h, fps = STATE["w"], STATE["h"], STATE["fps"]
    frame = STATE["board"].convert("RGBA")
    ys = [0.10, 0.62, 0.72, 0.82]
    for i, s in enumerate(STATE["strips"]):
        composite_smooth(frame, s, w * 0.5, h * ys[i], f, 2 + i * 4, 72, fps=fps, rot=-1.2 + i * 0.8)
    chart = make_bar_chart_card("GDPNow 4분기 추정치 (%)", [("12/1", "3.1%", 1.0, C_YELLOW), ("12/23", "0.8%", 0.8 / 3.1, C_RED)],
                                progress=min(1.0, f / 40.0), width=900, height=520, seed=51)
    composite_smooth(frame, chart, w * 0.5, h * 0.35, f, 6, 72, fps=fps, rot=0.6)
    composite_smooth(frame, STATE["stamp"], w * 0.5, h * 0.92, f, 50, 72, fps=fps, rot=-2.5, stamp_pop=True)
    return apply_paper_overlay(frame, STATE["tex"], STATE["dusts"], f).tobytes()
