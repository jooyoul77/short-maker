#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""three3d_diorama_qc.py - 3D 디오라마 PNG 시퀀스 검수(합격 기준 ①②④ + 미리보기 산출).

`scripts/three3d_diorama_rate.py` 가 만든 프레임 폴더를 읽어 다음을 실측한다.

  ① 프레임 수·해상도·RGBA  - 150장 정확, 1080x1920, 알파 채널 존재
  ② 알파 가장자리          - straight alpha 인지(가장자리 vs 불투명 이웃 밝기 비율),
                             흰 배경·검은 배경 합성에서 테두리(후광) 픽셀 0
  ④ StoryGenNews 안전 영역  - 9:16 레이아웃의 진행바·자막 띠에 알파 픽셀 0
  ⑤ 프레임 연속성           - 이웃 프레임 차이(270x480 축소 합성): 중복/정지 프레임 0, 이상 급점프 없음
  +  v3 기능 확인(있으면)    - manifest.upgrades_v3: DOF·따뜻한 키/차가운 림 SPOT·창문 Emission·팝핑·동전·프로시저럴 재질

그리고 미리보기 산출: `--contact-sheet`(컨택트시트 PNG), `--preview-mp4`(5초 MP4, ffmpeg).

사용(집 PC):
  studio/.venv/Scripts/python.exe scripts/three3d_diorama_qc.py \
      --frames-dir D:/tools/3d-studio/assets/3d/diorama_rate/frames \
      --manifest   D:/tools/3d-studio/assets/3d/diorama_rate/manifest.json \
      --out-dir    D:/tools/3d-studio/assets/3d/diorama_rate \
      --preview-mp4 --contact-sheet

필요: numpy, Pillow, ffmpeg/ffprobe(PATH). 없으면 그 항목만 건너뛰고 qc.json 에 적는다.
종료코드: 모든 필수 항목 통과 0, 하나라도 실패 1.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

try:
    import numpy as np
except Exception as exc:  # noqa: BLE001
    print("FATAL numpy missing: %s" % exc)
    raise SystemExit(2)
try:
    from PIL import Image, ImageDraw
except Exception as exc:  # noqa: BLE001
    print("FATAL Pillow missing: %s" % exc)
    raise SystemExit(2)

SCHEMA = "three3d_diorama_qc_v1"

# StoryGenNews 9:16 (scripts/news_bridge_to_html.py LAYOUTS["9:16"]) 중 글자가 사는 띠
SAFE_BANDS = {
    "progress_bar": [0, 0, 1080, 8],
    "kicker": [64, 176, 640, 56],
    "headline": [64, 246, 952, 250],
    "chiron": [0, 1660, 1080, 90],
    "ticker": [0, 1790, 1080, 60],
}
REF_W, REF_H = 1080, 1920
SUBJECT_WINDOW_PX = {"x0": 48, "x1": 1032, "y0": 520, "y1": 1620}


def run(cmd, timeout=600):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        tail = (p.stderr or p.stdout or "")[-600:]
        raise RuntimeError("cmd failed rc=%d: %s\n%s" % (p.returncode, " ".join(cmd[:4]), tail))
    return p.stdout


def probe(path: str) -> dict:
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
               "-show_entries", "stream=width,height,r_frame_rate,pix_fmt,nb_frames:format=duration",
               "-of", "json", path])
    j = json.loads(out)
    st = (j.get("streams") or [{}])[0]
    num, den = (st.get("r_frame_rate") or "0/1").split("/")
    return {
        "width": int(st.get("width") or 0), "height": int(st.get("height") or 0),
        "fps": round(float(num) / float(den or 1), 4),
        "pix_fmt": st.get("pix_fmt"),
        "nb_frames": st.get("nb_frames"),
        "duration": round(float((j.get("format") or {}).get("duration") or 0.0), 4),
    }


def load_rgba(path: str) -> np.ndarray:
    with Image.open(path) as im:
        if im.mode != "RGBA":
            im = im.convert("RGBA")
        return np.asarray(im, dtype=np.uint8).copy()


