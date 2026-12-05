"""실제 상품 사진 모드 (Phase 66, real_photo_mode).

AI 가 제품을 새로 그리면 모양·로고·질감이 실제 상품과 달라 이질감이 생긴다. 주문서에
  "real_photo_mode": true,
  "reference_images": ["kits/<kit>/photos/1.jpg", "https://...coupangcdn.com/...jpg", ...]
를 주면 FLUX/z_image 가상 제품 생성과 Wan/LTX I2V 를 건너뛰고,
  실제 사진 → 9:16 배경 맞춤(흐린 배경 + 가운데 원본) → 부드러운 Ken Burns 줌/패닝 → 빠른 컷 전환
으로 만든다. 컷 길이는 ai_gateway/presets/coupang_rhythm.json (쿠팡 인기 쇼츠 실측 리듬)을 따른다:
  (Phase 72) 첫 훅 컷 0.9~1.2초 · 본문 1.2~1.6초, 컷 경계는 가까운 자막 시작(±0.35초)에 맞추고 2컷마다 kitchen_snap.
  컷마다 줌인 → 왼쪽 패닝 → 디테일 포커스(focus_detail, 1.35~1.45배 크롭) → 줌아웃 … 으로 초점 영역을 바꾼다.
  음성(Qwen3-TTS 소희)·동적 자막까지 한 번에 만드는 완성본은 studio/pipeline/focus_short.py (Phase 72).

project.json 에는 씬당 still 클립 1개만 남기고(대본 길이 맞춤 그대로), 렌더용 사본에서만 컷을 쪼갠다
(before_after.expand · timeline.tempo_expand 와 같은 방식).

씬 설정: "mode": "real_photo", "skip_generate": true, "real_images": [img/real_01.png, ...]
선택 키: 주문서 "real_photo_fit": "blur"(기본) | "white" , "real_photo_scenes": ["s01", 3]  (생략 = 전 씬)
         reference_images 항목을 {"path": "...", "scenes": ["s02"]} 로 주면 그 씬에만 쓴다.
"""
from __future__ import annotations

import copy
import json
import re
import urllib.request
from pathlib import Path

from studio.core.paths import ROOT

PRESET = ROOT / "ai_gateway" / "presets" / "coupang_rhythm.json"
DEFAULT_RHYTHM = {   # Phase 72(작업 지시서 #66): 첫 컷 0.9~1.2초 · 본문 1.2~1.6초
    "hook_cut_sec": [0.9, 1.2], "hook_cut_target_sec": 1.0, "body_cut_sec": [1.2, 1.6], "body_cut_target_sec": 1.4,
    "caption_snap_sec": 0.35,
    "motion": {"zoom_range": [1.0, 1.08], "pan_px_ratio": 0.05, "focus_zoom": [1.35, 1.45],
               "cycle": ["zoom_in", "pan_left", "focus_detail", "zoom_out", "pan_right", "focus_detail"]},
    "sfx": {"kind": "kitchen_snap", "every_n_cuts": 2},
}
# focus_detail 컷의 초점(화면 비율). fit_9x16 은 상품을 화면 위쪽 44% 중심에 두므로 그 주변 디테일을 돌아가며 본다.
FOCUS_POINTS = [(0.5, 0.40), (0.33, 0.46), (0.67, 0.42), (0.5, 0.52)]
MIN_CUT = 0.8            # 이보다 짧은 컷은 만들지 않는다 (사진이 읽히지 않음)
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")


def load_rhythm(path: Path | None = None) -> dict:
    p = Path(path or PRESET)
    data = {}
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
    out = {**DEFAULT_RHYTHM, **{k: v for k, v in data.items() if v is not None}}
    out["motion"] = {**DEFAULT_RHYTHM["motion"], **(data.get("motion") or {})}
    out["sfx"] = {**DEFAULT_RHYTHM["sfx"], **(data.get("sfx") or {})}
    return out


def is_rp(scene: dict | None) -> bool:
    return bool(scene) and str(scene.get("mode") or "").lower() == "real_photo"


def enabled(order: dict) -> bool:
    return bool(order.get("real_photo_mode")) and bool(order.get("reference_images"))


