import json
import re
import sys
import urllib.request


def video_id(url_or_id: str) -> str | None:
    if not isinstance(url_or_id, str):
        return None
    s = url_or_id.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", s):
        return s
    m = re.search(r"(?:youtu\.be/|youtube\.com/(?:embed/|v/|watch\?v=|shorts/))([A-Za-z0-9_-]{11})", s)
    if m:
        return m.group(1)
    return None


def parse_status(html: str) -> dict:
    if not isinstance(html, str):
        return {"state": "unknown", "title": None}

    # title 추출
    title = None
    tm = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    if tm:
        raw_title = tm.group(1).strip()
        # 끝의 " - YouTube" 제거
        if raw_title.endswith(" - YouTube"):
            raw_title = raw_title[:-10].strip()
        # HTML 엔티티 간단 정리에 준하는 공백 정리
        title = " ".join(raw_title.split())
        if not title:
            title = None

    # 상태 판별 (shortcut: playabilityStatus 는 status 값만 본다, 세부 사유는 구분하지 않음)
    sm = re.search(r'"playabilityStatus"\s*:\s*\{\s*"status"\s*:\s*"(\w+)"', html)
    if sm and sm.group(1) != "OK":
        return {"state": "unavailable", "title": title}
    um = re.search(r'"isUnlisted"\s*:\s*(true|false)', html)
    if sm and um:
        return {"state": "unlisted" if um.group(1) == "true" else "public", "title": title}
    return {"state": "unknown", "title": title}


def default_fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "ko"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "replace")


def check(url_or_id: str, fetch=None) -> dict:
    vid = video_id(url_or_id)
    if not vid:
        return {"ok": False, "error": "bad_id"}

    fetch_fn = fetch if fetch is not None else default_fetch
    target_url = f"https://www.youtube.com/shorts/{vid}"

    try:
        html = fetch_fn(target_url)
    except Exception as e:
        return {"ok": False, "error": "fetch_failed", "detail": str(e)[:200]}

    res = parse_status(html)
    state = res["state"]
    if state == "unknown":
        return {"ok": False, "error": "unknown_state", "id": vid, "state": state, "title": res["title"]}

    return {
        "ok": True,
        "id": vid,
        "state": state,
        "title": res["title"],
    }


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print("Usage: python dive_yt.py <url_or_id> [...]", file=sys.stderr)
        return 1

    any_fail = False
    for arg in args:
        result = check(arg)
        if not result.get("ok", False):
            any_fail = True
        print(json.dumps(result, ensure_ascii=False))

    return 2 if any_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
