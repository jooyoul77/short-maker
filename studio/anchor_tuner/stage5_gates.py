"""#257 게이트(CPU). 257 vs 256A 두 열. 수치만 남기고 판정은 사람이 한다. 식을 바꾸면 리포트에 전/후를 적는다.
python -m studio.anchor_tuner.stage5_gates --strip   # 렌더 전: 정지 곡선 스트립 + 워프 전 게이트
python -m studio.anchor_tuner.stage5_gates           # 렌더 후: 전체 게이트 + 이미지"""
from __future__ import annotations

import contextlib
import json
import shutil
import subprocess
import sys

import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim

from . import eyelid_curve as EC, face as F, landmarks as L, schema
from . import stage4_gates as S4
from .stage4_gates import EYES, gray, label, read_frames, save, sub

ROOT = schema.ROOT
WD = ROOT / "work" / "anchor_studio_257"; OUT = ROOT / "rendered" / "anchor_studio_257"
CFG = schema.CONFIG_DIR / "anchor_tuning_stage5_v1.json"
MP4 = OUT / "anchor_studio_257_12s.mp4"
REF256 = ROOT / "rendered" / "anchor_studio_256" / "anchor_studio_256_A_upper80_12s.mp4"
A = 0.8


@contextlib.contextmanager
def geom257():
    """stage4_gates 의 측정 함수가 EC.upper_geom 을 부르므로 257 기하로 잠시 바꿔 끼운다(소스 파일은 그대로)."""
    old = EC.upper_geom; EC.upper_geom = EC.upper_geom257
    try: yield
    finally: EC.upper_geom = old


def brow_cols(P2, k):
    G = EC._G256(P2, k, 1.0); xs = G["xs"]; top = int(np.floor(min(P2[i][1] for i in EC.BROW_UP[k]))) - 4
    low = EC.brow_floor(P2, k, xs, 0.0); return xs, top, low, G


def brow_band(still, cur, P2):
    mx = 0; tot = 0.0; n = 0
    for k in "RL":
        xs, top, low, _ = brow_cols(P2, k)
        for j, x in enumerate(xs):
            d = np.abs(still[top:int(np.ceil(low[j])) + 1, x].astype(int) - cur[top:int(np.ceil(low[j])) + 1, x].astype(int))
            mx = max(mx, int(d.max())); tot += d.sum(); n += d.size
    return {"max_abs_diff": mx, "mean_abs_diff": round(tot / n, 3)}


def brow_edge_shift(gs, gc, P2, extra=4):
    d = []
    for k in "RL":
        xs, top, low, G = brow_cols(P2, k)
        for j, x in enumerate(xs):
            if not (G["xa"] <= x <= G["xb"]): continue
            y1 = int(np.ceil(low[j])) + extra
            r = []
            for g in (gs, gc):
                gr = np.abs(np.gradient(g[top:y1 + 1, x])); r.append(top + sub(gr, int(gr.argmax())))
            d.append(abs(r[1] - r[0]))
    return {"median_px": round(float(np.median(d)), 3), "p95_px": round(float(np.percentile(d, 95)), 3), "max_px": round(float(np.max(d)), 3)}


def lash_line(g, G, thr=92):
    """열별 [YU-6, YL+6] 안 위에서부터 첫 밝기<thr 행(바깥 코너→안쪽 순서로 정렬해 반환: rows, mins)."""
    cols = list(range(int(np.ceil(G["xa"])) + 1, int(np.floor(G["xb"]))))
    rows = []; mins = []
    for x in cols:
        j = x - G["x0"]; y0 = int(G["YU"][j]) - 6; seg = g[y0:int(np.ceil(G["YL"][j])) + 7, x]; idx = np.nonzero(seg < thr)[0]
        rows.append(y0 + int(idx[0]) if len(idx) else np.nan); mins.append(float(seg.min()))
    return np.array(rows, float), np.array(mins), cols


