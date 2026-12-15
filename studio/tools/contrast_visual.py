"""#355 생활 대비·비유 임팩트 이미지 표준 모듈 (article-to-art + 좌우 번개 분할).

    python studio/tools/contrast_visual.py --spec docs/specs/contrast_355_seed.json --out output/contrast_355
    python studio/tools/contrast_visual.py --topic "..." --number "만 원" --contrast "..." [--candidate 2]
    python studio/tools/contrast_visual.py --spec ... --check | --dry-run | --offline
    python studio/tools/contrast_visual.py --check-image <png>
    python studio/tools/contrast_visual.py --selftest

종료 코드: 0 성공 / 2 스펙·게이트 오류 / 3 무료 LLM 실패 / 4 ComfyUI·모델 실패 / 5 합성 실패
글자는 전부 Pillow 합성(플레이트에는 굽지 않는다). 유료 API·업로드·TTS 없음.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

PLATE_W, PLATE_H = 1344, 768
CHAIN = ("z_image_turbo", "flux2_klein_4b", "flux1_schnell")
DRIVE_DIR = Path(r"G:\내 드라이브") / "shorts-queue" / "contrast_355"
COMFY_BAT = ROOT / "5_start_comfyui.bat"

BLUE, GOLD = (0x3D, 0x8F, 0xEF), (0xFF, 0xC8, 0x57)
INK, WHITE = (0x11, 0x11, 0x11), (255, 255, 255)
FONT_BOLD = r"C:\Windows\Fonts\malgunbd.ttf"
FONT_REG = r"C:\Windows\Fonts\malgun.ttf"
SAFE_TOP = {1920: 540, 1280: 360}
BAR_TOP = {1920: 960, 1280: 640}

HEAD = ("Photorealistic 16:9 editorial split-contrast scene, divided exactly down the center by a "
        "jagged lightning-bolt seam of white-blue light. LEFT HALF, cool low-saturation blue-gray grade: ")
MID = " RIGHT HALF, warm gold-crimson grade: "
TAIL = (" Both halves share one continuous floor, one camera angle and one light direction so the two "
        "worlds meet at the seam. Deep shadows, crisp contrast, clean empty negative space across the top "
        "edge for a headline. No text, no letters, no numbers, no signage, no watermark, no logo. "
        "No visible hands. Faces turned away or out of frame. Wide 16:9 landscape.")
NEG_DEFAULT = ("text, letters, numbers, watermark, logo, cartoon, illustration, low contrast, blurry, "
               "extra fingers, deformed")
SPEC_KEYS = ("topic_ko", "number_ko", "contrast_ko", "facts", "candidates", "chosen", "headline_ko",
             "summary_ko", "badges", "negative_prompt_en", "seed")

LLM_TEMPLATE = """너는 한국 경제 영상의 비주얼 기획자다. 주제의 핵심 갈등을 '생활 속 두 극단 장면' 3쌍으로 번역해라.
주제: {topic}
핵심 숫자: {number}
대비 포인트: {contrast}
규칙: 후보 정확히 3쌍(id 1,2,3, 서로 다른 조합). 장면 설명(left_scene_en,right_scene_en)은 영어 한 문장, 손·손가락·글자·숫자 간판 금지.
headline_ko 는 공백 포함 16자 이내, summary_ko 22자 이내, badges 는 각 10자 이내.
headline·summary·badges 의 숫자는 facts 에 있는 것만 쓴다.
JSON 객체 하나만 출력: {{"facts":[...],"candidates":[{{"id":1,"left_ko":"","right_ko":"","left_scene_en":"","right_scene_en":""}}],
"chosen":1,"headline_ko":"","summary_ko":"","badges":{{"left_ko":"","right_ko":""}}}}"""


# ------------------------------------------------------------------ 스펙
def parse_json_loose(text: str) -> dict:
    """첫 '{' 부터 raw_decode — 코드펜스·앞뒤 설명문이 붙어도 첫 완전 객체만 읽는다."""
    i = (text or "").find("{")
    if i < 0:
        raise ValueError("JSON 객체 없음")
    obj, _ = json.JSONDecoder().raw_decode(text[i:])
    if not isinstance(obj, dict):
        raise ValueError("JSON 이 객체가 아님")
    return obj


def _default_generate(prompt: str) -> str:
    os.environ["LLM_FALLBACK_JSON"] = "1"
    from studio import gemini_text
    r = gemini_text.generate(prompt, config={"temperature": 0.7})
    if not r.get("text"):
        raise RuntimeError(f"LLM 실패: {r.get('error')}")
    return r["text"]


def build_spec(topic: str, number: str, contrast: str, generate=None) -> dict:
    """LLM 1회 호출로 스펙(8키) 생성. generate(prompt)->str 주입 시 그것만 쓴다."""
    gen = generate or _default_generate
    raw = gen(LLM_TEMPLATE.format(topic=topic, number=number, contrast=contrast))
    d = parse_json_loose(raw)
    return {"topic_ko": topic, "number_ko": number, "contrast_ko": contrast,
            "facts": list(d.get("facts") or [number]), "candidates": d.get("candidates") or [],
            "chosen": int(d.get("chosen") or 1), "headline_ko": d.get("headline_ko", ""),
            "summary_ko": d.get("summary_ko", ""), "badges": d.get("badges") or {},
            "negative_prompt_en": d.get("negative_prompt_en") or NEG_DEFAULT, "seed": 355}


def _nums(s: str) -> set[str]:
    return {m.replace(",", "") for m in re.findall(r"\d[\d,]*", s or "")}


def assemble_prompt(spec: dict, idx: int | None = None) -> str:
    cands = spec["candidates"]
    want = idx if idx is not None else spec.get("chosen", 1)
    c = next((x for x in cands if x.get("id") == want), cands[0])
    return HEAD + c["left_scene_en"].strip() + MID + c["right_scene_en"].strip() + TAIL


def validate_spec(spec: dict) -> list[str]:
    errs: list[str] = []
    for k in SPEC_KEYS:
        if k not in spec:
            errs.append(f"키 없음: {k}")
    if errs:
        return errs
    cands = spec["candidates"]
    if len(cands) != 3:
        errs.append(f"후보 {len(cands)}개 (3개 필요)")
    else:
        if sorted(c.get("id") for c in cands) != [1, 2, 3]:
            errs.append("후보 id 는 1·2·3")
        for c in cands:
            for k in ("left_ko", "right_ko", "left_scene_en", "right_scene_en"):
                if not str(c.get(k, "")).strip():
                    errs.append(f"후보 {c.get('id')} {k} 비어 있음")
        pairs = {(c.get("left_ko"), c.get("right_ko")) for c in cands}
        if len(pairs) != 3:
            errs.append("후보 (left,right) 조합이 서로 다르지 않음")
    b = spec["badges"] or {}
    if len(spec["headline_ko"]) > 16:
        errs.append(f"headline {len(spec['headline_ko'])}자 > 16")
    if len(spec["summary_ko"]) > 22:
        errs.append(f"summary {len(spec['summary_ko'])}자 > 22")
    for k in ("left_ko", "right_ko"):
        if len(b.get(k, "")) > 10:
            errs.append(f"badge {k} > 10자")
    allowed = set().union(*[_nums(f) for f in spec["facts"]]) if spec["facts"] else set()
    shown = " ".join([spec["headline_ko"], spec["summary_ko"], b.get("left_ko", ""), b.get("right_ko", "")])
    bad = sorted(_nums(shown) - allowed)
    if bad:
        errs.append(f"facts 밖 숫자: {bad}")
    if len(cands) == 3 and not any("비어" in e for e in errs):
        try:
            p = assemble_prompt(spec)
        except Exception as e:  # noqa: BLE001
            errs.append(f"프롬프트 조립 실패: {e}")
        else:
            for tok in ("LEFT HALF", "RIGHT HALF", "lightning-bolt", "No text"):
                if tok not in p:
                    errs.append(f"프롬프트에 '{tok}' 없음")
            if len(p) > 1200:
                errs.append(f"프롬프트 {len(p)}자 > 1200")
            from ai_gateway.quality_gate import find_hand_prompts
            hits = find_hand_prompts({"image_prompt": p, "negative_prompt": spec["negative_prompt_en"]})
            if hits:
                errs.append(f"손 게이트: {hits}")
    return errs


# ------------------------------------------------------------------ ComfyUI 플레이트
def _ensure_comfy(adapter, wait_s: int = 120) -> bool:
    if adapter.is_up():
        return True
    import subprocess
    try:
        subprocess.Popen(["cmd", "/c", "start", "", "/min", str(COMFY_BAT)], cwd=str(COMFY_BAT.parent))
    except OSError:
        return False
    end = time.time() + wait_s
    while time.time() < end:
        time.sleep(5)
        if adapter.is_up():
            return True
    return False


def _installed_models() -> list[dict]:
    from ai_gateway.registry import detect_installed
    return detect_installed()


def _comfy_adapter():
    from ai_gateway.adapters.comfyui_image import ComfyImageAdapter
    from ai_gateway.registry import COMFY_URL
    return ComfyImageAdapter(COMFY_URL)


def slugify(spec: dict) -> str:
    return "c%s_%s" % (spec.get("chosen", 1), hashlib.sha1(spec["topic_ko"].encode("utf-8")).hexdigest()[:6])


def generate_plate(prompt: str, spec: dict, out_dir, adapter=None, models=None,
                   prefer: str | None = None) -> tuple[Path, dict]:
    """체인(installed && commercial_ok) 순서로 시도. 전멸이면 RuntimeError."""
    from ai_gateway.adapters.base import ImageRequest
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    models = models if models is not None else _installed_models()
    imgs = {m["id"]: m for m in models if m.get("kind") == "image"}
    order = []
    if prefer and imgs.get(prefer, {}).get("installed"):
        order.append(imgs[prefer])
    for mid in CHAIN:
        m = imgs.get(mid)
        if m and m.get("installed") and m.get("commercial_ok") is True and m not in order:
            order.append(m)
    if not order:
        raise RuntimeError("사용 가능한 이미지 모델 없음")
    adapter = adapter or _comfy_adapter()
    if not _ensure_comfy(adapter):
        raise RuntimeError("ComfyUI 가 120초 안에 뜨지 않음")
    h8 = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:8]
    errors = []
    for m in order:
        out = out_dir / f"plate_{slugify(spec)}_{m['id']}_{h8}.png"
        req = ImageRequest(model=m["id"], prompt=prompt, seed=int(spec.get("seed", 355)), width=PLATE_W,
                           height=PLATE_H, steps=None, negative=spec.get("negative_prompt_en", NEG_DEFAULT),
                           out_path=str(out), timeout_sec=300)
        t0 = time.time()
        r = adapter.generate(m, req)
        if r.ok and r.path:
            return Path(r.path), {"model": m["id"], "seed": req.seed, "elapsed": round(time.time() - t0, 1),
                                  "size": [PLATE_W, PLATE_H], "failed_before": errors}
        errors.append(f"{m['id']}: {r.error}")
    raise RuntimeError("모든 모델 실패: " + " | ".join(errors))


# ------------------------------------------------------------------ 합성
def _font(size: int, bold: bool = True):
    from PIL import ImageFont
    for path in ((FONT_BOLD, FONT_REG) if bold else (FONT_REG, FONT_BOLD)):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def _fit(draw, text, size, max_w, min_size):
    while size > min_size:
        f = _font(size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return _font(min_size)


def _grade(arr, half, sat, dr, dg, db, bright):
    import numpy as np
    gray = arr.mean(axis=2, keepdims=True)
    a = gray + (arr - gray) * sat
    a = a + np.array([dr, dg, db], dtype=np.float32)
    return a * bright


def _bolt_points(W, H, s):
    amp = 10 * s
    n = 9
    return [(W / 2 + (amp if i % 2 else -amp), H * i / (n - 1)) for i in range(n)]


def compose(plate, spec: dict, w: int, h: int, out_dir=None) -> Path:
    from PIL import Image, ImageDraw, ImageFilter
    import numpy as np
    s = w / 1920
    im = Image.open(plate).convert("RGB").resize((w, h), Image.LANCZOS)
    a = np.asarray(im, dtype=np.float32)
    half = w // 2
    a[:, :half] = _grade(a[:, :half], "L", 0.62, 0, 0, 12, 0.94)
    a[:, half:] = _grade(a[:, half:], "R", 1.10, 14, 6, 0, 1.02)
    yy = np.clip(1 - np.linspace(0, 1, h) / 0.46, 0, 1)[:, None, None]
    a = a * (1 - 0.42 * yy)
    im = Image.fromarray(a.clip(0, 255).astype("uint8"))
    # 분할선 + 블러 그림자
    pts = _bolt_points(w, h, s)
    sh = Image.new("L", (w, h), 0)
    ImageDraw.Draw(sh).line(pts, fill=255, width=max(2, int(8 * s * 2.2)), joint="curve")
    sh = sh.filter(ImageFilter.GaussianBlur(max(2, 14 * s)))
    im = Image.composite(Image.new("RGB", (w, h), (0, 0, 0)), im, sh.point(lambda v: int(v * 0.35)))
    d = ImageDraw.Draw(im)
    d.line(pts, fill=WHITE, width=max(3, int(8 * s) + 2), joint="curve")
    d.line(pts, fill=INK, width=max(2, int(8 * s)), joint="curve")
    # 배지
    bh, rad, pad = int(84 * s), int(20 * s), int(26 * s)
    bf = _font(int(40 * s))
    b = spec["badges"]

    def badge(text, right, bg, fg):
        tw = d.textlength(text, font=bf)
        bw = int(tw + 2 * pad)
        x1 = int(w - 64 * s - bw) if right else int(64 * s)
        y1 = int(56 * s)
        d.rounded_rectangle((x1, y1, x1 + bw, y1 + bh), radius=rad, fill=bg)
        d.text((x1 + pad, y1 + bh / 2), text, font=bf, fill=fg, anchor="lm")
        return y1 + bh
    bottoms = [badge(b["left_ko"], False, BLUE, WHITE), badge(b["right_ko"], True, GOLD, INK)]
    # 헤드라인 1줄
    maxw = int(w - 128 * s)
    hf = _fit(d, spec["headline_ko"], int(118 * s), maxw, int(84 * s))
    hy = int(180 * s)
    d.text((int(64 * s), hy), spec["headline_ko"], font=hf, fill=WHITE, stroke_width=int(12 * s), stroke_fill=INK)
    bottoms.append(d.textbbox((int(64 * s), hy), spec["headline_ko"], font=hf, stroke_width=int(12 * s))[3])
    # 요약
    sf = _font(int(56 * s))
    sy = BAR_TOP[w] + int(28 * s)
    d.text((w / 2, sy), spec["summary_ko"], font=sf, fill=WHITE, stroke_width=int(8 * s),
           stroke_fill=INK, anchor="ma")
    out_dir = Path(out_dir) if out_dir else Path(plate).parent
    out = out_dir / f"contrast_{slugify(spec)}_{w}x{h}.png"
    im.save(out)
    return out


def check_image(path, w: int, h: int) -> list[str]:
    from PIL import Image
    import numpy as np
    errs = []
    im = Image.open(path).convert("RGB")
    if im.size != (w, h):
        return [f"크기 {im.size} != {(w, h)}"]
    a = np.asarray(im, dtype=np.float32)
    half = w // 2
    L, R = a[:, :half], a[:, half:]
    lbr = float(L[..., 2].mean() - L[..., 0].mean())
    rrb = float(R[..., 0].mean() - R[..., 2].mean())
    if lbr < 8:
        errs.append(f"좌반 B-R={lbr:.1f} < 8")
    if rrb < 8:
        errs.append(f"우반 R-B={rrb:.1f} < 8")
    top = a[: SAFE_TOP.get(w, int(h / 2))]
    if float((top.min(axis=2) > 235).mean()) <= 0.002:
        errs.append("상단 글자·배지 픽셀 없음")
    if float(a.std()) <= 10:
        errs.append("표준편차 <= 10")
    return errs


# ------------------------------------------------------------------ 실행
def _report_and_drive(out_dir: Path, report: dict, files: list[Path]) -> None:
    rp = out_dir / f"report_{slugify(report['spec'])}.json"
    report["drive"] = str(DRIVE_DIR) if DRIVE_DIR.parent.exists() else "missing"
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if report["drive"] != "missing":
        try:
            DRIVE_DIR.mkdir(parents=True, exist_ok=True)
            for f in files + [rp]:
                shutil.copy2(f, DRIVE_DIR / f.name)
        except OSError:
            report["drive"] = "missing"


def run(args) -> int:
    out_dir = Path(args.out)
    if args.spec:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    elif args.topic:
        try:
            spec = build_spec(args.topic, args.number or "", args.contrast or "")
        except Exception as e:  # noqa: BLE001
            print(f"LLM 실패: {e}")
            return 3
    else:
        print("--spec 또는 --topic 필요")
        return 2
    if args.candidate:
        spec["chosen"] = args.candidate
    if args.seed is not None:
        spec["seed"] = args.seed
    errs = validate_spec(spec)
    if errs:
        print("스펙 위반:\n- " + "\n- ".join(errs))
        return 2
    if args.check:
        print("스펙 OK")
        return 0
    out_dir.mkdir(parents=True, exist_ok=True)
    prompt = assemble_prompt(spec)
    report = {"spec": spec, "prompt": prompt, "qa": {}, "files": []}
    if args.dry_run:
        (out_dir / f"spec_{slugify(spec)}.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2),
                                                            encoding="utf-8")
        print("dry-run: 스펙 저장")
        return 0
    try:
        plate, meta = generate_plate(prompt, spec, out_dir, prefer=args.comfy_model)
    except Exception as e:  # noqa: BLE001
        print(f"플레이트 실패: {e}")
        return 4
    report["plate"] = {"path": str(plate), **meta}
    sizes = {"both": [(1920, 1080), (1280, 720)], "1920": [(1920, 1080)], "720": [(1280, 720)]}[args.mode]
    outs = []
    try:
        for w, h in sizes:
            p = compose(plate, spec, w, h, out_dir)
            report["qa"][p.name] = check_image(p, w, h)
            outs.append(p)
    except Exception as e:  # noqa: BLE001
        print(f"합성 실패: {type(e).__name__}: {e}")
        return 5
    report["files"] = [str(p) for p in outs]
    _report_and_drive(out_dir, report, outs)
    print(json.dumps({"plate": str(plate), "files": report["files"], "qa": report["qa"]}, ensure_ascii=False))
    return 0 if not any(report["qa"].values()) else 5


def selftest() -> int:
    seed = {"topic_ko": "t", "number_ko": "만 원", "contrast_ko": "c", "facts": ["만 원", "10%"],
            "candidates": [{"id": i, "left_ko": f"l{i}", "right_ko": f"r{i}", "left_scene_en": "a cold counter",
                            "right_scene_en": "a warm counter"} for i in (1, 2, 3)],
            "chosen": 2, "headline_ko": "만 원으로 뭐가 살까?", "summary_ko": "같은 만 원",
            "badges": {"left_ko": "내 만 원", "right_ko": "상위 10%"}, "negative_prompt_en": NEG_DEFAULT, "seed": 355}
    assert validate_spec(seed) == [], validate_spec(seed)
    assert assemble_prompt(seed) == assemble_prompt(seed)
    assert SAFE_TOP == {1920: 540, 1280: 360} and BAR_TOP == {1920: 960, 1280: 640}
    assert _nums("4억 9,700만 47%") == {"4", "9700", "47"}
    assert parse_json_loose('설명 ```json\n{"a": 1}\n``` 끝') == {"a": 1}
    bad = dict(seed, headline_ko="가" * 17)
    assert validate_spec(bad)
    print("selftest OK")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec")
    ap.add_argument("--out", default="output/contrast_355")
    ap.add_argument("--topic")
    ap.add_argument("--number")
    ap.add_argument("--contrast")
    ap.add_argument("--candidate", type=int)
    ap.add_argument("--mode", choices=("both", "1920", "720"), default="both")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--comfy-model")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-image")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.check_image:
        im_w = __import__("PIL.Image", fromlist=["Image"]).open(args.check_image).size
        errs = check_image(args.check_image, *im_w)
        print("OK" if not errs else "\n".join(errs))
        return 0 if not errs else 5
    if args.offline and not args.spec:
        print("--offline 은 --spec 필수")
        return 2
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
