"""코지 BGM 후보의 '믹스 밝기'와 '리듬 펄스 선명도'를 잰다 (#329 튜닝 비교용).

왜 이 지표인가: #326 DiffRhythm 샘플이 귀로 '먹먹하다'고 들린 이유를 수치로 같이 보려는 것.
- 밝기: 스펙트럼 중심(spectral centroid). 낮을수록 고역이 깎여 어둡고 답답하게 들린다.
- 먹먹함 보조: 2 kHz 이상 에너지 비율(hf_ratio). 낮을수록 웅웅거리는 쪽.
- 리듬 펄스: 온셋 엔벨로프 자기상관의 최대 피크(0~1). 높을수록 박자가 또렷하게 잡힌다.

numpy 만 쓴다(scipy·librosa 불필요). 디코드는 ffmpeg 로 44.1 kHz 모노.
실행: python measure_mix.py a.mp3 b.mp3 --seconds 120
      (--seconds 0 이면 곡 전체)
"""
import argparse
import json
import subprocess

import numpy as np

SR = 44100
N_FFT = 2048
HOP = 512


def load_mono(path, seconds=120.0):
    cmd = ["ffmpeg", "-v", "error", "-i", str(path)]
    if seconds and seconds > 0:
        cmd += ["-t", f"{seconds:g}"]
    cmd += ["-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype="<f4").astype(np.float64)


def stft_mag(x):
    win = np.hanning(N_FFT)
    n = 1 + (len(x) - N_FFT) // HOP
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(n)[:, None]
    frames = x[idx] * win
    return np.abs(np.fft.rfft(frames, axis=1))


def measure(path, seconds=120.0):
    x = load_mono(path, seconds)
    if len(x) < N_FFT * 4:
        raise SystemExit(f"too short: {path}")
    mag = stft_mag(x)
    freqs = np.fft.rfftfreq(N_FFT, 1.0 / SR)
    e = mag.sum(axis=1)
    e[e <= 0] = 1e-12
    centroid = float((mag * freqs[None, :]).sum(axis=1).dot(1 / e) / mag.shape[0])

    power = mag ** 2
    total = float(power.sum())
    hf_ratio = float(power[:, freqs >= 2000].sum() / total) if total > 0 else 0.0

    # 온셋 엔벨로프 = 스펙트럼 플럭스(양의 변화분)
    flux = np.diff(mag, axis=0)
    flux[flux < 0] = 0.0
    onset = flux.sum(axis=1)
    onset -= onset.mean()
    if not np.any(onset):
        return dict(centroid_khz=centroid / 1000, hf_ratio=hf_ratio, bpm=None, pulse=None)

    ac = np.correlate(onset, onset, mode="full")[len(onset) - 1:]
    ac = ac / (ac[0] + 1e-12)
    fps = SR / HOP
    lo = int(fps * 60 / 200)   # 200 BPM
    hi = min(int(fps * 60 / 40), len(ac) - 1)  # 40 BPM
    seg = ac[lo:hi + 1]
    k = lo + int(np.argmax(seg))
    bpm = 60.0 * fps / k
    return dict(centroid_khz=round(centroid / 1000, 3), hf_ratio=round(hf_ratio, 4),
                bpm=round(bpm, 1), pulse=round(float(ac[k]), 3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--seconds", type=float, default=120.0, help="앞에서 몇 초만 볼지(0=전체)")
    a = ap.parse_args()
    rows = []
    for f in a.files:
        m = measure(f, a.seconds)
        m["file"] = f
        rows.append(m)
        print(f"{f.split('/')[-1]:<42} dur~{a.seconds:5.1f}s  "
              f"centroid {m['centroid_khz']:.2f} kHz  hf>{'2k'} {m['hf_ratio']*100:5.2f}%  "
              f"bpm {m['bpm']}  pulse {m['pulse']}", flush=True)
    print(json.dumps(rows, ensure_ascii=False))


if __name__ == "__main__":
    main()
