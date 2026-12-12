"""#253 검증 게이트·프레임 추출(CPU). python -m studio.anchor_tuner.stage1_gates <final.mp4> <driving.mp4> <result.json> <outdir>"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim

from . import eyelid_curve as EC, face as F, landmarks as L, mouth_musetalk as MM, schema, motion as M

CROP = (450, 670, 550, 620)


def rd(mp4, i):
    cap = cv2.VideoCapture(str(mp4)); cap.set(cv2.CAP_PROP_POS_FRAMES, i); ok, b = cap.read(); cap.release()
    if not ok:
        raise RuntimeError(f"프레임 {i}")
    return cv2.cvtColor(b, cv2.COLOR_BGR2RGB)


def gray(f): return cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)


def affine(cfg, ev, center, t):
    s = MM.motion_state(cfg, ev, t)
    A = cv2.getRotationMatrix2D(center, s["rot"], 1.0); A[0, 2] += s["dx"]; A[1, 2] += s["dy"]
    return A, s


def run(final, driving, res, outdir):
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    cfg = schema.load_config(schema.CONFIG_DIR / "anchor_studio_stage1_v1.json")
    base0, P2, _ = F.apply_face(cfg["face"]); P = L.load()
    ev = M.shift_events(cfg["timeline"]["auto"], cfg["timeline"]["manual_offsets"]); center = (float(P2[168][0]), float(P2[168][1]))
    fr = res["eye_frames"]; g = {}
    # ② 상반부 SSIM (최종 vs 드라이빙, 눈·이마 박스)
    o = P[L.OVAL]; x0, x1 = int(o[:, 0].min()), int(o[:, 0].max()); y0 = int(o[:, 1].min()); y1 = int(max(P[L.EYE_L["lower"]][:, 1].max(), P[L.EYE_R["lower"]][:, 1].max())) + 25
    idx = list(range(0, 276, 12)) + [fr["half"], fr["closed"], fr["closed"] + 4]
    s = [ssim(rd(final, i)[y0:y1, x0:x1], rd(driving, i)[y0:y1, x0:x1], channel_axis=2, data_range=255) for i in idx]
    g["2_upper_face_ssim"] = {"box": [x0, y0, x1, y1], "frames": len(idx), "min": float(min(s)), "mean": float(np.mean(s))}
    # ③ 눈
    eyes = []
    for spec, k in ((L.EYE_L, "L"), (L.EYE_R, "R")):
        eyes.append((spec, k))
    out = {}
    cl, op = rd(final, fr["closed"]), rd(final, fr["open"])
    Acl, scl = affine(cfg, ev, center, fr["closed"] / 25); Aop, sop = affine(cfg, ev, center, fr["open"] / 25)
    for spec, name in ((L.EYE_L, "left"), (L.EYE_R, "right")):
        c0 = P2[spec["iris"]]; r = float(np.mean(np.linalg.norm(P2[spec["ring"]] - c0, axis=1)))
        Y, X = np.mgrid[0:L.H, 0:L.W]
        ce = Acl @ np.array([c0[0], c0[1], 1.0])
        disc = ((X - ce[0]) ** 2 + (Y - ce[1]) ** 2) <= r * r
        core0 = ((X - c0[0]) ** 2 + (Y - c0[1]) ** 2) <= (r * 0.6) ** 2
        ref = np.median(base0[core0].reshape(-1, 3), axis=0)
        up = P2[spec["upper"]]; lo = P2[spec["lower"]]
        bot = np.interp(np.arange(L.W) - (Acl[0, 2]), lo[np.argsort(lo[:, 0]), 0], lo[np.argsort(lo[:, 0]), 1]) + Acl[1, 2]
        band = np.abs(Y - bot[None, :]) <= 4.0
        def cnt(img): return int(((np.linalg.norm(img.astype(np.float32) - ref, axis=2) < 40) & disc & ~band).sum())
        out[name] = {"iris_like_closed": cnt(cl), "disc_px": int(disc.sum())}
        # 뜬 프레임 홍채 무게중심(어두운 홍채 픽셀) vs 모션으로 예측한 위치
        devs = []
        for i in (0, 60, 150, 200, 260):
            A, _ = affine(cfg, ev, center, i / 25); f = rd(final, i); e = A @ np.array([c0[0], c0[1], 1.0])
            m = ((X - e[0]) ** 2 + (Y - e[1]) ** 2 <= (r * 1.05) ** 2) & (np.linalg.norm(f.astype(np.float32) - ref, axis=2) < 40)
            ys, xs = np.nonzero(m); devs.append([float(xs.mean() - e[0]), float(ys.mean() - e[1])] if len(xs) else None)
        out[name]["open_iris_centroid_dev_vs_motion_px"] = devs
        # 눈꺼풀 가장자리 p2p (감은 프레임, 어두운 줄 무게중심 y)
    gg = gray(cl).astype(np.float32)
    for k, name in (("R", "right"), ("L", "left")):
        fu, fl, xa, xb = EC.curves(P2, k); ys_ = []
        for x in range(int(np.ceil(xa)) + 4, int(xb) - 3):
            xs_ = int(round(x + Acl[0, 2])); yy0 = int(fu(x) + Acl[1, 2]) - 12; yy1 = int(fl(x) + Acl[1, 2]) + 8
            col = 255 - gg[yy0:yy1, xs_]; w = np.clip(col - 120, 0, None)
            if w.sum() > 0: ys_.append(yy0 + (w * np.arange(len(w))).sum() / w.sum())
        out.setdefault(name, {})["edge_p2p_px"] = float(max(ys_) - min(ys_)) if ys_ else None
    # 눈밖 변화(인코딩 전 정확값): 감은 프레임 vs 뜬 프레임, 눈 박스 밖
    pre_c, pre_o = EC.frame_for(base0, P2, 1.0), base0
    mask = np.zeros(base0.shape[:2], bool)
    for spec in (L.EYE_L, L.EYE_R):
        q = np.vstack([P2[spec["upper"]], P2[spec["lower"]]]); mask[int(q[:, 1].min()) - 40:int(q[:, 1].max()) + 40, int(q[:, 0].min()) - 20:int(q[:, 0].max()) + 20] = True
    out["outside_eye_max_abs_diff_pre_encode"] = int(np.abs(pre_c.astype(int) - pre_o.astype(int))[~mask].max())
    out["eye_shift_px"] = {"open": [round(sop["dx"], 2), round(sop["dy"], 2)], "closed": [round(scl["dx"], 2), round(scl["dy"], 2)]}
    g["3_eye"] = out
    # 눈 프레임·크롭 (최종 mp4 실제 프레임)
    x0c, x1c, y0c, y1c = CROP; tiles = []
    fr_half = rd(final, fr["half"])
    for nm, f in (("open", op), ("half", fr_half), ("closed", cl)):
        c2 = cv2.resize(f[y0c:y1c, x0c:x1c], None, fx=2, fy=2, interpolation=cv2.INTER_LANCZOS4)
        cv2.imwrite(str(outdir / f"anchor_studio_eye_{nm}.png"), cv2.cvtColor(c2, cv2.COLOR_RGB2BGR)); tiles += [c2, np.full((6, c2.shape[1], 3), 255, np.uint8)]
    cv2.imwrite(str(outdir / "anchor_studio_eye_strip_3.png"), cv2.cvtColor(np.vstack(tiles[:-1]), cv2.COLOR_RGB2BGR))
    # 입 클로즈업 + 보조 상관
    mp = P[L.MOUTH_OUTER]; mx0, mx1, my0, my1 = int(mp[:, 0].min()) - 40, int(mp[:, 0].max()) + 40, int(mp[:, 1].min()) - 40, int(mp[:, 1].max()) + 40
    for nm, t in (("t150", 1.5), ("t400", 4.0), ("t700", 7.0)):
        f = rd(final, int(round(t * 25))); c2 = cv2.resize(f[my0:my1, mx0:mx1], None, fx=2, fy=2, interpolation=cv2.INTER_LANCZOS4)
        cv2.imwrite(str(outdir / f"anchor_studio_mouth_{nm}.png"), cv2.cvtColor(c2, cv2.COLOR_RGB2BGR))
    ins = (my0 + 40 + (my1 - my0 - 80) // 4, my1 - 40 - (my1 - my0 - 80) // 4, mx0 + 40 + (mx1 - mx0 - 80) // 5, mx1 - 40 - (mx1 - mx0 - 80) // 5)
    dark = np.array([(gray(rd(final, i))[ins[0]:ins[1], ins[2]:ins[3]] < 90).mean() for i in range(276)])
    a = subprocess.run(["ffmpeg", "-v", "error", "-t", "11.05", "-i", str(MM.ROOT / schema.AUDIO), "-ac", "1", "-ar", "8000", "-f", "f32le", "-"], capture_output=True).stdout
    w = np.frombuffer(a, np.float32); rms = np.array([np.sqrt((w[int(i * 320):int((i + 1) * 320)] ** 2).mean() + 1e-12) for i in range(276)])
    g["4_mouth_aux"] = {"corr_dark_vs_rms": float(np.corrcoef(dark, rms)[0, 1]), "dark_std": float(dark.std()), "note": "보조 지표(입 안쪽 어두운 비율↔음성 RMS), 판정 근거 아님"}
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,r_frame_rate,duration,sample_rate,channels:format=duration", "-of", "json", str(final)], capture_output=True, text=True)
    g["1_ffprobe"] = json.loads(p.stdout)
    (outdir / "gates_stage1.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    return g


if __name__ == "__main__":
    final, drv, resj, od = sys.argv[1:5]
    print(json.dumps(run(final, drv, json.loads(Path(resj).read_text(encoding="utf-8")), od), ensure_ascii=False, indent=1))
