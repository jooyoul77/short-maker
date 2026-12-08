"""#123 썸네일 템플릿 3원칙 — 1280x720 롱폼 썸네일 공통 렌더러.

① 핵심 숫자·문구는 상단 1/2(SAFE_TOP=360px) 안쪽에만 둔다 — TV 전체화면·재생바에 하단이 가려도 끝까지 읽힌다.
② 배경 잡동사니는 흐리게 죽이고 주인공(focus)만 선명하게 남긴 뒤, 색 강조는 '핵심 숫자' 한 곳에만 준다.
③ 제목을 그대로 반복하지 않고 '왜?'를 부르는 훅 문구 2~3개를 만들어 YouTube '테스트 및 비교' 후보로 함께 낸다.
"""
from __future__ import annotations

import json
from pathlib import Path

W, H = 1280, 720
SAFE_TOP = 360          # 상단 1/2 — 핵심 문구의 아래끝은 이 선을 넘지 않는다
BAR_TOP = 640           # 하단 출처 바 시작
GOLD = (242, 184, 75)
WHITE = (255, 255, 255)
STROKE = (6, 12, 30)
FONT_BOLD = r"C:\Windows\Fonts\malgunbd.ttf"
HOOK_TEMPLATES = ("{a}, 왜?", "{b}, 왜?", "{a}의 진실")


def _font(size: int):
    from PIL import ImageFont
    for path in (FONT_BOLD, r"C:\Windows\Fonts\malgun.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)          # Pillow 10.1+ 확장 기본폰트
    except TypeError:
        return ImageFont.load_default()


def _fit(draw, text: str, size: int, max_w: int, min_size: int = 26):
    """한 줄이 max_w 를 넘지 않게 글자를 줄인다."""
    while size > min_size:
        f = _font(size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return _font(min_size)


def backdrop(bg, focus=None):
    """② 주인공만 선명하게: focus(중심 x,y,폭,높이 · 0~1) 바깥은 흐림 + 어둡게."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
    import numpy as np
    im = Image.open(bg).convert("RGB").resize((W, H), Image.LANCZOS)
    soft = ImageEnhance.Brightness(im.filter(ImageFilter.GaussianBlur(6))).enhance(0.5)
    fx, fy, fw, fh = focus or (0.5, 0.32, 0.62, 0.55)
    mask = Image.new("L", (W, H), 255)
    ImageDraw.Draw(mask).ellipse((int((fx - fw / 2) * W), int((fy - fh / 2) * H),
                                  int((fx + fw / 2) * W), int((fy + fh / 2) * H)), fill=0)
    im = Image.composite(soft, im, mask.filter(ImageFilter.GaussianBlur(40)))
    a = np.asarray(im, dtype=np.float32)
    yy = np.clip((np.linspace(0, 1, H) - 0.04) / 0.46, 0, 1)[:, None, None]   # 상단 글자 가독용 그라데이션
    a = a * (1 - 0.42 * yy)
    return Image.fromarray(a.clip(0, 255).astype("uint8"))


def _safe_bottom(d, xy, text, font, stroke: int, anchor: str) -> float:
    return d.textbbox(xy, text, font=font, anchor=anchor, stroke_width=stroke)[3]


def draw_variant(im, spec: dict, hook: str):
    """① 훅·핵심 숫자·보조 문구를 상단 1/2 안에만 그린다. ② 색 강조는 핵심 숫자 하나뿐."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    badge, series = spec.get("badge", "특집 리포트"), spec.get("series", "")
    d.rounded_rectangle((40, 28, 216, 96), 12, fill=(214, 40, 56))
    d.text((128, 62), badge, font=_fit(d, badge, 34, 160), fill=WHITE, anchor="mm")
    if series:
        d.text((238, 62), series, font=_fit(d, series, 34, 780), fill=GOLD, anchor="lm",
               stroke_width=4, stroke_fill=STROKE)
    rows = [((W // 2, 136), hook, 60, WHITE, "mm", 8),
            ((W // 2, 224), spec.get("big", ""), 106, GOLD, "mm", 10)]
    if spec.get("sub"):
        rows.append(((W // 2, 320), spec["sub"], 46, WHITE, "mm", 7))
    for xy, text, size, fill, anchor, stroke in rows:
        if not text:
            continue
        f = _fit(d, text, size, W - 110)
        bottom = _safe_bottom(d, xy, text, f, stroke, anchor)
        if bottom > SAFE_TOP:
            raise ValueError(f"핵심 문구가 상단 1/2 을 넘었다({bottom:.0f} > {SAFE_TOP}): {text}")
        d.text(xy, text, font=f, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=STROKE)
    d.rectangle((0, BAR_TOP, W, H), fill=(7, 14, 36))
    d.rectangle((0, BAR_TOP, W, BAR_TOP + 5), fill=GOLD)
    src = spec.get("source", "")
    if src:
        d.text((W // 2, BAR_TOP + 42), src, font=_fit(d, src, 28, W - 80), fill=(225, 232, 248), anchor="mm")
    return im


def hook_variants(spec: dict) -> list[str]:
    """③ 제목 반복 대신 '왜?'를 부르는 훅 2~3개. spec['hooks'] 로 직접 지정할 수 있다."""
    hooks = [h.strip() for h in (spec.get("hooks") or []) if h and h.strip()]
    if not hooks:
        hooks = [t.format(a=spec.get("subject", ""), b=spec.get("big", "")) for t in HOOK_TEMPLATES]
    hooks = [h for h in dict.fromkeys(hooks)][:3]
    title = (spec.get("title") or "").strip()
    hooks = [h for h in hooks if h != title]
    if len(hooks) < 2:
        raise ValueError(f"훅 문구가 2개 미만이다: {hooks}")
    return hooks


def render_variants(bg, dst, spec: dict) -> dict:
    """dst(A안) + dst_B/dst_C + dst_variants.json 을 만든다."""
    dst = Path(dst)
    hooks = hook_variants(spec)
    base = backdrop(Path(bg), spec.get("focus"))
    out = []
    for i, hook in enumerate(hooks):
        p = dst if i == 0 else dst.with_name(f"{dst.stem}_{'ABC'[i]}{dst.suffix}")
        draw_variant(base.copy(), spec, hook).save(p)
        out.append({"id": "ABC"[i], "hook": hook, "file": p.name})
    manifest = dst.with_name(f"{dst.stem}_variants.json")
    manifest.write_text(json.dumps(
        {"test": "테스트 및 비교", "safe_top": SAFE_TOP, "variants": out,
         "note": "YouTube Studio 썸네일 '테스트 및 비교'에 A/B/C 2~3장을 올린다"}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return {"primary": dst.name, "manifest": manifest.name, "variants": out}
