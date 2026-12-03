"""비포 -> 애프터 빠른 컷 전환 (Phase 24).

Wan/LTX I2V 는 '끈을 당기면 야채가 다져진다', '세제가 거품으로 변한다' 같은 물리적 인과(기계 작동·조리 변화·세척 결과)를
억지로 움직이면 형태가 뭉개지고 어색하다. 이런 씬은 I2V 를 만들지 않고
  before 상태 이미지 -> after 결과 이미지
두 장을 0.7~0.9초 단위로 빠르게 번갈아 컷 전환하고, before -> after 로 바뀌는 순간마다 snap 효과음을 넣는다.

씬 설정 (project.json scenes[i]):
  "mode": "before_after"            (또는 "action_type": "mechanical")
  "prompt_before" / "prompt_after"  FLUX 영문 프롬프트 (없으면 대본 키워드로 초안)
  "image_before" / "image_after"    image 단계가 채운다 (img/sXX.png = before, img/sXX_after.png = after, 같은 seed)
  "ba_cut": 0.8                     컷 길이(초), 0.7~0.9 로 고정(clamp)

주문서: "before_after": [{"match": "3초 만에 다져져요", "before": "...", "after": "..."}, {"scene": "s05"}]
  (match = 씬 대본에 들어 있는 문구, scene = "s05" 또는 1부터 세는 번호. before/after 는 생략 가능)

project.json 의 클립은 그대로(씬당 1개) 두고, 렌더용 사본에서만 컷을 쪼갠다 (timeline.tempo_expand 와 같은 방식).
"""
from __future__ import annotations

import copy
import re

CUT_MIN, CUT_MAX, CUT_DEFAULT = 0.7, 0.9, 0.8
PUNCH = 1.12            # 같은 after 컷이 두 번 이어질 때 두 번째 컷을 펀치인해서 '컷이 바뀐 느낌'을 준다
SFX_KIND = "snap"


def is_ba(scene: dict | None) -> bool:
    if not scene:
        return False
    return str(scene.get("mode") or "").lower() == "before_after" or \
        str(scene.get("action_type") or "").lower() == "mechanical"


def cut_sec(scene: dict) -> float:
    try:
        v = float(scene.get("ba_cut") or CUT_DEFAULT)
    except (TypeError, ValueError):
        v = CUT_DEFAULT
    return max(CUT_MIN, min(CUT_MAX, v))


# --------------------------------------------------------------------- 프롬프트 초안
NO_TEXT = "no text, no letters, no words, no signage"
# (대본 키워드, before 상태, after 결과). 위에서부터 처음 맞는 것 하나만 쓴다.
STATES = [
    (("다지", "다져", "채소", "양파", "마늘", "야채", "chop"),
     "filled with whole peeled onions and garlic cloves, uncut raw vegetables inside the clear bowl",
     "filled with finely minced onions and garlic, evenly chopped small pieces inside the clear bowl"),
    (("거품", "세제", "폼", "펌프", "디스펜서"),
     "with clear liquid soap inside, a hand about to press it, no foam yet",
     "dispensing a thick fluffy mound of white foam onto the palm, rich dense bubbles"),
    (("세척", "설거지", "얼룩", "기름때", "때", "청소", "닦", "물걸레", "걸레"),
     "next to a dirty greasy stained surface, visible grime and stains",
     "next to a spotless shiny clean surface, stains completely removed, fresh and bright"),
    (("조리", "익", "끓", "삶", "찜", "굽", "구워", "튀", "데우", "요리", "스프", "국"),
     "with raw uncooked ingredients inside, before cooking",
     "with fully cooked steaming hot food inside, finished dish, light steam rising"),
    (("건조", "말리", "말려", "빨래"),
     "with damp wet items inside, before drying",
     "with completely dry fluffy items inside, after drying"),
]
GENERIC = ("in its starting state before use, untouched, ready to use",
           "showing the clear finished result right after use")


def draft_prompts(product: str, text: str) -> tuple[str, str]:
    """(before, after) 영문 프롬프트 초안. 같은 구도·같은 seed 로 만들도록 구도 문구를 똑같이 쓴다."""
    pre, post = GENERIC
    for keys, b, a in STATES:
        if any(k in (text or "") for k in keys):
            pre, post = b, a
            break
    frame = ("same fixed camera angle, centered composition, on a wooden kitchen countertop, bright soft daylight, "
             "sharp focus, photorealistic, vertical 9:16")
    return (f"Close-up of a {product} {pre}, {frame}, {NO_TEXT}",
            f"Close-up of the same {product} {post}, {frame}, {NO_TEXT}")


# --------------------------------------------------------------------- 주문서 -> 씬 설정
def _find_scene(scenes: list[dict], entry: dict) -> dict | None:
    sc = entry.get("scene")
    if isinstance(sc, int) or (isinstance(sc, str) and sc.isdigit()):
        i = int(sc) - 1
        return scenes[i] if 0 <= i < len(scenes) else None
    if isinstance(sc, str) and sc:
        return next((s for s in scenes if s["id"] == sc), None)
    m = re.sub(r"\s+", "", str(entry.get("match") or ""))
    if m:
        for s in scenes:                      # 씬 대본 안에 문구가 통째로 있거나, (긴 씬 분할로) 씬 대본이 문구 일부일 때
            body = re.sub(r"\s+", "", s.get("narration", ""))
            if m in body or (len(body) >= 4 and body.rstrip(".?!") in m):
                return s
    return None


