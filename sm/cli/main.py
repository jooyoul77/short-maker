"""테스트계 CLI: qa | sample | state | handoff-next."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from sm.core import qa as qa_mod
from sm.core.handoff import next_model
from sm.core.state import PassState

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output" / "sm"


def _sha() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def cmd_qa(_a) -> int:
    res = qa_mod.run_all(ROOT)
    for k, v in res.items():
        print(f"[{k}] {'OK' if not v else 'FAIL'}")
        for e in v:
            print("  -", e)
    ok = not res["spec"] and not res["syntax"] and not res["size"]
    PassState(OUT / "state.json", _sha()).mark("qa", ok, json.dumps({k: len(v) for k, v in res.items()}))
    return 0 if ok else 1


def cmd_mark(a) -> int:
    PassState(OUT / "state.json", _sha()).mark(a.stage, a.result == "pass", a.note or "")
    return 0


def cmd_sample(_a) -> int:
    from sm.collectors.local import load_order
    from sm.engines import gate, remotion_engine
    order = load_order(ROOT / "sm" / "samples" / "order.json")
    mp4 = remotion_engine.render(order, OUT / "sample.mp4")
    errs = gate.check(mp4)
    print("품질 게이트:", "PASS" if not errs else errs, mp4)
    PassState(OUT / "state.json", _sha()).mark("render", not errs, "; ".join(errs))
    return 0 if not errs else 1


def cmd_state(_a) -> int:
    s = PassState(OUT / "state.json", _sha())
    print(json.dumps(s.data, ensure_ascii=False, indent=2))
    return 0 if s.all_pass() else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="sm")
    ap.add_argument("cmd", choices=["qa", "sample", "state", "mark"])
    ap.add_argument("stage", nargs="?", choices=["test", "qa", "render"])
    ap.add_argument("result", nargs="?", choices=["pass", "fail"])
    ap.add_argument("--note")
    a = ap.parse_args(argv)
    return {"qa": cmd_qa, "sample": cmd_sample, "state": cmd_state, "mark": cmd_mark}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
