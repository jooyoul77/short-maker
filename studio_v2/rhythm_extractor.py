"""쇼츠 컷 리듬 분석기 (Phase 40) — 레퍼런스 MP4 에서 '내용'이 아니라 컷 전환 타이밍·구도·자막 호흡만 뽑는다.

  studio\\.venv\\Scripts\\python.exe -m studio_v2.rhythm_extractor <영상.mp4> [-o 설계도.json] [--detector auto|opencv|scenedetect]
      [--srt 자막.srt] [--publish]

입력: yt-dlp 등으로 미리 받아 둔 로컬 MP4 (이 모듈은 다운로드하지 않는다).
컷 감지: 기본 OpenCV 경량 감지기(HSV 히스토그램 바타차리야 거리 + 픽셀 차이, 하드컷 + 0.3초 간격 디졸브)
         scenedetect 가 설치돼 있으면(auto) ContentDetector 결과를 우선 쓴다.
출력(rhythm_blueprint_v1):
  source · duration_sec · fps · width·height·aspect_ratio · detector · total_cuts · avg_cut_sec · median_cut_sec
  hook_cuts_under_3s(3초 안 전환 수) · hook_transition_within_3s
  cuts[{idx,start,end,dur,motion_hint,motion,transition,composition{subject_zone,brightness,colorfulness},audio_hit}]
  audio{peaks[{start,end,peak_db}], energy_jumps[t]} · captions{method,changes[t],avg_hold_sec}
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "rhythm_blueprint_v1"
HOOK_SEC = 3.0

# 감지 임계값 (경험값 — 레퍼런스가 쌓이면 조정)
HARD_BHATT = 0.35          # 연속 프레임 히스토그램 거리 → 하드컷
HARD_PIX = 0.18            # 연속 프레임 평균 픽셀 차이(0~1) 보조
DISSOLVE_BHATT = 0.45      # 0.3초 전 프레임과의 거리 → 디졸브(교차 전환)
MIN_CUT_SEC = 0.3


@dataclass
class FrameFeatures:
    fps: float
    width: int
    height: int
    n_frames: int
    bhatt: list = field(default_factory=list)       # i 번째 = frame i vs i-1
    pix: list = field(default_factory=list)
    hists: list = field(default_factory=list)
    smalls: list = field(default_factory=list)      # 회색 축소 프레임 (구도 분석용)
    colors: list = field(default_factory=list)      # 프레임 평균 BGR
    caption_masks: list = field(default_factory=list)


# --------------------------------------------------------------------------- 1) 프레임 특징
def _hist(hsv: np.ndarray) -> np.ndarray:
    h = cv2.calcHist([hsv], [0, 1, 2], None, [16, 4, 4], [0, 180, 0, 256, 0, 256])
    return cv2.normalize(h, h).flatten()


def _caption_mask(bgr_small: np.ndarray) -> np.ndarray:
    """화면 55~90% 높이 띠의 '밝고 채도 낮은' 픽셀 = 흰 자막 후보."""
    h = bgr_small.shape[0]
    band = bgr_small[int(h * 0.55):int(h * 0.90)]
    hsv = cv2.cvtColor(band, cv2.COLOR_BGR2HSV)
    return (hsv[..., 2] > 210) & (hsv[..., 1] < 50)


def read_features(path: Path, small_w: int = 180) -> FrameFeatures:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise FileNotFoundError(f"영상을 열 수 없음: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    sh = max(2, int(round(small_w * h / max(w, 1))))
    f = FrameFeatures(fps=float(fps), width=w, height=h, n_frames=0)
    prev_gray = prev_hist = None
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (small_w, sh), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        hist = _hist(cv2.cvtColor(small, cv2.COLOR_BGR2HSV))
        if prev_hist is None:
            f.bhatt.append(0.0)
            f.pix.append(0.0)
        else:
            f.bhatt.append(float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA)))
            f.pix.append(float(np.mean(cv2.absdiff(gray, prev_gray))) / 255.0)
        f.hists.append(hist)
        f.smalls.append(gray)
        f.colors.append(small.reshape(-1, 3).mean(axis=0))
        f.caption_masks.append(_caption_mask(small))
        prev_gray, prev_hist = gray, hist
        f.n_frames += 1
    cap.release()
    if f.n_frames == 0:
        raise ValueError(f"프레임을 읽지 못함: {path}")
    return f


# --------------------------------------------------------------------------- 2) 컷 감지
def detect_boundaries_opencv(f: FrameFeatures, min_cut_sec: float = MIN_CUT_SEC) -> list[tuple[int, str]]:
    """[(전환 시작 프레임, 'hard'|'dissolve'), ...] — 0 프레임 제외."""
    min_gap = max(1, int(round(min_cut_sec * f.fps)))
    out: list[tuple[int, str]] = []
    for i in range(1, f.n_frames):
        if f.bhatt[i] > HARD_BHATT or (f.pix[i] > HARD_PIX and f.bhatt[i] > HARD_BHATT * 0.6):
            if not out or i - out[-1][0] >= min_gap:
                out.append((i, "hard"))
            elif f.bhatt[i] > f.bhatt[out[-1][0]]:
                out[-1] = (i, "hard")
    # 디졸브: k 프레임 전과의 거리가 크고(지역 최대), 근처에 하드컷이 없을 때
    k = max(2, int(round(0.3 * f.fps)))
    far = np.zeros(f.n_frames)
    for i in range(k, f.n_frames):
        far[i] = cv2.compareHist(f.hists[i - k], f.hists[i], cv2.HISTCMP_BHATTACHARYYA)
    hard_idx = [b for b, _ in out]
    for i in range(k, f.n_frames):
        if far[i] < DISSOLVE_BHATT or far[i] < far[max(k, i - k):min(f.n_frames, i + k + 1)].max():
            continue
        if max(f.bhatt[i - k + 1:i + 1]) > HARD_BHATT:       # 하드컷이 만든 거리
            continue
        mid = i - k // 2
        if all(abs(mid - b) >= min_gap for b in hard_idx):
            out.append((mid, "dissolve"))
            hard_idx.append(mid)
    return sorted(out)


def detect_boundaries_scenedetect(path: Path, fps: float) -> list[tuple[int, str]] | None:
    try:
        from scenedetect import ContentDetector, detect  # type: ignore
    except Exception:
        return None
    scenes = detect(str(path), ContentDetector())
    return [(int(round(s.get_seconds() * fps)), "hard") for s, _ in scenes[1:]]


# --------------------------------------------------------------------------- 3) 컷별 특징
def _composition(gray: np.ndarray, bgr_mean: np.ndarray) -> dict:
    edges = cv2.Canny(gray, 60, 160)
    h, w = edges.shape
    grid = np.array([[edges[r * h // 3:(r + 1) * h // 3, c * w // 3:(c + 1) * w // 3].mean() for c in range(3)]
                     for r in range(3)])
    r, c = np.unravel_index(int(grid.argmax()), grid.shape)
    b, g, rr = (float(x) for x in bgr_mean)
    colorful = math.sqrt((rr - g) ** 2 + ((rr + g) / 2 - b) ** 2) / 255.0
    return {"subject_zone": f"{('top', 'middle', 'bottom')[r]}-{('left', 'center', 'right')[c]}",
            "edge_density": round(float(edges.mean()) / 255.0, 4),
            "brightness": round(float(gray.mean()) / 255.0, 3), "colorfulness": round(colorful, 3)}


def _motion(f: FrameFeatures, a: int, b: int) -> tuple[str, float]:
    inner = f.pix[a + 1:b] if b - a > 2 else f.pix[a:b]
    lvl = float(np.mean(inner)) if len(inner) else 0.0
    return ("static" if lvl < 0.004 else "slow" if lvl < 0.02 else "fast"), round(lvl, 4)


# --------------------------------------------------------------------------- 4) 오디오 에너지
def audio_rms_db(path: Path, sr: int = 16000, win_sec: float = 0.05, ffmpeg: str = "ffmpeg") -> np.ndarray | None:
    if not shutil.which(ffmpeg):
        return None
    p = subprocess.run([ffmpeg, "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                       capture_output=True)
    if p.returncode != 0 or not p.stdout:
        return None
    x = np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    n = int(sr * win_sec)
    if len(x) < n:
        return None
    x = x[:len(x) // n * n].reshape(-1, n)
    return 20 * np.log10(np.sqrt((x ** 2).mean(axis=1)) + 1e-6)


def audio_analysis(db: np.ndarray | None, win_sec: float = 0.05, top: int = 8) -> dict:
    if db is None or len(db) == 0:
        return {"available": False, "peaks": [], "energy_jumps": []}
    thr = max(float(np.percentile(db, 90)), float(db.max()) - 12.0)
    peaks, i = [], 0
    while i < len(db):
        if db[i] >= thr:
            j = i
            while j + 1 < len(db) and db[j + 1] >= thr - 3.0:
                j += 1
            peaks.append({"start": round(i * win_sec, 2), "end": round((j + 1) * win_sec, 2),
                          "peak_db": round(float(db[i:j + 1].max()), 1)})
            i = j + 1
        else:
            i += 1
    peaks = sorted(sorted(peaks, key=lambda p: -p["peak_db"])[:top], key=lambda p: p["start"])
    back = max(1, int(round(0.2 / win_sec)))
    jumps, last = [], -1e9
    for k in range(back, len(db)):
        if db[k] - db[k - back:k].min() > 9.0 and db[k] > float(np.median(db)) and k * win_sec - last > 0.25:
            jumps.append(round(k * win_sec, 2))
            last = k * win_sec
    return {"available": True, "mean_db": round(float(db.mean()), 1), "peaks": peaks, "energy_jumps": jumps}


# --------------------------------------------------------------------------- 5) 자막 호흡
def parse_srt(text: str) -> list[tuple[float, float]]:
    def sec(t: str) -> float:
        h, m, s = t.replace(",", ".").split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    return [(sec(a), sec(b)) for a, b in
            re.findall(r"(\d+:\d+:\d+[,.]\d+)\s*-->\s*(\d+:\d+:\d+[,.]\d+)", text)]


def caption_rhythm(f: FrameFeatures, boundaries: list[int], srt: Path | None = None) -> dict:
    if srt and srt.is_file():
        items = parse_srt(srt.read_text(encoding="utf-8", errors="ignore"))
        holds = [b - a for a, b in items]
        return {"method": "srt", "count": len(items), "changes": [round(a, 2) for a, _ in items],
                "avg_hold_sec": round(float(np.mean(holds)), 2) if holds else None}
    near_cut = set()
    for b in boundaries:
        near_cut.update(range(b - 1, b + 2))
    changes, last = [], -1e9
    for i in range(1, f.n_frames):
        a, b = f.caption_masks[i - 1], f.caption_masks[i]
        area = max(int(a.sum()), int(b.sum()))
        if area < a.size * 0.004 or i in near_cut:
            continue
        if int((a ^ b).sum()) / area > 0.5 and (i - last) / f.fps > 0.35:
            changes.append(round(i / f.fps, 2))
            last = i
    gaps = np.diff([0.0] + changes + [f.n_frames / f.fps]) if changes else []
    return {"method": "heuristic_white_text_band", "count": len(changes), "changes": changes,
            "avg_hold_sec": round(float(np.mean(gaps)), 2) if len(gaps) else None,
            "note": "번인 흰 자막 띠(55~90% 높이) 변화 추정 — .srt 를 주면 정확"}


# --------------------------------------------------------------------------- 6) 조립
def aspect_label(w: int, h: int) -> str:
    g = math.gcd(w, h) or 1
    exact = f"{w // g}:{h // g}"
    for name, r in (("9:16", 9 / 16), ("16:9", 16 / 9), ("1:1", 1.0), ("4:5", 4 / 5), ("3:4", 3 / 4)):
        if h and abs(w / h - r) < 0.02:
            return name
    return exact


def build_blueprint(path: Path, detector: str = "auto", srt: Path | None = None, audio_db=None,
                    features: FrameFeatures | None = None) -> dict:
    path = Path(path)
    f = features or read_features(path)
    used = "opencv_hist"
    bounds = None
    if detector in ("auto", "scenedetect"):
        bounds = detect_boundaries_scenedetect(path, f.fps)
        if bounds is None and detector == "scenedetect":
            raise RuntimeError("scenedetect 미설치 (pip install scenedetect)")
        if bounds is not None:
            used = "pyscenedetect_content"
    if bounds is None:
        bounds = detect_boundaries_opencv(f)
    duration = f.n_frames / f.fps
    if audio_db is None:
        audio_db = audio_rms_db(path)
    audio = audio_analysis(audio_db)
    jumps = audio.get("energy_jumps", [])
    edges = [(0, "start")] + bounds + [(f.n_frames, "end")]
    cuts = []
    for n in range(len(edges) - 1):
        a, b = edges[n][0], edges[n + 1][0]
        if b <= a:
            continue
        st, en = a / f.fps, b / f.fps
        motion, lvl = _motion(f, a, b)
        mid = (a + b) // 2
        cuts.append({"idx": len(cuts) + 1, "start": round(st, 2), "end": round(en, 2), "dur": round(en - st, 2),
                     "motion_hint": "hook" if st < HOOK_SEC else motion, "motion": motion, "motion_level": lvl,
                     "transition_in": edges[n][1],
                     "composition": _composition(f.smalls[mid], f.colors[mid]),
                     "audio_hit": any(abs(t - st) <= 0.15 for t in jumps) if n > 0 else None})
    durs = [c["dur"] for c in cuts]
    hook = [b / f.fps for b, _ in bounds if b / f.fps < HOOK_SEC]
    return {
        "schema": SCHEMA, "source": path.name, "source_path": str(path), "analyzed_at": datetime.now().isoformat(timespec="seconds"),
        "duration_sec": round(duration, 2), "fps": round(f.fps, 3), "width": f.width, "height": f.height,
        "aspect_ratio": aspect_label(f.width, f.height), "detector": used,
        "total_cuts": len(cuts), "avg_cut_sec": round(float(np.mean(durs)), 2) if durs else None,
        "median_cut_sec": round(float(np.median(durs)), 2) if durs else None,
        "cuts_per_10s": round(len(cuts) / duration * 10, 2) if duration else None,
        "hook_cuts_under_3s": len(hook), "hook_transition_within_3s": bool(hook),
        "first_cut_sec": cuts[0]["dur"] if cuts else None,
        "cuts": cuts, "audio": audio,
        "captions": caption_rhythm(f, [b for b, _ in bounds], srt),
    }


def publish(paths: list[Path]) -> list[str]:
    """구글 드라이브(데스크톱 동기화) shorts-queue/rendered/ 에 복사 (ai_gateway.bench 와 같은 규칙)."""
    sys.path.insert(0, str(ROOT))
    try:
        from studio.worker import find_queue
        q = find_queue(None)
    except Exception:
        q = None
    if not q:
        print("shorts-queue 폴더를 못 찾아 드라이브 업로드 생략", flush=True)
        return []
    dst = q / "rendered"
    dst.mkdir(exist_ok=True)
    out = []
    for p in paths:
        shutil.copy2(p, dst / p.name)
        out.append(str(dst / p.name))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="쇼츠 컷 리듬 분석기 → rhythm_blueprint_v1 JSON")
    ap.add_argument("video")
    ap.add_argument("-o", "--out", default=None, help="기본: <영상이름>_rhythm_blueprint.json (영상 옆)")
    ap.add_argument("--detector", choices=("auto", "opencv", "scenedetect"), default="auto")
    ap.add_argument("--srt", default=None)
    ap.add_argument("--publish", action="store_true", help="드라이브 shorts-queue/rendered/ 로 복사")
    a = ap.parse_args(argv)
    src = Path(a.video)
    bp = build_blueprint(src, a.detector, Path(a.srt) if a.srt else None)
    out = Path(a.out) if a.out else src.with_name(src.stem + "_rhythm_blueprint.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(bp, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{bp['source']}: {bp['duration_sec']}초 · 컷 {bp['total_cuts']}개 · 평균 {bp['avg_cut_sec']}초 · "
          f"3초 안 전환 {bp['hook_cuts_under_3s']}개 · {bp['aspect_ratio']} · {bp['detector']} → {out}", flush=True)
    if a.publish:
        for p in publish([out]):
            print(f"드라이브 복사: {p}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