def apply_order(project: dict, entries, product_en: str | None = None) -> tuple[list[str], list[str]]:
    """주문서의 before_after 목록 -> 씬 설정. (적용된 씬 id, 경고) 반환."""
    done, warns = [], []
    if not isinstance(entries, list):
        return done, warns
    product = product_en or "product"
    for e in entries:
        if isinstance(e, (str, int)):
            e = {"scene": e} if (isinstance(e, int) or re.fullmatch(r"s\d{2}|\d+", str(e))) else {"match": e}
        if not isinstance(e, dict):
            continue
        sc = _find_scene(project["scenes"], e)
        if sc is None:
            warns.append(f"before_after: 맞는 씬을 찾지 못했습니다: {e.get('scene') or e.get('match')}")
            continue
        if str(e.get("mode") or "before_after") == "off":
            for k in ("mode", "action_type"):
                sc.pop(k, None)
            continue
        sc["mode"] = "before_after"
        if e.get("action_type"):
            sc["action_type"] = str(e["action_type"])
        db, da = draft_prompts(product, sc.get("narration", ""))
        sc["prompt_before"] = str(e.get("before") or sc.get("prompt_before") or db)
        sc["prompt_after"] = str(e.get("after") or sc.get("prompt_after") or da)
        if e.get("cut"):
            sc["ba_cut"] = float(e["cut"])
        done.append(sc["id"])
    return done, warns


# --------------------------------------------------------------------- 렌더용 컷 계획
def plan_cuts(dur: float, fps: int, cut: float = CUT_DEFAULT) -> list[tuple[str, int]]:
    """씬 길이 dur -> [(before|after, 프레임 수)]. 컷은 0.7~0.9초, 최소 2컷(before, after), before 로 시작해
    번갈아 가며 마지막은 항상 after (결과를 보여 주고 끝난다). 홀수 컷이면 마지막 두 컷이 after (두 번째는 펀치인)."""
    total_f = max(2, int(round(dur * fps)))
    lo, hi = int(round(CUT_MIN * fps)), int(round(CUT_MAX * fps))
    n = max(2, int(round(total_f / max(1, round(cut * fps)))))
    while n > 2 and total_f // n < lo:
        n -= 1
    while total_f // n > hi:
        n += 1
    base = total_f // n
    out = []
    for k in range(n):
        f = base + (total_f - base * n if k == n - 1 else 0)
        out.append(("before" if k % 2 == 0 else "after", f))
    if n % 2 == 1:                            # 홀수: B A B -> B A A (마지막은 결과)
        out[-1] = ("after", out[-1][1])
    return out


def _scene_images(scene: dict):
    from studio.core.paths import ROOT
    b, a = scene.get("image_before") or scene.get("image"), scene.get("image_after")
    if b and a and (ROOT / b).exists() and (ROOT / a).exists():
        return b, a
    return None


def expand(project: dict, check_files: bool = True) -> tuple[dict, list[str], list[float]]:
    """렌더용 사본: before_after 씬의 클립을 before/after 정지 컷으로 쪼갠다 (총 길이·프레임 격자 보존).

    반환: (새 project, 적용된 씬 id 목록, before->after 전환 시각 목록[초])
    이미지가 둘 다 없으면 그 씬은 건드리지 않는다 (기존 클립 그대로 = 안전한 폴백).
    """
    from studio.core import timeline
    scenes = {s["id"]: s for s in project.get("scenes", [])}
    fps = project["meta"]["fps"]
    out, applied, switches = [], [], []
    t = 0.0
    for c in project["clips"]:
        d = timeline.clip_duration(c)
        sc = scenes.get(c["scene_id"])
        imgs = None
        if is_ba(sc):
            imgs = _scene_images(sc) if check_files else (sc.get("image_before") or sc.get("image"), sc.get("image_after"))
            if imgs and not all(imgs):
                imgs = None
        if not imgs:
            out.append(c)
            t += d
            continue
        src = {"before": imgs[0], "after": imgs[1]}
        pos_f = int(round(t * fps))
        prev = None
        for k, (state, f) in enumerate(plan_cuts(d, fps, cut_sec(sc))):
            nc = copy.deepcopy(c)
            nc.update({"id": c["id"] if k == 0 else f"{c['id']}_ba{k + 1}", "kind": "still", "src": src[state],
                       "in": 0.0, "out": round(f / fps, 6), "speed": 1.0, "freeze_tail": 0.0, "ba": state})
            nc.pop("zoom", None)
            nc.pop("reverse", None)
            if k > 0:
                nc["transition"] = {"type": "cut", "duration": 0.0}
                nc["_sub"] = True
            if prev == "after" and state == "after":
                nc["zoom"] = PUNCH
            if prev == "before" and state == "after":
                switches.append(round(pos_f / fps, 3))
            out.append(nc)
            pos_f += f
            prev = state
        applied.append(c["scene_id"])
        t += d
    if not applied:
        return project, [], []
    p2 = copy.deepcopy(project)
    p2["clips"] = out
    return p2, applied, switches


def switch_times(project: dict) -> list[float]:
    """before -> after 로 바뀌는 시각 (효과음 snap 위치). 이미지가 없는 씬은 제외 (렌더와 같은 판단)."""
    return expand(project)[2]
