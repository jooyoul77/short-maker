"""#258 게이트·증거 이미지. python -m studio.anchor_tuner.stage6_gates [final.mp4]
수치 판정만 한다. ⑤(입 육안)·⑧(변형 육안)은 사람이 이미지를 보고 적는다(여기선 null)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import schema

ROOT = schema.ROOT
DRV = ROOT / "assets/anchor/blink_gif_258/driving_258_1080x1920.mp4"
META = ROOT / "assets/anchor/blink_gif_258/driving_258_meta.json"
OUT = ROOT / "rendered/anchor_studio_258"
FINAL = OUT / "anchor_studio_258_12s.mp4"
WAV = ROOT / "work/anchor_studio_258/audio_11s.wav"
FPS = 25
EYE = (540, 700, 250, 830)        # y0,y1,x0,x1 (눈 보존·diff 밴드)
EYE_DARK = (560, 660, 250, 830)   # 사전확인과 같은 dark_ratio 밴드
MOUTH = (820, 1060, 330, 750)
FACE = (420, 1200, 150, 930)
PEAKS = (46, 138, 230)
DARK_LV = 70
NEED = sorted({0, 20, 37, 46, 50, 100, 138, 175, 200, 230} | set(range(39, 54)))


def frame_times(frames, fps=FPS):
    return [round(f / fps, 4) for f in frames]


def gray(img):
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def crop(img, band):
    y0, y1, x0, x1 = band
    return img[y0:y1, x0:x1]


def dark_ratio(img, band=EYE_DARK) -> float:
    """band 안에서 휘도 < 70 인 픽셀 비율(눈이 뜨면 속눈썹·눈동자로 커지고, 감기면 작아진다)."""
    g = gray(crop(img, band) if band else img)
    return float((g < DARK_LV).mean())


def mad(a, b, band=None) -> float:
    if band:
        a, b = crop(a, band), crop(b, band)
    return float(np.abs(gray(a).astype(np.float32) - gray(b).astype(np.float32)).mean())


def ssim(a, b, band=None):
    if band:
        a, b = crop(a, band), crop(b, band)
    a, b = gray(a), gray(b)
    try:
        from skimage.metrics import structural_similarity
        return float(structural_similarity(a, b, data_range=255)), "skimage"
    except Exception:  # noqa: BLE001
        a, b = a.astype(np.float64), b.astype(np.float64)
        c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
        g = lambda x: cv2.GaussianBlur(x, (11, 11), 1.5)  # noqa: E731
        ma, mb = g(a), g(b)
        va, vb, cov = g(a * a) - ma * ma, g(b * b) - mb * mb, g(a * b) - ma * mb
        m = ((2 * ma * mb + c1) * (2 * cov + c2)) / ((ma ** 2 + mb ** 2 + c1) * (va + vb + c2))
        return float(m.mean()), "gauss11"


def count_runs(vals, thr=0.10) -> int:
    n, inside = 0, False
    for v in vals:
        if v < thr and not inside:
            n += 1
        inside = v < thr
    return n


def extract_frame(video, n):
    c = ["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"select=eq(n\\,{n})", "-vframes", "1", "-f", "image2pipe", "-c:v", "png", "-"]
    r = subprocess.run(c, capture_output=True)
    return cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR)


def read_all(path):
    """프레임 전수: (소형 gray 시계열용, 눈/입 gray 크롭, 필요한 풀프레임, 워터마크 최대 휘도)."""
    cap = cv2.VideoCapture(str(path))
    small, eye, mouth, keep, wm, n = [], [], [], {}, [], 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        g = gray(f)
        small.append(cv2.resize(g, (270, 480), interpolation=cv2.INTER_AREA).astype(np.float32))
        eye.append(crop(g, EYE)); mouth.append(crop(g, MOUTH))
        wm.append(int(g[1201:, 541:].max()))
        if n in NEED:
            keep[n] = f
        n += 1
    cap.release()
    return small, eye, mouth, keep, wm


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)], capture_output=True, text=True)
    j = json.loads(r.stdout)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    a = [s for s in j["streams"] if s["codec_type"] == "audio"]
    b = Path(path).read_bytes()[:1 << 20]
    return {"w": v["width"], "h": v["height"], "fps": v["r_frame_rate"], "vcodec": v["codec_name"], "acodec": a[0]["codec_name"] if a else None,
            "duration": float(j["format"]["duration"]), "nb_frames": v.get("nb_frames"), "faststart": 0 <= b.find(b"moov") < b.find(b"mdat") if b"mdat" in b else b.find(b"moov") >= 0}


def audio_rms(n_frames):
    w = wave.open(str(WAV)); sr = w.getframerate()
    x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
    out = []
    for f in range(n_frames):
        t = f / FPS; s, e = int(max(0, t - 0.05) * sr), int((t + 0.05) * sr)
        seg = x[s:e]
        out.append(float(np.sqrt((seg ** 2).mean())) if len(seg) else 0.0)
    return out


def lab(img_bgr, text):
    im = Image.fromarray(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 8 * len(text) + 6, 14], fill=(0, 0, 0)); d.text((3, 1), text, fill=(255, 255, 0))
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)


def grid(cells, cols):
    h, w = cells[0].shape[:2]; rows = (len(cells) + cols - 1) // cols
    g = np.zeros((rows * h, cols * w, 3), np.uint8)
    for i, c in enumerate(cells):
        g[(i // cols) * h:(i // cols + 1) * h, (i % cols) * w:(i % cols + 1) * w] = c
    return g


def main(final=FINAL):
    final = Path(final); OUT.mkdir(parents=True, exist_ok=True)
    shutil.copy(META, OUT / "driving_meta_258.json")
    pf = probe(final)
    ds, de, dm, dk, dwm = read_all(DRV)
    fs, fe, fm, fk, fwm = read_all(final)
    nF, nD = len(fs), len(ds)
    G = {"probe": pf, "final_frames": nF, "drv_frames": nD}
    G["g1_spec"] = {"pass": pf["w"] == 1080 and pf["h"] == 1920 and pf["fps"] == "25/1" and abs(pf["duration"] - 12.0) <= 0.04
                    and pf["vcodec"] == "h264" and pf["acodec"] == "aac" and nF == 300 and pf["faststart"], "frames": nF}
    # ② 눈 보존
    e2 = {}
    for n in (20, 100):
        s, how = ssim(fk[n], dk[n], EYE)
        e2[n] = {"mad": round(mad(fk[n], dk[n], EYE), 3), "ssim": round(s, 4), "dark_diff": round(abs(dark_ratio(fk[n], EYE) - dark_ratio(dk[n], EYE)), 4),
                 "dark_diff_band560_660": round(abs(dark_ratio(fk[n]) - dark_ratio(dk[n])), 4), "ssim_impl": how}
    G["g2_eye_preserve"] = {"frames": e2, "pass": all(v["mad"] <= 4.0 and v["ssim"] >= 0.97 and v["dark_diff"] <= 0.02 for v in e2.values())}
    # ③ 깜빡임
    fser = [float((e < DARK_LV)[20:120, :].mean()) for e in fe]  # EYE(540~700) 안의 560~660 행
    dser = [float((e < DARK_LV)[20:120, :].mean()) for e in de]
    ref = dark_ratio(fk[20]); pk = {n: round(dark_ratio(fk[n]), 4) for n in PEAKS}
    G["g3_blink"] = {"open_f20": round(ref, 4), "peaks": pk, "drv_peaks": {n: round(dser[n], 4) for n in PEAKS},
                     "series_runs_below_0.10_final": count_runs(fser[:276]), "series_runs_below_0.10_drv": count_runs(dser),
                     "pass": all(v <= 0.10 and ref - v >= 0.03 for v in pk.values()), "runs_ok_2to4": 2 <= count_runs(fser[:276]) <= 4}
    # ④ 입 싱크
    m = min(nF, nD, 276)
    mser = [float(np.abs(fm[i].astype(np.float32) - dm[i].astype(np.float32)).mean()) for i in range(m)]
    rms = audio_rms(m); r = float(np.corrcoef(mser, rms)[0, 1])
    pts = {t: round(mser[int(t * FPS)], 3) for t in (2.0, 4.0, 7.0)}
    G["g4_mouth_sync"] = {"band_diff_at_s": pts, "rms_corr_r": round(r, 3), "pass": all(v >= 3.0 for v in pts.values()) and abs(r) >= 0.25}
    # ⑥ 이음새
    sd = [float(np.abs(fs[i] - fs[i - 1]).mean()) for i in range(1, nF)]
    mx = int(np.argmax(sd)) + 1; sd276 = sd[:275]; mx276 = int(np.argmax(sd276)) + 1
    xf = {f"{a}-{b}": round(max(sd[a - 1:b]), 3) for a, b in ((36, 39), (128, 131), (220, 223))}
    G["g6_seam"] = {"max_all": round(max(sd), 3), "max_all_frame": mx, "max_0_275": round(max(sd276), 3), "max_0_275_frame": mx276, "crossfade_max": xf,
                    "verdict": "통과" if max(sd) <= 12 else ("주의" if max(sd) <= 20 else "실패")}
    # ⑦ 워터마크
    G["g7_watermark"] = {"max_luma_final": max(fwm), "max_luma_drv": max(dwm), "pass": max(fwm) <= 200}
    G["g5_mouth_visual"] = None; G["g8_identity_visual"] = None
    (OUT / "gates_stage6.json").write_text(json.dumps(G, ensure_ascii=False, indent=2), encoding="utf-8")
    # 증거 이미지
    z = lambda im, b: cv2.resize(crop(im, b), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)  # noqa: E731
    cv2.imwrite(str(OUT / "anchor_studio_258_eye_strip.png"), grid([lab(z(fk[n], EYE), f"f{n:03d}") for n in range(39, 54)], 3))
    cv2.imwrite(str(OUT / "anchor_studio_258_mouth_sheet.png"), grid([lab(z(fk[n], MOUTH), f"f{n:03d}") for n in (37, 100, 175)], 3))
    top = [lab(crop(dk[n], FACE), f"drv{n:03d}") for n in (20, 46, 100)]; bot = [lab(crop(fk[n], FACE), f"f{n:03d}") for n in (20, 46, 100)]
    cv2.imwrite(str(OUT / "verify_258_driving_vs_final.png"), np.vstack([np.hstack(top), np.hstack(bot)]))
    q = [lab(cv2.resize(fk[n], None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA), f"f{n:03d}") for n in (0, 46, 100, 200)]
    cv2.imwrite(str(OUT / "verify_258_full_frames.png"), np.hstack(q))
    print(json.dumps(G, ensure_ascii=False, indent=1))
    return G


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else FINAL)
