"""이미지 4~8장: 커버(ComfyUI→제미나이→PIL 최후 보루), 비교표, 실물 콜라주, GIF, 장면 카드. 실패해도 발행은 계속."""
from __future__ import annotations

import io
import re
import urllib.request
from pathlib import Path

from . import config
from PIL import Image, ImageDraw, ImageFont

FONT = "C:/Windows/Fonts/malgun.ttf"
FONT_B = "C:/Windows/Fonts/malgunbd.ttf"
PALETTES = [((24, 38, 64), (255, 214, 102)), ((34, 60, 52), (255, 255, 255)), ((70, 40, 60), (255, 200, 160)),
            ((40, 40, 48), (120, 220, 200)), ((60, 50, 30), (250, 240, 200))]


def font(size: int, bold=False):
    try:
        return ImageFont.truetype(FONT_B if bold else FONT, size)
    except OSError:
        return ImageFont.load_default()


def wrap(draw, text: str, fnt, width: int) -> list[str]:
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=fnt) > width and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    return lines + ([cur] if cur else [])


def typo_card(path: Path, title: str, sub: str = "", seed: int = 0, size=(1200, 675)) -> Path:
    bg, fg = PALETTES[seed % len(PALETTES)]
    im = Image.new("RGB", size, bg)
    d = ImageDraw.Draw(im)
    d.rectangle([60, 60, 72, size[1] - 60], fill=fg)
    f = font(66, True)
    y = size[1] // 2 - 110
    for ln in wrap(d, title, f, size[0] - 220)[:4]:
        d.text((110, y), ln, font=f, fill=fg)
        y += 86
    if sub:
        d.text((110, size[1] - 120), sub[:40], font=font(32), fill=(220, 220, 220))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(path, quality=90)
    return path


def table_png(path: Path, rows: list[list], width: int = 1080) -> Path:
    rows = [[str(c) for c in r] for r in rows[:7]] or [["항목", "값"]]
    cols = max(len(r) for r in rows)
    rows = [r + [""] * (cols - len(r)) for r in rows]
    rh, pad = 84, 24
    f, fb = font(32), font(32, True)
    h = rh * len(rows) + pad * 2
    im = Image.new("RGB", (width, h), "white")
    d = ImageDraw.Draw(im)
    cw = (width - pad * 2) // cols
    for i, r in enumerate(rows):
        y = pad + i * rh
        d.rectangle([pad, y, width - pad, y + rh], fill=(30, 50, 90) if i == 0 else ((245, 247, 250) if i % 2 else "white"),
                    outline=(210, 214, 220))
        for j, c in enumerate(r):
            ff = fb if i == 0 or j == 0 else f
            t = c
            while d.textlength(t, font=ff) > cw - 20 and len(t) > 1:
                t = t[:-1]
            d.text((pad + j * cw + 12, y + 24), t, font=ff, fill="white" if i == 0 else (30, 30, 30))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


