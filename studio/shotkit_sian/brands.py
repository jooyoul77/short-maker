"""#392 브랜드 락 2종 고정 — `living`(오늘의 리빙픽), `economy`(숫자로 읽는 세상).

브랜드 락 파일은 shotkit 규격(brand-packs/*.md) 그대로다. 새 채널을 늘리려면 여기 항목 하나와
`brand_packs/<이름>.md` 하나만 추가하면 된다.
"""
from __future__ import annotations

import re
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent / "brand_packs"

#: 채널 이름(CLI `--channel`) → 락 파일·표시 이름
BRANDS = {
    "living": {
        "file": "livingpick.md",
        "label": "오늘의 리빙픽",
        "channel": "오늘의 리빙픽 (@livingpick26)",
        "color_grade": "따뜻한 실내 조명, 크림 하이라이트, 짙은 갈색 그림자. 실사 컷은 노란 기운 유지.",
    },
    "economy": {
        "file": "economy.md",
        "label": "숫자로 읽는 세상",
        "channel": "숫자로 읽는 세상",
        "color_grade": "다크 네이비 바탕 위 골드 한 점. 숫자만 골드로 남기고 그림은 채도를 낮춘다.",
    },
}

ALIASES = {
    "living": "living", "livingpick": "living", "livingpick26": "living", "리빙픽": "living",
    "오늘의리빙픽": "living", "리빙": "living",
    "economy": "economy", "econ": "economy", "경제": "economy", "숫자로읽는세상": "economy",
    "숫자": "economy", "stats": "economy",
}

_PALETTE_ROW = re.compile(
    r"^\|\s*([A-Za-z][A-Za-z0-9\s()/-]*?)\s*\|\s*`?(#[0-9A-Fa-f]{6})`?\s*\|"
)


def resolve(name: str | None) -> str:
    """`living`/`economy` 로 정규화. 모르는 이름이면 ValueError."""
    raw = re.sub(r"[\s_\-]", "", str(name or "")).lower()
    if raw in ALIASES:
        return ALIASES[raw]
    raise ValueError(f"알 수 없는 채널 '{name}' — living 또는 economy")


def pack_path(channel: str) -> Path:
    return PACK_DIR / BRANDS[resolve(channel)]["file"]


def load(channel: str) -> dict:
    """브랜드 락 파일을 읽어 렌더·프롬프트에 필요한 값으로 만든다.

    반환: {key, label, channel, text, palette, fonts, color_grade}
    palette 는 역할 이름 소문자 → hex, fonts 는 display/body/mono.
    """
    key = resolve(channel)
    meta = BRANDS[key]
    path = PACK_DIR / meta["file"]
    text = path.read_text(encoding="utf-8")
    palette = {}
    for line in text.splitlines():
        m = _PALETTE_ROW.match(line)
        if m:
            palette[m.group(1).strip().lower()] = m.group(2).strip()
    if not {"background", "ink", "accent"} <= set(palette):
        raise ValueError(f"브랜드 락 {path.name} 에 Background/Ink/Accent 팔레트 행이 없습니다")
    fonts = {}
    for key_name, label in (("display_font", "Display"), ("body_font", "Body"), ("mono_font", "Mono")):
        m = re.search(r"^\*\*" + label + r"\s+font[^:*]*:?\*\*[ \t]*`([^`\n]+)`", text,
                      re.IGNORECASE | re.MULTILINE)
        fonts[key_name] = m.group(1).strip() if m else None
    if not fonts.get("display_font"):
        raise ValueError(f"브랜드 락 {path.name} 에 Display font 선언이 없습니다")
    return {
        "key": key,
        "label": meta["label"],
        "channel": meta["channel"],
        "text": text,
        "palette": palette,
        "fonts": fonts,
        "color_grade": meta["color_grade"],
        "source": f"brand_packs/{path.name}",
    }
