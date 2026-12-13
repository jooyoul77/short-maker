"""참고 영상(유튜브 URL·로컬 mp4) 컷 길이 · 눈 깜빡임 · 쉼(무음) 타이밍 분석 도구.

스키마: video_cut_blink_v1   (분석 전용. 원본 화면·음성은 재배포 금지, 통계만 남긴다)

명령:
  python -m studio.tools.video_cut_blink_analyzer run <INPUT> --name ref260 [--sample-fps 20] [--cleanup] [--max-seconds N]
  python -m studio.tools.video_cut_blink_analyzer cuts <INPUT> --name ref260
  python -m studio.tools.video_cut_blink_analyzer blink <cuts.json> [--sample-fps 20] [--out ear.jsonl]
  python -m studio.tools.video_cut_blink_analyzer selftest

의존성: ffmpeg/ffprobe(필수), cv2·numpy·Pillow, scenedetect(선택, 없으면 ffmpeg scene 폴백),
        mediapipe(blink 단계만; 모듈 import 에는 불필요), yt_dlp(URL 다운로드 때만).
mediapipe·scenedetect·yt_dlp 는 함수 안에서 lazy import 한다.
출력: output/ref_analysis/<name>/ (cuts.json·ear.jsonl·ref_blink_<tag>.json),
      rendered/ref_blink_<tag>/ (시트·타임라인·cut_table.md). tag = name 에서 앞 'ref' 를 뗀 것.
비율 단위: zero_blink_cut_ratio* 는 0~1, share_*·blink_within_1s_after_cut 은 % (중복 태그라 합 100 아님).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "video_cut_blink_v1"
FACE_MODEL = ROOT / "work" / "anchor_gaze_gesture" / "models" / "face_landmarker.task"
MP_VENV_PY = ROOT / "work" / "anchor_gaze_gesture" / "venv" / "Scripts" / "python.exe"
R_EYE = [33, 160, 158, 133, 153, 144]   # 화면 왼쪽 눈
L_EYE = [362, 385, 387, 263, 373, 380]


def rel(p) -> str:
    p = Path(p)
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except Exception:
        return p.as_posix()


def tag_of(name: str) -> str:
    return name[3:] if name.startswith("ref") and len(name) > 3 else name


def out_dir(name: str) -> Path:
    return ROOT / "output" / "ref_analysis" / name


def render_dir(name: str) -> Path:
    return ROOT / "rendered" / f"ref_blink_{tag_of(name)}"


def default_name(inp: str) -> str:
    m = re.search(r"(?:youtu\.be/|v=)([\w-]{6,})", inp)
    if re.match(r"https?://", inp) and m:
        return m.group(1)
    return Path(inp).stem


# ───────────────────────── 순수 통계 함수 ─────────────────────────
def eye_ratio(pts, idx) -> float:
    p = [pts[i] for i in idx]
    w = abs(p[0][0] - p[3][0])
    if w <= 1e-9:
        return 0.0
    gap = (abs(p[1][1] - p[5][1]) + abs(p[2][1] - p[4][1])) / 2.0
    return gap / w


def thr_from(p50: float, p80: float) -> float:
    return float(min(0.14, max(0.05, 0.55 * p80)))


def _runs(flags):
    i, n = 0, len(flags)
    while i < n:
        if flags[i]:
            j = i
            while j + 1 < n and flags[j + 1]:
                j += 1
            yield i, j
            i = j + 1
        else:
            i += 1


def detect_blinks(ear, t, thr, max_dur_s=0.9):
    n = len(ear)
    below = [e is not None and e < thr for e in ear]
    for i in range(1, n - 1):  # 1프레임 구멍 메우기
        if not below[i] and ear[i] is not None and below[i - 1] and below[i + 1]:
            below[i] = True
    dts = sorted(t[i + 1] - t[i] for i in range(n - 1)) if n > 1 else [0.05]
    dt = dts[len(dts) // 2]
    blinks, longs = [], []
    for a, b in _runs(below):
        if b - a + 1 < 2:
            continue
        mn, km = min((ear[k], k) for k in range(a, b + 1) if ear[k] is not None)
        dur = (t[b] - t[a]) + dt
        item = {"start_s": round(t[a], 3), "trough_s": round(t[km], 3), "end_s": round(t[b] + dt, 3),
                "dur_ms": round(dur * 1000, 1), "depth": round(1 - mn / thr, 3)}
        (blinks if dur <= max_dur_s else longs).append(item)
    return {"blinks": blinks, "long_closures": longs}


def cut_guard(blinks, cuts, gap_s=0.12):
    """컷 경계 직후 gap_s 안에서 시작한 blink 는 추적 리셋 오검출로 보고 버린다."""
    starts = [c["start"] for c in cuts[1:]]
    kept, dropped = [], 0
    for b in blinks:
        if any(0 <= b["start_s"] - s <= gap_s for s in starts):
            dropped += 1
        else:
            kept.append(b)
    return kept, dropped


def classify(t, cuts, silences, pre_s=0.8, post_s=0.5):
    tags = []
    bounds = [c["start"] for c in cuts[1:]]
    if any(0 < b - t <= pre_s for b in bounds):
        tags.append("pre_cut")
    tags.append("rest" if any(s <= t <= e for s, e in silences) else "speech")
    if any(0 <= t - b < post_s for b in bounds):
        tags.append("post_cut")
    return tags


def label_of(tags):
    for k in ("pre_cut", "rest", "post_cut", "speech"):
        if k in tags:
            return k
    return "speech"


def cuts_from_boundaries(bounds, total, min_len=0.3):
    keep, last = [], 0.0
    for b in sorted(bounds):
        if b - last >= min_len and total - b >= min_len:
            keep.append(b)
            last = b
    edges = [0.0] + keep + [float(total)]
    return [{"start": edges[i], "end": edges[i + 1], "dur": edges[i + 1] - edges[i]} for i in range(len(edges) - 1)]


def _pct(v, q):
    if not v:
        return None
    s = sorted(v)
    k = (len(s) - 1) * q / 100.0
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    return float(s[lo] + (s[hi] - s[lo]) * (k - lo))


def _mean(v):
    return float(sum(v) / len(v)) if v else None


def _r(x, n=3):
    return None if x is None else round(float(x), n)


def summarize(cuts, blinks, long_closures, face_cov, silences, audio, meta, extra=None):
    """cuts:[{start,end,dur}], blinks:[{trough_s,dur_ms,tags}], face_cov: 컷별 얼굴 비율(0~1)."""
    extra = extra or {}
    dur = meta.get("duration") or (cuts[-1]["end"] if cuts else 0)
    valid = [(face_cov[i] if i < len(face_cov) else 1.0) >= 0.5 for i in range(len(cuts))]

    def cut_of(tt):
        for i, c in enumerate(cuts):
            if c["start"] <= tt < c["end"] or (i == len(cuts) - 1 and tt >= c["start"]):
                return i
        return None

    per = [[] for _ in cuts]
    for b in blinks:
        i = cut_of(b["trough_s"])
        if i is not None:
            per[i].append(b)
    durs = [c["dur"] for c in cuts]
    vi = [i for i in range(len(cuts)) if valid[i]]
    zero = {i for i in vi if not per[i]}
    u3 = [i for i in vi if cuts[i]["dur"] < 3.0]
    o3 = [i for i in vi if cuts[i]["dur"] >= 3.0]
    vb = sorted((b for b in blinks if cut_of(b["trough_s"]) is not None and valid[cut_of(b["trough_s"])]),
                key=lambda b: b["trough_s"])
    ivs = [b["trough_s"] - a["trough_s"] for a, b in zip(vb, vb[1:])]
    bd = [b["dur_ms"] for b in vb]
    vdur = sum(cuts[i]["dur"] for i in vi) or dur or 1.0
    nb = max(1, len(vb))

    def share(k):
        return _r(100.0 * sum(1 for b in vb if k in b.get("tags", [])) / nb, 1) if vb else None

    starts = [c["start"] for c in cuts[1:]]
    w1 = sum(1 for b in vb if any(0 <= b["trough_s"] - s <= 1.0 for s in starts))
    win = {}
    for b in vb:
        k = int(b["trough_s"] // 10)
        win[k] = win.get(k, 0) + 1
    counts = [win.get(k, 0) for k in range(max(1, int(dur // 10)))]
    rests = [e - s for s, e in silences]
    res = {
        "n_cuts": len(cuts), "cut_mean_s": _r(_mean(durs)), "cut_median_s": _r(_pct(durs, 50)),
        "cut_p10_s": _r(_pct(durs, 10)), "cut_p90_s": _r(_pct(durs, 90)),
        "cut_min_s": _r(min(durs) if durs else None), "cut_max_s": _r(max(durs) if durs else None),
        "n_cuts_valid_face": len(vi), "n_cuts_na": len(cuts) - len(vi),
        "zero_blink_cut_ratio": _r(len(zero) / len(vi)) if vi else None,
        "zero_blink_cut_ratio_under3s": _r(sum(1 for i in u3 if i in zero) / len(u3)) if u3 else None,
        "zero_blink_cut_ratio_3s_plus": _r(sum(1 for i in o3 if i in zero) / len(o3)) if o3 else None,
        "n_blinks": len(vb), "blinks_per_min": _r(len(vb) / vdur * 60.0, 2),
        "interval_mean_s": _r(_mean(ivs)), "interval_median_s": _r(_pct(ivs, 50)),
        "interval_p10_s": _r(_pct(ivs, 10)), "interval_p90_s": _r(_pct(ivs, 90)),
        "dur_mean_ms": _r(_mean(bd), 1), "dur_median_ms": _r(_pct(bd, 50), 1),
        "dur_p10_ms": _r(_pct(bd, 10), 1), "dur_p90_ms": _r(_pct(bd, 90), 1),
        "n_long_closures": len(long_closures),
        "share_speech": share("speech"), "share_rest": share("rest"),
        "share_pre_cut": share("pre_cut"), "share_post_cut": share("post_cut"),
        "blink_within_1s_after_cut": _r(100.0 * w1 / nb, 1) if vb else None,
        "blinks_per_10s_p50": _r(_pct(counts, 50), 2), "blinks_per_10s_p90": _r(_pct(counts, 90), 2),
        "speech_ratio": audio.get("speech_ratio"), "n_rests_per_min": audio.get("n_rests_per_min"),
        "rest_mean_s": _r(_mean(rests)), "rest_median_s": _r(_pct(rests, 50)),
        "longest_rest_s": _r(max(rests) if rests else None),
    }
    res.update(extra)
    res["per_cut_blinks"] = [len(p) for p in per]
    return res


# ───────────────────────── ffmpeg / 입력 ─────────────────────────
def probe(path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,codec_name,width,height,avg_frame_rate:format=duration",
                        "-of", "json", str(path)], capture_output=True, text=True, encoding="utf-8")
    j = json.loads(r.stdout or "{}")
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    a = any(s.get("codec_type") == "audio" for s in j.get("streams", []))
    n, d = (v.get("avg_frame_rate") or "0/1").split("/")
    fps = float(n) / float(d) if float(d) else 0.0
    return {"duration": round(float(j.get("format", {}).get("duration", 0)), 3), "fps": round(fps, 4),
            "w": v.get("width"), "h": v.get("height"), "codec": v.get("codec_name"), "has_audio": a}


def download(url: str, dst: Path, log) -> dict:
    import yt_dlp  # lazy
    free = min(shutil.disk_usage(Path(sys.executable).anchor or "C:\\").free, shutil.disk_usage(str(dst.parent)).free) / 1e9
    h = 1080 if free >= 5 else 720
    fmt = f"bv*[height<={h}]+ba/b[height<={h}]/b"
    last = ""
    for k, pc in enumerate([None, ["tv"], ["android_vr"]]):
        opts = {"format": fmt, "merge_output_format": "mp4", "noplaylist": True, "quiet": True, "no_warnings": True,
                "outtmpl": str(dst.with_suffix("")) + ".%(ext)s", "overwrites": True}
        if pc:
            opts["extractor_args"] = {"youtube": {"player_client": pc}}
        try:
            with yt_dlp.YoutubeDL(opts) as y:
                info = y.extract_info(url, download=True)
            if not dst.exists():
                cand = sorted(dst.parent.glob(dst.stem + ".*"))
                if cand:
                    cand[0].replace(dst)
            return {"title": info.get("title"), "channel": info.get("channel") or info.get("uploader"),
                    "upload_date": info.get("upload_date"), "id": info.get("id"), "max_height": h, "free_gb": round(free, 1)}
        except Exception as e:  # noqa
            last = str(e)
            log(f"download attempt {k} failed: {last[-200:]}")
    raise RuntimeError("다운로드 차단: " + last[-300:])


def audio_analysis(src, duration) -> dict:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-vn", "-af", "silencedetect=noise=-32dB:d=0.18",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    sil, cur = [], None
    for line in r.stderr.splitlines():
        m = re.search(r"silence_start: (-?[\d.]+)", line)
        if m:
            cur = max(0.0, float(m.group(1)))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and cur is not None:
            sil.append((round(cur, 3), round(float(m.group(1)), 3)))
            cur = None
    if cur is not None:
        sil.append((round(cur, 3), round(duration, 3)))
    segs, c = [], 0.0
    for s, e in sorted(sil):
        if s - c >= 0.15:
            segs.append((c, s))
        c = max(c, e)
    if duration - c >= 0.15:
        segs.append((c, duration))
    rests = [e - s for s, e in sil]
    sp = sum(e - s for s, e in segs)
    return {"silences": sil, "speech_segments": [(round(a, 3), round(b, 3)) for a, b in segs],
            "speech_ratio": round(sp / duration, 3) if duration else None,
            "n_rests": len(sil), "n_rests_per_min": round(len(sil) / duration * 60, 2) if duration else None,
            "rest_mean_s": _r(_mean(rests)), "rest_median_s": _r(_pct(rests, 50)),
            "longest_rest_s": _r(max(rests) if rests else None)}


def detect_cuts(src, duration):
    try:
        from scenedetect import ContentDetector, detect  # lazy
    except ImportError:
        ContentDetector = None
    if ContentDetector is not None:
        sc = detect(str(src), ContentDetector(threshold=27.0, min_scene_len=8))
        bounds = [a.get_seconds() for a, _ in sc[1:]]
        return cuts_from_boundaries(bounds, duration, 0.05), "scenedetect_content_27"
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-vf", "select='gt(scene,0.30)',metadata=print:file=-",
                        "-an", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    bounds = [float(x) for x in re.findall(r"pts_time:([\d.]+)", r.stdout)]
    return cuts_from_boundaries(bounds, duration), "ffmpeg_scene"


def cmd_cuts(inp, name, log=print):
    t0 = time.time()
    d = out_dir(name)
    (d / "logs").mkdir(parents=True, exist_ok=True)
    is_url = re.match(r"https?://", inp) is not None
    dl = {}
    if is_url:
        src = d / "source.mp4"
        if not src.exists():
            dl = download(inp, src, log)
    else:
        src = Path(inp)
        if not src.exists():
            raise FileNotFoundError(inp)
    meta = probe(src)
    cuts, det = detect_cuts(src, meta["duration"])
    for i, c in enumerate(cuts):
        c.update({"i": i, "start": round(c["start"], 3), "end": round(c["end"], 3), "dur": round(c["dur"], 3)})
    au = audio_analysis(src, meta["duration"]) if meta["has_audio"] else {}
    doc = {"schema": SCHEMA, "stage": "cuts", "input": inp, "name": name, "source": rel(src), "is_url": is_url,
           "download": dl, "meta": meta, "detector": det, "cuts": cuts, "audio": au,
           "summary": "전환 없음(컷 1개)" if len(cuts) == 1 else f"{len(cuts)} cuts",
           "elapsed_s": round(time.time() - t0, 1)}
    (d / "cuts.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"cuts.json: {len(cuts)} cuts, detector={det}")
    return doc


# ───────────────────────── blink (mediapipe) ─────────────────────────
def cmd_blink(cuts_json, sample_fps=20.0, out=None, max_seconds=None, log=print):
    import cv2  # lazy
    import mediapipe as mp  # lazy
    from mediapipe.tasks import python as mpp
    from mediapipe.tasks.python import vision
    if not FACE_MODEL.exists():
        raise FileNotFoundError("face_landmarker.task 없음: " + rel(FACE_MODEL))
    cj = json.loads(Path(cuts_json).read_text(encoding="utf-8"))
    src = Path(cj["source"]) if Path(cj["source"]).is_absolute() else ROOT / cj["source"]
    out = Path(out) if out else Path(cuts_json).with_name("ear.jsonl")
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS) or cj["meta"]["fps"]
    step = max(1, round(fps / sample_fps)) if fps > sample_fps else 1
    opts = vision.FaceLandmarkerOptions(base_options=mpp.BaseOptions(model_asset_path=str(FACE_MODEL)),
                                        running_mode=vision.RunningMode.VIDEO, num_faces=1)
    lm = vision.FaceLandmarker.create_from_options(opts)
    t0, n, ears, nface, nsamp, lastts = time.time(), 0, [], 0, 0, -1
    fh = out.open("w", encoding="utf-8")
    while cap.grab():
        if n % step == 0:
            t = n / fps
            if max_seconds and t > max_seconds:
                break
            ok, fr = cap.retrieve()
            if not ok:
                break
            H, W = fr.shape[:2]
            sm = fr if W <= 1280 else cv2.resize(fr, (1280, round(H * 1280 / W)))
            rgb = cv2.cvtColor(sm, cv2.COLOR_BGR2RGB)
            ts = max(lastts + 1, int(round(t * 1000)))
            lastts = ts
            res = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)
            row = {"n": n, "t": round(t, 4), "ear": None, "ear_r": None, "ear_l": None, "mouth": None, "face_box": None}
            nsamp += 1
            if res.face_landmarks:
                pts = [[p.x * W, p.y * H] for p in res.face_landmarks[0]]
                er, el = eye_ratio(pts, R_EYE), eye_ratio(pts, L_EYE)
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                fh_px = max(ys) - min(ys)
                ep = [pts[i] for i in R_EYE + L_EYE]
                row.update({"ear": round((er + el) / 2, 4), "ear_r": round(er, 4), "ear_l": round(el, 4),
                            "mouth": round(abs(pts[13][1] - pts[14][1]) / fh_px, 4) if fh_px else None,
                            "face_box": [round(min(xs)), round(min(ys)), round(max(xs) - min(xs)), round(fh_px)],
                            "face_h": round(fh_px),
                            "eye_box": [round(min(p[0] for p in ep)), round(min(p[1] for p in ep)),
                                        round(max(p[0] for p in ep)), round(max(p[1] for p in ep))]})
                ears.append(row["ear"])
                nface += 1
            fh.write(json.dumps(row) + "\n")
            if nsamp % 500 == 0:
                fh.flush()
                log(f"sampled {nsamp} t={t:.0f}s elapsed={time.time()-t0:.0f}s")
        n += 1
    cap.release()
    p50, p80 = (_pct(ears, 50) or 0.0), (_pct(ears, 80) or 0.0)
    meta = {"thr": round(thr_from(p50, p80), 4), "p50": round(p50, 4), "p80": round(p80, 4), "sample_fps": round(fps / step, 2),
            "model": "mediapipe_face_landmarker_478", "face_coverage": round(nface / nsamp, 4) if nsamp else 0,
            "n_samples": nsamp, "covered_s": round(n / fps, 2), "elapsed_s": round(time.time() - t0, 1)}
    fh.write(json.dumps({"meta": meta}) + "\n")
    fh.close()
    log(f"ear.jsonl done {meta}")
    return meta


def pick_mp_python(cli_py=None):
    for c in (cli_py, os.environ.get("MP_PY")):
        if c and Path(c).exists():
            return str(c)
    if MP_VENV_PY.exists() and subprocess.run([str(MP_VENV_PY), "-c", "import mediapipe"], capture_output=True).returncode == 0:
        return str(MP_VENV_PY)
    if subprocess.run([sys.executable, "-c", "import mediapipe"], capture_output=True).returncode == 0:
        return sys.executable
    v = ROOT / "work" / "ref_blink_260" / "venv"
    py = v / "Scripts" / "python.exe"
    if not py.exists():
        subprocess.run([sys.executable, "-m", "venv", str(v)], check=True)
    if subprocess.run([str(py), "-m", "pip", "install", "mediapipe", "opencv-python", "numpy"], timeout=600).returncode:
        raise RuntimeError("mediapipe 설치 실패")
    return str(py)


# ───────────────────────── 통계 조립 · 시트 ─────────────────────────
def load_ear(path):
    rows, meta = [], {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        j = json.loads(line)
        if "meta" in j:
            meta = j["meta"]
        else:
            rows.append(j)
    return rows, meta


def build_stats(cj, rows, em):
    au = cj.get("audio", {})
    covered = em.get("covered_s") or cj["meta"]["duration"]
    cuts = [c for c in cj["cuts"] if c["start"] < covered]
    thr = em["thr"]
    sil = [tuple(x) for x in au.get("silences", [])]
    allb, alll, face_cov = [], [], []
    for c in cuts:
        seg = [r for r in rows if c["start"] <= r["t"] < c["end"]]
        face_cov.append(sum(1 for r in seg if r["ear"] is not None) / len(seg) if seg else 0.0)
        res = detect_blinks([r["ear"] for r in seg], [r["t"] for r in seg], thr)
        allb += res["blinks"]
        alll += res["long_closures"]
    allb, dropped = cut_guard(allb, cuts)
    for b in allb:
        tg = classify(b["trough_s"], cuts, sil)
        b["tags"], b["label"] = tg, label_of(tg)
    fh = [r["face_h"] for r in rows if r.get("face_h")]
    cutd = [c["dur"] for c in cuts]
    hist = []
    if cutd:
        mx = max(cutd)
        w = mx / 10.0 or 1.0
        hist = [{"from": round(i * w, 2), "to": round((i + 1) * w, 2),
                 "n": sum(1 for x in cutd if i * w <= x < (i + 1) * w or (i == 9 and x >= mx))} for i in range(10)]
    edges = [-0.9, -0.6, -0.3, 0.0, 0.3, 0.6, 0.9]

    def offhist(bounds):
        h = {f"{edges[i]:+.1f}~{edges[i+1]:+.1f}": 0 for i in range(len(edges) - 1)}
        outside = 0
        for b in allb:
            if not bounds:
                break
            o = min((b["trough_s"] - x for x in bounds), key=abs)
            for i in range(len(edges) - 1):
                if edges[i] <= o < edges[i + 1]:
                    h[f"{edges[i]:+.1f}~{edges[i+1]:+.1f}"] += 1
                    break
            else:
                outside += 1
        h["out_of_range"] = outside
        return h

    extra = {"cut_hist": hist, "rest_start_offset_hist": offhist([s for s, e in sil]),
             "rest_end_offset_hist": offhist([e for s, e in sil]),
             "face_coverage": em.get("face_coverage"), "face_h_median_px": _pct(fh, 50),
             "thr": thr, "p50": em.get("p50"), "p80": em.get("p80"), "sample_fps": em.get("sample_fps"),
             "dropped_at_cut": dropped, "detector": cj.get("detector"),
             "elapsed_s": round(cj.get("elapsed_s", 0) + em.get("elapsed_s", 0), 1),
             "covered_s": covered, "partial": covered < cj["meta"]["duration"] - 2,
             "na_cut_ids": [c["i"] for c, f in zip(cuts, face_cov) if f < 0.5]}
    stats = summarize(cuts, allb, alll, face_cov, sil, au, cj["meta"], extra)
    stats["_blinks"], stats["_long"], stats["_face_cov"], stats["_cuts"] = allb, alll, face_cov, cuts
    return stats


def _font(sz):
    from PIL import ImageFont
    for f in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/malgun.ttf"):
        if Path(f).exists():
            return ImageFont.truetype(f, sz)
    return ImageFont.load_default()


def _row_at(rows, t):
    if not rows:
        return None
    lo, hi = 0, len(rows) - 1
    while lo < hi:
        m = (lo + hi) // 2
        if rows[m]["t"] < t:
            lo = m + 1
        else:
            hi = m
    r = min((rows[k] for k in (lo - 1, lo) if 0 <= k < len(rows)), key=lambda x: abs(x["t"] - t))
    return r if abs(r["t"] - t) < 0.2 else None


def _crop_cell(fr, box, W=320, H=222):
    import cv2
    from PIL import Image
    x0, y0, x1, y1 = box
    w = x1 - x0
    h = max(y1 - y0, 0.35 * w)
    cy = (y0 + y1) / 2
    X0, X1 = int(max(0, x0 - 0.4 * w)), int(min(fr.shape[1], x1 + 0.4 * w))
    Y0, Y1 = int(max(0, cy - 1.2 * h)), int(min(fr.shape[0], cy + 1.2 * h))
    c = fr[Y0:Y1, X0:X1]
    if c.size == 0:
        return Image.new("RGB", (W, H), (128, 128, 128))
    c = cv2.resize(c, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    s = min(W / c.shape[1], H / c.shape[0])
    c = cv2.resize(c, (max(1, int(c.shape[1] * s)), max(1, int(c.shape[0] * s))), interpolation=cv2.INTER_AREA)
    im = Image.new("RGB", (W, H), (20, 20, 20))
    im.paste(Image.fromarray(cv2.cvtColor(c, cv2.COLOR_BGR2RGB)), ((W - c.shape[1]) // 2, (H - c.shape[0]) // 2))
    return im


def blink_sheet(src, stats, rows, fps, path):
    import cv2
    from PIL import Image, ImageDraw
    cuts = stats["_cuts"]
    ok = [b for b in stats["_blinks"] if (_row_at(rows, b["trough_s"]) or {}).get("eye_box")]
    sheet = Image.new("RGB", (8 * 320, 2 * 250), (128, 128, 128))
    d = ImageDraw.Draw(sheet)
    f = _font(14)
    picks = []
    if ok:
        starts = [c["start"] for c in cuts[1:]]
        a = min(ok, key=lambda b: min((abs(b["trough_s"] - s) for s in starts), default=1e9))
        near = min(starts, key=lambda s: abs(a["trough_s"] - s)) if starts else 0.0
        ci = next((c["i"] for c in cuts if abs(c["start"] - near) < 1e-6), 0)
        side = "before" if a["trough_s"] < near else "after"
        picks.append((a, f"blink A: nearest cut (#{ci}, {abs(a['trough_s']-near):.2f}s {side})"))
        med = stats["dur_median_ms"] or 0
        b = min(ok, key=lambda x: abs(x["dur_ms"] - med))
        picks.append((b, f"blink B: median {b['dur_ms']:.0f}ms"))
    cap = cv2.VideoCapture(str(src))
    for r, (b, title) in enumerate(picks):
        y0 = r * 250
        d.text((6, y0 + 4), title + f"  (trough t={b['trough_s']:.2f}s)", fill=(255, 255, 255), font=f)
        row = _row_at(rows, b["trough_s"])
        for k in range(8):
            tt = b["trough_s"] + (-0.35 + 0.7 * k / 7)
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, round(tt * fps)))
            okk, fr = cap.read()
            cell = _crop_cell(fr, row["eye_box"]) if okk else Image.new("RGB", (320, 222), (128, 128, 128))
            sheet.paste(cell, (k * 320, y0 + 26))
            rr = _row_at(rows, tt)
            e = f"{rr['ear']:.3f}" if rr and rr.get("ear") is not None else "n/a"
            d.text((k * 320 + 4, y0 + 26 + 204), f"t={tt:.2f}s  {int(round((tt-b['trough_s'])*1000)):+d}ms  ear {e}",
                   fill=(255, 255, 0), font=f)
    cap.release()
    sheet.save(path)
    return [{"title": t, "trough_s": b["trough_s"], "dur_ms": b["dur_ms"], "depth": b["depth"]} for b, t in picks]


def cut_sheet(src, cuts, path):
    import cv2
    from PIL import Image, ImageDraw
    sel = cuts if len(cuts) <= 12 else [cuts[round(i * (len(cuts) - 1) / 11)] for i in range(12)]
    cap = cv2.VideoCapture(str(src))
    cells = []
    for c in sel:
        cap.set(cv2.CAP_PROP_POS_MSEC, (c["start"] + c["end"]) / 2 * 1000)
        ok, fr = cap.read()
        if not ok:
            continue
        fr = cv2.resize(fr, (360, int(fr.shape[0] * 360 / fr.shape[1])))
        im = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
        ImageDraw.Draw(im).text((4, 4), f"#{c['i']} {c['dur']:.2f}s", fill=(255, 255, 0), font=_font(16))
        cells.append(im)
    cap.release()
    if cells:
        h = cells[0].height
        sh = Image.new("RGB", (3 * 360, 4 * h), (128, 128, 128))
        for k, im in enumerate(cells):
            sh.paste(im, ((k % 3) * 360, (k // 3) * h))
        sh.save(path)


def timeline(rows, stats, dur, path):
    from PIL import Image, ImageDraw
    W, H, L, B, T = 1800, 420, 60, 40, 14
    im = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)
    f = _font(13)
    pw, ph = W - L - 10, H - B - T
    ymax = max([r["ear"] for r in rows if r["ear"] is not None] + [0.4])

    def X(t):
        return L + t / dur * pw

    def Y(v):
        return T + ph - v / ymax * ph

    for c in stats["_cuts"][1:]:
        d.line([(X(c["start"]), T), (X(c["start"]), T + ph)], fill=(205, 205, 205))
    bins = [[None, None] for _ in range(pw)]
    for r in rows:
        if r["ear"] is None:
            continue
        b = bins[min(pw - 1, int(r["t"] / dur * pw))]
        b[0] = r["ear"] if b[0] is None else min(b[0], r["ear"])
        b[1] = r["ear"] if b[1] is None else max(b[1], r["ear"])
    for k, (lo, hi) in enumerate(bins):
        if lo is not None:
            d.line([(L + k, Y(hi)), (L + k, Y(lo))], fill=(40, 90, 180))
    d.line([(L, Y(stats["thr"])), (L + pw, Y(stats["thr"]))], fill=(0, 150, 0))
    for b in stats["_blinks"]:
        x, y = X(b["trough_s"]), Y(stats["thr"] * (1 - b["depth"]))
        d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(220, 0, 0))
    for s in range(0, int(dur) + 1, 60):
        d.line([(X(s), T + ph), (X(s), T + ph + 5)], fill=(0, 0, 0))
        d.text((X(s) - 8, T + ph + 8), f"{s}s", fill=(0, 0, 0), font=f)
    d.text((4, T), "EAR", fill=(0, 0, 0), font=f)
    d.line([(L, T), (L, T + ph), (L + pw, T + ph)], fill=(0, 0, 0))
    im.save(path)


def cut_table_md(stats):
    cuts, bl, fc = stats["_cuts"], stats["_blinks"], stats["_face_cov"]
    L = ["| # | 시작 | 끝 | 길이(초) | 얼굴% | 깜빡임 n | 깜빡임 시각(컷 기준 상대 초) | 지속(ms) | 대표 맥락 |",
         "|---|---|---|---|---|---|---|---|---|"]
    for c, f in zip(cuts, fc):
        mine = [b for b in bl if c["start"] <= b["trough_s"] < c["end"]]
        head = f"| {c['i']} | {c['start']:.2f} | {c['end']:.2f} | {c['dur']:.2f} | {f*100:.0f} |"
        if f < 0.5:
            L.append(head + " n/a | - | - | - |")
        else:
            rel_t = ", ".join("%.2f" % (b["trough_s"] - c["start"]) for b in mine) or "-"
            dur_s = ", ".join("%.0f" % b["dur_ms"] for b in mine) or "-"
            ctx = ", ".join(b["label"] for b in mine) or "-"
            L.append(head + f" {len(mine)} | {rel_t} | {dur_s} | {ctx} |")
    return "\n".join(L)


def cmd_run(a):
    t0 = time.time()
    name = a.name or default_name(a.input)
    d = out_dir(name)
    cj_path = d / "cuts.json"
    try:
        cj = json.loads(cj_path.read_text(encoding="utf-8")) if cj_path.exists() else cmd_cuts(a.input, name)
    except RuntimeError as e:
        print(str(e))
        return 2
    src = Path(cj["source"]) if Path(cj["source"]).is_absolute() else ROOT / cj["source"]
    ear = d / "ear.jsonl"
    done = False
    if ear.exists():
        tail = ear.read_text(encoding="utf-8").strip().splitlines()[-1:]
        done = bool(tail) and tail[0].startswith('{"meta"')
    if not done:
        py = pick_mp_python(a.py_mp)
        (d / "logs").mkdir(parents=True, exist_ok=True)
        cmd = [py, "-m", "studio.tools.video_cut_blink_analyzer", "blink", str(cj_path),
               "--sample-fps", str(a.sample_fps), "--out", str(ear)]
        if a.max_seconds:
            cmd += ["--max-seconds", str(a.max_seconds)]
        with (d / "logs" / "blink.log").open("w", encoding="utf-8") as lf:
            r = subprocess.run(cmd, cwd=str(ROOT), stdout=lf, stderr=subprocess.STDOUT,
                               env={**os.environ, "PYTHONUTF8": "1"})
        if r.returncode:
            print("blink 실패 exit", r.returncode, (d / "logs" / "blink.log").read_text(encoding="utf-8", errors="replace")[-300:])
            return 1
    rows, em = load_ear(ear)
    st = build_stats(cj, rows, em)
    rd = render_dir(name)
    rd.mkdir(parents=True, exist_ok=True)
    tg = tag_of(name)
    picks = blink_sheet(src, st, rows, cj["meta"]["fps"], rd / "ref_blink_sheet.png")
    cut_sheet(src, st["_cuts"], rd / "ref_cut_sheet.png")
    timeline(rows, st, cj["meta"]["duration"], rd / "ref_blink_timeline.png")
    (rd / "cut_table.md").write_text(cut_table_md(st), encoding="utf-8")
    pub = {k: v for k, v in st.items() if not k.startswith("_")}
    pub.update({"schema": SCHEMA, "stage": "stats", "name": name, "source": cj["source"], "meta": cj["meta"],
                "download": cj.get("download"), "sheet_picks": picks, "long_closures": st["_long"],
                "elapsed_s": round(st["elapsed_s"] + time.time() - t0, 1)})
    for p in (d / f"ref_blink_{tg}.json", rd / f"ref_blink_{tg}_metrics.json"):
        p.write_text(json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")
    print("stats ->", rel(rd), "n_cuts", pub["n_cuts"], "n_blinks", pub["n_blinks"])
    if a.cleanup and cj.get("is_url") and src.exists():
        src.unlink()
        print("removed", rel(src))
    return 0


def selftest():
    fps = 20.0
    ear = [0.30] * 100
    for s in (10, 40):
        for k in range(4):
            ear[s + k] = 0.06
    ear[25] = 0.05
    for k in range(60, 84):
        ear[k] = 0.05
    r = detect_blinks(ear, [i / fps for i in range(100)], 0.1)
    assert len(r["blinks"]) == 2 and len(r["long_closures"]) == 1, r
    assert abs(r["blinks"][0]["dur_ms"] - 200) <= 1
    assert thr_from(0.2, 0.10) == 0.055 and thr_from(0.5, 0.40) == 0.14 and thr_from(0.1, 0.02) == 0.05
    assert len(cuts_from_boundaries([5.0, 12.5], 20.0)) == 3
    assert shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe 없음"
    print("selftest OK")
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="video_cut_blink_analyzer", description="영상 컷·눈 깜빡임·쉼 분석 (video_cut_blink_v1)")
    sp = p.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run", help="cuts -> blink -> stats/sheets")
    r.add_argument("input")
    r.add_argument("--name")
    r.add_argument("--sample-fps", type=float, default=20.0)
    r.add_argument("--cleanup", action="store_true")
    r.add_argument("--max-seconds", type=float)
    r.add_argument("--py-mp")
    c = sp.add_parser("cuts", help="download + cut detect + audio rests")
    c.add_argument("input")
    c.add_argument("--name")
    b = sp.add_parser("blink", help="mediapipe EAR series (ear.jsonl)")
    b.add_argument("cuts_json")
    b.add_argument("--sample-fps", type=float, default=20.0)
    b.add_argument("--out")
    b.add_argument("--max-seconds", type=float)
    sp.add_parser("selftest", help="synthetic self check")
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    if a.cmd == "selftest":
        return selftest()
    if a.cmd == "blink":
        cmd_blink(a.cuts_json, a.sample_fps, a.out, a.max_seconds)
        return 0
    if a.cmd == "cuts":
        try:
            cmd_cuts(a.input, a.name or default_name(a.input))
        except RuntimeError as e:
            print(str(e))
            return 2
        return 0
    return cmd_run(a)


if __name__ == "__main__":
    sys.exit(main())
