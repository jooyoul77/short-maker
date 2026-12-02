"""project.json 로드/저장/검증 (스펙 §3-3, §6).

- 저장은 원자적(temp -> os.replace), 저장 때마다 revision 증가 + .bak 유지
- 깨진 project.json은 절대 덮어쓰지 않고 .bak으로 복사한 뒤 예외
- 검증: schema.json(필요한 부분집합을 직접 구현) + 스펙 §6의 필드 규칙
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from studio.core import timeline
from studio.core.paths import ROOT, KitPaths

SCHEMA_PATH = Path(__file__).with_name("schema.json")


class ProjectError(Exception):
    pass


# --------------------------------------------------------------------- 로드/저장
def load(kit: str) -> dict:
    kp = KitPaths(kit)
    if not kp.project.exists():
        raise ProjectError(f"project.json이 없습니다: {kp.project}\n"
                           f"먼저 실행: python -m studio.cli init --kit {kit} --from script.json")
    text = kp.project.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        shutil.copy2(kp.project, kp.project_bak)  # 원본은 그대로 두고 백업만 만든다
        raise ProjectError(f"project.json이 깨져 있습니다 (줄 {e.lineno}, 열 {e.colno}): {e.msg}\n"
                           f"원본은 수정하지 않았고 {kp.project_bak.name} 으로 백업했습니다.") from e


def save(kit: str, project: dict, bump: bool = True) -> dict:
    kp = KitPaths(kit)
    kp.kit_dir.mkdir(parents=True, exist_ok=True)
    if bump:
        project["revision"] = int(project.get("revision", 0)) + 1
    project["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    data = json.dumps(project, ensure_ascii=False, indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=kp.kit_dir, prefix=".project.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(data)
        if kp.project.exists():
            shutil.copy2(kp.project, kp.project_bak)
        os.replace(tmp, kp.project)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return project


# --------------------------------------------------------------------- 보고서
def record_report(kit: str, stage: str, seconds: float | None = None, **extra: Any) -> None:
    """output/<kit>/report.json에 단계별 소요·검증 결과를 누적한다."""
    kp = KitPaths(kit)
    kp.out.mkdir(parents=True, exist_ok=True)
    rep: dict = {}
    if kp.report.exists():
        try:
            rep = json.loads(kp.report.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            rep = {}
    rep.setdefault("kit", kit)
    st = rep.setdefault("stages", {})
    entry = dict(extra)
    if seconds is not None:
        entry["seconds"] = round(seconds, 2)
    entry["at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    st[stage] = entry
    kp.report.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# --------------------------------------------------------------------- 검증
def _type_ok(t: str, v: Any) -> bool:
    if t == "object":
        return isinstance(v, dict)
    if t == "array":
        return isinstance(v, list)
    if t == "string":
        return isinstance(v, str)
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "boolean":
        return isinstance(v, bool)
    if t == "null":
        return v is None
    return True


def _check(schema: dict, value: Any, path: str, errs: list[tuple[str, str]]) -> None:
    t = schema.get("type")
    if t is not None:
        types = t if isinstance(t, list) else [t]
        if not any(_type_ok(x, value) for x in types):
            errs.append((path, f"타입이 {'/'.join(types)} 이어야 합니다 (현재 {type(value).__name__})"))
            return
    if "enum" in schema and value not in schema["enum"]:
        errs.append((path, f"허용값 {schema['enum']} 중 하나여야 합니다 (현재 {value!r})"))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errs.append((path, f"{schema['minimum']} 이상이어야 합니다 (현재 {value})"))
        if "maximum" in schema and value > schema["maximum"]:
            errs.append((path, f"{schema['maximum']} 이하여야 합니다 (현재 {value})"))
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errs.append((path, f"길이가 {schema['minLength']} 이상이어야 합니다"))
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errs.append((path, f"형식이 {schema['pattern']} 와 맞지 않습니다 (현재 {value!r})"))
    if isinstance(value, dict):
        for k in schema.get("required", []):
            if k not in value:
                errs.append((f"{path}.{k}" if path else k, "필수 필드가 없습니다"))
        for k, sub in schema.get("properties", {}).items():
            if k in value:
                _check(sub, value[k], f"{path}.{k}" if path else k, errs)
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            _check(schema["items"], item, f"{path}[{i}]", errs)


def _line_of(lines: list[str], path: str) -> int | None:
    """JSON 경로 -> 대략적인 줄 번호. 배열 요소는 "id" 값으로 찾는다."""
    m = re.match(r"^(\w+)\[(\d+)\](?:\.(.+))?$", path)
    if not m:
        key = path.split(".")[-1].split("[")[0]
        for i, ln in enumerate(lines):
            if f'"{key}"' in ln:
                return i + 1
        return None
    arr, idx, rest = m.group(1), int(m.group(2)), m.group(3)
    start = next((i for i, ln in enumerate(lines) if f'"{arr}"' in ln and "[" in ln), None)
    if start is None:
        return None
    seen = -1
    for i in range(start + 1, len(lines)):
        if re.search(r'^\s{4}\{\s*$', lines[i]) or re.search(r'^\s{4}\{', lines[i]):
            seen += 1
            if seen == idx:
                if rest:
                    field = rest.split(".")[0].split("[")[0]
                    for j in range(i, min(i + 60, len(lines))):
                        if f'"{field}"' in lines[j]:
                            return j + 1
                return i + 1
    return None


def validate(project: dict, kit: str | None = None) -> tuple[list[str], list[str]]:
    """(오류, 경고) 문자열 목록. 줄 번호는 저장된 project.json 기준으로 붙인다."""
    errs: list[tuple[str, str]] = []
    warns: list[tuple[str, str]] = []

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    _check(schema, project, "", errs)

    # 스키마를 통과하지 못하면 필드 규칙 검사는 의미가 없다.
    if not errs:
        meta = project["meta"]
        clips = project["clips"]
        for i, c in enumerate(clips):
            p = f"clips[{i}]"
            if not c["out"] - c["in"] > 0:
                errs.append((f"{p}.out", "out - in 은 0보다 커야 합니다"))
            if c["kind"] == "still" and c["speed"] != 1.0:
                errs.append((f"{p}.speed", "still 클립의 speed는 1.0 이어야 합니다"))
            if c["kind"] == "still" and c["freeze_tail"] not in (0, 0.0):
                warns.append((f"{p}.freeze_tail", "still 클립에서는 freeze_tail이 무시됩니다"))
            if c["transition"]["type"] == "crossfade":
                warns.append((f"{p}.transition", "crossfade는 build 에서 xfade(fade)로 렌더됩니다 (미리보기 프록시는 컷)"))
            src = c["src"]
            if "\\" in src or re.match(r"^[A-Za-z]:", src) or src.startswith("/"):
                errs.append((f"{p}.src", "경로는 '/' 구분자의 프로젝트 루트 기준 상대경로여야 합니다"))
            elif not (ROOT / src).exists():
                warns.append((f"{p}.src", f"파일이 아직 없습니다: {src}"))

        total = timeline.total_duration(project)
        if abs(total - meta["duration"]) > 0.05:
            errs.append(("meta.duration", f"클립 길이 합 {total:.3f}s 와 meta.duration {meta['duration']}s 가 "
                                          f"0.05s 이상 다릅니다"))

        subs = project["subtitles"]
        for i, s in enumerate(subs):
            if not s["start"] < s["end"]:
                errs.append((f"subtitles[{i}].start", "start < end 여야 합니다"))
            if i + 1 < len(subs) and subs[i]["end"] > subs[i + 1]["start"] + 1e-6:
                warns.append((f"subtitles[{i}].end", "다음 자막과 겹칩니다"))
            if s["end"] > meta["duration"] + 0.05:
                warns.append((f"subtitles[{i}].end", "영상 길이를 넘습니다"))
            if s["style"] not in project["subtitle_styles"]:
                errs.append((f"subtitles[{i}].style", f"정의되지 않은 스타일: {s['style']}"))

        for i, a in enumerate(project["audio"]):
            if a["out"] - a["in"] > meta["duration"] + 1e-6:
                errs.append((f"audio[{i}].out", "audio.out - audio.in 이 meta.duration 보다 깁니다"))
            if a["src"] and ("\\" in a["src"] or re.match(r"^[A-Za-z]:", a["src"])):
                errs.append((f"audio[{i}].src", "경로는 '/' 구분자의 상대경로여야 합니다"))

        for key, items in (("clips", clips), ("narration", project["narration"]),
                           ("subtitles", subs), ("scenes", project["scenes"])):
            ids = [x["id"] for x in items]
            for dup in {x for x in ids if ids.count(x) > 1}:
                errs.append((key, f"id 중복: {dup}"))
        scene_ids = {s["id"] for s in project["scenes"]}
        for i, c in enumerate(clips):
            if c["scene_id"] not in scene_ids:
                errs.append((f"clips[{i}].scene_id", f"없는 씬: {c['scene_id']}"))

    lines: list[str] = []
    if kit:
        kp = KitPaths(kit)
        if kp.project.exists():
            lines = kp.project.read_text(encoding="utf-8").splitlines()

    def fmt(kind: str, items: list[tuple[str, str]]) -> list[str]:
        out = []
        for path, msg in items:
            ln = _line_of(lines, path) if lines else None
            out.append(f"[{kind}] {'줄 %d: ' % ln if ln else ''}{path or '(root)'}: {msg}")
        return out

    return fmt("오류", errs), fmt("경고", warns)