def lum(rgb: np.ndarray) -> np.ndarray:
    return (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2])


def box_sum(a: np.ndarray, r: int) -> np.ndarray:
    """(2r+1)^2 창 합(적분 영상)."""
    if r <= 0:
        return a.astype(np.float64)
    cs = np.zeros((a.shape[0] + 1, a.shape[1] + 1), dtype=np.float64)
    cs[1:, 1:] = a.astype(np.float64).cumsum(0).cumsum(1)
    h, w = a.shape
    ys, xs = np.mgrid[0:h, 0:w]
    y0, y1 = np.clip(ys - r, 0, h), np.clip(ys + r + 1, 0, h)
    x0, x1 = np.clip(xs - r, 0, w), np.clip(xs + r + 1, 0, w)
    return cs[y1, x1] - cs[y0, x1] - cs[y1, x0] + cs[y0, x0]


def alpha_checks(arr: np.ndarray) -> dict:
    """straight alpha 판정 + 불투명도 통계. arr: HxWx4.

    판정법: 가장자리(0.02<a<0.98) 픽셀의 저장 RGB 밝기와, 그 주위(반경 4px)
    불투명 픽셀의 평균 밝기의 비율. straight 면 1 근처, premultiplied 면 알파만큼
    어두워져 0.5 근처가 된다(검은 테두리의 원인).
    """
    a = arr[..., 3].astype(np.float32) / 255.0
    rgb = arr[..., :3].astype(np.float32)
    edge = (a > 0.02) & (a < 0.98)
    opaque = a >= 0.98
    out = {
        "alpha_max": int(arr[..., 3].max()),
        "alpha_nonzero_px": int((a > 0).sum()),
        "edge_px": int(edge.sum()),
        "opaque_px": int(opaque.sum()),
    }
    if edge.sum() == 0 or opaque.sum() == 0:
        out.update({"edge_vs_opaque_ratio": None, "straight_alpha_like": None,
                    "edge_mean_alpha": None})
        return out
    L = lum(rgb)
    op = opaque.astype(np.float32)
    r = 4
    sum_l = box_sum(L * op, r)
    sum_n = box_sum(op, r)
    neigh = np.where(sum_n > 0, sum_l / np.maximum(sum_n, 1.0), 0.0)
    edge_l = L[edge]
    neigh_l = neigh[edge]
    good = (sum_n[edge] > 0) & (neigh_l > 8)
    ratio = None
    if good.sum() > 50:
        ratio = float(np.median(edge_l[good]) / np.median(neigh_l[good]))
    out["edge_vs_opaque_ratio"] = None if ratio is None else round(ratio, 4)
    out["straight_alpha_like"] = (ratio is not None and 0.55 <= ratio <= 1.7)
    out["edge_mean_alpha"] = round(float(a[edge].mean()), 4)
    return out


