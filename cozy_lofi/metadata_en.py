"""Cozy Block Lofi 글로벌 영어 메타데이터 생성 (작업 지시서 #105).

향후 모든 cozy_lofi 에피소드는 기본 영문(제목·설명·태그·언어 English).
`youtube_uploader.py --channel "Cozy Block Lofi" --meta <out>` 이 읽는 [제목]/[설명]/[해시태그]/[언어] 형식으로 쓴다.

  python -m cozy_lofi.metadata_en stargaze_10h --out rendered/cozy_ep06_meta.txt
"""
from __future__ import annotations

import argparse
from pathlib import Path

CHANNEL = "Cozy Block Lofi"
LANGUAGE = "English"
TITLE_MAX = 100

TEMPLATES = {
    "stargaze_10h": {
        "title": "10 Hours Cozy Attic Stargazing & Sunrise | Sleep Lofi Beats, Fireplace & Snowfall",
        "intro": ("Drift off under a slow 10-hour night sky above a warm, cozy attic. Constellations turn, "
                  "shooting stars streak by, and soft snow falls outside the window while the fireplace crackles. "
                  "In the final 5 minutes, a gentle dawn rises into a quiet sunrise."),
        "chapters": [("00:00:00", "Stargazing Attic & Fireplace"), ("09:55:00", "Dawn & Sunrise")],
        "tags": ["#lofi", "#sleepmusic", "#cozyattic", "#stargazing", "#10hours", "#ambient"],
        "pinned": "Sweet dreams. Where are you listening from tonight? Tell us below.",
    },
    "aurora_tent_10h": {
        "title": "10 Hours Cozy Snow Tent & Aurora | Sleep Lofi, Warm Campfire",
        "intro": ("Spend 10 quiet hours in a snowy field where emerald and violet aurora drift above a warm little tent. "
                  "A cozy family of sleepers rests inside while the campfire flickers by the entrance and soft snow falls. "
                  "Press play, dim the lights and drift off with calm sleep lofi."),
        "chapters": [("00:00:00", "Snowy Tent & Aurora")],
        "tags": ["#lofi", "#sleepmusic", "#aurora", "#cozytent", "#10hours", "#ambient"],
        "pinned": "Sleep well under the aurora. What helps you fall asleep tonight? Tell us below.",
    },
}

MUSIC_NOTE = "Music: original lofi composed for this channel — 0% copyright claims, safe for sleep, study and work."


def build_meta(key: str = "stargaze_10h", chapters: list[tuple[str, str]] | None = None) -> str:
    t = TEMPLATES[key]
    title = t["title"]
    assert len(title) <= TITLE_MAX and title.isascii(), "영문 제목만 허용 (한글 금지, 100자 이하)"
    ch = "\n".join(f"{ts} {name}" for ts, name in (chapters or t["chapters"]))
    desc = f"{t['intro']}\n\n{ch}\n\n{MUSIC_NOTE}\n\n{' '.join(t['tags'])}"
    return (f"[제목]\n{title}\n\n[설명]\n{desc}\n\n[해시태그]\n{' '.join(t['tags'])}\n\n"
            f"[태그]\n{', '.join(x.lstrip('#') for x in t['tags'])}\n\n[언어]\n{LANGUAGE}\n\n[고정댓글]\n{t['pinned']}\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("key", nargs="?", default="stargaze_10h", choices=sorted(TEMPLATES))
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    text = build_meta(a.key)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text, encoding="utf-8")
        print(f"[meta] {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
