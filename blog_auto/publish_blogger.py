"""구글 블로거 발행. 로그인 자동 입력 금지 — 로그인/인증/캡차 화면이면 재시도 0회로 blogger_needs_login."""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from . import config

LABEL = "글로벌 경제·시장"
LOGIN_HINTS = ("accounts.google.com", "로그인", "Sign in", "인증서", "captcha", "unusual traffic", "2-Step", "2단계")


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def build_html(draft: dict, images: list[tuple[str, str]], *, youtube: str = config.YOUTUBE_URL,
               disclaimer: str = config.ECON_DISCLAIMER, prev_links: list[dict] | None = None, video: dict | None = None, econ_footer: bool = True) -> str:
    """images = [(https url, alt)] — 그래프·표 이미지는 지표표 앞에 둔다. 표는 HTML 로도 항상 넣는다(이미지 실패 대비)."""
    parts = []
    for url, alt in images[:3]:
        parts.append(f'<p style="text-align:center"><img src="{esc(url)}" alt="{esc(alt)}" style="max-width:100%"></p>')
    rows = draft.get("table_rows") or []
    if rows:
        t = ['<table style="border-collapse:collapse;width:100%">']
        for i, r in enumerate(rows):
            tag = "th" if i == 0 else "td"
            t.append("<tr>" + "".join(f'<{tag} style="border:1px solid #ccc;padding:6px">{esc(c)}</{tag}>' for c in r) + "</tr>")
        t.append("</table>")
        parts.append("\n".join(t))
    for para in [p for p in re.split(r"\n{2,}", draft.get("body_markdown", "")) if p.strip()]:
        para = para.strip()
        if para.startswith("#"):
            tag = "h2" if para.startswith("## ") else "h3"      # ## -> h2, ### / # -> h3 (하위 호환)
            head, _, rest = para.partition("\n")             # 소제목 줄 + 같은 블록의 본문은 분리(전부 h3 로 묶이던 결함)
            parts.append(f"<{tag}>{esc(head.lstrip('# ').strip())}</{tag}>")
            if rest.strip():
                parts.append("<p>" + esc(rest.strip()).replace("\n", "<br>") + "</p>")
        else:
            parts.append("<p>" + esc(para).replace("\n", "<br>") + "</p>")
    from studio.tools import blog_seo_gate                      # 지연 import(순환 방지)
    if video:                                                    # 크로스 유입(#359): iframe 은 HTML 에만(body_markdown 무변경 -> cta_count 0)
        try:
            emb = blog_seo_gate.embed_html(video)
            idx = next((i for i, x in enumerate(parts) if x.startswith("<h2>")), None)
            if idx is not None:
                parts.insert(idx + 1, emb)
            else:
                t = next((i for i, x in enumerate(parts) if x.startswith("<table")), None)
                parts.insert(t + 1 if t is not None else len(parts), emb)
        except ValueError:
            pass
    faq = blog_seo_gate.build_faq(draft)
    parts.append("<h2>자주 묻는 질문</h2>")
    for f in faq:
        parts.append(f"<h3>Q. {esc(f['q'])}</h3><p>{esc(f['a'])}</p>")
    links = [l for l in (prev_links if prev_links is not None else draft.get("_prev_links") or []) if l.get("url")][:2]
    if links:
        parts.append("<p>지난 브리핑: " + " · ".join(f'<a href="{esc(l["url"])}">{esc(l.get("title") or l["url"])}</a>' for l in links) + "</p>")
    if econ_footer:     # 경제 글 전용 꼬리표. IT 글에는 붙이지 않는다(2026-12-30: IT 시안에 투자 면책·경제 채널 안내가 붙음)
        parts.append(f'<p>유튜브 <a href="{esc(youtube)}" target="_blank" rel="noopener">숫자로 읽는 세상</a> 채널에서 숫자로 풀어 드려요.</p>')
        parts.append(f"<p><small>{esc(disclaimer)}</small></p>")
    ld = blog_seo_gate.build_jsonld(draft, home=blog_seo_gate.HOME, date=config.now_kst().strftime("%Y-%m-%d"), faq=faq)
    ld_json = json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    parts.append(f'<script type="application/ld+json">{ld_json}</script>')
    return "\n".join(parts)


