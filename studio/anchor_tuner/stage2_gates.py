"""#254 검증 게이트·프레임 추출(CPU). 수치만 남기고 판정은 사람이 한다.
python -m studio.anchor_tuner.stage2_gates <final.mp4> <result.json> <outdir> [config.json]"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim

from . import eyelid_curve as EC, face as F, landmarks as L, motion as M, schema, voice_timeline

CROP = (450, 670, 550, 620)          # x0,x1,y0,y1 눈 박스(#250~#253 공통)
FPS = 25
ROOT = schema.ROOT


def rd(mp4, i):
    cap = cv2.VideoCapture(str(mp4)); cap.set(cv2.CAP_PROP_POS_FRAMES, i); ok, b = cap.read(); cap.release()
    if not ok:
        raise RuntimeError(f"프레임 {i} 읽기 실패: {mp4}")
    return cv2.cvtColor(b, cv2.COLOR_BGR2RGB)


def gray(f): return cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)


def _eyebox(f):
    x0, x1, y0, y1 = CROP
    return gray(f)[y0:y1, x0:x1].astype(np.float32)


def _raw_phase(a, b):
    win = cv2.createHanningWindow((a.shape[1], a.shape[0]), cv2.CV_32F)
    (dx, dy), resp = cv2.phaseCorrelate(a, b, win)
    return dx, dy, resp


def phase_sign():
    """cv2.phaseCorrelate(a,b) 부호 규약 실측: b 를 a 보다 (오른쪽 +3, 아래 +2) 로 밀어 놓고 측정. 반환 (부호곱, 원값)."""
    rng = np.random.default_rng(1)
    a = cv2.GaussianBlur(rng.random((70, 220)).astype(np.float32), (0, 0), 2.0)
    b = np.roll(np.roll(a, 3, axis=1), 2, axis=0)
    dx, dy, _ = _raw_phase(a, b)
    return (1.0 if dx > 0 else -1.0), (round(dx, 2), round(dy, 2))


def phase(a_rgb, b_rgb, sg=1.0):
    """b 가 a 보다 (오른쪽 +, 아래 +) 로 얼마나 이동했나(눈 박스, px)."""
    dx, dy, resp = _raw_phase(_eyebox(a_rgb), _eyebox(b_rgb))
    return sg * dx, sg * dy, resp


def track(ref_g, cur_g, cx, cy, half=24, search=20):
    """cx,cy 중심 48x48 패치를 cur 에서 ±search 안에서 matchTemplate(TM_CCOEFF_NORMED)로 추적 → (dx,dy,상관)."""
    x0, y0 = int(round(cx)) - half, int(round(cy)) - half
    tpl = ref_g[y0:y0 + 2 * half, x0:x0 + 2 * half]
    win = cur_g[y0 - search:y0 + 2 * half + search, x0 - search:x0 + 2 * half + search]
    r = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED)
    _, mv, _, loc = cv2.minMaxLoc(r); dx, dy = float(loc[0] - search), float(loc[1] - search)
    x, y = loc
    if 0 < x < r.shape[1] - 1:
        l, c, rr = r[y, x - 1], r[y, x], r[y, x + 1]; d = l - 2 * c + rr
        dx += 0.5 * (l - rr) / d if d else 0.0
    if 0 < y < r.shape[0] - 1:
        u, c, dn = r[y - 1, x], r[y, x], r[y + 1, x]; d = u - 2 * c + dn
        dy += 0.5 * (u - dn) / d if d else 0.0
    return dx, dy, float(mv)


def _affine(motion, ev, win, center, t):
    p = M.pose2(t, motion, ev, win)
    A = cv2.getRotationMatrix2D(center, p["rot"], 1.0); A[0, 2] += p["dx"]; A[1, 2] += p["dy"]
    return A, p


def _pt(A, xy): return A @ np.array([xy[0], xy[1], 1.0])


def run(final, res, outdir, cfg_path=None):
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    cfg = schema.load_config(cfg_path or schema.CONFIG_DIR / "anchor_tuning_stage2_v1.json")
    tl, motion = cfg["timeline"], cfg["motion"]
    base0, P2, _ = F.apply_face(cfg["face"]); P = L.load()
    ev = M.shift_events(tl["auto"], tl["manual_offsets"]); win = tl["gaze_windows"]
    center = (float(P2[168][0]), float(P2[168][1]))
    sg, sg_raw = phase_sign()
    g, ok = {}, {}
    # ① ffprobe
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,codec_type,width,height,r_frame_rate,sample_rate,bit_rate:format=duration", "-of", "json", str(final)], capture_output=True, text=True)
    pj = json.loads(p.stdout); v = next(s for s in pj["streams"] if s["codec_type"] == "video"); au = [s for s in pj["streams"] if s["codec_type"] == "audio"]
    dur = float(pj["format"]["duration"])
    g["1_ffprobe"] = {"size": [v["width"], v["height"]], "fps": v["r_frame_rate"], "duration_s": dur, "video": v["codec_name"], "audio": [a["codec_name"] for a in au]}
    ok["1_ffprobe"] = (v["width"], v["height"]) == (1080, 1920) and v["r_frame_rate"] == "25/1" and abs(dur - 12.0) <= 0.04 and v["codec_name"] == "h264" and bool(au) and au[0]["codec_name"] == "aac"
    # ② 깜빡임
    starts = [b["t"] for b in tl["blinks"]]; gaps = [round(b - a, 3) for a, b in zip(starts, starts[1:])]
    an = voice_timeline.analyze(tl["audio"], tl["duration_s"])
    insil = [any(s - 0.1 <= t <= e + 0.1 for s, e in an["silences"]) for t in starts]
    bf = res["blink_frames"]
    drv = res.get("driving")
    Y, X = np.mgrid[0:L.H, 0:L.W]

    def eye_metrics(cl, A):
        ent = {}
        for spec, name in ((L.EYE_L, "left"), (L.EYE_R, "right")):
            c0 = P2[spec["iris"]]; r = float(np.mean(np.linalg.norm(P2[spec["ring"]] - c0, axis=1))); ce = _pt(A, c0)
            disc = ((X - ce[0]) ** 2 + (Y - ce[1]) ** 2) <= r * r
            ref = np.median(base0[((X - c0[0]) ** 2 + (Y - c0[1]) ** 2 <= (r * 0.6) ** 2)].reshape(-1, 3), axis=0)
            lo = P2[spec["lower"]]; o = np.argsort(lo[:, 0])
            bot = np.interp(np.arange(L.W) - A[0, 2], lo[o, 0], lo[o, 1]) + A[1, 2]
            band = np.abs(Y - bot[None, :]) <= 4.0
            ent[f"iris_like_closed_{name}"] = int(((np.linalg.norm(cl.astype(np.float32) - ref, axis=2) < 40) & disc & ~band).sum())
        gg = gray(cl).astype(np.float32)
        for kk, name in (("R", "p2p_right"), ("L", "p2p_left")):
            fu, fl, xa, xb = EC.curves(P2, kk); ys_ = []
            for x in range(int(np.ceil(xa)) + 4, int(xb) - 3):
                xs_ = int(round(x + A[0, 2])); y0 = int(fu(x) + A[1, 2]) - 12; y1 = int(fl(x) + A[1, 2]) + 8
                w = np.clip(255 - gg[y0:y1, xs_] - 120, 0, None)
                if w.sum() > 0: ys_.append(y0 + (w * np.arange(len(w))).sum() / w.sum())
            ent[name] = round(float(max(ys_) - min(ys_)), 2) if ys_ else None
        return ent
    cl_all = []
    I2 = np.float64([[1, 0, 0], [0, 1, 0]]); pre_closed = EC.frame_for(base0, P2, 1.0)
    for k, b in enumerate(bf):
        A, _ = _affine(motion, ev, win, center, b["closed"] / FPS)
        e = {"blink": k, "closed_frame": b["closed"], **eye_metrics(rd(final, b["closed"]), A)}
        e["driving_crf16_pre_musetalk"] = eye_metrics(rd(drv, b["closed"]), A)
        if k == 0:
            e["pre_encode_unwarped(#253 측정 방식)"] = eye_metrics(pre_closed, I2)
        cl_all.append(e)
    g["2_blink"] = {"count": len(starts), "starts": starts, "gaps": gaps, "start_inside_measured_silence_pm0.1": insil,
                    "reasons": [b["reason"] for b in tl["blinks"]], "silences": [[round(s, 3), round(e, 3)] for s, e in an["silences"]], "per_blink": cl_all}
    ok["2_blink_count_2to3"] = 2 <= len(starts) <= 3
    ok["2_blink_gaps_3to5"] = all(3.0 - 1e-6 <= x <= 5.0 + 1e-6 for x in gaps)
    ok["2_blink_start_in_silence"] = all(insil)
    ok["2_blink_iris_residual_le1"] = all(e[f"iris_like_closed_{s}"] <= 1 for e in cl_all for s in ("left", "right"))
    ok["2_blink_p2p_6to8"] = all(e[n] is not None and 6.0 <= e[n] <= 8.0 for e in cl_all for n in ("p2p_left", "p2p_right"))
    # ③ 시선
    t_ref = 1.2; i_ref = int(round(t_ref * FPS)); ref = rd(final, i_ref); ref_g = gray(ref).astype(np.float32)
    Aref, _ = _affine(motion, ev, win, center, t_ref)
    mids = {w["target"]: (w["start"] + w["end"]) / 2 for w in win}
    gz = {"phase_sign_check": {"raw_for_shift(+3,+2)": sg_raw, "applied_multiplier": sg}, "ref_frame": i_ref}
    for tgt, tm in mids.items():
        i = int(round(tm * FPS)); cur = rd(final, i); dx, dy, resp = phase(ref, cur, sg); cg = gray(cur).astype(np.float32)
        ent = {"frame": i, "t": round(i / FPS, 3), "eye_box_phase_dx": round(dx, 2), "eye_box_phase_dy": round(dy, 2), "response": round(resp, 3)}
        rel = {}
        for spec, name, corner, sgn in ((L.EYE_L, "left", 33, -1), (L.EYE_R, "right", 263, +1)):
            ic = _pt(Aref, P2[spec["iris"]]); sc = _pt(Aref, P2[corner] + np.array([sgn * 14.0, 0.0]))
            idx, idy, ic_ = track(ref_g, cg, ic[0], ic[1]); sdx, sdy, sc_ = track(ref_g, cg, sc[0], sc[1])
            rel[name] = {"iris_dx": round(idx, 2), "skin_dx": round(sdx, 2), "rel_dx": round(idx - sdx, 2), "rel_dy": round(idy - sdy, 2), "corr_iris": round(ic_, 3), "corr_skin": round(sc_, 3)}
        ent["iris_relative"] = rel
        if drv:   # 보정용: MuseTalk 를 거치기 전 드라이빙 영상에서 같은 측정(입 모듈이 홍채 이동을 깎는지 분리)
            ent["iris_relative_driving_pre_musetalk"] = iris_rel(P2, Aref, gray(rd(drv, i_ref)).astype(np.float32), gray(rd(drv, i)).astype(np.float32))
        gz[tgt] = ent
    gg_, ss_ = gz["graph"], gz["script"]
    ok["3_graph_dx<=-3_dy<=-2"] = gg_["eye_box_phase_dx"] <= -3 and gg_["eye_box_phase_dy"] <= -2
    ok["3_script_dy>=2"] = ss_["eye_box_phase_dy"] >= 2
    ok["3_iris_relative_1to2.5"] = all(1.0 <= abs(gz[t]["iris_relative"][n]["rel_dx"]) <= 2.5 for t in ("graph", "script") for n in ("left", "right"))
    speech = voice_timeline.speech_segments(an["silences"], an["duration"])
    pts = [("sentence_start_%d" % (k + 1), s) for k, (s, _) in enumerate(speech)][2:] + [("last_sentence_end", speech[-1][1])]
    ret = {}
    for nm, tm in pts:
        i = int(round(tm * FPS)); dx, dy, _ = phase(ref, rd(final, i), sg)
        near_blink = any(b <= tm <= b + EC.BLINK_LEN for b in starts)
        ret[nm] = {"frame": i, "dx": round(dx, 2), "dy": round(dy, 2), "during_blink": near_blink}
    gz["return_to_front"] = ret
    ok["3_return_le1"] = all(max(abs(v["dx"]), abs(v["dy"])) <= 1.0 for v in ret.values())
    g["3_gaze"] = gz
    # ④ 얼굴
    o = P[L.OVAL]; fx0, fx1, fy0, fy1 = int(o[:, 0].min()), int(o[:, 0].max()), int(o[:, 1].min()), int(o[:, 1].max())
    uy1 = int(max(P[L.EYE_L["lower"]][:, 1].max(), P[L.EYE_R["lower"]][:, 1].max())) + 25
    drv = res.get("driving")
    idx = list(range(0, 276, 12)) + [b[k] for b in bf for k in ("half", "closed")]
    s_up = [ssim(rd(final, i)[fy0:uy1, fx0:fx1], rd(drv, i)[fy0:uy1, fx0:fx1], channel_axis=2, data_range=255) for i in idx]
    fs = {t: float(ssim(ref[fy0:fy1, fx0:fx1], rd(final, int(round(mids[t] * FPS)))[fy0:fy1, fx0:fx1], channel_axis=2, data_range=255)) for t in mids}
    g["4_face"] = {"upper_face_ssim_final_vs_driving": {"box": [fx0, fy0, fx1, uy1], "frames": len(idx), "min": float(min(s_up)), "mean": float(np.mean(s_up))},
                   "face_ssim_gaze_vs_front": fs, "face_box": [fx0, fy0, fx1, fy1], "outside_mask_max_abs_diff_pre_encode": res.get("outside_mask_max_diff")}
    ok["4_upper_ssim_ge_0.95"] = min(s_up) >= 0.95
    ok["4_face_gaze_ssim_ge_0.90"] = all(v >= 0.90 for v in fs.values())
    ok["4_outside_mask_zero"] = res.get("outside_mask_max_diff") == 0
    # ⑤ 입(#253 mp4 와 같은 t)
    s1 = next((p_ for p_ in (ROOT / "rendered" / "anchor_studio_stage1_12s.mp4", Path(r"G:\내 드라이브\shorts-queue\rendered\anchor_studio_253\anchor_studio_stage1_12s.mp4")) if p_.is_file()), None)
    mp = P[L.MOUTH_OUTER]; mx0, mx1, my0, my1 = int(mp[:, 0].min()) - 40, int(mp[:, 0].max()) + 40, int(mp[:, 1].min()) - 40, int(mp[:, 1].max()) + 40
    mo = {"stage1_mp4": str(s1) if s1 else None}
    if s1:
        for t in (1.5, 4.0, 7.0):
            i = int(round(t * FPS)); a, b = rd(final, i), rd(s1, i); _, pz = _affine(motion, ev, win, center, t)
            b2 = cv2.warpAffine(b, np.float32([[1, 0, pz["dx"]], [0, 1, pz["dy"]]]), (L.W, L.H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            mo[f"t{t}"] = {"ssim_raw": float(ssim(a[my0:my1, mx0:mx1], b[my0:my1, mx0:mx1], channel_axis=2, data_range=255)),
                           "ssim_aligned_by_pose_translation": float(ssim(a[my0:my1, mx0:mx1], b2[my0:my1, mx0:mx1], channel_axis=2, data_range=255)),
                           "pose_dx_dy": [round(pz["dx"], 2), round(pz["dy"], 2)]}
        ok["5_mouth_ssim_ge_0.90"] = all(mo[f"t{t}"]["ssim_raw"] >= 0.90 for t in (1.5, 4.0, 7.0))
    else:
        ok["5_mouth_ssim_ge_0.90"] = None
    g["5_mouth"] = mo
    # ⑥ 눈 밖 변화(인코딩 전)
    pre_c = EC.frame_for(base0, P2, 1.0); mask = np.zeros(base0.shape[:2], bool)
    for spec in (L.EYE_L, L.EYE_R):
        q = np.vstack([P2[spec["upper"]], P2[spec["lower"]]]); mask[int(q[:, 1].min()) - 40:int(q[:, 1].max()) + 40, int(q[:, 0].min()) - 20:int(q[:, 0].max()) + 20] = True
    g["6_outside_eye_max_abs_diff_pre_encode"] = int(np.abs(pre_c.astype(int) - base0.astype(int))[~mask].max())
    ok["6_outside_eye_zero"] = g["6_outside_eye_max_abs_diff_pre_encode"] == 0
    # 이미지
    b0 = bf[0]; x0c, x1c, y0c, y1c = CROP; tiles = []
    for nm, i in (("open", b0["open"]), ("half", b0["half"]), ("closed", b0["closed"])):
        c2 = cv2.resize(rd(final, i)[y0c:y1c, x0c:x1c], None, fx=2, fy=2, interpolation=cv2.INTER_LANCZOS4)
        cv2.imwrite(str(outdir / f"anchor_studio_stage2_eye_{nm}.png"), cv2.cvtColor(c2, cv2.COLOR_RGB2BGR)); tiles += [c2, np.full((6, c2.shape[1], 3), 255, np.uint8)]
    cv2.imwrite(str(outdir / "anchor_studio_stage2_eye_strip_3.png"), cv2.cvtColor(np.vstack(tiles[:-1]), cv2.COLOR_RGB2BGR))

    def lab(img, s):
        img = img.copy(); cv2.putText(img, s, (8, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 0), 2, cv2.LINE_AA); return img
    cols = []
    for t in (0.5, 2.4, 4.4, 6.6, 9.3, 11.0, 11.9):
        f = rd(final, min(int(round(t * FPS)), 299))[fy0 - 40:fy1 + 40, fx0 - 40:fx1 + 40]
        cols.append(lab(cv2.resize(f, (360, int(360 * f.shape[0] / f.shape[1])), interpolation=cv2.INTER_AREA), f"t={t}s"))
    hh = min(c.shape[0] for c in cols)
    cv2.imwrite(str(outdir / "stage2_face_montage.png"), cv2.cvtColor(np.hstack([c[:hh] for c in cols]), cv2.COLOR_RGB2BGR))
    z = []
    for nm, i in (("graph mid", int(round(mids["graph"] * FPS))), ("script mid", int(round(mids["script"] * FPS))), ("blink open", b0["open"]), ("blink half", b0["half"]), ("blink closed", b0["closed"])):
        z.append(lab(cv2.resize(rd(final, i)[y0c:y1c, x0c:x1c], None, fx=3, fy=3, interpolation=cv2.INTER_LANCZOS4), f"{nm} f{i}"))
    cv2.imwrite(str(outdir / "stage2_eye_zoom_3x.png"), cv2.cvtColor(np.vstack(z), cv2.COLOR_RGB2BGR))
    ok = {k: (None if v is None else bool(v)) for k, v in ok.items()}
    g["pass"] = ok
    g["7_checklist"] = {"무서운 눈": "육안 대기", "겹친 눈동자": "통과" if ok["2_blink_iris_residual_le1"] else "미달", "이상한 눈꺼풀 움직임": "통과" if ok["2_blink_p2p_6to8"] else "미달",
                        "얼굴이 다른 사람": "통과" if ok["4_face_gaze_ssim_ge_0.90"] and ok["4_upper_ssim_ge_0.95"] else "미달", "갑자기 늙어 보임": "육안 대기",
                        "입 모양 악화": {True: "통과", False: "미달", None: "측정 불가"}[ok["5_mouth_ssim_ge_0.90"]]}
    (outdir / "gates_stage2.json").write_text(json.dumps(g, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    return g


def iris_rel(P2, Aref, ref_g, cg):
    out = {}
    for spec, name, corner, sgn in ((L.EYE_L, "left", 33, -1), (L.EYE_R, "right", 263, +1)):
        ic = _pt(Aref, P2[spec["iris"]]); sc = _pt(Aref, P2[corner] + np.array([sgn * 14.0, 0.0]))
        idx, idy, _ = track(ref_g, cg, ic[0], ic[1]); sdx, sdy, _ = track(ref_g, cg, sc[0], sc[1])
        out[name] = {"rel_dx": round(float(idx - sdx), 2), "rel_dy": round(float(idy - sdy), 2)}
    return out


if __name__ == "__main__":
    a = sys.argv
    out = run(a[1], json.loads(Path(a[2]).read_text(encoding="utf-8")), a[3], a[4] if len(a) > 4 else None)
    print(json.dumps({"pass": out["pass"], "checklist": out["7_checklist"]}, ensure_ascii=False, indent=1))
