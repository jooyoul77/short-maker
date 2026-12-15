"""trendspyg(MIT) 기반 한국 구글 트렌드 아카이브 + '빈집 점수'(수요-공급) 레이더 CLI (#356).

종료 코드: 0 성공 · 2 인자·DB 오류 · 3 레이트리밋·네트워크 · 4 trendspyg 미설치.
trendspyg 는 네트워크 함수 안에서만 import 한다(테스트·selftest 는 미설치여도 통과).
viral_radar.db 는 읽기 전용으로만 연다.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COOLDOWN_HOURS = 6
MAX_EXPLORE_KEYWORDS = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS trends(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  keyword TEXT NOT NULL, geo TEXT NOT NULL DEFAULT 'KR', source TEXT NOT NULL,
  rank INTEGER, volume_min INTEGER, interest INTEGER, is_partial INTEGER,
  news_json TEXT, fetched_at TEXT NOT NULL, raw_json TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS ux_trends ON trends(keyword, geo, source, fetched_at);
CREATE TABLE IF NOT EXISTS keyword_stats(
  keyword TEXT, geo TEXT, demand REAL, supply REAL, gap REAL,
  competition INTEGER, competition_source TEXT, volume_min INTEGER, rank INTEGER,
  computed_at TEXT, PRIMARY KEY(keyword, geo));
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, geo TEXT, count INTEGER, note TEXT, ran_at TEXT);
"""


class TrendsError(Exception):
    def __init__(self, msg: str, rc: int = 2):
        super().__init__(msg)
        self.rc = rc


def _now() -> datetime:
    return datetime.now()


def _ts(dt: datetime | None = None) -> str:
    return (dt or _now()).strftime("%Y-%m-%d %H:%M:%S")


# ── DB ──────────────────────────────────────────────
def db_path() -> Path:
    env = os.environ.get("TRENDS_DB")
    return Path(env) if env else ROOT / "data" / "trends_archive.db"


def connect() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p), timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    init_db(con)
    return con


def init_db(con) -> None:
    con.executescript(SCHEMA)
    con.commit()


def _state_path() -> Path:
    env = os.environ.get("TRENDS_EXPLORE_STATE")
    return Path(env) if env else ROOT / "studio" / "state" / "trends_explore.json"


def _load_state() -> dict:
    try:
        return json.loads(_state_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_state(st: dict) -> None:
    p = _state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def _is_rate_limit(exc: BaseException) -> bool:
    return any(c.__name__ == "RateLimitError" for c in type(exc).__mro__)


# ── 수집 ────────────────────────────────────────────
def _import_trendspyg():
    try:
        import trendspyg  # noqa: F401
        return trendspyg
    except ImportError as e:
        raise TrendsError("trendspyg 미설치 — `pip install trendspyg`", 4) from e


def fetch_rss(geo: str = "KR", fn=None) -> dict:
    if fn is None:
        fn = _import_trendspyg().download_google_trends_rss
    try:
        data = fn(geo=geo, normalize=True)
    except TrendsError:
        raise
    except Exception as e:
        raise TrendsError(f"RSS 수집 실패: {type(e).__name__}", 3) from e
    fetched_at = str(data.get("fetched_at") or _ts())
    con = connect()
    ins = skip = 0
    try:
        for i, t in enumerate(data.get("trends") or [], 1):
            kw = (t.get("keyword") or "").strip()
            if not kw:
                continue
            cur = con.execute(
                "INSERT OR IGNORE INTO trends(keyword,geo,source,rank,volume_min,news_json,fetched_at,raw_json)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (kw, geo, "rss", t.get("rank") or i, t.get("volume_min"),
                 json.dumps(t.get("news") or [], ensure_ascii=False), fetched_at,
                 json.dumps({k: v for k, v in t.items() if k != "news"}, ensure_ascii=False, default=str)),
            )
            if cur.rowcount:
                ins += 1
            else:
                skip += 1
        con.execute("INSERT INTO runs(kind,geo,count,note,ran_at) VALUES('fetch',?,?,?,?)",
                    (geo, ins, f"skipped={skip}", _ts()))
        con.commit()
    finally:
        con.close()
    return {"inserted": ins, "skipped": skip, "count": ins + skip, "fetched_at": fetched_at}