def push_assets(files: list[Path], day: str, *, runner=subprocess.run, root: Path = config.ROOT) -> list[str] | None:
    """그래프 PNG 를 blog_assets/YYYY-MM/ 에 커밋·푸시하고 raw URL 반환. 실패하면 None(로컬 전용 경고)."""
    month = day[:7]
    dest = root / "blog_assets" / month
    dest.mkdir(parents=True, exist_ok=True)
    rel = []
    for f in files:
        name = f"{day.replace('-', '')}_{Path(f).name}"
        shutil.copy2(f, dest / name)
        rel.append(f"blog_assets/{month}/{name}")
    try:
        runner(["git", "add", "--"] + rel, cwd=str(root), check=True, capture_output=True)
        runner(["git", "commit", "-m", f"[blog_auto] assets {day}", "--"] + rel, cwd=str(root), check=True, capture_output=True)
        runner(["git", "push", "origin", "HEAD:main"], cwd=str(root), check=True, capture_output=True, timeout=120)
    except Exception:
        return None
    return [f"{config.RAW_ASSET_BASE}/{month}/{Path(r).name}" for r in rel]


def prune_assets(root: Path = config.ROOT, days: int = 30, now=None) -> list[str]:
    now = now or time.time()
    gone = []
    for f in (root / "blog_assets").glob("*/*.png"):
        if now - f.stat().st_mtime > days * 86400:
            gone.append(str(f))
    return gone         # 삭제 커밋은 사람이/별도 작업이 한다(자동 삭제 안 함)


def feed_has(title: str, opener=urllib.request.urlopen) -> bool:
    try:
        with opener(config.BLOGGER_FEED, timeout=20) as r:
            d = json.loads(r.read().decode("utf-8"))
        return any(title.strip() == e.get("title", {}).get("$t", "").strip() for e in d.get("feed", {}).get("entry", []))
    except Exception:
        return False


LOCK_FILE = config.STATE_DIR / "blogger_publish_lock.json"


def _slug(title: str) -> str:
    return re.sub(r"\s+", " ", title.strip().lower())


def lock_get(title: str, path: Path | None = None) -> dict | None:
    """멱등성 잠금: 이미 발행 응답(url)을 받은 제목이면 그 기록을 돌려준다."""
    try:
        return json.loads((path or LOCK_FILE).read_text(encoding="utf-8")).get(_slug(title))
    except Exception:
        return None


def lock_set(title: str, url: str, path: Path | None = None) -> None:
    p = path or LOCK_FILE
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        d = {}
    d[_slug(title)] = {"url": url, "ts": config.now_kst().isoformat()}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def is_login_screen(url: str, text: str) -> bool:
    return any(h in url for h in LOGIN_HINTS[:1]) or any(h in text[:3000] for h in LOGIN_HINTS[1:])


def _cm_ready(page, timeout_ms: int = 4000, step_ms: int = 500) -> bool:
    """HTML 보기(CodeMirror) 편집칸이 실제로 값을 받을 수 있는 상태인지.
    `:visible` 은 폭·높이 0 이거나 스크롤 밖이면 거짓이 될 수 있어 인스턴스 유무로 본다."""
    waited = 0
    while True:
        try:
            if page.evaluate("() => {const c=document.querySelector('.CodeMirror'); return !!(c && c.CodeMirror);}"):
                return True
        except Exception:
            pass
        if waited >= timeout_ms:
            return False
        page.wait_for_timeout(step_ms)
        waited += step_ms


