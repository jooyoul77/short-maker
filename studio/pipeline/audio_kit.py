"""0원 효과음·BGM 합성 + 믹스 도우미 (Phase 37, 작업 지시서 #30). numpy + wave 만 쓴다 (scipy 불필요).

  효과음(assets/sfx/<kind>.wav, 48kHz 스테레오 16bit, 피크 -3 dBFS, 앞뒤 페이드로 클릭 없음)
    whoosh 0.25s 씬 전환 · pop 0.12s 배지/말풍선 등장 · ding 0.35s 핵심 신호(O) · alert_low 0.2s 가짜 신호(X)
    (product_short 실사용 sfx_profile) spray 0.45s 칙 · wipe 0.5s 쓱 · boil 1.2s 보글 · chop 0.15s 탁
  BGM(assets/bgm/calm_econ_loop.wav): 72BPM 8마디 로파이/앰비언트 코드 루프(Fmaj7-Em7-Dm7-Cmaj7), 이음매 없이 반복.
    → YuE2 Studio 등으로 만든 .wav 를 같은 파일명으로 덮어쓰면 그대로 쓴다 (generate 는 파일이 있으면 건드리지 않음).

  python -m studio.pipeline.audio_kit            (없는 파일만 생성)
  python -m studio.pipeline.audio_kit --force    (효과음·BGM 다시 생성, 기존 파일은 assets/_audio_backup/ 에 보관)
"""
from __future__ import annotations

import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SFX_DIR = ROOT / "assets" / "sfx"
BGM_DIR = ROOT / "assets" / "bgm"
BGM_DEFAULT = BGM_DIR / "calm_econ_loop.wav"
SR = 48000
PEAK = 10 ** (-3 / 20)          # 효과음 피크 -3 dBFS
BGM_PEAK = 10 ** (-6 / 20)      # BGM 피크 -6 dBFS


# --------------------------------------------------------------------- 기본 도구
def _t(dur: float) -> np.ndarray:
    return np.arange(int(round(dur * SR))) / SR


def _rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


def onepole_lp(x: np.ndarray, fc) -> np.ndarray:
    """1차 저역통과. fc 는 상수 또는 샘플별 배열(스윕)."""
    fc = np.broadcast_to(np.asarray(fc, float), x.shape)
    a = 1 - np.exp(-2 * np.pi * fc / SR)
    y = np.empty_like(x)
    s = 0.0
    for i in range(len(x)):
        s += a[i] * (x[i] - s)
        y[i] = s
    return y


def onepole_hp(x: np.ndarray, fc) -> np.ndarray:
    return x - onepole_lp(x, fc)


def bandpass(x: np.ndarray, lo, hi) -> np.ndarray:
    return onepole_lp(onepole_hp(x, lo), hi)


def fft_lowpass(x: np.ndarray, fc: float, width: float = 1500.0) -> np.ndarray:
    """긴 신호용 부드러운 FFT 저역통과 (축 0)."""
    n = x.shape[0]
    f = np.fft.rfftfreq(n, 1 / SR)
    g = np.clip(1 - (f - fc) / width, 0, 1)
    return np.fft.irfft(np.fft.rfft(x, axis=0) * (g[:, None] if x.ndim == 2 else g), n=n, axis=0)


def fades(x: np.ndarray, fin: float = 0.003, fout: float = 0.012) -> np.ndarray:
    x = x.copy()
    a, b = max(1, int(fin * SR)), max(1, int(fout * SR))
    x[:a] *= np.linspace(0, 1, a)[:, None] if x.ndim == 2 else np.linspace(0, 1, a)
    x[-b:] *= np.linspace(1, 0, b)[:, None] if x.ndim == 2 else np.linspace(1, 0, b)
    return x


def normalize(x: np.ndarray, peak: float = PEAK) -> np.ndarray:
    m = float(np.max(np.abs(x))) or 1.0
    return x * (peak / m)


def stereo(x: np.ndarray, pan=0.0) -> np.ndarray:
    """모노 → 스테레오 (pan: -1 왼쪽 ~ +1 오른쪽, 배열이면 샘플별)."""
    p = (np.asarray(pan, float) + 1) * np.pi / 4
    return np.stack([x * np.cos(p), x * np.sin(p)], axis=1)


def write_wav(path: Path, x: np.ndarray) -> Path:
    if x.ndim == 1:
        x = stereo(x) * np.sqrt(2)
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(x, -1, 1) * 32767).round().astype("<i2")
    tmp = path.with_suffix(".tmp.wav")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    tmp.replace(path)
    return path