def fetch_bytes(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def collage(path: Path, urls: list[str], fetch=fetch_bytes, credit="출처: 쿠팡 상품 이미지") -> Path | None:
    imgs = []
    for u in urls[:4]:
        try:
            imgs.append(Image.open(io.BytesIO(fetch(u))).convert("RGB"))
        except Exception:
            continue
    if len(imgs) < 2:
        return None
    n = len(imgs)
    cell = 480
    im = Image.new("RGB", (cell * n if n <= 3 else cell * 2, cell if n <= 3 else cell * 2 + 0), "white")
    for i, g in enumerate(imgs):
        g.thumbnail((cell, cell))
        x, y = (i * cell, 0) if n <= 3 else ((i % 2) * cell, (i // 2) * cell)
        im.paste(g, (x + (cell - g.width) // 2, y + (cell - g.height) // 2))
    ImageDraw.Draw(im).text((10, im.height - 36), credit, font=font(22), fill=(90, 90, 90))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, quality=88)
    return path


def ken_burns_gif(path: Path, frames_src: list[Path], size=(780, 439), fps=9, per_cut=7, max_mb=4.5) -> Path | None:
    """cover→표→콜라주 3컷 Ken Burns. 18~24프레임, 4.5MB 이하(넘으면 색 수·크기 축소)."""
    srcs = [Image.open(p).convert("RGB") for p in frames_src if p and Path(p).exists()]
    if not srcs:
        return None
    srcs = srcs[:3]
    frames = []
    for s in srcs:
        for k in range(per_cut):
            z = 1.0 + 0.12 * k / (per_cut - 1)
            w, h = s.size
            cw, ch = w / z, h / z
            box = ((w - cw) / 2, (h - ch) / 2, (w + cw) / 2, (h + ch) / 2)
            fr = Image.new("RGB", size, "white")
            c = s.crop(tuple(int(v) for v in box))
            c.thumbnail(size)
            fr.paste(c, ((size[0] - c.width) // 2, (size[1] - c.height) // 2))
            frames.append(fr)
    frames = frames[:24]
    while len(frames) < 18:
        frames.append(frames[-1])
    for colors, scale in ((128, 1.0), (64, 0.85), (32, 0.7)):
        fs = [f.resize((int(size[0] * scale), int(size[1] * scale))).convert("P", palette=Image.ADAPTIVE, colors=colors) for f in frames]
        path.parent.mkdir(parents=True, exist_ok=True)
        fs[0].save(path, save_all=True, append_images=fs[1:], duration=int(1000 / fps), loop=0, optimize=True)
        if path.stat().st_size <= max_mb * 1024 * 1024:
            return path
    return path if path.stat().st_size <= max_mb * 1024 * 1024 else None


def comfy_cover(path: Path, prompt: str, runner=None) -> Path | None:
    """ComfyUI(127.0.0.1:8188)가 떠 있을 때만. 실패하면 None."""
    try:
        import urllib.request as u
        u.urlopen("http://127.0.0.1:8188/system_stats", timeout=2).read()
    except Exception:
        return None
    try:
        if runner is None:
            from ai_gateway import router
            runner = lambda: router.route_and_run("image_product", {"prompt": prompt, "width": 1200, "height": 675, "out_path": str(path)})
        res = runner()
        p = getattr(res, "path", None) or (res.get("path") if isinstance(res, dict) else None) or str(path)
        ok = getattr(res, "ok", None) if not isinstance(res, dict) else res.get("ok")
        if ok is False or not Path(p).exists():
            return None
        Image.open(p).convert("RGB").resize((1200, 675)).save(path, quality=90)
        return path
    except Exception:
        return None


def place_scene(path: Path, product: str, spec_line: str, *, comfy=None) -> tuple[Path, bool]:
    """배치 예시 이미지. ComfyUI 성공이면 (path, True), 카드로 대체되면 (path, False)."""
    prompt = (f"{product}, {spec_line}, placed on a kitchen countertop, realistic lighting, no text, no people, no hands"
              if spec_line else f"{product} placed on a kitchen countertop, realistic lighting, no text, no people, no hands")
    c = None
    try:
        c = (comfy or comfy_cover)(path, prompt)
    except Exception:
        c = None
    if c:
        return Path(c), True
    return typo_card(path, product, spec_line or "규격 미확인"), False


def scene_points(body: str, n: int) -> list[str]:
    sents = [s.strip() for s in re.split(r"(?<=[.요다])\s+|\n+", re.sub(r"[#*>`\-]", "", body)) if 8 <= len(s.strip()) <= 60]
    return sents[:n] or ["오늘의 핵심 한 줄"]


REAL_DIRS = [Path(__file__).resolve().parent / "real_photos", Path(__file__).resolve().parents[1] / "output" / "blog_auto" / "real_photos"]
REAL_EXT = {".jpg", ".jpeg", ".png", ".webp"}
REAL_MIN_W = 600


def real_photo_paths(day, n: int = 2, root: Path | None = None) -> list[Path]:
    """실사 사진 n장(결정론 회전 선택). 폭 600px 미만·'_' 시작 파일은 제외. 없으면 빈 목록."""
    from datetime import date as _d, datetime as _dt
    roots = [root] if root else REAL_DIRS
    files = []
    for r in roots:
        try:
            if r and r.exists():
                files = sorted(p for p in r.iterdir() if p.suffix.lower() in REAL_EXT and not p.name.startswith("_"))
        except OSError:
            files = []
        if files:
            break
    ok = []
    for p in files:
        try:
            with Image.open(p) as g:
                if g.width >= REAL_MIN_W:
                    ok.append(p)
        except Exception:
            continue
    if not ok:
        return []
    d = day if isinstance(day, _d) else _dt.strptime(str(day)[:10], "%Y-%m-%d").date()
    start = d.toordinal() % len(ok)
    return [ok[(start + i) % len(ok)] for i in range(min(n, len(ok)))]


def build(out_dir: Path, draft: dict, facts: dict, n_target: int, layout: list[str], seed: int = 0, *,
          comfy=comfy_cover, collage_fn=collage, gif_fn=ken_burns_gif, product_urls: list[str] | None = None,
          real_photos: list[Path] | None = None, revenue: bool = False, spec_confirmed: bool = False, spec_line: str = "") -> dict:
    """-> {"files":[(key,path)], "warnings":[...], "cover":path, "count":n}"""
    out_dir.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    made: dict[str, Path] = {}
    title, kw = draft.get("title", ""), draft.get("keyword", "")
    cover = out_dir / "cover.jpg"
    from . import parity
    sensitive = parity.is_sensitive(title, kw, draft.get("body_markdown", "")[:300])
    if sensitive:   # 민감 소재(화폐·국기·로고·인물): AI 그림 금지 → 실측 카드로 대체
        warnings.append("sensitive_ai_blocked")
    c = comfy(cover, f"clean flat-lay product photo for {kw}, soft light, no text") if comfy and not sensitive else None
    if not c:
        c = typo_card(cover, title, facts.get("day", ""), seed)
        warnings.append("cover_typo_fallback")
    made["cover"] = Path(c)
    try:
        made["table"] = table_png(out_dir / "table_compare.png", draft.get("table_rows") or [["항목", "내용"]])
    except Exception:
        warnings.append("image_failed")
    photos = []
    for i, rp in enumerate((real_photos or [])[:2]):
        try:
            g = Image.open(rp).convert("RGB")
            g = g.resize((1080, max(1, round(g.height * 1080 / g.width))))
            dst = out_dir / f"photo_{i + 1}.jpg"
            g.save(dst, quality=88)
            made[f"photo{i}"] = dst
            photos.append(f"photo{i}")
        except Exception:
            warnings.append("real_photo_failed")
    if not photos:
        warnings.append("real_photos_missing")
    if product_urls:
        try:
            p = collage_fn(out_dir / "body_products.jpg", product_urls)
            if p:
                made["products"] = Path(p)
        except Exception:
            warnings.append("collage_failed")
    pool = ["cover", "table", "products"]
    gif_src = [made[k] for k in pool if k in made]
    if n_target >= 4 and len(gif_src) >= 2:
        try:
            g = gif_fn(out_dir / "body.gif", gif_src)
            if g:
                made["gif"] = Path(g)
        except Exception:
            warnings.append("gif_failed")
    if revenue:
        prods = facts.get("products") or []
        pname = (prods[0].get("name") if prods else "") or kw or "제품"
        pp, real = place_scene(out_dir / "place.jpg", str(pname), spec_line, comfy=comfy)
        made["place"] = pp
        if not real:
            warnings.append("place_image_missing")
    scenes = scene_points(draft.get("body_markdown", ""), 4)
    i = 0
    while len(made) < min(8, n_target) and i < len(scenes):
        made[f"scene{i}"] = typo_card(out_dir / f"scene_{i + 1}.jpg", scenes[i], kw, seed + i + 1)
        i += 1
    order = [k for k in layout if k in made] + [k for k in made if k not in layout]
    first = ["cover"] + photos + (["place"] if "place" in made else [])
    order = first + [k for k in order if k not in first]
    files = [(k, made[k]) for k in order][:min(8, max(n_target, 4))]
    res = {"files": files, "warnings": warnings, "cover": made["cover"], "count": len(files)}
    if revenue:
        res["captions"] = {"place": config.PLACE_CAPTION if spec_confirmed else config.PLACE_CAPTION_UNCONFIRMED}
    return res


def econ_charts(out_dir: Path, rows: list[list]) -> list[Path]:
    """지표표 숫자 행으로 1200×675 그래프 2장(수준·등락률). 숫자 행이 2개 미만이면 빈 목록."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    try:
        font_manager.fontManager.addfont(FONT)
    except Exception:
        pass
    plt.rcParams["font.family"] = "Malgun Gothic"
    plt.rcParams["axes.unicode_minus"] = False

    def num(s):
        m = re.search(r"-?\d[\d,]*\.?\d*", str(s).replace("−", "-"))
        return float(m.group(0).replace(",", "")) if m else None
    data = [(str(r[0]), num(r[1]), num(r[2]) if len(r) > 2 else None) for r in rows[1:] if len(r) > 1]
    data = [d for d in data if d[1] is not None]
    outs = []
    if len(data) < 2:
        return outs
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, idx, ttl in (("graph_level.png", 1, "주요 지표 수준"), ("graph_change.png", 2, "전일 대비 변화")):
        pts = [(d[0], d[idx]) for d in data if d[idx] is not None]
        if len(pts) < 2:
            continue
        fig, ax = plt.subplots(figsize=(12, 6.75), dpi=100)
        ax.barh([p[0] for p in pts][::-1], [p[1] for p in pts][::-1], color="#1f4e79")
        ax.set_title(ttl, fontsize=20)
        ax.grid(axis="x", alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / name)
        plt.close(fig)
        outs.append(out_dir / name)
    return outs


def compare_card(path: Path, title: str, rows: list[list], width: int = 1080) -> Path:
    """실측 비교표 카드(Pillow). 민감 소재에서 AI 그림 대신 쓴다."""
    path = Path(path)
    tp = table_png(path.with_name(path.stem + "_t.png"), rows, width)
    t = Image.open(tp).convert("RGB")
    head = 90
    img = Image.new("RGB", (t.width, t.height + head), "white")
    d = ImageDraw.Draw(img)
    d.text((30, 25), title[:40], fill="#1f4e79", font=font(40, True))
    img.paste(t, (0, head))
    img.save(path)
    Path(tp).unlink(missing_ok=True)
    return path


def checklist_card(path: Path, title: str, items: list[str], size=(1080, 0)) -> Path:
    path = Path(path)
    h = 130 + 80 * max(1, len(items))
    img = Image.new("RGB", (size[0] or 1080, h), "white")
    d = ImageDraw.Draw(img)
    d.text((30, 30), title[:40], fill="#1f4e79", font=font(40, True))
    for i, it in enumerate(items):
        y = 120 + 80 * i
        d.rectangle([30, y, 70, y + 40], outline="#1f4e79", width=3)
        d.text((95, y), str(it)[:36], fill="#222", font=font(34))
    img.save(path)
    return path


def contact_sheet(path: Path, imgs: list, thumb: int = 360, cols: int = 3) -> Path:
    path = Path(path)
    ims = [Image.open(p).convert("RGB") for p in imgs] or [Image.new("RGB", (thumb, thumb), "#ddd")]
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * thumb, rows * thumb), "white")
    for i, im_ in enumerate(ims):
        im_.thumbnail((thumb - 10, thumb - 10))
        sheet.paste(im_, ((i % cols) * thumb + 5, (i // cols) * thumb + 5))
    sheet.save(path)
    return path