def halo_check(frames_dir: str, frame: int, out_dir: str, bg_hex: str,
               width: int = REF_W, height: int = REF_H) -> dict:
    """ffmpeg overlay 합성으로 흰/검 배경 테두리 후광을 실측한다(합성기 쪽 알파 처리 포함).

    실루엣(알파>0.02)은 원본 PNG 에서, 후광 판정은 합성 결과의 밝기에서 잰다
    (합성 출력에 알파가 없어도 되게).
    """
    src = os.path.join(frames_dir, "frame_%04d.png" % frame)
    src_arr = load_rgba(src)
    inner = src_arr[..., 3] > 5
    pad = 2
    grown = np.zeros_like(inner)
    h, w = inner.shape
    for dy in range(-pad, pad + 1):
        for dx in range(-pad, pad + 1):
            ys0, ys1 = max(0, dy), min(h, h + dy)
            xs0, xs1 = max(0, dx), min(w, w + dx)
            grown[ys0:ys1, xs0:xs1] |= inner[max(0, -dy):min(h, h - dy),
                                             max(0, -dx):min(w, w - dx)]
    ring = grown & ~inner
    res = {"frame": frame, "silhouette_px": int(inner.sum()), "ring_px": int(ring.sum())}
    for name, color in (("white", "0xffffff"), ("black", "0x000000"), ("bg", "0x" + bg_hex)):
        dst = os.path.join(out_dir, "_qc_comp_%s.png" % name)
        run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "color=c=%s:s=%dx%d" % (color, width, height),
             "-i", src, "-filter_complex", "[0:v][1:v]overlay=0:0:format=auto",
             "-frames:v", "1", dst])
        try:
            with Image.open(dst) as im:
                comp = np.asarray(im.convert("RGB"), dtype=np.float32)
            if comp.shape[0] != h or comp.shape[1] != w:
                res["%s_scale_mismatch" % name] = list(comp.shape)
                continue
            l = lum(comp)
            if name == "white":
                bad = int((ring & (l < 235)).sum())
                res["white_ring_dark_px"] = bad
                res["white_ring_dark_ratio"] = round(bad / max(1, int(ring.sum())), 6)
                res["white_bg_min_in_ring"] = round(float(l[ring].min()), 2) if ring.any() else None
            elif name == "black":
                bad = int((ring & (l > 20)).sum())
                res["black_ring_light_px"] = bad
                res["black_ring_light_ratio"] = round(bad / max(1, int(ring.sum())), 6)
                res["black_bg_max_in_ring"] = round(float(l[ring].max()), 2) if ring.any() else None
            else:
                res["bg_composite_lum_mean"] = round(float(l[inner].mean()), 3) if inner.any() else None
        finally:
            if os.path.exists(dst):
                os.remove(dst)
    ok = (res.get("white_ring_dark_ratio", 1) <= 0.002) and (res.get("black_ring_light_ratio", 1) <= 0.002)
    res["ok"] = ok
    return res


def safety_checks(arr: np.ndarray, width: int, height: int) -> dict:
    a = arr[..., 3]
    sx = width / float(REF_W)
    sy = height / float(REF_H)
    out = {}
    for name, (x, y, w, h) in SAFE_BANDS.items():
        X0 = int(round(x * sx)); X1 = int(round((x + w) * sx))
        Y0 = int(round(y * sy)); Y1 = int(round((y + h) * sy))
        sub = a[Y0:Y1, X0:X1]
        out[name] = int((sub > 0).sum())
    W = SUBJECT_WINDOW_PX
    inside = a[int(round(W["y0"] * sy)):int(round(W["y1"] * sy)),
               int(round(W["x0"] * sx)):int(round(W["x1"] * sx))]
    out["in_subject_window_px"] = int((inside > 0).sum())
    out["total_nonzero_px"] = int((a > 0).sum())
    return out


