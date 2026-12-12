"""효과음 자동 배치 (v4 -> Phase 23 '절제' 규칙).

넣는 곳은 딱 네 종류뿐 (매 컷마다 넣지 않는다):
  1) 훅 진입      : 0초 근처 pop 1회 (훅 타이틀이 있을 때)
  2) 큰 장면 전환  : beat(훅/문제/해결/...)가 바뀌는 경계에서 whoosh, 최대 max_transitions(기본 2)회
  3) 숫자·가격 강조: 모션 오버레이 배지가 뜨는 순간 ding (배지 개수만큼, 보통 1~2회)
  4) CTA 배지     : 마지막 CTA 배지 등장 pop 1회
  5) (Phase 24) 비포->애프터 컷: before -> after 로 바뀌는 순간 snap (컷과 정확히 맞춘다, VAD 로 옮기지 않음)
  6) (Phase 37) export.sfx.profile(주문서 sfx_profile = spray|wipe|boil|chop|none): 훅 pop·비포애프터 snap 을
     실사용 소리로 바꾸고, 비포애프터 컷이 없으면 시연 씬 시작에 1회 (why "usage").
+ 전체 최대 max_events(기본 6)회, 효과음끼리 최소 min_gap(기본 1.2s) 간격.
+ 볼륨: -14 ~ -12 dB 로 고정(clamp). 내레이션(A1)을 가리지 않게
  earshot(VAD, 음성 구간 감지)로 내레이션 말소리를 찾아 whoosh/pop 은 ±0.3s 안에서 말소리가 가장 적은 곳으로 옮긴다.
  (ding 은 숫자를 '말하는 순간' 강조가 목적이라 배지 시각 바로 앞 빈틈만 찾는다.)

assets/sfx/plink/<kind>.wav(plinkfx CC0 실음원) -> assets/sfx/<kind>.wav(직접 넣은 파일) -> 합성음 순으로 쓴다(0원).
"""
from __future__ import annotations

from pathlib import Path

from studio.core.paths import ROOT
from studio.pipeline import ffmpeg as ff

SFX_DIR = ROOT / "assets" / "sfx"
PLINK_DIR = SFX_DIR / "plink"       # (Phase 240) plinkfx CC0 실음원 — 합성음보다 먼저 찾는다
GAIN_MIN, GAIN_MAX = -14.0, -12.0
DEFAULTS = {"enabled": False, "kind": "whoosh", "gain_db": -13.0, "lead": 0.12,
            "hook": True, "transitions": True, "max_transitions": 2, "numbers": True, "cta": True,
            "before_after": True, "ba_kind": "snap",
            "max_events": 6, "min_gap": 1.2, "transition_gap": 3.0, "vad": True,
            "gains": {"whoosh": -13.0, "pop": -14.0, "ding": -13.0, "snap": -13.0, "kitchen_snap": -13.0}}

# 합성 레시피 (lavfi). 전부 0.6초 이하로 짧고 깔끔하게.
RECIPES = {
    "whoosh": ("anoisesrc=d=0.45:c=pink:r=48000:a=0.9,highpass=f=350,lowpass=f=7000,"
               "afade=t=in:st=0:d=0.2,afade=t=out:st=0.2:d=0.25,alimiter=limit=0.9"),
    "pop": ("aevalsrc='0.9*sin(2*PI*(520+900*exp(-32*t))*t)*exp(-26*t)':s=48000:d=0.16,"
            "afade=t=in:st=0:d=0.003,alimiter=limit=0.9"),
    "ding": ("aevalsrc='0.55*sin(2*PI*1318.5*t)*exp(-5.5*t)+0.28*sin(2*PI*2637*t)*exp(-8*t)"
             "+0.12*sin(2*PI*3955*t)*exp(-12*t)':s=48000:d=0.6,afade=t=in:st=0:d=0.004,alimiter=limit=0.9"),
    # Phase 24 비포->애프터 컷: 짧고 단단한 '착' (고역 노이즈 클릭 + 낮은 바디), 0.09초
    "snap": ("aevalsrc='0.8*sin(2*PI*1800*t)*exp(-90*t)+0.6*sin(2*PI*240*t)*exp(-45*t)':s=48000:d=0.09,"
             "afade=t=in:st=0:d=0.002,alimiter=limit=0.9"),
}
LENGTH = {"whoosh": 0.436, "pop": 0.067, "ding": 0.431, "snap": 0.071, "kitchen_snap": 0.18, "alert_low": 0.2,
          "spray": 0.45, "wipe": 0.5, "boil": 1.2, "chop": 0.15}
# (Phase 37) 주문서 sfx_profile: 제품 실사용 소리. 훅 진입 pop 대신 + 시연(before_after 전환·시연 씬 시작)에 깐다.
PROFILES = ("spray", "wipe", "boil", "chop")
DEMO_BEATS = ("solution", "demo", "usage", "use", "how")


