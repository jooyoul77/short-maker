"""Cozy Block Lofi 글로벌 영어 메타데이터 생성 (작업 지시서 #105 · 벤치마크 A안 2026-12-18).

향후 모든 cozy_lofi 에피소드는 기본 영문(제목·설명·태그·언어 English).
`youtube_uploader.py --channel "Cozy Block Lofi" --meta <out>` 이 읽는 [제목]/[설명]/[해시태그]/[언어] 형식으로 쓴다.

  python -m cozy_lofi.metadata_en stargaze_10h --out rendered/cozy_ep06_meta.txt
  python -m cozy_lofi.metadata_en rain_attic_8h --hours 8            # 벤치마크 A안 (8시간 수면)
  python -m cozy_lofi.metadata_en rain_attic_8h --hook "nothing else is expected of you tonight"
  python -m cozy_lofi.metadata_en --selftest                          # 모든 템플릿 문구 규칙 점검

제목 규칙 (코지 로파이 벤치마크 2026-12-18, 최근 300편 중 98%가 이 형식)
  ① 소문자로 시작하는 문장형 훅 + 말줄임표
  ② 괄호 안에 소리 재료와 길이: `(cozy lofi, soft rain & fireplace, 8 hours)`
  ③ 길이(`10 Hours`)를 맨 앞에 두지 않는다 — 맨 앞은 훅과 장면이 차지한다
설명 규칙
  · AI 고지 한 줄을 반드시 넣는다: `AI-supported composition, human-led creative direction and editing.`
  · `[NO AI]` 는 쓰지 않는다(거짓이 되고, Lofi Girl·Calmed By Nature 가 이미 선점한 자리다).
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

CHANNEL = "Cozy Block Lofi"
LANGUAGE = "English"
TITLE_MAX = 100

# onia music(107K)이 실제로 쓴 문장 — AI를 쓰면서도 정직하게 밝히는 표준 문구
AI_NOTICE = "AI-supported composition, human-led creative direction and editing."
NO_AI_MARKERS = ("[NO AI]", "[No AI]", "[no ai]", "no ai used", "never used ai", "without the use of ai")
MUSIC_NOTE = "Music: original lofi composed for this channel — 0% copyright claims, safe for sleep, study and work."
# 제목에 쓸 수 있는 비ASCII 문자(말줄임표·소수 이모지). 그 외 비ASCII 는 거부한다.
TITLE_EXTRA_CHARS = "…—–·☔🌧️🌙❄️🌌"

TEMPLATES = {
    "stargaze_10h": {
        "format": "B",
        "title": "10 Hours Cozy Attic Stargazing & Sunrise | Sleep Lofi Beats, Fireplace & Snowfall",
        "intro": ("Drift off under a slow 10-hour night sky above a warm, cozy attic. Constellations turn, "
                  "shooting stars streak by, and soft snow falls outside the window while the fireplace crackles. "
                  "In the final 5 minutes, a gentle dawn rises into a quiet sunrise."),
        "chapters": [("00:00:00", "Stargazing Attic & Fireplace"), ("09:55:00", "Dawn & Sunrise")],
        "tags": ["#lofi", "#sleepmusic", "#cozyattic", "#stargazing", "#10hours", "#ambient"],
        "pinned": "Sweet dreams. Where are you listening from tonight? Tell us below.",
    },
    "aurora_tent_10h": {
        "format": "B",
        "title": "10 Hours Cozy Snow Tent & Aurora | Sleep Lofi, Warm Campfire",
        "intro": ("Spend 10 quiet hours in a snowy field where emerald and violet aurora drift above a warm little tent. "
                  "A cozy family of sleepers rests inside while the campfire flickers by the entrance and soft snow falls. "
                  "Press play, dim the lights and drift off with calm sleep lofi."),
        "chapters": [("00:00:00", "Snowy Tent & Aurora")],
        "tags": ["#lofi", "#sleepmusic", "#aurora", "#cozytent", "#10hours", "#ambient"],
        "pinned": "Sleep well under the aurora. What helps you fall asleep tonight? Tell us below.",
    },
    # ── 벤치마크 A안: 「비 오는 다락방 창가」 8시간 수면 (rain 키워드 52% · 8시간 = 수면 검색 표준)
    "rain_attic_8h": {
        "format": "A",
        "hook": "it's raining on the attic window",
        "hook_hints": ["you've been carrying a lot lately",
                       "nothing else is expected of you tonight",
                       "let the rain do the talking tonight"],
        "sounds": "cozy lofi, soft rain & fireplace",
        "hours": 8,
        "intro": ("Rain runs down the attic window and there is nothing you have to do tonight. Eight hours of soft "
                  "rain over slow piano, a low fire and a small lamp, all in one fixed frame: a blanket on the bed, "
                  "a sleeping cat, and the whole blue night outside the glass."),
        "experience": ["Rain on the attic window — the loudest layer, on purpose",
                       "A low fireplace and a thin layer of vinyl crackle",
                       "Slow piano at 64 bpm, no drums, no sudden sounds",
                       "One seamless loop for the whole night — no cuts, no talking"],
        "best_for": "Falling asleep, staying asleep, reading in bed on a rainy night, or a quiet room after a long day.",
        "chapters": None,
        "tags": ["#lofi", "#rain", "#sleepmusic", "#cozyattic", "#8hours", "#rainsounds", "#ambient"],
        "pinned": "What gets you to sleep fastest — rain, a fire, or the city at night? Tell us below. 🌧️",
    },
}


# ---------------------------------------------------------------- 형식 A (문장형 훅 + 괄호 소리 목록)
def format_a_title(hook: str, sounds: str, hours: float | int, emoji: str = "") -> str:
    """`훅… (소리 목록, N hours)` — 소문자 문장형 훅 + 괄호 안 소리 재료·길이."""
    h = hook.strip().rstrip("….").rstrip()
    hrs = f"{hours:g}" if isinstance(hours, float) and not float(hours).is_integer() else f"{int(round(float(hours)))}"
    unit = "hour" if hrs == "1" else "hours"
    return f"{h}{' ' + emoji if emoji else ''}... ({sounds.strip()}, {hrs} {unit})"


def title_problems(title: str) -> list[str]:
    """제목 규칙 점검: 길이·비ASCII·첫 글자 대문자 금지."""
    errs = []
    if not title:
        errs.append("제목이 비어 있음")
        return errs
    if len(title) > TITLE_MAX:
        errs.append(f"제목이 {TITLE_MAX}자 초과 ({len(title)}자)")
    bad = sorted({c for c in title if not c.isascii() and c not in TITLE_EXTRA_CHARS})
    if bad:
        errs.append("제목에 쓸 수 없는 문자: " + " ".join(bad))
    if "<" in title or ">" in title:
        errs.append("제목에 '<' '>' 문자가 있음 (유튜브가 거부함)")
    if title[:1].isupper():
        errs.append("벤치마크 규칙: 제목은 소문자로 시작한다 (길이·키워드를 맨 앞에 두지 않는다)")
    for marker in NO_AI_MARKERS:
        if marker.lower() in title.lower():
            errs.append(f"[NO AI] 계열 문구는 쓰지 않는다 ({marker})")
    return errs


def description_problems(desc: str) -> list[str]:
    errs = []
    if AI_NOTICE not in desc:
        errs.append("AI 고지 한 줄이 설명에 없음: " + AI_NOTICE)
    for marker in NO_AI_MARKERS:
        if marker.lower() in desc.lower():
            errs.append(f"[NO AI] 계열 문구는 쓰지 않는다 ({marker})")
    if "<" in desc or ">" in desc:
        errs.append("설명에 '<' '>' 문자가 있음 (유튜브가 거부함)")
    return errs


def resolve_title(t: dict, hours: float | None = None, hook: str | None = None) -> str:
    """템플릿 → 제목. 형식 A 는 훅·소리·길이로 매번 조립한다(--hook 으로 훅만 바꿔 A/B 시험)."""
    if t.get("format") == "A":
        return format_a_title(hook or t["hook"], t["sounds"], hours if hours is not None else t["hours"])
    title = t["title"]
    if hours is not None:  # 형식 B: 길이 표기만 교체
        title = re.sub(r"^\d+(\.\d+)? Hours ", f"{hours:g} Hours ", title)
        title = re.sub(r"\|\s*\d+(\.\d+)? hours", f"| {hours:g} hours", title)
    return title


def build_description(t: dict, chapters: list[tuple[str, str]] | None, hours: float | None = None) -> str:
    ch = chapters if chapters is not None else t.get("chapters")
    parts = [t["intro"]]
    if t.get("experience"):
        parts.append("What you'll hear\n" + "\n".join(f"- {x}" for x in t["experience"]))
    if ch:
        parts.append("Chapters\n" + "\n".join(f"{ts} {name}" for ts, name in ch))
    if t.get("best_for"):
        parts.append("Best for\n" + t["best_for"])
    parts.append(MUSIC_NOTE)
    parts.append("AI disclosure: " + AI_NOTICE)
    parts.append(" ".join(t["tags"]))
    return "\n\n".join(parts)


def build_meta(key: str = "stargaze_10h", chapters: list[tuple[str, str]] | None = None,
               hours: float | None = None, hook: str | None = None, title: str | None = None) -> str:
    t = TEMPLATES[key]
    title = title or resolve_title(t, hours, hook)
    errs = title_problems(title)
    if errs:
        raise ValueError(f"[{key}] " + "; ".join(errs))
    desc = build_description(t, chapters, hours)
    derrs = description_problems(desc)
    if derrs:
        raise ValueError(f"[{key}] " + "; ".join(derrs))
    return (f"[제목]\n{title}\n\n[설명]\n{desc}\n\n[해시태그]\n{' '.join(t['tags'])}\n\n"
            f"[태그]\n{', '.join(x.lstrip('#') for x in t['tags'])}\n\n[언어]\n{LANGUAGE}\n\n[고정댓글]\n{t['pinned']}\n")


def selftest() -> int:
    """모든 템플릿이 제목·설명 규칙과 youtube_uploader 검증을 통과하는지 (네트워크 0)."""
    import youtube_uploader as yu
    errs = []
    for key in TEMPLATES:
        text = build_meta(key)
        probs = yu.validate_meta(yu.parse_meta(text))
        errs += [f"{key}: {p}" for p in probs]
        errs += [f"{key}: {p}" for p in title_problems(resolve_title(TEMPLATES[key]))]
        if "[NO AI]" in text or "NO AI" in text:
            errs.append(f"{key}: [NO AI] 문구")
        if AI_NOTICE not in text:
            errs.append(f"{key}: AI 고지 없음")
        if not resolve_title(TEMPLATES[key])[:1].islower() and TEMPLATES[key]["format"] == "A":
            errs.append(f"{key}: 소문자 시작 아님")
    a = build_meta("rain_attic_8h")
    if not a.startswith("[제목]\nit's raining"):
        errs.append("rain_attic_8h 형식 A 조립 실패")
    alt = build_meta("rain_attic_8h", hook="you've been carrying a lot lately")
    if not alt.startswith("[제목]\nyou've been carrying a lot lately..."):
        errs.append("--hook 교체 실패")
    print("selftest " + ("OK" if not errs else "FAIL: " + "; ".join(errs[:8])))
    return 0 if not errs else 1


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("key", nargs="?", default="stargaze_10h", choices=sorted(TEMPLATES))
    ap.add_argument("--hours", type=float, default=None, help="길이 표기 바꾸기 (형식 A: N hours)")
    ap.add_argument("--hook", default=None, help="형식 A 전용: 문장형 훅 교체(소문자)")
    ap.add_argument("--title", default=None, help="제목 직접 지정")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        raise SystemExit(selftest())
    text = build_meta(a.key, hours=a.hours, hook=a.hook, title=a.title)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text, encoding="utf-8")
        print(f"[meta] {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
