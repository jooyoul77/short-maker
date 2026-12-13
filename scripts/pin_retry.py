# -*- coding: utf-8 -*-
"""#290 D: 공개됐지만 고정댓글이 안 붙은 업로드(published_pin_failed/unverified) 점검·복구.

  python scripts/pin_retry.py --list [--days 14]              리포트 스캔만(브라우저 없음)
  python scripts/pin_retry.py --run [--episode NAME] [--limit 4] [--dry]

--run: 대상마다 youtube_uploader --pin-check(읽기) → 고정 안 돼 있으면 --pin-only(같은 댓글이 있으면 고정만) 1회.
결과는 리포트에 pin_fix 로 덧붙이고(기존 status 보존) output/worker/pin_retry_log.jsonl 에 남긴다.
연속 2건 실패하면 멈춘다. 재업로드(--force)·댓글 문구 수정 기능은 없다.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from youtube_uploader import REPORT_DIR  # noqa: E402  (playwright 는 함수 안에서만 import 된다)

LOG = ROOT / "output" / "worker" / "pin_retry_log.jsonl"
BAD = ("published_pin_failed", "published_pin_unverified")
GOOD = ("pinned_ok", "already_pinned")


def scan(days: float = 14, rdir=None, now=None) -> list:
    rdir = Path(rdir or REPORT_DIR)
    now = now or time.time()
    rows = []
    for p in rdir.glob("*_upload_report.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("status") not in BAD or (now - p.stat().st_mtime) > days * 86400:
            continue
        ep = p.name[: -len("_upload_report.json")]
        res = (d.get("pin_fix") or {}).get("result", "")
        rows.append({"episode": ep, "status": d.get("status"), "url": d.get("url", ""), "channel": d.get("channel", ""),
                     "reason": str((d.get("pin_fail") or {}).get("reason", ""))[:120], "done": res in GOOD,
                     "mtime": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                     "report": str(p), "video": str(rdir / f"{ep}_final.mp4"), "meta": str(rdir / f"{ep}_meta.txt")})
    rows.sort(key=lambda r: r["mtime"])
    return rows


def append_pin_fix(report: Path, result: str, note: str, shot: str = "") -> None:
    """리포트에 pin_fix 만 덧붙인다(status 등 기존 키 보존). 원자적 쓰기."""
    report = Path(report)
    rep = json.loads(report.read_text(encoding="utf-8"))
    rep["pin_fix"] = {"at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "result": result, "note": note, "shot": shot}
    tmp = report.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, report)


def _uploader(*a) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "youtube_uploader.py", *a], cwd=str(ROOT), capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=900)


def _last_json(s: str) -> dict:
    for ln in reversed((s or "").splitlines()):
        ln = ln.strip()
        if ln.startswith("{"):
            try:
                return json.loads(ln)
            except ValueError:
                pass
    return {}


def fix_one(r: dict, dry: bool = False) -> dict:
    if not Path(r["meta"]).is_file():
        return {"result": "failed", "note": "메타 파일 없음 — 추측으로 만들지 않음", "rc": None}
    base = ["--video", r["video"], "--meta", r["meta"]]
    if dry:
        return {"result": "dry", "note": f"youtube_uploader.py {' '.join(base)} --pin-check [→ --pin-only --channel {r['channel']}]", "rc": None}
    c = _uploader(*base, "--pin-check")
    info = _last_json(c.stdout)
    if info.get("status") == "pinned_ok":
        return {"result": "already_pinned", "note": f"고정 확인됨({info.get('check')})", "rc": c.returncode}
    if info.get("status") == "needs_login":
        return {"result": "failed", "note": "needs_login — 주열님 로그인 필요", "rc": c.returncode}
    c2 = _uploader(*base, "--channel", r["channel"], "--pin-only")
    if c2.returncode == 0:
        return {"result": "pinned_ok", "note": f"pin-check={info.get('status') or info.get('error')} → pin-only 성공", "rc": 0}
    tail = ((c2.stdout or "") + (c2.stderr or "")).strip().splitlines()
    return {"result": "failed", "note": f"pin-only rc={c2.returncode} {tail[-1][:150] if tail else ''}", "rc": c2.returncode}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--days", type=float, default=14)
    ap.add_argument("--episode")
    ap.add_argument("--limit", type=int, default=4)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)
    rows = scan(a.days)
    if a.episode:
        rows = [r for r in rows if r["episode"] == a.episode]
    if a.list or not a.run:
        print(len(rows), "건")
        for r in rows:
            print(" | ".join(["DONE" if r["done"] else "TODO", r["mtime"], r["episode"], r["status"], r["channel"], r["url"],
                              "meta" if Path(r["meta"]).is_file() else "meta없음", r["reason"]]))
        return 0
    fails = 0
    for r in [x for x in rows if not x["done"]][: a.limit]:
        out = fix_one(r, a.dry)
        print(r["episode"], out["result"], out["note"])
        if a.dry:
            continue
        if out["result"] in GOOD:
            fails = 0
        else:
            fails += 1
        try:
            append_pin_fix(r["report"], out["result"], out["note"])
        except Exception as e:  # noqa: BLE001
            out["note"] += f" (리포트 기록 실패: {e})"
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "episode": r["episode"], **out},
                                ensure_ascii=False) + "\n")
        if fails >= 2:
            print("연속 2건 실패 — 중단(나머지 미시도)")
            break
    return 0


if __name__ == "__main__":
    sys.exit(main())