def settings(project: dict) -> dict:
    st = {**DEFAULTS, **((project.get("export") or {}).get("sfx") or {})}
    st["gains"] = {**DEFAULTS["gains"], **(st.get("gains") or {})}
    return st


def clamp_gain(g: float) -> float:
    return max(GAIN_MIN, min(GAIN_MAX, float(g)))


def ensure_sfx(kind: str = "whoosh") -> Path:
    """assets/sfx/plink/<kind>.wav(CC0 실음원) → assets/sfx/<kind>.wav(직접 넣은 파일) → 합성음 순."""
    p = PLINK_DIR / f"{kind}.wav"
    if p.exists():
        return p
    f = SFX_DIR / f"{kind}.wav"
    if f.exists():
        return f
    from studio.pipeline import audio_kit
    if kind in audio_kit.SFX:                     # (Phase 37) numpy 합성 효과음 (whoosh·pop·ding·alert_low·실사용 4종)
        return audio_kit.ensure(kind)
    if kind not in RECIPES:
        raise ValueError(f"알 수 없는 효과음: {kind} (whoosh|pop|ding|snap|alert_low|spray|wipe|boil|chop "
                         f"또는 assets/sfx/plink/{kind}.wav·assets/sfx/{kind}.wav 를 넣으세요)")
    SFX_DIR.mkdir(parents=True, exist_ok=True)
    ff.run_ffmpeg(["-f", "lavfi", "-i", RECIPES[kind], "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                   f.relative_to(ROOT).as_posix()], ROOT)
    return f


# --------------------------------------------------------------------- VAD (earshot)
def speech_mask(wav: Path) -> tuple[list[float], float] | None:
    """narration.wav -> 16ms 프레임별 음성 확률 목록. earshot 이 없거나 실패하면 None."""
    try:
        import earshot
        import numpy as np
        from studio.pipeline.align import _load_16k
        x = _load_16k(str(wav))
        det = earshot.Detector()
        n = len(x) // 256
        scores = [float(det.predict_f32(np.ascontiguousarray(x[i * 256:(i + 1) * 256]))) for i in range(n)]
        return scores, 256 / 16000
    except Exception:
        return None


def _overlap(mask, hop: float, t: float, length: float) -> float:
    scores = mask
    a, b = max(0, int(t / hop)), min(len(scores), int((t + length) / hop) + 1)
    if b <= a:
        return 0.0
    return sum(1 for s in scores[a:b] if s > 0.5) / (b - a)


def nudge(mask, hop: float, t: float, length: float, lo: float, hi: float, dur: float) -> float:
    """[t+lo, t+hi] 안에서 말소리 겹침이 가장 적은 시각 (동률이면 원래 시각에 가까운 쪽)."""
    best, best_key = t, None
    steps = int(round((hi - lo) / 0.02))
    for k in range(steps + 1):
        c = round(t + lo + k * 0.02, 3)
        if c < 0 or c > dur - 0.1:
            continue
        key = (round(_overlap(mask, hop, c, length), 2), abs(c - t))
        if best_key is None or key < best_key:
            best, best_key = c, key
    return best


# --------------------------------------------------------------------- 계획
def _transitions(project: dict, st: dict) -> list[float]:
    """beat 가 바뀌는 씬 경계(큰 장면 전환)만. beat 정보가 없으면 4.5초 이상 간격의 씬 경계."""
    from studio.core import timeline
    beat_of = {s["id"]: s.get("beat") for s in project.get("scenes", [])}
    starts = timeline.clip_starts(project)
    cands, last_scene, last_beat = [], None, None
    for c, t in zip(project["clips"], starts):
        sid = c["scene_id"]
        if last_scene is not None and sid != last_scene:
            b = beat_of.get(sid)
            big = (b is not None and last_beat is not None and b != last_beat)
            cands.append((t, big))
        if sid != last_scene:
            last_beat = beat_of.get(sid) or last_beat
        last_scene = sid
    big = [t for t, g in cands if g]
    if not big:                                   # beat 없음: 너무 촘촘하지 않게 고른다
        prev = 0.0
        for t, _ in cands:
            if t - prev >= 4.5:
                big.append(t)
                prev = t
    lead = float(st["lead"])
    return [round(max(0.0, t - lead), 3) for t in big]


def plan(project: dict, ov_plan: dict | None = None, narration_wav: Path | None = None, log=None) -> dict | None:
    """렌더에 넘길 {events:[{kind,src,gain_db,t,why}]}. 꺼져 있거나 넣을 곳이 없으면 None."""
    st = settings(project)
    if not st["enabled"]:
        return None
    dur = float(project["meta"]["duration"])
    hook_on = bool((ov_plan or {}).get("hook")) or bool(((project.get("export") or {}).get("hook") or {}).get("enabled"))
    ev: list[dict] = []                     # (우선순위 순으로 쌓는다)
    prof = profile(st)
    if st["hook"] and hook_on:
        ev.append({"kind": prof or "pop", "t": 0.03, "why": "hook", "prio": 0})
    if st["numbers"] and ov_plan:
        for b in ov_plan.get("badges", []):
            ev.append({"kind": "ding", "t": round(max(0.0, b["start"] - 0.02), 3), "why": "number", "prio": 1})
    if st["cta"] and ov_plan and ov_plan.get("cta"):
        ev.append({"kind": "pop", "t": round(ov_plan["cta"]["start"], 3), "why": "cta", "prio": 2})
    sw: list[float] = []
    if st.get("before_after", True):
        from studio.pipeline import before_after as ba
        sw = ba.switch_times(project)
        for t in sw:
            ev.append({"kind": prof or st.get("ba_kind") or "snap", "t": round(max(0.0, t - 0.01), 3),
                       "why": "before_after", "prio": 1})
    if st.get("real_photo", True):          # (Phase 66) 실사진 컷 전환: 2컷마다 짧은 snap (화면 컷과 정확히 맞춤)
        from studio.pipeline import real_photo as rp
        rk = rp.load_rhythm()["sfx"].get("kind") or "snap"
        for t in rp.switch_times(project):
            ev.append({"kind": rk, "t": round(max(0.0, t - 0.01), 3), "why": "real_photo", "prio": 2})
    if prof and not sw:                     # 비포애프터 컷이 없으면 시연 씬 시작에 실사용 소리 1회
        t = demo_time(project)
        if t is not None:
            ev.append({"kind": prof, "t": round(t, 3), "why": "usage", "prio": 1})
    if st["transitions"]:
        kind = st.get("kind") or "whoosh"
        for t in _transitions(project, st):
            ev.append({"kind": kind, "t": t, "why": "transition", "prio": 3})

    mask = speech_mask(narration_wav) if (st["vad"] and narration_wav and Path(narration_wav).exists()) else None
    if mask:
        scores, hop = mask
        for e in ev:
            ln = LENGTH.get(e["kind"], 0.4)
            if e["why"] == "number":
                e["t"] = nudge(scores, hop, e["t"], 0.12, -0.25, 0.0, dur)
            elif e["why"] not in ("hook", "before_after", "usage", "real_photo"):   # 훅·비포애프터·시연은 화면 컷과 맞춰야 한다
                e["t"] = nudge(scores, hop, e["t"], ln * 0.6, -0.3, 0.15, dur)

    chosen: list[dict] = []
    n_tr = 0
    for e in sorted(ev, key=lambda x: (x["prio"], x["t"])):
        if len(chosen) >= int(st["max_events"]) or e["t"] > dur - 0.15:
            continue
        if any(abs(e["t"] - c["t"]) < float(st["min_gap"]) for c in chosen):
            continue
        if e["why"] == "transition":
            if n_tr >= int(st["max_transitions"]):
                continue
            if any(c["why"] == "transition" and abs(e["t"] - c["t"]) < float(st["transition_gap"]) for c in chosen):
                continue                      # whoosh 끼리는 3초 이상 떨어뜨린다 (연달아 쉭쉭 금지)
            n_tr += 1
        chosen.append(e)
    if not chosen:
        return None
    out = []
    for e in sorted(chosen, key=lambda x: x["t"]):
        out.append({"kind": e["kind"], "t": e["t"], "why": e["why"],
                    "gain_db": clamp_gain(st["gains"].get(e["kind"], st["gain_db"])),
                    "src": ensure_sfx(e["kind"]).relative_to(ROOT).as_posix()})
    return {"events": out, "vad": bool(mask), **({"profile": prof} if prof else {})}


def profile(st: dict) -> str | None:
    """export.sfx.profile → spray|wipe|boil|chop, none/없음/모르는 값이면 None."""
    p = str(st.get("profile") or "").strip().lower()
    return p if p in PROFILES else None


def demo_time(project: dict) -> float | None:
    """시연 씬 시작 시각: beat 가 solution/demo/usage 인 첫 씬, 없으면 두 번째 씬 (훅 다음)."""
    from studio.core import timeline
    starts = timeline.clip_starts(project)
    beat_of = {s["id"]: str(s.get("beat") or "").lower() for s in project.get("scenes", [])}
    first: dict[str, float] = {}
    for c, t in zip(project["clips"], starts):
        first.setdefault(c["scene_id"], t)
    order = list(first)
    pick = next((sid for sid in order if beat_of.get(sid) in DEMO_BEATS), order[1] if len(order) > 1 else None)
    return None if pick is None else first[pick] + 0.1
