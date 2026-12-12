"""#256 게이트(CPU). 수치만 남기고 판정은 사람이 한다. 측정식을 바꾸면 리포트에 전/후를 적는다.
python -m studio.anchor_tuner.stage4_gates --strip   # 렌더 전: 정지 곡선 스트립 + 워프 전 게이트(②③④⑤ 워프 전 부분)
python -m studio.anchor_tuner.stage4_gates           # 렌더 후: 전체 게이트 + 이미지 시트"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys

import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim

from . import eyelid_curve as EC, face as F, landmarks as L, schema
from .stage2_gates import CROP

ROOT = schema.ROOT; FPS = 25
WD = ROOT / "work" / "anchor_studio_256"; OUT = ROOT / "rendered" / "anchor_studio_256"
CFG = schema.CONFIG_DIR / "anchor_tuning_stage4_v1.json"
NAMES = {"A": "anchor_studio_256_A_upper80_12s.mp4", "B": "anchor_studio_256_B_upper100_12s.mp4"}
DEPTH = {"A": 0.8, "B": 1.0}
REF255 = ROOT / "rendered" / "anchor_studio_255" / "anchor_studio_255_B_pause_blink_12s.mp4"
EYES = (("R", L.EYE_L, "left"), ("L", L.EYE_R, "right"))   # (눈꺼풀 곡선 키, 홍채 스펙, 이름)


def gray(f): return cv2.cvtColor(f, cv2.COLOR_RGB2GRAY).astype(np.float32)


def read_frames(mp4, idxs):
    cap = cv2.VideoCapture(str(mp4)); want = set(idxs); got = {}; i = 0
    while i <= max(want):
        ok, b = cap.read()
        if not ok: break
        if i in want: got[i] = cv2.cvtColor(b, cv2.COLOR_BGR2RGB)
        i += 1
    cap.release(); return got


def sub(prof, i):
    if 0 < i < len(prof) - 1:
        den = prof[i - 1] - 2 * prof[i] + prof[i + 1]
        if den != 0: return i + 0.5 * (prof[i - 1] - prof[i + 1]) / den
    return float(i)


def lower_edge_rows(g, G, lo=-6, hi=8):
    """열별 아래꺼풀 경계 행: [YL+lo, YL+hi] 세로 그래디언트 크기 최대 행(서브픽셀)."""
    rows = {}
    for x in range(int(np.ceil(G["xa"])) + 4, int(G["xb"]) - 3):
        j = x - G["x0"]; y0 = int(G["YL"][j]) + lo; seg = g[y0:int(G["YL"][j]) + hi + 1, x]
        gr = np.abs(np.gradient(seg)); i = int(gr.argmax()); rows[x] = y0 + sub(gr, i)
    return rows


def lower_gate(still, cur, P2):
    """② 아래꺼풀 고정 (a)(b)(c). still/cur: RGB uint8."""
    r = {}; gs, gc = gray(still), gray(cur)
    a_max = 0; d_med = []; d_all = []; d2 = []; dxs = []; dys = []; bm = []; bx = []
    for k, _, _ in EYES:
        G = EC.upper_geom(P2, k, 1.0)
        for j, x in enumerate(G["xs"]):
            y0 = int(np.ceil(G["YL"][j] + 2)); a_max = max(a_max, int(np.abs(still[y0:y0 + 30, x].astype(int) - cur[y0:y0 + 30, x].astype(int)).max()))
        e0, e1 = lower_edge_rows(gs, G), lower_edge_rows(gc, G); d_all += [abs(e1[x] - e0[x]) for x in e0]
        f0, f1 = lower_edge_rows(gs, G, 1, 12), lower_edge_rows(gc, G, 1, 12); d2 += [abs(f1[x] - f0[x]) for x in f0]
        xa, xb = int(np.ceil(G["xa"])), int(G["xb"]); r0 = int(np.ceil(G["YL"].max())) + 2; r1 = r0 + 12
        A_, B_ = gs[r0:r1, xa:xb + 1], gc[r0:r1, xa:xb + 1]; win = cv2.createHanningWindow((A_.shape[1], A_.shape[0]), cv2.CV_32F)
        (dx, dy), _ = cv2.phaseCorrelate(A_.astype(np.float32), B_.astype(np.float32), win); (sx, sy), _ = cv2.phaseCorrelate(A_.astype(np.float32), A_.astype(np.float32), win)   # 동일 영상 자기상관 기준선(홀수 폭 0.5 편향) 차감
        dxs.append(abs(dx - sx)); dys.append(abs(dy - sy))
        for j, x in enumerate(G["xs"]):
            if G["xa"] <= x <= G["xb"]:
                y0 = int(np.ceil(G["YL"][j] + 2)); bm.append(gc[y0:y0 + 13, x].mean() - gs[y0:y0 + 13, x].mean()); bx.append(np.abs(gc[y0:y0 + 13, x] - gs[y0:y0 + 13, x]).max())
    r["a_band_max_abs_diff"] = int(a_max)
    r["b_edge_row_shift_median_px"] = round(float(np.median(d_all)), 3); r["b_edge_row_shift_p95_px"] = round(float(np.percentile(d_all, 95)), 3)
    r["b2_lowerlid_skin_edge_median_px(진단: YL+1~+12)"] = round(float(np.median(d2)), 3); r["b2_p95"] = round(float(np.percentile(d2, 95)), 3)
    r["c_phase_dx_max_px"] = round(float(max(dxs)), 3); r["c_phase_dy_max_px"] = round(float(max(dys)), 3)
    r["c_band_mean_brightness_diff_max"] = round(float(np.abs(bm).max()), 3); r["c_band_max_abs_diff"] = round(float(max(bx)), 2)
    return r


def _lash_row(g, x, r_lo, r_hi):
    seg = g[r_lo:r_hi + 1, x]; i = int(seg.argmin()); return r_lo + sub(-seg + seg.max(), i)   # 가장 어두운 행(서브픽셀: 부호 뒤집어 포물선)


def upper_gates(still, cur, P2, a, check_exact=True):
    """③ 위꺼풀 이동·⑤ 속눈썹/쌍꺼풀. check_exact=True(워프 전)면 '원본과 비트 동일해지는 첫 행'으로 경계 실측."""
    gs, gc = gray(still), gray(cur); out = {}; th = []; ms = []; ls = []; lt0 = []; lt1 = []; d_th = []; H0s = []; dbl = []; dbl0 = []
    for k, _, name in EYES:
        G = EC.upper_geom(P2, k, a)
        for x in range(int(np.ceil(G["xa"])) + 4, int(G["xb"]) - 3):
            j = x - G["x0"]; dj = float(G["d"][j]); yu = float(G["YU"][j]); yl = float(G["YL"][j])
            if G["H0"][j] < 2: continue
            d_th.append(dj); H0s.append(float(G["H0"][j]))
            if check_exact:
                same = np.abs(still[:, x].astype(int) - cur[:, x].astype(int)).max(axis=1) == 0; r = int(np.floor(yl)) + 3
                while r - 1 > yu - 8 and same[r - 1]: r -= 1
                ms.append(r - 0.5 - yu)
            r0 = _lash_row(gs, x, int(yu) - 6, int(yu) + 4); rw = _lash_row(gc, x, int(r0 + dj) - 4, int(r0 + dj) + 4); ls.append(rw - r0)
            def thick(g, r):
                ri = int(round(r)); base = np.median(g[ri - 10:ri - 6, x]); dip = base - g[ri, x]
                if dip < 8: return np.nan
                n = 1; y = ri - 1
                while g[y, x] < base - 0.5 * dip and n < 12: n += 1; y -= 1
                y = ri + 1
                while g[y, x] < base - 0.5 * dip and n < 12: n += 1; y += 1
                return n
            lt0.append(thick(gs, r0)); lt1.append(thick(gc, rw))
            if a >= 0.99:   # 쌍꺼풀 한 줄: 눈꺼풀 밴드[YU-14, YL+2] 세로 프로파일의 뚜렷한 극소 개수
                def nmin(g):
                    p = cv2.GaussianBlur(g[int(yu) - 14:int(yl) + 3, x:x + 1], (1, 3), 0.8)[:, 0]; c = 0
                    for i in range(1, len(p) - 1):
                        if p[i] < p[i - 1] and p[i] <= p[i + 1] and (p[max(0, i - 6):i + 7].max() - p[i]) >= 15: c += 1
                    return c
                dbl.append(nmin(gc)); dbl0.append(nmin(gs))
    d_th = np.array(d_th); H0s = np.array(H0s); ls = np.array(ls)
    cen = H0s >= 0.5 * H0s.max()
    out["theory_mean_shift_px"] = round(float(d_th.mean()), 3); out["theory_ratio_vs_aperture_central"] = round(float(d_th[cen].mean() / H0s[cen].mean()), 4)
    if check_exact:
        ms = np.array(ms)
        out["boundary_meas_vs_theory_corr"] = round(float(np.corrcoef(ms, d_th)[0, 1]), 4); out["boundary_meas_mean_abs_err_px"] = round(float(np.abs(ms - d_th).mean()), 3)
        out["boundary_meas_ratio_vs_aperture_central"] = round(float(ms[cen].mean() / H0s[cen].mean()), 4)
    out["lash_shift_vs_theory_mean_abs_diff_px"] = round(float(np.abs(ls - d_th).mean()), 3); out["lash_shift_vs_theory_p95_px"] = round(float(np.percentile(np.abs(ls - d_th), 95)), 3)
    lt0 = np.array(lt0, float); lt1 = np.array(lt1, float); ok = ~np.isnan(lt0) & ~np.isnan(lt1) & (lt0 > 0)
    out["lash_thickness_still_mean"] = round(float(np.nanmean(lt0[ok])), 3) if ok.any() else None
    out["lash_thickness_change_pct"] = round(float(abs(lt1[ok].mean() - lt0[ok].mean()) / lt0[ok].mean() * 100), 2) if ok.any() else None
    if dbl:
        out["doublefold_minima_per_col_mean"] = round(float(np.mean(dbl)), 3); out["doublefold_still_mean"] = round(float(np.mean(dbl0)), 3)
        out["doublefold_cols_with_2plus"] = int(np.sum(np.array(dbl) >= 2)); out["doublefold_cols_with_2plus_still"] = int(np.sum(np.array(dbl0) >= 2)); out["cols"] = len(dbl)
    return out


def iris_gates(still, cur, P2, a):
    """④ a 에서: 남은 슬리버 홍채 무게중심 이동 / a=1 이면 감긴 띠 안 홍채색 픽셀 수."""
    Y, X = np.mgrid[0:L.H, 0:L.W]; out = {}
    for k, spec, name in EYES:
        c0 = P2[spec["iris"]]; r = float(np.mean(np.linalg.norm(P2[spec["ring"]] - c0, axis=1)))
        ref = np.median(still[((X - c0[0]) ** 2 + (Y - c0[1]) ** 2 <= (r * 0.6) ** 2)].reshape(-1, 3), axis=0)
        disc = ((X - c0[0]) ** 2 + (Y - c0[1]) ** 2) <= (r * 0.85) ** 2
        G = EC.upper_geom(P2, k, a); reg = np.zeros(disc.shape, bool); band = reg.copy()
        for j, x in enumerate(G["xs"]):
            if G["xa"] <= x <= G["xb"]:
                reg[int(np.ceil(G["YU"][j] + G["d"][j] + 1)):int(np.floor(G["YL"][j])), x] = True; band[int(G["YU"][j]):int(np.ceil(G["YL"][j])) + 1, x] = True
        m0 = (np.linalg.norm(still.astype(np.float32) - ref, axis=2) < 30) & disc & reg; m1 = (np.linalg.norm(cur.astype(np.float32) - ref, axis=2) < 30) & disc & reg
        def cen(m): yy, xx = np.nonzero(m); return (xx.mean(), yy.mean()) if len(xx) else (np.nan, np.nan)
        c_a, c_b = cen(m0), cen(m1)
        out[name] = {"sliver_iris_px_still": int(m0.sum()), "sliver_iris_px_cur": int(m1.sum()), "centroid_shift_px": None if m0.sum() == 0 else round(float(np.hypot(c_a[0] - c_b[0], c_a[1] - c_b[1])), 3),
                     "closed_band_iris_px_still": int(((np.linalg.norm(still.astype(np.float32) - ref, axis=2) < 30) & disc & band).sum()),
                     "closed_band_iris_px_cur": int(((np.linalg.norm(cur.astype(np.float32) - ref, axis=2) < 30) & disc & band).sum())}
    return out


def eye_crop(P2):
    """눈 클로즈업 크롭. 지시서 좌표(450~670, 550~620)가 눈을 자르면 두 눈 bbox 로 다시 잡는다(로그에 남김)."""
    note = "지시서 좌표 x450~670 y550~620"; bbs = {}
    for k, _, name in EYES:
        G = EC.upper_geom(P2, k, 1.0); xs = np.arange(G["xa"], G["xb"] + 1); bbs[name] = (float(G["xa"]), float(G["xb"]), float(np.min(G["YU"]) - 8), float(np.max(G["YL"]) + 8))
    x0, x1, y0, y1 = CROP; inside = [n for n, b in bbs.items() if b[0] >= x0 and b[1] <= x1 and b[2] >= y0 and b[3] <= y1]
    if inside: return CROP, note + f" (완전히 담긴 눈: {inside})", bbs
    xa = int(min(b[0] for b in bbs.values())) - 12; xb = int(max(b[1] for b in bbs.values())) + 12; ya = int(min(b[2] for b in bbs.values())) - 6; yb = int(max(b[3] for b in bbs.values())) + 6
    return (xa, xb, ya, yb), note + " → 눈이 잘려 두 눈 bbox 로 재설정", bbs


def crop2x(f, c): x0, x1, y0, y1 = c; return cv2.resize(f[y0:y1, x0:x1], None, fx=2, fy=2, interpolation=cv2.INTER_LANCZOS4)


def label(im, text):
    im = im.copy(); cv2.putText(im, text, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1, cv2.LINE_AA); return im


def save(path, rgb): cv2.imwrite(str(path), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))


def prewarp(img, P2, log):
    res = {}
    for v, d in DEPTH.items():
        cur = EC.frame_for_upper(img, P2, d); r = {"lower": lower_gate(img, cur, P2), "upper": upper_gates(img, cur, P2, d, True), "iris": iris_gates(img, cur, P2, d)}
        r["outside_eye_boxes_changed_px"] = int((np.abs(cur.astype(int) - img.astype(int)).max(axis=2) > 0).sum() - (np.abs(cur.astype(int) - img.astype(int)).max(axis=2) > 0)[CROP[2] - 80:CROP[3] + 80, :].sum())
        res[v] = r
    return res


def strip(img, P2, c):
    tiles = [label(cv2.resize(EC.frame_for_upper(img, P2, a)[c[2]:c[3], c[0]:c[1]], None, fx=4, fy=4, interpolation=cv2.INTER_LANCZOS4), f"a={a}") for a in (0, 0.25, 0.5, 0.75, 1.0)]
    save(OUT / "anchor_studio_256_upper_curve_strip.png", np.vstack(tiles))


def main():
    OUT.mkdir(parents=True, exist_ok=True); WD.mkdir(parents=True, exist_ok=True)
    cfg = schema.load_config(CFG); img, P2, _ = F.apply_face(cfg["face"]); c, cnote, bbs = eye_crop(P2)
    pre = prewarp(img, P2, print); info = {"crop": c, "crop_note": cnote, "eye_bbox": bbs, "prewarp": pre}
    strip(img, P2, c)
    if "--strip" in sys.argv:
        (WD / "prewarp_gates.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8"); print(json.dumps(info, ensure_ascii=False, indent=1)); return
    vr = json.loads((WD / "variants_result.json").read_text(encoding="utf-8")); fr = vr["eye_frames"]["A"]; fid = [fr["open"], fr["peak"], fr["reopen"]]
    gates = {"crop": c, "crop_note": cnote, "eye_frames": vr["eye_frames"], "bbox_history": vr["bbox_history"], "locks": vr["locks"], "prewarp": pre,
             "disk_free_GB": {d: round(shutil.disk_usage(d).free / 1e9, 1) for d in ("C:\\", "D:\\")}}
    ref_frames = read_frames(REF255, [38, 100, 175]) if REF255.exists() else {}
    eb = (min(b[0] for b in bbs.values()) - 8, max(b[1] for b in bbs.values()) + 8, min(b[2] for b in bbs.values()) - 8, max(b[3] for b in bbs.values()) + 8)
    mouth_pts = P2[L.MOUTH_OUTER]; mb = (int(mouth_pts[:, 0].min()) - 8, int(mouth_pts[:, 0].max()) + 8, int(mouth_pts[:, 1].min()) - 8, int(mouth_pts[:, 1].max()) + 8)
    rows = {}; seq = {}
    for v in DEPTH:
        mp4 = OUT / NAMES[v]; g = {}
        if not mp4.exists(): g["error"] = "mp4 없음(렌더 실패)"; gates[v] = g; continue
        pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(mp4)], capture_output=True, text=True).stdout)
        vs = next(s for s in pr["streams"] if s["codec_type"] == "video"); au = [s for s in pr["streams"] if s["codec_type"] == "audio"]
        g["spec"] = {"w": vs["width"], "h": vs["height"], "fps": vs["r_frame_rate"], "dur": float(pr["format"]["duration"]), "vcodec": vs["codec_name"], "acodec": au[0]["codec_name"] if au else None,
                     "pass": vs["width"] == 1080 and vs["height"] == 1920 and vs["r_frame_rate"] == "25/1" and abs(float(pr["format"]["duration"]) - 12) <= 0.04 and vs["codec_name"] == "h264" and bool(au)}
        want = sorted(set(fid + list(range(103, 111)))); fm = read_frames(mp4, want); still_f = fm[fid[0]]; peak_f = fm[fid[1]]
        g["mp4_lower"] = lower_gate(still_f, peak_f, P2); g["mp4_upper"] = upper_gates(still_f, peak_f, P2, DEPTH[v], False); g["mp4_iris"] = iris_gates(still_f, peak_f, P2, DEPTH[v])
        # ⑥ 얼굴·입
        x0, x1, y0, y1 = [int(t) for t in eb]; g["eye_box_ssim_still_vs_peak_wide"] = round(float(ssim(gray(still_f)[y0:y1, x0:x1], gray(peak_f)[y0:y1, x0:x1], data_range=255)), 4)
        X0, X1, Y0, Y1 = CROP; g["eye_box_ssim_CROP450_670_still_vs_peak"] = round(float(ssim(gray(still_f)[Y0:Y1, X0:X1], gray(peak_f)[Y0:Y1, X0:X1], data_range=255)), 4)
        drv = read_frames(WD / v / "driving_11s.mp4", fid); g["upper_half_ssim_final_vs_driving"] = {str(i): round(float(ssim(gray(fm[i])[:960], gray(drv[i])[:960], data_range=255)), 4) for i in fid}
        mt = {}
        for t, i in ((1.5, 38), (4.0, 100), (7.0, 175)):
            if i in ref_frames:
                cur = read_frames(mp4, [i])[i]; a_, b_, c_, d_ = mb; mt[str(t)] = round(float(ssim(gray(cur)[c_:d_, a_:b_], gray(ref_frames[i])[c_:d_, a_:b_], data_range=255)), 4)
        g["mouth_ssim_vs_255B"] = mt or "비교 불가(#255 B mp4 없음)"
        gates[v] = g
        for n, i in zip(("open", "peak", "reopen"), fid): save(OUT / f"anchor_studio_256_{v}_eye_{n}.png", crop2x(fm[i], c))
        seq[v] = np.hstack([label(crop2x(fm[i], c), str(i)) for i in range(103, 111)]) if False else None
        tiles = [label(crop2x(fm[i], c), str(i)) for i in range(103, 111)]; save(OUT / f"anchor_studio_256_{v}_eye_seq8.png", np.vstack([np.hstack(tiles[:4]), np.hstack(tiles[4:])]))
        rows[v] = [label(crop2x(fm[i], c), f"{v} {n} f{i}") for n, i in zip(("open", "peak", "reopen"), fid)]
        if v == "B":   # 아래꺼풀 고정 증거: 밴드 확대 + 정지/peak 차분
            G = EC.upper_geom(P2, "R", 1.0); xa, xb = int(G["xa"]) - 4, int(G["xb"]) + 4; ya, yb = int(G["YL"].min()) - 6, int(G["YL"].max()) + 16
            pa, pb = still_f[ya:yb, xa:xb], peak_f[ya:yb, xa:xb]; df = np.clip(np.abs(pa.astype(int) - pb.astype(int)) * 8, 0, 255).astype(np.uint8)
            mk = lambda t: cv2.resize(t, None, fx=5, fy=5, interpolation=cv2.INTER_NEAREST)
            tile = np.hstack([mk(pa), mk(pb), mk(df)])
            for j, x in enumerate(G["xs"]):
                pass
            yl_row = int(np.ceil(G["YL"].max())) - ya; cv2.line(tile, (0, yl_row * 5), (tile.shape[1], yl_row * 5), (0, 255, 0), 1)
            save(OUT / "anchor_studio_256_lower_lid_fixed_proof.png", label(tile, "B: open | peak | |diff|x8  green=YL(max) row  (오른쪽 눈 크롭)"))
    if len(rows) == 2:
        save(OUT / "anchor_studio_256_eye_ab_2x3.png", np.vstack([np.hstack(rows["A"]), np.hstack(rows["B"])]))
    (WD / "gates_stage4.json").write_text(json.dumps(gates, ensure_ascii=False, indent=1), encoding="utf-8"); shutil.copy(WD / "gates_stage4.json", OUT / "gates_stage4.json")
    tl = {"blinks": cfg["timeline"]["blinks"], "eye_frames": vr["eye_frames"], "a_by_frame": {v: [vr["results"][v].get("blink_a")] for v in DEPTH if v in vr["results"]}}
    (OUT / "timeline_stage4.json").write_text(json.dumps(tl, ensure_ascii=False), encoding="utf-8"); print(json.dumps(gates, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
