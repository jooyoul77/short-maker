#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""composite_overlay_test.py - solid-backdrop character clip -> real-photo plate.

#411 test: 2D anime character (flat #192A40 backdrop) onto a 1080x1920 night
bedroom photo, bottom-anchored, 6.0s, 30fps, plus a 6-frame review grid.

Matte (no model download, no GPU)
---------------------------------
1. bg proof: a pixel is *background* only when it is within `--bg-tol` of the
   key colour (chebyshev, default 6).
2. background reachability: background pixels connected to the frame border are
   transparent. Background-coloured pixels enclosed by the character (dark navy
   fabric patches that match the backdrop) stay opaque - this is what keeps dark
   clothing from turning see-through.
3. alpha = reachability silhouette, feathered by `--feather` px for anti-aliasing.
   Colour is left untouched (no unmix amplification), so no coloured blotches.
4. optional `--box x0,y0,x1,y1`: blank a rectangle (a captured mouse cursor) to
   the key colour before step 1.

Requires: ffmpeg/ffprobe on PATH, numpy, Pillow. cv2 is used when present.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageFilter

try:  # optional, only makes the flood fill faster
    import cv2  # type: ignore
except Exception:  # pragma: no cover
    cv2 = None


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        tail = (p.stderr or p.stdout or "").strip().splitlines()[-6:]
        raise RuntimeError("cmd failed rc=%d: %s\n%s"
                           % (p.returncode, " ".join(cmd[:6]), "\n".join(tail)))
    return p


def probe(path):
    p = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height,r_frame_rate:format=duration",
             "-of", "json", path])
    j = json.loads(p.stdout)
    st = (j.get("streams") or [{}])[0]
    num, den = (st.get("r_frame_rate") or "30/1").split("/")
    return {"w": int(st.get("width") or 0), "h": int(st.get("height") or 0),
            "fps": float(num) / float(den or 1),
            "duration": float((j.get("format") or {}).get("duration") or 0)}


def box_sum(a, r):
    """Sum over a (2r+1) window for every pixel."""
    if r <= 0:
        return a.astype(np.float64)
    cs = np.zeros((a.shape[0] + 1, a.shape[1] + 1), dtype=np.float64)
    cs[1:, 1:] = a.cumsum(0).cumsum(1)
    h, w = a.shape
    ys, xs = np.mgrid[0:h, 0:w]
    y0, y1 = np.clip(ys - r, 0, h), np.clip(ys + r + 1, 0, h)
    x0, x1 = np.clip(xs - r, 0, w), np.clip(xs + r + 1, 0, w)
    return cs[y1, x1] - cs[y0, x1] - cs[y1, x0] + cs[y0, x0]


def reach_from_border(bg_like):
    """True where bg_like pixel is connected (4-conn) to the frame border."""
    h, w = bg_like.shape
    if cv2 is not None:
        m = bg_like.astype(np.uint8).copy()
        # pad 1 px of border so a single fill covers every border seed
        pad = np.zeros((h + 2, w + 2), np.uint8)
        pad[1:-1, 1:-1] = m
        pad[0, :] = pad[-1, :] = pad[:, 0] = pad[:, -1] = 1
        pad[0, 0] = pad[0, -1] = pad[-1, 0] = pad[-1, -1] = 1
        mask = np.zeros((h + 4, w + 4), np.uint8)
        cv2.floodFill(pad, mask, (0, 0), 2)
        return pad[1:-1, 1:-1] == 2
    # fallback: coarse BFS on a 4x downscale, then intersect with bg_like
    k = 4
    dh, dw = (h + k - 1) // k, (w + k - 1) // k
    small = np.zeros((dh * k, dw * k), bool)
    small[:h, :w] = bg_like
    small = small.reshape(dh, k, dw, k).all(axis=(1, 3))
    cur = np.zeros_like(small)
    cur[0, :] = small[0, :]
    cur[-1, :] = small[-1, :]
    cur[:, 0] = small[:, 0]
    cur[:, -1] = small[:, -1]
    while True:
        nxt = cur.copy()
        nxt[1:, :] |= cur[:-1, :]
        nxt[:-1, :] |= cur[1:, :]
        nxt[:, 1:] |= cur[:, :-1]
        nxt[:, :-1] |= cur[:, 1:]
        nxt &= small
        if np.array_equal(nxt, cur):
            break
        cur = nxt
    big = np.repeat(np.repeat(cur, k, axis=0), k, axis=1)[:h, :w]
    return big & bg_like


