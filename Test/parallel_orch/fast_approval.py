"""1초 직통 등록·버튼 전송: 클로 호출 없이 순수 Python 으로 큐 등록 + TG_TOPIC_PUBLISH 버튼 1회.

기존 `approved_publish.enqueue`(QA 검증 포함)·`tg_publish_approval.send_buttons` 재사용.
dry_run=True(기본)면 운영 큐·텔레그램을 건드리지 않는다(검증은 임시 폴더에서).
"""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "scripts", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def _deps():
    import approved_publish as ap  # noqa: E402
    import tg_publish_approval as tpa  # noqa: E402
    return ap, tpa


def register_and_send(kind: str, item_id: str, meta: dict | None = None, dry_run: bool = True, *,
                      queue_dir: Path | None = None, enqueue=None, send=None) -> dict:
    """meta 는 enqueue 인자(video/meta/draft/manuscript_dir 등). 반환: ok·id·qa_pass·elapsed_ms(+problems·reason)."""
    t0 = time.perf_counter()
    ap, tpa = _deps()
    enqueue = enqueue or ap.enqueue
    send = send or tpa.send_buttons
    qd = Path(queue_dir) if queue_dir else ap.QUEUE
    out = {"ok": False, "id": None, "qa_pass": False, "dry_run": dry_run, "item_id": item_id, "problems": []}

    def done():
        out["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        return out

    with tempfile.TemporaryDirectory() as tmp:           # 검증은 항상 임시 큐에서(운영 큐 불변)
        entry, problems = enqueue(kind, queue_dir=Path(tmp), **(meta or {}))
    if not entry:
        out["problems"] = problems
        out["reason"] = "qa_failed"
        return done()
    out["id"] = entry["id"]
    out["qa_pass"] = bool((entry.get("qa") or {}).get("qa_pass", True))
    if not out["qa_pass"]:
        out["reason"] = "qa_failed"
        return done()
    if (qd / f"{entry['id']}.json").exists():
        out["reason"] = "duplicate"
        return done()
    if dry_run:
        out["ok"] = True
        out["reason"] = "dry_run"
        return done()
    ap.write_json(qd / f"{entry['id']}.json", entry)
    out["ok"] = bool(send(entry))
    out["reason"] = "sent" if out["ok"] else "send_failed"
    return done()
