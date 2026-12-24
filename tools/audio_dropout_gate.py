"""50ms RMS 드롭아웃 게이트 (Test 계 전용, #8024750607). mp4·업로드·Prod 연결 없음.
사용: python tools/audio_dropout_gate.py 파일.wav|mp4 → 구간 표 출력, 있으면 종료코드 1(FAIL)."""
import subprocess, sys, tempfile, wave
from pathlib import Path
import numpy as np

WIN_MS, HOP_MS = 50, 10
THRESH_DB, MIN_MS = -60.0, 150


def _load(path):
    p = Path(path)
    if p.suffix.lower() != ".wav":
        tmp = Path(tempfile.mkdtemp()) / "a.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), "-vn", "-ac", "1", "-ar", "48000",
                        "-c:a", "pcm_s16le", str(tmp)], check=True)
        p = tmp
    with wave.open(str(p)) as w:
        sr = w.getframerate(); ch = w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float64) / 32768
    return (x.reshape(-1, ch).mean(1) if ch > 1 else x), sr


def scan(path, thresh_db=THRESH_DB, min_ms=MIN_MS):
    """-> [(start_s, length_ms, min_db)] : 50ms RMS 창(hop 10ms)이 thresh 이하로 min_ms 이상 지속된 구간."""
    x, sr = _load(path)
    W, H = sr * WIN_MS // 1000, sr * HOP_MS // 1000
    n = (len(x) - W) // H + 1
    db = np.array([20 * np.log10(max(np.sqrt(np.mean(x[i * H:i * H + W] ** 2)), 1e-9)) for i in range(n)])
    out, i = [], 0
    while i < n:
        if db[i] <= thresh_db:
            j = i
            while j < n and db[j] <= thresh_db:
                j += 1
            ms = (j - i) * HOP_MS + (WIN_MS - HOP_MS)
            if ms >= min_ms:
                out.append((round(i * HOP_MS / 1000, 2), ms, round(float(db[i:j].min()), 0)))
            i = j
        else:
            i += 1
    return out


def main(argv):
    rows = scan(argv[0])
    print("FAIL" if rows else "PASS", f"{len(rows)}곳")
    for s, ms, d in rows:
        print(f"  {s:7.2f}s  {ms:4d}ms  최저 {d:.0f}dB")
    return 1 if rows else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