def read_wav(path: Path) -> np.ndarray:
    """48kHz 스테레오 float(-1~1). 형식이 다르면(YuE 44.1kHz·32bit float 등) ffmpeg 로 변환해 읽는다."""
    try:
        with wave.open(str(path)) as w:
            ok = w.getframerate() == SR and w.getsampwidth() == 2 and w.getnchannels() in (1, 2)
            if ok:
                ch = w.getnchannels()
                a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
                a = a.reshape(-1, ch)
                return np.repeat(a, 2, axis=1) if ch == 1 else a
    except (wave.Error, EOFError):
        pass
    from stats_longform.common import ffmpeg_bin
    r = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"오디오를 읽지 못함: {path} {r.stderr[-300:]!r}")
    return np.frombuffer(r.stdout, dtype="<f4").reshape(-1, 2).copy()


# --------------------------------------------------------------------- 효과음 (UI · 전환)
def sfx_whoosh() -> np.ndarray:
    """부드러운 바람 '쉭' 0.25s: 핑크 노이즈 + 저역통과 컷오프 스윕(낮→높→낮) + 왼→오 패닝."""
    t = _t(0.25)
    n = np.cumsum(_rng(11).standard_normal(len(t)))       # 브라운 → 고역통과로 핑크에 가깝게
    n = onepole_hp(n / (np.max(np.abs(n)) or 1), 120)
    u = t / t[-1]
    fc = 600 + 5200 * np.sin(np.pi * u) ** 2
    x = onepole_lp(onepole_lp(n, fc), fc)
    env = np.sin(np.pi * np.clip(u / 0.55, 0, 1) / 2) ** 2 * np.clip((1 - u) / 0.45, 0, 1) ** 1.5
    return fades(normalize(stereo(x * env, pan=-0.6 + 1.2 * u)), 0.004, 0.02)


def sfx_pop() -> np.ndarray:
    """'톡' 0.12s: 900→360Hz 로 떨어지는 사인 + 아주 짧은 클릭."""
    t = _t(0.12)
    f = 360 + 540 * np.exp(-45 * t)
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) * np.exp(-34 * t) + 0.25 * np.sin(2 * ph) * np.exp(-60 * t)
    click = _rng(5).standard_normal(len(t)) * np.exp(-t / 0.0015) * 0.35
    return fades(normalize(stereo(x + onepole_hp(click, 2500))), 0.002, 0.015)


def sfx_ding() -> np.ndarray:
    """맑은 차임 0.35s: G6 + D7 + G7 배음, 빠른 감쇠."""
    t = _t(0.35)
    x = (np.sin(2 * np.pi * 1568 * t) * np.exp(-11 * t)
         + 0.45 * np.sin(2 * np.pi * 2349.3 * t) * np.exp(-15 * t)
         + 0.18 * np.sin(2 * np.pi * 3136 * t + 0.3) * np.exp(-22 * t)
         + 0.10 * np.sin(2 * np.pi * 4186 * t) * np.exp(-30 * t))
    return fades(normalize(stereo(x)), 0.003, 0.04)


def sfx_alert_low() -> np.ndarray:
    """경고 '뚜둥' 0.2s: 낮은 두 음(233→196Hz) 부드러운 사각파(홀수 배음 3개)."""
    t = _t(0.2)
    x = np.zeros_like(t)
    for st, dur, f in ((0.0, 0.085, 233.1), (0.1, 0.1, 196.0)):
        m = (t >= st) & (t < st + dur)
        tt = t[m] - st
        w = sum(np.sin(2 * np.pi * f * k * tt) / k for k in (1, 3, 5))
        env = np.minimum(1, tt / 0.006) * np.minimum(1, (dur - tt) / 0.02) * np.exp(-6 * tt)
        x[m] += w * env
    return fades(normalize(stereo(onepole_lp(x, 2200))), 0.002, 0.01)


# --------------------------------------------------------------------- 효과음 (product_short 실사용 sfx_profile)
def sfx_spray() -> np.ndarray:
    """분무 '칙' 0.45s: 고역 노이즈, 빠른 어택 + 짧은 지속 + 꼬리."""
    t = _t(0.45)
    x = bandpass(_rng(21).standard_normal(len(t)), 2500, 9000)
    env = np.minimum(1, t / 0.012) * np.where(t < 0.25, 1.0, np.exp(-(t - 0.25) / 0.06))
    return fades(normalize(stereo(x * env * (1 + 0.15 * np.sin(2 * np.pi * 37 * t)))), 0.002, 0.03)


