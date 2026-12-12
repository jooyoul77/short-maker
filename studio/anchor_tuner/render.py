"""12초 미리보기 mp4 + 눈 3프레임 + 게이트. 전부 CPU."""
from __future__ import annotations

import copy
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim

from . import face as F
from . import landmarks as L
from . import motion as M
from . import schema, voice_timeline

FPS, TOTAL, CLIP = 25, 12.0, 11.05
CROP = (450, 670, 550, 620)   # x0,x1,y0,y1 (#250 크롭)
OUT = schema.ROOT / "work" / "anchor_tuner" / "out"
FF, FP = "ffmpeg", "ffprobe"


def ensure_timeline(cfg, graph_sentence=2, force=False):
    if force or not cfg["timeline"]["auto"]:
        cfg["timeline"]["auto"], _ = voice_timeline.auto_timeline(cfg, graph_sentence)
    return cfg


def build_renderer(cfg):
    img, P2, ds = F.apply_face(cfg["face"])
    ev = M.shift_events(cfg["timeline"]["auto"], cfg["timeline"]["manual_offsets"])
    return M.FrameRenderer(cfg, ev, img, P2), ds, P2


def render_preview(cfg, out_mp4, log=print):
    out_mp4 = Path(out_mp4); out_mp4.parent.mkdir(parents=True, exist_ok=True)
    fr, ds, P2 = build_renderer(cfg)
    audio = str(schema.ROOT / cfg["timeline"]["audio"])
    fc = (f"[0:v]fade=t=out:st={TOTAL - 0.25}:d=0.25,format=yuv420p[v];"
          f"[1:a]afade=t=out:st={CLIP - 0.2}:d=0.2,apad=whole_dur={TOTAL}[a]")
    cmd = [FF, "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L.W}x{L.H}", "-r", str(FPS), "-i", "-",
           "-ss", "0", "-t", str(CLIP), "-i", audio, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", str(TOTAL), str(out_mp4)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cs = []
    for i in range(int(TOTAL * FPS)):
        t = min(i / FPS, CLIP)            # 11.05초 이후는 마지막 상태(정면 응시) 유지
        img, s = fr.frame(t)
        cs.append(s["c"])
        p.stdin.write(np.ascontiguousarray(img).tobytes())
    p.stdin.close(); rc = p.wait()
    if rc:
        raise RuntimeError(f"ffmpeg 종료코드 {rc}")
    cs = np.array(cs)
    k = int(np.argmax(cs)); half = int(np.argmin(np.abs(cs[:k + 1] - 0.5))) if cs.max() > 0 else 0
    log(f"렌더 완료 {out_mp4.name} (최대 눈감김 c={cs.max():.2f}, 프레임 open=0 half={half} closed={k})")
    return {"frames": {"open": 0, "half": half, "closed": k}, "c": cs.tolist()}


def read_frame(mp4, idx):
    cap = cv2.VideoCapture(str(mp4)); cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, bgr = cap.read(); cap.release()
    if not ok:
        raise RuntimeError(f"프레임 {idx} 읽기 실패")
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def extract_eyes(mp4, info, outdir):
    outdir = Path(outdir); x0, x1, y0, y1 = CROP; tiles = []
    for name in ("open", "half", "closed"):
        fr = read_frame(mp4, info["frames"][name])
        crop = cv2.resize(fr[y0:y1, x0:x1], None, fx=2, fy=2, interpolation=cv2.INTER_LANCZOS4)
        cv2.imwrite(str(outdir / f"anchor_tuner_eye_{name}.png"), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
        tiles.append(crop); tiles.append(np.full((6, crop.shape[1], 3), 255, np.uint8))
    cv2.imwrite(str(outdir / "anchor_tuner_eye_strip_3.png"), cv2.cvtColor(np.vstack(tiles[:-1]), cv2.COLOR_RGB2BGR))


def _ssim(a, b):
    return float(ssim(a, b, channel_axis=2, data_range=255))


def _polys(P, grow=6):
    m = np.zeros((L.H, L.W), np.uint8)
    for idx in (L.EYE_L["upper"] + L.EYE_L["lower"], L.EYE_R["upper"] + L.EYE_R["lower"], L.MOUTH_OUTER):
        cv2.fillPoly(m, [P[idx].astype(np.int32)], 255)
    return cv2.dilate(m, np.ones((grow * 2 + 1, grow * 2 + 1), np.uint8)) > 0


def gate_identity():
    c = schema.default_config(); c["motion"].update(blink_interval_s=None, nod_strength=0.0, tilt_strength=0.0)
    img, P2, ds = F.apply_face(c["face"])
    fr = M.FrameRenderer(c, [], img, P2)
    out, _ = fr.frame(1.0)
    base = L.load_base_rgb()
    return {"ssim": _ssim(base, out), "pixel_identical": bool(np.array_equal(base, out)), "displacement_is_none": ds is None}


def gate_face(cfg, mp4, info):
    base, P = L.load_base_rgb(), L.load()
    fr, ds, P2 = build_renderer(cfg)
    raw, _ = fr.frame(0.0)
    enc = read_frame(mp4, 0)
    o = P[L.OVAL]; x0, y0 = o.min(0).astype(int); x1, y1 = o.max(0).astype(int)
    o2 = P2[L.OVAL]
    area0 = (o[:, 0].max() - o[:, 0].min()) * (o[:, 1].max() - o[:, 1].min())
    area1 = (o2[:, 0].max() - o2[:, 0].min()) * (o2[:, 1].max() - o2[:, 1].min())
    keep = ~_polys(P)[y0:y1, x0:x1]
    res = {"bbox_area_change_pct": float((area1 / area0 - 1) * 100), "bbox_note": "랜드마크를 변위장으로 1차 근사 이동해 계산(재검출 아님)"}
    for k, img in (("raw", raw), ("mp4", enc)):
        a, b = base[y0:y1, x0:x1], img[y0:y1, x0:x1]
        res[f"face_ssim_{k}"] = _ssim(a, b)
        res[f"mad_outside_eye_mouth_{k}"] = float(np.abs(a.astype(np.float32) - b.astype(np.float32))[keep].mean())
    return res


def gate_eye(cfg, mp4, info):
    base = L.load_base_rgb(); fr, _, _ = build_renderer(cfg)
    closed = read_frame(mp4, info["frames"]["closed"]); opn = read_frame(mp4, info["frames"]["open"])
    res = {}
    for name, e in zip(("left", "right"), fr.eyes):
        r = e.irs
        Y, X = np.mgrid[0:L.H, 0:L.W]
        disc = ((X - e.iris[0]) ** 2 + (Y - e.iris[1]) ** 2) <= r * r
        core = ((X - e.iris[0]) ** 2 + (Y - e.iris[1]) ** 2) <= (r * 0.6) ** 2
        ref = np.median(base[core].reshape(-1, 3), axis=0)
        xs = np.clip(np.arange(L.W) - e.x0, 0, len(e.bot) - 1)
        band = np.abs(Y - e.bot[xs][None, :]) <= 4.0   # 속눈썹 선 띠 제외
        def count(img):
            d = np.linalg.norm(img.astype(np.float32) - ref[None, None, :], axis=2) < 40
            return int((d & disc & ~band).sum())
        res[name] = {"iris_like_pixels_closed": count(closed), "iris_like_pixels_open(참고)": count(opn), "disc_px": int(disc.sum())}
    return res


def gate_probe(mp4):
    r = subprocess.run([FP, "-v", "error", "-show_entries", "stream=codec_name,width,height,r_frame_rate,duration,sample_rate,channels:format=duration",
                        "-of", "json", str(mp4)], capture_output=True, text=True)
    return json.loads(r.stdout)


def compare_renders(a, b, idx=(0, 25, 60, 100, 150, 200, 260, 290)):
    s = [_ssim(read_frame(a, i), read_frame(b, i)) for i in idx]
    return {"frames": list(idx), "ssim_min": min(s), "ssim_mean": float(np.mean(s))}


def verify_reload(cfg, mp4_a, tmpdir, log=print):
    """저장 → 불러오기 → 재렌더 → 직전 결과와 SSIM 비교(게이트 ②)."""
    tmpdir = Path(tmpdir); tmpdir.mkdir(parents=True, exist_ok=True)
    c = copy.deepcopy(cfg); c["name"] = "verify_reload_tmp"
    for old in tmpdir.glob("*.json"): old.unlink()
    path = schema.save_config(c, tmpdir)
    c2 = schema.load_config(path)
    b = Path(mp4_a).with_name("reload_check.mp4")
    render_preview(c2, b, log)
    r = compare_renders(mp4_a, b); r["reloaded_equal"] = (c2["face"] == cfg["face"] and c2["motion"] == cfg["motion"] and c2["timeline"]["auto"] == cfg["timeline"]["auto"])
    return r