def contact_sheet(frames: list, frames_dir: str, out_path: str, cols: int = 5, tile_w: int = 216) -> dict:
    rows = (len(frames) + cols - 1) // cols
    tile_h = int(round(tile_w * REF_H / float(REF_W)))
    sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (7, 11, 20))
    draw = ImageDraw.Draw(sheet)
    for i, f in enumerate(frames):
        p = os.path.join(frames_dir, "frame_%04d.png" % f)
        with Image.open(p) as im:
            im = im.convert("RGBA").resize((tile_w, tile_h), Image.LANCZOS)
        bg = Image.new("RGBA", (tile_w, tile_h), (7, 11, 20, 255))
        bg.alpha_composite(im)
        sheet.paste(bg.convert("RGB"), ((i % cols) * tile_w, (i // cols) * tile_h))
        draw.rectangle([(i % cols) * tile_w, (i // cols) * tile_h,
                        ((i % cols) + 1) * tile_w - 1, ((i // cols) + 1) * tile_h - 1],
                       outline=(60, 70, 90))
        draw.text(((i % cols) * tile_w + 6, (i // cols) * tile_h + tile_h - 16),
                  "#%04d" % f, fill=(230, 230, 230))
    sheet.save(out_path)
    return {"path": out_path, "size": list(sheet.size), "tiles": len(frames),
            "sheet_frames": frames}


def preview_mp4(frames_dir: str, out_path: str, fps: int, bg_hex: str, frames: int,
                start_number: int = 1, width: int = REF_W, height: int = REF_H) -> dict:
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-framerate", str(fps), "-start_number", str(start_number),
           "-i", os.path.join(frames_dir, "frame_%04d.png"),
           "-f", "lavfi", "-i", "color=c=0x%s:s=%dx%d:r=%d" % (bg_hex, width, height, fps),
           "-filter_complex", "[1:v][0:v]overlay=0:0:format=auto,format=yuv420p",
           "-frames:v", str(frames), "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-r", str(fps), "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path]
    run(cmd, timeout=900)
    info = probe(out_path)
    info["path"] = out_path
    info["bytes"] = os.path.getsize(out_path)
    return info


def safety_overlay(frames_dir: str, frame: int, out_path: str, width: int, height: int) -> dict:
    """안전 영역 도해: 프레임 위에 StoryGenNews 자막·진행바 띠를 반투명으로 올린다(눈으로 보는 검수용)."""
    src = os.path.join(frames_dir, "frame_%04d.png" % frame)
    with Image.open(src) as im:
        base = im.convert("RGBA").resize((width, height), Image.LANCZOS)
    canvas = Image.new("RGBA", (width, height), (7, 11, 20, 255))
    canvas.alpha_composite(base)
    over = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    sx, sy = width / float(REF_W), height / float(REF_H)
    for name, (x, y, w, h) in SAFE_BANDS.items():
        box = [x * sx, y * sy, (x + w) * sx, (y + h) * sy]
        d.rectangle(box, fill=(224, 38, 28, 70), outline=(224, 38, 28, 220), width=2)
        d.text((box[0] + 6, box[1] + 4), name, fill=(255, 255, 255, 235))
    W = SUBJECT_WINDOW_PX
    d.rectangle([W["x0"] * sx, W["y0"] * sy, W["x1"] * sx, W["y1"] * sy],
                outline=(34, 197, 94, 200), width=2)
    d.text((W["x0"] * sx + 6, W["y0"] * sy + 4), "subject window (green)",
           fill=(200, 255, 210, 235))
    out = Image.alpha_composite(canvas, over).convert("RGB")
    out.save(out_path)
    return {"path": out_path, "frame": frame, "size": [width, height]}


def continuity_check(frames_dir: str, numbers: list, thumb=(270, 480)) -> dict:
    """프레임 연속성: 이웃 프레임 평균 절대차(0-255).

    RGBA 를 배경(#070b14) 위에 합성한 RGB + 알파 절반을 한 채널로 묶어 270x480 으로 줄여 비교한다.
    - identical_consecutive: 차이 < 1e-4 (같은 프레임이 두 번 나온 경우) -> 0 이어야 한다.
    - max < 12.0: 한 프레임 사이 평균 밝기 변화가 12 이상이면 튐(누락/점프)으로 본다.
    """
    prev = None
    diffs = []
    bg = np.array([7.0, 11.0, 20.0], dtype=np.float32)
    for f in numbers:
        p = os.path.join(frames_dir, "frame_%04d.png" % f)
        with Image.open(p) as im:
            im = im.convert("RGBA").resize(thumb, Image.BILINEAR)
            a = np.asarray(im, dtype=np.float32)
        al = a[..., 3:4] / 255.0
        cur = np.concatenate([a[..., :3] * al + bg * (1.0 - al), a[..., 3:4] * 0.5], axis=-1).reshape(-1)
        if prev is not None:
            diffs.append(float(np.abs(cur - prev).mean()))
        prev = cur
    if not diffs:
        return {"pairs": 0, "expected_pairs": max(0, len(numbers) - 1), "ok": False}
    d = np.asarray(diffs, dtype=np.float64)
    identical = int((d < 1e-4).sum())
    med = float(np.median(d))
    out = {
        "thumb": [thumb[0], thumb[1]],
        "pairs": int(len(d)), "expected_pairs": len(numbers) - 1,
        "mean": round(float(d.mean()), 4), "min": round(float(d.min()), 4),
        "max": round(float(d.max()), 4), "median": round(med, 4),
        "max_over_median": round(float(d.max() / max(med, 1e-6)), 2),
        "identical_consecutive": identical,
        "first": round(float(d[0]), 4), "last": round(float(d[-1]), 4),
        "series": [round(float(x), 4) for x in d],
        "ok": bool(len(d) == len(numbers) - 1 and identical == 0
                   and float(d.min()) > 1e-4 and float(d.max()) < 12.0),
    }
    return out


def v3_feature_check(manifest_path: str):
    """manifest.upgrades_v3 가 있으면 v3 업그레이드 4종이 실제로 장면에 들어갔는지 확인한다."""
    if not manifest_path or not os.path.exists(manifest_path):
        return None
    try:
        with open(manifest_path, encoding="utf-8") as fp:
            man = json.load(fp)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": "manifest_read: %s" % exc}
    u = man.get("upgrades_v3")
    if not isinstance(u, dict):
        return None
    dof = u.get("dof") or {}
    lights = u.get("lights") or []
    motion = u.get("motion") or {}
    proc = u.get("procedural_materials") or []
    win = motion.get("window_emission") or {}
    spots = [l for l in lights if l.get("type") == "SPOT"]
    warm_spot = [l for l in spots if (l.get("color") or [0, 0, 0])[0] > (l.get("color") or [0, 0, 0])[2]]
    cool_spot = [l for l in spots if (l.get("color") or [0, 0, 0])[2] > (l.get("color") or [0, 0, 0])[0]]
    out = {
        "dof_use": bool(dof.get("use_dof")),
        "dof_aperture_fstop": dof.get("aperture_fstop"),
        "dof_focus_distance": dof.get("focus_distance"),
        "warm_key_spot": bool(warm_spot),
        "cool_rim_spot": bool(cool_spot),
        "light_types": sorted({l.get("type") for l in lights}),
        "window_emission_animated": bool(win.get("animated")),
        "window_emission_hex": win.get("color_hex"),
        "bar_pop_count": len(motion.get("bar_pop") or []),
        "rate_arrow": bool(motion.get("rate_arrow")),
        "red_arrow": bool(motion.get("red_arrow")),
        "house_squash": bool(motion.get("house_squash")),
        "coin_count": len(motion.get("coins") or []),
        "procedural_material_count": len(proc),
        "procedural_materials": proc,
    }
    out["ok"] = bool(out["dof_use"] and out["warm_key_spot"] and out["cool_rim_spot"]
                     and out["window_emission_animated"] and out["bar_pop_count"] == 3
                     and out["rate_arrow"] and out["red_arrow"] and out["coin_count"] >= 1
                     and out["procedural_material_count"] >= 4)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", required=True)
    ap.add_argument("--manifest", default="")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--expect-frames", type=int, default=150)
    ap.add_argument("--width", type=int, default=REF_W)
    ap.add_argument("--height", type=int, default=REF_H)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--bg", default="070b14")
    ap.add_argument("--preview-mp4", action="store_true")
    ap.add_argument("--contact-sheet", action="store_true")
    ap.add_argument("--mp4-name", default="diorama_rate_preview.mp4")
    ap.add_argument("--sheet-name", default="diorama_rate_grid.png")
    ap.add_argument("--qc-name", default="qc.json")
    ap.add_argument("--skip-halo", action="store_true")
    ap.add_argument("--skip-continuity", action="store_true")
    ap.add_argument("--safety-overlay", action="store_true")
    ap.add_argument("--safety-name", default="diorama_rate_safety.png")
    args = ap.parse_args()

    frames_dir = os.path.abspath(args.frames_dir)
    out_dir = os.path.abspath(args.out_dir or os.path.dirname(frames_dir))
    os.makedirs(out_dir, exist_ok=True)
    qc = {"schema": SCHEMA, "frames_dir": frames_dir, "ok": False, "checks": {}, "errors": [],
          "contract": {"width": args.width, "height": args.height, "fps": args.fps,
                       "expect_frames": args.expect_frames}}

    # ① 프레임 목록
    names = sorted(n for n in os.listdir(frames_dir) if n.lower().endswith(".png"))
    numbers = []
    for n in names:
        try:
            numbers.append(int(os.path.splitext(n)[0].split("_")[-1]))
        except ValueError:
            pass
    numbers.sort()
    seq_ok = numbers == list(range(numbers[0], numbers[0] + len(numbers))) if numbers else False
    qc["checks"]["frames"] = {
        "count": len(numbers), "first": numbers[0] if numbers else None,
        "last": numbers[-1] if numbers else None, "sequential": seq_ok,
        "expected": args.expect_frames, "ok": len(numbers) == args.expect_frames and seq_ok,
    }

    sizes = {}
    for n in names[:1] + names[len(names) // 2:len(names) // 2 + 1] + names[-1:]:
        with Image.open(os.path.join(frames_dir, n)) as im:
            sizes[n] = [im.size[0], im.size[1], im.mode]
    res_ok = all(v[0] == args.width and v[1] == args.height for v in sizes.values())
    rgba_ok = all(v[2] == "RGBA" for v in sizes.values())
    qc["checks"]["resolution"] = {"samples": sizes, "ok": bool(res_ok and rgba_ok),
                                  "rgba": rgba_ok}

    # ② 알파 가장자리(샘플 프레임)
    sample = sorted(set([numbers[0], numbers[len(numbers) // 2], numbers[-1]])) if numbers else []
    edge = {}
    for f in sample:
        arr = load_rgba(os.path.join(frames_dir, "frame_%04d.png" % f))
        edge["frame_%04d" % f] = alpha_checks(arr)
    straight_ok = all(v.get("straight_alpha_like") in (True,) for v in edge.values()) if edge else False
    qc["checks"]["alpha_edge"] = {"frames": edge, "ok": bool(straight_ok)}

    if not args.skip_halo and sample:
        halos = [halo_check(frames_dir, f, out_dir, args.bg, args.width, args.height) for f in
                 sorted(set([numbers[0], numbers[len(numbers) // 2], numbers[-1]]))]
        qc["checks"]["halo"] = {"frames": halos, "ok": all(h.get("ok") for h in halos)}

    # ④ 안전 영역(모든 프레임)
    band_totals = {k: 0 for k in SAFE_BANDS}
    band_totals["in_subject_window_px"] = 0
    band_totals["total_nonzero_px"] = 0
    worst = None
    for f in numbers:
        arr = load_rgba(os.path.join(frames_dir, "frame_%04d.png" % f))
        band = safety_checks(arr, args.width, args.height)
        for k in band_totals:
            band_totals[k] += band.get(k, 0)
        if band.get("total_nonzero_px", 0) and worst is None:
            worst = {"frame": f, "bbox_px": _bbox(arr)}
    band_sum = sum(v for k, v in band_totals.items()
                   if k not in ("in_subject_window_px", "total_nonzero_px"))
    qc["checks"]["safety_bands"] = {
        "bands": SAFE_BANDS, "alpha_px_in_bands": band_totals,
        "bands_total_in": band_sum, "ok": band_sum == 0,
    }
    if numbers:
        arr = load_rgba(os.path.join(frames_dir, "frame_%04d.png" % numbers[0]))
        qc["checks"]["bbox_first"] = _bbox(arr)
    # ⑤ 프레임 연속성
    if not args.skip_continuity and len(numbers) > 1:
        qc["checks"]["continuity"] = continuity_check(frames_dir, numbers)

    # v3 기능 확인(manifest.upgrades_v3 가 있을 때만)
    v3 = v3_feature_check(args.manifest)
    if v3 is not None:
        qc["checks"]["v3_features"] = v3

    if args.safety_overlay and numbers:
        mid = numbers[len(numbers) // 2]
        qc["safety_overlay"] = safety_overlay(frames_dir, mid,
                                             os.path.join(out_dir, args.safety_name),
                                             args.width, args.height)

    # 미리보기 산출
    if args.contact_sheet and numbers:
        step = max(1, len(numbers) // 25)
        picks = numbers[::step][:25]
        qc["contact_sheet"] = contact_sheet(picks, frames_dir,
                                            os.path.join(out_dir, args.sheet_name))
    if args.preview_mp4 and numbers:
        try:
            qc["preview_mp4"] = preview_mp4(frames_dir, os.path.join(out_dir, args.mp4_name),
                                            args.fps, args.bg, len(numbers), numbers[0],
                                            args.width, args.height)
            qc["preview_mp4"]["ok"] = (
                abs(qc["preview_mp4"].get("duration", 0) - len(numbers) / float(args.fps)) < 0.2
                and qc["preview_mp4"].get("width") == args.width
                and qc["preview_mp4"].get("height") == args.height
                and abs(qc["preview_mp4"].get("fps", 0) - args.fps) < 0.01)
        except Exception as exc:  # noqa: BLE001
            qc["errors"].append("preview_mp4: %s" % exc)
            qc["preview_mp4"] = {"ok": False}

    required = ["frames", "resolution", "alpha_edge", "safety_bands", "continuity"]
    if args.skip_continuity:
        required.remove("continuity")
    qc["ok"] = all(qc["checks"].get(k, {}).get("ok") for k in required) and not qc["errors"]
    qc["passed"] = {k: bool(v.get("ok")) for k, v in qc["checks"].items()
                    if isinstance(v, dict) and "ok" in v}

    qc_path = os.path.join(out_dir, args.qc_name)
    with open(qc_path, "w", encoding="utf-8") as fp:
        json.dump(qc, fp, ensure_ascii=False, indent=2)

    # manifest 에 qc 블록 병합(있으면)
    if args.manifest and os.path.exists(args.manifest):
        try:
            with open(args.manifest, encoding="utf-8") as fp:
                man = json.load(fp)
            man["qc"] = {
                "ok": qc["ok"], "passed": qc["passed"],
                "checks": qc["checks"]["frames"], "resolution": qc["checks"]["resolution"]["ok"],
                "alpha_edge_ok": qc["checks"]["alpha_edge"]["ok"],
                "bands_total_in": qc["checks"]["safety_bands"]["bands_total_in"],
                "continuity_ok": (qc["checks"].get("continuity") or {}).get("ok"),
                "continuity_identical_consecutive": (qc["checks"].get("continuity") or {}).get("identical_consecutive"),
                "continuity_max": (qc["checks"].get("continuity") or {}).get("max"),
                "v3_features_ok": (qc["checks"].get("v3_features") or {}).get("ok"),
                "qc_path": qc_path,
            }
            with open(args.manifest, "w", encoding="utf-8") as fp:
                json.dump(man, fp, ensure_ascii=False, indent=2)
        except Exception as exc:  # noqa: BLE001
            qc["errors"].append("manifest_merge: %s" % exc)

    print("QC_RESULT %s" % json.dumps({
        "ok": qc["ok"],
        "frames": qc["checks"]["frames"]["count"],
        "resolution_ok": qc["checks"]["resolution"]["ok"],
        "alpha_edge_ok": qc["checks"]["alpha_edge"]["ok"],
        "bands_total_in": qc["checks"]["safety_bands"]["bands_total_in"],
        "continuity_ok": (qc["checks"].get("continuity") or {}).get("ok"),
        "continuity_identical": (qc["checks"].get("continuity") or {}).get("identical_consecutive"),
        "v3_features_ok": (qc["checks"].get("v3_features") or {}).get("ok"),
        "mp4": (qc.get("preview_mp4") or {}).get("ok"),
        "qc": qc_path,
    }, ensure_ascii=False), flush=True)
    return 0 if qc["ok"] else 1


def _bbox(arr: np.ndarray) -> dict:
    a = arr[..., 3]
    ys, xs = np.nonzero(a)
    if len(ys) == 0:
        return {"x0": None, "y0": None, "x1": None, "y1": None}
    return {"x0": int(xs.min()), "y0": int(ys.min()), "x1": int(xs.max()), "y1": int(ys.max())}


if __name__ == "__main__":
    sys.exit(main())
