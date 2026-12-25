"""Blender 경량 2단 QA 게이트.

1단(코드 수치, bpy, 1초): 공중 부양 · 다리/본 누락 · 카메라 시야 막힘  → `check_numeric`
2단(gemma4 비전 1회, 0원): 과노출(백화) · 블랙아웃 · 명백한 구도 이탈  → `check_still`
QA 원칙: 자동 코드 수정·재렌더 금지. 불합격이면 원인 1줄+스틸만 logs/process_events.jsonl(domain=blender)에 남기고 중단·보고.

CLI:
  python -m studio.blender_kit.qa_gate run  씬.blend 스틸.png [--task ID] [--ref 원작.png]
        [--require-addon 이름 ...] [--no-pil-post]
        --ref: 원작 vs 결과 나란히 `_compare.png` 생성 + 비전 1회 대조(대용 도형/다른 형태/질감 미구현 → FAIL)
        --require-addon/--no-pil-post: 미충족 시 즉시 FAIL(blocked) — "완료+한계 기재" 금지(no_substitution)
  python -m studio.blender_kit.qa_gate smoke
"""
from __future__ import annotations
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

from . import guard, judge
from .events import LOG, log_event

BLENDER = r"D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe"
HERE = Path(__file__).resolve().parent
FAIL_STILLS = LOG.parent / "blender_qa_fail"

STILL_PROMPT = """You are a visual QA judge for a 3D Blender render still. Check ONLY these three:
(1) overexposed / washed-out white image, (2) blackout (image almost entirely black), (3) clearly broken composition
(main subject cut off, out of frame, or tiny/missing). Ignore everything else.
Reply JSON only: {"verdict":"PASS|FAIL","defect":"overexposed|blackout|composition|none","note":"one short line"}"""


def _cfg(acc: dict | None = None) -> dict:
    acc = acc or guard.load()
    return {"tol": 10.0, "eps": 0.05, "black": 0.90, "white": 235, **{
        k: v for k, v in (("tol", acc.get("qa_gate", {}).get("levitation_tol_mm")),
                          ("eps", acc.get("qa_gate", {}).get("camera_block_eps_m")),
                          ("black", acc.get("qa_gate", {}).get("blackout_pixel_ratio_max")),
                          ("white", acc.get("qa_gate", {}).get("whiteout_mean_luma_min"))) if v is not None}}


def measure_blend(blend, blender: str = BLENDER, timeout: int = 120) -> dict:
    """blend 파일을 헤드리스 Blender 로 열어 1단 측정값을 얻는다."""
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "m.json"
        r = subprocess.run([blender, "-b", str(blend), "--python", str(HERE / "qa_measure.py"), "--", str(out)],
                           capture_output=True, text=True, timeout=timeout)
        if not out.exists():
            raise RuntimeError(f"Blender 측정 실패 rc={r.returncode}: {(r.stderr or r.stdout)[-300:]}")
        return json.loads(out.read_text(encoding="utf-8"))


def check_numeric(m: dict, acc: dict | None = None) -> list[tuple[str, str]]:
    """측정값 → [(reason_code, 한 줄 원인)]. 비어 있으면 PASS."""
    c = _cfg(acc); fails = []
    for e in m.get("levitation", []):
        if e["gap_mm"] is not None and e["gap_mm"] > c["tol"]:
            fails.append(("levitation", f"공중 부양: {e['name']} 바닥에서 {e['gap_mm']}mm 뜸(허용 {c['tol']}mm)"))
    for n in m.get("no_support", []):
        fails.append(("levitation", f"지지면 없음: {n} 아래에 바닥/러그가 없어 접촉 판정 불가"))
    for r in m.get("rigs", []):
        if r["leg_bones"] < 2:
            fails.append(("missing_bones", f"다리 본 누락: {r['armature']} 하체 본 {r['leg_bones']}개(최소 2)"))
        elif r["meshes"] and not r["leg_weights"]:
            fails.append(("missing_bones", f"하체 메시 누락: {r['armature']} 에 하체 웨이트 그룹 없음"))
    for n in m.get("characters_without_rig", []):
        fails.append(("missing_bones", f"리그 누락: 캐릭터 {n} 에 Armature 없음"))
    if m.get("camera") is None:
        fails.append(("camera_blocked", "활성 카메라 없음"))
    for b in m.get("camera_blocked", []):
        fails.append(("camera_blocked", f"시야 막힘: 카메라→{b['subject']} 사이에 {b['blocker']}({b['at_m']}m)"))
    return fails


