"""시간 계산의 유일한 출처 (스펙 §6, §7-3, §12).

미리보기(Phase 2)와 렌더가 모두 이 모듈을 쓴다. duration은 저장하지 않고 항상 계산한다.
"""
from __future__ import annotations

from typing import Callable, Optional

GAP = 0.15        # 나레이션 사이 간격 (스펙 §5-4). 쇼츠 호흡 상한 0.25s — 이 값을 0.25 넘게 올리지 말 것
TAIL = 0.4        # 마지막 나레이션 뒤 여유
MAX_FREEZE = 2.0  # freeze_tail 상한 (스펙 §7-2)


def clip_duration(c: dict) -> float:
    if c.get("kind") == "still":
        return c["out"] - c["in"]
    speed = c.get("speed", 1.0) or 1.0
    return (c["out"] - c["in"]) / speed + c.get("freeze_tail", 0.0)


def clip_starts(project: dict) -> list[float]:
    t, out = 0.0, []
    for c in project["clips"]:
        out.append(t)
        t += clip_duration(c)
    return out


def total_duration(project: dict) -> float:
    return sum(clip_duration(c) for c in project["clips"])


def n_frames(seconds: float, fps: int) -> int:
    return max(1, round(seconds * fps))


def snap(seconds: float, fps: int) -> float:
    return round(seconds * fps) / fps


def fit_to_narration(project: dict, src_len: Optional[Callable[[str], Optional[float]]] = None) -> list[str]:
    """나레이션 길이에 맞춰 narration.start, clip 길이, meta.duration을 다시 계산한다.

    - 나레이션 i 시작 = 앞 나레이션 끝 + GAP (첫 번째는 0.0)
    - 씬 i의 클립 구간 = 이 나레이션 시작 ~ 다음 나레이션 시작 (마지막은 끝 + TAIL)
    - 모든 경계는 프레임 격자(1/fps)에 맞춘다 -> 세그먼트 합 == meta.duration (누적 오차 0)
    반환: 경고 메시지 목록
    """
    warns: list[str] = []
    fps = project["meta"]["fps"]
    narr = project["narration"]
    if not narr:
        return ["나레이션이 없어 길이를 맞추지 않았습니다."]

    t = 0.0
    for i, n in enumerate(narr):
        n["start"] = round(t, 3)
        t += n["duration"] + (GAP if i < len(narr) - 1 else TAIL)

    # 씬 경계(프레임 격자)
    bounds = []
    for i, n in enumerate(narr):
        end = narr[i + 1]["start"] if i + 1 < len(narr) else n["start"] + n["duration"] + TAIL
        bounds.append((n["start"], end))
    cum = 0.0
    windows: dict[str, float] = {}
    for n, (s, e) in zip(narr, bounds):
        b_end = snap(e, fps)
        windows[n["scene_id"]] = round(b_end - cum, 6)
        cum = b_end

    by_scene: dict[str, list[dict]] = {}
    for c in project["clips"]:
        by_scene.setdefault(c["scene_id"], []).append(c)

    for sid, dur in windows.items():
        clips = by_scene.get(sid, [])
        if len(clips) != 1:
            warns.append(f"{sid}: 클립이 {len(clips)}개라 자동으로 길이를 맞추지 않았습니다(수동 확인).")
            continue
        c = clips[0]
        if c["kind"] == "still":
            c["in"], c["out"], c["speed"], c["freeze_tail"] = 0.0, round(dur, 4), 1.0, 0.0
            continue
        speed = c.get("speed", 1.0) or 1.0
        want = c["in"] + dur * speed
        length = src_len(c["src"]) if src_len else None
        if length is None or want <= length + 1e-6:
            c["out"], c["freeze_tail"] = round(want, 4), 0.0
        else:
            c["out"] = round(length, 4)
            freeze = dur - (c["out"] - c["in"]) / speed
            if freeze > MAX_FREEZE:
                warns.append(f"{sid}: 소스가 {freeze:.2f}s 모자라 마지막 프레임을 {MAX_FREEZE}s까지만 얼립니다 "
                             f"(영상이 {freeze - MAX_FREEZE:.2f}s 짧아짐). 클립을 다시 만들거나 컷을 바꾸세요.")
                freeze = MAX_FREEZE
            c["freeze_tail"] = round(max(0.0, freeze), 4)

    project["meta"]["duration"] = round(total_duration(project), 4)
    dur_total = project["meta"]["duration"]
    for a in project.get("audio", []):
        if a.get("role") == "narration":
            a["out"] = dur_total
        elif a.get("role") == "bgm":
            a["out"] = round(a.get("in", 0.0) + max(0.0, dur_total - a.get("start", 0.0)), 4)
    return warns


