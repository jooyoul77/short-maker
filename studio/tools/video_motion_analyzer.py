#!/usr/bin/env python
"""video_motion_analyzer — 참고 영상(유튜브 URL·로컬 mp4) 컷·눈·입·고개·어깨/손·옷 움직임 실측 도구.

용도: 참고 앵커 영상 한 편을 숫자(통계)로 뜯어 우리 앵커 쇼츠 규칙의 근거로 쓴다.
명령:
  python -m studio.tools.video_motion_analyzer run <URL|mp4> --name ref260 [--sample-fps 20] [--pose-fps 10] [--cleanup]
  python -m studio.tools.video_motion_analyzer cuts <URL|mp4> --name ref260
  python -m studio.tools.video_motion_analyzer track <cuts.json> --out tracks.jsonl      (mediapipe 인터프리터)
  python -m studio.tools.video_motion_analyzer report <cuts.json> --tracks tracks.jsonl --name ref260
  python -m studio.tools.video_motion_analyzer selftest
스키마: video_motion_v1 (cuts.json / tracks.jsonl / ref_motion_<tag>.json).
의존성: ffmpeg·ffprobe(PATH), PySceneDetect(없으면 ffmpeg 폴백), yt-dlp(URL 만), mediapipe·opencv·numpy(track/report).
        mediapipe·scenedetect·yt_dlp·cv2 는 모두 함수 안에서 lazy import — 모듈 import 만으로는 아무것도 필요 없다.
라이선스: studio/tools/LICENSES.md (전부 상업 사용 가능한 부품만).
원본 재배포 금지 — 영상·프레임은 분석에만 쓰고 통계 수치만 남긴다(`--cleanup` 으로 mp4 삭제).
종료코드: 성공 0 / 분석 실패 1 / 다운로드 차단 2.
"""
from __future__ import annotations

import argparse
import bisect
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
SCHEMA = "video_motion_v1"
MODEL_DIR = ROOT / "work" / "anchor_gaze_gesture" / "models"
FACE_MODEL = MODEL_DIR / "face_landmarker.task"
POSE_FULL = MODEL_DIR / "pose_landmarker_full.task"
POSE_LITE = MODEL_DIR / "pose_landmarker_lite.task"
_POSE_BASE = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_%s/float16/latest/pose_landmarker_%s.task"
MP_VENV_PY = ROOT / "work" / "anchor_gaze_gesture" / "venv" / "Scripts" / "python.exe"
R_EYE = [33, 160, 158, 133, 153, 144]   # 화면 왼쪽 눈
L_EYE = [362, 385, 387, 263, 373, 380]
LAND_KEYS = ("sh_l", "sh_r", "el_l", "el_r", "wrist_l", "wrist_r", "hip_l", "hip_r")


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
    return ROOT / "rendered" / f"ref_motion_{tag_of(name)}"


def default_name(inp: str) -> str:
    m = re.search(r"(?:youtu\.be/|v=)([\w-]{6,})", inp)
    if re.match(r"https?://", inp) and m:
        return m.group(1)
    return Path(inp).stem


def _abs(p) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


# ───────────────────────── 순수 함수 ─────────────────────────
def eye_ratio(pts, idx) -> float:
    p = [pts[i] for i in idx]
    w = abs(p[0][0] - p[3][0])
    if w <= 1e-9:
        return 0.0
    gap = (abs(p[1][1] - p[5][1]) + abs(p[2][1] - p[4][1])) / 2.0
    return gap / w


def thr_from(p50: float, p80: float) -> float:
    return float(min(0.14, max(0.05, 0.55 * p80)))


def euler_from_matrix(m16):
    """4×4(행 우선 16개) → (yaw, pitch, roll) 도. 균일 스케일은 열 노름으로 제거."""
    m = [list(m16[i * 4:i * 4 + 3]) for i in range(3)]
    s = math.sqrt(m[0][0] ** 2 + m[1][0] ** 2 + m[2][0] ** 2) or 1.0
    r = [[v / s for v in row] for row in m]
    pitch = math.asin(max(-1.0, min(1.0, -r[2][0])))
    yaw = math.atan2(r[1][0], r[0][0])
    roll = math.atan2(r[2][1], r[2][2])
    return tuple(math.degrees(x) for x in (yaw, pitch, roll))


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


