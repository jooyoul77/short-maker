"""process_events.jsonl 실행 기록기 + 병목 요약기 (표준 라이브러리만, LLM 토큰 0).

사용:
  python tools/log_event.py append --task-id 8047 --track econ --stage render \
      --result fail --reason-code gpu_busy --elapsed-s 120 --est-cost-usd 0 --model sonnet
  # reason_code 는 docs/reason_codes.md 표준 12종 권장(자유 문구도 허용)
  python tools/log_event.py summary --days 7 [--file 경로]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_FILE = Path(__file__).resolve().parent.parent / "logs" / "process_events.jsonl"
TRACKS = ("econ", "livingpick", "blog", "deskdive", "3d", "infra")
STAGES = ("fetch", "script", "fact_gate", "tts", "render", "qa", "publish", "unknown")
RESULTS = ("pass", "fail", "blocked", "paused")
DOMAINS = ("blog", "youtube_econ", "youtube_livingpick", "blender", "gui_infra")
STATUSES = ("ok", "fail", "blocked")
_TRACK_DOMAIN = {"econ": "youtube_econ", "livingpick": "youtube_livingpick", "blog": "blog",
                 "3d": "blender", "infra": "gui_infra", "deskdive": "gui_infra"}
_STATUS_RESULT = {"ok": "pass", "fail": "fail", "blocked": "blocked"}
_RESULT_STATUS = {"pass": "ok", "fail": "fail", "blocked": "blocked", "paused": "blocked"}
FIELDS = ("ts", "task_id", "track", "stage", "result", "reason_code",
          "elapsed_s", "est_cost_usd", "model", "domain", "status")


def domain_of(ev: dict) -> str:
    """이벤트의 domain (구 레코드는 track 에서 유추)."""
    return ev.get("domain") or _TRACK_DOMAIN.get(ev.get("track", ""), "gui_infra")


def status_of(ev: dict) -> str:
    """이벤트의 status ok/fail/blocked (구 레코드는 result 에서 유추)."""
    return ev.get("status") or _RESULT_STATUS.get(ev.get("result", ""), "fail")


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def append_event(file=DEFAULT_FILE, **kw) -> dict:
    """1줄 이벤트를 안전하게 추가. 잘못된 enum 값은 ValueError."""
    kw = dict(kw)
    if not kw.get("result") and kw.get("status"):
        kw["result"] = _STATUS_RESULT.get(kw["status"], "")
    if not kw.get("track") and kw.get("domain"):
        kw["track"] = {v: k for k, v in _TRACK_DOMAIN.items() if k != "deskdive"}.get(kw["domain"], "")
    ev = {
        "ts": kw.get("ts") or _now(),
        "task_id": str(kw.get("task_id", "")),
        "track": kw.get("track", ""),
        "stage": kw.get("stage", ""),
        "result": kw.get("result", ""),
        "reason_code": kw.get("reason_code", "") or "",
        "elapsed_s": float(kw.get("elapsed_s") or 0),
        "est_cost_usd": float(kw.get("est_cost_usd") or 0),
        "model": kw.get("model", "") or "",
    }
    # 선택 필드(하위호환: 값이 있을 때만 기록)
    dom = kw.get("domain") or _TRACK_DOMAIN.get(ev["track"], "")
    if dom:
        ev["domain"] = dom
    if ev["result"] in _RESULT_STATUS:
        ev["status"] = kw.get("status") or _RESULT_STATUS[ev["result"]]
    for k in ("artifact", "note", "template"):
        if kw.get(k):
            ev[k] = str(kw[k])
    if kw.get("seed"):
        ev["seed"] = str(kw["seed"])
    for key, allowed in (("domain", DOMAINS), ("status", STATUSES)):
        if key in ev and ev[key] not in allowed:
            raise ValueError(f"{key}={ev[key]!r} 는 {allowed} 중 하나여야 함")
    for key, allowed in (("track", TRACKS), ("stage", STAGES), ("result", RESULTS)):
        if ev[key] not in allowed:
            raise ValueError(f"{key}={ev[key]!r} 는 {allowed} 중 하나여야 함")
    p = Path(file)
    p.parent.mkdir(parents=True, exist_ok=True)
    if ev.get("seed") and any(e.get("seed") == ev["seed"] for e in load_events(p)):
        return ev  # seed 중복 방지
    line = json.dumps(ev, ensure_ascii=False) + "\n"
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(line)
    return ev


def load_events(file=DEFAULT_FILE, days: float | None = None, now: datetime | None = None) -> list[dict]:
    p = Path(file)
    if not p.exists():
        return []
    cutoff = None
    if days is not None:
        n = now or datetime.now(timezone.utc)
        cutoff = n - timedelta(days=days)
    out = []
    for raw in p.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            ev = json.loads(raw)
            if cutoff is not None:
                t = datetime.fromisoformat(ev["ts"])
                if t.tzinfo is None:
                    t = t.astimezone()
                if t < cutoff:
                    continue
        except (ValueError, KeyError, TypeError):
            continue  # 깨진 줄은 건너뛴다
        out.append(ev)
    return out


def _rate(ok: int, n: int) -> str:
    return f"{100 * ok / n:.0f}%" if n else "-"


def _fmt_s(s: float) -> str:
    return f"{s / 60:.1f}분" if s >= 60 else f"{s:.0f}초"


def summarize(events: list[dict]) -> str:
    if not events:
        return "기록 없음"
    n = len(events)
    ok = sum(e.get("result") == "pass" for e in events)
    total_s = sum(float(e.get("elapsed_s") or 0) for e in events)
    cost = sum(float(e.get("est_cost_usd") or 0) for e in events)
    lines = [f"총 {n}건 | 성공률 {_rate(ok, n)} | 소요 {_fmt_s(total_s)} | 가상비용 ${cost:.2f}"]

    for label, key in (("트랙", "track"), ("단계", "stage")):
        g = defaultdict(lambda: [0, 0])
        for e in events:
            g[e.get(key, "?")][0] += 1
            g[e.get(key, "?")][1] += e.get("result") == "pass"
        parts = [f"{k} {v[1]}/{v[0]}({_rate(v[1], v[0])})" for k, v in sorted(g.items())]
        lines.append(f"{label}별 성공률: " + " · ".join(parts))

    tpl = defaultdict(lambda: [0, 0])                   # 템플릿별 성공률(template 필드가 있는 기록만)
    for e in events:
        if e.get("template"):
            tpl[e["template"]][0] += 1
            tpl[e["template"]][1] += e.get("result") == "pass"
    if tpl:
        lines.append("템플릿별 성공률: " + " · ".join(f"{k} {ok}/{n}({_rate(ok, n)})" for k, (n, ok) in sorted(tpl.items())))

    # 병목: (단계, 사유) 별 비성공 건수 + 낭비 시간
    b = defaultdict(lambda: [0, 0.0])
    for e in events:
        if e.get("result") != "pass":
            k = (e.get("stage", "?"), e.get("reason_code") or e.get("result", "?"))
            b[k][0] += 1
            b[k][1] += float(e.get("elapsed_s") or 0)
    lines.append("병목 Top 3 (단계/사유 · 건수 · 소요):")
    top = sorted(b.items(), key=lambda kv: (-kv[1][0], -kv[1][1]))[:3]
    if not top:
        lines.append("  (없음)")
    for i, ((stage, reason), (c, s)) in enumerate(top, 1):
        lines.append(f"  {i}. {stage}/{reason} · {c}건 · {_fmt_s(s)}")
    return "\n".join(lines)


SEEDS = (
    ("livingpick_balnan", "livingpick", "publish", "ok", "youtube_livingpick", "PD4WWj0PZyQ",
     "발열 발난로 정식 게이트 PASS·일부공개"),
    ("gui_agent_v1_coupang", "infra", "fetch", "ok", "gui_infra", "coupang.html",
     "0토큰 쿠팡 HTML 저장 41초"),
    ("apt_living_v5", "3d", "render", "ok", "blender", "apt_living_v5",
     "0mm 밀착·Spot 광원 완료"),
    ("omniparser_cua_uia", "infra", "qa", "ok", "gui_infra", "OmniParser+Cua+UFO2 UIA",
     "OmniParser+Cua+UFO² UIA 검증"),
    ("naver_1930", "blog", "fact_gate", "fail", "blog", "naver_1930",
     "로보락 팩트 FAIL·naver kind 부재"),
    ("blogger_0800", "blog", "publish", "fail", "blog", "blogger_0800",
     "김장 시드 혼입·미발행 중복"),
    ("us10y_v4", "econ", "qa", "fail", "youtube_econ", "us10y_v4",
     "stt_number_mismatch 21·23.97·11"),
    ("short_28_real", "econ", "qa", "fail", "youtube_econ", "short_28_real",
     "초기 흔들림 15.5%"),
    ("deskdive", "deskdive", "qa", "blocked", "gui_infra", "DeskDive", "무인 확인 불가"),
)
_SEED_REASON = {"us10y_v4": "stt_number_mismatch", "naver_1930": "fact_fail",
                "short_28_real": "jitter_fail", "blogger_0800": "unknown", "deskdive": "unknown"}


def seed_events(file=DEFAULT_FILE) -> int:
    """2026-12-25 핵심 실전 이력 초기 시드(seed 키로 중복 방지). 새로 쓴 건수 반환."""
    n = 0
    for key, track, stage, st, dom, art, note in SEEDS:
        before = len(load_events(file))
        append_event(file, task_id=f"seed_{key}", track=track, stage=stage, status=st,
                     domain=dom, artifact=art, note=note, seed=f"20261225_{key}",
                     reason_code=_SEED_REASON.get(key, ""), model="seed")
        n += len(load_events(file)) - before
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--file", default=str(DEFAULT_FILE))
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("append")
    a.add_argument("--task-id", required=True)
    a.add_argument("--track", choices=TRACKS)
    a.add_argument("--stage", required=True, choices=STAGES)
    a.add_argument("--result", choices=RESULTS)
    a.add_argument("--status", choices=STATUSES)
    a.add_argument("--domain", choices=DOMAINS)
    a.add_argument("--artifact", default="")
    a.add_argument("--note", default="")
    a.add_argument("--reason-code", default="")
    a.add_argument("--elapsed-s", type=float, default=0)
    a.add_argument("--est-cost-usd", type=float, default=0)
    a.add_argument("--model", default="")
    sub.add_parser("seed")
    s = sub.add_parser("summary")
    s.add_argument("--days", type=float, default=7)
    args = ap.parse_args(argv)
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if args.cmd == "seed":
        print(f"seed {seed_events(args.file)}건 추가")
    elif args.cmd == "append":
        ev = append_event(args.file, task_id=args.task_id, track=args.track, stage=args.stage,
                          result=args.result, reason_code=args.reason_code,
                          elapsed_s=args.elapsed_s, est_cost_usd=args.est_cost_usd, model=args.model,
                          status=args.status, domain=args.domain, artifact=args.artifact,
                          note=args.note)
        print(json.dumps(ev, ensure_ascii=False))
    else:
        print(summarize(load_events(args.file, days=args.days)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