def matte(rgb, key, bg_tol):
    """rgb float32 HxWx3 -> alpha float32 0..1 (silhouette + AA handled later)."""
    d = np.abs(rgb - key).max(axis=2)
    bg_like = d <= bg_tol
    outside = reach_from_border(bg_like)
    # background-coloured pixels that are enclosed stay inside (dark clothing fix)
    inside = ~outside
    return inside.astype(np.float32)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--start", type=float, default=18.0)
    ap.add_argument("--dur", type=float, default=6.0)
    ap.add_argument("--bg", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--grid", default="")
    ap.add_argument("--work", default="")
    ap.add_argument("--key", default="192A40")
    ap.add_argument("--bg-tol", type=int, default=6)
    ap.add_argument("--feather", type=float, default=0.8)
    ap.add_argument("--box", default="")
    ap.add_argument("--min-blob", type=int, default=12,
                    help="drop inside blobs smaller than this (px) - cursors, specks")
    ap.add_argument("--target-w", type=int, default=1080)
    ap.add_argument("--target-h", type=int, default=1920)
    ap.add_argument("--align", choices=["bottom", "bottom-right", "center"], default="bottom")
    ap.add_argument("--shadow", type=float, default=0.30)
    ap.add_argument("--shadow-blur", type=float, default=34.0)
    ap.add_argument("--shadow-dx", type=int, default=0)
    ap.add_argument("--shadow-dy", type=int, default=14)
    ap.add_argument("--warm", type=float, default=0.06)
    ap.add_argument("--sharpen", type=float, default=0.8)
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args(argv)

    key = np.array([int(a.key[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)
    rect = tuple(int(v) for v in a.box.split(",")) if a.box else None

    src = probe(a.src)
    if not (0 <= a.start < src["duration"]):
        raise SystemExit("start %.2f outside source duration %.2f" % (a.start, src["duration"]))
    dur = min(a.dur, src["duration"] - a.start)

    work = a.work or tempfile.mkdtemp(prefix="composite_")
    fr_src, fr_out = os.path.join(work, "src"), os.path.join(work, "out")
    for d in (fr_src, fr_out):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)

    run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % a.start, "-t", "%.3f" % dur,
         "-i", a.src, "-an", "-vf", "fps=%g" % a.fps, os.path.join(fr_src, "f%05d.png")])
    names = sorted(os.listdir(fr_src))
    if not names:
        raise SystemExit("no frames extracted")
    n = len(names)
    print("frames=%d src=%dx%d fps=%.2f dur=%.3f floodfill=%s"
          % (n, src["w"], src["h"], src["fps"], dur, "cv2" if cv2 is not None else "numpy"))

    alphas, rgbs, bbox = [], [], None
    for nm in names:
        rgb = np.array(Image.open(os.path.join(fr_src, nm)).convert("RGB")).astype(np.float32)
        if rect:
            x0, y0, x1, y1 = rect
            rgb[max(0, y0):y1, max(0, x0):x1] = key
        al = matte(rgb, key, a.bg_tol)
        if a.min_blob > 0:  # kill tiny detached blobs (cursor leftovers)
            s = box_sum(al, 2)
            al[(al > 0) & (s < a.min_blob)] = 0.0
        alphas.append(al)
        rgbs.append(rgb.astype(np.uint8))
        ys, xs = np.where(al > 0)
        if len(xs):
            b = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
            bbox = b if bbox is None else (min(bbox[0], b[0]), min(bbox[1], b[1]),
                                           max(bbox[2], b[2]), max(bbox[3], b[3]))
    if bbox is None:
        raise SystemExit("empty matte - wrong --key?")
    bx0, by0, bx1, by1 = bbox
    bw, bh = bx1 - bx0 + 1, by1 - by0 + 1
    cover = 100.0 * np.mean([al.mean() for al in alphas])
    print("bbox=%d,%d,%d,%d w=%d h=%d alpha_mean=%.1f%%" % (bx0, by0, bx1, by1, bw, bh, cover))

    plate = Image.open(a.bg).convert("RGB")
    if plate.size != (a.target_w, a.target_h):
        plate = plate.resize((a.target_w, a.target_h), Image.LANCZOS)
    scale = a.target_w / float(bw)
    cw, ch = int(round(bw * scale)), int(round(bh * scale))
    if ch > a.target_h:
        ch, cw = a.target_h, int(round(bw * (a.target_h / float(bh))))
    if a.align == "bottom":
        cx, cy = (a.target_w - cw) // 2, a.target_h - ch
    elif a.align == "bottom-right":
        cx, cy = a.target_w - cw - int(0.02 * a.target_w), a.target_h - ch
    else:
        cx, cy = (a.target_w - cw) // 2, (a.target_h - ch) // 2
    print("place scale=%.3f size=%dx%d at=(%d,%d) height_pct=%.1f"
          % (scale, cw, ch, cx, cy, 100.0 * ch / a.target_h))

    base = np.asarray(plate).astype(np.float32)
    shadow_fill = Image.new("RGB", (1, 1), (26, 21, 19))

    for i, nm in enumerate(names):
        al = Image.fromarray((alphas[i] * 255).astype(np.uint8))
        if a.feather > 0:
            al = al.filter(ImageFilter.GaussianBlur(a.feather))
        c = Image.fromarray(rgbs[i][by0:by1 + 1, bx0:bx1 + 1]).convert("RGBA")
        c.putalpha(al.crop((bx0, by0, bx1 + 1, by1 + 1)))
        c = c.resize((cw, ch), Image.LANCZOS)
        if a.warm > 0:
            arr = np.asarray(c).astype(np.float32)
            arr[..., 0] *= 1.0 + a.warm
            arr[..., 1] *= 1.0 + a.warm * 0.25
            arr[..., 2] *= 1.0 - a.warm * 0.55
            c = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
        if a.sharpen > 0:
            c = c.filter(ImageFilter.UnsharpMask(radius=1.2, percent=int(80 * a.sharpen), threshold=2))

        frame = Image.fromarray(base.astype(np.uint8))
        if a.shadow > 0:
            sh = c.getchannel("A").filter(ImageFilter.GaussianBlur(a.shadow_blur)) \
                                  .point(lambda v: int(v * a.shadow))
            sh_layer = Image.merge("RGBA", (*shadow_fill.resize((cw, ch)).split(), sh))
            layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
            layer.paste(sh_layer, (cx - a.shadow_dx, cy - a.shadow_dy), sh_layer)
            frame = Image.alpha_composite(frame.convert("RGBA"), layer).convert("RGB")
        frame.paste(c, (cx, cy), c)
        frame.save(os.path.join(fr_out, "o%05d.png" % (i + 1)))

    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    run(["ffmpeg", "-v", "error", "-y", "-framerate", "%g" % a.fps,
         "-i", os.path.join(fr_out, "o%05d.png"),
         "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
         "-map", "0:v", "-map", "1:a", "-shortest",
         "-c:v", "libx264", "-preset", "medium", "-crf", str(a.crf),
         "-pix_fmt", "yuv420p", "-r", "%g" % a.fps, "-c:a", "aac", "-b:a", "128k",
         "-movflags", "+faststart", a.out])

    if a.grid:
        picks = [0, int(round(n * 0.2)), int(round(n * 0.4)),
                 int(round(n * 0.6)), int(round(n * 0.8)), n - 1]
        tw, th, gap = a.target_w // 2, a.target_h // 2, 8
        grid = Image.new("RGB", (3 * tw + 4 * gap, 2 * th + 3 * gap), (16, 16, 18))
        for k, idx in enumerate(picks):
            im = Image.open(os.path.join(fr_out, "o%05d.png" % (idx + 1))).resize((tw, th), Image.LANCZOS)
            grid.paste(im, (gap + (k % 3) * (tw + gap), gap + (k // 3) * (th + gap)))
        grid.save(a.grid, quality=92)

    info = {"src": os.path.basename(a.src), "start": a.start, "dur": round(dur, 3),
            "frames": n, "fps": a.fps, "bbox": [bx0, by0, bx1, by1],
            "alpha_mean_pct": round(float(cover), 2),
            "place": {"scale": round(scale, 4), "w": cw, "h": ch, "x": cx, "y": cy,
                      "height_pct": round(100.0 * ch / a.target_h, 1)},
            "key": a.key, "box": rect, "floodfill": "cv2" if cv2 is not None else "numpy",
            "out": os.path.abspath(a.out), "grid": os.path.abspath(a.grid) if a.grid else ""}
    with open(os.path.join(work, "composite_info.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=2)
    print("INFO " + json.dumps(info, ensure_ascii=False))
    if not a.keep and not a.work:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