def corner_gates(still, cur, P2):
    gs, gc = gray(still), gray(cur); r = {}
    for k, _, name in EYES:
        G = EC._G256(P2, k, 1.0)   # 눈 x 범위·YU/YL(정지 기하)만 쓴다
        r0, m0, cols = lash_line(gs, G); r1, m1, _ = lash_line(gc, G)
        if k == "L": r0, r1, m0, m1 = r0[::-1], r1[::-1], m0[::-1], m1[::-1]; cols = cols[::-1]   # 바깥 코너부터
        n = len(r1); q = max(int(n * 0.25), 5); dr = np.abs(np.diff(r1)); d2 = np.abs(r1[:-2] - 2 * r1[1:-1] + r1[2:])
        sh = r1 - r0
        side = slice(0, q)
        out_x = (lambda x: x < G["xa"] - 1) if k == "R" else (lambda x: x > G["xb"] + 1)
        rr = slice(int(min(G["YU"])) - 6, int(max(G["YL"])) + 7)
        cnt = 0
        for x in range(int(G["xa"]) - 40, int(G["xb"]) + 41):
            if out_x(x): cnt += int((np.abs(still[rr, x].astype(int) - cur[rr, x].astype(int)).max(axis=1) > 6).sum())
        r[name] = {"a_maxdrow_all": float(np.nanmax(dr)), "a_maxdrow_outer25": float(np.nanmax(dr[:q - 1])),
                   "b_2nd_diff_all": float(np.nanmax(d2)), "b_2nd_diff_outer25": float(np.nanmax(d2[:q - 2])),
                   "c_missing_cols": int(np.isnan(r1).sum()), "c_groove_lash_min_inner8_minus_corner": round(float(m1[min(8, n - 1)] - m1[0]), 1),
                   "d_outside_corner_px_gt6": cnt, "outer_cols_lash_shift_px": [None if np.isnan(v) else float(v) for v in sh[:8]],
                   "outer_cols_lash_row_peak": [None if np.isnan(v) else float(v) for v in r1[:8]]}
    return r


def lowers(still, cur, P2, a, exact):
    return {"lower": S4.lower_gate(still, cur, P2), "upper": S4.upper_gates(still, cur, P2, a, exact), "iris": S4.iris_gates(still, cur, P2, a)}


def probe(still, cur, P2, a, mode257, exact):
    """한 열(257 또는 256A)의 전체 측정. mode257 이면 257 기하로 측정."""
    cm = geom257() if mode257 else contextlib.nullcontext()
    with cm:
        g = lowers(still, cur, P2, a, exact)
    g["brow_band"] = brow_band(still, cur, P2); g["brow_edge_row_shift"] = brow_edge_shift(gray(still), gray(cur), P2); g["brow_edge_row_shift_plus1_diag"] = brow_edge_shift(gray(still), gray(cur), P2, 1); g["corner"] = corner_gates(still, cur, P2)
    return g


def prewarp(img, P2):
    r = {}
    for name, ff, m in (("257", EC.frame_for_upper257, True), ("256A", EC.frame_for_upper, False)):
        r[name] = {}
        for a in (A, 1.0):
            cur = ff(img, P2, a); g = probe(img, cur, P2, a, m, True)
            ch = (np.abs(cur.astype(int) - img.astype(int)).max(axis=2) > 0)
            ys, xs = np.nonzero(ch); inbox = np.zeros_like(ch)
            for k in "RL":
                G = EC._G256(P2, k, 1.0); inbox[int(G["YU"].min()) - 45:int(G["YL"].max()) + 6, G["x0"]:G["x1"] + 1] = True
            g["changed_px_total"] = int(ch.sum()); g["changed_px_outside_eye_boxes"] = int((ch & ~inbox).sum())
            r[name][str(a)] = g
    return r


def geom_samples(P2):
    out = {}
    for k in "RL":
        G = EC.upper_geom257(P2, k, A); idx = np.linspace(0, len(G["xs"]) - 1, 10).astype(int)
        out[k] = [{"x": int(G["xs"][i]), "YU": round(float(G["YU"][i]), 1), "Y0": round(float(G["Y0"][i]), 1), "browFloor": round(float(G["browFloor"][i]), 1),
                   "Y0_256": round(float(G["YU"][i] - (26 + G["d256"][i])), 1), "tap": round(float(G["tap"][i]), 3), "d": round(float(G["d"][i]), 2), "d256": round(float(G["d256"][i]), 2)} for i in idx]
    return out


def strip(img, P2):
    c = (450, 670, 520, 620)
    tiles = [label(cv2.resize(EC.frame_for_upper257(img, P2, a)[c[2]:c[3], c[0]:c[1]], None, fx=4, fy=4, interpolation=cv2.INTER_LANCZOS4), f"a={a}") for a in (0, 0.25, 0.5, 0.75, 0.8, 1.0)]
    save(OUT / "anchor_studio_257_curve_strip.png", np.vstack(tiles))


def spec(mp4):
    pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_streams", "-show_format", "-of", "json", str(mp4)], capture_output=True, text=True).stdout)
    vs = next(s for s in pr["streams"] if s["codec_type"] == "video"); au = [s for s in pr["streams"] if s["codec_type"] == "audio"]; dur = float(pr["format"]["duration"])
    s = {"w": vs["width"], "h": vs["height"], "fps": vs["r_frame_rate"], "dur": dur, "frames": int(vs.get("nb_read_frames", 0)), "vcodec": vs["codec_name"], "acodec": au[0]["codec_name"] if au else None}
    s["pass"] = s["w"] == 1080 and s["h"] == 1920 and s["fps"] == "25/1" and abs(dur - 12) <= 0.04 and s["vcodec"] == "h264" and bool(au) and s["frames"] == 300
    return s


