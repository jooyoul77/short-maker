"""#255 검증 게이트(CPU). 수치만 남기고 판정은 사람이 한다.
python -m studio.anchor_tuner.stage3_gates --precheck      # 렌더 전: 홍채 측정식 자기보정(합성 -2.0) + 그래프 중간 프레임 실측
python -m studio.anchor_tuner.stage3_gates                 # 렌더 후: §6 전체 게이트 + 이미지 시트"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim

from . import eyelid_curve as EC, face as F, landmarks as L, motion as M, mouth_musetalk as MM, schema, voice_timeline
from .stage2_gates import CROP, gray, phase_sign, rd, track

ROOT = schema.ROOT; FPS = 25
WD = ROOT / "work" / "anchor_studio_255"; OUT = ROOT / "rendered" / "anchor_studio_255"
S1_MP4 = ROOT / "rendered" / "anchor_studio_stage1_12s.mp4"; S1_RES = ROOT / "work" / "anchor_studio_253" / "result.json"
S1_CFG = schema.CONFIG_DIR / "anchor_studio_stage1_v1.json"
CFG3 = schema.CONFIG_DIR / "anchor_tuning_stage3_v1.json"


def _pt(A, xy): return A @ np.array([xy[0], xy[1], 1.0])


def _affine(pose, center):
    A = cv2.getRotationMatrix2D(center, pose["rot"], 1.0); A[0, 2] += pose["dx"]; A[1, 2] += pose["dy"]
    return A


# ---------- ③④ 눈꺼풀 p2p · 홍채 잔여 (stage1/2 와 같은 p2p 식, 홍채 잔여는 #255 수정식) ----------
def eye_metrics(cl, A, base0, P2):
    Y, X = np.mgrid[0:L.H, 0:L.W]; ent = {}; g = gray(cl).astype(np.float32)
    for spec, name, kk in ((L.EYE_L, "left", "R"), (L.EYE_R, "right", "L")):
        c0 = P2[spec["iris"]]; r = float(np.mean(np.linalg.norm(P2[spec["ring"]] - c0, axis=1))); ce = _pt(A, c0)
        ref = np.median(base0[((X - c0[0]) ** 2 + (Y - c0[1]) ** 2 <= (r * 0.6) ** 2)].reshape(-1, 3), axis=0)
        fu, fl, xa, xb = EC.curves(P2, kk); yc = np.full(L.W, np.nan, np.float32); ys_ = []
        for x in range(int(np.ceil(xa)) + 4, int(xb) - 3):
            xs_ = int(round(x + A[0, 2])); y0 = int(fu(x) + A[1, 2]) - 12; y1 = int(fl(x) + A[1, 2]) + 8
            yc[xs_] = y0 + int(g[y0:y1, xs_].argmin())
            w = np.clip(255 - g[y0:y1, xs_] - 120, 0, None)
            if w.sum() > 0: ys_.append(y0 + (w * np.arange(len(w))).sum() / w.sum())
        yc = np.where(np.isnan(yc), np.nanmean(yc), yc)
        disc = ((X - ce[0]) ** 2 + (Y - ce[1]) ** 2) <= (r * 0.85) ** 2
        far = np.abs(Y - yc[None, :]) > 6.0
        ent[f"iris_residual_{name}"] = int(((np.linalg.norm(cl.astype(np.float32) - ref, axis=2) < 30) & disc & far).sum())
        ent[f"p2p_{name}"] = round(float(max(ys_) - min(ys_)), 2) if ys_ else None
    return ent


# ---------- ⑤ 홍채 상대 이동(피부 패치 대비) ----------
def iris_rel(P2, ref_g, cur_g, half_i=None, half_s=24, search=12):
    out = {}
    for spec, name, corner, sgn in ((L.EYE_L, "left", 33, -1), (L.EYE_R, "right", 263, +1)):
        ic = P2[spec["iris"]]; r = float(np.mean(np.linalg.norm(P2[spec["ring"]] - ic, axis=1))); h = int(round(half_i or r))
        sc = P2[corner] + np.array([sgn * 14.0, 0.0])
        idx, idy, _ = track(ref_g, cur_g, ic[0], ic[1], half=h, search=search); sdx, sdy, _ = track(ref_g, cur_g, sc[0], sc[1], half=half_s, search=search)
        out[name] = {"rel_dx": round(float(idx - sdx), 2), "rel_dy": round(float(idy - sdy), 2), "patch_half": h}
    return out


def calibrate(base0, P2, eyes):
    """합성 정답: iris_shift dx=-2.0 → 측정식이 -2.0±0.4 를 내는 패치 크기를 고른다. 시도한 값을 모두 남긴다."""
    f = base0.copy()
    for e in eyes: M.iris_shift(e, f, base0, -2.0)
    rg, cg = gray(base0), gray(f); irs = float(np.mean([e.irs for e in eyes])); tried = []
    for fr in (1.0, 0.8, 1.2, 0.6, 1.5, 2.0):
        h = max(int(round(irs * fr)), 6); m = iris_rel(P2, rg, cg, h); mean = float(np.mean([m["left"]["rel_dx"], m["right"]["rel_dx"]]))
        tried.append({"patch_half": h, "left": m["left"]["rel_dx"], "right": m["right"]["rel_dx"], "mean": round(mean, 2)})
        if abs(mean + 2.0) <= 0.4:
            return {"ok": True, "patch_half": h, "irs": round(irs, 2), "tried": tried}
    return {"ok": False, "patch_half": None, "irs": round(irs, 2), "tried": tried}


def lid_gap_change(P2, ref_g, cur_g):
    res = {}
    for spec, name in ((L.EYE_L, "left"), (L.EYE_R, "right")):
        up, lo = P2[spec["upper"]][4], P2[spec["lower"]][4]
        _, du, _ = track(ref_g, cur_g, up[0], up[1], half=8, search=10); _, dl, _ = track(ref_g, cur_g, lo[0], lo[1], half=8, search=10)
        res[name] = round(float(dl - du), 2)
    return res


def graph_mid_frame(cfg, base0, P2, eyes, t=None):
    win = cfg["timeline"]["gaze_windows"][0]; t = t if t is not None else (win["start"] + win["end"]) / 2
    center = (float(P2[168][0]), float(P2[168][1])); mask = M.head_mask(P2)
    ps = M.pose2(t, cfg["motion"], [], cfg["timeline"]["gaze_windows"]); f = base0.copy()
    for e in eyes: M.iris_shift(e, f, base0, round(ps["iris"], 1))
    return M.warp_head(f, f, center, ps["rot"], ps["dx"], ps["dy"], mask), ps, t


def precheck(cfg_path=CFG3):
    cfg = schema.load_config(cfg_path); base0, P2, _ = F.apply_face(cfg["face"])
    eyes = [M.Eye(base0, P2, L.EYE_L), M.Eye(base0, P2, L.EYE_R)]
    cal = calibrate(base0, P2, eyes); h = cal["patch_half"] or int(cal["irs"])
    fr, ps, t = graph_mid_frame(cfg, base0, P2, eyes)
    mid = iris_rel(P2, gray(base0), gray(fr), h)
    r = {"calibration": cal, "graph_mid_t": round(t, 3), "pose": {k: round(v, 3) for k, v in ps.items()}, "graph_mid_rel": mid,
         "lid_gap_change_px": lid_gap_change(P2, gray(base0), gray(fr)), "config_graph_iris": cfg["motion"]["gaze"]["graph"]["iris"]}
    print(json.dumps(r, ensure_ascii=False, indent=1)); return r


# ---------- 렌더 후 게이트 ----------
def eye_series(mp4):
    cap = cv2.VideoCapture(str(mp4)); x0, x1, y0, y1 = CROP; out = []
    while True:
        ok, b = cap.read()
        if not ok: break
        out.append(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)[y0:y1, x0:x1].astype(np.float32))
    cap.release(); return np.array(out)


def segments(mask, minlen=2):
    seg, st = [], None
    for i, m in enumerate(list(mask) + [False]):
        if m and st is None: st = i
        if not m and st is not None:
            if i - st >= minlen: seg.append((st, i - 1))
            st = None
    return seg


def crop_eye(f, k=2):
    x0, x1, y0, y1 = CROP; return cv2.resize(f[y0:y1, x0:x1], None, fx=k, fy=k, interpolation=cv2.INTER_LANCZOS4)


def save(path, rgb): cv2.imwrite(str(path), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))


def label(img, txt):
    o = img.copy(); cv2.putText(o, txt, (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2, cv2.LINE_AA); return o


def align(frame, pose, center):
    A = _affine(pose, center); return cv2.warpAffine(frame, A, (L.W, L.H), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def run():
    allr = json.loads((WD / "variants_result.json").read_text(encoding="utf-8")); R = allr["results"]; fid = allr["eye_frames"]
    cfg = schema.load_config(CFG3); tl, motion = cfg["timeline"], cfg["motion"]; OUT.mkdir(parents=True, exist_ok=True)
    base0, P2, _ = F.apply_face(cfg["face"]); P = L.load(); center = (float(P2[168][0]), float(P2[168][1]))
    eyes = [M.Eye(base0, P2, L.EYE_L), M.Eye(base0, P2, L.EYE_R)]; win = tl["gaze_windows"]
    g, ok = {"config": allr["config"], "bbox_history": allr["bbox_history"]}, {}
    finals = {v: Path(r.get("final") or r.get("fallback")) for v, r in R.items()}
    # ① ffprobe
    g["1_ffprobe"] = {}
    for v, f in finals.items():
        pj = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,codec_type,width,height,r_frame_rate:format=duration", "-of", "json", str(f)], capture_output=True, text=True).stdout)
        vs = next(s for s in pj["streams"] if s["codec_type"] == "video"); au = [s for s in pj["streams"] if s["codec_type"] == "audio"]; d = float(pj["format"]["duration"])
        g["1_ffprobe"][v] = {"size": [vs["width"], vs["height"]], "fps": vs["r_frame_rate"], "duration_s": d, "video": vs["codec_name"], "audio": [a["codec_name"] for a in au]}
        ok[f"1_ffprobe_{v}"] = (vs["width"], vs["height"]) == (1080, 1920) and vs["r_frame_rate"] == "25/1" and abs(d - 12.0) <= 0.04 and vs["codec_name"] == "h264" and bool(au) and au[0]["codec_name"] == "aac"
    # ② 깜빡임 횟수(눈 박스, A 대비) · 간격 · 쉼 · RMS
    es = {v: eye_series(f) for v, f in finals.items()}; ed = {v: eye_series(R[v]["driving"]) for v in R}
    noise = float(np.abs(es["A"][:len(ed["A"])] - ed["A"][:len(es["A"])]).mean(axis=(1, 2)).max())
    thr = max(3 * noise, 4.0); starts = [b["t"] for b in tl["blinks"]]; gaps = [round(b - a, 3) for a, b in zip(starts, starts[1:])]
    an = voice_timeline.analyze(tl["audio"], tl["duration_s"]); ver = voice_timeline.build_stage3(an, motion)["verify"]
    cnt = {}
    for v in R:
        n = min(len(es[v]), len(es["A"])); d = np.abs(es[v][:n] - es["A"][:n]).mean(axis=(1, 2)) if v != "A" else np.abs(es["A"][:len(ed["A"])] - ed["A"][:len(es["A"])]).mean(axis=(1, 2))
        if v == "C":
            ps = R["C"]["poses_dx_dy_rot_iris"]; mv = np.array([abs(p[0]) + abs(p[1]) + abs(p[3]) > 0.05 for p in ps] + [False] * 400)[:n]; d = np.where(mv, 0, d)
        cnt[v] = {"segments": [(a, b) for a, b in segments(d > thr)], "max_diff": round(float(d.max()), 2)}
    g["2_blink"] = {"noise_A_vs_driving": round(noise, 3), "thr": round(thr, 2), "per_variant": cnt, "starts": starts, "gaps": gaps, "verify": ver,
                    "silences": [[round(s, 3), round(e, 3)] for s, e in an["silences"]], "reasons": [b["reason"] for b in tl["blinks"]]}
    ok["2_A_zero_blink"] = len(cnt["A"]["segments"]) == 0
    for v in ("B", "C"): ok[f"2_{v}_two_blinks"] = len([s for s in cnt[v]["segments"] if s[0] / FPS > 3.5]) == 2 and all(3.0 <= x <= 5.0 for x in gaps)
    ok["2_in_silence_rms"] = all(x["inside_silence_pm0.1"] and x["below_-35dB"] for x in ver)
    # ③④ 새 값(워프 전·인코딩 전) vs #253 mp4 같은 식
    I2 = np.float64([[1, 0, 0], [0, 1, 0]]); m253 = None; s1 = json.loads(S1_RES.read_text(encoding="utf-8")); c1 = schema.load_config(S1_CFG)
    ev1 = M.shift_events(c1["timeline"]["auto"], c1["timeline"]["manual_offsets"]); i253 = s1["eye_frames"]["closed"]
    st = MM.motion_state(c1, ev1, i253 / FPS); A1 = cv2.getRotationMatrix2D(center, st["rot"], 1.0); A1[0, 2] += st["dx"]; A1[1, 2] += st["dy"]
    m253 = eye_metrics(rd(S1_MP4, i253), A1, base0, P2)
    new = {"depth1.0": eye_metrics(EC.frame_for(base0, P2, 1.0), I2, base0, P2), "depth0.8": eye_metrics(EC.frame_for(base0, P2, 0.8), I2, base0, P2)}
    p253 = max(m253["p2p_left"], m253["p2p_right"]); res253 = max(m253["iris_residual_left"], m253["iris_residual_right"])
    g["3_4_eyelid"] = {"measure_253_mp4": m253, "new_prewarp": new, "p2p_253": p253, "iris_residual_253": res253}
    for k, m in new.items():
        for s in ("left", "right"):
            ok[f"3_p2p_{k}_{s}"] = 4.0 <= m[f"p2p_{s}"] <= 9.0 and abs(m[f"p2p_{s}"] - m253[f"p2p_{s}"]) <= 1.0
            ok[f"4_residual_{k}_{s}"] = m[f"iris_residual_{s}"] <= max(1, m253[f"iris_residual_{s}"])
    # ⑤ 홍채 상대 이동
    cal = calibrate(base0, P2, eyes); h = cal["patch_half"] or int(cal["irs"]); ok["5_calibration_-2.0_pm0.4"] = cal["ok"]
    fr, ps, tm = graph_mid_frame(cfg, base0, P2, eyes); im = int(round(tm * FPS)); rg = gray(base0)
    pre = iris_rel(P2, rg, gray(fr), h)
    mpa = {v: iris_rel(P2, rg, gray(rd(finals[v], im)), h) for v in ("B", "C")}
    # 최종 mp4 는 고개 이동분을 피부 패치로 상쇄 → 상대값
    gm = float(np.mean([abs(mpa["C"][s]["rel_dx"]) for s in ("left", "right")])); bm = float(np.mean([abs(mpa["B"][s]["rel_dx"]) for s in ("left", "right")]))
    lg = lid_gap_change(P2, rg, gray(rd(finals["C"], im)))
    g["5_iris"] = {"calibration": cal, "graph_mid_t": round(tm, 3), "frame": im, "pose": ps, "C_prewarp_encode_rel": pre, "final_mp4_rel": mpa, "C_abs_mean": round(gm, 2), "B_abs_mean": round(bm, 2), "lid_gap_change_C": lg}
    ok["5_C_2.0_to_2.5"] = 2.0 <= gm <= 2.5; ok["5_B_le_0.4"] = bm <= 0.4; ok["5_lid_gap_le_1"] = all(abs(x) <= 1.0 for x in lg.values())
    # ⑥ 얼굴 SSIM (C 그래프 프레임, pose 정렬) · 상반부 SSIM · 배경
    o = P[L.OVAL]; bx = (int(o[:, 0].min()), int(o[:, 1].min()), int(o[:, 0].max()), int(o[:, 1].max()))
    fc, fb = rd(finals["C"], im), rd(finals["B"], im); pose = {"dx": ps["dx"], "dy": ps["dy"], "rot": ps["rot"]}; al = align(fc, pose, center)
    sl = lambda a: a[bx[1]:bx[3], bx[0]:bx[2]]
    s_al = float(ssim(sl(al), sl(fb), channel_axis=2, data_range=255)); s_raw = float(ssim(sl(fc), sl(fb), channel_axis=2, data_range=255))
    y1 = int(max(P[L.EYE_L["lower"]][:, 1].max(), P[L.EYE_R["lower"]][:, 1].max())) + 25; up = {}
    for v in R:
        idx = list(range(0, 276, 12)); s = [ssim(rd(finals[v], i)[bx[1]:y1, bx[0]:bx[2]], rd(R[v]["driving"], i)[bx[1]:y1, bx[0]:bx[2]], channel_axis=2, data_range=255) for i in idx]
        up[v] = {"min": round(float(min(s)), 4), "mean": round(float(np.mean(s)), 4)}; ok[f"6_upper_ssim_{v}"] = min(s) >= 0.95
    g["6_face"] = {"box": bx, "C_graph_vs_B_aligned": round(s_al, 4), "unaligned": round(s_raw, 4), "upper_final_vs_driving": up, "outside_mask_max_diff": {v: R[v]["outside_mask_max_diff"] for v in R}}
    ok["6_face_ssim_ge_0.90"] = s_al >= 0.90; ok["6_background_zero"] = all((R[v]["outside_mask_max_diff"] or 0) == 0 for v in ("C",))
    # ⑦ 입
    mp = P[L.MOUTH_OUTER]; mb = (int(mp[:, 0].min()) - 40, int(mp[:, 1].min()) - 40, int(mp[:, 0].max()) + 40, int(mp[:, 1].max()) + 40)
    def mouth(mp4, t, v=None):
        i = int(round(t * FPS)); f = rd(mp4, i)
        if v == "C":
            p = M.pose2(i / FPS, motion, [], win); f = align(f, {"dx": p["dx"], "dy": p["dy"], "rot": p["rot"]}, center)
        return f[mb[1]:mb[3], mb[0]:mb[2]]
    sm = lambda a, b: float(ssim(a, b, channel_axis=2, data_range=255)); mo = {"vs253": {}, "AB_C": {}}
    for v in R:
        mo["vs253"][v] = [round(sm(mouth(finals[v], t, v), mouth(S1_MP4, t)), 4) for t in (1.5, 4.0, 7.0)]
        ok[f"7_mouth_vs253_{v}"] = min(mo["vs253"][v]) >= 0.90
    for a, b in (("A", "B"), ("A", "C"), ("B", "C")):
        mo["AB_C"][a + b] = [round(sm(mouth(finals[a], t, a), mouth(finals[b], t, b)), 4) for t in (1.5, 4.0, 7.0)]
        ok[f"7_mouth_{a}{b}_ge_0.97"] = min(mo["AB_C"][a + b]) >= 0.97
    g["7_mouth"] = mo
    # 이미지
    names = {"open": "open", "peak": "peak", "reopen": "reopen"}; rows = []
    for v in R:
        tiles = []
        for k in names:
            c = crop_eye(rd(finals[v], fid[k])); save(OUT / f"anchor_studio_255_{v}_eye_{k}.png", c); tiles.append(label(c, f"{v} {k} f{fid[k]}"))
        save(OUT / f"anchor_studio_255_{v}_eye_strip_3.png", np.vstack(tiles)); rows.append(np.hstack(tiles))
        ts = [0.3, 2.0, 3.0, 4.3, 6.0, 7.6, 9.5]; fs = [cv2.resize(rd(finals[v], int(t * FPS))[bx[1]:bx[3], bx[0]:bx[2]], (160, 220)) for t in ts]
        save(OUT / f"anchor_studio_255_{v}_face_montage.png", np.hstack([label(f, f"{t}s") for f, t in zip(fs, ts)]))
    save(OUT / "anchor_studio_255_eye_abc_3x3.png", np.vstack(rows))
    a_full, a_80 = EC.frame_for(base0, P2, 1.0), EC.frame_for(base0, P2, 0.8)
    save(OUT / "anchor_studio_255_blink_depth_full_vs_80.png", np.hstack([label(crop_eye(a_full), "depth 1.0"), label(crop_eye(a_80), "depth 0.8")]))
    k3 = lambda f: cv2.resize(f[CROP[2]:CROP[3], CROP[0]:CROP[1]], None, fx=3, fy=3, interpolation=cv2.INTER_LANCZOS4)
    save(OUT / "anchor_studio_255_C_eye_front_vs_graph.png", np.vstack([label(k3(rd(finals["C"], 25)), "front 1.0s"), label(k3(fc), f"graph {tm:.2f}s")]))
    # ⑧
    g["pass"] = ok
    def var(v): return [k for k, x in ok.items() if not x and (f"_{v}" in k or k.startswith(("5_", "6_face", "3_", "4_")) and v == "C")]
    g["8_checklist"] = {v: {"겹친 눈동자": "통과" if all(x for k, x in ok.items() if k.startswith("4_")) else "미달", "이상한 눈꺼풀 움직임": "통과" if all(x for k, x in ok.items() if k.startswith("3_")) else "미달",
                           "얼굴이 다른 사람": "통과" if ok["6_face_ssim_ge_0.90"] and ok[f"6_upper_ssim_{v}"] else "미달", "입 모양 악화": "통과" if ok[f"7_mouth_vs253_{v}"] else "미달",
                           "무서운 눈": "육안 대기", "갑자기 늙어 보임": "육안 대기"} for v in R}
    (OUT / "gates_stage3.json").write_text(json.dumps(g, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    (OUT / "gates_stage3_calibration.json").write_text(json.dumps(g["5_iris"], ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    cfgv = {"blinks": tl["blinks"], "gaze_windows": win, "warnings": tl.get("stage2_warnings"), "verify": ver, "variants": cfg["mouth"]["variants"], "eye_frames": fid}
    (OUT / "timeline_stage3.json").write_text(json.dumps(cfgv, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"pass": ok, "checklist": g["8_checklist"]}, ensure_ascii=False, indent=1)); return g


if __name__ == "__main__":
    precheck() if "--precheck" in sys.argv else run()