def _dt(t):
    dts = sorted(t[i + 1] - t[i] for i in range(len(t) - 1)) if len(t) > 1 else [0.05]
    return dts[len(dts) // 2]


def detect_blinks(ear, t, thr, max_dur_s=0.9):
    n = len(ear)
    below = [e is not None and e < thr for e in ear]
    for i in range(1, n - 1):  # 1프레임 구멍 메우기
        if not below[i] and ear[i] is not None and below[i - 1] and below[i + 1]:
            below[i] = True
    dt = _dt(t)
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


def detect_blinks_blend(blink, t, thr=0.55, max_dur_s=0.9):
    n = len(blink)
    on = [b is not None and b > thr for b in blink]
    for i in range(1, n - 1):
        if not on[i] and blink[i] is not None and on[i - 1] and on[i + 1]:
            on[i] = True
    dt = _dt(t)
    blinks, longs = [], []
    for a, b in _runs(on):
        if b - a + 1 < 2:
            continue
        mx, km = max((blink[k], k) for k in range(a, b + 1) if blink[k] is not None)
        dur = (t[b] - t[a]) + dt
        item = {"start_s": round(t[a], 3), "trough_s": round(t[km], 3), "end_s": round(t[b] + dt, 3),
                "dur_ms": round(dur * 1000, 1), "depth": round(float(mx), 3)}
        (blinks if dur <= max_dur_s else longs).append(item)
    return {"blinks": blinks, "long_closures": longs}


def combine_blinks(ear_ev, blend_ev, tol_s=0.12):
    """EAR·blendshape 검출을 tol_s 로 묶는다. 합집합 + src(ear|blend|both). 반환 (events, info)."""
    items = sorted([(e["trough_s"], "ear", e) for e in ear_ev] + [(e["trough_s"], "blend", e) for e in blend_ev],
                   key=lambda x: x[0])
    clusters = []
    for it in items:
        if clusters and it[0] - clusters[-1][-1][0] <= tol_s:
            clusters[-1].append(it)
        else:
            clusters.append([it])
    out, n_both = [], 0
    for c in clusters:
        srcs = {s for _, s, _ in c}
        src = "both" if len(srcs) == 2 else next(iter(srcs))
        n_both += src == "both"
        grp = [e for _, s, e in c if s == "ear"] or [e for _, s, e in c]
        deep = max(grp, key=lambda e: e["depth"])
        st, en = min(e["start_s"] for e in grp), max(e["end_s"] for e in grp)
        ev = dict(deep)
        ev.update({"start_s": st, "end_s": en, "dur_ms": round((en - st) * 1000, 1), "src": src})
        out.append(ev)
    info = {"n_ear": len(ear_ev), "n_blend": len(blend_ev), "n_both": n_both, "n_union": len(out),
            "agree_ratio": round(n_both / len(out), 3) if out else None}
    return out, info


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


def _nods(pitch, t, min_deg=3.0, win=1.2):
    n, out, i = len(t), [], 0
    while i < n:
        if pitch[i] is None:
            i += 1
            continue
        base, best, k, j = pitch[i], 0.0, None, i + 1
        while j < n and t[j] - t[i] <= win:
            if pitch[j] is not None and abs(pitch[j] - base) > best:
                best, k = abs(pitch[j] - base), j
            j += 1
        hit = None
        if k is not None and best >= min_deg:
            for m in range(k + 1, j):
                if pitch[m] is not None and abs(pitch[m] - base) <= best / 2:
                    hit = m
                    break
        if hit is not None:
            out.append(round(t[k], 3))
            i = hit + 1
        else:
            i += 1
    return out


def motion_events(yaw, pitch, roll, jaw, arm_up, t):
    """고개 nod·turn, 입 사이클·벌림, 고개 속도(°/s)."""
    dt = _dt(t)
    turns = []
    on = [y is not None and abs(y) >= 5.0 for y in yaw]
    for a, b in _runs(on):
        if (t[b] - t[a]) + dt >= 0.3:
            turns.append((round(t[a], 3), round(t[b] + dt, 3)))
    cycles = sum(1 for i in range(1, len(jaw)) if jaw[i] is not None and jaw[i - 1] is not None
                 and jaw[i - 1] < 0.15 <= jaw[i])
    opens = sum(1 for a, b in _runs([j is not None and j >= 0.25 for j in jaw]) if b - a + 1 >= 2)
    speeds = []
    for i in range(1, len(t)):
        if None in (yaw[i], yaw[i - 1], pitch[i], pitch[i - 1], roll[i], roll[i - 1]):
            continue
        d = t[i] - t[i - 1]
        if d <= 0 or d > 0.35:
            continue
        v = (abs(yaw[i] - yaw[i - 1]) + abs(pitch[i] - pitch[i - 1]) + abs(roll[i] - roll[i - 1])) / d
        speeds.append((round((t[i] + t[i - 1]) / 2, 3), v))
    au = [a for a in arm_up if a is not None]
    return {"nods": _nods(pitch, t), "turns": turns, "mouth_cycles": cycles, "mouth_opens": opens,
            "head_speed": speeds, "arm_up_ratio": (sum(1 for a in au if a) / len(au)) if au else None}


def summarize(cuts, blinks, long_closures, face_cov, silences, audio, meta, extra=None):
    """cuts:[{start,end,dur}], blinks:[{trough_s,dur_ms,tags}], face_cov: 컷별 얼굴 비율(0~1)."""
    extra = extra or {}
    dur = meta.get("duration") or (cuts[-1]["end"] if cuts else 0)
    valid = [(face_cov[i] if i < len(face_cov) else 1.0) >= 0.5 for i in range(len(cuts))]
    starts = [c["start"] for c in cuts]

    def cut_of(tt):
        return max(0, bisect.bisect_right(starts, tt) - 1) if cuts else None

    per = [[] for _ in cuts]
    for b in blinks:
        per[cut_of(b["trough_s"])].append(b)
    durs = [c["dur"] for c in cuts]
    vi = [i for i in range(len(cuts)) if valid[i]]
    zero = {i for i in vi if not per[i]}
    u3 = [i for i in vi if cuts[i]["dur"] < 3.0]
    o3 = [i for i in vi if cuts[i]["dur"] >= 3.0]
    vb = sorted((b for b in blinks if valid[cut_of(b["trough_s"])]), key=lambda b: b["trough_s"])
    ivs = [b["trough_s"] - a["trough_s"] for a, b in zip(vb, vb[1:])]
    bd = [b["dur_ms"] for b in vb]
    vdur = sum(cuts[i]["dur"] for i in vi) or dur or 1.0
    nb = max(1, len(vb))

    def share(k):
        return _r(100.0 * sum(1 for b in vb if k in b.get("tags", [])) / nb, 1) if vb else None

    bnd = [c["start"] for c in cuts[1:]]
    w1 = sum(1 for b in vb if any(0 <= b["trough_s"] - s <= 1.0 for s in bnd))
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
        return cuts_from_boundaries(bounds, duration, 0.05), "pyscenedetect_content"
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-vf", "select='gt(scene,0.30)',metadata=print:file=-",
                        "-an", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    bounds = [float(x) for x in re.findall(r"pts_time:([\d.]+)", r.stdout)]
    return cuts_from_boundaries(bounds, duration), "ffmpeg_scene"


def cmd_cuts(inp, name, log=print, force=False):
    t0 = time.time()
    d = out_dir(name)
    (d / "logs").mkdir(parents=True, exist_ok=True)
    cj = d / "cuts.json"
    if cj.exists() and not force:
        try:
            doc = json.loads(cj.read_text(encoding="utf-8"))
            if doc.get("schema") == SCHEMA and doc.get("cuts"):
                log(f"cuts.json 재사용: {len(doc['cuts'])} cuts")
                return doc
        except Exception:
            pass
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
    cj.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"cuts.json: {len(cuts)} cuts, detector={det}")
    return doc


# ───────────────────────── track (mediapipe) ─────────────────────────
def ensure_pose_model(lite=False, log=print) -> Path:
    import urllib.request
    order = [("lite", POSE_LITE)] if lite else [("full", POSE_FULL), ("lite", POSE_LITE)]
    for kind, p in order:
        if p.exists() and p.stat().st_size > 1_000_000:
            return p
        try:
            MODEL_DIR.mkdir(parents=True, exist_ok=True)
            log(f"포즈 모델 다운로드: {kind}")
            urllib.request.urlretrieve(_POSE_BASE % (kind, kind), str(p))
            if p.stat().st_size > 1_000_000:
                return p
        except Exception as e:  # noqa
            log(f"포즈 모델 {kind} 실패: {e}")
    raise FileNotFoundError("pose_landmarker 모델을 받지 못함")


