"""중복 방지 확장(#8053618984): 발행 장부 + runs.jsonl + 최근 N일 미발행 초안(drafts/·facts/·output) 의 키워드·제목.

dry-run·review_failed 도 `drafts/<날짜>_<슬롯>/draft.json·draft_failed.json·facts.json` 과
`facts/<날짜>_<슬롯>_keywords.json` 에 흔적이 남으므로, 장부에 없어도 사흘 연속 같은 주제가 뽑히지 않게 한다.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

from . import config, ledger, slots

DEFAULT_DAYS = 14
_DIR_RE = re.compile(r"^(\d{8})_(.+)$")


def _jload(p: Path):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def _title_of(doc) -> str:
    if not isinstance(doc, dict):
        return ""
    d = doc.get("draft") if isinstance(doc.get("draft"), dict) else doc
    return str((d or {}).get("title") or "")


def draft_rows(day, days: int = DEFAULT_DAYS, *, drafts_dir: Path | None = None, facts_dir: Path | None = None,
               out_dir: Path | None = None) -> list[dict]:
    """최근 `days`일 안(당일 포함)에 만들어진 미발행 초안·선정 키워드 → [{date, slot, keyword, title, src}]."""
    d = slots.to_date(day)
    lo = d - timedelta(days=max(0, days - 1))
    rows: list[dict] = []

    def in_range(s8: str) -> date | None:
        try:
            x = date(int(s8[:4]), int(s8[4:6]), int(s8[6:8]))
        except ValueError:
            return None
        return x if lo <= x <= d else None

    root = Path(drafts_dir) if drafts_dir else config.DRAFTS
    if root.exists():
        for p in root.iterdir():
            m = _DIR_RE.match(p.name)
            x = in_range(m.group(1)) if m and p.is_dir() else None
            if not x:
                continue
            kw, title = "", ""
            for name in ("draft.json", "draft_failed.json"):
                title = title or _title_of(_jload(p / name))
            f = _jload(p / "facts.json")
            if isinstance(f, dict):
                kw = str(f.get("keyword") or "")
            md = p / "manuscript.md"
            if md.exists() and not kw:
                try:
                    from . import run as _run   # 순환 import 회피(지연)
                    fm = _run._front_matter(md)
                    kw, title = fm.get("keyword", ""), title or fm.get("title", "")
                except Exception:
                    pass
            rows.append({"date": x.isoformat(), "slot": m.group(2), "keyword": kw, "title": title, "src": "draft"})
    fdir = Path(facts_dir) if facts_dir else config.FACTS
    if fdir.exists():
        for p in fdir.glob("*_keywords.json"):
            m = re.match(r"^(\d{4}-\d{2}-\d{2})_(.+)_keywords\.json$", p.name)
            if not m:
                continue
            try:
                x = date.fromisoformat(m.group(1))
            except ValueError:
                continue
            j = _jload(p) or {}
            if lo <= x <= d and j.get("keyword"):
                rows.append({"date": x.isoformat(), "slot": m.group(2), "keyword": str(j["keyword"]), "title": "", "src": "keywords"})
    return rows


def run_rows(day, days: int = DEFAULT_DAYS, runs: list[dict] | None = None) -> list[dict]:
    d = slots.to_date(day)
    lo = d - timedelta(days=max(0, days - 1))
    out = []
    for r in (ledger.read(ledger.RUNS) if runs is None else runs):
        try:
            x = date.fromisoformat(str(r.get("date"))[:10])
        except ValueError:
            continue
        if lo <= x <= d and (r.get("keyword") or r.get("title")):
            out.append({"date": x.isoformat(), "slot": r.get("slot", ""), "keyword": r.get("keyword", ""),
                        "title": r.get("title", ""), "src": "runs"})
    return out


def recent_all(day, rows_ledger: list[dict] | None = None, days: int = DEFAULT_DAYS, **kw) -> list[dict]:
    """장부(발행·실패) + runs + 미발행 초안을 한 목록으로. 같은 날 같은 슬롯의 오늘 자신은 호출자가 거른다."""
    d = slots.to_date(day)
    lo = d - timedelta(days=max(0, days - 1))
    out = []
    for r in rows_ledger if rows_ledger is not None else ledger.read():
        try:
            x = date.fromisoformat(str(r.get("date"))[:10])
        except ValueError:
            continue
        if lo <= x <= d:
            out.append({"date": x.isoformat(), "slot": r.get("slot", ""), "keyword": r.get("keyword", ""),
                        "title": r.get("title", ""), "src": "ledger"})
    out += run_rows(day, days, kw.pop("runs", None))
    out += draft_rows(day, days, **kw)
    return out


def overlaps(a: set[str], b: set[str]) -> str:
    """두 토큰 집합이 겹치면 겹친 토큰을 돌려준다. 부분문자열(김장 ⊂ 김장양념추천)도 겹침. IT 일반어는 무시."""
    a = {x.lower() for x in a} - slots.IT_GENERIC
    b = {x.lower() for x in b} - slots.IT_GENERIC
    for x in sorted(a):
        for y in b:
            if x == y or (len(x) >= 2 and len(y) >= 2 and (x in y or y in x)):
                return x
    return ""


def used_tokens(rows: list[dict], topic_tokens) -> set[str]:
    """키워드·제목에서 주제 토큰을 뽑는다(topic_tokens: keywords.topic_tokens)."""
    out: set[str] = set()
    for r in rows:
        out |= topic_tokens(r.get("keyword", ""))
        out |= topic_tokens(r.get("title", ""))
    return out


def is_duplicate(keyword: str, rows: list[dict], topic_tokens) -> dict:
    """키워드가 최근 14일 어떤 행과 토큰이 겹치면 -> {dup, hit, src, date}."""
    kt = topic_tokens(keyword)
    for r in rows:
        hit = overlaps(kt, topic_tokens(r.get("keyword", "")) | topic_tokens(r.get("title", "")))
        if hit:
            return {"dup": True, "hit": hit, "src": r.get("src", ""), "date": r.get("date", ""), "slot": r.get("slot", "")}
    return {"dup": False}


# ── 제목·소스키 중복 감지 + 보고 전 파일 존재 가드 (2026-12-27 블로그 대수술) ──
def title_key(title: str) -> str:
    """제목 비교 키: 공백·구두점·대소문자 무시(네이버 224531936749 vs 224531945507 같은 재발행 감지용)."""
    return re.sub(r"[\W_]+", "", str(title or "").lower())


def source_key(url_or_id: str) -> str:
    """URL/ID 비교 키. 네이버 logNo·블로거 postId(9자리 이상 숫자)를 우선, 없으면 쿼리 제거한 URL."""
    s = str(url_or_id or "").strip()
    m = re.search(r"(?:logNo=|/)(\d{9,})(?:\D|$)", s) or re.fullmatch(r"(\d{9,})", s)
    if m:
        return m.group(1)
    return re.sub(r"[?#].*$", "", s).rstrip("/").lower()


def _src(r: dict) -> str:
    return source_key(r.get("source") or r.get("source_key") or "")


def find_duplicates(rows: list[dict]) -> list[dict]:
    """rows=[{title,url,source?}] 중 제목키 또는 원문 소스키가 같고 url 이 서로 다른 묶음 -> [{by, key, items}]."""
    groups: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        if title_key(r.get("title", "")):
            groups.setdefault(("title", title_key(r["title"])), []).append(r)
        if _src(r):
            groups.setdefault(("source", _src(r)), []).append(r)
    return [{"by": by, "key": key, "items": items} for (by, key), items in groups.items()
            if len({source_key(i.get("url", "")) for i in items}) > 1]


def would_duplicate(title: str, rows: list[dict], *, source: str = "", exclude_url: str = "") -> dict:
    """새 글 발행·수정 전 확인. exclude_url(수정 대상 자기 자신)은 제외."""
    ex = source_key(exclude_url) if exclude_url else ""
    tk, sk = title_key(title), source_key(source)
    for r in rows:
        if ex and source_key(r.get("url", "")) == ex:
            continue
        if tk and title_key(r.get("title", "")) == tk:
            return {"dup": True, "by": "title", "url": r.get("url", "")}
        if sk and sk == _src(r):
            return {"dup": True, "by": "source", "url": r.get("url", "")}
    return {"dup": False}


def missing_files(paths) -> list[str]:
    """보고에 적을 파일 중 실제로 없는 것. 비면 보고해도 된다."""
    import os
    return [str(p) for p in paths if not os.path.exists(str(p))]


def assert_files_exist(paths) -> None:
    miss = missing_files(paths)
    if miss:
        raise FileNotFoundError("보고 전 파일 확인 실패: " + ", ".join(miss))