def fetch_explore(keywords, geo: str = "KR", gprop: str | None = None, fn=None) -> dict:
    kws = [k.strip() for k in keywords if k and k.strip()]
    if not kws:
        raise TrendsError("키워드가 없다", 2)
    if len(kws) > MAX_EXPLORE_KEYWORDS:
        raise TrendsError(f"Explore 는 1회 최대 {MAX_EXPLORE_KEYWORDS}키워드", 2)
    st = _load_state()
    last_fail = st.get("last_failure")
    if last_fail:
        try:
            until = datetime.fromisoformat(last_fail) + timedelta(hours=COOLDOWN_HOURS)
            if _now() < until:
                return {"blocked": "cooldown", "until": _ts(until), "calls": 0}
        except ValueError:
            pass
    if fn is None:
        fn = _import_trendspyg().download_google_trends_interest_over_time
    rows, calls = [], 0
    con = connect()
    try:
        for kw in kws:  # 순차 1개씩
            kwargs = dict(keyword=kw, geo=geo, cache="disk", cookies="disk")
            if gprop:
                kwargs["gprop"] = gprop
            calls += 1
            try:
                try:
                    res = fn(**kwargs)
                except TypeError:
                    kwargs.pop("cache"); kwargs.pop("cookies")
                    res = fn(**kwargs)
            except Exception as e:
                st["last_failure"] = _now().isoformat(timespec="seconds")
                _save_state(st)
                if _is_rate_limit(e):
                    return {"blocked": "rate_limit", "calls": calls, "until": _ts(_now() + timedelta(hours=COOLDOWN_HOURS))}
                raise TrendsError(f"Explore 실패: {type(e).__name__}", 3) from e
            pts = _points(res)
            src = "explore" + (f":{gprop}" if gprop else "")
            fetched_at = _ts()
            last = pts[-1] if pts else None
            con.execute(
                "INSERT OR IGNORE INTO trends(keyword,geo,source,interest,is_partial,fetched_at,raw_json) VALUES(?,?,?,?,?,?,?)",
                (kw, geo, src, last[0] if last else None, last[1] if last else None, fetched_at,
                 json.dumps({"points": len(pts)}, ensure_ascii=False)))
            rows.append({"keyword": kw, "interest": last[0] if last else None})
        st["last_success"] = _now().isoformat(timespec="seconds")
        _save_state(st)
        con.execute("INSERT INTO runs(kind,geo,count,note,ran_at) VALUES('explore',?,?,?,?)",
                    (geo, len(rows), gprop or "", _ts()))
        con.commit()
    finally:
        con.close()
    return {"rows": rows, "calls": calls}


def _points(res) -> list[tuple]:
    """interest 시계열에서 (값, is_partial) 목록. 형식을 모르면 빈 목록."""
    try:
        seq = res if isinstance(res, list) else (res.get("data") or res.get("points") or [])
        out = []
        for p in seq:
            if isinstance(p, dict):
                v = p.get("value", p.get("interest"))
                if isinstance(v, list):
                    v = v[0] if v else None
                out.append((int(v) if v is not None else None, 1 if p.get("isPartial") or p.get("is_partial") else 0))
        return out
    except Exception:
        return []


# ── 점수 ────────────────────────────────────────────
def _clamp(x: float) -> float:
    return max(0.0, min(100.0, x))


def demand_score(volume_min=None, rank=None) -> float:
    if volume_min:
        return round(_clamp(25 * (math.log10(max(float(volume_min), 1000.0)) - 3)), 1)
    if rank:
        return float(_clamp(100 - 6 * (int(rank) - 1)))
    return 0.0


def supply_score(competition) -> float:
    if not competition or competition < 0:
        return 0.0
    return round(_clamp(20 * math.log10(1 + competition)), 1)


