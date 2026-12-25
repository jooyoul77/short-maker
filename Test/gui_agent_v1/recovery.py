"""Agent S4 식 실패 자동 복구: 요소 탐색·클릭 실패 시 UIA 재열거 + OmniParser + gemma4:12b 로 '딱 1회' 재탐색.
성공 좌표/선택자는 skills/<name>.candidates.jsonl 에 후보로만 기록(원본 스킬 덮어쓰기 금지, 검증 후 사람이 승격).
재시도도 실패 → 무한루프 금지, 스크린샷 저장 + logs/process_events.jsonl(domain=gui_infra,status=fail) 기록 후 중단."""
from __future__ import annotations
import json, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECOVERABLE_OPS = ("click", "bg_click", "bg_type", "bg_read", "bg_expect")


def reason_code(err: str) -> str:
    low = err.lower()
    if "not found" in low:
        return "element_not_found"
    if "timeout" in low:
        return "timeout"
    return "step_error"


def _llm_pick(act: dict, elements: list, omni_text: str, llm=None) -> dict | None:
    """gemma4:12b 에게 후보 요소 중 1개 선택시킨다. 반환 {"index":n} 또는 {"x":..,"y":..}."""
    from planner import chat, parse_json
    llm = llm or chat
    lines = [f'[{i}] {e["type"]} "{e["name"][:40]}" id={e["id"]} rect={e["rect"]}'
             for i, e in enumerate(elements[:120])]
    prompt = (f"실패한 행동: {json.dumps(act, ensure_ascii=False)}\nUIA 요소:\n" + "\n".join(lines)
              + (f"\nOmniParser 요소:\n{omni_text}" if omni_text else "")
              + '\n같은 목적의 요소 1개를 골라 {"index":번호} 또는 {"x":정수,"y":정수} JSON 으로만 답해라. 없으면 {"none":true}.')
    msgs = [{"role": "system", "content": "GUI 요소 재탐색기. JSON 외 출력 금지."},
            {"role": "user", "content": prompt}]
    d = parse_json(llm(msgs))
    return None if d.get("none") else d


def relocate(act: dict, snapshot=None, omni=None, llm=None) -> dict | None:
    """실패한 act 의 보정판(새 선택자/좌표). 못 찾으면 None. snapshot/omni/llm 은 주입 가능(테스트)."""
    if snapshot is None:
        from bg_backend import uia_snapshot as snapshot
    snap = snapshot(act.get("title", ""))
    elements = snap.get("elements", []) if snap.get("found") else []
    omni_text = ""
    if omni:
        try:
            omni_text = omni()
        except Exception:
            omni_text = ""
    if not elements and not omni_text:
        return None
    d = _llm_pick(act, elements, omni_text, llm)
    if not d:
        return None
    new = dict(act)
    if "index" in d and 0 <= int(d["index"]) < len(elements[:120]):
        e = elements[int(d["index"])]
        if act["op"] == "click":
            l, t, r, b = e["rect"]
            new.update(x=(l + r) // 2, y=(t + b) // 2)
        else:
            new.pop("name", None)
            new.pop("id", None)
            new.update({"id": e["id"]} if e["id"] else {"name": e["name"]})
        return new
    if "x" in d and "y" in d and act["op"] == "click":
        new.update(x=int(d["x"]), y=int(d["y"]))
        return new
    return None


def save_candidate(skill: str, step: int, old: dict, new: dict, skills_dir: Path | None = None) -> Path:
    p = (skills_dir or HERE / "skills") / f"{skill}.candidates.jsonl"
    p.parent.mkdir(exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "step": step, "old": old, "new": new,
                            "verified": True, "promoted": False}, ensure_ascii=False) + "\n")
    return p


def save_failure_shot(capture=None) -> str:
    """스크린샷 저장 경로. 실패해도 빈 문자열(중단 흐름은 막지 않음)."""
    try:
        if capture is None:
            from perception import capture as capture_fn
            return str(capture_fn()[0])
        return str(capture())
    except Exception:
        return ""


def try_recover(skill: str, step: int, act: dict, err: str, execute, log_event, *, relocate_fn=None,
                capture=None, skills_dir: Path | None = None) -> dict:
    """실패 step 1회 복구. 반환 {"ok":True,"result":..,"new":..} 또는 {"ok":False,"error","artifact","reason_code"}."""
    if act.get("op") not in RECOVERABLE_OPS:
        return _abort(skill, step, act, err, log_event, capture, "not_recoverable")
    log_event(event="recovery_start", skill=skill, step=step, op=act["op"], error=err)
    try:
        new = (relocate_fn or relocate)(act)
    except Exception as e:
        return _abort(skill, step, act, f"{err} | relocate: {type(e).__name__}: {e}", log_event, capture, "relocate_error")
    if not new:
        return _abort(skill, step, act, err, log_event, capture, "relocate_none")
    try:
        res = execute(new)
    except Exception as e:  # 2회 연속 실패 → 중단(재복구 없음)
        return _abort(skill, step, new, f"{type(e).__name__}: {e}", log_event, capture, "retry_failed")
    cand = save_candidate(skill, step, act, new, skills_dir)
    log_event(event="recovery_ok", skill=skill, step=step, new=new, candidate=str(cand))
    return {"ok": True, "result": res, "new": new}


def _abort(skill, step, act, err, log_event, capture, why) -> dict:
    shot = save_failure_shot(capture)
    code = reason_code(err) if why in ("not_recoverable", "relocate_none") else f"{why}:{reason_code(err)}"
    log_event(event="gui_abort", domain="gui_infra", status="fail", reason_code=code, artifact=shot,
              skill=skill, step=step, op=act.get("op"), error=err[:300])
    return {"ok": False, "error": err, "artifact": shot, "reason_code": code}
