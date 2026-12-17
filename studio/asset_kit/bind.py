"""#393 자산 바인딩 — 컷 프롬프트 합성과 결정론적 검증(`validate_bindings`).

렌더·생성 **전에** 두 가지를 본다.
1. 참조한 캐릭터·세트장·소품이 킷에 실제로 있는가 (잠금 id ↔ 바이블).
2. 바이블의 고정 문구가 프롬프트와 컷(시리즈 락)에 **글자 그대로** 들어갔는가.

검증은 모델이 쓴 문장을 믿지 않고, 생성기에 실제로 들어가는 합성 결과(`prompts.md`)를 본다.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import kit as kitmod

KIND_ORDER = ("character", "set", "prop")
GROUP_TITLE = {"character": "CHARACTERS", "set": "LOCATION", "prop": "PROPS"}
PROMPTS_NAME = "prompts.md"
BINDINGS_NAME = "asset-bindings.json"


@dataclass
class BindResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    report: dict = field(default_factory=dict)
    prompts_md: str = ""
    prompts_sha256: str = ""

    @property
    def ok(self) -> bool:
        return not self.errors


# --------------------------------------------------------------- 합성
def _bible_of(kit: dict, lock: str) -> dict | None:
    return (kit.get("locks") or {}).get(lock)


def bound_bibles(kit: dict, shot: dict) -> dict[str, list[dict]]:
    """컷 하나에 바인딩된 바이블을 종류별로 모은다(종류 → id 사전순)."""
    groups: dict[str, list[dict]] = {kind: [] for kind in KIND_ORDER}
    seen: set[str] = set()
    for lock in shot.get("locks") or []:
        if lock in seen:
            continue
        bible = _bible_of(kit, lock)
        if bible is None:
            continue
        seen.add(lock)
        groups[bible["kind"]].append(bible)
    for kind in KIND_ORDER:
        groups[kind].sort(key=lambda b: b["id"])
    return groups


def asset_block(bible: dict) -> str:
    """바이블 하나를 프롬프트 블록으로. `sentence` 는 한 글자도 바꾸지 않는다."""
    lines = [f"{bible['token']} {bible['sentence']}"]
    if bible["kind"] == "set":
        if bible.get("lighting"):
            lines.append(f"LIGHTING {bible['lighting']}")
        if bible.get("color_grade"):
            lines.append(f"GRADE {bible['color_grade']}")
    return "\n".join(lines)


def compose_shot_prompt(shot: dict, groups: dict[str, list[dict]]) -> str:
    """컷 하나의 생성 프롬프트. 종류 순서·id 순서가 고정이라 실행마다 같은 바이트가 나온다."""
    parts: list[str] = []
    for kind in KIND_ORDER:
        items = groups.get(kind) or []
        if not items:
            continue
        parts.append(f"[{GROUP_TITLE[kind]}]\n" + "\n".join(asset_block(b) for b in items))
    parts.append("[SHOT]\n" + str(shot.get("subject") or "").strip())
    return "\n\n".join(parts)


def prompts_document(shots_doc: dict, blocks: dict[str, str], kit_rel: str) -> str:
    project = shots_doc.get("project") or {}
    locks = shots_doc.get("locks") or []
    head = [
        f"# {project.get('title') or '(제목 없음)'} — 고정 자산 컷 프롬프트",
        "",
        f"- 킷: `{kit_rel}`",
        f"- 잠금 {len(locks)}개: " + " · ".join(
            f"{lock.get('name')}({lock.get('kind')})" for lock in locks) if locks else "- 잠금 없음",
        "- 이 파일은 `studio/asset_kit` 이 결정적으로 만든다. 손으로 고치면 `--check` 가 실패한다.",
        "",
    ]
    body: list[str] = []
    for shot in shots_doc.get("shots") or []:
        sid = shot.get("id")
        meta = " · ".join(x for x in (
            f"{shot.get('start'):g}–{shot.get('end'):g}s" if isinstance(shot.get("start"), (int, float)) else "",
            str(shot.get("framing") or ""), str(shot.get("angle") or ""), str(shot.get("motion") or ""),
        ) if x)
        body += [f"## {sid} · {meta}", "", "```", blocks.get(sid, ""), "```", ""]
    return "\n".join(head + body)


# --------------------------------------------------------------- 검증
def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _digits(value) -> str:
    return re.sub(r"\D", "", str(value or ""))


def _mentions_number(text: str, number: str) -> bool:
    number = _digits(number)
    if not number:
        return True
    return re.search(rf"(?<!\d){re.escape(number)}(?!\d)", str(text or "")) is not None


def _overlay_text(overlays, shot_id: str) -> str:
    out: list[str] = []
    for overlay in overlays or []:
        if not isinstance(overlay, dict):
            continue
        shot_ids = overlay.get("shot_id")
        ids = shot_ids if isinstance(shot_ids, list) else [shot_ids]
        if shot_id in ids:
            out += [str(overlay.get("content") or ""), str(overlay.get("kicker") or "")]
    return " ".join(out)


def validate_bindings(kit: dict, shots_doc: dict, *, run_dir=None, spec=None, overlays=None,
                      strict: bool = False, existing_prompts: str | None = None) -> BindResult:
    """자산 바인딩 검사기. `kit` 은 `kit.load_kit()` 결과."""
    res = BindResult()
    root = kit.get("root")
    shots = (shots_doc or {}).get("shots") or []
    locks = (shots_doc or {}).get("locks") or []
    series = (shots_doc or {}).get("series_lock") or {}
    overlays = overlays if overlays is not None else ((shots_doc or {}).get("overlays") or [])

    if kit.get("errors"):
        res.errors.extend(kit["errors"])
    if not shots:
        res.errors.append("shots.json: 컷이 없어 바인딩을 볼 수 없다")

    # --- B: 잠금 id 가 실제 자산인가, 바이블과 글자가 같은가
    declared: dict[str, dict] = {}
    for lock in locks:
        lid = lock.get("id")
        if lid in declared:
            res.errors.append(f"locks: 잠금 id '{lid}' 가 중복이다")
        declared[lid] = lock
        bible = _bible_of(kit, lid)
        if bible is None:
            parsed = kitmod.parse_lock_id(str(lid))
            where = (f"{kitmod.FOLDER[parsed[0]]}/{parsed[1]}" if parsed else "?")
            res.errors.append(f"없는 자산: 잠금 '{lid}' 에 해당하는 바이블이 없다({where}/bible.json)")
            continue
        if _norm(lock.get("sentence")) != _norm(bible["sentence"]):
            res.errors.append(
                f"바이블 드리프트: 잠금 '{lid}' 의 sentence 가 {kitmod.rel(bible['image_path'].parent)}/bible.json 과 다르다"
                " — 바이블을 고쳤으면 실행을 다시 만들어라")
        if str(lock.get("name") or "") != bible["name"]:
            res.errors.append(f"바이블 드리프트: 잠금 '{lid}' 의 name '{lock.get('name')}' ≠ '{bible['name']}'")
        if str(lock.get("kind") or "") != kitmod.LOCK_KIND[bible["kind"]]:
            res.errors.append(
                f"종류 불일치: 잠금 '{lid}' kind '{lock.get('kind')}' ≠ '{kitmod.LOCK_KIND[bible['kind']]}'")

    # --- C/D: 컷 프롬프트
    blocks: dict[str, str] = {}
    shot_reports: list[dict] = []
    used_all: set[str] = set()
    for shot in shots:
        sid = str(shot.get("id") or "")
        texts: list[str] = []
        for lock in shot.get("locks") or []:
            if lock not in declared:
                res.errors.append(f"{sid}: 잠금 '{lock}' 이 locks[] 에 없다")
            used_all.add(lock)
        groups = bound_bibles(kit, shot)
        missing: list[str] = []
        for kind in KIND_ORDER:
            for bible in groups[kind]:
                if bible["lock_id"] not in declared:
                    res.errors.append(f"{sid}: 잠금 '{bible['lock_id']}' 이 locks[] 에 없다")
        prompt = compose_shot_prompt(shot, groups)
        blocks[sid] = prompt
        flat = _norm(prompt)
        for kind in KIND_ORDER:
            for bible in groups[kind]:
                if bible["token"] not in prompt:
                    res.errors.append(f"{sid}: 토큰 '{bible['token']}' 가 프롬프트에 없다")
                for fixed in bible["fixed"]:
                    if _norm(fixed) not in flat:
                        missing.append(fixed)
                for banned in bible["forbidden"]:
                    if banned and banned in flat:
                        res.errors.append(f"{sid}: 금지어 '{banned}' 가 {bible['id']} 프롬프트에 있다")
        if missing:
            res.errors.append(f"{sid}: 고정 문구 누락 — " + " / ".join(repr(x) for x in missing))
        # C4: 시리즈 락에도 고정 요약이 들어갔는가(손으로 shots.json 을 고치면 잡힌다)
        lock_series = str(series.get("character") if groups["character"] else "")
        env_series = str(series.get("environment") if groups["set"] else "")
        for kind, haystack, label in (("character", lock_series, "series_lock.character"),
                                      ("set", env_series, "series_lock.environment")):
            for bible in groups[kind]:
                if bible.get("short") and _norm(bible["short"]) not in _norm(haystack):
                    res.errors.append(f"{sid}: {label} 에 {bible['id']} 고정 문구('{bible['short']}')가 없다")
        # C3: 이미지 자리
        for kind in KIND_ORDER:
            for bible in groups[kind]:
                image = Path(bible["image_path"])
                if not image.exists():
                    msg = f"{bible['id']}: 이미지 자리가 비었다 — {kitmod.rel(image)} ({bible['image']['slot']})"
                    (res.errors if strict else res.warnings).append(msg)
                elif bible["image"]["status"] != "approved":
                    msg = f"{bible['id']}: 승인 전 자리(placeholder) 이미지다 — {kitmod.rel(image)}"
                    (res.errors if strict else res.warnings).append(msg)
        shot_reports.append({
            "id": sid, "locks": list(shot.get("locks") or []),
            "fixed_missing": missing, "prompt_sha256": kitmod.sha256_bytes(prompt.encode("utf-8")),
        })

    # C5: 세트장을 쓰는 편이면 모든 컷에 장소가 하나 있어야 한다(장소 없는 컷 = 세트 드리프트).
    uses_sets = any(str(lock.get("kind")) == "place" for lock in locks)
    if uses_sets:
        for shot in shots:
            places = [b for b in bound_bibles(kit, shot)["set"]]
            if not places:
                res.errors.append(f"{shot.get('id')}: 세트장 잠금이 없다 — set_id 를 적어야 "
                                  "장소가 고정된다")

    unused = sorted(set(declared) - used_all)
    if unused:
        res.warnings.append("어떤 컷도 쓰지 않는 잠금: " + ", ".join(unused))

    # --- E: 스펙 제품과 소품 바이블이 같은가, CTA 가 있는가
    prop_bibles = [b for kind in KIND_ORDER for b in (kit.get("assets") or {}).get(kind, {}).values()
                   if b["kind"] == "prop" and b["lock_id"] in used_all]
    product = ((spec or {}).get("product") or {}) if isinstance(spec, dict) else {}
    for bible in prop_bibles:
        facts = bible.get("product") or {}
        for key, label in (("name", "제품명"), ("spec", "규격"), ("littly_no", "리틀리 번호")):
            want = str(product.get(key) or "")
            got = str(facts.get(key) or "")
            if not want:
                continue
            same = _digits(want) == _digits(got) if key == "littly_no" else _norm(want) == _norm(got)
            if not same:
                res.errors.append(f"제품 불일치: {bible['id']} {label} '{got}' ≠ 스펙 '{want}'")
    if prop_bibles and shots:
        last = max(shots, key=lambda s: (s.get("end") if isinstance(s.get("end"), (int, float)) else -1,))
        sid = str(last.get("id") or "")
        text = " ".join([_overlay_text(overlays, sid), str(last.get("vo") or "")])
        for bible in prop_bibles:
            number = str((bible.get("product") or {}).get("littly_no") or "")
            if number and not _mentions_number(text, number):
                res.errors.append(
                    f"CTA 누락: 마지막 컷 {sid} 에 리틀리 [{number}번] 안내가 없다(자막·대사)")

    # --- 프롬프트 문서와의 드리프트
    doc = prompts_document(shots_doc or {}, blocks, kit.get("root_rel") or "")
    res.prompts_md = doc
    res.prompts_sha256 = kitmod.sha256_bytes(doc.encode("utf-8"))
    if existing_prompts is not None and existing_prompts != doc:
        res.errors.append(f"{PROMPTS_NAME}: 킷·shots.json 과 프롬프트 문서가 어긋난다(다시 만든다)")

    # 같은 자산 경고가 컷마다 반복되면 한 번만 남긴다(자산 단위 경고).
    seen: set[str] = set()
    res.warnings = [w for w in res.warnings if not (w in seen or seen.add(w))]
    res.errors = [e for e in res.errors if not (e in seen or seen.add(e))]

    res.report = {
        "kit": kit.get("root_rel") or "",
        "ok": not res.errors,
        "locks": [{
            "id": lock.get("id"), "kind": lock.get("kind"), "name": lock.get("name"),
            "sentence_sha256": kitmod.sha256_bytes(str(lock.get("sentence") or "").encode("utf-8")),
            "image": lock.get("image") or "",
        } for lock in locks],
        "shots": shot_reports,
        "prompts_ref": PROMPTS_NAME,
        "prompts_sha256": res.prompts_sha256,
        "errors": res.errors,
        "warnings": res.warnings,
        "strict": bool(strict),
    }
    return res


def write_artifacts(run_dir, res: BindResult) -> Path:
    """`prompts.md`(사람 검수용)와 `asset-bindings.json`(기계 판독)을 실행 폴더에 남긴다."""
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    with (run_dir / PROMPTS_NAME).open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(res.prompts_md)
    text = json.dumps(res.report, ensure_ascii=False, indent=2) + "\n"
    with (run_dir / BINDINGS_NAME).open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return run_dir / BINDINGS_NAME


def read_prompts(run_dir) -> str | None:
    path = Path(run_dir) / PROMPTS_NAME
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except OSError:
        return None
