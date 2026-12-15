"""visual_sample_319 — L1·L5 시안 PNG 2장(1920x1080). 렌더·TTS·네트워크·이미지 생성 0.

  python tools/visual_sample_319.py [--out rendered/visual_319] [--drive] [--only l1|l5] [--selftest]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter  # noqa: E402

from stats_longform import layouts as L  # noqa: E402
from studio.pipeline import news_frame as NF  # noqa: E402

DRIVE_DIR = Path(r"G:\내 드라이브") / "shorts-queue" / "visual_319_preview"
L1 = {"kind": "headline", "kicker": "분석",
      "text": "엔화 19년 만에 최저\n일본은행은 금리 인상",
      "highlight": "19년 만에 최저",
      "sub": "17~18일 1.50%로 올리면 31년 만 최고",
      "kpis": [{"label": "현재", "value": "1.25%"}, {"label": "방침", "value": "1.50%"}, {"label": "원·엔", "value": "816원"}],
      "src": "이데일리 · 교도통신", "date": "2026-12-14",
      "chips": ["엔저", "1,323조 엔", "31년 만"]}
CH1 = {"news": {"tag": "분석", "headline": "엔화 19년 만에 최저", "src": "이데일리 · 2026-12-14"},
       "chips": ["17~18일", "금리 인상"],
       "line": "엔화 19년 만에 최저 · 금리 인상은 31년 만 최고",
       "subtitle": "100엔에 816원, 19년 만에 가장 낮아요"}
L5 = {"kind": "kpi", "label": "원·엔 재정환율 100엔당", "value": "816원",
      "caption": "2007년 12월 이후 19년 만에 최저", "src": "이데일리 · 2026-12-14",
      "bars": [{"label": "12/7", "value": 816.28, "text": "816.28"},
               {"label": "12/11", "value": 822.26, "text": "822.26"}]}
CH5 = {"news": CH1["news"], "chips": ["원·엔", "19년 만"], "line": "12월 7일 장중 816원 · 12월 11일 822원",
       "subtitle": "100엔에 816원, 19년 만이에요"}
TARGET = {"l1": (0.52, 0.67), "l5": (0.32, 0.46)}


def _gradient() -> Image.Image:
    im = Image.new("RGB", (L.W, L.H), L.NAVY)
    glow = Image.new("RGB", (L.W, L.H), L.NAVY)
    ImageDraw.Draw(glow).ellipse((1100, -500, 2500, 700), fill="#0F1E3F")
    im = Image.blend(im, glow.filter(ImageFilter.GaussianBlur(160)), 1.0)
    d = ImageDraw.Draw(im, "RGBA")
    for x in range(0, L.W, 60):
        d.line((x, 0, x, L.H), fill=(255, 255, 255, 20))
    for y in range(0, L.H, 60):
        d.line((0, y, L.W, y), fill=(255, 255, 255, 20))
    return im


def _pick_bg() -> tuple[Image.Image, str]:
    for sub in ("stats_06_jp_rates", "stats_01"):
        fs = sorted(p for p in (ROOT / "work" / sub / "bg").glob("*.png"))
        if fs:
            im = Image.open(fs[0]).convert("RGB")
            r = max(L.W / im.width, L.H / im.height)
            im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
            l, t = (im.width - L.W) // 2, (im.height - L.H) // 2
            return im.crop((l, t, l + L.W, t + L.H)), str(fs[0].relative_to(ROOT))
    return _gradient(), "PIL gradient"


def _darken(im: Image.Image) -> Image.Image:
    im = ImageEnhance.Brightness(im).enhance(0.66)
    ramp = Image.linear_gradient("L").resize((L.W, round(L.H * 0.35)))       # 위 0 → 아래 255
    ramp = ramp.point(lambda v: int(v * 0.45))
    black = Image.new("RGB", ramp.size, (0, 0, 0))
    im.paste(black, (0, L.H - ramp.height), ramp)
    return im


def _bbox(boxes, name):
    return next((b["box"] for b in boxes if b["name"] == name), None)


def make(which: str, out: Path) -> dict:
    layout, card, ch = ("L1", L1, CH1) if which == "l1" else ("L5", L5, CH5)
    notes: list[str] = []
    bg, bg_src = _pick_bg()
    base = _darken(bg).convert("RGBA")
    frame = NF.compose_frame(layout, card, ch)
    base.alpha_composite(frame)
    path = out / ("l1_headline_sample.png" if which == "l1" else "l5_bignumber_sample.png")
    base.convert("RGB").save(path)
    boxes = L.boxes_for(layout, card)
    viol = L.check_boxes(boxes)
    dens = round(NF.density(boxes), 4)
    lo, hi = TARGET[which]
    if not lo <= dens <= hi:
        notes.append(f"점유율 {dens:.1%} 가 목표 {lo:.0%}~{hi:.0%} 밖")
    if viol:
        notes += viol
    if len(ch.get("subtitle", "")) > 16:
        notes.append(f"자막 {len(ch['subtitle'])}자 — 16자 규칙 초과(지시서 문구 그대로, 54→40px 로 폭만 줄여 한 줄 유지)")
    dc = frame.info.get("dropped_chips")
    notes.append("뺀 카드 칩: " + (", ".join(dc) if dc else "없음"))
    notes.append(f"배경: {bg_src}")
    im = Image.open(path)
    meta = {"size": list(im.size), "mode": im.mode, "bytes": path.stat().st_size, "density": dens,
            "density_note": "근사(겹침 단순 합)", "boxes": boxes, "check_boxes": viol, "notes": notes,
            "dropped_chips": dc or [], "spark_box": L.COORDS["L5"]["spark"] if which == "l5" else None,
            "value_labels": [b.get("text") for b in card.get("bars", [])] if which == "l5" else None}
    return meta


def copy_drive(files: list[Path]) -> dict:
    try:
        if not DRIVE_DIR.parent.parent.exists():
            return {"status": "skipped", "reason": "G: 드라이브 없음"}
        DRIVE_DIR.mkdir(parents=True, exist_ok=True)
        res = []
        for f in files:
            dst = DRIVE_DIR / f.name
            shutil.copy2(f, dst)
            if dst.stat().st_size != f.stat().st_size:
                return {"status": "skipped", "reason": f"바이트 불일치 {f.name}"}
            res.append({"name": dst.name, "bytes": dst.stat().st_size})
        return {"status": "copied", "dir": str(DRIVE_DIR), "files": res}
    except Exception as e:  # noqa: BLE001
        return {"status": "skipped", "reason": f"{type(e).__name__}: {e}"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="rendered/visual_319")
    ap.add_argument("--drive", action="store_true")
    ap.add_argument("--only", choices=["l1", "l5"])
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    which = [a.only] if a.only else ["l1", "l5"]
    meta = {k: make(k, out) for k in which}
    for k, m in meta.items():
        assert tuple(m["size"]) == (1920, 1080) and m["mode"] == "RGB", k
    files = [out / ("l1_headline_sample.png" if k == "l1" else "l5_bignumber_sample.png") for k in which]
    if a.drive:
        meta["drive"] = copy_drive(files)
    (out / f"visual_{out.name.split('_')[-1]}_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, m in meta.items():
        print(k, {x: m[x] for x in m if x in ("size", "bytes", "density", "check_boxes", "notes", "status", "reason")})
    return 0


if __name__ == "__main__":
    sys.exit(main())