def sfx_wipe() -> np.ndarray:
    """닦기 '쓱' 0.5s: 중역 노이즈, 대역이 위로 스윕, 거친 질감, 왼→오."""
    t = _t(0.5)
    u = t / t[-1]
    rough = 1 + 0.35 * onepole_lp(_rng(32).standard_normal(len(t)), 40) * 8
    x = onepole_lp(onepole_hp(_rng(31).standard_normal(len(t)), 700 + 900 * u), 2200 + 2600 * u)
    env = np.sin(np.pi * u) ** 1.2
    return fades(normalize(stereo(x * env * np.clip(rough, 0.3, 1.8), pan=-0.5 + u)), 0.004, 0.03)


def sfx_boil() -> np.ndarray:
    """끓는 '보글보글' 1.2s: 무작위 거품(음높이가 올라가는 짧은 사인) + 낮은 웅웅거림."""
    t = _t(1.2)
    rng = _rng(41)
    x = 0.25 * onepole_lp(rng.standard_normal(len(t)), 220)
    for st in np.sort(rng.uniform(0.0, 1.12, 30)):
        d = rng.uniform(0.02, 0.045)
        f0 = rng.uniform(280, 620)
        i0, n = int(st * SR), int(d * SR)
        tt = np.arange(min(n, len(t) - i0)) / SR
        f = f0 * (1 + 1.6 * tt / d)
        x[i0:i0 + len(tt)] += rng.uniform(0.4, 1.0) * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * tt / d)
    env = np.minimum(1, t / 0.12) * np.minimum(1, (t[-1] - t) / 0.25)
    return fades(normalize(stereo(x * env, pan=0.25 * np.sin(2 * np.pi * 0.9 * t))), 0.01, 0.05)


def sfx_chop() -> np.ndarray:
    """도마 '탁' 0.15s: 낮은 쿵 + 칼날 클릭 + 나무 울림."""
    t = _t(0.15)
    thump = np.sin(2 * np.pi * (95 + 80 * np.exp(-60 * t)) * t) * np.exp(-38 * t)
    click = onepole_hp(_rng(51).standard_normal(len(t)), 3000) * np.exp(-t / 0.0025)
    wood = np.sin(2 * np.pi * 720 * t) * np.exp(-70 * t) * 0.5 + np.sin(2 * np.pi * 1130 * t) * np.exp(-90 * t) * 0.3
    return fades(normalize(stereo(thump + 0.6 * click + wood)), 0.001, 0.02)


def sfx_kitchen_snap() -> np.ndarray:
    """(Phase 72) 주방 '스윽-착' 0.18s: 플라스틱 슬라이드 마찰(짧은 노이즈 스윕) + 자석이 붙는 단단한 클릭.
    실사진 포커스 컷 전환용 — snap 보다 살짝 길고 부드러워 쿠팡 제품 쇼츠 리듬에 맞는다."""
    t = _t(0.18)
    u = t / t[-1]
    slide = onepole_lp(onepole_hp(_rng(61).standard_normal(len(t)), 1800 + 2200 * u), 6500)
    slide *= np.where(t < 0.11, np.sin(np.pi * np.clip(t / 0.11, 0, 1)) ** 1.5, 0.0) * 0.45
    tc = np.clip(t - 0.105, 0, None)
    on = (t >= 0.105).astype(float)
    click = onepole_hp(_rng(62).standard_normal(len(t)), 3200) * np.exp(-tc / 0.002) * on
    body = (np.sin(2 * np.pi * 1450 * tc) * np.exp(-70 * tc) * 0.55
            + np.sin(2 * np.pi * 260 * tc) * np.exp(-45 * tc) * 0.5) * on
    return fades(normalize(stereo(slide + 0.8 * click + body, pan=-0.35 + 0.5 * u)), 0.002, 0.02)


def sfx_fabric_soft() -> np.ndarray:
    """(Phase 73) 패브릭 '포슥' 0.32s: 담요·이불을 쓸어 넘기는 부드러운 마찰 — 저역 위주 노이즈 스윕,
    느린 어택, 클릭 없음. 홈·침구 쇼츠의 컷 전환용 (kitchen_snap 보다 훨씬 부드럽다)."""
    t = _t(0.32)
    u = t / t[-1]
    x = onepole_lp(onepole_hp(_rng(71).standard_normal(len(t)), 250 + 350 * u), 1800 + 1400 * np.sin(np.pi * u))
    grain = np.clip(1 + 0.25 * onepole_lp(_rng(72).standard_normal(len(t)), 60) * 8, 0.5, 1.5)
    env = np.sin(np.pi * np.clip(u * 1.1, 0, 1)) ** 2
    return fades(normalize(stereo(x * env * grain, pan=0.4 - 0.8 * u)), 0.01, 0.06)