def cmd_track(cuts_json, out, sample_fps=20.0, pose_fps=10.0, max_samples=None, max_width=1280, lite=False, log=print):
    import cv2  # lazy
    import mediapipe as mp
    import numpy as np
    from mediapipe.tasks import python as mpp
    from mediapipe.tasks.python import vision
    if not FACE_MODEL.exists():
        raise FileNotFoundError("face_landmarker.task 없음: " + rel(FACE_MODEL))
    pose_path = ensure_pose_model(lite, log)
    cj = json.loads(Path(cuts_json).read_text(encoding="utf-8"))
    cap = cv2.VideoCapture(str(_abs(cj["source"])))
    if not cap.isOpened():
        raise RuntimeError("영상을 열 수 없음: " + cj["source"])
    fps = cap.get(cv2.CAP_PROP_FPS) or cj["meta"]["fps"]
    W0, H0 = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    sample_fps = min(sample_fps, fps)
    step = max(1, round(fps / sample_fps))
    pose_every = max(1, round(sample_fps / pose_fps))
    scale = min(1.0, max_width / W0)
    W, H = int(W0 * scale), int(H0 * scale)
    face = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=mpp.BaseOptions(model_asset_path=str(FACE_MODEL)), running_mode=vision.RunningMode.IMAGE,
        num_faces=1, output_face_blendshapes=True, output_facial_transformation_matrixes=True))
    pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=mpp.BaseOptions(model_asset_path=str(pose_path)), running_mode=vision.RunningMode.VIDEO, num_poses=1))
    GW = 240
    GH = max(8, int(round(H * GW / W)))
    k_o = W0 / GW  # 흐름 격자 → 원본 px
    k_s = W0 / W   # 분석 프레임 → 원본 px
    t0 = time.time()
    outp = Path(out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    rows_ear, n_pose, n_pose_ok, ns = [], 0, 0, 0
    prev_g, prev_t, last_ts, idx = None, None, -1, -1
    head_est = None  # (cx, cy, face_w) 분석 프레임 px — 머리 주변만 잘라 재검출(작은 얼굴 대응)
    fo = open(outp, "w", encoding="utf-8")
    while True:
        if not cap.grab():
            break
        idx += 1
        if idx % step:
            continue
        ok, fr = cap.retrieve()
        if not ok:
            break
        t = idx / fps
        ts = max(int(round(t * 1000)), last_ts + 1)
        last_ts = ts
        small = cv2.resize(fr, (W, H), interpolation=cv2.INTER_AREA) if scale < 1 else fr
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
        row = {"n": idx, "t": round(t, 3), "ear": None, "ear_r": None, "ear_l": None, "blink": None, "jaw": None,
               "smile": None, "brow": None, "yaw": None, "pitch": None, "roll": None, "face_box": None, "face_h": None,
               "eye_box": None, "torso_w": None, "arm_up": None, "flow_mean": None, "flow_p90": None,
               "flow_quiet_ratio": None, "roi": None, "roi_src": None}
        for kk in LAND_KEYS:
            row[kk] = None
        fbox = None
        fres, ox, oy, sx, sy = None, 0, 0, W, H
        tries = []
        if head_est is not None:
            cs = int(max(256, min(min(W, H), 3.2 * head_est[2])))
            tries.append((int(min(max(0, head_est[0] - cs / 2), W - cs)), int(min(max(0, head_est[1] - cs / 2), H - cs)), cs, cs))
        tries.append((0, 0, W, H))
        for cx0, cy0, cw, chh in tries:
            crop = np.ascontiguousarray(small[cy0:cy0 + chh, cx0:cx0 + cw])
            fres = face.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)))
            if fres.face_landmarks:
                ox, oy, sx, sy = cx0, cy0, cw, chh
                break
        if fres.face_landmarks:
            lm = fres.face_landmarks[0]
            pts = [(ox + p.x * sx, oy + p.y * sy) for p in lm]
            er, el = eye_ratio(pts, R_EYE), eye_ratio(pts, L_EYE)
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            fbox = (min(xs), min(ys), max(xs), max(ys))
            head_est = ((fbox[0] + fbox[2]) / 2, (fbox[1] + fbox[3]) / 2, fbox[2] - fbox[0])
            row.update({"ear": round((er + el) / 2, 4), "ear_r": round(er, 4), "ear_l": round(el, 4),
                        "face_box": [round(v * k_s, 1) for v in fbox], "face_h": round((fbox[3] - fbox[1]) * k_s, 1)})
            ei = R_EYE + L_EYE
            row["eye_box"] = [round(min(pts[i][0] for i in ei) * k_s, 1), round(min(pts[i][1] for i in ei) * k_s, 1),
                              round(max(pts[i][0] for i in ei) * k_s, 1), round(max(pts[i][1] for i in ei) * k_s, 1)]
            if fres.face_blendshapes:
                bs = {c.category_name: c.score for c in fres.face_blendshapes[0]}
                row["blink"] = round((bs.get("eyeBlinkLeft", 0) + bs.get("eyeBlinkRight", 0)) / 2, 4)
                row["jaw"] = round(bs.get("jawOpen", 0), 4)
                row["smile"] = round((bs.get("mouthSmileLeft", 0) + bs.get("mouthSmileRight", 0)) / 2, 4)
                row["brow"] = round((bs.get("browDownLeft", 0) + bs.get("browDownRight", 0)) / 2, 4)
            if fres.facial_transformation_matrixes is not None and len(fres.facial_transformation_matrixes):
                y, p_, r_ = euler_from_matrix(np.asarray(fres.facial_transformation_matrixes[0]).reshape(-1).tolist())
                row.update({"yaw": round(y, 2), "pitch": round(p_, 2), "roll": round(r_, 2)})
        rows_ear.append(row["ear"])
        if ns % pose_every == 0:
            n_pose += 1
            pres = pose.detect_for_video(img, ts)
            g = cv2.cvtColor(cv2.resize(small, (GW, GH), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
            roi, src_tag = None, None
            if pres.pose_landmarks:
                L = pres.pose_landmarks[0]
                n_pose_ok += 1
                P = lambda i: (L[i].x * W, L[i].y * H)  # noqa: E731
                for kk, i in zip(LAND_KEYS, (11, 12, 13, 14, 15, 16, 23, 24)):
                    x, y = P(i)
                    if kk.startswith("wrist") and L[i].visibility < 0.5:
                        continue
                    row[kk] = [round(x * k_s, 1), round(y * k_s, 1)]
                row["torso_w"] = round(abs(P(11)[0] - P(12)[0]) * k_s, 1)
                if fbox is None and L[0].visibility > 0.5:
                    head_est = (P(0)[0], P(0)[1], max(40.0, 0.5 * abs(P(11)[0] - P(12)[0])))
                ups = [L[i].y < L[s].y - 0.1 for i, s in ((15, 11), (16, 12)) if L[i].visibility >= 0.5]
                row["arm_up"] = any(ups) if ups else None
                bx = [P(i)[0] for i in (11, 12, 23, 24)]
                by = [P(i)[1] for i in (11, 12, 23, 24)]
                ph = (max(by) - min(by)) * 0.15
                roi = (min(bx), min(by) - ph, max(bx), max(by) + ph)
                src_tag = "pose"
            if roi is None and fbox is not None:
                fw = fbox[2] - fbox[0]
                cx = (fbox[0] + fbox[2]) / 2
                roi = (cx - 1.6 * fw, 0.62 * H, cx + 1.6 * fw, 0.95 * H)
                src_tag = "fallback"
            if roi is not None and prev_g is not None and t - prev_t <= 0.35:
                gx = GW / W
                x0, x1 = int(max(0, roi[0] * gx)), int(min(GW, roi[2] * gx))
                y0, y1 = int(max(0, roi[1] * gx)), int(min(GH, roi[3] * gx))
                if x1 - x0 >= 16 and y1 - y0 >= 16:
                    fl = cv2.calcOpticalFlowFarneback(prev_g[y0:y1, x0:x1], g[y0:y1, x0:x1], None, 0.5, 3, 15, 3, 5, 1.2, 0)
                    mag = np.hypot(fl[..., 0], fl[..., 1])
                    msk = np.ones(mag.shape, bool)
                    if fbox is not None:
                        fx0, fx1 = int(fbox[0] * gx) - x0, int(fbox[2] * gx) - x0
                        fy0, fy1 = int(fbox[1] * gx) - y0, int(fbox[3] * gx) - y0
                        msk[max(0, fy0):max(0, fy1), max(0, fx0):max(0, fx1)] = False
                    if msk.sum() > 20:
                        v = mag[msk]
                        dt = t - prev_t
                        row.update({"flow_mean": round(float(v.mean()) * k_o / dt, 2),
                                    "flow_p90": round(float(np.percentile(v, 90)) * k_o / dt, 2),
                                    "flow_quiet_ratio": round(float((v < 0.5).mean()), 3),
                                    "roi": [round(x0 * k_o, 1), round(y0 * k_o, 1), round(x1 * k_o, 1), round(y1 * k_o, 1)],
                                    "roi_src": src_tag})
            prev_g, prev_t = g, t
        fo.write(json.dumps(row, ensure_ascii=False) + "\n")
        ns += 1
        if ns % 1000 == 0:
            el = time.time() - t0
            tot = int(cj["meta"]["duration"] * sample_fps)
            log(f"  {ns} samples  {el:.0f}s  ETA {(el / ns) * max(0, tot - ns):.0f}s")
            fo.flush()
        if max_samples and ns >= max_samples:
            break
    fo.close()
    cap.release()
    ev = sorted(e for e in rows_ear if e is not None)
    p50, p80 = (_pct(ev, 50) or 0.0), (_pct(ev, 80) or 0.0)
    meta = {"fps": fps, "sample_fps": sample_fps, "pose_fps": pose_fps, "model_face": rel(FACE_MODEL),
            "model_pose": rel(pose_path), "thr": round(thr_from(p50, p80), 4), "p50": round(p50, 4), "p80": round(p80, 4),
            "n_frames": ns, "face_coverage": round(len(ev) / max(1, ns), 3),
            "pose_coverage": round(n_pose_ok / max(1, n_pose), 3), "elapsed_s": round(time.time() - t0, 1),
            "analysis_size": [W, H], "orig_size": [W0, H0], "flow_grid_w": GW}
    with open(outp, "a", encoding="utf-8") as f:
        f.write(json.dumps({"meta": meta}, ensure_ascii=False) + "\n")
    log(f"tracks: {ns} samples, face {meta['face_coverage']}, pose {meta['pose_coverage']}, {meta['elapsed_s']}s")
    return meta


def load_tracks(path):
    rows, meta = [], {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        if "meta" in d and "t" not in d:
            meta = d["meta"]
        else:
            rows.append(d)
    return rows, meta


# ───────────────────────── 통계 ─────────────────────────
def _speeds(pose_rows, keys):
    """연속 포즈 행 사이 이동량 ÷ torso_w ÷ dt → [(t, v)] (torso-width/s)."""
    out = []
    for a, b in zip(pose_rows, pose_rows[1:]):
        dt = b["t"] - a["t"]
        if dt <= 0 or dt > 0.35 or not b.get("torso_w"):
            continue
        vs = []
        for k in keys:
            pa, pb = _pt(a, k), _pt(b, k)
            if pa and pb:
                vs.append(math.dist(pa, pb) / dt / b["torso_w"])
        if vs:
            out.append((b["t"], sum(vs) / len(vs)))
    return out


def _pt(r, k):
    if k == "sh_c":
        if r.get("sh_l") and r.get("sh_r"):
            return ((r["sh_l"][0] + r["sh_r"][0]) / 2, (r["sh_l"][1] + r["sh_r"][1]) / 2)
        return None
    return r.get(k)


def _med5(vals):
    """5샘플 중앙값 필터(None 유지) — 얼굴 재검출·행렬 뒤집힘으로 생기는 단발 스파이크 제거."""
    out = []
    for i, v in enumerate(vals):
        if v is None:
            out.append(None)
            continue
        w = sorted(x for x in vals[max(0, i - 2):i + 3] if x is not None)
        out.append(w[len(w) // 2])
    return out


def compute_stats(cj, rows, tm):
    for k in ("yaw", "pitch", "roll"):  # 메모리 안에서만 필터(tracks.jsonl 원본 유지)
        for r, v in zip(rows, _med5([r[k] for r in rows])):
            r[k] = v
    cuts = cj["cuts"]
    au = cj.get("audio") or {}
    sil = [tuple(x) for x in au.get("silences", [])]
    t = [r["t"] for r in rows]
    thr = tm["thr"]
    ev_e = detect_blinks([r["ear"] for r in rows], t, thr)
    ev_b = detect_blinks_blend([r["blink"] for r in rows], t)
    merged, info = combine_blinks(ev_e["blinks"], ev_b["blinks"])
    kept, dropped = cut_guard(merged, cuts)
    for b in kept:
        b["all_tags"] = classify(b["trough_s"], cuts, sil)
        b["tags"] = [label_of(b["all_tags"])]
    starts = [c["start"] for c in cuts]
    cidx = lambda tt: max(0, min(len(cuts) - 1, bisect.bisect_right(starts, tt) - 1))  # noqa: E731
    pc = [[] for _ in cuts]
    for r in rows:
        pc[cidx(r["t"])].append(r)
    face_cov = [(sum(1 for r in p if r["ear"] is not None) / len(p)) if p else 0.0 for p in pc]
    # 30초 이상 긴 컷은 얼굴 30% 이상이면 유효(얼굴 있는 구간만 집계) — 3컷짜리 강의 영상 대응(리포트에 명시)
    vcov = [1.0 if (c["dur"] >= 30 and f >= 0.3) else f for c, f in zip(cuts, face_cov)]
    in_rest = lambda tt: any(s <= tt <= e for s, e in sil)  # noqa: E731
    pose_rows = [r for r in rows if r.get("sh_l") and r.get("sh_r")]
    sh_sp = _speeds(pose_rows, ["sh_c"])
    wr_sp = _speeds(pose_rows, ["wrist_l", "wrist_r"])
    allm = motion_events([r["yaw"] for r in rows], [r["pitch"] for r in rows], [r["roll"] for r in rows],
                         [r["jaw"] for r in rows], [r["arm_up"] for r in rows], t)
    hs = allm["head_speed"]
    # 컷별
    per = []
    for i, c in enumerate(cuts):
        p = pc[i]
        pt = [r["t"] for r in p]
        m = motion_events([r["yaw"] for r in p], [r["pitch"] for r in p], [r["roll"] for r in p],
                          [r["jaw"] for r in p], [r["arm_up"] for r in p], pt)
        rng = lambda k: (_pct([r[k] for r in p if r[k] is not None], 90) or 0) - (_pct([r[k] for r in p if r[k] is not None], 10) or 0)  # noqa: E731
        jaw = [r["jaw"] for r in p if r["jaw"] is not None]
        bl = sorted((b for b in kept if cidx(b["trough_s"]) == i), key=lambda b: b["trough_s"])
        inb = lambda arr: [v for tt, v in arr if c["start"] <= tt < c["end"]]  # noqa: E731
        fl = [r["flow_mean"] for r in p if r["flow_mean"] is not None]
        sp_share = 1 - sum(1 for r in p if in_rest(r["t"])) / len(p) if p else 0
        per.append({"i": i, "start": c["start"], "end": c["end"], "dur": c["dur"], "face_pct": round(100 * face_cov[i], 1),
                    "valid": vcov[i] >= 0.5, "blink_t": [b["trough_s"] for b in bl], "blink_ms": [b["dur_ms"] for b in bl],
                    "jaw_mean": _r(_mean(jaw)), "jaw_max": _r(max(jaw) if jaw else None),
                    "mouth_cycles_per_min": _r(m["mouth_cycles"] / c["dur"] * 60, 1) if c["dur"] else None,
                    "yaw_rng": _r(rng("yaw"), 1), "pitch_rng": _r(rng("pitch"), 1), "roll_rng": _r(rng("roll"), 1),
                    "head_speed": _r(_mean([v for _, v in m["head_speed"]]), 1),
                    "n_nods": len(m["nods"]), "n_turns": len(m["turns"]),
                    "sh_speed": _r(_mean(inb(sh_sp)), 3), "wr_speed": _r(_mean(inb(wr_sp)), 3),
                    "flow_mean": _r(_mean(fl), 2), "speech_pct": round(100 * sp_share)})
    # 컷 직전 0.5초 각도 변화
    chg = []
    for c in cuts[1:]:
        seg = [r for r in rows if c["start"] - 0.5 <= r["t"] < c["start"] and r["yaw"] is not None]
        if len(seg) >= 3:
            chg.append(sum(abs(seg[-1][k] - seg[0][k]) for k in ("yaw", "pitch", "roll")))
    jaw_sp = [r["jaw"] for r in rows if r["jaw"] is not None and not in_rest(r["t"])]
    jaw_rs = [r["jaw"] for r in rows if r["jaw"] is not None and in_rest(r["t"])]
    fl_sp = [r["flow_mean"] for r in rows if r["flow_mean"] is not None and not in_rest(r["t"])]
    fl_rs = [r["flow_mean"] for r in rows if r["flow_mean"] is not None and in_rest(r["t"])]
    fl_all = [r["flow_mean"] for r in rows if r["flow_mean"] is not None]
    fl_p90 = [r["flow_p90"] for r in rows if r["flow_p90"] is not None]
    fq = [r["flow_quiet_ratio"] for r in rows if r["flow_quiet_ratio"] is not None]
    fb = sum(1 for r in rows if r.get("roi_src") == "fallback")
    dtm = _dt(t)
    vdur = (sum(1 for r in rows if r["ear"] is not None and vcov[cidx(r["t"])] >= 0.5) * dtm) or 1.0
    med = lambda k: _pct([r[k] for r in rows if r[k] is not None], 50)  # noqa: E731
    yr = [p["yaw_rng"] for p in per if p["valid"] and p["yaw_rng"] is not None]
    extra = {
        "blink_src_both_ratio": info["agree_ratio"], "n_blink_ear": info["n_ear"], "n_blink_blend": info["n_blend"],
        "n_blink_both": info["n_both"], "dropped_at_cut": dropped,
        "jaw_mean_speech": _r(_mean(jaw_sp)), "jaw_mean_rest": _r(_mean(jaw_rs)),
        "jaw_median_speech": _r(_pct(jaw_sp, 50)), "jaw_median_rest": _r(_pct(jaw_rs, 50)),
        "jaw_max_speech": _r(max(jaw_sp) if jaw_sp else None), "jaw_max_rest": _r(max(jaw_rs) if jaw_rs else None),
        "jaw_max": _r(max(jaw_sp + jaw_rs) if jaw_sp + jaw_rs else None),
        "rest_jaw_below_0p1_ratio": _r(sum(1 for v in jaw_rs if v < 0.1) / len(jaw_rs)) if jaw_rs else None,
        "mouth_cycles_per_min": _r(allm["mouth_cycles"] / vdur * 60, 1),
        "nod_per_min": _r(len(allm["nods"]) / vdur * 60, 2), "turn_per_min": _r(len(allm["turns"]) / vdur * 60, 2),
        "head_speed_mean": _r(_mean([v for _, v in hs]), 2), "head_speed_p90": _r(_pct([v for _, v in hs], 90), 2),
        "yaw_range_p90": _r(_pct(yr, 90), 2), "head_change_pre_cut_0p5s_deg": _r(_mean(chg), 2),
        "head_median_deg": {k: _r(med(k), 2) for k in ("yaw", "pitch", "roll")},
        "shoulder_speed_mean": _r(_mean([v for _, v in sh_sp]), 4), "shoulder_speed_p90": _r(_pct([v for _, v in sh_sp], 90), 4),
        "wrist_speed_mean": _r(_mean([v for _, v in wr_sp]), 4), "wrist_speed_p90": _r(_pct([v for _, v in wr_sp], 90), 4),
        "arm_up_ratio": _r(allm["arm_up_ratio"]),
        "flow_mean_overall": _r(_mean(fl_all), 2), "flow_p90_overall": _r(_mean(fl_p90), 2),
        "flow_quiet_ratio_mean": _r(_mean(fq)), "flow_mean_speech": _r(_mean(fl_sp), 2), "flow_mean_rest": _r(_mean(fl_rs), 2),
        "face_coverage": tm.get("face_coverage"), "pose_coverage": tm.get("pose_coverage"),
        "roi_fallback_ratio": _r(fb / len(fl_all)) if fl_all else None,
        "face_h_median_px": _r(med("face_h"), 1), "torso_w_median_px": _r(med("torso_w"), 1),
        "thr": tm.get("thr"), "p50": tm.get("p50"), "p80": tm.get("p80"), "sample_fps": tm.get("sample_fps"),
        "pose_fps": tm.get("pose_fps"), "detector": cj.get("detector"), "elapsed_s": tm.get("elapsed_s"),
        "cuts_na": [p["i"] for p in per if not p["valid"]],
    }
    meta = dict(cj["meta"])
    m = summarize(cuts, kept, ev_e["long_closures"], vcov, sil, au, meta, extra)
    vb = sorted((b for b in kept if vcov[cidx(b["trough_s"])] >= 0.5), key=lambda b: b["trough_s"])
    fc = [0]
    for r in rows:
        fc.append(fc[-1] + (1 if r["ear"] is not None else 0))
    fbt = lambda a, b: (fc[bisect.bisect_left(t, b)] - fc[bisect.bisect_left(t, a)]) * dtm  # noqa: E731
    ivs = [b["trough_s"] - a["trough_s"] for a, b in zip(vb, vb[1:]) if fbt(a["trough_s"], b["trough_s"]) >= 0.9 * (b["trough_s"] - a["trough_s"])]
    cnt = [sum(1 for b in vb if a <= b["trough_s"] < a + 10) for a in range(0, int(meta["duration"] // 10) * 10, 10) if fbt(a, a + 10) >= 5]
    m.update({"blinks_per_min": _r(len(vb) / vdur * 60, 2), "face_time_s": _r(vdur, 1), "interval_mean_s": _r(_mean(ivs)),
              "interval_median_s": _r(_pct(ivs, 50)), "interval_p10_s": _r(_pct(ivs, 10)), "interval_p90_s": _r(_pct(ivs, 90)),
              "n_intervals": len(ivs), "n_windows_10s_face5s": len(cnt),
              "blinks_per_10s_p50": _r(_pct(cnt, 50), 2), "blinks_per_10s_p90": _r(_pct(cnt, 90), 2)})
    return m, per, kept, ev_e["long_closures"], allm


_UNIT = [("_ms", "ms"), ("_px", "px"), ("_s", "s"), ("_per_min", "/min"), ("_deg", "°")]


def _fmt(v):
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def tables_md(m, per):
    L = ["| 지표 | 값 |", "|---|---|"]
    for k, v in m.items():
        if k in ("per_cut_blinks", "cuts_na") or isinstance(v, dict):
            continue
        u = next((u for s, u in _UNIT if k.endswith(s)), "")
        if k.startswith(("share_", "blink_within")):
            u = "%"
        if k.startswith(("flow_mean", "flow_p90")) and "ratio" not in k:
            u = "px/s"
        if k.startswith(("shoulder_speed", "wrist_speed")):
            u = "torso/s"
        if k.startswith(("head_speed",)):
            u = "°/s"
        L.append(f"| {k} | {_fmt(v)} {u} |")
    L.append(f"| head_median_deg (yaw/pitch/roll) | {m.get('head_median_deg')} |")
    L.append(f"| cuts_na (얼굴<50%) | {m.get('cuts_na')} |")
    L += ["", "| # | 시작 | 끝 | 길이 | 얼굴% | 깜빡임 n(시각) | 감김 ms | jaw 평균/최대 | 입사이클/분 | 고개 °범위(Y/P/R)·°/s | 어깨·손목 torso/s | 옷 flow px/s | 맥락 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for p in per:
        if p["valid"]:
            ts = ", ".join(f"{x:.1f}" for x in p["blink_t"][:6]) + ("…" if len(p["blink_t"]) > 6 else "")
            bl = f"{len(p['blink_t'])} ({ts})" if p["blink_t"] else "0"
            ms = ", ".join(f"{x:.0f}" for x in p["blink_ms"][:6]) or "-"
        else:
            bl = ms = "n/a"
        L.append(f"| {p['i']} | {p['start']:.2f} | {p['end']:.2f} | {p['dur']:.2f} | {p['face_pct']:.0f} | {bl} | {ms} | "
                 f"{_fmt(p['jaw_mean'])}/{_fmt(p['jaw_max'])} | {_fmt(p['mouth_cycles_per_min'])} | "
                 f"{_fmt(p['yaw_rng'])}/{_fmt(p['pitch_rng'])}/{_fmt(p['roll_rng'])}·{_fmt(p['head_speed'])} | "
                 f"{_fmt(p['sh_speed'])}/{_fmt(p['wr_speed'])} | {_fmt(p['flow_mean'])} | 말 {p['speech_pct']}% |")
    return "\n".join(L)


# ───────────────────────── 시트·타임라인 (cv2) ─────────────────────────
def _put(img, s, xy, sc=0.5, col=(255, 255, 255), th=1, bg=None):
    import cv2
    if bg is not None:
        (w, h), _ = cv2.getTextSize(s, cv2.FONT_HERSHEY_SIMPLEX, sc, th)
        cv2.rectangle(img, (xy[0] - 2, xy[1] - h - 3), (xy[0] + w + 2, xy[1] + 3), bg, -1)
    cv2.putText(img, s, xy, cv2.FONT_HERSHEY_SIMPLEX, sc, col, th, cv2.LINE_AA)


def _frame_at(cap, fps, sec):
    import cv2
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(round(sec * fps))))
    ok, fr = cap.read()
    return fr if ok else None


def _near_row(rows, tt, key=None):
    ts = [r["t"] for r in rows]
    i = min(range(len(rows)), key=lambda k: abs(ts[k] - tt)) if rows else None
    if i is None:
        return None
    if key is None:
        return rows[i]
    for d in range(0, 8):
        for j in (i - d, i + d):
            if 0 <= j < len(rows) and rows[j].get(key):
                return rows[j]
    return rows[i]


def blink_sheet(src, fps, rows, kept, cuts, path):
    import cv2
    import numpy as np
    CW, CH, TH = 320, 240, 28
    img = np.full((2 * (TH + CH), 8 * CW, 3), 128, np.uint8)
    bounds = [c["start"] for c in cuts[1:]]
    picks = []
    if kept and bounds:
        a = min(kept, key=lambda b: min(abs(b["trough_s"] - s) for s in bounds))
        s = min(bounds, key=lambda s: abs(a["trough_s"] - s))
        ci = bounds.index(s) + 1
        d = s - a["trough_s"]
        picks.append((a, f"blink A: nearest cut (#{ci}, {abs(d):.2f}s {'before' if d >= 0 else 'after'})"))
    if kept:
        md = _pct([b["dur_ms"] for b in kept], 50)
        b = min(kept, key=lambda b: abs(b["dur_ms"] - md))
        picks.append((b, f"blink B: median {b['dur_ms']:.0f}ms"))
    cap = cv2.VideoCapture(str(src))
    for r, (b, title) in enumerate(picks):
        y0 = r * (TH + CH)
        img[y0:y0 + TH] = 40
        _put(img, title, (6, y0 + 20), 0.6)
        row = _near_row(rows, b["trough_s"], "eye_box")
        eb = row.get("eye_box") if row else None
        for c in range(8):
            off = -0.35 + c * 0.1
            tt = b["trough_s"] + off
            fr = _frame_at(cap, fps, tt)
            if fr is None or eb is None:
                continue
            ew, eh = eb[2] - eb[0], eb[3] - eb[1]
            x0, x1 = int(max(0, eb[0] - 0.4 * ew)), int(min(fr.shape[1], eb[2] + 0.4 * ew))
            y0c, y1 = int(max(0, eb[1] - 1.2 * eh)), int(min(fr.shape[0], eb[3] + 1.2 * eh))
            crop = fr[y0c:y1, x0:x1]
            if crop.size == 0:
                continue
            sc = min(CW / crop.shape[1], CH / crop.shape[0])
            crop = cv2.resize(crop, (max(1, int(crop.shape[1] * sc)), max(1, int(crop.shape[0] * sc))), interpolation=cv2.INTER_CUBIC)
            cell = np.zeros((CH, CW, 3), np.uint8)
            oy, ox = (CH - crop.shape[0]) // 2, (CW - crop.shape[1]) // 2
            cell[oy:oy + crop.shape[0], ox:ox + crop.shape[1]] = crop
            nr = _near_row(rows, tt)
            ear = nr["ear"] if nr and nr["ear"] is not None else float("nan")
            _put(cell, f"t={tt:.2f}s {int(round(off * 1000)):+d}ms ear {ear:.3f}", (4, CH - 8), 0.45, bg=(0, 0, 0))
            img[y0 + TH:y0 + TH + CH, c * CW:(c + 1) * CW] = cell
    cap.release()
    cv2.imwrite(str(path), img)


def motion_sheet(src, fps, rows, per, path):
    import cv2
    import numpy as np
    n = len(per)
    sel = list(range(n)) if n <= 12 else sorted({round(i * (n - 1) / 11) for i in range(12)})
    cap = cv2.VideoCapture(str(src))
    cells = []
    for i in sel:
        p = per[i]
        mid = (p["start"] + p["end"]) / 2
        fr = _frame_at(cap, fps, mid)
        if fr is None:
            continue
        sc = 360 / fr.shape[1]
        r = _near_row(rows, mid, "sh_l")
        im = cv2.resize(fr, (360, int(fr.shape[0] * sc)), interpolation=cv2.INTER_AREA)
        if r:
            P = lambda k: tuple(int(v * sc) for v in r[k]) if r.get(k) else None  # noqa: E731
            for a, b in (("sh_l", "sh_r"), ("sh_l", "el_l"), ("el_l", "wrist_l"), ("sh_r", "el_r"), ("el_r", "wrist_r"),
                         ("hip_l", "hip_r"), ("sh_l", "hip_l"), ("sh_r", "hip_r")):
                if P(a) and P(b):
                    cv2.line(im, P(a), P(b), (0, 255, 0), 2)
            if r.get("roi"):
                cv2.rectangle(im, tuple(int(v * sc) for v in r["roi"][:2]), tuple(int(v * sc) for v in r["roi"][2:]), (0, 200, 255), 2)
            if r.get("face_box"):
                cv2.rectangle(im, tuple(int(v * sc) for v in r["face_box"][:2]), tuple(int(v * sc) for v in r["face_box"][2:]), (255, 128, 0), 1)
        fm = p["flow_mean"] if p["flow_mean"] is not None else float("nan")
        hv = p["head_speed"] if p["head_speed"] is not None else float("nan")
        _put(im, f"#{p['i']} {p['dur']:.2f}s flow {fm:.1f} head {hv:.1f}", (4, 18), 0.5, bg=(0, 0, 0))
        cells.append(im)
    cap.release()
    ch = max((c.shape[0] for c in cells), default=202)
    canvas = np.full((4 * ch, 3 * 360, 3), 128, np.uint8)
    for k, c in enumerate(cells[:12]):
        rr, cc = divmod(k, 3)
        canvas[rr * ch:rr * ch + c.shape[0], cc * 360:(cc + 1) * 360] = c
    cv2.imwrite(str(path), canvas)


def _timeline(path, dur, cuts, panels, dots=None):
    """panels: [(title, [(t, v|None)], ymax, color)]"""
    import cv2
    import numpy as np
    Wd, Ht, x0, x1 = 1800, 420, 60, 1780
    img = np.full((Ht, Wd, 3), 255, np.uint8)
    xo = lambda tt: int(x0 + tt / max(dur, 1e-6) * (x1 - x0))  # noqa: E731
    ph = 170
    for pi, (title, ser, ymax, col) in enumerate(panels):
        top = 20 + pi * (ph + 30)
        cv2.rectangle(img, (x0, top), (x1, top + ph), (200, 200, 200), 1)
        for c in cuts[1:]:
            cv2.line(img, (xo(c["start"]), top), (xo(c["start"]), top + ph), (190, 190, 190), 1)
        yo = lambda v: int(top + ph - min(1.0, max(0.0, v / ymax)) * ph)  # noqa: E731
        seg = []
        for tt, v in ser:
            if v is None:
                if len(seg) > 1:
                    cv2.polylines(img, [np.array(seg, np.int32)], False, col, 1, cv2.LINE_AA)
                seg = []
            else:
                seg.append((xo(tt), yo(v)))
        if len(seg) > 1:
            cv2.polylines(img, [np.array(seg, np.int32)], False, col, 1, cv2.LINE_AA)
        if pi == 0 and dots:
            for tt, v in dots:
                cv2.circle(img, (xo(tt), yo(v)), 3, (0, 0, 255), -1)
        _put(img, f"{title} (max {ymax:g})", (x0 + 6, top + 16), 0.5, (0, 0, 0))
    for s in range(0, int(dur) + 1, 60):
        cv2.line(img, (xo(s), 405 - 6), (xo(s), 405), (0, 0, 0), 1)
        _put(img, f"{s}s", (xo(s) - 12, 417), 0.4, (0, 0, 0))
    cv2.imwrite(str(path), img)


def make_visuals(src, fps, rows, per, kept, cuts, dur, allm, rd):
    ear_s = [(r["t"], r["ear"]) for r in rows]
    jaw_s = [(r["t"], r["jaw"]) for r in rows]
    dots = []
    for b in kept:
        nr = _near_row(rows, b["trough_s"])
        if nr and nr["ear"] is not None:
            dots.append((b["trough_s"], nr["ear"]))
    _timeline(rd / "ref_face_timeline.png", dur, cuts, [("EAR (red dot = blink)", ear_s, 0.4, (160, 60, 0)),
                                                        ("jawOpen", jaw_s, 1.0, (0, 120, 0))], dots)
    hs = allm["head_speed"]
    sm, k = [], 10  # 0.5초 이동평균
    for i in range(len(hs)):
        w = [v for _, v in hs[max(0, i - k // 2):i + k // 2 + 1]]
        sm.append((hs[i][0], sum(w) / len(w)))
    ymax = max(10.0, _pct([v for _, v in sm], 99) or 10.0)
    fl = [(r["t"], r["flow_mean"]) for r in rows if r["flow_mean"] is not None]
    fmax = max(1.0, _pct([v for _, v in fl], 99) or 1.0)
    _timeline(rd / "ref_body_timeline.png", dur, cuts, [("head speed deg/s (0.5s avg)", sm, ymax, (120, 0, 120)),
                                                        ("flow_mean px/s", fl, fmax, (0, 90, 200))])
    blink_sheet(src, fps, rows, kept, cuts, rd / "ref_blink_sheet.png")
    motion_sheet(src, fps, rows, per, rd / "ref_motion_sheet.png")


def cmd_report(cuts_json, tracks, name=None, log=print, visuals=True):
    cj = json.loads(Path(cuts_json).read_text(encoding="utf-8"))
    name = name or cj["name"]
    rows, tm = load_tracks(tracks)
    if not rows:
        raise RuntimeError("tracks.jsonl 비어 있음")
    m, per, kept, longs, allm = compute_stats(cj, rows, tm)
    rd = render_dir(name)
    rd.mkdir(parents=True, exist_ok=True)
    doc = {"schema": SCHEMA, "stage": "report", "name": name, "meta": cj["meta"], "metrics": m, "per_cut": per,
           "blinks": kept, "long_closures": longs, "nods": allm["nods"]}
    tag = tag_of(name)
    (out_dir(name) / f"ref_motion_{tag}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    (rd / f"ref_motion_{tag}_metrics.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    (rd / "tables.md").write_text(tables_md(m, per), encoding="utf-8")
    src = _abs(cj["source"])
    if visuals and src.exists():
        make_visuals(src, tm.get("fps") or cj["meta"]["fps"], rows, per, kept, cj["cuts"], cj["meta"]["duration"], allm, rd)
    elif visuals:
        log("source 없음 — 시트·타임라인 생략")
    log(f"report: {rel(rd)} blinks={m['n_blinks']} cuts={m['n_cuts']}")
    return m


# ───────────────────────── 인터프리터·run ─────────────────────────
def _py_ok(py) -> bool:
    try:
        return subprocess.run([str(py), "-c", "import mediapipe, cv2"], capture_output=True, timeout=180).returncode == 0
    except Exception:
        return False


def pick_mp_python(cli=None, log=print):
    cands = [c for c in (cli, os.environ.get("MP_PY"), MP_VENV_PY, sys.executable) if c]
    for c in cands:
        if Path(c).exists() and _py_ok(c):
            return str(c)
    v = ROOT / "work" / "ref_motion_260" / "venv"
    py = v / "Scripts" / "python.exe"
    if not py.exists():
        subprocess.run([sys.executable, "-m", "venv", str(v)], check=True, timeout=300)
    r = subprocess.run([str(py), "-m", "pip", "install", "mediapipe", "opencv-python", "numpy"], timeout=600)
    if r.returncode != 0 or not _py_ok(py):
        raise RuntimeError("mediapipe 환경 구성 실패")
    return str(py)


def _sub(py, args, logf, log):
    env = dict(os.environ, PYTHONUTF8="1")
    with open(logf, "a", encoding="utf-8") as f:
        r = subprocess.run([py, "-m", "studio.tools.video_motion_analyzer", *args], cwd=str(ROOT), env=env,
                           stdout=f, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        tail = Path(logf).read_text(encoding="utf-8", errors="replace")[-300:]
        raise RuntimeError(f"{args[0]} 실패(rc={r.returncode}): {tail}")


def cmd_run(a, log=print):
    name = a.name or default_name(a.input)
    d = out_dir(name)
    doc = cmd_cuts(a.input, name, log, force=a.force)
    cuts_json = d / "cuts.json"
    tracks = d / "tracks.jsonl"
    py = pick_mp_python(a.py_mp, log)
    lg = d / "logs" / "track.log"
    lg.parent.mkdir(parents=True, exist_ok=True)
    reuse = tracks.exists() and not a.force and '"meta"' in tracks.read_text(encoding="utf-8")[-4000:]
    if reuse:
        log("tracks.jsonl 재사용")
    else:
        log(f"track 시작 (py={py})")
        args = ["track", str(cuts_json), "--out", str(tracks), "--sample-fps", str(a.sample_fps), "--pose-fps", str(a.pose_fps),
                "--max-width", str(a.max_width)] + (["--lite"] if a.lite else [])
        _sub(py, args, lg, log)
    _sub(py, ["report", str(cuts_json), "--tracks", str(tracks), "--name", name], d / "logs" / "report.log", log)
    src = _abs(doc["source"])
    if a.cleanup and doc.get("is_url") and src.exists():
        src.unlink()
        log("source.mp4 삭제")
    return 0


# ───────────────────────── 셀프테스트·CLI ─────────────────────────
def selftest() -> int:
    ear = [0.3] * 10 + [0.05, 0.05] + [0.3] * 10 + [0.05] + [0.3] * 5
    t = [i * 0.05 for i in range(len(ear))]
    assert len(detect_blinks(ear, t, 0.15)["blinks"]) == 1
    assert abs(euler_from_matrix([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1])[0]) < 1e-9
    assert [c["dur"] for c in cuts_from_boundaries([5, 12.5], 20)] == [5, 7.5, 7.5]
    assert thr_from(0.2, 0.40) == 0.14
    print("selftest ok")
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="video_motion_analyzer", description="영상 컷·눈·입·고개·몸·옷 움직임 분석 (video_motion_v1)")
    sub = p.add_subparsers(dest="cmd")
    for nm in ("run", "cuts"):
        s = sub.add_parser(nm)
        s.add_argument("input")
        s.add_argument("--name")
        s.add_argument("--force", action="store_true")
        if nm == "run":
            s.add_argument("--cleanup", action="store_true")
            s.add_argument("--py-mp")
            s.add_argument("--lite", action="store_true")
            s.add_argument("--max-width", type=int, default=1280)
            s.add_argument("--sample-fps", type=float, default=20.0)
            s.add_argument("--pose-fps", type=float, default=10.0)
    for nm in ("track", "blink"):  # blink = #260 호환 별칭
        s = sub.add_parser(nm)
        s.add_argument("cuts_json")
        s.add_argument("--out", default="tracks.jsonl")
        s.add_argument("--sample-fps", type=float, default=20.0)
        s.add_argument("--pose-fps", type=float, default=10.0)
        s.add_argument("--max-samples", type=int)
        s.add_argument("--max-width", type=int, default=1280)
        s.add_argument("--lite", action="store_true")
    s = sub.add_parser("report")
    s.add_argument("cuts_json")
    s.add_argument("--tracks", required=True)
    s.add_argument("--name")
    s.add_argument("--no-visuals", action="store_true")
    sub.add_parser("selftest")
    return p


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    try:
        if a.cmd == "run":
            return cmd_run(a)
        if a.cmd == "cuts":
            cmd_cuts(a.input, a.name or default_name(a.input), force=a.force)
        elif a.cmd in ("track", "blink"):
            cmd_track(a.cuts_json, a.out, a.sample_fps, a.pose_fps, a.max_samples, a.max_width, a.lite)
        elif a.cmd == "report":
            cmd_report(a.cuts_json, a.tracks, a.name, visuals=not a.no_visuals)
        elif a.cmd == "selftest":
            return selftest()
        else:
            build_parser().print_help()
            return 1
        return 0
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 2 if str(e).startswith("다운로드 차단") else 1
    except Exception as e:  # noqa
        import traceback
        traceback.print_exc()
        print(f"분석 실패: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
