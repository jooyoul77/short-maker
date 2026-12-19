"""econ_cartoon 어댑터(테스트계): 주문서 검사(lint)만 한다. 렌더·발행은 프로덕션 econ_cartoon/render.py 몫."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from sm.engines import econ_format

ROOT = Path(__file__).resolve().parents[2]
EPISODES = ROOT / "econ_cartoon" / "episodes"


def _render_mod():
    spec = importlib.util.spec_from_file_location("econ_render", ROOT / "econ_cartoon" / "render.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def dry_run(ep_id: str | None = None, fmt: str | None = None) -> dict[str, list[str]]:
    """에피소드별 lint 오류 목록({id: [오류]}). fmt=focus25|standard 로 포맷 게이트 선택(econ_format). 빈 목록이면 통과. 네트워크·GPU·발행 없음."""
    r = _render_mod()
    out: dict[str, list[str]] = {}
    for p in sorted(EPISODES.glob("*.json")):
        if ep_id and ep_id not in p.stem:
            continue
        ep = json.loads(p.read_text(encoding="utf-8"))
        out[p.stem] = r.lint(ep) + econ_format.check(ep, fmt)
    return out