def _pixels(img) -> dict:
    from PIL import Image
    h = Image.open(img).convert("L").histogram(); n = max(1, sum(h))
    return {"mean": sum(i * v for i, v in enumerate(h)) / n, "black": sum(h[:8]) / n}


def check_still(img, acc: dict | None = None, ask_fn=judge.ask, require_vision: bool = True) -> list[tuple[str, str]]:
    """2단: 픽셀 근거 + gemma4 비전 1회. ERROR(ollama 불가)는 통과로 속이지 않고 실패 처리(require_vision)."""
    c = _cfg(acc); fails = []
    px = _pixels(img)
    if px["mean"] >= c["white"]:
        fails.append(("overexposed", f"과노출(백화): 평균 휘도 {px['mean']:.0f} ≥ {c['white']}"))
    if px["black"] >= c["black"]:
        fails.append(("blackout", f"블랙아웃: 검은 픽셀 {px['black']:.0%} ≥ {c['black']:.0%}"))
    rep = judge.judge_image(img, ask_fn=ask_fn, prompt=STILL_PROMPT, models=judge.MODELS[:1] if ask_fn is judge.ask else judge.MODELS)
    v = rep["verdict"]
    if v == "FAIL":
        d = rep.get("report", {}).get("defect", "composition")
        if not any(f[0] == d for f in fails):
            fails.append((d if d in ("overexposed", "blackout", "composition") else "composition",
                          f"비전 판정 FAIL({d}): {str(rep.get('report', {}).get('note', ''))[:80]}"))
    elif v == "ERROR" and require_vision:
        fails.append(("vision_unavailable", "gemma4 비전 판정 불가(ollama 응답 없음) — 통과로 처리하지 않음"))
    return fails


REF_PROMPT = """Left half = REFERENCE (original final shot). Right half = MY RESULT. Compare 1:1.
FAIL if the result is a clearly different shape/character, uses a stand-in primitive (sphere/cube) instead of the real subject,
or lacks the reference's main texture/material. Minor lighting/angle differences are OK.
Reply JSON only: {"verdict":"PASS|FAIL","defect":"ref_mismatch|none","note":"one short line"}"""


def check_addons(m: dict, require_addons=(), no_pil_post: bool = False) -> list[tuple[str, str]]:
    """no_substitution: 지시한 애드온 미사용·PIL 후처리 땜빵이면 FAIL(blocked). 확인 불가도 통과로 속이지 않는다."""
    fails = []
    have = [a.lower() for a in m.get("addons", [])]
    for need in require_addons:
        if not any(need.lower() in a for a in have):
            fails.append(("shortcut_substitution", f"필수 도구 미사용: {need} 가 켜진 애드온 목록에 없음(대체 금지, blocked)"))
    if no_pil_post and m.get("pil_post"):
        fails.append(("shortcut_substitution", "PIL 후처리 땜빵 감지(pil_post) — Blender 내부 컴포지팅만 허용"))
    return fails


def make_compare(ref, still, out: Path | None = None) -> Path:
    """원작(좌) | 결과(우) 나란히 붙인 비교시트."""
    from PIL import Image
    a, b = Image.open(ref).convert("RGB"), Image.open(still).convert("RGB")
    h = min(a.height, b.height, 720)
    a = a.resize((max(1, round(a.width * h / a.height)), h)); b = b.resize((max(1, round(b.width * h / b.height)), h))
    sheet = Image.new("RGB", (a.width + b.width + 8, h), (255, 255, 255))
    sheet.paste(a, (0, 0)); sheet.paste(b, (a.width + 8, 0))
    out = Path(out) if out else Path(still).with_name(Path(still).stem + "_compare.png")
    sheet.save(out)
    return out