# --------------------------------------------------------------------- 9:16 배경 맞춤
def fit_9x16(src: Path, dst: Path, w: int = 1080, h: int = 1920, bg: str = "blur") -> Path:
    """원본 사진을 자르지 않고 9:16 안에 넣는다. 배경 = 같은 사진을 꽉 채워 흐리게·어둡게(blur) 또는 흰색(white).
    상품은 화면 위쪽 44% 지점 중심 (아래 자막 띠를 피한다), 가로 94%·세로 68% 안."""
    from PIL import Image, ImageFilter, ImageEnhance, ImageOps
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    if bg == "white":
        canvas = Image.new("RGB", (w, h), (248, 248, 246))
    else:
        s = max(w / im.width, h / im.height)
        cover = im.resize((max(w, round(im.width * s)), max(h, round(im.height * s))), Image.LANCZOS)
        l, t = (cover.width - w) // 2, (cover.height - h) // 2
        canvas = cover.crop((l, t, l + w, t + h)).filter(ImageFilter.GaussianBlur(42))
        canvas = ImageEnhance.Brightness(canvas).enhance(0.62)
    s = min(w * 0.94 / im.width, h * 0.68 / im.height)
    fg = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    x = (w - fg.width) // 2
    y = max(0, min(h - fg.height, round(h * 0.44 - fg.height / 2)))
    if bg != "white":   # 은은한 그림자 (사진이 배경에서 떠 보이게)
        sh = Image.new("L", (fg.width + 60, fg.height + 60), 0)
        sh.paste(150, (30, 30, 30 + fg.width, 30 + fg.height))
        sh = sh.filter(ImageFilter.GaussianBlur(18))
        canvas.paste((0, 0, 0), (x - 30, y - 18), sh)
    canvas.paste(fg, (x, y))
    dst.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dst)
    return dst