def _drive(page, title: str, html_body: str, publish: bool, label: str = LABEL) -> dict:
    """Playwright 조작. -> {"state": needs_login|ok|preflight_ok|failed, "url": str, "error": str}"""
    page.goto(config.BLOGGER_EDIT, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)
    if is_login_screen(page.url, page.inner_text("body") if page.query_selector("body") else ""):
        return {"state": "needs_login", "url": page.url, "error": ""}
    if "/post/edit/" not in page.url or not page.query_selector('input[aria-label="제목"]'):
        try:                                     # /new 주소가 글 목록으로 가는 경우가 있어 '새 글 작성' 버튼으로 진입
            page.locator('[aria-label="새 글 작성"]:visible').first.click(timeout=8000)
            page.wait_for_timeout(7000)
        except Exception:
            pass
    t = page.query_selector('input[aria-label="제목"]')
    if not t:
        return {"state": "failed", "url": page.url, "error": "제목 입력칸 없음"}
    t.fill(title)
    page.wait_for_timeout(3000)                  # 편집기 툴바가 다 뜰 때까지
    switched = _cm_ready(page)                    # 이미 HTML 보기면 클릭하지 않는다
    for _ in range(0 if switched else 3):         # 메뉴 열기만 재시도(게시 클릭 아님)
        try:
            page.locator('[aria-label="보기 전환"]:visible').first.click(timeout=5000)
            page.locator('[role=option]:has-text("HTML 보기"):visible').first.click(timeout=4000)
        except Exception:
            page.keyboard.press("Escape")
            page.wait_for_timeout(1500)
        switched = _cm_ready(page)                # 클릭 뒤 다시 본다
        if switched:
            break
    if not switched:
        try:
            page.screenshot(path=str(config.OUT / "blogger_fail.png"))
        except Exception:
            pass
        return {"state": "failed", "url": page.url, "error": "HTML 보기 전환 실패"}
    page.wait_for_timeout(1000)
    ok = page.evaluate("""(h)=>{const cm=document.querySelector('.CodeMirror');
        if(cm&&cm.CodeMirror){cm.CodeMirror.setValue(h);return true}
        return false}""", html_body)
    if not ok:
        return {"state": "failed", "url": page.url, "error": "HTML 편집칸 없음"}
    page.wait_for_timeout(500)
    lab = page.query_selector('input[aria-label="쉼표로 라벨을 구분하세요."]')
    if lab:
        try:
            lab.fill(label)
            lab.press("Enter")
        except Exception:
            pass
    if not publish:
        page.wait_for_timeout(5000)             # 블로거는 편집 내용을 자동 저장한다(게시는 안 한다)
        return {"state": "preflight_ok", "url": page.url, "error": ""}
    try:
        page.locator('[aria-label="게시"]:visible').first.click(timeout=8000)
    except Exception:
        return {"state": "failed", "url": page.url, "error": "게시 버튼 없음"}
    page.wait_for_timeout(1500)
    try:
        page.get_by_role("button", name="확인").first.click(timeout=4000)
    except Exception:
        pass
    page.wait_for_timeout(6000)
    return {"state": "ok", "url": page.url, "error": ""}


def publish(title: str, html_body: str, *, do_publish: bool, driver=None, feed=feed_has, profile=None, headless=False) -> dict:
    """재시도 표: 로그인/인증 0회, 그 외 실패는 피드 확인 후 1회."""
    if do_publish and (lk := lock_get(title)):          # 재시도 전 제목 중복 검사(잠금)
        return {"state": "published", "error_code": "", "attempts": 0, "url": lk.get("url", ""), "deduped": True}

    def attempt():
        if driver:
            return driver(title, html_body, do_publish)
        import naver_blog_poster as nb
        sp = nb._sync_playwright()
        prof = Path(profile) if profile else nb.find_profile(None)
        if not prof:
            return {"state": "failed", "url": "", "error": "크롬 프로필 없음"}
        with sp() as pw:
            ctx, _ = nb.launch(pw, prof, headless)
            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                return _drive(page, title, html_body, do_publish)
            finally:
                ctx.close()
    try:
        r = attempt()
    except Exception as e:
        r = {"state": "failed", "url": "", "error": f"{type(e).__name__}"[:80]}
    if r["state"] == "needs_login":
        return {"state": "failed", "error_code": "blogger_needs_login", "attempts": 1, "url": ""}
    if r["state"] == "preflight_ok":
        return {"state": "preflight_ok", "error_code": "", "attempts": 1, "url": r.get("url", "")}
    attempts = 1
    if do_publish and r["state"] == "ok":              # 게시 응답을 받은 즉시 잠금 — 피드 반영 지연과 무관
        lock_set(title, r.get("url", ""))
        return {"state": "published", "error_code": "", "attempts": 1, "url": r.get("url", "")}
    if do_publish and not feed(title):
        attempts = 2
        try:
            r = attempt()
        except Exception as e:
            r = {"state": "failed", "url": "", "error": type(e).__name__}
        if r["state"] == "needs_login":
            return {"state": "failed", "error_code": "blogger_needs_login", "attempts": 2, "url": ""}
        if r["state"] == "ok":
            lock_set(title, r.get("url", ""))
            return {"state": "published", "error_code": "", "attempts": 2, "url": r.get("url", "")}
    return {"state": "failed", "error_code": "publish_failed", "attempts": attempts, "url": "", "error": r.get("error", "")}