SFX = {"whoosh": sfx_whoosh, "pop": sfx_pop, "ding": sfx_ding, "alert_low": sfx_alert_low,
       "spray": sfx_spray, "wipe": sfx_wipe, "boil": sfx_boil, "chop": sfx_chop, "kitchen_snap": sfx_kitchen_snap,
       "fabric_soft": sfx_fabric_soft}
LENGTH = {"whoosh": 0.25, "pop": 0.12, "ding": 0.35, "alert_low": 0.2,
          "spray": 0.45, "wipe": 0.5, "boil": 1.2, "chop": 0.15, "kitchen_snap": 0.18, "fabric_soft": 0.32}
PROFILES = ("spray", "wipe", "boil", "chop")          # product_short 주문서 sfx_profile (+ "none")


# --------------------------------------------------------------------- BGM
def _midi(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def make_bgm(bpm: float = 72, bars: int = 8, seed: int = 1204) -> np.ndarray:
    """잔잔한 로파이/앰비언트 코드 루프 (드럼 없음). 마지막 꼬리를 앞에 겹쳐 이음매 없이 반복된다."""
    rng = _rng(seed)
    beat = 60 / bpm
    L = int(round(bars * 4 * beat * SR))
    tail = int(3.0 * SR)
    buf = np.zeros((L + tail, 2))
    chords = [(41, (53, 57, 60, 64)), (40, (52, 55, 59, 62)), (38, (50, 53, 57, 60)), (36, (48, 52, 55, 59))]
    per = bars // len(chords)                     # 코드당 마디 수

    def add(x: np.ndarray, start: float, pan: float) -> None:
        i = int(start * SR)
        buf[i:i + len(x)] += stereo(x, pan)[: len(buf) - i]

    for ci, (root, notes) in enumerate(chords):
        c0 = ci * per * 4 * beat
        clen = per * 4 * beat
        # 패드: 음마다 살짝 어긋난 3성부 + 느린 어택·릴리스
        t = _t(clen + 1.6)
        env = np.minimum(1, t / 0.9) * np.clip((clen + 1.6 - t) / 1.6, 0, 1)
        for k, m in enumerate(notes):
            for det, pan in ((-0.07, -0.5), (0.0, 0.0), (0.07, 0.5)):
                f = _midi(m + det)
                x = np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) + 0.18 * np.sin(4 * np.pi * f * t)
                add(0.05 * x * env * (1 + 0.1 * np.sin(2 * np.pi * 0.2 * t + k)), c0, pan * (0.4 + 0.15 * k))
        # 베이스: 반 마디마다 근음
        for h in range(per * 2):
            t = _t(2 * beat + 0.5)
            x = np.sin(2 * np.pi * _midi(root) * t) * np.minimum(1, t / 0.03) * np.exp(-1.1 * t)
            add(0.16 * fades(x, 0.003, 0.4), c0 + h * 2 * beat, 0.0)
        # 일렉트릭 피아노 아르페지오 (8분음표, 가끔 쉼)
        pattern = [0, 2, 1, 3, 2, 1, 3, 2]
        for j in range(per * 8):
            if rng.random() < 0.22:
                continue
            m = notes[pattern[j % 8]] + 12
            f = _midi(m)
            t = _t(1.4)
            mod = 1.1 * np.exp(-4 * t) * np.sin(2 * np.pi * f * t)
            x = np.sin(2 * np.pi * f * t + mod) * np.exp(-2.6 * t) * np.minimum(1, t / 0.004)
            add(rng.uniform(0.06, 0.10) * fades(x, 0.002, 0.3), c0 + j * beat / 2 + rng.uniform(0, 0.012),
                rng.uniform(-0.45, 0.45))
    buf[:tail] += buf[L:]                         # 루프 이음매: 꼬리를 앞에 겹친다
    out = fft_lowpass(buf[:L], 5200, 2500)        # 부드럽게 (로파이)
    # 아주 옅은 바이닐 잡음
    out += 0.0025 * stereo(onepole_lp(rng.standard_normal(L), 3000))
    return normalize(out, BGM_PEAK)


