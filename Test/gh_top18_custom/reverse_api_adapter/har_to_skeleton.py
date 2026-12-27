"""HAR(브라우저 네트워크 로그) -> 재사용 Python 수집기 스켈레톤 생성기.

패턴 출처: kalil0321/reverse-api-engineer (MIT, 제3자 요약으로만 확인 — LICENSE 원문 미열람).
이 파일은 그 코드를 복사하지 않은 자체 최소 구현이다.
안전 규칙: 허용 호스트(allowlist)만, GET 만, 쿠키·인증 헤더는 쓰지 않고, 로그인/봇차단 우회 없음.
"""
from __future__ import annotations
import re
from urllib.parse import urlsplit, parse_qsl

OK_MIME = ("application/json", "application/xml", "text/xml", "application/rss+xml", "application/atom+xml")


def select_entries(har: dict, allow_hosts: set[str]) -> tuple[list[dict], list[str]]:
    """(통과 엔트리, 건너뜀 사유 목록)."""
    keep, skipped = [], []
    for e in har.get("log", {}).get("entries", []):
        req, res = e["request"], e["response"]
        u = urlsplit(req["url"])
        mime = (res.get("content", {}).get("mimeType") or "").split(";")[0].strip().lower()
        if u.hostname not in allow_hosts:
            skipped.append(f"host:{u.hostname}")
        elif req["method"].upper() != "GET":
            skipped.append(f"method:{req['method']}")
        elif res.get("status") != 200:
            skipped.append(f"status:{res.get('status')}")
        elif mime not in OK_MIME:
            skipped.append(f"mime:{mime}")
        else:
            keep.append(e)
    return keep, skipped


def _fn_name(url: str) -> str:
    p = urlsplit(url)
    s = re.sub(r"\W+", "_", f"{p.hostname}{p.path}").strip("_").lower()
    return "fetch_" + (s[:48] or "root")


def generate(har: dict, allow_hosts: set[str], tos_ok: bool) -> str:
    """tos_ok=False 면 생성 거부(약관 확인 책임을 호출자가 명시)."""
    if not tos_ok:
        raise PermissionError("tos_ok=True 없이는 생성하지 않는다: 이용약관·robots 확인 후 명시할 것")
    keep, _ = select_entries(har, allow_hosts)
    seen = set()
    out = [
        '"""자동 생성 수집기 스켈레톤. 로그인 정보 없음. 호출 전 약관/robots 재확인."""',
        "import json, urllib.request, urllib.parse",
        "UA = 'shorts-maker-collector/0.1'",
        "",
        "def _get(url, params=None, timeout=15):",
        "    if params:",
        "        url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params)",
        "    req = urllib.request.Request(url, headers={'User-Agent': UA})",
        "    with urllib.request.urlopen(req, timeout=timeout) as r:",
        "        return r.read().decode('utf-8')",
        "",
    ]
    for e in keep:
        u = urlsplit(e["request"]["url"])
        base = f"{u.scheme}://{u.netloc}{u.path}"
        name = _fn_name(base)
        if name in seen:
            continue
        seen.add(name)
        params = dict(parse_qsl(u.query))
        mime = e["response"]["content"]["mimeType"].split(";")[0]
        parse = "json.loads(txt)" if "json" in mime else "txt  # XML/RSS: xml.etree 로 파싱"
        out += [
            f"def {name}(params=None):",
            f"    txt = _get({base!r}, {{**{params!r}, **(params or {{}})}})",
            f"    return {parse}",
            "",
        ]
    return "\n".join(out)
