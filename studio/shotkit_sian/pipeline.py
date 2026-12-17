"""#392 shotkit 시안 파이프라인 — 무료 모델 1회 → shotkit 검증 → 원본 렌더러로 preview.html.

한 커맨드(집 PC, 리포 루트):

    studio\\.venv\\Scripts\\python.exe scripts/shotkit_sian_html.py ^
      --spec docs/specs/392_smoke_rabbit_living.json --channel living ^
      --out out/shotkit_sian/392_living/preview.html

- LLM 은 `studio.gemini_text.generate()` 무료 체인만 부른다(클로드 $0).
- 모델은 JSON 한 덩어리만 쓰고, `shots.json`/`text-overlays.json`/`run.json`/`storyboard.md` 는
  이 모듈이 결정적으로 만든다.
- 검증은 vendor 의 `validate_shots.py`(스키마·enum·타이밍·참조·브랜드)를 **그대로** 통과해야 한다.
- 렌더는 vendor 의 `shots-to-html.py` + `preview.html.tpl` 그대로다(HTML 을 새로 짜지 않는다).
- `--asset-kit`(#393)을 주면 컷의 `character_id`/`set_id`/`prop_id` 를 `assets/studio_kit` 바이블로 풀어
  shotkit 1.3 `locks` 를 만들고, 렌더 전에 `studio/asset_kit/validate_bindings` 로 고정 문구 누락을 본다.
- 기본은 웹폰트 링크 없음(오프라인 단일 파일). `--web-fonts` 로 켠다.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import random
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import brands
from .converter import build_prompt, clean, extract_json, normalize_generation
from studio import lang_guard
from studio.asset_kit import bind as asset_bind
from studio.asset_kit import kit as kitmod

PKG_DIR = Path(__file__).resolve().parent
ROOT = PKG_DIR.parent.parent
VENDOR = PKG_DIR / "vendor"

_SHOTKIT = None


# ------------------------------------------------------------------ vendor
def vendor_modules():
    """vendor 의 원본 모듈을 불러온다. `tools/` 를 sys.path 에 넣어 `_shotkit` import 를 살린다."""
    global _SHOTKIT
    if _SHOTKIT is not None:
        return _SHOTKIT
    tools = VENDOR / "tools"
    if not (tools / "shots-to-html.py").exists():
        raise RuntimeError(f"vendor 도구가 없습니다: {tools}")
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))

    def load(alias: str, filename: str):
        spec = importlib.util.spec_from_file_location(alias, tools / filename)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    shots_to_html = load("shotkit_shots_to_html", "shots-to-html.py")
    validator = None
    validator_error = ""
    try:
        validator = load("shotkit_validate_shots", "validate_shots.py")
    except (SystemExit, ImportError) as exc:  # jsonschema 없음 → 내장 검사로 대체
        validator_error = f"{type(exc).__name__}: jsonschema 미설치"
    _SHOTKIT = (shots_to_html, validator, validator_error)
    return _SHOTKIT


def shotkit_version() -> str:
    try:
        return (VENDOR / "VERSION").read_text(encoding="utf-8").strip().splitlines()[0]
    except OSError:
        return "unknown"


# ------------------------------------------------------------------ files
def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _now() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%SZ"), now.strftime("%Y%m%dT%H%M%SZ")


def _write_text(path: Path, text: str) -> None:
    """UTF-8 + LF 고정. Windows 텍스트 모드가 \\n 을 \\r\\n 으로 바꾸면 run.json 의 해시와
    실제 파일 바이트가 어긋나 preview 가 'brand-lock 이 바뀌었다'고 경고한다."""
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _write_json(path: Path, data) -> str:
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    _write_text(path, text)
    return text


def storyboard_md(shots_doc: dict, overlays_doc: dict) -> str:
    project = shots_doc["project"]
    series = shots_doc["series_lock"]
    by_id = {o["id"]: o for o in overlays_doc.get("overlays", [])}
    locks = shots_doc.get("locks") or []
    lock_names = {lock.get("id"): str(lock.get("name") or "") for lock in locks}
    lines = [
        f"# {project['title']}",
        "",
        f"`{project['duration_s']:.1f}초 · {project['aspect']} · {project.get('framework') or 'custom'}`",
        "",
        "## 시리즈 락",
        "",
        f"- 캐릭터: {series['character']}",
        f"- 배경: {series['environment']}",
        f"- 조명: {series['lighting']}",
        f"- 색 보정: {series['color_grade']}",
        "",
    ]
    if locks:
        lines += [
            f"## 고정 자산 ({len(locks)})",
            "",
            "| 잠금 | 종류 | 이름 | 이미지 |",
            "|---|---|---|---|",
        ]
        for lock in locks:
            lines.append(f"| `{lock.get('id')}` | {lock.get('kind')} | {lock.get('name')} | "
                         f"`{lock.get('image') or ''}` |")
        lines += ["", "> 바이블 문구는 `prompts.md` 에 글자 그대로 들어간다."]
        lines += [""]
    lines += [
        "## 컷",
        "",
        "| 컷 | 시간 | 비트 | 프레이밍 · 앵글 · 무브 | 화면 | 자막 | 대사 | 자산 | 연출 의도 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for shot in shots_doc["shots"]:
        overlay = by_id.get(shot.get("on_screen_text"))
        lines.append(
            "| {id} | {start:.1f}–{end:.1f}s | {beat} | {framing} · {angle} · {motion} | {subject} | {text} | {vo} | {assets} | {why} |".format(
                id=shot["id"].replace("shot_", ""),
                start=shot["start"], end=shot["end"], beat=shot.get("beat", ""),
                framing=shot.get("framing", ""), angle=shot.get("angle", ""), motion=shot.get("motion", ""),
                subject=shot["subject"].replace("|", "/"),
                text=(overlay or {}).get("content", "").replace("|", "/").replace("\n", " "),
                vo=(shot.get("vo") or "").replace("|", "/"),
                assets=", ".join(lock_names.get(lock, lock) for lock in (shot.get("locks") or [])),
                why=shot.get("rationale", "").replace("|", "/"),
            )
        )
    lines.append("")
    return "\n".join(lines)


def write_run_dir(run_dir: Path, shots_doc: dict, overlays_doc: dict, brand: dict,
                  created_at: str | None = None, source: str = "",
                  extra_inputs: dict | None = None) -> dict:
    """shotkit 실행 폴더(shots.json + text-overlays.json + brand-lock + run.json + storyboard.md)를 쓴다."""
    run_dir.mkdir(parents=True, exist_ok=True)
    shots_text = _write_json(run_dir / "shots.json", shots_doc)
    overlays_text = _write_json(run_dir / "text-overlays.json", overlays_doc)
    lock_path = run_dir / "brand-lock.snapshot.md"
    _write_text(lock_path, brand["text"])
    _write_text(run_dir / "storyboard.md", storyboard_md(shots_doc, overlays_doc))

    created_at = created_at or _now()[0]
    run_id = f"{_now()[1]}-{random.randrange(16 ** 8):08x}"
    run_doc = {
        "version": "1.0",
        "run_id": run_id,
        "created_at": created_at,
        "shotkit_version": shotkit_version(),
        "operator": None,
        "project": shots_doc["project"],
        "inputs": {
            "shots_ref": "shots.json",
            "shots_sha256": sha256_text(shots_text),
            "text_overlays_ref": "text-overlays.json",
            "text_overlays_sha256": sha256_text(overlays_text),
            "brand_lock_ref": "brand-lock.snapshot.md",
            "brand_lock_sha256": hashlib.sha256(brand["text"].encode("utf-8")).hexdigest(),
            "brand_lock_source": brand.get("source", ""),
            "brand_lock_configured": True,
            "generator": source or "",
        },
        "rounds": [],
    }
    if extra_inputs:
        run_doc["inputs"].update(extra_inputs)
    _write_json(run_dir / "run.json", run_doc)
    return {"run_id": run_id, "created_at": created_at,
            "shots_sha256": run_doc["inputs"]["shots_sha256"],
            "overlays_sha256": run_doc["inputs"]["text_overlays_sha256"]}


# ------------------------------------------------------------------ validate
def _builtin_validate(run_dir: Path) -> tuple[list[str], list[str]]:
    """jsonschema 가 없을 때 쓰는 내장 검사. vendor `validate_set` 의 핵심 규칙만 옮겼다."""
    errors: list[str] = []
    warnings: list[str] = []
    try:
        shots_doc = json.loads((run_dir / "shots.json").read_text(encoding="utf-8"))
        overlays_doc = json.loads((run_dir / "text-overlays.json").read_text(encoding="utf-8"))
    except Exception as exc:
        return ([f"파일 읽기 실패: {exc}"], warnings)

    for key in ("version", "project", "brand_lock_ref", "series_lock", "shots"):
        if key not in shots_doc:
            errors.append(f"shots.json: '{key}' 없음")
    if shots_doc.get("version") not in ("1.0", "1.1", "1.2", "1.3"):
        errors.append(f"shots.json: version '{shots_doc.get('version')}' 허용 밖")
    project = shots_doc.get("project") or {}
    if not project.get("title"):
        errors.append("shots.json: project.title 없음")
    if project.get("aspect") not in ("16:9", "9:16", "1:1", "4:5", "21:9"):
        errors.append(f"shots.json: project.aspect '{project.get('aspect')}' 허용 밖")
    duration = project.get("duration_s")
    if not isinstance(duration, (int, float)) or duration <= 0:
        errors.append("shots.json: project.duration_s 없음/0 이하")

    shots = shots_doc.get("shots") or []
    if not shots:
        errors.append("shots.json: shots 비어 있음")
    lock_ids = {str(lock.get("id")) for lock in (shots_doc.get("locks") or []) if isinstance(lock, dict)}
    for shot in shots:
        for lock in shot.get("locks") or []:
            if lock not in lock_ids:
                errors.append(f"long form: {shot.get('id')} 가 없는 잠금 '{lock}' 을 보여준다")
    seen = set()
    for shot in shots:
        sid = shot.get("id")
        if not isinstance(sid, str) or not re.match(r"^shot_[0-9]{2,3}$", sid):
            errors.append(f"shots.json: shot id '{sid}' 형식 위반")
        if sid in seen:
            errors.append(f"shots.json: 중복 shot id '{sid}'")
        seen.add(sid)
        for key in ("beat", "start", "end", "framing", "angle", "motion", "subject", "rationale"):
            if shot.get(key) in (None, ""):
                errors.append(f"shots.json: {sid}.{key} 없음")
        if shot.get("framing") not in ("ECU", "CU", "MCU", "MS", "MLS", "WS", "EWS"):
            errors.append(f"shots.json: {sid}.framing '{shot.get('framing')}' enum 밖")
        if shot.get("angle") not in ("eye-level", "high", "low", "overhead", "dutch"):
            errors.append(f"shots.json: {sid}.angle '{shot.get('angle')}' enum 밖")
        if shot.get("motion") not in ("static", "push", "pull", "pan-left", "pan-right", "tilt-up",
                                      "tilt-down", "handheld", "orbit", "whip", "rack"):
            errors.append(f"shots.json: {sid}.motion '{shot.get('motion')}' enum 밖")
        if shot.get("depth_of_field") not in (None, "shallow", "deep", "rack"):
            errors.append(f"shots.json: {sid}.depth_of_field '{shot.get('depth_of_field')}' enum 밖")

    timed = [s for s in shots if isinstance(s.get("start"), (int, float)) and isinstance(s.get("end"), (int, float))]
    for shot in timed:
        if shot["end"] <= shot["start"]:
            errors.append(f"timing: {shot['id']} end 가 start 이하")
    ordered = sorted(timed, key=lambda s: (s["start"], s["end"]))
    for a, b in zip(ordered, ordered[1:]):
        if abs(b["start"] - a["end"]) > 1e-9:
            errors.append(f"timing: {a['id']} 끝({a['end']})과 {b['id']} 시작({b['start']})이 끊김/겹침")
    if timed and isinstance(duration, (int, float)):
        span = max(s["end"] for s in timed) - min(s["start"] for s in timed)
        if abs(span - duration) > 0.1:
            errors.append(f"timing: 컷 합계 {span:g}s ≠ duration_s {duration:g}s")

    overlays = overlays_doc.get("overlays") or []
    by_id = {s.get("id"): s for s in shots}
    referenced = set()
    overlay_ids = set()
    allowed_hex = {h.lower() for h in re.findall(r"#[0-9A-Fa-f]{6}", (run_dir / "brand-lock.snapshot.md").read_text(encoding="utf-8"))} \
        if (run_dir / "brand-lock.snapshot.md").exists() else set()
    for o in overlays:
        oid = o.get("id")
        if oid in overlay_ids:
            errors.append(f"text-overlays: 중복 id '{oid}'")
        overlay_ids.add(oid)
        for key in ("id", "shot_id", "content", "font", "size", "weight", "color", "position", "enter", "exit"):
            if o.get(key) in (None, ""):
                errors.append(f"text-overlays: {oid}.{key} 없음")
        if o.get("size") not in ("display", "headline", "body", "caption"):
            errors.append(f"text-overlays: {oid}.size enum 밖")
        if o.get("weight") not in ("regular", "medium", "semibold", "bold", "extrabold", "black"):
            errors.append(f"text-overlays: {oid}.weight enum 밖")
        if o.get("position") not in (None, "center", "lower-third", "upper-third", "left-third", "right-third") \
                and not isinstance(o.get("position"), dict):
            errors.append(f"text-overlays: {oid}.position enum 밖")
        color = str(o.get("color") or "")
        if not re.match(r"^#[0-9A-Fa-f]{6}$", color):
            errors.append(f"text-overlays: {oid}.color '{color}' hex 형식 위반")
        elif allowed_hex and color.lower() not in allowed_hex:
            errors.append(f"brand: overlay {oid} color {color} 가 브랜드 팔레트에 없음")
        enter = (o.get("enter") or {}).get("at")
        exit_at = (o.get("exit") or {}).get("at")
        if not isinstance(enter, (int, float)) or not isinstance(exit_at, (int, float)):
            errors.append(f"text-overlays: {oid} enter/exit at 없음")
        elif exit_at <= enter:
            errors.append(f"text-overlays: {oid} exit 가 enter 이하")
        shot_ids = o.get("shot_id") if isinstance(o.get("shot_id"), list) else [o.get("shot_id")]
        for sid in shot_ids:
            if sid not in by_id:
                errors.append(f"reference: overlay {oid} 의 shot_id '{sid}' 없음")
        if isinstance(enter, (int, float)) and isinstance(exit_at, (int, float)) and shot_ids and shot_ids[0] in by_id:
            shot = by_id[shot_ids[0]]
            if enter < shot["start"] - 1e-9 or exit_at > shot["end"] + 1e-9:
                errors.append(f"overlay: {oid} 시간 {enter}-{exit_at}s 가 컷 구간 {shot['start']}-{shot['end']}s 밖")

    for shot in shots:
        for oid in ([shot["on_screen_text"]] if isinstance(shot.get("on_screen_text"), str)
                    else (shot.get("on_screen_text") or [])):
            referenced.add(oid)
            if oid not in overlay_ids:
                errors.append(f"reference: {shot.get('id')} 가 없는 overlay '{oid}' 참조")
    for o in overlays:
        if o.get("id") not in referenced:
            errors.append(f"reference: overlay {o.get('id')} 가 어떤 컷에서도 참조되지 않음")

    return errors, warnings


def validate_run(run_dir: Path) -> tuple[list[str], list[str], str]:
    """vendor 검증기 우선. jsonschema 가 없으면 내장 검사로 대체하고 이름을 돌려준다."""
    _, validator, validator_error = vendor_modules()
    if validator is not None:
        try:
            errors, warnings = validator.validate_set(run_dir / "shots.json")
            return errors, warnings, "shotkit"
        except Exception as exc:  # 검증기 자체 오류는 숨기지 않고 알린다
            return ([f"validate_shots 실행 오류: {exc}"], [], "shotkit-error")
    errors, warnings = _builtin_validate(run_dir)
    return errors, warnings, f"builtin({validator_error})"


# ------------------------------------------------------------------ render
class _RenderArgs:
    def __init__(self, no_web_fonts: bool, rendered_at: str | None):
        self.inline_images = False
        self.no_web_fonts = no_web_fonts
        self.rendered_at = rendered_at
        self.out = "preview.html"


def render_preview(run_dir: Path, out_path: Path | None = None, web_fonts: bool = False,
                   rendered_at: str | None = None) -> tuple[str, list[str]]:
    """vendor `shots-to-html.py` 의 build_context + preview.html.tpl 그대로 렌더한다."""
    shots_to_html, _, _ = vendor_modules()
    context, warnings = shots_to_html.build_context(run_dir, _RenderArgs(not web_fonts, rendered_at))
    html_text = shots_to_html.render(shots_to_html.read_template("preview.html.tpl"), context)
    target = out_path or (run_dir / "preview.html")
    if target.resolve() != (run_dir / "preview.html").resolve():
        target.parent.mkdir(parents=True, exist_ok=True)
        _write_text(target, html_text)
    _write_text(run_dir / "preview.html", html_text)
    return html_text, warnings


# ------------------------------------------------------------------ LLM
def _default_generate(prompt: str, config: dict) -> dict:
    from studio import gemini_text
    import os
    os.environ.setdefault("LLM_FALLBACK_JSON", "1")
    return gemini_text.generate(prompt, config=config)


def _calls_from(text: str) -> str:
    return text[:6000]


# ------------------------------------------------------------------ run
def _binding_inputs(res) -> dict:
    """run.json.inputs 에 남길 자산 바인딩 기록(#393)."""
    if res is None:
        return {}
    return {
        "asset_kit": res.report.get("kit", ""),
        "asset_prompts_ref": asset_bind.PROMPTS_NAME,
        "asset_prompts_sha256": res.prompts_sha256,
        "asset_locks": res.report.get("locks") or [],
        "asset_bindings_ref": asset_bind.BINDINGS_NAME,
    }


def run(spec: dict, channel: str | None, out_path: Path, run_dir: Path, *, json_in: str = "",
        attempts: int = 3, temperature: float = 0.6, max_tokens: int = 4096,
        web_fonts: bool = False, rendered_at: str | None = None, keep_raw: Path | None = None,
        asset_kit: str = "", strict_assets: bool = False) -> dict:
    t0 = time.time()
    brand = brands.load(channel or spec.get("brand") or "living")
    kit_index = None
    if asset_kit:
        kit_index = kitmod.load_kit(asset_kit)
        if kit_index["errors"]:
            return {"ok": False, "task": "393", "stage": "asset-kit", "kit": kit_index["root_rel"],
                    "errors": kit_index["errors"][:12], "error_count": len(kit_index["errors"]),
                    "seconds": round(time.time() - t0, 1), "channel": brand["key"]}
    provider = model = ""
    calls_log: list[dict] = []
    warnings: list[str] = []
    lang_warnings: list[str] = []      # #407: 한국어 사이에 섞인 외국어 문자 처리 기록
    errors: list[str] = []
    validator_name = ""
    source = ""

    if json_in:
        json_path = Path(json_in)
        if not json_path.is_absolute():
            json_path = ROOT / json_path
        try:
            raw_obj = json.loads(json_path.read_text(encoding="utf-8"))
            raw_obj = raw_obj.get("storyboard") if isinstance(raw_obj.get("storyboard"), dict) else raw_obj
            shots_doc, overlays_doc, warnings = normalize_generation(
                raw_obj, spec, brand, kit=kit_index, run_dir=str(run_dir))
        except Exception as exc:
            return {"ok": False, "task": "392", "stage": "json-in", "error": f"--json-in 해석 실패: {exc}",
                    "channel": brand["key"], "seconds": round(time.time() - t0, 1)}
        provider, model, source = "manual", "--json-in", "json-in"
    else:
        prompt = build_prompt(spec, brand, kit_index)
        config = {"temperature": temperature, "maxOutputTokens": max_tokens}
        cur_prompt = prompt
        shots_doc = overlays_doc = None
        last_err = ""
        for attempt in range(1, max(1, attempts) + 1):
            try:
                result = _default_generate(cur_prompt, config) or {}
            except Exception as exc:
                last_err = f"generate 예외: {exc}"
                calls_log.append({"attempt": attempt, "error": last_err})
                continue
            text = result.get("text") or ""
            provider = result.get("provider") or provider
            model = result.get("model") or model
            calls_log.append({"attempt": attempt, "provider": provider, "model": model,
                              "text_chars": len(text), "error": result.get("error")})
            if keep_raw:
                keep_raw.mkdir(parents=True, exist_ok=True)
                _write_text(keep_raw / f"attempt-{attempt}.txt", text or "")
            if not text:
                last_err = result.get("error") or "응답이 비어 있음"
                continue
            try:
                obj = extract_json(text)
                lang = lang_guard.scan_obj(obj)          # #407: 키릴·한자·가나 등 한국어 아닌 문자
                if not lang["ok"]:
                    where = ", ".join(f"{h['script']}:{h['text'][:12]}" for h in lang["hits"][:3])
                    if attempt < max(1, attempts):
                        last_err = f"한국어가 아닌 문자({where})"
                        lang_warnings.append(f"{attempt}회차 응답에 외국어 문자({where}) → 같은 스키마로 재요청")
                        cur_prompt = (prompt + "\n\n[교정 요청]\n" + lang_guard.prompt_note(lang["hits"])
                                      + "\n직전 응답:\n" + _calls_from(text))
                        continue
                    obj = lang_guard.strip_obj(obj)      # 마지막 시도면 지우고 진행(렌더는 막지 않는다)
                    lang_warnings.append(f"외국어 문자({where})를 지우고 진행")
                shots_doc, overlays_doc, warnings = normalize_generation(
                    obj, spec, brand, kit=kit_index, run_dir=str(run_dir))
                attempt_binding = (asset_bind.validate_bindings(
                    kit_index, shots_doc, run_dir=run_dir, spec=spec,
                    overlays=overlays_doc.get("overlays"), strict=strict_assets)
                    if kit_index is not None else None)
                write_run_dir(run_dir, shots_doc, overlays_doc, brand, source="llm",
                              extra_inputs=_binding_inputs(attempt_binding))
                if attempt_binding is not None:
                    asset_bind.write_artifacts(run_dir, attempt_binding)
                errors, val_warnings, validator_name = validate_run(run_dir)
                warnings += val_warnings
                if attempt_binding is not None:
                    errors = list(errors) + attempt_binding.errors
                    warnings += attempt_binding.warnings
                if errors:
                    raise ValueError("; ".join(errors[:12]))
                source = "llm"
                break
            except Exception as exc:
                last_err = f"JSON/검증 실패: {exc}"
                shots_doc = overlays_doc = None
                cur_prompt = (prompt + "\n\n[교정 요청]\n직전 응답이 아래 이유로 실패했다. 같은 스키마의 JSON 객체 하나만 다시 출력하라.\n"
                              f"이유: {last_err}\n직전 응답(잘림):\n{_calls_from(text)}")
        if shots_doc is None:
            return {"ok": False, "task": "392", "stage": "generate", "error": last_err,
                    "calls": calls_log, "seconds": round(time.time() - t0, 1),
                    "channel": brand["key"], "validator": validator_name}

    binding = (asset_bind.validate_bindings(
        kit_index, shots_doc, run_dir=run_dir, spec=spec,
        overlays=overlays_doc.get("overlays"), strict=strict_assets)
        if kit_index is not None else None)
    meta = write_run_dir(run_dir, shots_doc, overlays_doc, brand,
                         source=source or ("llm" if not json_in else "json-in"),
                         extra_inputs=_binding_inputs(binding))
    if binding is not None:
        asset_bind.write_artifacts(run_dir, binding)
    errors, val_warnings, validator_name = validate_run(run_dir)
    warnings += val_warnings
    if binding is not None:
        errors = list(errors) + binding.errors
        warnings += binding.warnings
    if errors:
        stage = "asset-bindings" if (binding is not None and binding.errors) else "validate"
        return {"ok": False, "task": "393" if kit_index is not None else "392", "stage": stage,
                "errors": errors[:12],
                "error_count": len(errors), "warnings": warnings, "validator": validator_name,
                "run_dir": str(run_dir), "calls": calls_log, "seconds": round(time.time() - t0, 1),
                "channel": brand["key"]}

    html_text, render_warnings = render_preview(run_dir, out_path, web_fonts=web_fonts, rendered_at=rendered_at)
    warnings += render_warnings
    warnings = lang_warnings + warnings

    return {
        "ok": True, "task": "393" if kit_index is not None else "392",
        "channel": brand["key"], "brand": brand["label"],
        "provider": provider, "model": model, "calls": len(calls_log),
        "shots": len(shots_doc["shots"]), "overlays": len(overlays_doc["overlays"]),
        "duration_s": shots_doc["project"]["duration_s"],
        "validator": validator_name, "warnings": warnings,
        "out": str(out_path), "run_dir": str(run_dir), "preview": str(run_dir / "preview.html"),
        "asset_kit": ({"kit": kit_index["root_rel"], "locks": len(shots_doc.get("locks") or []),
                       "prompts": str(run_dir / asset_bind.PROMPTS_NAME)} if binding is not None else None),
        "html_bytes": len(html_text.encode("utf-8")), "run_id": meta["run_id"],
        "shots_sha256": meta["shots_sha256"][:16], "seconds": round(time.time() - t0, 1),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="#392 shotkit 방식 HTML 시안 정형화 (무료 LLM 1회 → 검증 → preview.html)")
    ap.add_argument("--spec", help="콘셉트 스펙 JSON (living/economy 공통)")
    ap.add_argument("--channel", help="living | economy (없으면 스펙의 brand)")
    ap.add_argument("--out", help="출력 HTML 경로 (기본 <run-dir>/preview.html)")
    ap.add_argument("--run-dir", help="shotkit 실행 폴더 (기본 out/shotkit_sian/<slug>_<channel>)")
    ap.add_argument("--json-in", default="", help="LLM 호출 없이 이 JSON 으로만 조립·검증·렌더")
    ap.add_argument("--check", default="", help="이미 있는 실행 폴더를 검증+렌더만")
    ap.add_argument("--attempts", type=int, default=3)
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--rendered-at", default=None, help="렌더 시각 고정(결정적 재현·테스트)")
    ap.add_argument("--web-fonts", action="store_true", help="구글 폰트 링크 포함(기본: 오프라인 단일 파일)")
    ap.add_argument("--asset-kit", nargs="?", const="assets/studio_kit", default="",
                    help="고정 자산 킷 폴더(캐릭터·세트장·소품). 값 없이 쓰면 assets/studio_kit (#393)")
    ap.add_argument("--strict-assets", action="store_true",
                    help="자리(placeholder)·빈 이미지도 실패로 본다(승인 시트 필수)")
    ap.add_argument("--drive-dir", default="", help="산출물 복사 폴더(예: G:/내 드라이브/shorts-queue/ref_reports)")
    ap.add_argument("--keep-raw", default="", help="모델 원문 응답을 남길 폴더")
    a = ap.parse_args(argv)

    if a.check:
        run_dir = Path(a.check)
        if not run_dir.is_absolute():
            run_dir = ROOT / run_dir
        errors, warnings, validator_name = validate_run(run_dir)
        binding = None
        if a.asset_kit:
            try:
                kit_index = kitmod.load_kit(a.asset_kit)
                shots_doc = json.loads((run_dir / "shots.json").read_text(encoding="utf-8"))
                overlays_doc = json.loads((run_dir / "text-overlays.json").read_text(encoding="utf-8"))
                binding = asset_bind.validate_bindings(
                    kit_index, shots_doc, run_dir=run_dir,
                    overlays=overlays_doc.get("overlays"), strict=a.strict_assets,
                    existing_prompts=asset_bind.read_prompts(run_dir))
                errors = list(errors) + binding.errors
                warnings = list(warnings) + binding.warnings
                if binding.ok:
                    asset_bind.write_artifacts(run_dir, binding)
            except Exception as exc:
                errors = list(errors) + [f"자산 킷 검사 실패: {exc}"]
        out = Path(a.out) if a.out else run_dir / "preview.html"
        html_text, render_warnings = render_preview(run_dir, out, web_fonts=a.web_fonts, rendered_at=a.rendered_at)
        res = {"ok": not errors, "task": "393" if binding is not None else "392", "stage": "check",
               "run_dir": str(run_dir), "out": str(out), "validator": validator_name,
               "errors": errors[:12], "error_count": len(errors),
               "warnings": warnings + render_warnings,
               "asset_kit": ({"kit": binding.report.get("kit"),
                              "locks": len(binding.report.get("locks") or [])}
                             if binding is not None else None),
               "html_bytes": len(html_text.encode("utf-8"))}
        print("RESULT " + json.dumps(res, ensure_ascii=False))
        return 0 if not errors else 1

    if not a.spec:
        print("ERROR: --spec 또는 --check 가 필요합니다")
        return 2

    spec_path = Path(a.spec)
    if not spec_path.is_absolute():
        spec_path = ROOT / spec_path
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except Exception as exc:
        print("RESULT " + json.dumps({"ok": False, "task": "392", "error": f"스펙 읽기 실패: {exc}"},
                                     ensure_ascii=False))
        return 1

    slug = clean(spec.get("slug") or spec.get("id") or "sian")
    try:
        chan = brands.resolve(a.channel or spec.get("brand") or "living")
    except ValueError as exc:
        print("RESULT " + json.dumps({"ok": False, "task": "392", "error": str(exc)}, ensure_ascii=False))
        return 2
    run_dir = Path(a.run_dir) if a.run_dir else ROOT / "out" / "shotkit_sian" / f"{slug}_{chan}"
    if not run_dir.is_absolute():
        run_dir = ROOT / run_dir
    out_path = Path(a.out) if a.out else run_dir / "preview.html"
    if not out_path.is_absolute():
        out_path = ROOT / out_path

    res = run(spec, a.channel, out_path, run_dir, json_in=a.json_in, attempts=a.attempts,
              temperature=a.temperature, max_tokens=a.max_tokens, web_fonts=a.web_fonts,
              rendered_at=a.rendered_at, keep_raw=Path(a.keep_raw) if a.keep_raw else None,
              asset_kit=a.asset_kit, strict_assets=a.strict_assets)

    drive_error = ""
    if res.get("ok") and a.drive_dir:
        try:
            d = Path(a.drive_dir)
            d.mkdir(parents=True, exist_ok=True)
            for name in ("preview.html", "shots.json", "text-overlays.json", "brand-lock.snapshot.md", "run.json"):
                src = run_dir / name
                if src.exists():
                    dst = d / (f"{slug}_{chan}_{name}" if name != "preview.html" else f"{slug}_{chan}.html")
                    shutil.copy2(src, dst)
            res["drive_dir"] = str(d)
        except Exception as exc:
            drive_error = f"드라이브 복사 실패: {exc}"
            res["ok"] = False
            res["drive_error"] = drive_error

    print("RESULT " + json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1
