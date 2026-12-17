"""Cozy Block Lofi — 저작권 걱정 없는 로파이 재즈 BGM 생성기 (numpy + ffmpeg 만 사용).

모든 소리를 코드로 직접 합성한다 (샘플·사운드폰트·외부 음원 0개 → 100% 자작 음원).
  - 따뜻한 일렉트릭 피아노(FM 로즈) 재즈 코드: ii-V-I, maj9/m9/13 루트리스 보이싱, 테이프 wow
  - 부드러운 베이스, 붐뱁 드럼(스윙), 가끔 멜로디
  - 앰비언스: 빗소리 + 모닥불 타닥임 + LP 바이닐 노이즈
  - 2~3분마다 조성·진행·리듬이 바뀌는 구간(챕터) → 유튜브 챕터 타임스탬프 txt 같이 출력
  - 루프 안전: 마지막 구간의 잔향을 파일 맨 앞에 감아 넣어 파일 끝→처음이 끊김 없이 이어진다

사용 예
  python make_lofi_bgm.py --minutes 3 --seed 7                    # 테스트 3분
  python make_lofi_bgm.py --minutes 30 --rain 1.2 --fire 0.8       # 롱폼 30분
  python make_lofi_bgm.py --minutes 20 --no-drums --wav            # 드럼 없는 수면용 + WAV 보관
  python make_lofi_bgm.py --minutes 15 --preset stargaze_piano     # 별자리 다락방: 여백 많은 피아노·오르골 + 장작 + 밤공기 (Phase 87)
  python make_lofi_bgm.py --minutes 12 --preset rain_attic_sleep   # 시안 A 「비 오는 다락방 창가」 수면용: 64 BPM·드럼 없음·빗소리 중심 (8시간 루프 마스터)

긴 루프(8분 이상)는 `seg_scale_for()` 가 한 구간(조·코드 진행)을 1.5~2배로 늘려
2~3분마다 조가 바뀌는 잦은 전환을 줄인다 — 8~12분 마스터를 `-stream_loop` 로 8시간에 이어 붙여도
같은 진행이 반복될 뿐 이음매가 생기지 않는다(파일 자체가 루프 안전하게 만들어짐).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

SR = 44100
HERE = Path(__file__).resolve().parent
TAIL = 8.0  # 구간 경계를 넘어 울리는 소리(잔향) 버퍼 길이(초)

# ---------------------------------------------------------------- 프리셋 (Phase 87)
DEFAULTS = dict(rain=1.0, fire=1.0, vinyl=1.0, night=0.0, music=1.0, drums=1.0, bpm=74.0, no_drums=False, style="lofi", lufs=-16.0)
PRESETS = {
    # 마인크래프트 C418 느낌: 빗소리 없음, 드럼 없음, 여백 많은 피아노·오르골 + 아주 낮은 장작 + 은은한 귀뚜라미·바람
    "stargaze_piano": dict(rain=0.0, fire=0.45, vinyl=0.0, night=1.0, music=0.9, bpm=58.0, no_drums=True, style="music_box", lufs=-20.0),
    # 숲길 산책용: 따뜻한 로즈 피아노 + 부드러운 붐뱁 드럼, 약한 빗소리·밤공기·장작 조금 (2026-12-15 #323 비교 샘플)
    "forest_lofi": dict(rain=0.3, fire=0.15, vinyl=0.25, night=0.6, music=1.0, drums=0.7, bpm=78.0, no_drums=False, style="lofi", lufs=-16.0),
    # 시안 A 「비 오는 다락방 창가」(8시간 수면) — 2026-12-18 코지 로파이 벤치마크 A안.
    # 수면 표준 60~70 BPM의 아래쪽, 드럼 없음, 소리의 주인공은 빗소리(1.4). 장작은 세게 타지 않고(0.5),
    # 바이닐·밤공기는 아주 얇게, 음악은 빗소리 뒤로 물러난다(0.85). 수면은 더 조용히 −18 LUFS.
    "rain_attic_sleep": dict(rain=1.4, fire=0.5, vinyl=0.30, night=0.25, music=0.85, drums=0.0, bpm=64.0, no_drums=True, style="lofi", lufs=-18.0),
}


def resolve_settings(a) -> dict:
    """CLI 에서 직접 준 값 > 프리셋 > 기본값"""
    base = dict(DEFAULTS)
    if a.preset:
        if a.preset not in PRESETS:
            sys.exit(f"알 수 없는 --preset {a.preset} (가능: {', '.join(PRESETS)})")
        base.update(PRESETS[a.preset])
    for k in DEFAULTS:
        v = getattr(a, k, None)
        if v is not None and v is not False:
            base[k] = v
    return base


# ---------------------------------------------------------------- 화성
QUAL = {
    "maj7": [0, 4, 7, 11], "maj9": [0, 4, 7, 11, 14], "69": [0, 4, 7, 9, 14],
    "m7": [0, 3, 7, 10], "m9": [0, 3, 7, 10, 14], "m11": [0, 3, 7, 10, 14, 17],
    "7": [0, 4, 7, 10], "9": [0, 4, 7, 10, 14], "13": [0, 4, 10, 14, 21], "7b9": [0, 4, 7, 10, 13],
}
# (근음 반음 거리, 화음) — 한 마디에 한 화음
PROGS = {
    "ii-V-I-vi": [(2, "m9"), (7, "13"), (0, "maj9"), (9, "m7")],
    "I-vi-ii-V": [(0, "maj7"), (9, "m9"), (2, "m7"), (7, "9")],
    "IV-iii-ii-I": [(5, "maj9"), (4, "m7"), (2, "m9"), (0, "maj7")],
    "vi-IV-I-V": [(9, "m9"), (5, "maj7"), (0, "maj9"), (7, "13")],
    "dreamy I-IV": [(0, "maj9"), (0, "69"), (5, "maj9"), (5, "maj7")],
    "turnaround": [(2, "m9"), (7, "7b9"), (0, "maj9"), (9, "7")],
    "plagal": [(5, "maj9"), (5, "m9"), (0, "maj9"), (0, "69")],
}
KEYS = {"F": 5, "Eb": 3, "Ab": 8, "C": 0, "D": 2, "Bb": 10, "G": 7, "Db": 1}
TITLES = ["Lantern Light", "Spruce & Rain", "Campfire Hum", "Warm Cocoa", "Pine Window", "Night Cabin",
          "Ember Glow", "Soft Snowfall", "Mossy Path", "Quiet Hearth", "Firefly Porch", "Midnight Kettle",
          "Chimney Smoke", "Woolen Socks", "Rainy Loft", "Sleepy Oak"]


@dataclass
class Segment:
    start: int          # 시작 마디
    bars: int
    key: str
    prog: str
    comp: str           # pad | push | rhythm
    drums: str | None   # 드럼 패턴 이름 또는 None
    bass: bool
    melody: float       # 마디당 멜로디 확률
    title: str = ""


@dataclass
class Song:
    bpm: float
    bars: int
    segments: list[Segment]
    events: list[dict] = field(default_factory=list)
    style: str = "lofi"  # lofi | music_box

    @property
    def beat(self) -> float:
        return 60.0 / self.bpm

    @property
    def bar(self) -> float:
        return 4 * self.beat


def seg_scale_for(minutes: float) -> float:
    """긴 루프일수록 한 구간(조·코드 진행)을 길게: 8~12분 마스터에서 2~3분마다 조가 바뀌지 않게 한다."""
    if minutes >= 20.0:
        return 2.0
    if minutes >= 8.0:
        return 1.5
    return 1.0


def plan_song(minutes: float, bpm: float, rng: np.random.Generator, drums_on: bool, style: str = "lofi",
              seg_scale: float | None = None) -> Song:
    bar_s = 240.0 / bpm
    bars = max(8, int(round(minutes * 60 / bar_s / 4)) * 4)
    sc = seg_scale_for(minutes) if seg_scale is None else float(seg_scale)
    segs: list[Segment] = []
    titles = list(rng.permutation(TITLES))
    key = str(rng.choice(["F", "Eb", "Ab"]))
    segs.append(Segment(0, min(8, bars), key, "dreamy I-IV", "pad", None, False, 0.0, "Intro · " + titles[0]))
    b = segs[0].bars
    n = 1
    while b < bars:
        ambient = n % 4 == 0
        base = 16 if ambient else int(rng.choice([32, 32, 40, 48]))
        length = max(8, int(round(base * sc / 8)) * 8)   # 8마디 배수 — 컷이 마디 경계에 떨어지게
        length = min(length, bars - b)
        if bars - (b + length) < 8:  # 끝에 짧은 자투리가 남지 않게 흡수
            length = bars - b
        key = str(rng.choice([k for k in KEYS if k != key]))
        prog = str(rng.choice([p for p in PROGS if p != segs[-1].prog]))
        segs.append(Segment(
            b, length, key, prog,
            comp="pad" if ambient else str(rng.choice(["push", "rhythm", "push", "pad"])),
            drums=None if (ambient or not drums_on) else str(rng.choice(["boom", "lazy", "bounce"])),
            bass=not ambient, melody=0.45 if ambient else float(rng.choice([0.0, 0.25, 0.4])),
            title=titles[n % len(titles)],
        ))
        b += length
        n += 1
    song = Song(bpm, bars, segs, style=style)
    song.events = make_events(song, rng)
    return song


def voicing(root_pc: int, qual: str, prev: list[int] | None) -> list[int]:
    iv = QUAL[qual]
    pcs = [(root_pc + i) % 12 for i in (iv[1:] if len(iv) >= 5 else iv)]  # 5음 이상이면 루트리스
    center = (sum(prev) / len(prev)) if prev else 62.0
    notes = []
    for pc in pcs:
        v = pc + 12 * round((center - pc) / 12)
        while v < 52:
            v += 12
        while v > 76:
            v -= 12
        notes.append(v)
    notes = sorted(set(notes))
    return notes


def make_events(song: Song, rng: np.random.Generator) -> list[dict]:
    ev: list[dict] = []
    beat, bar = song.beat, song.bar
    swing = 0.09 * beat  # 8분음 뒷박을 살짝 늦게
    prev = None
    for seg in song.segments:
        key_pc = KEYS[seg.key]
        prog = PROGS[seg.prog]
        for i in range(seg.bars):
            bi = seg.start + i
            T = bi * bar
            r, q = prog[i % len(prog)]
            root = (key_pc + r) % 12
            notes = voicing(root, q, prev)
            prev = notes
            last_bar_of_song = bi == song.bars - 1
            if song.style == "music_box":
                sparse_bar(ev, song, seg, i, bi, T, notes, key_pc, rng)
                continue

            def chord(t, dur, vel, top_only=False):
                ns = notes[-2:] if top_only else notes
                strum = rng.uniform(0.008, 0.022)
                for k, m in enumerate(ns):
                    ev.append(dict(kind="ep", t=t + k * strum + rng.normal(0, 0.004), midi=m,
                                   dur=dur, vel=vel * rng.uniform(0.85, 1.05), pan=rng.uniform(-0.25, 0.25)))

            # --- 컴핑
            if seg.comp == "pad" or i == 0:
                chord(T, bar * 0.98, rng.uniform(0.55, 0.68))
            elif seg.comp == "push":
                chord(T - 0.5 * beat + swing, bar * 0.95, rng.uniform(0.58, 0.7))
                if rng.random() < 0.6:
                    chord(T + 2.5 * beat + swing, beat * 1.2, 0.35, top_only=True)
            else:  # rhythm
                chord(T, 1.4 * beat, 0.62)
                chord(T + 1.5 * beat + swing, beat, 0.42)
                chord(T + 3 * beat, beat * 1.05, 0.5)

            # --- 베이스
            if seg.bass and not last_bar_of_song:
                bass_root = 36 + (root - 36) % 12
                ev.append(dict(kind="bass", t=T, midi=bass_root, dur=1.8 * beat, vel=0.9))
                second = bass_root + (7 if rng.random() < 0.4 else 0)
                if second > 47:
                    second -= 12
                ev.append(dict(kind="bass", t=T + 2.5 * beat + swing, midi=second, dur=1.2 * beat, vel=0.7))

            # --- 드럼 (구간 첫 마디는 숨 고르기, 곡 마지막 4마디는 빠짐 → 루프 시 인트로와 자연스럽게 연결)
            if seg.drums and i > 0 and bi < song.bars - 4:
                fill = (i % 8 == 7)
                ev += drum_bar(seg.drums, T, beat, swing, rng, fill)

            # --- 멜로디
            if seg.melody and rng.random() < seg.melody and i > 0:
                scale = [(key_pc + s) % 12 for s in (0, 2, 4, 7, 9)]
                pool = sorted({p for p in ((root + x) % 12 for x in QUAL[q]) if p in scale} or set(scale))
                for _ in range(int(rng.integers(1, 4))):
                    pc = int(rng.choice(pool))
                    m = 72 + (pc - 72) % 12 + (12 if rng.random() < 0.2 else 0)
                    pos = float(rng.choice([0.5, 1.5, 2, 2.5, 3.5])) * beat + swing
                    ev.append(dict(kind="ep", t=T + pos, midi=m, dur=rng.uniform(0.8, 1.6) * beat,
                                   vel=rng.uniform(0.3, 0.42), pan=rng.uniform(-0.35, 0.35)))
    ev.sort(key=lambda e: e["t"])
    return [e for e in ev if e["t"] >= 0]


def sparse_bar(ev: list, song: Song, seg: Segment, i: int, bi: int, T: float, notes: list[int], key_pc: int,
               rng: np.random.Generator) -> None:
    """C418 풍: 한 마디에 음 0~3개, 긴 여백. 4마디마다 같은 모티프를 되풀이해 '반복되는 멜로디'가 귀에 남게 한다."""
    beat = song.beat
    penta = [(key_pc + x) % 12 for x in (0, 2, 4, 7, 9)]

    def pitch(idx: int, octave_hi: bool = False) -> int:
        pc = penta[idx % 5]
        m = 67 + (pc - 67) % 12 + 12 * (idx // 5)
        return m + (12 if octave_hi else 0)

    last_bar = bi == song.bars - 1
    if i % 2 == 0 and not last_bar:  # 낮은 화음 한 음 (오래 울림)
        ev.append(dict(kind="pn", t=T + rng.normal(0, 0.01), midi=notes[0] - 12, dur=3.2 * beat, vel=rng.uniform(0.34, 0.46), pan=-0.15))
    if bi % 4 == 0:  # 모티프: 구간별 고정 (seg.start 로 시드) — 되풀이
        mr = np.random.default_rng(seg.start * 31 + 7)
        pos = [0.0, 1.5, 2.5, 3.0][: int(mr.integers(3, 5))]
        for k, ps in enumerate(pos):
            ev.append(dict(kind="mb" if k == 0 else "pn", t=T + ps * beat + rng.normal(0, 0.012), midi=pitch(int(mr.integers(0, 7))),
                           dur=rng.uniform(1.4, 2.4) * beat, vel=rng.uniform(0.42, 0.55), pan=rng.uniform(-0.3, 0.3)))
        return
    if rng.random() < 0.3 or last_bar:  # 쉬는 마디
        return
    for _ in range(int(rng.integers(1, 3))):
        ps = float(rng.choice([0.5, 1.0, 2.0, 2.5, 3.0]))
        hi = rng.random() < 0.3
        ev.append(dict(kind="mb" if hi else "pn", t=T + ps * beat + rng.normal(0, 0.015), midi=pitch(int(rng.integers(0, 8)), hi),
                       dur=rng.uniform(1.6, 3.0) * beat, vel=rng.uniform(0.3, 0.45), pan=rng.uniform(-0.4, 0.4)))


def drum_bar(pattern: str, T: float, beat: float, swing: float, rng, fill: bool) -> list[dict]:
    def at(pos):  # pos 는 박 단위. x.5 뒷박은 스윙
        frac = pos % 1
        return T + pos * beat + (swing if abs(frac - 0.5) < 1e-6 else 0) + rng.normal(0, 0.006)

    kicks = {"boom": [0, 1.5, 2.5], "lazy": [0, 2.75], "bounce": [0, 0.75, 2.5]}[pattern]
    snares = [2] if pattern == "lazy" else [1, 3]
    ev = [dict(kind="kick", t=at(p), vel=rng.uniform(0.8, 1.0)) for p in kicks]
    ev += [dict(kind="snare", t=at(p), vel=rng.uniform(0.75, 0.95)) for p in snares]
    for k in range(8):
        p = k * 0.5
        if rng.random() < 0.08:
            continue
        ev.append(dict(kind="ohat" if (k == 7 and rng.random() < 0.3) else "hat", t=at(p),
                       vel=(0.55 if k % 2 == 0 else 0.35) * rng.uniform(0.8, 1.1)))
    if fill:
        ev += [dict(kind="snare", t=at(p), vel=rng.uniform(0.25, 0.4)) for p in (3.5, 3.75)]
    return ev


# ---------------------------------------------------------------- 신스
def mtof(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def smooth_mask(n: int, lo: float | None = None, hi: float | None = None, order: int = 2, tilt: float = 0.0):
    f = np.fft.rfftfreq(n, 1 / SR)
    g = np.ones_like(f)
    if hi:
        g /= np.sqrt(1 + (f / hi) ** (2 * order))
    if lo:
        with np.errstate(divide="ignore"):
            g /= np.sqrt(1 + (lo / np.maximum(f, 1e-3)) ** (2 * order))
    if tilt:
        g *= (np.maximum(f, 20) / 1000.0) ** tilt
    return g


def fft_filter(x: np.ndarray, **kw) -> np.ndarray:
    n = x.shape[0]
    X = np.fft.rfft(x, axis=0)
    g = smooth_mask(n, **kw)
    if x.ndim == 2:
        g = g[:, None]
    return np.fft.irfft(X * g, n=n, axis=0)


class Synth:
    def __init__(self, total_sec: float, seed: int):
        rng = np.random.default_rng(seed + 999)
        # 테이프 wow: 전체 길이에 정수 주기로 맞춰 루프 경계에서 위상이 이어지게
        self.wow_hz = max(1, round(0.31 * total_sec)) / total_sec
        self.wow_depth = 0.0022
        self.total = total_sec
        self.drums = self._make_drums(rng)
        self.drops = [self._drop(rng) for _ in range(8)]
        self.crackles = [self._crackle(rng) for _ in range(10)]
        self.pops = [self._pop(rng) for _ in range(4)]
        ir_n = int(2.4 * SR)
        t = np.arange(ir_n) / SR
        ir = rng.standard_normal((ir_n, 2)) * np.exp(-t / 0.42)[:, None]
        ir = fft_filter(ir, hi=4200, lo=180)
        ir[: int(0.012 * SR)] = 0  # 프리딜레이
        self.ir = ir / np.sqrt((ir ** 2).sum(axis=0, keepdims=True)) * 0.55

    # --- 로즈풍 FM 일렉트릭 피아노
    def ep(self, t0: float, midi: float, dur: float, vel: float) -> np.ndarray:
        f = mtof(midi) * (1 + np.random.default_rng(int(t0 * 1000) + int(midi)).normal(0, 0.0012))
        rel = 0.35
        n = int((dur + rel) * SR)
        t = np.arange(n) / SR
        w = 2 * np.pi * self.wow_hz
        ph = 2 * np.pi * f * (t - self.wow_depth / w * (np.cos(w * (t0 + t)) - np.cos(w * t0)))
        index = 1.5 * vel * np.exp(-t / 0.16) + 0.22
        car = np.sin(ph + index * np.sin(ph))
        tine = np.sin(ph * 7.0) * np.exp(-t / 0.025) * 0.10 * vel
        body = 0.18 * np.sin(2 * ph) * np.exp(-t / 0.4)
        decay = float(np.clip(1.8 * (220.0 / f) ** 0.35, 0.6, 3.2))
        env = (1 - np.exp(-t / 0.003)) * np.exp(-t / decay)
        env *= np.where(t > dur, np.exp(-(t - dur) / 0.11), 1.0)
        return (car + tine + body) * env * vel * 0.16

    # --- 부드러운 어쿠스틱 피아노풍 (사인 배음 + 약한 비조화, 긴 감쇠) — 잔향은 keys 버스에서
    def piano(self, midi: float, dur: float, vel: float) -> np.ndarray:
        f = mtof(midi)
        n = int((dur + 2.2) * SR)
        t = np.arange(n) / SR
        decay = float(np.clip(3.2 * (220.0 / f) ** 0.4, 1.2, 4.5))
        y = np.zeros(n)
        for k, a in enumerate((1.0, 0.5, 0.22, 0.12, 0.06), start=1):
            fk = f * k * (1 + 0.0004 * k * k)
            y += a * np.sin(2 * np.pi * fk * t) * np.exp(-t / (decay / (1 + 0.6 * (k - 1))))
        env = (1 - np.exp(-t / 0.006)) * np.where(t > dur + 1.4, np.exp(-(t - dur - 1.4) / 0.4), 1.0)
        return y * env * vel * 0.13

    # --- 오르골 (밝은 종 배음 비율, 빠른 감쇠)
    def musicbox(self, midi: float, dur: float, vel: float) -> np.ndarray:
        f = mtof(midi + 12)
        n = int((dur + 1.0) * SR)
        t = np.arange(n) / SR
        y = np.sin(2 * np.pi * f * t) * np.exp(-t / 0.9) + 0.35 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t / 0.25) \
            + 0.12 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t / 0.08)
        env = (1 - np.exp(-t / 0.002)) * np.where(t > dur + 0.5, np.exp(-(t - dur - 0.5) / 0.2), 1.0)
        return y * env * vel * 0.10

    def bass(self, midi: float, dur: float, vel: float) -> np.ndarray:
        f = mtof(midi)
        n = int((dur + 0.2) * SR)
        t = np.arange(n) / SR
        ph = 2 * np.pi * f * t
        y = np.sin(ph) + 0.22 * np.sin(2 * ph) + 0.06 * np.sin(3 * ph)
        env = (1 - np.exp(-t / 0.012)) * np.exp(-t / 1.1) * np.where(t > dur, np.exp(-(t - dur) / 0.06), 1.0)
        return np.tanh(1.4 * y) * env * vel * 0.22

    # --- 드럼 원샷 (미리 합성, 로파이 필터 + 비트 크러시)
    def _make_drums(self, rng) -> dict[str, list[np.ndarray]]:
        def crush(x, hold=3, bits=10):
            x = np.repeat(x[::hold], hold)[: len(x)]
            q = 2 ** (bits - 1)
            return np.round(x * q) / q

        out: dict[str, list[np.ndarray]] = {k: [] for k in ("kick", "snare", "hat", "ohat")}
        for _ in range(3):
            t = np.arange(int(0.45 * SR)) / SR
            fr = 48 + 70 * np.exp(-t / 0.035)
            k = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-t / 0.22)
            k[: int(0.003 * SR)] += rng.standard_normal(int(0.003 * SR)) * 0.3
            out["kick"].append(crush(fft_filter(np.tanh(1.6 * k), hi=3000)) * 0.9)

            t = np.arange(int(0.3 * SR)) / SR
            nz = fft_filter(rng.standard_normal(len(t)), lo=900, hi=6000) * np.exp(-t / 0.07)
            tone = np.sin(2 * np.pi * 185 * t) * np.exp(-t / 0.05) * 0.5
            out["snare"].append(crush(fft_filter(nz * 0.9 + tone, hi=5000)) * 0.55)

            t = np.arange(int(0.07 * SR)) / SR
            h = fft_filter(rng.standard_normal(len(t)), lo=6500, hi=11000) * np.exp(-t / 0.014)
            out["hat"].append(crush(h, hold=2) * 0.30)

            t = np.arange(int(0.35 * SR)) / SR
            h = fft_filter(rng.standard_normal(len(t)), lo=6000, hi=10500) * np.exp(-t / 0.11)
            out["ohat"].append(crush(h, hold=2) * 0.18)
        return out

    # --- 앰비언스 원샷
    def _drop(self, rng):
        t = np.arange(int(0.03 * SR)) / SR
        f = rng.uniform(1800, 4200)
        return (np.sin(2 * np.pi * f * t * (1 + 0.6 * t / 0.03)) * np.exp(-t / 0.006)
                + rng.standard_normal(len(t)) * np.exp(-t / 0.002) * 0.4) * 0.5

    def _crackle(self, rng):
        n = int(rng.uniform(0.002, 0.014) * SR)
        t = np.arange(n) / SR
        x = fft_filter(rng.standard_normal(n), lo=1200, hi=9000) * np.exp(-t / (t[-1] / 3 + 1e-4))
        return x / (np.abs(x).max() + 1e-9)

    def _pop(self, rng):
        n = int(0.06 * SR)
        t = np.arange(n) / SR
        x = fft_filter(rng.standard_normal(n), lo=300, hi=5000) * np.exp(-t / 0.012)
        return x / (np.abs(x).max() + 1e-9)


def add_mono(buf: np.ndarray, start: int, sig: np.ndarray, gain_l: float, gain_r: float) -> None:
    if start >= buf.shape[0] or start + len(sig) <= 0:
        return
    s0 = max(0, -start)
    end = min(buf.shape[0], start + len(sig))
    seg = sig[s0: s0 + end - max(start, 0)]
    buf[max(start, 0): end, 0] += seg * gain_l
    buf[max(start, 0): end, 1] += seg * gain_r


def pan_gains(p: float) -> tuple[float, float]:
    a = (p + 1) * math.pi / 4
    return math.cos(a) * 1.414, math.sin(a) * 1.414


def render_section(song: Song, syn: Synth, idx: int, sec_len: int, seed: int, mix: dict, ev_index) -> np.ndarray:
    """구간 idx 를 [s, s+sec_len+TAIL) 버퍼로 렌더 (뒷부분은 다음 구간에 겹쳐 더해진다)."""
    s = idx * sec_len
    n = sec_len + int(TAIL * SR)
    music = np.zeros((n, 2))
    keys = np.zeros((n, 2))  # 리버브·사이드체인 대상 (EP)
    drums = np.zeros((n, 2))
    kick_env = np.zeros(n)
    t_s, t_e = s / SR, (s + sec_len) / SR
    for e in ev_index(t_s, t_e):
        p = int(round(e["t"] * SR)) - s
        k = e["kind"]
        if k == "ep":
            add_mono(keys, p, syn.ep(e["t"], e["midi"], e["dur"], e["vel"]), *pan_gains(e["pan"]))
        elif k == "pn":
            add_mono(keys, p, syn.piano(e["midi"], e["dur"], e["vel"]), *pan_gains(e["pan"]))
        elif k == "mb":
            add_mono(keys, p, syn.musicbox(e["midi"], e["dur"], e["vel"]), *pan_gains(e["pan"]))
        elif k == "bass":
            add_mono(music, p, syn.bass(e["midi"], e["dur"], e["vel"]), 1.0, 1.0)
        else:
            var = syn.drums[k][hash((idx, p)) % len(syn.drums[k])]
            pan = {"hat": 0.25, "ohat": 0.3}.get(k, 0.0)
            add_mono(drums, p, var * e["vel"], *pan_gains(pan))
            if k == "kick" and 0 <= p < n:
                L = min(n - p, int(0.4 * SR))
                kick_env[p: p + L] = np.maximum(kick_env[p: p + L], np.exp(-np.arange(L) / (0.11 * SR)))
    # 잔향 (FFT 컨볼루션)
    wet = np.zeros_like(keys)
    m = n + syn.ir.shape[0]
    nfft = 1 << (m - 1).bit_length()
    for c in range(2):
        wet[:, c] = np.fft.irfft(np.fft.rfft(keys[:, c], nfft) * np.fft.rfft(syn.ir[:, c], nfft), nfft)[:n]
    duck = (1 - 0.18 * kick_env)[:, None]
    out = (keys * 0.85 + wet * (0.9 if song.style == 'music_box' else 0.5) + music) * duck * mix["music"] + drums * mix["drums"]
    out += ambience(syn, s, sec_len, n, song, seed + idx * 7919, mix)
    return out


def ambience(syn: Synth, s: int, sec_len: int, n: int, song: Song, seed: int, mix: dict) -> np.ndarray:
    rng = np.random.default_rng(seed)
    out = np.zeros((n, 2))
    F = int(0.5 * SR)  # 구간 경계 크로스페이드(등전력)
    L = sec_len + F
    t_abs = (s + np.arange(L)) / SR
    fade = np.ones(L)
    fade[:F] = np.sin(np.linspace(0, np.pi / 2, F))  # 앞 구간(첫 구간은 감긴 마지막 구간)의 페이드아웃과 겹침
    fade[-F:] = np.cos(np.linspace(0, np.pi / 2, F))
    total = song.bars * song.bar
    if mix["rain"] > 0:
        inten = 0.8 + 0.2 * np.sin(2 * np.pi * 3 * t_abs / total) + 0.1 * np.sin(2 * np.pi * 11 * t_abs / total)
        rain = fft_filter(rng.standard_normal((L, 2)), lo=350, hi=7000, tilt=-0.35)
        rain /= rain.std() + 1e-9
        out[:L] += rain * (0.045 * inten * fade)[:, None] * mix["rain"]
        for _ in range(rng.poisson(28 * sec_len / SR)):
            p = int(rng.integers(0, sec_len))
            d = syn.drops[int(rng.integers(len(syn.drops)))]
            add_mono(out, p, d * rng.uniform(0.005, 0.03) * mix["rain"], *pan_gains(rng.uniform(-0.9, 0.9)))
    if mix["fire"] > 0:
        rumble = fft_filter(rng.standard_normal((L, 2)), hi=220, lo=40)
        rumble /= rumble.std() + 1e-9
        out[:L] += rumble * (0.007 * fade)[:, None] * mix["fire"]
        rate = rng.uniform(3, 7)
        for _ in range(rng.poisson(rate * sec_len / SR)):
            p = int(rng.integers(0, sec_len))
            burst = int(rng.integers(1, 4))  # 타닥타닥 묶음
            for b in range(burst):
                c = syn.crackles[int(rng.integers(len(syn.crackles)))]
                add_mono(out, p + int(b * rng.uniform(0.01, 0.05) * SR), c * rng.exponential(0.035) * mix["fire"],
                         *pan_gains(rng.uniform(0.1, 0.6)))
        for _ in range(rng.poisson(0.15 * sec_len / SR)):
            pp = syn.pops[int(rng.integers(len(syn.pops)))]
            add_mono(out, int(rng.integers(0, sec_len)), pp * 0.07 * mix["fire"], *pan_gains(0.35))
    if mix.get("night", 0) > 0:  # 은은한 밤 공기: 느린 바람 + 멀리서 우는 귀뚜라미 무리
        wind = fft_filter(rng.standard_normal((L, 2)), lo=120, hi=700, tilt=-0.6)
        wind /= wind.std() + 1e-9
        gust = 0.65 + 0.35 * np.sin(2 * np.pi * 7 * t_abs / total + 1.3) * np.sin(2 * np.pi * 3 * t_abs / total)
        out[:L] += wind * (0.012 * gust * fade)[:, None] * mix["night"]
        for _ in range(rng.poisson(0.5 * sec_len / SR)):  # 귀뚜라미: 4.3kHz 짧은 3연타 묶음
            p = int(rng.integers(0, max(1, sec_len - SR)))
            fr = rng.uniform(4100, 4700)
            for b in range(int(rng.integers(4, 10))):
                tt = np.arange(int(0.07 * SR)) / SR
                chirp = np.sin(2 * np.pi * fr * tt) * np.sin(np.pi * tt / 0.07) ** 2 * (0.5 + 0.5 * np.sin(2 * np.pi * 90 * tt))
                add_mono(out, p + int(b * 0.2 * SR), chirp * 0.004 * mix["night"], *pan_gains(rng.uniform(-0.9, 0.9)))
    if mix["vinyl"] > 0:
        hiss = fft_filter(rng.standard_normal((L, 2)), lo=2500, hi=12000)
        hiss /= hiss.std() + 1e-9
        out[:L] += hiss * (0.0045 * fade)[:, None] * mix["vinyl"]
        for _ in range(rng.poisson(2.5 * sec_len / SR)):
            p = int(rng.integers(0, sec_len))
            click = np.array([1.0, -0.6, 0.25]) * rng.uniform(0.01, 0.06)
            add_mono(out, p, click * mix["vinyl"], 1.0, 1.0)
    return out


# ---------------------------------------------------------------- 출력
def ffmpeg_bin() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        sys.exit("ffmpeg 가 PATH 에 없습니다")
    return exe


def loudnorm_encode(wav: Path, out: Path, target_lufs: float, bitrate: str) -> dict:
    ff = ffmpeg_bin()
    p1 = subprocess.run([ff, "-hide_banner", "-i", str(wav), "-af",
                         f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, re.S)
    if not m:
        raise RuntimeError("loudnorm 측정 실패:\n" + p1.stderr[-800:])
    meas = json.loads(m.group(0))
    af = (f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:"
          f"measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true")
    codec = ["-c:a", "libmp3lame", "-b:a", bitrate] if out.suffix.lower() == ".mp3" else ["-c:a", "pcm_s16le"]
    subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav), "-af", af, "-ar", str(SR), *codec,
                    "-metadata", "title=Cozy Block Lofi", "-metadata", "comment=Procedurally synthesized, royalty-free",
                    str(out)], check=True)
    return meas


def fmt_ts(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60:02d}:{sec % 60:02d}"


def main() -> None:
    ap = argparse.ArgumentParser(description="Cozy lofi BGM generator")
    ap.add_argument("--minutes", type=float, default=3.0,
                    help="길이(분). 8시간 본편용은 8~12분 마스터를 만들어 -stream_loop 로 잇는다")
    ap.add_argument("--seg-scale", type=float, default=None,
                    help="한 구간(조·코드 진행) 길이 배율. 기본은 길이로 자동(8분↑ 1.5, 20분↑ 2.0)")
    ap.add_argument("--bpm", type=float, default=None)
    ap.add_argument("--preset", default=None, help=f"설정 묶음: {', '.join(PRESETS)}")
    ap.add_argument("--print-preset", default=None, metavar="NAME", help="프리셋 해석 결과를 JSON 으로 출력하고 종료 (합성 안 함)")
    ap.add_argument("--night", type=float, default=None, help="밤 공기(바람·귀뚜라미) 볼륨")
    ap.add_argument("--style", default=None, choices=["lofi", "music_box"])
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--out", type=Path, default=None, help="출력 .mp3 또는 .wav")
    ap.add_argument("--wav", action="store_true", help="중간 WAV 도 보관")
    ap.add_argument("--no-drums", action="store_true")
    ap.add_argument("--rain", type=float, default=None)
    ap.add_argument("--fire", type=float, default=None)
    ap.add_argument("--vinyl", type=float, default=None)
    ap.add_argument("--music", type=float, default=None)
    ap.add_argument("--drums", type=float, default=None)
    ap.add_argument("--lufs", type=float, default=None, help="목표 라우드니스 (배경음악 권장 -16)")
    ap.add_argument("--bitrate", default="192k")
    a = ap.parse_args()
    if a.print_preset:
        a.preset = a.print_preset
        print(json.dumps(resolve_settings(a), ensure_ascii=False))
        return
    cfg = resolve_settings(a)

    seed = a.seed if a.seed is not None else int(time.time()) % 100000
    rng = np.random.default_rng(seed)
    song = plan_song(a.minutes, cfg['bpm'], rng, drums_on=not cfg['no_drums'], style=cfg['style'],
                     seg_scale=a.seg_scale)
    sec_bars = 4  # song.bars 는 항상 4 의 배수
    sec_len = int(round(sec_bars * song.bar * SR))
    n_sec = song.bars // sec_bars
    total = n_sec * sec_len
    total_sec = total / SR
    mix = dict(rain=cfg['rain'], fire=cfg['fire'], vinyl=cfg['vinyl'], night=cfg['night'], music=cfg['music'], drums=cfg['drums'])
    a.lufs = cfg['lufs']

    out_dir = HERE / "out"
    out_dir.mkdir(exist_ok=True)
    out = a.out or out_dir / f"cozy_lofi_{int(round(total_sec / 60))}min_seed{seed}.mp3"
    out.parent.mkdir(parents=True, exist_ok=True)
    wav = out.with_name(out.stem + ".master.wav")

    print(f"[lofi] {total_sec / 60:.1f}분 · {song.bpm:.0f}BPM · {song.bars}마디 · 구간 {len(song.segments)}개 · "
          f"구간배율 {seg_scale_for(a.minutes) if a.seg_scale is None else a.seg_scale:g} · seed {seed}"
          f"{' · preset ' + a.preset if a.preset else ''}")
    syn = Synth(total_sec, seed)
    times = np.array([e["t"] for e in song.events])

    def ev_index(t0, t1):
        i0, i1 = np.searchsorted(times, [t0, t1])
        return song.events[i0:i1]

    def render(i):
        return render_section(song, syn, i, sec_len, seed, mix, ev_index)

    # 루프 안전: 마지막 구간이 파일 끝을 넘어 울리는 꼬리를 맨 앞에 감아 넣는다
    last = render(n_sec - 1)
    last_start = (n_sec - 1) * sec_len
    carry = np.zeros((int(TAIL * SR) + sec_len, 2))
    wrap = last[total - last_start:]
    carry[: len(wrap)] += wrap

    ff = ffmpeg_bin()
    # 프리롤: 곡의 마지막 3초를 먼저 흘려 필터·컴프레서 상태를 '루프 직전'과 똑같이 데운 뒤 잘라낸다
    pre = int(3 * SR)
    preroll = last[sec_len - pre: sec_len].copy()
    chain = (f"highpass=f=45,lowpass=f=7800,acompressor=threshold=-20dB:ratio=2.2:attack=25:release=300:makeup=1.5,"
             f"alimiter=limit=0.95:level=false,atrim=start_sample={pre},asetpts=PTS-STARTPTS")
    proc = subprocess.Popen([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2",
                             "-i", "-", "-af", chain, "-c:a", "pcm_s16le", str(wav)], stdin=subprocess.PIPE)
    gain = 0.75  # 리미터에 덜 기대도록 헤드룸
    proc.stdin.write(np.ascontiguousarray(preroll * gain, dtype="<f4").tobytes())
    t0 = time.time()
    peak = 0.0
    for i in range(n_sec):
        buf = last if i == n_sec - 1 else render(i)
        buf[: carry.shape[0]] += carry[: buf.shape[0]]
        take = sec_len
        chunk = buf[:take] * gain
        peak = max(peak, float(np.abs(chunk).max()))
        proc.stdin.write(np.ascontiguousarray(chunk, dtype="<f4").tobytes())
        carry = np.zeros_like(carry)
        rest = buf[take:]
        carry[: len(rest)] += rest[: carry.shape[0]]
        if i % 10 == 0 or i == n_sec - 1:
            done = (i + 1) / n_sec
            el = time.time() - t0
            print(f"\r[lofi] 합성 {done * 100:5.1f}%  ({el:.0f}s, 남은 약 {el / done - el:.0f}s)", end="", flush=True)
    proc.stdin.close()
    proc.wait()
    print(f"\n[lofi] 원본 피크 {peak:.2f} → 마스터 WAV {wav.name}")

    meas = loudnorm_encode(wav, out, a.lufs, a.bitrate)
    print(f"[lofi] 라우드니스 {meas['input_i']} LUFS → {a.lufs} LUFS 정규화, 출력 {out}")
    if not a.wav and out.suffix.lower() != ".wav":
        wav.unlink(missing_ok=True)

    chapters = [f"{fmt_ts(seg.start * song.bar)} {seg.title} ({seg.key} · {seg.prog})" for seg in song.segments]
    meta = dict(file=str(out), seed=seed, bpm=song.bpm, seconds=round(total_sec, 2), bars=song.bars,
                loudness_in=meas["input_i"], target_lufs=a.lufs, mix=mix,
                preset=a.preset, seg_scale=seg_scale_for(a.minutes) if a.seg_scale is None else a.seg_scale,
                loop_safe=True, loop_note="파일 끝→처음이 이어지도록 마지막 꼬리를 머리에 감고 마스터 필터를 미리 데움 — -stream_loop 반복 무이음새",
                segments=[dict(start=round(s.start * song.bar, 2), bars=s.bars, key=s.key, prog=s.prog, comp=s.comp,
                               drums=s.drums, title=s.title) for s in song.segments])
    out.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    out.with_suffix(".chapters.txt").write_text("\n".join(chapters) + "\n", encoding="utf-8")
    print("[lofi] 챕터:\n  " + "\n  ".join(chapters))
    print(f"[lofi] 완료 ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