def _radar_ro():
    """viral_radar.db 읽기 전용 연결(없으면 None). 쓰기·생성 없음."""
    try:
        from studio import radar_db
        p = radar_db.db_path()
    except Exception:
        env = os.environ.get("RADAR_DB")
        p = Path(env) if env else ROOT / "data" / "viral_radar.db"
    if not Path(p).exists():
        return None
    con = sqlite3.connect(f"file:{Path(p).as_posix()}?mode=ro", uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    return con


def competition_for(keyword: str, db=None, days: int = 30):
    con = db if db is not None else _radar_ro()
    if con is None:
        return None, "none"
    since = _ts(_now() - timedelta(days=days))
    try:
        r = con.execute("SELECT MAX(result_count) m FROM searches WHERE keyword=? AND searched_at>=?",
                        (keyword, since)).fetchone()
        if r and r[0] is not None:
            return int(r[0]), "search"
        needle = '%"keyword": "' + keyword.replace("%", "").replace("_", "") + '"%'
        n = con.execute("SELECT COUNT(*) FROM videos WHERE raw_json LIKE ? AND collected_at>=?",
                        (needle, since)).fetchone()[0]
        if n:
            return int(n), "videos"
    except sqlite3.Error:
        pass
    finally:
        if db is None:
            con.close()
    return None, "none"


def score(limit: int = 20, days: int = 30, geo: str = "KR", ensure: bool = False, persist: bool = True) -> list[dict]:
    con = connect()
    try:
        since = _ts(_now() - timedelta(days=days))
        # 키워드별 최신 RSS 스냅샷 행
        rows = con.execute(
            "SELECT t.keyword,t.rank,t.volume_min FROM trends t JOIN "
            "(SELECT keyword,MAX(fetched_at) f FROM trends WHERE geo=? AND source='rss' AND fetched_at>=? GROUP BY keyword) m "
            "ON t.keyword=m.keyword AND t.fetched_at=m.f WHERE t.geo=? AND t.source='rss'",
            (geo, since.replace(" ", "T"), geo)).fetchall()
        if not rows:  # fetched_at 이 ISO(T) 가 아닌 경우 대비
            rows = con.execute(
                "SELECT t.keyword,t.rank,t.volume_min FROM trends t JOIN "
                "(SELECT keyword,MAX(fetched_at) f FROM trends WHERE geo=? AND source='rss' GROUP BY keyword) m "
                "ON t.keyword=m.keyword AND t.fetched_at=m.f WHERE t.geo=? AND t.source='rss'", (geo, geo)).fetchall()
        rc = _radar_ro()
        out = []
        try:
            for r in rows:
                comp, src = competition_for(r["keyword"], db=rc, days=days) if rc else (None, "none")
                out.append(_row(r["keyword"], r["volume_min"], r["rank"], comp, src))
        finally:
            if rc:
                rc.close()
        out.sort(key=lambda x: (-x["gap"], -x["demand"], x["keyword"]))
        if ensure:
            _ensure_competition(out, days)
            out.sort(key=lambda x: (-x["gap"], -x["demand"], x["keyword"]))
        if persist:
            now = _ts()
            for x in out:
                con.execute("INSERT OR REPLACE INTO keyword_stats VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (x["keyword"], geo, x["demand"], x["supply"], x["gap"], x["competition"],
                             x["competition_source"], x["volume_min"], x["rank"], now))
            con.commit()
        return out[:limit] if limit else out
    finally:
        con.close()


def _row(kw, vol, rank, comp, src) -> dict:
    d = demand_score(vol, rank)
    s = supply_score(comp)
    return {"keyword": kw, "demand": d, "supply": s, "gap": round(max(0.0, d - s), 1),
            "competition": comp, "competition_source": src, "volume_min": vol, "rank": rank}


def _ensure_competition(rows: list[dict], days: int) -> None:
    """경쟁 미확인 상위 3개만 radar.search_viral 로 채운다(유튜브 쿼터 사용, 선택)."""
    todo = [r for r in rows if r["competition_source"] == "none"][:3]
    if not todo:
        return
    from studio import radar
    for r in todo:
        try:
            radar.search_viral(r["keyword"])
        except Exception as e:
            print(f"[ensure] {r['keyword']} 실패: {type(e).__name__}", file=sys.stderr)
            continue
        comp, src = competition_for(r["keyword"], days=days)
        r.update(_row(r["keyword"], r["volume_min"], r["rank"], comp, src))


def render_table(rows) -> str:
    head = f"{'키워드':<16}{'수요':>6}{'공급':>6}{'빈집':>6}{'경쟁수':>8} {'출처':<7}{'volume':>8}{'rank':>5}"
    lines = [head, "-" * len(head)]
    for r in rows:
        c = "-" if r["competition"] is None else str(r["competition"])
        v = "-" if r["volume_min"] is None else str(r["volume_min"])
        k = r["keyword"] if len(r["keyword"]) <= 12 else r["keyword"][:11] + "…"
        lines.append(f"{k:<16}{r['demand']:>6.1f}{r['supply']:>6.1f}{r['gap']:>6.1f}{c:>8} {r['competition_source']:<7}{v:>8}{str(r['rank'] or '-'):>5}")
    return "\n".join(lines)