def check_ref(ref, still, ask_fn=judge.ask, require_vision: bool = True) -> tuple[list[tuple[str, str]], Path]:
    sheet = make_compare(ref, still)
    rep = judge.judge_image(sheet, ask_fn=ask_fn, prompt=REF_PROMPT, models=judge.MODELS[:1] if ask_fn is judge.ask else judge.MODELS)
    v = rep["verdict"]
    if v == "FAIL":
        return [("ref_mismatch", f"원작 대조 FAIL: {str(rep.get('report', {}).get('note', ''))[:80]}")], sheet
    if v == "ERROR" and require_vision:
        return [("vision_unavailable", "원작 대조 비전 판정 불가 — 통과로 처리하지 않음")], sheet
    return [], sheet


def run_gate(blend, still, task_id: str = "", measured: dict | None = None, ask_fn=judge.ask,
             blender: str = BLENDER, log: Path = LOG, require_vision: bool = True,
             ref=None, require_addons=(), no_pil_post: bool = False) -> dict:
    """1단 → 2단. 불합격이면 원인 1줄+스틸을 기록하고 즉시 중단(자동 수정·재렌더 없음)."""
    fails = []
    m = measured if measured is not None else measure_blend(blend, blender)
    fails += check_addons(m, require_addons, no_pil_post)
    fails += check_numeric(m)
    stage = "numeric" if fails else "vision"
    sheet = None
    if not fails:   # 1단 실패면 비전 호출 생략(비용·시간 절약)
        fails += check_still(still, ask_fn=ask_fn, require_vision=require_vision)
        if ref and not fails:
            rf, sheet = check_ref(ref, still, ask_fn=ask_fn, require_vision=require_vision)
            fails += rf
    res = {"pass": not fails, "stage": stage if fails else "all", "fails": [f[1] for f in fails],
           "codes": [f[0] for f in fails], "measure": m}
    if sheet:
        res["compare"] = str(sheet)
    if fails:
        kept = still
        try:
            FAIL_STILLS.mkdir(parents=True, exist_ok=True)
            kept = FAIL_STILLS / f"{task_id or 'qa'}_{Path(still).name}"
            if log != LOG:
                kept = Path(still)
            else:
                shutil.copy2(still, kept)
        except Exception:
            kept = still
        log_event("qa_gate", "fail", task_id=task_id, reason_code=fails[0][0], log=log,
                  cause=fails[0][1], still=str(kept), failed_stage=stage)
        res["still"] = str(kept)
    else:
        log_event("qa_gate", "pass", task_id=task_id, log=log)
    return res


def smoke(out_dir: Path | None = None, blender: str = BLENDER, use_vision: bool = True) -> dict:
    """정상 샘플 PASS + 의도적 공중 부양/과노출 샘플 FAIL 검출 확인."""
    out_dir = Path(out_dir or tempfile.mkdtemp(prefix="qa_smoke_"))
    subprocess.run([blender, "-b", "--python", str(HERE / "qa_smoke_scene.py"), "--", str(out_dir)],
                   capture_output=True, text=True, timeout=300, check=True)
    ev = out_dir / "smoke_events.jsonl"
    ask = judge.ask if use_vision else (lambda m, i, prompt=None: ('{"verdict":"PASS","defect":"none","note":"stub"}', 0.0))
    r = {k: run_gate(out_dir / f"{k}.blend", out_dir / f"{k}.png", task_id=f"smoke_{k}", ask_fn=ask,
                     blender=blender, log=ev, require_vision=use_vision)
         for k in ("good", "floating", "overexposed")}
    ok = r["good"]["pass"] and "levitation" in r["floating"]["codes"] and "overexposed" in r["overexposed"]["codes"]
    return {"ok": ok, "dir": str(out_dir), **{k: {"pass": v["pass"], "fails": v["fails"]} for k, v in r.items()}}


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["smoke"]:
        res = smoke(use_vision="--no-vision" not in a); print(json.dumps(res, ensure_ascii=False, indent=2)); sys.exit(0 if res["ok"] else 1)
    if a[:1] == ["run"] and len(a) >= 3:
        g = lambda k: a[a.index(k) + 1] if k in a else ""
        reqs = [a[i + 1] for i, x in enumerate(a) if x == "--require-addon" and i + 1 < len(a)]
        res = run_gate(a[1], a[2], task_id=g("--task"), ref=g("--ref") or None, require_addons=reqs,
                       no_pil_post="--no-pil-post" in a); res.pop("measure"); print(json.dumps(res, ensure_ascii=False, indent=2)); sys.exit(0 if res["pass"] else 2)
    print(__doc__); sys.exit(64)