# --------------------------------------------------------------------- 생성
def generate(force: bool = False, log=print) -> dict[str, Path]:
    """없는 파일만 만든다. force 면 기존 파일을 assets/_audio_backup/ 에 옮겨 두고 다시 만든다."""
    out = {}
    targets = [(SFX_DIR / f"{k}.wav", fn) for k, fn in SFX.items()] + [(BGM_DEFAULT, make_bgm)]
    for path, fn in targets:
        if path.exists() and not force:
            out[path.stem] = path
            continue
        if path.exists():
            bk = ROOT / "assets" / "_audio_backup" / path.parent.name / path.name
            bk.parent.mkdir(parents=True, exist_ok=True)
            if not bk.exists():
                shutil.copyfile(path, bk)
        out[path.stem] = write_wav(path, fn())
        log(f"[audio_kit] 생성 {path.relative_to(ROOT)}")
    return out


def ensure(kind: str) -> Path:
    """assets/sfx/<kind>.wav (없으면 합성)."""
    p = SFX_DIR / f"{kind}.wav"
    if not p.exists():
        if kind not in SFX:
            raise ValueError(f"알 수 없는 효과음: {kind}")
        write_wav(p, SFX[kind]())
    return p


def bgm_path(name: str | None = None) -> Path:
    """BGM 파일: 이름(assets/bgm/<name>.wav 또는 경로)이 있으면 그것, 없으면 calm_econ_loop.wav (없으면 생성)."""
    if name:
        p = Path(name)
        for c in (p, BGM_DIR / p, BGM_DIR / f"{name}.wav", ROOT / p):
            if c.is_file():
                return c
    if not BGM_DEFAULT.exists():
        write_wav(BGM_DEFAULT, make_bgm())
    return BGM_DEFAULT


# --------------------------------------------------------------------- 믹스 도우미
def db(x: float) -> float:
    return 20 * np.log10(max(float(x), 1e-9))


def frame_rms(x: np.ndarray, hop: int = 480) -> np.ndarray:
    m = x.mean(axis=1) if x.ndim == 2 else x
    n = len(m) // hop
    return np.sqrt((m[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)


def speech_rms(x: np.ndarray) -> float:
    """말소리 구간(최대 대비 -30dB 이상 프레임)의 평균 RMS."""
    r = frame_rms(x)
    act = r[r > r.max() * 10 ** (-30 / 20)]
    return float(np.sqrt((act ** 2).mean())) if len(act) else 0.0


def duck_gain(voice: np.ndarray, n: int, under: float, open_: float, attack: float = 0.06,
              release: float = 0.45, hold: float = 0.15) -> np.ndarray:
    """내레이션이 있을 때 under, 쉴 때 open_ 인 샘플별 게인 (10ms 프레임, 어택·릴리스 평활)."""
    hop = 480
    r = frame_rms(voice, hop)
    act = r > r.max() * 10 ** (-32 / 20)
    hf = int(hold / 0.01)                          # 말끝 직후 바로 올라오지 않게 잠깐 유지
    act = np.convolve(act.astype(float), np.ones(2 * hf + 1), "same") > 0
    tgt = np.where(act, under, open_)
    g = np.empty_like(tgt)
    s = open_
    ka, kr = 1 - np.exp(-0.01 / attack), 1 - np.exp(-0.01 / release)
    for i, v in enumerate(tgt):
        s += (ka if v < s else kr) * (v - s)
        g[i] = s
    fr = np.arange(len(g)) * hop + hop / 2
    return np.interp(np.arange(n), fr, g)


def loop_to(x: np.ndarray, n: int, xfade: float = 0.5) -> np.ndarray:
    """n 샘플까지 반복 (외부 BGM 이 이음매 없는 루프가 아니어도 xfade 초로 겹쳐 잇는다)."""
    if len(x) >= n:
        return x[:n].copy()
    k = min(int(xfade * SR), len(x) // 4)
    out = x.copy()
    ramp = np.linspace(0, 1, k)[:, None] if k else None
    while len(out) < n:
        if k:
            out[-k:] = out[-k:] * (1 - ramp) + x[:k] * ramp
            out = np.concatenate([out, x[k:]])
        else:
            out = np.concatenate([out, x])
    return out[:n]


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    for k, p in generate(ap.parse_args().force).items():
        a = read_wav(p)
        print(f"{k:10s} {len(a) / SR:6.2f}s  peak {db(np.abs(a).max()):6.1f} dBFS  {p.relative_to(ROOT)}")