def render_top(rows) -> str:
    out = []
    for i, r in enumerate(rows, 1):
        comp = "경쟁 미확인" if r["competition"] is None else f"경쟁 {r['competition']}개({r['competition_source']})"
        out.append(f"{i}. {r['keyword']}\n   수요 {r['demand']} / 공급 {r['supply']} / 빈집 {r['gap']}\n   근거: volume_min={r['volume_min']} rank={r['rank']} · {comp}")
    return "\n".join(out)


def history(keyword: str, days: int = 30) -> list[dict]:
    con = connect()
    try:
        since = _ts(_now() - timedelta(days=days)).replace(" ", "T")
        return [dict(r) for r in con.execute(
            "SELECT fetched_at,source,rank,volume_min,interest FROM trends WHERE keyword=? AND fetched_at>=? ORDER BY fetched_at",
            (keyword, since)).fetchall()]
    finally:
        con.close()


# ── selftest ────────────────────────────────────────
def selftest() -> int:
    import tempfile
    ok = True

    def chk(cond, msg):
        nonlocal ok
        if not cond:
            ok = False
            print("FAIL", msg)

    chk(demand_score(10000) == 25.0 and demand_score(10_000_000) == 100.0, "demand")
    chk(demand_score(None, 1) == 100 and demand_score(None, 20) == 0, "demand rank")
    chk(abs(supply_score(99) - 40) < 1 and supply_score(0) == 0, "supply")
    with tempfile.TemporaryDirectory() as td:
        old = {k: os.environ.get(k) for k in ("TRENDS_DB", "RADAR_DB", "TRENDS_EXPLORE_STATE")}
        os.environ["TRENDS_DB"] = str(Path(td) / "t.db")
        os.environ["RADAR_DB"] = str(Path(td) / "none.db")
        os.environ["TRENDS_EXPLORE_STATE"] = str(Path(td) / "s.json")
        try:
            fake = lambda **k: {"fetched_at": "2026-01-01T00:00:00+00:00", "trends": [{"keyword": "가", "volume_min": 20000, "news": []}]}
            a = fetch_rss(fn=fake)
            b = fetch_rss(fn=fake)
            chk(a["inserted"] == 1 and b["inserted"] == 0, "dedupe")
            chk(len(score(persist=False)) == 1, "score")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    print("selftest", "OK" if ok else "FAIL")
    return 0 if ok else 1


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="trend_keywords")
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("fetch"); p.add_argument("--geo", default="KR"); p.add_argument("--hours", type=int, default=24)
    p = sub.add_parser("explore"); p.add_argument("--keywords", required=True); p.add_argument("--geo", default="KR"); p.add_argument("--gprop")
    for n in ("score", "top"):
        p = sub.add_parser(n); p.add_argument("--limit", type=int, default=20 if n == "score" else 10)
        p.add_argument("--days", type=int, default=30); p.add_argument("--geo", default="KR")
        if n == "score":
            p.add_argument("--json", action="store_true"); p.add_argument("--ensure-competition", action="store_true")
    p = sub.add_parser("history"); p.add_argument("--keyword", required=True); p.add_argument("--days", type=int, default=30)
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        if a.selftest:
            return selftest()
        if a.cmd == "fetch":
            print(json.dumps(fetch_rss(a.geo), ensure_ascii=False))
        elif a.cmd == "explore":
            r = fetch_explore(a.keywords.split(","), a.geo, a.gprop)
            print(json.dumps(r, ensure_ascii=False))
            return 3 if r.get("blocked") else 0
        elif a.cmd == "score":
            rows = score(a.limit, a.days, a.geo, ensure=a.ensure_competition)
            print(json.dumps(rows, ensure_ascii=False, indent=1) if a.json else render_table(rows))
        elif a.cmd == "top":
            print(render_top(score(a.limit, a.days, a.geo)))
        elif a.cmd == "history":
            for r in history(a.keyword, a.days):
                print(json.dumps(r, ensure_ascii=False))
        else:
            ap.print_help()
            return 2
    except TrendsError as e:
        print(f"오류: {e}", file=sys.stderr)
        return e.rc
    except sqlite3.Error as e:
        print(f"DB 오류: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
