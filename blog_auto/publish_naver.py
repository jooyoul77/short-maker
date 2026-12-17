"""네이버 발행: 원고 md 작성 → 중복 확인 → naver_blog_poster --publish --attempts 1 → 재시도 표 → 발행 후 검증."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from . import config, checks

CAPTCHA = checks.CAPTCHA_WORDS
POST_URL_RE = re.compile(r"(?:logNo=\d+|blog\.naver\.com/[A-Za-z0-9_-]+/\d+)")


def write_manuscript(out_dir: Path, draft: dict, asg: dict, images: list[tuple[str, Path]], rules_hash: str,
                     link_urls: list[str] | None = None, captions: dict | None = None) -> Path:
    """머리말 md. 이미지는 같은 폴더 상대경로, 본문 문단 사이에 끼운다."""
    out_dir.mkdir(parents=True, exist_ok=True)
    body = draft["body_markdown"].strip()
    paras = [p for p in re.split(r"\n{2,}", body) if p.strip()]
    imgs = [(k, p.name) for k, p in images]
    captions = captions or {}

    def put(k, nm):
        out.append(f"![{k}]({nm})")
        if captions.get(k):
            out.append(captions[k])

    # #389: 배치 예시 이미지는 '규격·배치' 문단 바로 뒤에 붙인다(맨 끝으로 밀리지 않게).
    place = next((x for x in imgs[1:] if x[0] == "place" and captions.get("place")), None)
    rest = [x for x in imgs if x is not place]
    if place:
        heads = [n for n, p in enumerate(paras) if p.lstrip().startswith("#")]
        anchor = next((n for n, p in enumerate(paras) if n not in heads and re.search(r"규격|배치|cm|센티", p)),
                      next((n for n in range(len(paras)) if n not in heads), 0))
    else:
        anchor = -1
    out, i = [], 0
    gap = max(1, len(rest) // max(1, len(rest) - 1)) if len(rest) > 1 else 99
    if imgs:
        out.append(f"![{draft.get('title','')}]({imgs[0][1]})")
        i = 1
    for n, p in enumerate(paras):
        out.append(p)
        if place and n == anchor:
            put(*place)
            place = None
        if i < len(rest) and (n + 1) % gap == 0:
            put(*rest[i])
            i += 1
    if place:
        put(*place)
    for k, nm in rest[i:]:
        put(k, nm)
    head = ["---", f"title: {draft['title']}", f"category: {asg['category']}", f"category_no: {asg.get('category_no','')}",
            f"tags: [{', '.join(draft.get('tags', []))}]", "mode: publish", "images:"]
    # #399: rules_hash 는 front matter(메타)에만 남긴다. 본문에 <!-- --> 로 넣으면 스마트에디터에 글자로 찍힌다.
    head += [f"  - {nm}" for _, nm in imgs] + [f"rules_hash: {rules_hash}", "---"]
    path = out_dir / "manuscript.md"
    path.write_text("\n".join(head) + "\n" + "\n\n".join(out) + "\n", encoding="utf-8")
    return path


def rss_titles(opener=urllib.request.urlopen) -> list[str] | None:
    try:
        with opener(urllib.request.Request(config.NAVER_RSS, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
            root = ET.fromstring(r.read())
        return [i.findtext("title", "") for i in root.findall(".//item")]
    except Exception:
        return None


def already_in_rss(title: str, keyword: str, titles: list[str] | None) -> bool:
    if not titles:
        return False
    t = re.sub(r"\s+", "", title)
    return any(re.sub(r"\s+", "", x) == t for x in titles) or False


def run_poster(manuscript: Path, runner=None) -> dict:
    """-> {"code": exit, "report": dict}"""
    if runner:
        return runner(manuscript)
    cmd = [sys.executable, str(config.ROOT / "naver_blog_poster.py"), "--post", str(manuscript), "--publish", "--attempts", "1"]
    p = subprocess.run(cmd, cwd=str(config.ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40 * 60,
                       env={**__import__("os").environ, "PYTHONUTF8": "1"})
    rep = config.read_json(config.ROOT / "rendered" / "naver_blog_poster_report.json", {}) or {}
    return {"code": p.returncode, "report": rep, "stderr": (p.stderr or "")[-300:]}


def classify(res: dict) -> str:
    """ok | publish_unverified | needs_login | captcha_detected | retryable"""
    rep = res.get("report") or {}
    blob = json.dumps(rep, ensure_ascii=False) + str(res.get("stderr", ""))
    if res.get("code") == 0 and rep.get("ok", True) and not rep.get("error"):
        if POST_URL_RE.search(str(rep.get("url") or "")):
            return "ok"
        if rep.get("status") == "scheduled" and rep.get("reserved"):
            return "ok"
        return "publish_unverified"
    if res.get("code") == 2 or rep.get("status") == "needs_login" or "nid.naver.com" in blob:
        return "needs_login"
    if any(w in blob for w in CAPTCHA):
        return "captcha_detected"
    return "retryable"


def publish(manuscript: Path, title: str, keyword: str, *, runner=None, rss=rss_titles, sleep=lambda s: None) -> dict:
    """재시도 표: 로그인/캡차 0회 · 그 외 실패는 RSS 중복 없음 확인 후 1회만."""
    titles = rss()
    if already_in_rss(title, keyword, titles):
        return {"state": "already_published", "attempts": 0, "error_code": "", "url": ""}
    res = run_poster(manuscript, runner)
    attempts, kind = 1, classify(res)
    if kind == "retryable":
        if already_in_rss(title, keyword, rss()):
            kind = "ok"
            res = {"code": 0, "report": {"ok": True, "url": ""}}
        else:
            sleep(30)
            res = run_poster(manuscript, runner)
            attempts, kind = 2, classify(res)
    rep = res.get("report") or {}
    if kind == "ok":
        return {"state": "published", "attempts": attempts, "error_code": "", "url": rep.get("url") or "", "report": rep}
    code = kind if kind in ("needs_login", "captcha_detected") else "publish_failed"
    if kind == "publish_unverified":
        err = "발행 클릭만 되고 글 주소(logNo)가 없음 — 네이버 글 관리에서 확인 필요"
    elif kind == "retryable":
        err = str(rep.get("error") or "")[:200]
    else:
        err = ""
    return {"state": "failed", "attempts": attempts, "error_code": code, "url": "", "error": err, "report": rep,
            "screenshot": rep.get("screenshot") or ""}


def verify(rep: dict, draft: dict, image_count: int, revenue: bool) -> dict:
    """발행 후 검증 요약(리포트에 그대로 넣는다). 리포트에 없는 항목은 None."""
    body = draft.get("body_markdown", "")
    return {"url": rep.get("url"), "title": (rep.get("post") or {}).get("title") or draft.get("title"),
            "image_count": image_count, "tags": len(draft.get("tags", [])), "category": (rep.get("post") or {}).get("category"),
            "coupang_links": len(checks.COUPANG_RE.findall(body)), "affiliate_notice": config.AFFILIATE_NOTICE in body,
            "revenue": revenue, "links_in_report": rep.get("links")}
