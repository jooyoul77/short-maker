"""주기적 DB 수집 CLI: 등록된 키워드·경쟁 채널을 한 번에 긁어 viral_radar.db 에 쌓고 backup() 까지.

  python -m studio.radar_batch                    # config\\radar_targets.json + studio/state/radar_watch.json 병합 목록 전체
  python -m studio.radar_batch --keywords "로파이,쇼츠 꿀팁" --channels "@채널1"   # watch 목록에 추가·저장 후 실행
  python -m studio.radar_batch --list             # 병합된 목록과 예상 units
  python -m studio.radar_batch --dry-run          # API·yt-dlp·Gemini 호출 0회, 계획만 출력
  python -m studio.radar_batch --only "자취템" --force --no-channels --transcripts 1   # 스모크 1키워드
  python -m studio.radar_batch --selftest         # 네트워크 없는 자체 테스트
옵션: --no-channels --refresh --max-keywords N --max-units N --transcripts N --force
안전장치: 오늘 사용 units 가 9,000 에 가까우면 즉시 중단(studio/state/radar_quota.json),
          마지막 실행이 min_interval_hours(기본 12h) 이내면 건너뜀(studio/state/radar_daily.json).
종료코드: 0=전부 성공/건너뜀, 1=일부 실패 또는 쿼터, 2=설정 오류(목록 없음 등).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

from studio import radar, radar_db
from studio.core.paths import ROOT
from studio.env import load_env

TARGETS = ROOT / "config" / "radar_targets.json"
WATCH = ROOT / "studio" / "state" / "radar_watch.json"
QUOTA = ROOT / "studio" / "state" / "radar_quota.json"
DAILY = ROOT / "studio" / "state" / "radar_daily.json"
LOG = ROOT / "output" / "radar" / "batch.log"

DEFAULTS = {"max_keywords": 8, "published_days": 30, "transcripts_per_keyword": 2,
            "max_units_per_run": 1500, "min_interval_hours": 12}
UNITS = {"search": 100, "videos": 1, "channels": 1, "playlistItems": 1}
KIND = {"search": "search", "videos": "videos", "channels": "channels", "playlistItems": "playlist"}
SAFE_LIMIT = 9000          # 무료 10,000 units 의 안전선
KEYWORD_COST = 105         # search 100 + videos/channels 여유


# ------------------------------------------------------------------ 로그 (pythonw 안전)
def _say(msg: str, fh=None) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    if sys.stdout is not None:          # pythonw.exe 는 stdout 이 None
        try:
            print(line, flush=True)
        except Exception:
            pass
    if fh is not None:
        try:
            fh.write(line + "\n"); fh.flush()
        except Exception:
            pass


def log(msg: str, fh) -> None:
    _say(msg, fh)


def rotate_log(path: Path, max_bytes: int = 2 * 1024 * 1024, keep: int = 3) -> None:
    """2MB 를 넘으면 .1 로 밀고(최대 keep 개 보관) 새로 쓴다."""
    try:
        if not path.exists() or path.stat().st_size <= max_bytes:
            return
        for i in range(keep, 0, -1):
            src = path if i == 1 else path.with_name(f"{path.name}.{i - 1}")
            dst = path.with_name(f"{path.name}.{i}")
            if src.exists():
                if dst.exists():
                    dst.unlink()
                src.rename(dst)
    except OSError:
        pass


# ------------------------------------------------------------------ 목록
def _kw_key(s: str) -> str:
    return " ".join((s or "").lower().split())


def norm_kw(x) -> dict | None:
    if isinstance(x, str):
        x = {"keyword": x}
    if not isinstance(x, dict):
        return None
    kw = " ".join(str(x.get("keyword") or x.get("q") or "").split())
    if not kw:
        return None
    return {"keyword": kw, "region": x.get("region") or None, "lang": x.get("lang") or None}


def clean_channel(s: str) -> str:
    s = (s or "").strip()
    m = re.search(r"(UC[\w-]{20,})", s)
    if m:
        return m.group(1)
    m = re.search(r"youtube\.com/@([^/?#\s]+)", s) or re.fullmatch(r"@?([^/?#\s]+)", s)
    return "@" + m.group(1).lstrip("@") if m else s


def _ch_key(url: str) -> str:
    return url if url.startswith("UC") and len(url) >= 22 else url.lower()


def norm_ch(x) -> dict | None:
    if isinstance(x, str):
        x = {"url": x}
    if not isinstance(x, dict):
        return None
    url = clean_channel(str(x.get("url") or x.get("channel") or ""))
    if not url:
        return None
    return {"url": url, "label": str(x.get("label") or "")}


def load_watch() -> dict:
    try:
        d = json.loads(WATCH.read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            d = {}
    except (OSError, json.JSONDecodeError):
        d = {}
    return {"keywords": list(d.get("keywords") or []), "channels": list(d.get("channels") or [])}


def save_watch(d: dict) -> None:
    WATCH.parent.mkdir(parents=True, exist_ok=True)
    WATCH.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def load_targets(path: Path | None = None) -> tuple[dict | None, str]:
    """config\\radar_targets.json 읽기. 없거나 깨졌으면 (None, 사유) — 예외로 죽지 않는다."""
    path = path or TARGETS
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "config 없음 - watch 만 사용"
    except (OSError, json.JSONDecodeError) as e:
        return None, f"config 읽기 실패({type(e).__name__}) - watch 만 사용"
    if not isinstance(d, dict):
        return None, "config 형식 오류 - watch 만 사용"
    return d, ""


def _opt_int(v, default: int) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def build_plan(cfg: dict | None, watch: dict, max_keywords=None, max_units=None, transcripts=None, only: str | None = None) -> dict:
    """config 항목 먼저 → watch 중 중복 아닌 것 뒤에. 옵션은 인자 > config > 기본."""
    cfg = cfg or {}
    opts = dict(DEFAULTS)
    for k in DEFAULTS:
        if k in (cfg.get("options") or {}):
            opts[k] = _opt_int(cfg["options"][k], DEFAULTS[k])
    if max_keywords is not None:
        opts["max_keywords"] = int(max_keywords)
    if max_units is not None:
        opts["max_units_per_run"] = int(max_units)
    if transcripts is not None:
        opts["transcripts_per_keyword"] = int(transcripts)
    kws, seen = [], set()
    for src in (cfg.get("keywords") or [], watch.get("keywords") or []):
        for x in src:
            n = norm_kw(x)
            if n and _kw_key(n["keyword"]) not in seen:
                seen.add(_kw_key(n["keyword"])); kws.append(n)
    chs, seen_c = [], set()
    for src in (cfg.get("channels") or [], watch.get("channels") or []):
        for x in src:
            n = norm_ch(x)
            if n and _ch_key(n["url"]) not in seen_c:
                seen_c.add(_ch_key(n["url"])); chs.append(n)
    kws = kws[:max(0, opts["max_keywords"])]
    if only:
        k = _kw_key(only)
        hit = [x for x in kws if _kw_key(x["keyword"]) == k]
        kws = hit or [{"keyword": " ".join(only.split()), "region": None, "lang": None}]
    return {"keywords": kws, "channels": chs, "options": opts, "est_units": len(kws) * 100}


# ------------------------------------------------------------------ 쿼터·하루 1회 가드
def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def load_quota(path: Path | None = None) -> dict:
    path = path or QUOTA
    try:
        q = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        q = {}
    if q.get("date") != _today():
        q = {"date": _today(), "units": 0, "calls": {}}
    q.setdefault("units", 0)
    c = q.setdefault("calls", {})
    for k in ("search", "videos", "channels", "playlist"):
        c.setdefault(k, 0)
    return q


def save_quota(q: dict, path: Path | None = None) -> None:
    path = path or QUOTA
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(q, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def install_counter(q: dict):
    """radar.yt_get 를 감싸 호출 직전에 예상 units 를 더하고 저장한다. 원래 함수를 돌려준다."""
    orig = radar.yt_get

    def counted(path, **kw):
        base = path.split("?")[0]
        q["units"] += UNITS.get(base, 1)
        q["calls"][KIND.get(base, base)] = q["calls"].get(KIND.get(base, base), 0) + 1
        save_quota(q)
        return orig(path, **kw)
    radar.yt_get = counted
    return orig


def load_daily(path: Path | None = None) -> dict:
    try:
        d = json.loads((path or DAILY).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def daily_skip(daily: dict, hours: float, now: datetime | None = None) -> tuple[bool, float | None]:
    """마지막 실행이 hours 이내면 (True, 경과시간). 기록이 없거나 깨졌으면 (False, None)."""
    try:
        last = datetime.strptime(str(daily.get("last_run")), "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return False, None
    age = ((now or datetime.now()) - last).total_seconds() / 3600
    return (0 <= age < hours), age


def save_daily(rec: dict, path: Path | None = None) -> None:
    path = path or DAILY
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


# ------------------------------------------------------------------ 출력
def _key_state() -> dict:
    out = {}
    try:
        from studio import env
        for name in ("YOUTUBE_API_KEY", "GEMINI_API_KEY"):
            v = env.get(name)
            out[name] = env.mask(v) if v else "없음"
    except Exception as e:
        out["error"] = f"{type(e).__name__}"
    return out


def describe(plan: dict, note: str, q: dict, daily: dict) -> list[str]:
    o = plan["options"]
    lines = [f"목록: 키워드 {len(plan['keywords'])}개 · 채널 {len(plan['channels'])}개 · 예상 {plan['est_units']} units(키워드 × 100)"
             + (f" · {note}" if note else "")]
    for k in plan["keywords"]:
        extra = f" [{k['region'] or 'KR'}/{k['lang'] or 'ko'}]" if (k["region"] or k["lang"]) else ""
        lines.append(f"  키워드: {k['keyword']}{extra}")
    for c in plan["channels"]:
        lines.append(f"  채널: {c['url']}" + (f"  ({c['label']})" if c["label"] else ""))
    lines.append("옵션: " + ", ".join(f"{k}={v}" for k, v in o.items()))
    return lines


# ------------------------------------------------------------------ 본 실행
def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="떡상 레이더 일괄 수집")
    ap.add_argument("--keywords", default=None, help="쉼표로 구분, watch 목록에 추가")
    ap.add_argument("--channels", default=None, help="쉼표로 구분(URL/@핸들), watch 목록에 추가")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--no-channels", action="store_true")
    ap.add_argument("--refresh", action="store_true", help="6시간 캐시 무시(쿼터 사용)")
    ap.add_argument("--dry-run", action="store_true", help="API·yt-dlp·Gemini 호출 없이 계획만 출력")
    ap.add_argument("--only", default=None, help="이 키워드 1개만 실행(스모크 테스트)")
    ap.add_argument("--max-keywords", type=int, default=None)
    ap.add_argument("--max-units", type=int, default=None)
    ap.add_argument("--transcripts", type=int, default=None, help="키워드당 자막 수집 개수(0=생략)")
    ap.add_argument("--force", action="store_true", help="하루 1회 가드 무시")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    load_env()
    w = load_watch()
    changed = False
    for key, raw in (("keywords", a.keywords), ("channels", a.channels)):
        for x in [t.strip() for t in (raw or "").split(",") if t.strip()]:
            if x not in w[key]:
                w[key].append(x); changed = True
    if changed:
        save_watch(w)
    cfg, note = load_targets()
    plan = build_plan(cfg, w, a.max_keywords, a.max_units, a.transcripts, a.only)
    q = load_quota()
    daily = load_daily()
    if a.list:
        for ln in describe(plan, note, q, daily):
            print(ln)
        return 0
    LOG.parent.mkdir(parents=True, exist_ok=True)
    rotate_log(LOG)
    with open(LOG, "a", encoding="utf-8") as fh:
        if a.dry_run:
            log("=== dry-run (API·yt-dlp·Gemini 호출 0회)", fh)
            for ln in describe(plan, note, q, daily):
                log(ln, fh)
            log("키: " + ", ".join(f"{k}={v}" for k, v in _key_state().items()), fh)
            try:
                bdir = radar_db._backup_dir()
            except Exception as e:
                bdir = f"확인 실패({type(e).__name__})"
            log(f"DB 경로: {radar_db.db_path()}", fh)
            log(f"백업 폴더: {bdir}", fh)
            log(f"오늘 사용 units: {q['units']} (호출 {q['calls']}) · 안전선 {SAFE_LIMIT}", fh)
            log(f"마지막 실행: {daily.get('last_run', '기록 없음')} ({daily.get('status', '-')})", fh)
            log("=== dry-run 끝", fh)
            return 0
        if not plan["keywords"] and not plan["channels"]:
            _say(f"등록된 키워드/채널이 없습니다. config\\radar_targets.json 을 편집하거나 --keywords/--channels 로 추가하세요.", fh)
            return 2
        opts = plan["options"]
        skip, age = daily_skip(daily, opts["min_interval_hours"])
        if skip and not a.force:
            log(f"{opts['min_interval_hours']}시간 이내 실행됨 - 건너뜀 (마지막 {daily.get('last_run')}, {age:.1f}시간 전, units 0)", fh)
            return 0
        runs = int(daily.get("runs") or 0) + 1
        t0 = time.time()
        u0 = q["units"]
        orig_get = install_counter(q)
        fails, status = 0, "ok"
        stat_n = {"kw": 0, "videos": 0, "tr_ok": 0, "tr_try": 0}
        try:
            n_ch = 0 if a.no_channels else len(plan["channels"])
            log(f"=== 일괄 수집 시작 #{runs}: 키워드 {len(plan['keywords'])}개, 채널 {n_ch}개, 오늘 units {q['units']}"
                + (f" · {note}" if note else ""), fh)
            quota_hit = False
            for i, k in enumerate(plan["keywords"]):
                kw = k["keyword"]
                used = q["units"] - u0
                if q["units"] + KEYWORD_COST > max(SAFE_LIMIT, opts["max_units_per_run"]):
                    log(f"쿼터 가드 중단(오늘 {q['units']} units) - 남은 키워드 건너뜀, 내일 다시", fh)
                    status = "quota"; break
                if used > 0 and used + KEYWORD_COST > opts["max_units_per_run"]:
                    log(f"이번 실행 상한 도달({used}/{opts['max_units_per_run']} units) - 남은 키워드 건너뜀", fh)
                    status = "partial"; break
                if i:
                    time.sleep(2)           # Gemini 무료 등급 연속 호출 완화
                before = q["units"]
                try:
                    r = radar.search_viral(kw, published_days=opts["published_days"], refresh=a.refresh,
                                           region=k["region"], lang=k["lang"])
                except radar.RadarError as e:
                    fails += 1; log(f"키워드 '{kw}' 실패: {e}", fh)
                    if e.quota:
                        log("유튜브 쿼터 초과 - 내일 다시, 남은 키워드 중단", fh)
                        status = "quota"; quota_hit = True; break
                    continue
                res = r["results"]
                stat_n["kw"] += 1; stat_n["videos"] += len(res)
                tr_ok = tr_try = 0
                for v in res[:max(0, opts["transcripts_per_keyword"])]:
                    try:
                        row = radar_db.get_video(v["video_id"])
                        if row and row.get("transcript"):
                            continue
                        tr_try += 1
                        t = radar.fetch_transcript(v["video_id"])
                        if t:
                            radar_db.upsert_video({**{c: v.get(c) for c in ("video_id", "channel_id", "title", "views", "subscribers",
                                                                           "viral_score", "duration", "published_at", "hook_text")},
                                                   "transcript": t})
                            tr_ok += 1
                    except Exception as e:      # 자막 실패는 전체 실패가 아니다
                        log(f"  자막 건너뜀 {v.get('video_id')}: {type(e).__name__}", fh)
                stat_n["tr_ok"] += tr_ok; stat_n["tr_try"] += tr_try
                tail = "0건(쇼츠 필터)" if not res else f"{len(res)}건"
                log(f"키워드 '{kw}': {tail} cached={r['cached']} 자막 {tr_ok}/{tr_try} units +{q['units'] - before} "
                    f"(누계 {q['units']}) {r.get('warning') or ''}".rstrip(), fh)
            if not a.no_channels and not quota_hit and status != "quota":
                for c in plan["channels"]:
                    if q["units"] + 30 > SAFE_LIMIT:
                        log(f"쿼터 가드 중단(오늘 {q['units']} units) - 채널 단계 건너뜀", fh)
                        status = "quota"; break
                    label = f" ({c['label']})" if c["label"] else ""
                    try:
                        r = radar.analyze_channel(c["url"])
                        log(f"채널 '{r['channel']['title']}'{label}: 영상 {len(r['videos'])}건 "
                            f"공식={'있음' if r['summary'] else '없음'} {r.get('warning') or ''}".rstrip(), fh)
                    except radar.RadarError as e:
                        fails += 1; log(f"채널 '{c['url']}'{label} 실패: {e}", fh)
                        if e.quota:
                            log("유튜브 쿼터 초과 - 남은 채널 중단", fh); status = "quota"; break
                    except Exception as e:
                        fails += 1; log(f"채널 '{c['url']}'{label} 오류: {type(e).__name__}: {e}", fh)
            if fails and status == "ok":
                status = "partial"
            try:
                db_stats = json.dumps(radar_db.stats(), ensure_ascii=False)
            except Exception as e:
                db_stats = f"조회 실패({type(e).__name__})"
            try:
                bk = radar_db.backup()
            except Exception as e:
                bk = f"백업 실패({type(e).__name__}: {e})"
            secs = int(time.time() - t0)
            log(f"DB: {db_stats}", fh)
            log("백업: " + str(bk), fh)
            log(f"=== 완료 #{runs} (실패 {fails}, 상태 {status}, 이번 units {q['units'] - u0}, 오늘 {q['units']}, {secs}초, "
                f"키워드 {stat_n['kw']}개·영상 {stat_n['videos']}건·자막 {stat_n['tr_ok']}/{stat_n['tr_try']}) ===", fh)
            save_daily({"last_run": time.strftime("%Y-%m-%d %H:%M:%S"), "status": status, "keywords": stat_n["kw"],
                        "units": q["units"] - u0, "seconds": secs, "runs": runs})
        finally:
            radar.yt_get = orig_get
            save_quota(q)
    return 1 if fails else 0


# ------------------------------------------------------------------ 자체 테스트 (API 호출 없음)
def selftest() -> int:
    global TARGETS, WATCH, QUOTA, DAILY, LOG
    results: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, info: str = "") -> None:
        results.append((name, bool(ok), info))
        print(("PASS " if ok else "FAIL ") + name + (f" — {info}" if info else ""))

    # 1) 정규화·중복·병합 순서
    cfg = {"keywords": ["자취템", {"keyword": "lofi hip hop", "region": "US", "lang": "en"}, "  자취템  "],
           "channels": [{"url": "@Foo", "label": "푸"}]}
    watch = {"keywords": ["LOFI  Hip Hop", "새 키워드"], "channels": ["https://www.youtube.com/@foo/videos", "@Bar"]}
    p = build_plan(cfg, watch)
    kws = [k["keyword"] for k in p["keywords"]]
    check("1 키워드 병합 순서·중복 제거", kws == ["자취템", "lofi hip hop", "새 키워드"], str(kws))
    check("1 region/lang 보존", p["keywords"][1]["region"] == "US" and p["keywords"][1]["lang"] == "en")
    # 2) 채널 표기
    chs = [c["url"] for c in p["channels"]]
    check("2 채널 @핸들 정리·중복(대소문자)", chs == ["@Foo", "@Bar"], str(chs))
    uc = "UC3FirbtQjab49o2IB7sF5DQ"
    check("2 UC 채널 ID 추출", clean_channel(f"https://www.youtube.com/channel/{uc}/videos") == uc and clean_channel(uc) == uc)
    # 3) units
    seven = {"keywords": [f"k{i}" for i in range(7)]}
    check("3 7개 → 700 units", build_plan(seven, {})["est_units"] == 700)
    ten = {"keywords": [f"k{i}" for i in range(10)]}
    check("3 max_keywords=8 캡", len(build_plan(ten, {})["keywords"]) == 8 and build_plan(ten, {})["est_units"] == 800)
    check("3 --max-keywords 우선", len(build_plan(ten, {}, max_keywords=3)["keywords"]) == 3)
    # 4) 하루 1회 가드
    now = datetime(2026, 12, 3, 12, 0, 0)
    d3 = {"last_run": (now - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S")}
    d13 = {"last_run": (now - timedelta(hours=13)).strftime("%Y-%m-%d %H:%M:%S")}
    check("4 3시간 전 → skip", daily_skip(d3, 12, now)[0] is True)
    check("4 13시간 전 → run", daily_skip(d13, 12, now)[0] is False)
    check("4 기록 없음/깨짐 → run", daily_skip({}, 12, now)[0] is False and daily_skip({"last_run": "x"}, 12, now)[0] is False)
    # 5) --only, --dry-run 은 호출 0회
    po = build_plan(cfg, watch, only="자취템")
    check("5 --only 1개만", [k["keyword"] for k in po["keywords"]] == ["자취템"])
    td = Path(tempfile.mkdtemp(prefix="radar_batch_selftest_"))
    saved = (TARGETS, WATCH, QUOTA, DAILY, LOG)
    calls: list[str] = []
    orig = (radar.search_viral, radar.analyze_channel, radar.fetch_transcript, radar.yt_get, radar.gemini_json)

    def boom(name):
        def f(*a, **k):
            calls.append(name); raise AssertionError(name)
        return f
    try:
        TARGETS, WATCH, QUOTA, DAILY, LOG = (td / "t.json", td / "w.json", td / "q.json", td / "d.json", td / "out" / "b.log")
        TARGETS.write_text(json.dumps(cfg), encoding="utf-8")
        radar.search_viral, radar.analyze_channel, radar.fetch_transcript = boom("search"), boom("channel"), boom("transcript")
        radar.yt_get, radar.gemini_json = boom("yt_get"), boom("gemini")
        rc = main(["--dry-run"])
        check("5 --dry-run 호출 0회·종료 0", rc == 0 and not calls, f"rc={rc} calls={calls}")
        check("5 --dry-run 로그 기록", LOG.exists() and "dry-run" in LOG.read_text(encoding="utf-8"))
        # 6) 깨진 config → watch 폴백
        TARGETS.write_text("{ 깨진 json", encoding="utf-8")
        WATCH.write_text(json.dumps({"keywords": ["폴백 키워드"], "channels": []}), encoding="utf-8")
        c2, note = load_targets()
        p2 = build_plan(c2, load_watch())
        check("6 깨진 config → 예외 없이 watch 폴백", c2 is None and [k["keyword"] for k in p2["keywords"]] == ["폴백 키워드"], note)
        check("6 config 없음 → 폴백", load_targets(td / "nope.json")[0] is None)
        # 보너스: 가짜 search 로 전체 흐름(쿼터 카운트·하루 가드·자막 건너뜀) 점검
        TARGETS.write_text(json.dumps({"keywords": ["가짜 키워드"], "channels": [], "options": {"transcripts_per_keyword": 0}}), encoding="utf-8")
        WATCH.write_text(json.dumps({"keywords": [], "channels": []}), encoding="utf-8")
        calls.clear()

        def fake_search(kw, **k):
            radar.yt_get("search", q=kw)
            return {"keyword": kw, "cached": False, "results": [], "summary": None, "warning": None}
        radar.search_viral = fake_search
        radar.yt_get = lambda path, **k: {}
        saved_funcs = (radar_db.stats, radar_db.backup)
        radar_db.stats, radar_db.backup = (lambda: {"fake": 1}), (lambda *a, **k: "fake-backup")
        try:
            rc1 = main(["--no-channels"])
            rc2 = main(["--no-channels"])
        finally:
            radar_db.stats, radar_db.backup = saved_funcs
        qd = json.loads(QUOTA.read_text(encoding="utf-8"))
        check("보너스 가짜 실행: units 100 기록·종료 0", rc1 == 0 and qd["units"] == 100 and qd["calls"]["search"] == 1, str(qd))
        check("보너스 두 번째 실행은 하루 가드로 건너뜀(units 불변)", rc2 == 0 and json.loads(QUOTA.read_text(encoding="utf-8"))["units"] == 100)
        # 로그 회전
        big = td / "rot.log"
        big.write_text("x" * 100, encoding="utf-8")
        rotate_log(big, max_bytes=50)
        check("로그 회전(.1 생성)", (td / "rot.log.1").exists() and not big.exists())
    finally:
        TARGETS, WATCH, QUOTA, DAILY, LOG = saved
        radar.search_viral, radar.analyze_channel, radar.fetch_transcript, radar.yt_get, radar.gemini_json = orig
    ok = all(r[1] for r in results)
    print("ALL PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
