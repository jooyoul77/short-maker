"""대본 -> 씬 분할 + project.json 초안 생성 (스펙 §5-1). 규칙 기반, LLM 호출 없음."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from studio.core import timeline
from studio.core.paths import INPUT, ROOT, KitPaths

MAX_SCENE_SEC = 3.5   # v4: 목표 2~3.5초. 이보다 긴 씬은 문장/쉼표/어절 경계에서 자동 분할 (하드 상한 4초)
CPS = 5.2          # 초당 글자수 (스펙 §5-1)
BREATH = 0.25
VID_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
AUD_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}

# 프롬프트 초안용 키워드 사전 (규칙 기반). 사전에 없으면 일반 문장만 쓴다.
KEYWORDS = [
    ("허리", "a person bending over the mop handle, back strain"),
    ("물걸레", "wet floor mopping"),
    ("물통", "refillable water tank"),
    ("당기", "pulling the trigger handle"),
    ("칙", "a burst of water spray on the floor"),
    ("양동이", "a heavy bucket"),
    ("극세사", "microfiber pads"),
    ("패드", "replacement microfiber pads"),
    ("클리너", "cleaning spray bottle"),
    ("세일", "bright warm colors, cheerful mood"),      # "sale" 같은 단어는 FLUX 가 간판·글자로 그린다
    ("리뷰", "happy smiling customer"),
    # "링크"(CTA) 는 키워드 사전에서 뺐다: "call to action / tap the link" 문구가 이미지에 글자로 그려졌다
]


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.?!])\s+", text.strip()) if s.strip()]


def _nospace(s: str) -> int:
    return len(re.sub(r"\s", "", s))


def _group(sentences: list[str], max_words: int, max_chars: int) -> list[list[str]]:
    groups: list[list[str]] = []
    cur: list[str] = []
    for s in sentences:
        cur.append(s)
        words = sum(len(x.split()) for x in cur)
        chars = sum(len(x) for x in cur)
        if words >= max_words or chars >= max_chars:
            groups.append(cur)
            cur = []
    if cur:
        # 마지막 씬이 8어절 미만이면 앞 씬에 합친다
        if groups and sum(len(x.split()) for x in cur) < 8:
            groups[-1].extend(cur)
        else:
            groups.append(cur)
    return groups


def split_scenes(text: str, target: int, max_sec: float | None = MAX_SCENE_SEC) -> tuple[list[str], list[str]]:
    """문장을 반으로 쪼개지 않고 씬 텍스트 목록을 만든다. (scenes, warnings)

    기본은 스펙 규칙(누적 14~24어절 또는 60자). 그 결과가 목표 씬 수보다 적으면
    어절 기준을 24 -> 1로 낮춰 가며 목표에 가장 가까운 분할을 고른다(문장 경계는 유지).
    """
    warns: list[str] = []
    sentences = split_sentences(text)
    best = None
    for max_words in list(range(24, 13, -1)) + list(range(13, 0, -1)):
        max_chars = 60 if max_words >= 14 else max(1, max_words * 4)
        g = _group(sentences, max_words, max_chars)
        if best is None or abs(len(g) - target) < abs(len(best[0]) - target):
            best = (g, max_words)
        if len(g) >= target:
            break
    assert best is not None
    groups, used_words = best
    if used_words < 14:
        warns.append(f"스펙 기본 규칙(14~24어절/60자)으로는 씬이 목표({target})보다 적어 어절 기준을 {used_words}로 낮췄습니다.")
    scenes = [" ".join(g) for g in groups]
    if max_sec:   # v4 템포: 긴 씬을 자동 분할 (목표 씬 수보다 많아질 수 있음)
        tuned = [x for t in scenes for x in split_long(t, max_sec)]
        if len(tuned) != len(scenes):
            warns.append(f"컷 템포: 3.5초를 넘는 씬을 나눠 {len(scenes)}씬 -> {len(tuned)}씬이 되었습니다.")
            return tuned, warns
    if len(scenes) != target:
        why = ""
        if len(sentences) < target:
            why = f" (대본이 {len(sentences)}문장이라 문장을 쪼개지 않는 한 {target}씬은 만들 수 없습니다)"
        warns.append(f"목표 씬 수 {target} 와 다릅니다: 실제 {len(scenes)}씬{why}.")
    return scenes, warns


def split_long(text: str, max_sec: float = MAX_SCENE_SEC) -> list[str]:
    """예상 낭독 시간이 max_sec 를 넘는 씬 텍스트를 균등하게 쪼갠다.

    우선순위: 문장 부호(.?!) -> 쉼표/접속 어미 뒤 -> 어절 경계. 모든 조각이 max_sec 이하가 될 때까지 반복한다.
    """
    if estimate_seconds(text) <= max_sec:
        return [text]
    words = text.split()
    if len(words) < 2:
        return [text]
    total = _nospace(text)
    best_i, best_score = 1, None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        balance = abs(_nospace(a) - _nospace(b))
        bonus = 0 if re.search(r"[.?!]$", words[i - 1]) else (6 if re.search(r"[,，]$", words[i - 1]) else 12)
        # Phase 23: 연결어미(~고/~면/~서) 뒤는 덜, 의존 표현(번·만에·수…) 앞은 더 (예: '서너 | 번' 방지)
        from studio.pipeline.align import break_cost
        bonus += (break_cost(words[i - 1], words[i]) - 1.0) * 4
        score = balance + bonus
        if best_score is None or score < best_score:
            best_i, best_score = i, score
    left, right = " ".join(words[:best_i]), " ".join(words[best_i:])
    return split_long(left, max_sec) + split_long(right, max_sec)


def estimate_seconds(text: str) -> float:
    return round(_nospace(text) / CPS + BREATH, 2)


def _product_en(title: str) -> str:
    return "spray mop" if "밀대" in title or "걸레" in title else "product"


def load_template(name: str) -> dict:
    f = ROOT / "studio" / "templates" / f"{name}.json"
    if not f.exists():
        raise FileNotFoundError(f"템플릿이 없습니다: {f}")
    return json.loads(f.read_text(encoding="utf-8"))


def template_script(tpl: dict, title: str, beats: dict | None = None) -> str:
    """7단계 템플릿의 대본 초안을 이어 붙인다. beats={'hook': '직접 쓴 문장'} 로 단계별 덮어쓰기."""
    beats = beats or {}
    return " ".join(beats.get(b["id"]) or b["script"].replace("{title}", title) for b in tpl["beats"])


NO_TEXT = "no text, no letters, no words, no signage"

# Phase 16: 씬 타입(beat id)별 카메라 무빙 + 화풍 태그 자동 조합 (사용자 키워드와 별개로 항상 덧붙임)
CAMERA_BY_BEAT = {
    "hook": "dolly in",
    "problem": "tracking shot",
    "solution": "slow orbit",
    "kit": "top-down view",
    "price": "dolly in",
    "trust": "tracking shot",
    "cta": "slow orbit",
}
STYLE_BY_BEAT = {
    "hook": "clean studio lighting",
    "problem": "warm 35mm film aesthetic",
    "solution": "clean studio lighting",
    "kit": "clean studio lighting",
    "price": "clean studio lighting",
    "trust": "warm 35mm film aesthetic",
    "cta": "clean studio lighting",
}
# 템플릿 없이 만들 때: 씬 번호 순환 (1번째 씬은 dolly in + 스튜디오 조명)
CAMERA_CYCLE = ["dolly in", "slow orbit", "tracking shot", "top-down view"]
STYLE_CYCLE = ["clean studio lighting", "warm 35mm film aesthetic"]


def camera_style(beat_id: str | None, index: int) -> tuple[str, str]:
    """(카메라 무빙, 화풍 태그). 비트 id 가 있으면 타입별, 없으면 씬 번호 순환."""
    if beat_id and beat_id in CAMERA_BY_BEAT:
        return CAMERA_BY_BEAT[beat_id], STYLE_BY_BEAT[beat_id]
    i = max(index - 1, 0)
    return CAMERA_CYCLE[i % len(CAMERA_CYCLE)], STYLE_CYCLE[i % len(STYLE_CYCLE)]


# Phase 19: LTX-Video 는 짧은 프롬프트에서 움직임이 약하고 품질이 떨어진다 (COMFYUI_LOCAL_GUIDE §5/§11).
# 씬 타입별로 "카메라 이동 + 물리 현상 + 제품 형태 고정" 을 길고 구체적인 영문으로 덧붙인다. 기본은 꺼짐(SHORTS_I2V_LONG=1 로 켠다): A/B 1클립에서는 움직임 차이가 측정되지 않았다.
MOTION_BY_BEAT = {
    "hook": ("the camera pushes in steadily toward the {p} while it turns a few degrees to the right, "
             "a soft highlight travels across its surface, fine dust particles drift through the light"),
    "problem": ("a handheld camera follows the hands as they struggle with the old tool, slight natural shake, "
                "materials in the scene react naturally to every movement, the background stays softly out of focus"),
    "solution": ("the camera slowly orbits around the {p} in use, any steam, mist or liquid in the scene moves naturally "
                 "with the motion, a soft highlight glides along the edges, the {p} stays perfectly still and sharp"),
    "kit": ("the camera drifts slowly across the {p} and each accessory laid out neatly, a gentle sliding motion "
            "left to right, soft shadows shift subtly, every item keeps its exact shape"),
    "price": ("the camera eases in with a slow zoom toward the {p}, warm light brightens gradually, "
              "a soft glow pulses once across the surface, the background stays clean and calm"),
    "trust": ("the camera glides sideways past a smiling person using the {p}, natural hand movement, "
              "hair and clothing sway slightly in a gentle breeze, relaxed everyday atmosphere"),
    "cta": ("the camera pushes in slowly and settles on the {p}, the light warms slightly, "
            "a faint shimmer passes over the surface, then everything holds steady"),
}
MOTION_CYCLE = ["hook", "solution", "kit", "trust"]
STABLE_TAIL = ("stable product edges, consistent shape across all frames, shallow depth of field, "
               "photorealistic, smooth natural motion, no morphing, no logo warping")


def long_motion(beat_id: str | None, index: int, product: str) -> str:
    """씬 타입(없으면 번호 순환)에 맞는 긴 모션 서술. 끄면 빈 문자열."""
    if os.environ.get("SHORTS_I2V_LONG", "0").strip() != "1":
        return ""
    key = beat_id if beat_id in MOTION_BY_BEAT else MOTION_CYCLE[max(index - 1, 0) % len(MOTION_CYCLE)]
    return MOTION_BY_BEAT[key].replace("{p}", product) + ", " + STABLE_TAIL


def _finish(prompt: str, *tags: str) -> str:
    tone = os.environ.get("SHORTS_TONE", "").strip()   # 장르 프리셋 톤(worker 가 주문의 tone 을 넘김)
    if tone:
        tags = (*tags, tone)
    """태그를 (이미 들어 있지 않을 때만) 덧붙이고 no-text 꼬리를 항상 맨 끝에 둔다."""
    base = prompt.replace(", " + NO_TEXT, "").replace(NO_TEXT, "").strip().rstrip(",")
    for t in tags:
        if t and t.lower() not in base.lower():
            base += f", {t}"
    return f"{base}, {NO_TEXT}"


def draft_prompts(title: str, text: str, index: int, beat: dict | None = None,
                  product_en: str | None = None) -> tuple[str, str]:
    kws = [en for ko, en in KEYWORDS if ko in text][:3]
    kw = ", ".join(kws) if kws else "clean home interior"
    p = product_en or _product_en(title)
    cam, style = camera_style(beat["id"] if beat else None, index)
    if beat:  # 템플릿 비트의 영문 프롬프트 기본형 + 대본 키워드 + 카메라/화풍
        extra = f", {kw}" if kws else ""
        img_b = _finish(beat["image"].replace("{product}", p) + extra, style, cam if cam == "top-down view" else "")
        mo = long_motion(beat["id"], index, p)
        i2v_b = _finish(beat["i2v"].replace("{product}", p) + extra + (f", {mo}" if mo else ""), cam, style)
        return img_b, i2v_b
    img = _finish(f"A studio product shot of a {p}, {kw}, light wooden floor, soft daylight, photorealistic, "
                  f"vertical 9:16 composition, stable product shape, no text changes, no logo warping", style)
    mo = long_motion(None, index, p)
    i2v = _finish(f"Smooth slow camera push-in on a {p}, {kw}, natural motion, soft daylight, "
                  f"stable product shape, no text changes" + (f", {mo}" if mo else ""), cam, style)
    return img, i2v


def _seed(kit: str, sid: str) -> int:
    return int(hashlib.sha1(f"{kit}:{sid}".encode()).hexdigest()[:8], 16)


DEFAULT_RATE = "+15%"   # 쇼츠 나레이션 기본 속도 (예전 +8% 는 느렸다)


def _default_source(index: int, sample_video: bool = False) -> Path | None:
    """ComfyUI 없이도 끝까지 가도록 input/ 의 소재를 임시 클립으로 쓴다 (읽기만 한다).

    sample_video=True(기존 mop 킷·SHORTS_SAMPLE_VIDEO=1)일 때만 첫 씬에 input/ 의 샘플 영상을 쓴다.
    새 킷은 모든 씬이 still 이어야 `image`(FLUX) -> `clip --all-stills`(I2V) 가 s01 까지 그 상품 영상으로 새로 만든다
    (예전엔 s01 이 mop 샘플 영상이라 'I2V 결과가 아님' 으로 건너뛰어졌다).
    """
    files = sorted(INPUT.glob("*"))
    vids = [f for f in files if f.suffix.lower() in VID_EXT]
    imgs = [f for f in files if f.suffix.lower() in IMG_EXT]
    if sample_video and index == 1 and vids:
        return vids[0]
    pool = imgs or vids
    if not pool:
        return None
    return pool[(index - (2 if sample_video and vids else 1)) % len(pool)]


def _pick_bgm(kp: KitPaths) -> Path | None:
    for d in (kp.bgm, ROOT / "bgm"):
        if d.is_dir():
            files = sorted(f for f in d.glob("*") if f.suffix.lower() in AUD_EXT)
            if files:
                return files[0]
    return None


def init_project(kit: str, script_path: Path | None, target_scenes: int, force: bool = False,
                 probe_len=None, template: str | None = None, title: str | None = None,
                 beats: dict | None = None, product_en: str | None = None) -> tuple[dict, list[str]]:
    kp = KitPaths(kit)
    if kp.project.exists() and not force:
        raise FileExistsError(f"{kp.project} 가 이미 있습니다. 덮어쓰려면 --force (기존 파일은 .bak으로 보관).")
    data = json.loads(Path(script_path).read_text(encoding="utf-8")) if script_path and Path(script_path).exists() else {}
    tpl = load_template(template) if template else None
    title = title or data.get("product") or ""
    if not title:
        raise ValueError("상품명(--title 또는 script.json 의 product)이 필요합니다.")
    product_en = product_en or data.get("product_en")
    narration = (data.get("narration") or "").strip()
    voice = data.get("voice", "ko-KR-SunHiNeural")
    warns: list[str] = []
    beat_texts: list[str] = []
    if tpl:
        if beats or not narration:  # 마법사: 템플릿 대본 초안(사용자 문구가 있으면 그 단계만 덮어씀)
            beat_texts = [(beats or {}).get(b["id"]) or b["script"].replace("{title}", title) for b in tpl["beats"]]
            narration = " ".join(beat_texts)
            warns.append("대본을 7단계 템플릿 초안으로 채웠습니다. 웹 스튜디오에서 각 씬 문장을 실제 내용으로 고쳐 쓰세요.")
        target_scenes = len(tpl["beats"])
    if not narration:
        raise ValueError("대본(narration)이 비어 있습니다.")

    if tpl and beat_texts:  # 마법사: 비트 1개 = 씬 1개 (문장 분할을 거치지 않는다)
        texts = beat_texts
    else:
        texts, w2 = split_scenes(narration, target_scenes)
        warns += w2
    if tpl:
        for i, t in enumerate(texts, start=1):
            if estimate_seconds(t) > 4.0:
                warns.append(f"s{i:02d} 대본이 예상 {estimate_seconds(t):.1f}s 로 깁니다. 렌더 시 컷 템포(tempo)가 3.5초 단위로 컷을 나눕니다.")
    if tpl and len(texts) != len(tpl["beats"]):
        warns.append(f"템플릿은 {len(tpl['beats'])}단계인데 대본이 {len(texts)}씬으로 나뉘어 단계가 일부 어긋납니다.")
    est_total = 0.0
    scenes, clips, narr = [], [], []
    fps = 30
    for i, t in enumerate(texts, start=1):
        sid, nid = f"s{i:02d}", f"n{i:02d}"
        est = estimate_seconds(t)
        est_total += est
        beat = tpl["beats"][i - 1] if tpl and i <= len(tpl["beats"]) else None
        pi, pv = draft_prompts(title, t, i, beat, product_en)
        sc = {"id": sid, "narration": t, "est_seconds": est, "prompt_image": pi, "prompt_i2v": pv,
              "prompt_source": "draft", "seed": _seed(kit, sid), "image": None}
        if beat:
            sc["beat"] = beat["id"]
            sc["rec_seconds"] = beat["seconds"]
        scenes.append(sc)
        narr.append({"id": nid, "scene_id": sid, "text": t, "voice": voice, "rate": DEFAULT_RATE,
                     "audio": KitPaths.rel(kp.narration_scene_wav(nid)), "start": 0.0, "duration": est})
        dur = timeline.snap(est, fps)
        src = _default_source(i, sample_video=(kit == "mop" or os.environ.get("SHORTS_SAMPLE_VIDEO") == "1"))
        if src is not None:
            if src.suffix.lower() in VID_EXT:
                length = probe_len(KitPaths.rel(src)) if probe_len else None
                out = min(dur, length) if length else dur
                freeze = round(min(timeline.MAX_FREEZE, max(0.0, dur - out)), 4)
                clip = {"kind": "video", "src": KitPaths.rel(src), "in": 0.0, "out": round(out, 4), "freeze_tail": freeze}
            else:
                clip = {"kind": "still", "src": KitPaths.rel(src), "in": 0.0, "out": round(dur, 4), "freeze_tail": 0.0}
        else:
            raise FileNotFoundError("input/ 에 사진/영상이 없습니다.")
        clips.append({"id": f"c{i:03d}", "scene_id": sid, "speed": 1.0,
                      "transition": {"type": "cut", "duration": 0.0}, **clip})
    # 클립 필드 순서를 스펙 예시와 맞춘다
    ordered = []
    for c in clips:
        ordered.append({k: c[k] for k in ("id", "scene_id", "kind", "src", "in", "out", "speed", "freeze_tail", "transition")})

    if est_total > 30:
        warns.append(f"예상 길이 {est_total:.1f}s 가 30s 를 넘습니다. 쇼츠 목표는 25~35초입니다.")

    audio = [{"id": "a_narr_01", "role": "narration", "src": KitPaths.rel(kp.narration_wav), "start": 0.0,
              "in": 0.0, "out": 0.0, "gain_db": 0.0, "fade_in": 0.0, "fade_out": 0.0}]
    project = {
        "version": 1, "revision": 0, "updated_at": "1970-01-01T00:00:00+00:00",
        "meta": {"title": title, "kit": kit, "width": 1080, "height": 1920, "fps": fps, "sample_rate": 48000,
                 "duration": 0.0,
                 "affiliate_disclosure": "이 영상은 쿠팡파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."},
        "scenes": scenes, "clips": ordered, "narration": narr,
        "subtitle_styles": {"shorts": {
            "font": "Malgun Gothic", "size": 72, "primary": "&H00FFFFFF", "outline_color": "&H00000000",
            "back_color": "&H80000000", "border_style": 1, "outline": 4, "shadow": 0, "bold": True,
            "alignment": 2, "margin_l": 60, "margin_r": 60,
            # 스펙 예시는 300(화면 아래 15.6%)이지만, 앞서 요청하신 "하단 1/3 지점"(MarginV 380~450)에 맞춰 420으로 둔다.
            "margin_v": 420, "max_chars_per_line": 10, "max_lines": 2}},
        "subtitles": [], "audio": audio,
        "export": {"preset": "export_1080x1920", "crf": 18, "encoder_preset": "medium",
                   "audio_bitrate": "192k", "loudnorm": "I=-14:TP=-1.5:LRA=11"},
    }
    project["meta"]["duration"] = round(timeline.total_duration(project), 4)
    audio[0]["out"] = project["meta"]["duration"]

    bgm = _pick_bgm(kp)
    if bgm:
        audio.append({"id": "a_bgm_01", "role": "bgm", "src": KitPaths.rel(bgm), "start": 0.0, "in": 0.0,
                      "out": project["meta"]["duration"], "gain_db": -20.0, "fade_in": 1.2, "fade_out": 1.8})
    return project, warns
