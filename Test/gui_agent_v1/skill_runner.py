"""4층 기억·스킬: skills/<name>.json 재생(LLM 0토큰) + 학습(planner 성공 시 저장) + logs/process_events.jsonl.
사용:
  python skill_runner.py run coupang_save_html [--set pid=8422871636]
  python skill_runner.py list
  python skill_runner.py learn <name> "목표 문장" [--omni] [--window 제목] [--max-steps 12]
"""
from __future__ import annotations
import argparse, json, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SKILLS, LOGS = HERE / "skills", HERE / "logs"
EVENTS = LOGS / "process_events.jsonl"


def log_event(**kw):
    EVENTS.parent.mkdir(exist_ok=True)
    kw = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "domain": "gui_infra", **kw}
    with EVENTS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(kw, ensure_ascii=False) + "\n")


def load_skill(name: str) -> dict:
    return json.loads((SKILLS / f"{name}.json").read_text(encoding="utf-8"))


def save_skill(name: str, goal: str, steps: list, params: dict | None = None):
    SKILLS.mkdir(exist_ok=True)
    d = {"name": name, "goal": goal, "params": params or {}, "steps": steps, "learned": time.strftime("%Y-%m-%d")}
    (SKILLS / f"{name}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def subst(obj, params: dict):
    if isinstance(obj, str):
        return re.sub(r"\$\{(\w+)\}", lambda m: str(params[m.group(1)]), obj)
    if isinstance(obj, list):
        return [subst(x, params) for x in obj]
    if isinstance(obj, dict):
        return {k: subst(v, params) for k, v in obj.items()}
    return obj


def run_skill(name: str, overrides: dict | None = None, backend=None, relocate_fn=None) -> dict:
    from action_backend import make_backend
    sk = load_skill(name)
    params = {**sk.get("params", {}), **(overrides or {})}
    # 파생 파라미터(${out} 등이 pid 를 참조) — 2회 치환으로 중첩 해결
    for _ in range(2):
        params = {k: subst(v, params) if isinstance(v, str) else v for k, v in params.items()}
    g = sk.get("guards", {})
    bad = [k for k in g.get("required", []) if params.get(k) in (None, "", "REQUIRED")]
    bad += [k for k in g.get("digits", []) if not str(params.get(k, "")).isdigit()]
    if g.get("action_label_in") and params.get("action_label") not in g["action_label_in"]:
        bad.append("action_label")
    # never_click: bg_click 대상 이름에 금지 단어가 있으면 실행 전 정적 차단
    for st in sk["steps"]:
        nm = str(subst(st, params).get("name", "")) if st.get("op") == "bg_click" else ""
        if any(w.lower() in nm.lower() for w in g.get("never_click", [])):
            bad.append("never_click:" + nm)
    if bad:
        log_event(event="guard_fail", skill=name, bad=bad, tokens=0)
        return {"ok": False, "step": -1, "error": f"guard: invalid params {sorted(set(bad))}"}
    if g.get("dry_run_default") and params.get("confirm") != "yes":
        log_event(event="dry_run", skill=name, tokens=0)
        return {"ok": True, "dry_run": True, "params": params, "note": "실행하려면 --set confirm=yes"}
    be = backend or make_backend()
    be.reset()
    t0 = time.time()
    log_event(event="skill_start", skill=name, backend=be.name, params=params, tokens=0)
    skipped = {}  # continue_on_site_fail: 사이트 → 사유 (로그인/캡차/요소없음 → 다음 사이트로)
    for i, step in enumerate(sk["steps"]):
        site = step.get("site")
        if site in skipped:
            continue
        act = subst(step, params)
        try:
            res = be.execute(act)
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            log_event(event="step_fail", skill=name, step=i, op=act.get("op"), error=err)
            from action_backend import SafetyStop
            if site and sk.get("continue_on_site_fail") and (
                    not isinstance(e, SafetyStop) or str(e).startswith("blocked UI")):
                # 재시도 0회: 해당 사이트만 건너뛰고 1줄 기록(TG_TOPIC_PUBLISH 알림 대상) 후 다음 사이트
                skipped[site] = err
                log_event(event="site_skipped", skill=name, site=site, step=i, error=err,
                          notify="TG_TOPIC_PUBLISH", tokens=0)
                continue
            if isinstance(e, SafetyStop):  # 안전선 위반은 복구 대상 아님
                log_event(event="skill_end", skill=name, ok=False, sec=round(time.time() - t0, 1), tokens=0)
                return {"ok": False, "step": i, "error": err}
            import recovery  # Agent S4 식 1회 자기 보정 → 재실패 시 중단·기록
            rec = recovery.try_recover(name, i, act, err, be.execute, log_event, relocate_fn=relocate_fn,
                                       skills_dir=SKILLS)
            if not rec["ok"]:
                log_event(event="skill_end", skill=name, ok=False, sec=round(time.time() - t0, 1), tokens=0)
                return {"ok": False, "step": i, "error": err, "artifact": rec["artifact"],
                        "reason_code": rec["reason_code"]}
            res = rec["result"]
        log_event(event="step_ok", skill=name, step=i, op=act["op"], result=res)
    out = {"ok": not skipped, "sec": round(time.time() - t0, 1), "params": params}
    if skipped:
        out["skipped_sites"] = skipped
    log_event(event="skill_end", skill=name, ok=out["ok"], sec=out["sec"], skipped=sorted(skipped), tokens=0)
    return out


def learn(name: str, goal: str, use_omni=False, window=None, max_steps=12) -> dict:
    """눈→뇌→손 루프. 모든 단계 성공 + done 이면 skills/<name>.json 저장."""
    from action_backend import make_backend
    from perception import perceive
    from planner import Planner, Escalate, AskUser
    be, pl, done_steps, last = make_backend(), Planner(goal), [], ""
    be.reset()
    log_event(event="learn_start", name=name, goal=goal)
    for _ in range(max_steps):
        try:
            d = pl.next_action(perceive(window, use_omni), last)
        except (Escalate, AskUser) as e:
            log_event(event="escalate", name=name, kind=type(e).__name__, msg=str(e))
            return {"ok": False, "escalate": f"{type(e).__name__}: {e}"}
        if d.get("done"):
            save_skill(name, goal, done_steps)
            log_event(event="skill_saved", name=name, steps=len(done_steps))
            return {"ok": True, "saved": name, "steps": len(done_steps)}
        try:
            last = json.dumps(be.execute(d["action"]), ensure_ascii=False)
            done_steps.append(d["action"])
        except Exception as e:
            last = f"FAIL {type(e).__name__}: {e}"
            log_event(event="step_fail", name=name, error=last)
    return {"ok": False, "error": "max_steps"}


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("name"); r.add_argument("--set", action="append", default=[])
    sub.add_parser("list")
    l = sub.add_parser("learn"); l.add_argument("name"); l.add_argument("goal")
    l.add_argument("--omni", action="store_true"); l.add_argument("--window")
    l.add_argument("--max-steps", type=int, default=12)
    a = ap.parse_args(argv)
    if a.cmd == "list":
        for p in sorted(SKILLS.glob("*.json")):
            print(p.stem, "-", load_skill(p.stem).get("goal", ""))
        return 0
    if a.cmd == "run":
        res = run_skill(a.name, dict(s.split("=", 1) for s in a.set))
    else:
        res = learn(a.name, a.goal, a.omni, a.window, a.max_steps)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
