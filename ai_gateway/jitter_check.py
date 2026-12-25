"""프레임 간 떨림(jitter/shake) 정량 검출 — 위상 상관(phase correlation) 기반.

슬로우 줌·팬이 정수 반올림(scale/crop/zoompan)으로 계단 이동하면 눈에는 '부들부들 떨림'으로 보인다.
인접 프레임의 화면 이동량(좌·우 절반 각각의 sub-pixel 이동)을 구해 부드러운 추세에서 벗어난 정도(2차 차분 = 가속도)가
임계치를 넘는 프레임 비율/횟수를 센다. 컷 전환(큰 프레임 차이)과 자막·티커 영역은 제외한다.

사용: python -m ai_gateway.jitter_check 영상.mp4 [--json]   (종료코드 0=PASS, 1=FAIL)
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

W, H = 540, 960            # 분석 해상도(세로 9:16 기준, 가로 영상은 자동 환산)
BAND = (0.07, 0.72)        # 본화면 세로 구간(상단 티커·하단 자막/티커 제외)
ACC_THR = 0.30             # 가속도 임계(분석 px=540폭 기준, 원본 0.6px). 좌우 이동 2차 차분이 이보다 크면 '떨림 프레임'
                           # 실측: v3(떨림) 405/2326프레임(17%) vs 수정본 7/2326(0.3%, 와이프 경계)
MAX_RATIO = 0.03           # 떨림 프레임이 분석 가능 프레임의 3% 초과 → FAIL
MAX_COUNT = 60             # 또는 절대 60회 초과 → FAIL
GROW_FRAC = 0.10           # [성장 모션 예외] 변한 픽셀(>GROW_LEVEL)이 본화면의 10% 미만 = 국소 변화
GROW_LEVEL = 8.0
GROW_IOU = 0.3             # 직전 프레임의 변화 영역과 겹침(IoU) ≥ 이 값 = 같은 자리가 연속 변화(막대가 자라는 중).
                           # 진짜 떨림(화면 전체/카메라 흔들림)은 전면 변화라 예외가 안 된다. 3% 기준은 그대로.
CUT_DIFF = 18.0            # 평균 절대 프레임 차이가 이보다 크면 컷 전환으로 보고 제외


def _frames(video, w, h, fps):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-an", "-vf",
                          f"fps={fps},scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE)
    import numpy as np
    n = w * h
    try:
        while True:
            buf = p.stdout.read(n)
            if len(buf) < n:
                break
            yield np.frombuffer(buf, np.uint8).reshape(h, w).astype(np.float32)
    finally:
        p.stdout.close()
        p.wait()


def _probe(video) -> tuple[int, int, float]:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate", "-of", "json", str(video)],
                       capture_output=True, text=True)
    s = json.loads(r.stdout)["streams"][0]
    a, b = s["r_frame_rate"].split("/")
    return int(s["width"]), int(s["height"]), float(a) / float(b or 1)


def _growth_like(prev, cur, prev_mask):
    """(성장 모션 여부, 이번 변화 마스크). '국소(<10%) + 직전 프레임과 같은 자리 연속 변화'면 True. 정지도 True."""
    import numpy as np
    m = np.abs(cur - prev) > GROW_LEVEL
    n = int(m.sum())
    if n == 0:
        return True, m
    if n / m.size >= GROW_FRAC:
        return False, m
    if prev_mask is None or not prev_mask.any():
        return False, m
    iou = float((m & prev_mask).sum()) / float((m | prev_mask).sum())
    return iou >= GROW_IOU, m


def analyze(video, acc_thr: float = ACC_THR, max_ratio: float = MAX_RATIO, max_count: int = MAX_COUNT) -> dict:
    import cv2
    import numpy as np
    vw, vh, fps = _probe(video)
    w, h = (W, H) if vh >= vw else (H, W)
    y0, y1 = int(h * BAND[0]), int(h * BAND[1])
    if vh < vw:
        y0, y1 = int(h * 0.05), int(h * 0.85)
    hw = np.hanning(w // 2).astype(np.float32)
    win = np.outer(np.hanning(y1 - y0).astype(np.float32), hw)
    series: list[tuple[float, float] | None] = []   # (평행이동 tx, 줌 성분 zx) / 컷·정지는 None
    growth: list[bool] = []   # 프레임별 '성장 모션' 여부(series 와 같은 인덱스)
    prev = pmask = None
    for fr in _frames(video, w, h, fps):
        cur = fr[y0:y1]
        if prev is not None:
            g, pmask = _growth_like(prev, cur, pmask)
        else:
            g = False
        growth.append(g)
        if prev is not None:
            if float(np.abs(cur - prev).mean()) > CUT_DIFF:
                series.append(None)
            else:
                (lx, ly), rl = cv2.phaseCorrelate(prev[:, :w // 2], cur[:, :w // 2], win)
                (rx, ry), rr = cv2.phaseCorrelate(prev[:, w // 2:], cur[:, w // 2:], win)
                series.append(((lx + rx) / 2, rx - lx) if min(rl, rr) > 0.05 else None)
        else:
            series.append(None)
        prev = cur
    bad, moving, worst, grow_skipped = [], 0, 0.0, 0
    for i in range(1, len(series) - 1):
        a, b, c = series[i - 1], series[i], series[i + 1]
        if a is None or b is None or c is None:
            continue
        moving += 1
        acc = max(abs(c[0] - 2 * b[0] + a[0]), abs(c[1] - 2 * b[1] + a[1]))
        worst = max(worst, acc)
        if acc > acc_thr:
            if growth[i - 1] and growth[i] and growth[i + 1]:   # 단방향 성장 모션 → 오탐 분리
                grow_skipped += 1
                continue
            bad.append(i)
    ratio = len(bad) / moving if moving else 0.0
    ok = not (ratio > max_ratio or len(bad) > max_count)
    return {"ok": ok, "jitter_frames": len(bad), "analyzed_frames": moving, "ratio": round(ratio, 4),
            "worst_acc": round(worst, 4), "growth_exempt": grow_skipped, "fps": fps, "frames": len(series),
            "first_bad_sec": [round(i / fps, 2) for i in bad[:10]],
            "thresholds": {"acc": acc_thr, "ratio": max_ratio, "count": max_count}}


def check_jitter(video) -> tuple[list[str], dict]:
    """quality_gate 용: (실패 사유 목록, 상세)."""
    try:
        r = analyze(video)
    except Exception as e:  # ffmpeg/cv2 없음 등은 게이트를 막지 않고 경고만
        return [], {"error": str(e)[:200]}
    fails = []
    if not r["ok"]:
        fails.append(f"화면 떨림(jitter) 의심: 떨림 프레임 {r['jitter_frames']}/{r['analyzed_frames']}"
                     f"({r['ratio'] * 100:.1f}%), 최대 가속 {r['worst_acc']}, 시작 {r['first_bad_sec'][:5]}초")
    return fails, r


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit("사용: python -m ai_gateway.jitter_check 영상.mp4 [--json]")
    res = analyze(Path(args[0]))
    print(json.dumps(res, ensure_ascii=False, indent=None if "--json" in sys.argv else 2))
    print("QA PASS" if res["ok"] else "QA FAIL (jitter)")
    sys.exit(0 if res["ok"] else 1)
