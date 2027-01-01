"""#289 서킷 브레이커: 노출 점검 결과(index_health.json)로 safe/normal 모드를 정한다. 순수 함수 + 수동 복귀 CLI.
python -m blog_auto.circuit --show | --set normal|safe --reason "..." [--hours 72]"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta

from . import config, slots

STATE = config.STATE_DIR / "index_health.json"
DEFAULTS = {"window": 5, "enter_safe_missing": 2, "exit_safe_indexed_streak": 3,
            "min_samples": 3, "stale_hours": 48, "cooldown_hours": 0, "exit_safe_min_info_posts": 5}
DEFAULT_MODES = {"safe": {"slots": ["naver_1030"], "jitter_min": 25},
                 "normal": {"slots": ["naver_1030", "naver_1930"], "jitter_min": 0}}
VERDICTS = ("INDEXED", "MISSING", "UNKNOWN")


def policy(cfg: dict | None) -> dict:
    mp = (cfg or {}).get("mode_policy") or {}
    out = {**DEFAULTS, **{k: v for k, v in mp.items() if k in DEFAULTS}}
    out["safe"] = {**DEFAULT_MODES["safe"], **(mp.get("safe") or {})}
    out["normal"] = {**DEFAULT_MODES["normal"], **(mp.get("normal") or {})}
    out["hold"] = list(mp.get("hold", ["naver_1500"]))
    out["exempt_slots"] = list(mp.get("exempt_slots", ["magazine_sat", "blogger_0800"]))
    return out


def load(path=None) -> dict:
    d = config.read_json(path or STATE, {})
    return d if isinstance(d, dict) else {}


def parse_ts(s) -> datetime | None:
    """ISO 문자열 → KST naive. 못 읽으면 None."""
    try:
        d = datetime.fromisoformat(str(s))
    except (TypeError, ValueError):
        return None
    if d.tzinfo is not None:
        d = d.astimezone(config.KST).replace(tzinfo=None)
    return d


def iso(now: datetime) -> str:
    return now.strftime("%Y-%m-%dT%H:%M:%S+09:00")


def decide(posts, current_mode: str, pol: dict, *, manual_until="", now: datetime | None = None, info_posts: int | None = None) -> tuple[str, str]:
    pol = {**DEFAULTS, **(pol or {})}
    cur = current_mode if current_mode in ("safe", "normal") else "safe"
    mu = parse_ts(manual_until) if manual_until else None
    if mu and (now or config.now_kst()) < mu:
        return cur, "manual_hold"
    seq = [p for p in (posts or []) if isinstance(p, dict) and p.get("verdict") in VERDICTS][:int(pol["window"])]
    known = [p for p in seq if p["verdict"] != "UNKNOWN"]
    if len(known) < int(pol["min_samples"]):
        return cur, f"insufficient_samples:{len(known)}"
    missing = sum(1 for p in seq if p["verdict"] == "MISSING")
    if missing >= int(pol["enter_safe_missing"]):
        return "safe", f"missing={missing}"
    streak = 0
    for p in seq:
        if p["verdict"] != "INDEXED":
            break
        streak += 1
    if streak >= int(pol["exit_safe_indexed_streak"]):
        need = int(pol["exit_safe_min_info_posts"])
        if cur == "safe" and info_posts is not None and info_posts < need:
            return cur, f"need_info_posts:{info_posts}/{need}"
        return "normal", f"indexed_streak={streak}"
    return cur, "hold"


def allowed_slots(mode: str, pol: dict) -> list[str]:
    pol = pol if "safe" in pol else policy({"mode_policy": pol})
    base = list((pol.get("normal") if mode == "normal" else pol.get("safe"))["slots"])
    return base + [s for s in pol.get("exempt_slots", []) if s not in base]


def gate(slot: str, cfg: dict | None = None, state: dict | None = None) -> str | None:
    """None(통과) | 'mode_hold'"""
    pol = policy(cfg)
    info = slots.SLOTS.get(slot)
    if not info or info["platform"] != "naver" or slot in pol["exempt_slots"]:
        return None
    mode = (state if state is not None else load()).get("mode", "safe")
    if slot in pol["hold"] or slot not in allowed_slots(mode, pol):
        return "mode_hold"
    return None


def current(cfg: dict | None = None, state: dict | None = None, now: datetime | None = None) -> dict:
    st = state if state is not None else load()
    pol = policy(cfg)
    mode = st.get("mode") if st.get("mode") in ("safe", "normal") else "safe"
    chk = parse_ts(st.get("checked_at")) or parse_ts(st.get("updated_at"))
    now = now or config.now_kst()
    stale = chk is None or (now - chk) > timedelta(hours=float(pol["stale_hours"]))
    return {"mode": mode, "allowed": allowed_slots(mode, pol), "reason": st.get("mode_reason", ""),
            "checked_at": st.get("checked_at", ""), "stale": stale,
            "jitter_min": int(pol[mode].get("jitter_min", 0))}


def set_manual(mode: str, reason: str, hours: float = 72, path=None, now: datetime | None = None) -> dict:
    path = path or STATE
    st = load(path)
    now = now or config.now_kst()
    old = st.get("mode", "safe")
    st.setdefault("schema", "blog_index_health_v1")
    st.update(mode=mode, mode_changed_at=iso(now), mode_reason=f"manual: {reason}", updated_at=iso(now),
              manual_until=iso(now + timedelta(hours=hours)))
    hist = list(st.get("history") or [])
    hist.append({"at": iso(now), "from": old, "to": mode, "reason": f"manual: {reason}"})
    st["history"] = hist[-20:]
    config.write_json(path, st)
    return st


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="블로그 노출 서킷 브레이커 모드")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--set", choices=["safe", "normal"])
    ap.add_argument("--reason", default="수동")
    ap.add_argument("--hours", type=float, default=72)
    a = ap.parse_args(argv)
    if a.set:
        set_manual(a.set, a.reason, a.hours)
    st = load()
    c = current(config.load_schedule(), st)
    print(f"mode={c['mode']} reason={c['reason']} checked_at={c['checked_at'] or '-'} stale={c['stale']} "
          f"manual_until={st.get('manual_until') or '-'} allowed={','.join(c['allowed'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