def _resolve(ref: str, bases: list[Path], cache_dir: Path) -> tuple[Path | None, str | None]:
    if re.match(r"https?://", ref, re.I):
        name = re.sub(r"[^A-Za-z0-9._-]", "_", ref.split("?")[0].rstrip("/").split("/")[-1])[-60:] or "img"
        if not name.lower().endswith(IMG_EXT):
            name += ".jpg"
        dst = cache_dir / ("dl_" + name)
        if not dst.exists():
            try:
                req = urllib.request.Request(ref, headers={"User-Agent": "Mozilla/5.0 (shorts-maker)"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = r.read()
                cache_dir.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(data)
            except Exception as e:
                return None, f"다운로드 실패 {ref[:80]}: {e}"
        return dst, None
    p = Path(ref)
    cands = [p] if p.is_absolute() else [b / p for b in bases]
    for c in cands:
        if c.is_file():
            return c, None
    return None, f"사진을 찾지 못했습니다: {ref}"


def _scene_index(scenes: list[dict], key) -> int | None:
    if isinstance(key, int) or (isinstance(key, str) and key.isdigit()):
        i = int(key) - 1
        return i if 0 <= i < len(scenes) else None
    return next((i for i, s in enumerate(scenes) if s["id"] == key), None)


def apply_order(project: dict, order: dict, img_dir: Path | None = None,
                base_dirs: list[Path] | None = None) -> tuple[list[str], list[str]]:
    """주문서 real_photo_mode → 사진 9:16 맞춤 + 씬/클립 설정. (적용 씬 id, 경고) 반환."""
    warns: list[str] = []
    if not enabled(order):
        return [], warns
    from studio.core.paths import KitPaths
    kit = order.get("kit")
    img_dir = Path(img_dir) if img_dir else KitPaths(kit).img
    bases = [*(base_dirs or []), ROOT]
    if kit:
        bases.append(ROOT / "kits" / kit)
    scenes = project["scenes"]
    bg = "white" if str(order.get("real_photo_fit") or "").lower() == "white" else "blur"
    pool: list[str] = []
    pinned: dict[int, list[str]] = {}
    for k, ref in enumerate(order["reference_images"]):
        only = None
        if isinstance(ref, dict):
            only = ref.get("scenes")
            ref = ref.get("path") or ref.get("url") or ""
        src, err = _resolve(str(ref), bases, img_dir / "real_src")
        if err:
            warns.append("real_photo: " + err)
            continue
        dst = img_dir / f"real_{k + 1:02d}.png"
        try:
            fit_9x16(src, dst, project["meta"].get("width", 1080), project["meta"].get("height", 1920), bg)
        except Exception as e:
            warns.append(f"real_photo: 사진을 열 수 없습니다 ({ref}): {e}")
            continue
        rel = dst.relative_to(ROOT).as_posix()
        if only:
            for key in (only if isinstance(only, list) else [only]):
                i = _scene_index(scenes, key)
                if i is None:
                    warns.append(f"real_photo: 없는 씬 {key}")
                else:
                    pinned.setdefault(i, []).append(rel)
        else:
            pool.append(rel)
    if not pool and not pinned:
        warns.append("real_photo: 쓸 수 있는 사진이 없어 기존(AI 생성) 방식으로 진행합니다.")
        return [], warns
    targets = order.get("real_photo_scenes")
    idx = [i for i in (_scene_index(scenes, t) for t in targets) if i is not None] if targets else range(len(scenes))
    done = []
    for i in idx:
        sc = scenes[i]
        imgs = pinned.get(i) or pool or [p for v in pinned.values() for p in v]
        sc["mode"] = "real_photo"
        sc["skip_generate"] = True
        sc["real_images"] = imgs
        sc["image"] = imgs[0]
        sc.pop("action_type", None)
        for c in project["clips"]:
            if c["scene_id"] == sc["id"]:
                d = round(_dur(c), 4)
                c.update({"kind": "still", "src": imgs[0], "in": 0.0, "out": d, "speed": 1.0, "freeze_tail": 0.0})
        done.append(sc["id"])
    ex = project.setdefault("export", {})
    ex["real_photo"] = {"enabled": True, "rhythm": PRESET.relative_to(ROOT).as_posix(), "photos": len(pool) +
                        sum(len(v) for v in pinned.values())}
    return done, warns


def _dur(c: dict) -> float:
    from studio.core import timeline
    return timeline.clip_duration(c)


# --------------------------------------------------------------------- 컷 계획
def plan_scene(dur: float, fps: int, rh: dict, hook: bool, cues: list[int] | None = None) -> list[int]:
    """씬 하나의 컷 프레임 목록. cues = 씬 안 자막 시작(씬 시작 기준 프레임).

    앞에서부터 컷을 하나씩 정한다: 다음 경계 후보 중 [lo, hi] 길이 안에 드는 자막 시작이 있으면 목표 길이에
    가장 가까운 자막 시작에서 자르고(자막과 컷이 같이 바뀜), 없으면 목표 길이에서 자른다.
    hook=True 면 첫 컷은 훅 범위(1.5~2.0초) 안에서 같은 규칙. 모든 컷 ≥ MIN_CUT, 합 = 씬 길이."""
    total_f = max(1, int(round(dur * fps)))
    F = lambda s: int(round(float(s) * fps))  # noqa: E731
    lo_b, hi_b = (F(x) for x in rh["body_cut_sec"])
    tgt_b = F(rh.get("body_cut_target_sec") or (rh["body_cut_sec"][0] + rh["body_cut_sec"][1]) / 2)
    lo_h, hi_h = (F(x) for x in rh["hook_cut_sec"])
    tgt_h = F(rh.get("hook_cut_target_sec") or (rh["hook_cut_sec"][0] + rh["hook_cut_sec"][1]) / 2)
    min_f, win = F(MIN_CUT), F(rh.get("caption_snap_sec", 0.35))
    cues = sorted(set(c for c in (cues or []) if 0 < c < total_f))
    out, cur = [], 0
    while True:
        first = hook and not out
        lo, hi, tgt = (lo_h, hi_h, tgt_h) if first else (lo_b, hi_b, tgt_b)
        rest = total_f - cur
        tail = min_f if first else lo_b      # 자르고 남는 컷의 최소 길이 (훅 뒤는 MIN_CUT, 본문은 본문 하한)
        if rest <= max(hi, int(tgt * 1.15)):  # 한 컷으로 충분 (Phase 72: 상한을 넘는 긴 컷을 만들지 않는다)
            out.append(rest)
            break
        if rest < lo + tail:                 # 둘로 나누면 한쪽이 너무 짧다 → 상한 근처면 한 컷, 아니면 반반
            if rest <= hi + F(0.3):
                out.append(rest)
                break
            out += [rest // 2, rest - rest // 2]
            break
        cand = [c for c in cues if lo <= c - cur <= hi and total_f - c >= tail
                and abs(c - (cur + tgt)) <= max(win, (hi - lo) // 2)]
        b = min(cand, key=lambda c: abs(c - (cur + tgt))) if cand else cur + max(lo, min(tgt, rest - tail))
        out.append(b - cur)
        cur = b
    return out


def _kb(move: str, rh: dict, k: int, single: bool) -> dict:
    z0, z1 = (float(x) for x in rh["motion"]["zoom_range"])
    pan = float(rh["motion"].get("pan_px_ratio", 0.05))
    if move == "focus_detail":                       # Phase 72: 디테일 크롭 (전체 → 부분으로 초점 이동)
        f0, f1 = (float(x) for x in rh["motion"].get("focus_zoom", [1.35, 1.45]))
        fx, fy = FOCUS_POINTS[(k // 2) % len(FOCUS_POINTS)]
        return {"move": move, "z0": f0, "z1": f1, "fx": fx, "fy": fy}
    if move == "zoom_out":
        kb = {"move": move, "z0": z1, "z1": z0}
    elif move.startswith("pan_"):
        zc = max(z1, 1.0 + 2 * pan + 0.02)          # 패닝은 여유 크롭이 있어야 가장자리가 안 보인다
        kb = {"move": move, "z0": zc, "z1": zc + 0.02, "pan": pan}
    else:
        kb = {"move": "zoom_in", "z0": z0, "z1": z1}
    if single and k % 2 == 1:                        # 사진이 1장이면 홀수 컷은 크게 잡아 '컷이 바뀐 느낌'
        kb["z0"], kb["z1"] = round(kb["z0"] + 0.12, 3), round(kb["z1"] + 0.12, 3)
    return kb


def expand(project: dict, rhythm: dict | None = None) -> tuple[dict, list[str], list[float]]:
    """렌더용 사본: real_photo 씬의 클립을 리듬 템플릿 길이의 사진 컷으로 쪼갠다 (총 길이·프레임 격자 보존).
    반환: (새 project, 적용 씬 id, 컷 전환 시각[초])"""
    scenes = {s["id"]: s for s in project.get("scenes", [])}
    if not any(is_rp(s) for s in scenes.values()):
        return project, [], []
    rh = rhythm or load_rhythm()
    fps = int(project["meta"]["fps"])
    cue_f = sorted({int(round(float(s["start"]) * fps)) for s in project.get("subtitles", []) if s.get("start")})
    cycle = list(rh["motion"]["cycle"]) or ["zoom_in"]
    out, applied, switches = [], [], []
    pos_f, g = 0, 0
    for ci, c in enumerate(project["clips"]):
        d = _dur(c)
        tf = int(round(d * fps))
        sc = scenes.get(c["scene_id"])
        imgs = [p for p in (sc or {}).get("real_images") or [] if (ROOT / p).exists()] if is_rp(sc) else []
        if not imgs:
            out.append(c)
            pos_f += tf
            continue
        frames = plan_scene(d, fps, rh, hook=(ci == 0), cues=[c - pos_f for c in cue_f if pos_f < c < pos_f + tf])
        frames[-1] += tf - sum(frames)              # 반올림 오차는 마지막 컷이 흡수
        for k, f in enumerate(frames):
            nc = copy.deepcopy(c)
            nc.update({"id": c["id"] if k == 0 else f"{c['id']}_rp{k + 1}", "kind": "still",
                       "src": imgs[g % len(imgs)], "in": 0.0, "out": round(f / fps, 6), "speed": 1.0,
                       "freeze_tail": 0.0, "kb": _kb(cycle[g % len(cycle)], rh, g, len(imgs) == 1), "rp": True})
            nc.pop("zoom", None)
            nc.pop("reverse", None)
            if k > 0:
                nc["transition"] = {"type": "cut", "duration": 0.0}
                nc["_sub"] = True
            if pos_f > 0:
                switches.append(round(pos_f / fps, 3))
            out.append(nc)
            pos_f += f
            g += 1
        applied.append(c["scene_id"])
    p2 = copy.deepcopy(project)
    p2["clips"] = out
    return p2, applied, switches


def switch_times(project: dict) -> list[float]:
    """효과음용: 실사진 컷 전환 시각 중 every_n_cuts 번째마다 (너무 잦은 '착' 방지)."""
    rh = load_rhythm()
    sw = expand(project, rh)[2]
    n = max(1, int(rh["sfx"].get("every_n_cuts", 2)))
    return sw[::n]