def crop(f, x0, x1, y0, y1, z=1):
    c = f[y0:y1, x0:x1]; return c if z == 1 else cv2.resize(c, None, fx=z, fy=z, interpolation=cv2.INTER_LANCZOS4 if z < 4 else cv2.INTER_CUBIC)


def images(f257, f256, P2, fid, c, mp4_frames):
    o, p, ro = fid
    for n, i in zip(("open", "peak", "reopen"), fid): save(OUT / f"anchor_studio_257_eye_{n}.png", S4.crop2x(mp4_frames[i], c))
    tl = [label(S4.crop2x(mp4_frames[i], c), str(i)) for i in range(103, 111)]; save(OUT / "anchor_studio_257_eye_seq8.png", np.vstack([np.hstack(tl[:4]), np.hstack(tl[4:])]))
    a_, b_ = mp4_frames[o], mp4_frames[p]; df = np.clip(np.abs(a_.astype(int) - b_.astype(int)) * 4, 0, 255).astype(np.uint8)
    cc = lambda f: crop(f, 440, 690, 520, 605, 3)
    save(OUT / "anchor_studio_257_brow_hold_proof.png", np.vstack([label(cc(a_), f"257 open f{o}"), label(cc(b_), f"257 peak f{p}"), label(cv2.applyColorMap(cv2.cvtColor(cc(df), cv2.COLOR_RGB2GRAY), cv2.COLORMAP_JET)[..., ::-1].copy(), "|peak-open| x4 heatmap")]))
    cr = lambda f, x0, x1: crop(f, x0, x1, 568, 600, 4)
    save(OUT / "anchor_studio_257_outer_corner_4x.png", np.vstack([np.hstack([label(cr(a_, 478, 500), "R open"), label(cr(a_, 618, 640), "L open")]), np.hstack([label(cr(b_, 478, 500), "R peak"), label(cr(b_, 618, 640), "L peak")])]))
    if f256:
        v = lambda f, t: label(crop(f, 300, 780, 430, 720), t)
        save(OUT / "verify_257_viewer_scale.png", np.vstack([np.hstack([v(f256[o], f"256A open f{o}"), v(f256[p], f"256A peak f{p}")]), np.hstack([v(a_, f"257 open f{o}"), v(b_, f"257 peak f{p}")])]))
        top = np.hstack([label(crop(f256[p], 300, 780, 430, 720), "256A peak 1:1"), label(crop(b_, 300, 780, 430, 720), "257 peak 1:1")])
        bot = np.hstack([label(crop(f256[p], 450, 670, 540, 610, 3), "256A peak eye x3"), label(crop(b_, 450, 670, 540, 610, 3), "257 peak eye x3")])
        w = max(top.shape[1], bot.shape[1]); pad = lambda im: np.pad(im, ((0, 0), (0, w - im.shape[1]), (0, 0)))
        save(OUT / "verify_257_peak_256A_vs_257.png", np.vstack([pad(top), pad(bot)]))


