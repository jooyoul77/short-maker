"""#8062488444 위닉스 건조기 v4 본 렌더(미리보기 전용). 단점 0개 · earshot 소프트 톡/딩 · 모션그래픽 손가락 탭/3초 꾹 링 · 자막 1단어 강조 y≈1425.
음성(work/winix_v4/vox/gate_*.wav, VoxCPM2+clean_ref)은 먼저 합성·STT 검수 후 이 스크립트가 확정 길이로 조립한다. 업로드·발행 없음."""
import json, math, re, subprocess, sys, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R)]
WD = R / "work/winix_v4"
VW = WD / "vox"
SRC = Path("D:/shorts_preview/winix_dryer_8090724268_files")
SFX = Path("D:/shorts_preview/earshot_smoke")
NAME = "living_winix_dryer_v4"
FPS, GAP, SS = 30, 0.35, 4
W, H = 1080, 1920
YEL_ASS = "&H004AD5FF"
names = (R / "tmp/winix_v4/rev.txt").read_text().split("\n")
PROD = SRC / "98013400419412-7c215d75-060d-4ac3-934f-904d7b2a47ab.jpg"
FB = lambda s: ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf", s)
# 컷 사진(리뷰 실사 인덱스): 훅·불편=좁은 세탁 공간, 체감1=드럼 속 빨래, 체감2=수건
PHOTOS = {1: (16, .5, .45), 2: (16, .5, .62), 3: (31, .5, .5), 4: (34, .5, .5)}


def ff(*a, cwd=None):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-y", *map(str, a)], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    if r.returncode:
        sys.exit(r.stderr[-1500:])
    return r.stderr


def cover(im, w, h, cx=.5, cy=.5):
    s = max(w / im.width, h / im.height); im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x = min(max(int(im.width * cx - w / 2), 0), im.width - w); y = min(max(int(im.height * cy - h / 2), 0), im.height - h)
    return im.crop((x, y, x + w, y + h))