def normalize(project: dict) -> None:
    """편집 후 저장 전에 파생값을 다시 맞춘다 (UI·서버 공용, 스펙 §6).

    - meta.duration = 클립 길이 합 (저장은 하되 항상 계산값이 기준)
    - narration 오디오 트랙의 out = 영상 길이, 다른 오디오는 out-in 이 영상 길이를 넘지 않게 자른다
    """
    total = round(total_duration(project), 4)
    project["meta"]["duration"] = total
    for a in project.get("audio", []):
        if a.get("role") == "narration":
            a["in"], a["out"] = 0.0, total
        elif a["out"] - a["in"] > total:
            a["out"] = round(a["in"] + total, 4)


# --------------------------------------------------------------------- v4: 컷 템포
TEMPO_DEFAULT = {"enabled": False, "max_cut": 3.5, "zoom": 1.12}


def tempo_settings(project: dict) -> dict:
    return {**TEMPO_DEFAULT, **((project.get("export") or {}).get("tempo") or {})}


def tempo_expand(project: dict) -> tuple[dict, int]:
    """렌더용 사본: max_cut(기본 3.5s)보다 긴 영상 클립을 같은 길이의 컷 여러 개로 쪼갠다 (project.json 은 그대로).

    - 한 클립(씬) 안에서 같은 소스를 이어서 자르므로 영상은 끊기지 않고, 짝수 번째 컷은 zoom 배 확대(펀치인)해
      '컷이 바뀐 느낌'을 만든다. 총 길이는 변하지 않는다(프레임 격자에 맞춰 마지막 컷이 나머지를 흡수).
    - 정지 이미지(still)는 Ken Burns 가 이미 움직이므로 쪼개지 않는다.
    반환: (새 project, 추가된 컷 수)
    """
    import copy
    st = tempo_settings(project)
    if not st["enabled"]:
        return project, 0
    fps = project["meta"]["fps"]
    mx = float(st["max_cut"])
    out, added = [], 0
    for c in project["clips"]:
        d = clip_duration(c)
        if c["kind"] != "video" or d <= mx + 1e-6 or c.get("speed", 1.0) not in (1.0, None) or c.get("freeze_tail", 0.0) > 0:
            out.append(c)
            continue
        n = -(-int(round(d * fps)) // int(round(mx * fps)))          # 올림 나눗셈 (프레임 단위)
        total_f = int(round(d * fps))
        base = total_f // n
        pos = c["in"]
        for k in range(n):
            f = base + (total_f - base * n if k == n - 1 else 0)
            seg_len = f / fps
            nc = copy.deepcopy(c)
            nc["id"] = c["id"] if k == 0 else f"{c['id']}_{k + 1}"
            nc["in"], nc["out"] = round(pos, 4), round(pos + seg_len, 4)
            if k > 0:
                nc["transition"] = {"type": "cut", "duration": 0.0}
                nc["_sub"] = True        # 같은 클립에서 쪼갠 컷 (렌더가 하드컷으로 이어 붙임)
            if k % 2 == 1:
                nc["zoom"] = float(st["zoom"])
            pos += seg_len
            out.append(nc)
            added += k > 0
    p2 = copy.deepcopy(project)
    p2["clips"] = out
    return p2, added
