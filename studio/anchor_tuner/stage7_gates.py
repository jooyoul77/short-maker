"""#259 게이트·증거 이미지. python -m studio.anchor_tuner.stage7_gates"""
from __future__ import annotations

import json
import wave
from pathlib import Path

import cv2
import numpy as np

from . import schema, voice_timeline
from .stage6_gates import crop, count_runs, gray, grid, lab, mad, probe, ssim  # noqa: F401  (재사용·재노출)

ROOT = schema.ROOT
WD = ROOT / "work/anchor_studio_259"
OUT = ROOT / "rendered/anchor_studio_259"
FINAL = OUT / "anchor_studio_259_12s.mp4"
DRV = WD / "driving_259_1080x1920.mp4"
WAV = WD / "audio_11s.wav"
FPS = 25
EYE = (540, 700, 250, 830)
EYE_DARK = (560, 660, 250, 830)
MOUTH = (670, 800, 420, 720)  # 1차 (820,1060,330,750)는 이 구도에서 가슴 — 입 위치로 교정
FACE = (420, 1200, 150, 930)
DARK_LV = 70
TALK_T = (1.5, 4.0, 7.0)


def dark_ratio(img, band=EYE_DARK) -> float:
    g = gray(crop(img, band) if band else img)
    return float((g < DARK_LV).mean())


def extract_frame(video, n):
    if not Path(video).exists():
        return None
    import subprocess
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"select=eq(n\\,{n})", "-vframes", "1", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True)
    return cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR) if r.stdout else None


def series(path, need):
    cap = cv2.VideoCapture(str(path)); small, mouth, dark, wm, keep, n = [], [], [], [], {}, 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        g = gray(f)
        small.append(cv2.resize(g, (270, 480), interpolation=cv2.INTER_AREA).astype(np.float32))
        mouth.append(crop(g, MOUTH)); dark.append(float((crop(g, EYE_DARK) < DARK_LV).mean())); wm.append(int(g[1201:, 541:].max()))
        if n in need:
            keep[n] = f
        n += 1
    cap.release()
    return {"small": small, "mouth": mouth, "dark": dark, "wm": wm, "keep": keep, "n": n}


def audio_rms(n):
    w = wave.open(str(WAV)); sr = w.getframerate()
    x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
    out = []
    for f in range(n):
        s, e = int(max(0, f / FPS - 0.05) * sr), int((f / FPS + 0.05) * sr)
        out.append(float(np.sqrt((x[s:e] ** 2).mean())) if e > s else 0.0)
    return out


def rest_frames(an):
    c = [(s, e) for s, e in an["silences"] if s >= 0.8 and e <= 10.6 and e - s >= 0.3]
    c = sorted(sorted(c, key=lambda x: x[1] - x[0], reverse=True)[:3])
    return [(round(s, 2), round(e, 2), int(round((s + e) / 2 * FPS))) for s, e in c]


def cont_diff(small, rows_skip=None):
    d = []
    for i in range(len(small) - 1):
        a = np.abs(small[i + 1] - small[i])
        if rows_skip:
            a = np.delete(a, np.s_[rows_skip[0]:rows_skip[1]], axis=0)
        d.append(float(a.mean()))
    return d  # d[i] = 프레임 i→i+1 (보고 프레임 번호 i+1)


def sheet(keep, talk, rest, png):
    cells = []
    order = [(talk[0], "talk"), (rest[0], "rest"), (talk[1], "talk"), (rest[1], "rest"), (talk[2], "talk"), (rest[2], "rest")]
    for f, k in order:
        img = keep[f]; c = np.full((780, 780, 3), 128, np.uint8); c[:] = crop(img, FACE); cells.append(lab(c, f"f{f:03d} {k}"))
    row2 = []
    for f, k in order:
        c = np.full((780, 780, 3), 128, np.uint8); m = crop(keep[f], MOUTH); c[:m.shape[0], :m.shape[1]] = m; row2.append(lab(c, f"f{f:03d} {k}"))
    cv2.imwrite(str(OUT / "verify_259_mouth_sheet.png"), grid(cells + row2, 6))
    eye = [lab(cv2.resize(crop(keep[f], EYE), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC), f"f{f:03d}") for f in (0, 50, 100, 150, 200, 250)]
    cv2.imwrite(str(OUT / "anchor_studio_259_eye_strip.png"), grid(eye, 6))
    cv2.imwrite(str(OUT / "verify_259_vs_png.png"), np.vstack([lab(crop(png, FACE), "PNG"), lab(crop(keep[100], FACE), "final f100")]))
    cv2.imwrite(str(OUT / "verify_259_full_frames.png"), grid([lab(cv2.resize(keep[f], (270, 480), interpolation=cv2.INTER_AREA), f"f{f}") for f in (0, 100, 200, 299)], 4))


