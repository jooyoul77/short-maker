"""주간 성과표 + 하위 포맷 폐기 판정(감사 §3-4·§4) — 드라이런, 외부 호출 없음.

입력(--src JSON): {"videos":[{id,channel,format,published,views,retention_pct,clicks}],
                  "search":[{title|page, impressions, clicks, days}]}
src 없으면 data/raw/*_youtube.json 최신본(조회만; 유지율·클릭은 '-').
판정: 같은 (채널,포맷) 최근 3편 평균 조회 < 채널 평균의 50% → DISCARD_FORMAT
      서치콘솔 노출 ≥100 · 클릭 0 → RETITLE (7일 후 재판정)
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RATIO, MIN_N, IMP_MIN = 0.5, 3, 100


def load_default(root: Path = ROOT) -> dict:
    files = sorted((root / "data" / "raw").glob("*_youtube.json"))
    if not files:
        raise FileNotFoundError("성과 스냅샷 없음: --src 지정 또는 data/raw/*_youtube.json 필요")
    d = json.loads(files[-1].read_text(encoding="utf-8"))
    vids = [{"id": v.get("video_id"), "channel": ch.get("key") or ch.get("name"), "format": v.get("kind") or "video",
             "published": v.get("published", ""), "views": v.get("views"), "retention_pct": None, "clicks": None}
            for ch in d.get("channels", []) for v in ch.get("videos", [])]
    return {"videos": vids, "search": [], "source": files[-1].name}


def _avg(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def table(videos: list[dict]) -> list[dict]:
    return sorted(({"id": v.get("id"), "channel": v.get("channel"), "format": v.get("format") or "-", "views": v.get("views"),
                    "retention_pct": v.get("retention_pct"), "clicks": v.get("clicks")} for v in videos),
                  key=lambda r: (str(r["channel"]), -(r["views"] or 0)))


def format_flags(videos: list[dict]) -> list[dict]:
    flags = []
    by_ch: dict[str, list[dict]] = {}
    for v in videos:
        if isinstance(v.get("views"), (int, float)):
            by_ch.setdefault(str(v.get("channel")), []).append(v)
    for ch, vs in by_ch.items():
        ch_avg = _avg([v["views"] for v in vs])
        groups: dict[str, list[dict]] = {}
        for v in vs:
            groups.setdefault(str(v.get("format") or "-"), []).append(v)
        for fmt, g in groups.items():
            last3 = sorted(g, key=lambda v: str(v.get("published", "")))[-MIN_N:]
            if len(last3) < MIN_N:
                continue
            a = _avg([v["views"] for v in last3])
            if ch_avg and a < ch_avg * RATIO:
                flags.append({"flag": "DISCARD_FORMAT", "channel": ch, "format": fmt, "avg3": round(a, 1),
                              "channel_avg": round(ch_avg, 1), "ratio": round(a / ch_avg, 2), "videos": [v.get("id") for v in last3]})
    return flags


def title_flags(search: list[dict]) -> list[dict]:
    return [{"flag": "RETITLE", "target": s.get("title") or s.get("page"), "impressions": s.get("impressions"),
             "clicks": 0, "recheck": "7일 후 재판정", "hint": "제목에 숫자·조건(예: 3만 원대·자취방) 넣어 교체"}
            for s in search if (s.get("impressions") or 0) >= IMP_MIN and not s.get("clicks")]


def audit(data: dict) -> dict:
    vids = data.get("videos", [])
    return {"generated_at": datetime.now().isoformat(timespec="seconds"), "source": data.get("source", "src"),
            "table": table(vids), "flags": format_flags(vids) + title_flags(data.get("search", []))}


def render_md(res: dict) -> str:
    f = lambda x: "-" if x is None else x  # noqa: E731
    out = [f"# 주간 성과표 ({res['generated_at']}, {res['source']})", "", "| 채널 | 포맷 | 영상 | 조회 | 유지율% | 클릭 |", "|---|---|---|---|---|---|"]
    out += [f"| {f(r['channel'])} | {r['format']} | {f(r['id'])} | {f(r['views'])} | {f(r['retention_pct'])} | {f(r['clicks'])} |" for r in res["table"]]
    out += ["", f"## 판정 플래그 {len(res['flags'])}건", ""]
    for x in res["flags"]:
        out.append(f"- **{x['flag']}** " + (f"{x['channel']}/{x['format']} 최근3편 평균 {x['avg3']} < 채널평균 {x['channel_avg']}의 50% ({x['ratio']})" if x["flag"] == "DISCARD_FORMAT"
                                           else f"{x['target']} 노출 {x['impressions']}·클릭 0 → {x['hint']} ({x['recheck']})"))
    return "\n".join(out + ([] if res["flags"] else ["- 없음"]) + [""])


def save(res: dict, out_dir: Path, stamp: str | None = None) -> dict:
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    j, m = out_dir / f"weekly_audit_{stamp}.json", out_dir / f"weekly_audit_{stamp}.md"
    j.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    m.write_text(render_md(res), encoding="utf-8")
    return {"json": str(j), "md": str(m)}