def main():
    OUT.mkdir(parents=True, exist_ok=True); WD.mkdir(parents=True, exist_ok=True)
    cfg = schema.load_config(CFG); img, P2, _ = F.apply_face(cfg["face"]); pre = prewarp(img, P2); strip(img, P2)
    info = {"prewarp": pre, "geom_samples": geom_samples(P2)}
    if "--strip" in sys.argv:
        (WD / "prewarp_gates.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8"); print(json.dumps(info, ensure_ascii=False, indent=1)); return
    vr = json.loads((WD / "variants_result.json").read_text(encoding="utf-8")); fr = vr["eye_frames"]["A"]; fid = [fr["open"], fr["peak"], fr["reopen"]]
    gates = {"eye_frames": vr["eye_frames"], "bbox_history": vr["bbox_history"], "locks": vr["locks"], "prewarp": pre, "geom_samples": info["geom_samples"],
             "disk_free_GB": {d: round(shutil.disk_usage(d).free / 1e9, 1) for d in ("C:\\", "D:\\")}, "visual_check": "리포트 참조(사람이 직접 봄)"}
    r = vr["results"]["A"]; gates["musetalk"] = {k: r.get(k) for k in ("bbox_shift", "elapsed_s", "peak_vram_mib", "returncode", "error_tail")}
    c, cnote, bbs = S4.eye_crop(P2); gates["crop"] = c
    want = sorted(set(fid + list(range(103, 111)) + [38, 100, 175]))
    cols = {}
    mp = {"257": MP4, "256A": REF256}
    frames = {n: (read_frames(p, want) if p.exists() else None) for n, p in mp.items()}
    for n, p in mp.items():
        if frames[n] is None: cols[n] = {"error": "mp4 없음 → 비교 불가"}; continue
        fm = frames[n]; g = {"spec": spec(p)}; g.update(probe(fm[fid[0]], fm[fid[1]], P2, A, n == "257", False))
        gates_eb = (min(b[0] for b in bbs.values()) - 8, max(b[1] for b in bbs.values()) + 8, min(b[2] for b in bbs.values()) - 8, max(b[3] for b in bbs.values()) + 8)
        x0, x1, y0, y1 = [int(t) for t in gates_eb]; g["eye_box_ssim_open_vs_peak"] = round(float(ssim(gray(fm[fid[0]])[y0:y1, x0:x1], gray(fm[fid[1]])[y0:y1, x0:x1], data_range=255)), 4)
        if n == "257":
            drv = read_frames(WD / "A" / "driving_11s.mp4", fid); g["upper_half_ssim_final_vs_driving"] = {str(i): round(float(ssim(gray(fm[i])[:960], gray(drv[i])[:960], data_range=255)), 4) for i in fid}
            if frames["256A"]:
                mouth = P2[L.MOUTH_OUTER]; a_, b_, c_, d_ = int(mouth[:, 0].min()) - 8, int(mouth[:, 0].max()) + 8, int(mouth[:, 1].min()) - 8, int(mouth[:, 1].max()) + 8
                g["mouth_ssim_vs_256A"] = {str(t): round(float(ssim(gray(fm[i])[c_:d_, a_:b_], gray(frames["256A"][i])[c_:d_, a_:b_], data_range=255)), 4) for t, i in ((1.5, 38), (4.0, 100), (7.0, 175))}
        cols[n] = g
    gates["cols"] = cols
    g7 = cols.get("257", {}); pw = pre["257"]
    if "brow_band" in g7:
        gc = lambda k: g7["corner"][k]
        gates["stop6"] = {
            "1_brow_pull": {"pass": pw[str(A)]["brow_band"]["max_abs_diff"] == 0 and pw["1.0"]["brow_band"]["max_abs_diff"] == 0 and g7["brow_band"]["max_abs_diff"] <= 8 and g7["brow_band"]["mean_abs_diff"] <= 1.0 and g7["brow_edge_row_shift"]["median_px"] <= 0.3 and g7["brow_edge_row_shift"]["p95_px"] <= 0.6},
            "2_corner_hook": {"pass_numeric": all(v["a_maxdrow_all"] <= 2.0 and v["a_maxdrow_outer25"] <= 1.0 and v["b_2nd_diff_all"] <= 1.0 and v["b_2nd_diff_outer25"] <= 1.0 and v["c_missing_cols"] == 0 and v["c_groove_lash_min_inner8_minus_corner"] <= 25 and v["d_outside_corner_px_gt6"] == 0 for v in g7["corner"].values()), "visual": "사람 확인 필요"},
            "3_lower_lid_moved": {"pass": pw[str(A)]["lower"]["a_band_max_abs_diff"] == 0 and g7["lower"]["c_band_mean_brightness_diff_max"] <= 2 and g7["lower"]["c_phase_dx_max_px"] <= 0.35 and g7["lower"]["c_phase_dy_max_px"] <= 0.35 and all((v["centroid_shift_px"] or 0) <= 0.2 for v in g7["iris"].values()), "mp4_edge_row_shift_median_px(진단)": g7["lower"]["b_edge_row_shift_median_px"]},
            "4_double_lid_or_overlap": {"doublefold_cols_with_2plus_at_a1.0": pw["1.0"]["upper"].get("doublefold_cols_with_2plus"), "still": pw["1.0"]["upper"].get("doublefold_cols_with_2plus_still")},
            "5_other_person_older": {"eye_box_ssim_open_vs_peak": g7["eye_box_ssim_open_vs_peak"], "upper_half_ssim": g7.get("upper_half_ssim_final_vs_driving"), "outside_eye_boxes_changed_px": pw[str(A)]["changed_px_outside_eye_boxes"], "visual": "사람 확인 필요"},
            "6_mouth": g7.get("mouth_ssim_vs_256A")}
        images(frames["257"][fid[1]], frames["256A"], P2, fid, c, frames["257"])
    (WD / "gates_stage5.json").write_text(json.dumps(gates, ensure_ascii=False, indent=1, default=str), encoding="utf-8"); shutil.copy(WD / "gates_stage5.json", OUT / "gates_stage5.json")
    cfgm = cfg["mouth"]; starts = [b["t"] for b in cfg["timeline"]["blinks"]]
    tl = {"blinks": cfg["timeline"]["blinks"], "eye_frames": vr["eye_frames"], "a_by_frame": [round(EC.multi_a3(i / 25, starts, depth=cfgm["blink_depth"]), 4) for i in range(300)], "geom_samples": info["geom_samples"]}
    (OUT / "timeline_stage5.json").write_text(json.dumps(tl, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: gates[k] for k in ("stop6", "musetalk", "disk_free_GB") if k in gates}, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
