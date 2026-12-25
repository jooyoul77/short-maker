"""broll_clean_gate (#8065319076 코드화): B-roll 클립 앞/뒤 1~3초의 검은 슬레이트·영문 타이틀 카드 검출.
판정(프레임 단위, OCR 불필요): 저휘도 배경(평균 휘도 ≤ DARK_MEAN) 이고
  (a) 거의 전부 검정(밝은 픽셀 < 0.2%) → 'black'
  (b) 중앙 띠에 밝은 글자 픽셀이 몰림(중앙 밝은 비율 ≥ 0.5% 이면서 가장자리 밝은 비율의 3배 이상) → 'title_card'
검출 구간은 클립 가장자리부터 연속될 때만 인정 → 트림 제안 (trim_head_s, trim_tail_s) 반환.
사용: python tools/broll_clean_gate.py 클립.mp4 [...]   (FAIL 이면 종료코드 1, ffmpeg 필요)"""
import subprocess, sys
import numpy as np

W, H = 108, 192          # 분석 해상도 (9:16 축소)
EDGE_S = 3.0             # 앞/뒤 검사 구간
FPS = 4                  # 초당 표본
DARK_MEAN = 40.0
BRIGHT = 128


def classify_frame(gray):
    """gray: 2D uint8/float 배열 -> 'black' | 'title_card' | 'ok'"""
    g = np.asarray(gray, dtype=np.float64)
    if g.mean() > DARK_MEAN:
        return "ok"
    bright = g >= BRIGHT
    if bright.mean() < 0.002:
        return "black"
    h = g.shape[0]
    band = bright[int(h * 0.30):int(h * 0.70)]
    edge = np.concatenate([bright[:int(h * 0.15)], bright[int(h * 0.85):]])
    cr, er = band.mean(), edge.mean()
    if cr >= 0.005 and cr >= 3 * max(er, 1e-4):
        return "title_card"
    return "ok"


def analyze_frames(labels, fps, head=True):
    """labels: 시간순 프레임 라벨. 앞(head=True)/뒤 가장자리에서 연속된 비-ok 구간 길이(초)와 종류."""
    seq = labels if head else labels[::-1]
    n = 0
    for lb in seq:
        if lb == "ok":
            break
        n += 1
    kinds = sorted(set(seq[:n]))
    return n / fps, kinds


def evaluate(head_labels, tail_labels, fps=FPS, min_s=0.25):
    th, kh = analyze_frames(head_labels, fps, True)
    tt, kt = analyze_frames(tail_labels, fps, False)
    issues = []
    if th >= min_s:
        issues.append({"where": "head", "seconds": round(th, 2), "kinds": kh})
    if tt >= min_s:
        issues.append({"where": "tail", "seconds": round(tt, 2), "kinds": kt})
    return {"verdict": "FAIL" if issues else "PASS", "issues": issues,
            "trim_head_s": round(th, 2) if th >= min_s else 0.0,
            "trim_tail_s": round(tt, 2) if tt >= min_s else 0.0}


def _frames(path, ss, dur):
    cmd = ["ffmpeg", "-v", "error", "-ss", str(ss), "-t", str(dur), "-i", str(path),
           "-vf", f"fps={FPS},scale={W}:{H},format=gray", "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(raw) // (W * H)
    return [np.frombuffer(raw[i * W * H:(i + 1) * W * H], np.uint8).reshape(H, W) for i in range(n)]


def _duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


def scan(path, edge_s=EDGE_S):
    d = _duration(path)
    e = min(edge_s, d / 2)
    head = [classify_frame(f) for f in _frames(path, 0, e)]
    tail = [classify_frame(f) for f in _frames(path, max(d - e, 0), e)]
    return evaluate(head, tail)


def main(argv):
    rc = 0
    for p in argv:
        r = scan(p)
        print(r["verdict"], p, f'트림 제안: 앞 {r["trim_head_s"]}s / 뒤 {r["trim_tail_s"]}s')
        for i in r["issues"]:
            print(f'  {i["where"]} {i["seconds"]}s {",".join(i["kinds"])}')
        rc |= r["verdict"] == "FAIL"
    return 1 if rc else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