def photo_card(im, bg=None, fw=1000, cy=860):
    """블러 배경 + 가운데 사진(저해상 원본이라 전면 확대 대신 카드형)."""
    base = cover(im, W, H).filter(ImageFilter.GaussianBlur(40))
    base = Image.eval(base, lambda v: int(v * .45))
    fh = int(im.height * fw / im.width)
    fg = im.resize((fw, fh), Image.LANCZOS).filter(ImageFilter.UnsharpMask(2, 60, 3))
    base.paste(fg, ((W - fw) // 2, cy - fh // 2))
    return base


def static_cuts():
    cd = WD / "cuts"; cd.mkdir(exist_ok=True)
    for i, (idx, cx, cy) in PHOTOS.items():
        photo_card(Image.open(SRC / names[idx]).convert("RGB").crop((0, 0, 320, 427)) if False else Image.open(SRC / names[idx]).convert("RGB")).save(cd / f"cut{i}.png")
    prod = Image.open(PROD).convert("RGB")
    bg = Image.new("RGB", (W, H), (246, 240, 235)); fg = prod.resize((1000, 1000), Image.LANCZOS)
    bg.paste(fg, (40, 470)); bg.save(cd / "cut7.png")


# ------------------------------------------------ 모션그래픽(조작부 + 손가락 탭 + 3초 꾹 링)
PX0, PY0, PX1, PY1 = 100, 20, 540, 200
PS = W / (PX1 - PX0)             # 2.4545
PTOP = 470                        # 캔버스에서 조작부 크롭 상단 y
BTN = {"power": 232, "std": 268, "dry": 303}
BY = 84


def bpos(k):
    return ((BTN[k] - PX0) * PS, PTOP + (BY - PY0) * PS)


def panel_img():
    p = Image.open(PROD).convert("RGB").crop((PX0, PY0, PX1, PY1)).resize((W, int((PY1 - PY0) * PS)), Image.LANCZOS)
    return p.filter(ImageFilter.UnsharpMask(2, 50, 3))


def tip_base():
    bg = Image.new("RGB", (W, H), (22, 27, 40)); g = ImageDraw.Draw(bg)
    for y in range(H):
        t = y / H; g.line([(0, y), (W, y)], fill=(int(22 + 14 * t), int(27 + 10 * t), int(40 + 18 * t)))
    return bg


def overlay(im, fn):
    L = Image.new("RGBA", (W, H), (0, 0, 0, 0)); fn(ImageDraw.Draw(L))
    return Image.alpha_composite(im.convert("RGBA"), L.filter(ImageFilter.GaussianBlur(.8))).convert("RGB")


def finger(im, cx, cy, press):
    sc = 1 - .14 * press; r = int(46 * sc)
    def f(g):
        g.ellipse((cx - r + 4, cy - r + 22, cx + r + 4, cy + r + 22), fill=(0, 0, 0, 70))
        g.ellipse((cx - r, cy - r + 14, cx + r, cy + r + 14), fill=(255, 255, 255, 150), outline=(255, 255, 255, 240), width=7)
    return overlay(im, f)


def ring(im, cx, cy, prog, done=False):
    Rr = 92
    def f(g):
        g.ellipse((cx - Rr, cy - Rr, cx + Rr, cy + Rr), outline=(255, 255, 255, 80), width=12)
        col = (120, 230, 150, 255) if done else (255, 213, 74, 255)
        g.arc((cx - Rr, cy - Rr, cx + Rr, cy + Rr), -90, -90 + 360 * prog, fill=col, width=16)
    return overlay(im, f)


def text_c(im, txt, y, size, fill="white"):
    d = ImageDraw.Draw(im); w = d.textlength(txt, font=FB(size))
    d.text(((W - w) / 2, y), txt, font=FB(size), fill=fill, stroke_width=6, stroke_fill="black")


def digits(im, txt):
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = (288 - PX0) * PS - 8, (53 - PY0) * PS + PTOP - 2, (319 - PX0) * PS + 8, (69 - PY0) * PS + PTOP + 2
    d.rectangle((x0, y0, x1, y1), fill=(10, 12, 18))
    f = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", int(y1 - y0 - 6)); w = d.textlength(txt, font=f)
    d.text(((x0 + x1 - w) / 2, y0 + 1), txt, font=f, fill=(190, 210, 255))


def tip_frames(kind, dur, t_word, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("*.png"):
        f.unlink()
    panel = panel_img(); base = tip_base(); base.paste(panel, (0, PTOP))
    n_f = round(dur * FPS); ev = []
    if kind == "hold":
        cx, cy = bpos("power"); t_in = max(.3, t_word - .35); t_dn = t_word; t_up = t_dn + 3.0
        ev = [("tok", t_dn), ("ding", t_up)]
    else:
        cx, cy = bpos("dry"); taps = [t_word + .05 + k * .7 for k in range(3)]
        ev = [("tok", t) for t in taps]
    for n in range(n_f):
        t = n / FPS; im = base.copy()
        if kind == "hold":
            if t_dn <= t < t_up:
                im = ring(im, cx, cy, (t - t_dn) / 3.0)
            elif t >= t_up and t < t_up + .5:
                im = ring(im, cx, cy, 1.0, done=True)
            ap = min(1, max(0, (t - t_in) / .35)); press = 1 if t_dn <= t < t_up else max(0, 1 - (t - t_up) / .25) if t >= t_up else 0
            if t < t_up + .35:
                im = finger(im, cx - int(70 * (1 - ap)), cy + int(210 * (1 - ap)), press)
            if t_dn <= t < t_up:
                sec = 3 - int((t - t_dn) / 1.0)
                text_c(im, str(sec), 850, 190, (255, 213, 74))
            text_c(im, "3초 꾹", 1090, 96, (255, 213, 74)) if t >= t_in else None
        else:
            k = sum(1 for x in taps if t >= x); digits(im, f"2:{k}0")
            near = [x for x in taps if x <= t < x + .22]; press = 1 if near else 0
            ap = min(1, max(0, (t - (taps[0] - .4)) / .35))
            im = finger(im, cx - int(60 * (1 - ap)), cy + int(200 * (1 - ap)), press)
            if k:
                text_c(im, "+10분", 850, 170, (255, 213, 74))
            text_c(im, "10분 단위", 1090, 96, (255, 213, 74)) if t >= taps[0] - .4 else None
        im.save(out_dir / f"{n:04d}.png")
    return ev


def clip(i, dur):
    """서브픽셀 줌(PIL affine) — ffmpeg scale 정수 반올림 계단(떨림) 회피."""
    z0, z1 = {1: (1.0, 1.08), 2: (1.0, 1.07), 3: (1.0, 1.08), 4: (1.0, 1.07), 7: (1.0, 1.06)}[i]
    base = Image.open(WD / f"cuts/cut{i}.png").convert("RGB"); d = WD / f"cuts/zf{i}"; d.mkdir(exist_ok=True)
    for f in d.glob("*.png"):
        f.unlink()
    n_f = round(dur * FPS)
    for n in range(n_f):
        z = z0 + (z1 - z0) * n / max(1, n_f - 1); cx, cy = W / 2, H / 2
        base.transform((W, H), Image.AFFINE, (1 / z, 0, cx - cx / z, 0, 1 / z, cy - cy / z), Image.BICUBIC).save(d / f"{n:04d}.png")
    ff("-framerate", FPS, "-i", d / "%04d.png", "-vf", "fade=t=in:st=0:d=0.12,format=yuv420p", "-c:v", "libx264", "-crf", 16, "-r", FPS, WD / f"cuts/clip{i}.mp4")


def tip_clip(i, dur, kind, t_word):
    d = WD / f"cuts/frames{i}"; ev = tip_frames(kind, dur, t_word, d)
    ff("-framerate", FPS, "-i", d / "%04d.png", "-c:v", "libx264", "-crf", 16, "-pix_fmt", "yuv420p", "-r", FPS, WD / f"cuts/clip{i}.mp4")
    return ev


# ------------------------------------------------ 자막(1단어 강조)
KEY = re.compile(r"꾹|3초|10분|보송보송|꿉꿉|손잡이|사라졌다|꿀팁|설명란|고정댓글|사흘째|단위")


def chunk_words(ws, lim=16):
    out, cur = [], []
    for w in ws:
        L = sum(len(x["word"]) for x in cur) + max(0, len(cur) - 1)
        if cur and (L + 1 + len(w["word"]) > lim or re.search(r"[.?!]$", cur[-1]["word"])):
            out.append(cur); cur = [w]
        else:
            cur.append(w)
    return out + ([cur] if cur else [])


def hl(c):
    ws = [x["word"] for x in c]
    k = next((j for j, w in enumerate(ws) if KEY.search(w)), None)
    if k is None:
        k = max(range(len(ws)), key=lambda j: len(ws[j]))
    ws[k] = r"{\c" + YEL_ASS + "&}" + ws[k] + r"{\c&H00FFFFFF&}"
    return " ".join(ws)


def merge_nums(ws):
    out, k = [], 0
    while k < len(ws):
        w = ws[k]
        if k + 1 < len(ws) and (w["word"], ws[k + 1]["word"]) in (("삼", "초"), ("십", "분")):
            out.append(dict(word={"삼": "3초", "십": "10분"}[w["word"]], start=w["start"], end=ws[k + 1]["end"])); k += 2
        else:
            out.append(w); k += 1
    return out


def words_of(i, spoken):
    from ai_gateway import kinetic_subs as ks
    return merge_nums(ks.align_to_script(ks.transcribe_words(str(VW / f"gate_{i}.wav"), model_size="small"), spoken))


def build():
    static_cuts()
    spoken = (VW / "tts_text.txt").read_text(encoding="utf-8").split("\n")
    wavs = [VW / f"gate_{i}.wav" for i in range(7)]
    WS = [words_of(i, s) for i, s in enumerate(spoken)]
    durs = []
    for w in wavs:
        with wave.open(str(w)) as f:
            durs.append(f.getnframes() / f.getframerate() + GAP)
    tw5 = next(x["start"] for x in WS[4] if "3초" in x["word"]); tw6 = next(x["start"] for x in WS[5] if "10분" in x["word"])
    durs[4] = max(durs[4], tw5 + 3.0 + .9); durs[5] = max(durs[5], tw6 + .05 + 2 * .7 + 1.0)
    frames, t = [0], 0.0
    for d in durs:
        t += d; frames.append(round(t * FPS))
    spans = [(a / FPS, b / FPS) for a, b in zip(frames, frames[1:])]
    # 시각
    for i in (1, 2, 3, 4, 7):
        clip(i, spans[[1, 2, 3, 4, 5, 6, 7].index(i) if False else i - 1][1] - spans[i - 1][0])
    ev5 = tip_clip(5, spans[4][1] - spans[4][0], "hold", tw5)
    ev6 = tip_clip(6, spans[5][1] - spans[5][0], "taps", tw6)
    order = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7}
    # 컷 번호 ↔ 영상: 음성 0..6 = 클립 1(훅),2(불편),3(체감1),4(체감2),5(꿀팁1),6(꿀팁2),7(CTA)
    (WD / "list.txt").write_text("".join(f"file 'cuts/clip{i}.mp4'\n" for i in range(1, 8)), encoding="utf-8")
    ff("-f", "concat", "-safe", 0, "-i", "list.txt", "-c", "copy", "silent.mp4", cwd=WD)
    # 음성
    ins, flt = [], []
    for i, (w, (a, b)) in enumerate(zip(wavs, spans)):
        ins += ["-i", w]; flt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,apad=whole_dur={b - a:.4f}[a{i}]")
    ff(*ins, "-filter_complex", ";".join(flt) + ";" + "".join(f"[a{i}]" for i in range(7)) + "concat=n=7:v=0:a=1[o]", "-map", "[o]", "-ac", "1", WD / "voice_mix.wav")
    m = ff("-i", WD / "voice_mix.wav", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-")
    m = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    gain = min(-16 - float(m["input_i"]), -2 - float(m["input_tp"]))
    ff("-i", WD / "voice_mix.wav", "-af", f"volume={gain:.2f}dB", "-ar", 48000, WD / "voice.wav")
    # 효과음: 톡(-18dB 피크), 딩(-22dB 피크) — 컷 시작 + 이벤트 시각
    sfx = []
    for ci, evs in ((4, ev5), (5, ev6)):
        for kind, tt in evs:
            sfx.append((kind, spans[ci][0] + tt))
    def pk(p):
        o = ff("-i", p, "-af", "volumedetect", "-f", "null", "-")
        return 10 ** (float(re.search(r"max_volume: (-?[\d.]+) dB", o).group(1)) / 20)
    lvl = {"tok": -18.0, "ding": -22.0}
    ins2, f2, mix = ["-i", WD / "voice.wav"], [], ["[0:a]"]
    for k, (kind, ts_) in enumerate(sfx):
        p = SFX / f"winix_{kind}.wav"; g = lvl[kind] - 20 * math.log10(pk(p) + 1e-9)
        ins2 += ["-i", p]; ms = int(ts_ * 1000)
        f2.append(f"[{k + 1}:a]aformat=channel_layouts=mono,volume={g:.2f}dB,adelay={ms}[s{k}]"); mix.append(f"[s{k}]")
    ff(*ins2, "-filter_complex", ";".join(f2) + ";" + "".join(mix) + f"amix=inputs={len(mix)}:normalize=0:duration=first[o]", "-map", "[o]", "-ar", 48000, "-ac", 2, WD / "mix0.wav")
    m2 = ff("-i", WD / "mix0.wav", "-af", "loudnorm=print_format=json", "-f", "null", "-"); m2 = json.loads(m2[m2.rindex("{"):m2.rindex("}") + 1])
    g2 = -16 - float(m2["input_i"])
    ff("-i", WD / "mix0.wav", "-af", f"volume={g2:.2f}dB,alimiter=limit=0.84:attack=2:release=60:level=disabled", WD / "mix.wav")
    json.dump(dict(sfx=sfx, spans=spans, gain=gain), open(WD / "build_info.json", "w"), indent=1)
    # 자막
    ts = lambda x: f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"
    ev, srt, n, mx = [], [], 0, 0
    for (a, b), ws in zip(spans, WS):
        for c in chunk_words(ws):
            s0, s1 = a + c[0]["start"], a + c[-1]["end"] + .12; n += 1
            txt = " ".join(x["word"] for x in c); mx = max(mx, len(txt))
            ev.append(f"Dialogue: 0,{ts(s0)},{ts(s1)},S,,0,0,0,,{hl(c)}"); srt.append(f"{n}\n{ts(s0).replace('.', ',')} --> {ts(s1).replace('.', ',')}\n{txt}\n")
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
            "Style: S,Malgun Gothic,58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,40,40,455,1\n\n"
            "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    (WD / "subs.ass").write_text(head + "\n".join(ev) + "\n", encoding="utf-8"); (WD / f"{NAME}.srt").write_text("\n".join(srt), encoding="utf-8")
    out = WD / f"{NAME}.mp4"
    ff("-i", "silent.mp4", "-i", "mix.wav", "-vf", "subtitles=subs.ass", "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", 18, "-preset", "medium",
       "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", 48000, "-shortest", "-movflags", "+faststart", out.name, cwd=WD)
    print(out, f"총 {spans[-1][1]:.2f}s", "자막 최장", mx, "자", "SFX", sfx)


if __name__ == "__main__":
    build()
