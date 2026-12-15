"""구글 블로거 색인 제출 큐 (구조: cruizviquez/GoogleIndexingAutomation, MIT — 코드는 새로 작성).

RSS 로 글 목록을 읽어 '아직 제출 안 한 URL' 을 상태 파일에 쌓고, 서비스 계정 키가 있으면 Indexing API 로 제출한다.
주의: Indexing API 는 JobPosting·BroadcastEvent 용이라 일반 글은 '색인 보장'이 아니라 '요청'이다.

  python -m studio.tools.blogger_indexing diff
  python -m studio.tools.blogger_indexing report [--json]
  python -m studio.tools.blogger_indexing submit [--max 200] [--dry]
  python -m studio.tools.blogger_indexing --selftest
rc: 0 정상 / 2 인자·상태 파일 오류 / 3 키 없음(submit) / 4 RSS 네트워크 실패(diff)
상태: blog_auto/state/blogger_indexed.json(정본, 커밋) + data/blogger_indexed.json(사본, gitignore)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BLOG = "infra-tech-kr.blogspot.com"
FEED = f"https://{BLOG}/feeds/posts/default?alt=json&max-results=500"
API = "https://indexing.googleapis.com/v3/urlNotifications:publish"
SCOPE = "https://www.googleapis.com/auth/indexing"
SCHEMA = "blogger_indexed_v1"
MAX_ITEMS = 500
DAILY_MAX = 200
KEY_ENVS = ("GOOGLE_INDEXING_SA", "GOOGLE_APPLICATION_CREDENTIALS")
KST = timezone(timedelta(hours=9))
NO_KEY_GUIDE = (
    '1) GCP 콘솔 > 새 프로젝트 > API 및 서비스 > 라이브러리 > "Indexing API" 사용 설정\n'
    "2) IAM > 서비스 계정 만들기 > JSON 키 다운로드 (예: D:\\shorts-maker\\secrets\\indexing-sa.json)\n"
    '3) Search Console > infra-tech-kr.blogspot.com > 설정 > 사용자 관리 > 서비스 계정 이메일을 "소유자"로 추가\n'
    "4) studio/.env 에 GOOGLE_INDEXING_SA=<키 파일 절대 경로> 한 줄 추가 (커밋 금지)\n"
    '주의: Indexing API 는 JobPosting·BroadcastEvent 용이라 일반 글은 "색인 보장"이 아니라 "요청"입니다.'
)


def _root() -> Path:
    return Path(os.environ.get("BLOGGER_INDEX_ROOT") or Path(__file__).resolve().parents[2])


def state_paths() -> tuple[Path, Path]:
    r = _root()
    return r / "blog_auto" / "state" / "blogger_indexed.json", r / "data" / "blogger_indexed.json"


def _now() -> str:
    return datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S KST")


def _empty() -> dict:
    return {"schema": SCHEMA, "blog": BLOG, "updated_at": "", "counts": {}, "items": []}


def load_state() -> dict:
    p, _ = state_paths()
    if not p.exists():
        return _empty()
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise ValueError(f"상태 파일 읽기 실패: {type(e).__name__}") from e
    if d.get("schema") != SCHEMA or not isinstance(d.get("items"), list):
        raise ValueError("상태 파일 형식이 다르다")
    return d


def recent_posts(limit: int = 20, path=None) -> list[dict]:
    """상태 파일(blogger_indexed.json)만 읽는다(네트워크 0). 최신 발행일순. 없거나 깨지면 []."""
    try:
        p = Path(path) if path else state_paths()[0]
        items = json.loads(p.read_text(encoding="utf-8")).get("items") or []
    except Exception:
        return []
    items = [i for i in items if isinstance(i, dict) and i.get("url")]
    return sorted(items, key=lambda i: str(i.get("published", "")), reverse=True)[:limit]


def best_match(text: str, posts: list[dict] | None = None, min_overlap: int = 1) -> dict | None:
    """제목 토큰(2자 이상, 불용어 제외) 겹침이 min_overlap 이상인 글 중 가장 많이 겹치는(동률이면 최신) 1개.
    반환: 글 항목 + "overlap"(겹친 토큰 목록). 없으면 None."""
    from studio.tools import blog_seo_gate as g
    posts = recent_posts() if posts is None else posts
    want = g.tokens(text)
    best, best_hit = None, []
    for p in posts:                                    # recent_posts 순서(최신 먼저)라 동률은 최신이 남는다
        hit = g.overlap(want, g.tokens(p.get("title", "")))
        if len(hit) >= min_overlap and len(hit) > len(best_hit):
            best, best_hit = p, hit
    if best is None:
        return None
    return {**best, "overlap": best_hit}


def _counts(items: list[dict]) -> dict:
    c = {"total": len(items), "submitted": 0, "pending": 0, "error": 0, "skipped": 0}
    for it in items:
        if it.get("status") in c:
            c[it["status"]] += 1
    return c


def save_state(state: dict) -> None:
    items = sorted(state["items"], key=lambda i: (i.get("published", ""), i.get("first_seen", "")), reverse=True)[:MAX_ITEMS]
    state["items"] = items
    state["counts"] = _counts(items)
    state["updated_at"] = _now()
    text = json.dumps(state, ensure_ascii=False, indent=1) + "\n"
    for p in state_paths():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def _http_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 blogger-indexing"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def do_diff(fetcher=None) -> tuple[dict, int]:
    """-> (state, 신규 수). 피드 실패는 예외(상태 파일은 건드리지 않는다)."""
    from studio.tools.blog_seo_gate import parse_feed
    posts = parse_feed((fetcher or _http_json)(FEED))
    state = load_state()
    by = {i["url"]: i for i in state["items"]}
    new = 0
    for p in posts:
        it = by.get(p["url"])
        if it:
            it["title"], it["published"] = p["title"], p["published"]
        else:
            state["items"].append({"url": p["url"], "title": p["title"], "published": p["published"], "first_seen": _now(),
                                   "status": "pending", "submit_count": 0, "last_submitted": None, "last_error": None})
            new += 1
    save_state(state)
    return state, new


def key_path() -> str | None:
    """키 파일 경로(값은 출력하지 않는다). 없으면 None."""
    for n in KEY_ENVS:
        v = os.environ.get(n)
        if not v:
            try:
                from blog_auto import config
                v = config.get_env(n) if config.has_env(n) else ""
            except Exception:
                v = ""
        if v and Path(v).exists():
            return v
    return None


def _make_publisher(path: str):
    """google-auth 로 토큰을 받고 urllib 로 POST. -> fn(url) -> (http_status, body)"""
    from google.auth.transport import Response as _R, Request as _Req
    from google.oauth2 import service_account

    class _Resp(_R):
        def __init__(self, status, headers, data):
            self.status, self.headers, self.data = status, headers, data

    class _Tr(_Req):
        def __call__(self, url, method="GET", body=None, headers=None, timeout=None, **kw):
            rq = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
            try:
                with urllib.request.urlopen(rq, timeout=timeout or 20) as r:
                    return _Resp(r.status, dict(r.headers), r.read())
            except urllib.error.HTTPError as e:
                return _Resp(e.code, dict(e.headers), e.read())

    cred = service_account.Credentials.from_service_account_file(path, scopes=[SCOPE])
    tr = _Tr()

    def publish(url: str):
        if not cred.valid:
            cred.refresh(tr)
        rq = urllib.request.Request(API, data=json.dumps({"url": url, "type": "URL_UPDATED"}).encode(), method="POST",
                                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {cred.token}"})
        try:
            with urllib.request.urlopen(rq, timeout=20) as r:
                return r.status, r.read().decode("utf-8", "replace")[:200]
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")[:200]
    return publish


def _apply(item: dict, code: int, body: str) -> None:
    if 200 <= code < 300:
        item.update(status="submitted", submit_count=int(item.get("submit_count", 0)) + 1, last_submitted=_now(), last_error=None)
    else:
        item.update(status="error", last_error=f"http {code}: {body[:120]}")


def do_submit(max_n: int = DAILY_MAX, dry: bool = False, publisher=None, sleep=time.sleep) -> dict:
    max_n = max(0, min(int(max_n), DAILY_MAX))
    state = load_state()
    todo = [i for i in state["items"] if i.get("status") == "pending"][:max_n]
    res = {"targets": [i["url"] for i in todo], "submitted": 0, "errors": 0, "quota_exhausted": False, "dry": dry}
    if dry or not todo:
        return res
    for n, it in enumerate(todo):
        if n:
            sleep(1.2)
        code, body = publisher(it["url"])
        if code == 429:
            res["quota_exhausted"] = True
            break
        _apply(it, code, body)
        res["submitted" if it["status"] == "submitted" else "errors"] += 1
    state["last_run"] = {"at": _now(), "submitted": res["submitted"], "errors": res["errors"], "quota_exhausted": res["quota_exhausted"]}
    save_state(state)
    return res


def submit_one(url: str, publisher=None) -> dict:
    """발행 직후 1건(best effort). 키 없으면 조용히 skipped."""
    if not url or "blogspot.com" not in url:
        return {"skipped": "not_public_url"}
    if publisher is None:
        kp = key_path()
        if not kp:
            print("[index] 키 없음: 제출 건너뜀", flush=True)
            return {"skipped": "no_key"}
        publisher = _make_publisher(kp)
    state = load_state()
    it = next((i for i in state["items"] if i["url"] == url), None)
    if it is None:
        it = {"url": url, "title": "", "published": _now()[:10], "first_seen": _now(), "status": "pending",
              "submit_count": 0, "last_submitted": None, "last_error": None}
        state["items"].append(it)
    code, body = publisher(url)
    if code != 429:
        _apply(it, code, body)
    save_state(state)
    return {"status": it["status"], "http": code}


def _summary(state: dict, new: int, submitted: int, keyed: bool) -> None:
    c = state.get("counts") or _counts(state["items"])
    print(f"총 {c.get('total', 0)}편 · 신규 {new} · 제출 {submitted} · 대기 {c.get('pending', 0)} · 키 {'있음' if keyed else '없음'}")
    for it in [i for i in state["items"] if i.get("status") == "pending"][:5]:
        print("  미제출:", it["url"])
    print("안내: 제출은 색인 보장이 아니라 요청입니다." + ("" if keyed else " 키 등록 절차는 `submit` 실행 시 출력됩니다."))


def selftest() -> int:
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        os.environ["BLOGGER_INDEX_ROOT"] = td
        feed = {"feed": {"entry": [{"title": {"$t": "a"}, "published": {"$t": "2026-12-15T01:00:00"},
                                    "link": [{"rel": "alternate", "href": f"https://{BLOG}/2026/12/a.html"}]}]}}
        st, new = do_diff(lambda u: feed)
        assert new == 1 and st["counts"]["pending"] == 1
        r = do_submit(5, publisher=lambda u: (200, "{}"), sleep=lambda s: None)
        assert r["submitted"] == 1 and load_state()["counts"]["submitted"] == 1
        assert do_diff(lambda u: feed)[1] == 0
    os.environ.pop("BLOGGER_INDEX_ROOT", None)
    print("selftest ok")
    return 0


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="블로거 색인 제출 큐")
    ap.add_argument("cmd", nargs="?", choices=["diff", "report", "submit"])
    ap.add_argument("--max", type=int, default=DAILY_MAX)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        try:
            return selftest()
        except AssertionError as e:
            print("selftest FAIL", e)
            return 1
    if not a.cmd:
        ap.error("diff|report|submit 중 하나 필요")
    keyed = key_path() is not None
    try:
        if a.cmd == "diff":
            try:
                st, new = do_diff()
            except ValueError:
                raise
            except Exception as e:
                print("RSS 실패:", type(e).__name__, file=sys.stderr)
                return 4
            _summary(st, new, 0, keyed)
            return 0
        if a.cmd == "report":
            st = load_state()
            if a.json:
                print(json.dumps({"counts": st.get("counts") or _counts(st["items"]), "updated_at": st.get("updated_at"),
                                  "pending": [i["url"] for i in st["items"] if i.get("status") == "pending"][:5]}, ensure_ascii=False))
            else:
                _summary(st, 0, 0, keyed)
            return 0
        # submit
        if a.dry:
            r = do_submit(a.max, dry=True)
            print(f"[dry] 제출 대상 {len(r['targets'])}건 (네트워크 0)")
            for u in r["targets"][:10]:
                print("  ", u)
            return 0
        kp = key_path()
        if not kp:
            print(NO_KEY_GUIDE)
            return 3
        try:
            pub = _make_publisher(kp)
        except ImportError:
            print("google-auth 미설치: pip install google-auth")
            return 3
        r = do_submit(a.max, publisher=pub)
        print(f"제출 {r['submitted']} · 오류 {r['errors']}" + (" · quota_exhausted" if r["quota_exhausted"] else ""))
        _summary(load_state(), 0, r["submitted"], True)
        return 0
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