def main():
    an = voice_timeline.analyze(schema.AUDIO); rest = rest_frames(an)
    talk = [int(round(t * FPS)) for t in TALK_T]
    need = {0, 20, 50, 100, 150, 175, 200, 250, 275, 299} | set(talk) | {r[2] for r in rest}
    F, D = series(FINAL, need), series(DRV, need)
    png = cv2.imread(str(ROOT / schema.BASE_SOURCE)); png = cv2.resize(png, (1080, 1920), interpolation=cv2.INTER_AREA) if png.shape[:2] != (1920, 1080) else png; sheet(F["keep"], talk, [r[2] for r in rest], png)
    g = {"rest_measured": [{"start": r[0], "end": r[1], "frame": r[2], "t": round(r[2] / FPS, 2)} for r in rest], "talk_frames": talk}
    p = probe(FINAL)
    g["g1_spec"] = {**p, "frames_read": F["n"], "pass": p["w"] == 1080 and p["h"] == 1920 and p["fps"] == "25/1" and abs(p["duration"] - 12.0) <= 0.04
                    and p["vcodec"] == "h264" and p["acodec"] == "aac" and F["n"] == 300 and p["faststart"]}
    fd, dd = F["dark"][:276], D["dark"][:276]
    g["g2_blink0"] = {"final_range": round(max(fd) - min(fd), 4), "final_min": round(min(fd), 4), "final_max": round(max(fd), 4), "runs_thr010": count_runs(fd),
                      "driving_range": round(max(dd) - min(dd), 4), "per_frame_final": {n: round(F["dark"][n], 4) for n in (0, 50, 100, 150, 200, 250)},
                      "per_frame_driving": {n: round(D["dark"][n], 4) for n in (0, 50, 100, 150, 200, 250)}, "ref_258": {"open": 0.1402, "closed": 0.0843}}
    g["g2_blink0"]["pass"] = g["g2_blink0"]["final_range"] <= 0.012 and g["g2_blink0"]["runs_thr010"] == 0
    k = F["keep"]; top, bot = (420, 820, 150, 930), (1060, 1200, 150, 930)
    pairs = [(20, 100), (100, 200), (20, 200)]
    mads = [max(mad(k[a], k[b], top), mad(k[a], k[b], bot)) for a, b in pairs]
    ssims = [min(ssim(k[a], k[b], top)[0], ssim(k[a], k[b], bot)[0]) for a, b in pairs]
    cd = cont_diff(F["small"][:276], (205, 265)); eyes = [(n, mad(k[n], D["keep"][n], EYE), abs(dark_ratio(k[n]) - dark_ratio(D["keep"][n])), ssim(k[n], D["keep"][n], EYE)[0]) for n in (0, 50, 100, 150, 200, 250)]
    g["g3_static"] = {"time_mad_max": round(max(mads), 3), "time_ssim_min": round(min(ssims), 4), "cont_diff_max_nomouth": round(max(cd), 3), "cont_diff_max_frame": int(np.argmax(cd)) + 1, "cont_diff_276_299_max_info_only": round(max(cont_diff(F["small"])[275:], default=0), 3),
                      "vs_driving_eye_mad_max": round(max(e[1] for e in eyes), 3), "vs_driving_dark_diff_max": round(max(e[2] for e in eyes), 4),
                      "vs_driving_eye_ssim_record_only": [round(e[3], 4) for e in eyes], "ssim_note": "MuseTalk 재합성 하한(#258 0.9468) 때문에 판정 제외·기록만"}
    g["g3_static"]["pass"] = max(mads) <= 0.8 and min(ssims) >= 0.99 and max(cd) <= 2.0 and g["g3_static"]["vs_driving_eye_mad_max"] <= 4.0 and g["g3_static"]["vs_driving_dark_diff_max"] <= 0.02
    md = [float(np.abs(F["mouth"][i].astype(np.float32) - D["mouth"][i].astype(np.float32)).mean()) for i in range(276)]
    insil = lambda f: any(s <= f / FPS <= e for s, e in an["silences"])  # noqa: E731
    rms = audio_rms(276); r = float(np.corrcoef(md, rms)[0, 1])
    talkmed = float(np.median([md[i] for i in range(276) if not insil(i)]))
    rd = [md[x[2]] for x in rest]
    g["g4_mouth"] = {"diff_t2_t4_t7": {t: round(md[int(t * FPS)], 2) for t in (2.0, 4.0, 7.0)}, "t_in_silence": {t: insil(int(t * FPS)) for t in (2.0, 4.0, 7.0)},
                     "corr_r": round(r, 3), "rest_diffs": [round(v, 2) for v in rd], "talk_median": round(talkmed, 2)}
    g["g4_mouth"]["pass1"] = all(v >= 3.0 for v in g["g4_mouth"]["diff_t2_t4_t7"].values()); g["g4_mouth"]["pass2"] = abs(r) >= 0.25
    g["g4_mouth"]["pass3"] = len(rd) == 3 and all(v <= 2.0 and v <= talkmed / 3 for v in rd)
    sd = cont_diff(F["small"]); cut = lambda a, b: max(sd[a - 1:b], default=0)  # noqa: E731
    g["g6_seam"] = {"all_max_to295": round(cut(1, 295), 2), "frame_to295": int(np.argmax(sd[:295])) + 1, "to275_max": round(cut(1, 275), 2), "fade_296_299_max": round(max(sd[295:]), 2)}
    g["g6_seam"]["verdict"] = "pass" if g["g6_seam"]["all_max_to295"] <= 12 else "caution" if g["g6_seam"]["all_max_to295"] <= 20 else "fail"
    g["g7_watermark"] = {"max_lum": max(F["wm"]), "pass": max(F["wm"]) <= 200}
    g["visual_pending"] = ["g5 mouth", "g8 same-person/composition"]
    (OUT / "gates_stage7.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(g, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
