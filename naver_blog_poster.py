"""집 PC 네이버 블로그 자동 업로더 (Phase 62, 작업 지시서 #55).

클라우드 브라우저는 네이버 로그인이 막히므로, 이미 네이버 로그인 세션이 살아 있는
집 PC 크롬 프로필(기본: C:\\point-bot 안의 프로필)로 스마트에디터 ONE 에 글을 쓴다.

원고 형식
  - JSON : {"title", "category", "body", "images": [...], "tags": [...], "mode": "draft|publish"}
  - 마크다운(.md/.txt) : 맨 위 `---` 머리말(title·category·tags·images·mode) + 본문
본문 안의 `![설명](경로)` 줄과 `{{img:0}}` 자리표시는 그 자리에 이미지/GIF 를 넣는다.
본문에서 안 쓴 images[] 는 글 끝에 순서대로 붙인다. 경로는 원고 파일 기준 상대경로 가능.

사용 예
  python naver_blog_poster.py --dry-run                       # 로그인·글쓰기 창 진입만 확인
  python naver_blog_poster.py --post 원고.md --draft          # 임시저장
  python naver_blog_poster.py --post 원고.json --publish      # 발행
  python naver_blog_poster.py --post 원고.md --publish --schedule 10:30   # 네이버 예약 발행(10분 단위)
  python naver_blog_poster.py --watch [--once]                # 드라이브 shorts-queue/blog_drafts/ 감시

종료 코드: 0 성공 · 1 실패 · 2 로그인 필요(needs_login, 재시도하지 않음)
리포트 : rendered/naver_blog_poster_report.json (+ 드라이브 shorts-queue/rendered/)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import youtube_uploader as yu  # noqa: E402  (리포트·드라이브 규칙 재사용)

POINT_BOT = Path(os.environ.get("POINT_BOT_DIR", r"C:\point-bot"))
PROFILE_COPY = ROOT / "naver_profile_copy"          # 원본 프로필이 잠겨 있을 때 쓰는 복사본 (커밋 금지)
REPORT_NAME = "naver_blog_poster_report.json"
SHOT_DIR = ROOT / "output" / "naver_blog_poster"
WRITE_URL = "https://blog.naver.com/GoBlogWrite.naver"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
DRAFT_EXT = {".json", ".md", ".markdown", ".txt"}
TITLE_MAX = 100
TAG_MAX = 30

EXIT_OK, EXIT_FAIL, EXIT_LOGIN = 0, 1, 2

log = yu.log


class NeedsLogin(Exception):
    pass


class PostError(Exception):
    pass


# --------------------------------------------------------------------- 본문 정제 (#399)
# 스마트에디터는 HTML 주석·마크다운 기호를 해석하지 않고 글자로 찍는다.
# 2026-12-17 실사고: 본문 첫 줄에 `<!-- rules_hash:400779430310 -->`, 소제목에 `## ` 가 그대로 노출.
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
ZW_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")
MD_HEAD_RE = re.compile(r"^\s{0,3}#{1,6}\s*")
MD_QUOTE_RE = re.compile(r"^\s{0,3}>\s?")
MD_RULE_RE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
MD_BOLD_RE = re.compile(r"(\*\*|__)(.+?)\1")
MD_CODE_RE = re.compile(r"`([^`]+)`")


MD_LINK_RE = re.compile(r"(?<!!)\[([^\]\n]+)\]\(\s*(https?://[^)\s]+)\s*\)")   # 이미지(![]())는 제외


def is_hashtag_line(ln: str) -> bool:
    """`#태그` 위주 줄(앞에 평문 1단어가 붙은 `연말정산 #12월31일마감 …` 형태 포함)."""
    toks = ln.split()
    tags = [t for t in toks if t.startswith("#") and len(t) > 1 and not t.startswith("##")]
    return len(tags) >= 2 and len(toks) - len(tags) <= 1 and len(tags) / len(toks) >= 0.7


def clean_text(text: str) -> str:
    """본문 블록에서 주석 흔적·마크다운 기호만 걷어낸다. 숫자·단위·문장은 건드리지 않는다."""
    out: list[str] = []
    for ln in str(text or "").split("\n"):
        ln = ZW_RE.sub("", ln)
        if is_hashtag_line(ln):      # 태그는 태그란에만 등록 — 본문 중복 출력 금지
            continue
        ln = MD_LINK_RE.sub(r"\1: \2", ln)   # [제목](URL) → 제목: URL (네이버가 URL 자동 링크화)
        if MD_RULE_RE.match(ln):
            continue
        ln = MD_HEAD_RE.sub("", ln)
        ln = MD_QUOTE_RE.sub("", ln)
        ln = MD_BOLD_RE.sub(r"\2", ln)
        ln = MD_CODE_RE.sub(r"\1", ln)
        out.append(ln.rstrip())
    return "\n".join(out).strip("\n")


# --------------------------------------------------------------------- 원고 파싱
IMG_MD_RE = re.compile(r"^\s*!\[[^\]]*\]\(\s*<?([^)>]+?)>?\s*\)\s*$")
IMG_PH_RE = re.compile(r"^\s*\{\{\s*img\s*:\s*(\d+)\s*\}\}\s*$")
LINK_PH_RE = re.compile(r"^\s*\{\{\s*link\s*:\s*(https?://\S+?)\s*\}\}\s*$")   # Phase 65: 링크 카드


HASHTAG_LINE_RE = re.compile(r"^\s*(#[^\s#]+\s*)+$")
AFF_HOSTS = ("link.coupang.com", "coupa.ng")
DISCLOSURE = "쿠팡 파트너스"


def is_affiliate_link(url: str) -> bool:
    u = urllib.parse.urlparse(url)
    return (u.netloc or "").lower() in AFF_HOSTS and len(u.path.strip("/")) > 3 and "REPLACE" not in url.upper()


def asset_errors(post: dict, blocks: list | None = None) -> list[str]:
    """사진 ≥1 · 쿠팡 파트너스 단축링크 ≥1 · 태그 ≥1 · 카테고리 (224531676289 사고 재발 방지, 발행 전 검사)."""
    blocks = build_blocks(post) if blocks is None else blocks
    errs = []
    if not any(k == "image" for k, _ in blocks):
        errs.append("QA FAIL: 사진 0개 (머리말 images + {{img:0}} 또는 ![](경로))")
    aff = [v for k, v in blocks if k == "link" and is_affiliate_link(v)]
    # 2026-12-27 주열님 지시: 순수 정보글(safe)은 쿠팡 링크 0 허용 (링크·대가성 검사만 생략)
    if post.get("mode") == "safe":
        pass
    elif not aff:
        errs.append("QA FAIL: 쿠팡 파트너스 단축링크(link.coupang.com) 0개 ({{link:URL}} 줄)")
    elif not any(k == "text" and DISCLOSURE in v for k, v in blocks):
        errs.append("QA FAIL: 링크가 있는데 대가성 문구(쿠팡 파트너스 활동의 일환…) 없음")
    if not post.get("tags"):
        errs.append("QA FAIL: 태그 0개 (머리말 tags 또는 본문 끝 #해시태그 줄)")
    if not (post.get("category") or post.get("category_no")):
        errs.append("QA FAIL: 카테고리 미지정 (머리말 category / category_no)")
    return errs


def _split_list(v) -> list[str]:
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in re.split(r"[,\n]", str(v)) if x.strip()]


def _parse_front_matter(text: str) -> tuple[dict, str]:
    text = text.replace("\r\n", "\n").lstrip("\ufeff")
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end < 0:
        return {}, text
    meta: dict = {}
    key = None
    for ln in text[4:end].split("\n"):
        ln = re.sub(r"\s+#(?:\s.*)?$", "", ln)   # 줄 끝 인라인 `  # 주석` 제거(경로·mode 에 섞여 rc=1 났던 원인)
        if not ln.strip():
            continue
        m = re.match(r"^([A-Za-z_가-힣]+)\s*:\s*(.*)$", ln)
        if m:
            key, val = m.group(1).strip(), m.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                meta[key] = [x.strip().strip("'\"") for x in val[1:-1].split(",") if x.strip()]
            elif val:
                meta[key] = val.strip("'\"")
            else:
                meta[key] = []
        elif key and ln.strip().startswith("- "):
            if not isinstance(meta.get(key), list):
                meta[key] = []
            meta[key].append(ln.strip()[2:].strip().strip("'\""))
    rest = text[end + 4:]
    return meta, rest[1:] if rest.startswith("\n") else rest


KEY_ALIAS = {"제목": "title", "카테고리": "category", "본문": "body", "이미지": "images", "태그": "tags", "모드": "mode",
             "카테고리번호": "category_no"}


def load_post(path: Path) -> dict:
    """원고 파일 → {title, category, body, images, tags, mode, base_dir}."""
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
    else:
        data, body = _parse_front_matter(raw)
        data = {KEY_ALIAS.get(k, k): v for k, v in data.items()}
        if not data.get("title"):          # 머리말 없으면 첫 `# 제목` 줄을 제목으로
            lines = body.split("\n")
            for i, ln in enumerate(lines):
                if ln.strip():
                    if ln.lstrip().startswith("#"):
                        data["title"] = ln.lstrip("# ").strip()
                        body = "\n".join(lines[i + 1:])
                    break
        data["body"] = body
    data = {KEY_ALIAS.get(k, k): v for k, v in data.items()}
    if isinstance(data.get("body"), list):
        data["body"] = "\n".join(map(str, data["body"]))
    tags = [t.lstrip("#") for t in _split_list(data.get("tags"))]
    if not tags:                                   # 머리말 tags 가 없으면 본문 끝 `#해시태그` 줄에서 뽑는다
        body_lines = [x for x in str(data.get("body") or "").split("\n") if x.strip() and not x.strip().startswith("<!--")]
        for ln in reversed(body_lines):
            if HASHTAG_LINE_RE.match(ln):
                tags = re.findall(r"#([^\s#]+)", ln)
            break
    return {
        "title": str(data.get("title") or "").strip(),
        "category": str(data.get("category") or "").strip(),
        "body": str(data.get("body") or "").strip("\n"),
        "images": _split_list(data.get("images")),
        "tags": tags,
        "mode": str(data.get("mode") or "").strip().lower(),
        "category_no": str(data.get("category_no") or "").strip(),
        "base_dir": str(path.resolve().parent),
        "source": str(path),
    }


def resolve_image(p: str, base_dir: str) -> Path:
    q = Path(os.path.expandvars(p.strip()))
    return q if q.is_absolute() else Path(base_dir) / q


def build_blocks(post: dict) -> list[tuple[str, str]]:
    """본문 → [("text", 문단) | ("image", 절대경로) | ("link", URL)] 순서 목록."""
    blocks: list[tuple[str, str]] = []
    used: set[int] = set()
    buf: list[str] = []

    def flush():
        if buf:
            txt = clean_text("\n".join(buf)).strip("\n")     # #399: 주석·##·** 정제
            if txt.strip():
                blocks.append(("text", txt))
            buf.clear()

    body = COMMENT_RE.sub("", str(post.get("body") or ""))     # 여러 줄 주석 먼저 통째로 지운다
    from blog_table_image import is_table_line
    tbl: list[str] = []

    def flush_table():
        if not tbl:
            return
        flush()
        if len([x for x in tbl if x.strip()]) >= 2:     # 헤더+구분선/행 2줄 이상만 표로 본다
            from blog_table_image import table_to_png
            blocks.append(("image", str(table_to_png(tbl, Path(post["base_dir"]) / "_table_png"))))
        else:
            buf.extend(tbl)
        tbl.clear()

    for ln in body.split("\n"):
        if is_table_line(ln):
            tbl.append(ln)
            continue
        flush_table()
        m = IMG_MD_RE.match(ln)
        ph = IMG_PH_RE.match(ln)
        lk = LINK_PH_RE.match(ln)
        if lk:
            flush()
            blocks.append(("link", lk.group(1)))
        elif m:
            flush()
            blocks.append(("image", str(resolve_image(m.group(1), post["base_dir"]))))
        elif ph:
            flush()
            idx = int(ph.group(1))
            if 0 <= idx < len(post["images"]):
                used.add(idx)
                blocks.append(("image", str(resolve_image(post["images"][idx], post["base_dir"]))))
        else:
            buf.append(ln)
    flush_table()
    flush()
    placed = {Path(v).resolve() for k, v in blocks if k == "image"}   # ![]() 로 이미 넣은 파일
    for i, im in enumerate(post["images"]):
        if i not in used and resolve_image(im, post["base_dir"]).resolve() not in placed:
            blocks.append(("image", str(resolve_image(im, post["base_dir"]))))
    return blocks


def validate_post(post: dict) -> list[str]:
    errs = []
    if not post["title"]:
        errs.append("제목(title)이 비어 있음")
    if len(post["title"]) > TITLE_MAX:
        errs.append(f"제목이 {TITLE_MAX}자 초과")
    blocks = build_blocks(post)
    if not any(k == "text" for k, _ in blocks):
        errs.append("본문(body)이 비어 있음")
    for k, v in blocks:
        if k == "image":
            p = Path(v)
            if not p.is_file():
                errs.append(f"이미지 없음: {v}")
            elif p.suffix.lower() not in IMAGE_EXT:
                errs.append(f"지원하지 않는 이미지 형식: {p.name}")
    if len(post["tags"]) > TAG_MAX:
        errs.append(f"태그가 {TAG_MAX}개 초과")
    errs += asset_errors(post, blocks)
    # safe = approved_publish QA 의 콘텐츠 안전 표식(쿠팡 직링크 0). 발행 모드는 CLI(--publish/--draft)가 정한다.
    if post["mode"] and post["mode"] not in ("draft", "publish", "safe", "normal", "live"):   # normal = 파트너스 단축링크 포함 원고 표식, live = approved_publish 큐가 spec 에 찍는 표식
        errs.append(f"mode 는 draft/publish/safe/normal/live 만 가능: {post['mode']}")
    return errs


# --------------------------------------------------------------------- 프로필 찾기
def _is_chrome_user_data(d: Path) -> bool:
    return (d / "Local State").is_file() or (d / "Default" / "Network" / "Cookies").is_file() \
        or (d / "Default" / "Cookies").is_file()


def find_profile(explicit: str | None = None) -> Path | None:
    """네이버 로그인 세션이 든 크롬 user-data 폴더(또는 Playwright storage_state JSON)를 찾는다."""
    if explicit:
        p = Path(explicit)
        return p if p.exists() else None
    if os.environ.get("NAVER_PROFILE"):
        p = Path(os.environ["NAVER_PROFILE"])
        if p.exists():
            return p
    if not POINT_BOT.is_dir():
        return None
    named = ["chrome_naver_profile", "naver_profile", "chrome_profile", "chrome_user_data",
             "user_data", "profile", "profiles", "browser_profile", ".chrome", "chrome"]
    for n in named:
        d = POINT_BOT / n
        if d.is_dir() and _is_chrome_user_data(d):
            return d
    # 깊이 3 까지 크롬 프로필처럼 생긴 폴더 탐색
    for depth in ("*", "*/*", "*/*/*"):
        for d in sorted(POINT_BOT.glob(depth)):
            if d.is_dir() and "node_modules" not in d.parts and _is_chrome_user_data(d):
                return d
    # Playwright storage_state 쿠키 파일
    for pat in ("*naver*state*.json", "*storage*state*.json", "*naver*cookie*.json", "auth*.json"):
        for f in sorted(POINT_BOT.rglob(pat)):
            if "node_modules" not in f.parts:
                return f
    return None


def copy_profile(src: Path, dst: Path = PROFILE_COPY) -> Path:
    """잠긴 원본 대신 쓸 복사본. 캐시류는 빼고 로그인 쿠키·Local State 만 챙긴다."""
    skip = {"Cache", "Code Cache", "GPUCache", "Service Worker", "ShaderCache", "GrShaderCache",
            "Crashpad", "component_crx_cache", "optimization_guide_model_store", "Safe Browsing"}
    if dst.exists():
        shutil.rmtree(dst, ignore_errors=True)

    def ignore(_d, names):
        return [n for n in names if n in skip or n.startswith("Singleton") or n == "lockfile"]

    shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)
    return dst


# --------------------------------------------------------------------- 브라우저
LOCK_HINTS = ("ProcessSingleton", "already in use", "user data directory", "existing browser session",
              "기존 브라우저 세션")


def launch(pw, profile: Path, headless: bool, allow_copy: bool = True):
    """프로필 폴더는 프로세스 간 잠금(tools/profile_lock)으로 한 번에 하나만 연다. ctx.close() 때 풀린다."""
    if profile.is_file():
        return _launch_raw(pw, profile, headless, allow_copy)
    import atexit
    from tools import profile_lock
    profile_lock.acquire()
    try:
        for i in range(4):   # 앞 작업의 Chrome 이 프로필을 놓는 데 몇 초 걸린다 → 그 오류만 대기 후 재시도
            try:
                ctx, desc = _launch_raw(pw, profile, headless, allow_copy)
                break
            except Exception as e:  # noqa: BLE001
                if "has been closed" not in str(e) or i == 3:
                    raise
                time.sleep(4)
    except BaseException:
        profile_lock.release()
        raise
    state = {"done": False}

    def _release():
        if not state["done"]:
            state["done"] = True
            profile_lock.release()

    orig_close = ctx.close

    def _close(*a, **k):
        try:
            return orig_close(*a, **k)
        finally:
            _release()
    try:
        ctx.close = _close
    except Exception:  # noqa: BLE001  — 속성 대입이 막히면 프로세스 종료 시 해제
        pass
    atexit.register(_release)
    return ctx, desc


def _launch_raw(pw, profile: Path, headless: bool, allow_copy: bool = True):
    """(context, 실제_프로필_설명) 반환. JSON 이면 storage_state 로, 폴더면 persistent 로 연다."""
    common = dict(locale="ko-KR", viewport={"width": 1400, "height": 950})
    args = ["--disable-blink-features=AutomationControlled"]
    if profile.is_file():
        browser = pw.chromium.launch(channel="chrome", headless=headless, args=args,
                                     ignore_default_args=["--enable-automation"])
        return browser.new_context(storage_state=str(profile), **common), f"storage_state:{profile.name}"
    try:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=str(profile), channel="chrome", headless=headless, args=args,
            ignore_default_args=["--enable-automation"], **common)
        return ctx, str(profile)
    except Exception as e:
        msg = str(e)
        if not (allow_copy and any(h.lower() in msg.lower() for h in LOCK_HINTS)):
            raise
        log(f"원본 프로필이 사용 중 → 복사본으로 실행: {PROFILE_COPY}")
        cp = copy_profile(profile)
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=str(cp), channel="chrome", headless=headless, args=args,
            ignore_default_args=["--enable-automation"], **common)
        return ctx, f"{cp} (copy of {profile})"


def is_login_url(url: str) -> bool:
    u = (url or "").lower()
    return "nid.naver.com" in u or "nidlogin" in u or "/login" in u


def check_login(page) -> None:
    if is_login_url(page.url):
        raise NeedsLogin(f"네이버 로그인 화면으로 이동됨: {page.url.split('?')[0]}")


SEL = {
    "editor": [".se-content", "div.se-components-wrap", ".se-wrap"],
    "title": [".se-documentTitle .se-text-paragraph", ".se-title-text .se-text-paragraph",
              ".se-documentTitle [contenteditable='true']", ".se-placeholder.__se_placeholder.se-fs32"],
    "body": [".se-component.se-text .se-text-paragraph", ".se-section-text .se-text-paragraph",
             ".se-main-container .se-text-paragraph"],
    "image_btn": ["button.se-image-toolbar-button", "button[data-name='image']",
                  "button.se-toolbar-button-image", "button:has-text('사진')"],
    "save_btn": ["button[class*='save_btn']", "button:has-text('저장'):not(:has-text('임시'))",
                 "button:has-text('저장')"],
    "publish_btn": ["button[class*='publish_btn']", "button:has-text('발행')"],
}
POPUP_CLOSE = [
    ".se-popup-button-cancel",                 # "작성 중인 글이 있습니다" → 취소(새로 쓰기)
    ".se-help-panel-close-button",             # 도움말 패널
    "button.se-help-panel-close-button",
    "button[class*='close']:visible >> nth=0",
]


def editor_frame(page, timeout: float = 25.0):
    """스마트에디터 ONE 이 있는 프레임(구형 mainFrame iframe 또는 페이지 자체)."""
    end = time.time() + timeout
    while time.time() < end:
        check_login(page)
        for fr in [page.main_frame] + [f for f in page.frames if f != page.main_frame]:
            try:
                if fr.locator(", ".join(SEL["editor"])).count():
                    return fr
            except Exception:
                continue
        page.wait_for_timeout(500)
    check_login(page)
    return None


def first_visible(fr, selectors: list[str], timeout: float = 8.0):
    end = time.time() + timeout
    while True:
        for s in selectors:
            try:
                loc = fr.locator(s).first
                if loc.count() and loc.is_visible():
                    return loc
            except Exception:
                pass
        if time.time() > end:
            return None
        time.sleep(0.3)


def close_popups(fr) -> int:
    n = 0
    for s in POPUP_CLOSE[:3]:
        try:
            loc = fr.locator(s).first
            if loc.count() and loc.is_visible():
                loc.click(timeout=2000)
                n += 1
                time.sleep(0.4)
        except Exception:
            pass
    return n


def blog_id_of(url: str) -> str | None:
    m = re.search(r"blogId=([A-Za-z0-9_-]+)", url or "") or \
        re.search(r"blog\.naver\.com/([A-Za-z0-9_-]+)/(?:postwrite|\d+)", url or "")
    return m.group(1) if m else None


def open_write(page) -> object:
    page.goto(WRITE_URL, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2500)
    check_login(page)
    fr = editor_frame(page)
    if fr is None:
        raise PostError(f"스마트에디터 ONE 을 찾지 못함 (현재 주소 {page.url.split('?')[0]})")
    close_popups(fr)
    return fr


def validate_selectors(fr) -> dict:
    return {k: first_visible(fr, v, timeout=3.0) is not None for k, v in SEL.items()}


def shot(page, tag: str) -> str | None:
    try:
        SHOT_DIR.mkdir(parents=True, exist_ok=True)
        p = SHOT_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{tag}.png"
        page.screenshot(path=str(p))
        return str(p)
    except Exception:
        return None


# --------------------------------------------------------------------- 입력
def type_text(page, text: str) -> None:
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        if ln:
            page.keyboard.insert_text(ln)
        if i < len(lines) - 1:
            page.keyboard.press("Enter")
    page.wait_for_timeout(150)


def insert_image(page, fr, path: Path) -> None:
    """사진 업로드. 실패하면 같은 폴더의 `{이름}_640{확장자}`(작은 GIF 등)로 한 번 더 시도."""
    try:
        _insert_image(page, fr, path)
    except PostError:
        alt = path.with_name(f"{path.stem}_640{path.suffix}")
        if not alt.is_file():
            raise
        log(f"업로드 실패 → 작은 파일로 재시도: {alt.name}")
        page.keyboard.press("Escape")
        _insert_image(page, fr, alt)


def insert_link(page, fr, url: str) -> bool:
    """URL 을 붙여넣기(클립보드) → 스마트에디터가 링크 카드(oglink)를 만든다.
    카드가 안 생겨도 붙여넣은 URL 은 클릭 가능한 링크로 남는다. 카드 생성 여부 반환."""
    sel = ".se-component.se-oglink"
    before = fr.locator(sel).count()
    try:
        page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin="https://blog.naver.com")
    except Exception:
        pass
    page.evaluate("t => navigator.clipboard.writeText(t)", url)
    page.keyboard.press("Control+V")
    end = time.time() + 15
    while time.time() < end:
        if fr.locator(sel).count() > before:
            page.wait_for_timeout(800)
            go_end(page, fr)
            return True
        page.wait_for_timeout(500)
    log(f"링크 카드 미생성 → URL 텍스트 링크로 남김: {url}")
    page.keyboard.press("Enter")
    return False


def _insert_image(page, fr, path: Path) -> None:
    before = fr.locator(".se-component.se-image, .se-component.se-imageGroup").count()
    chooser = None
    for attempt in range(4):   # GIF 처리 직후엔 사진 버튼이 잠시 반응하지 않는다 → 재시도
        btn = first_visible(fr, SEL["image_btn"], timeout=8.0)
        if btn is None:
            raise PostError("사진 버튼을 찾지 못함")
        try:
            with page.expect_file_chooser(timeout=10000) as fc:
                btn.click()
            chooser = fc.value
            break
        except Exception:  # noqa: BLE001
            log(f"사진 창이 안 열림 → 재시도 {attempt + 1}/3")
            page.keyboard.press("Escape")
            page.wait_for_timeout(3000)
            go_end(page, fr)
    if chooser is None:
        raise PostError(f"사진 선택 창이 열리지 않음: {path.name}")
    chooser.set_files(str(path))
    end = time.time() + 90
    while time.time() < end:
        if fr.locator(".se-component.se-image, .se-component.se-imageGroup").count() > before:
            break
        page.wait_for_timeout(500)
    else:
        raise PostError(f"이미지 업로드가 끝나지 않음: {path.name}")
    page.wait_for_timeout(1200)
    go_end(page, fr)


def editor_layout(fr) -> list[str]:
    """검수용: 본문 컴포넌트 순서 요약 ['text:첫 20자', 'image', 'oglink', ...]."""
    try:
        return fr.evaluate("""() => [...document.querySelectorAll('.se-component:not(.se-documentTitle)')].map(e => {
            const k = (e.className.match(/se-component (se-[a-zA-Z]+)/) || [,'?'])[1].replace('se-', '');
            return k === 'text' ? 'text:' + e.innerText.trim().slice(0, 20) : k; })""")
    except Exception:
        return []


def go_end(page, fr) -> None:
    """커서를 문서 맨 끝 문단 끝으로 (이미지·링크 카드 뒤 순서가 섞이지 않게)."""
    for s in ("button.se-help-panel-close-button", ".se-sidebar-close-button", "button[class*='sidebar'][class*='close']"):
        try:
            b = fr.locator(s).first
            if b.count() and b.is_visible():
                b.click(timeout=1500)
        except Exception:
            pass
    comps = fr.locator(".se-component:not(.se-documentTitle)")
    last = comps.last if comps.count() else None
    if last is None or "se-text" not in (last.get_attribute("class") or ""):
        # 끝이 이미지·카드면 그 컴포넌트를 선택한 뒤 아래 화살표/Enter 로 새 문단을 만든다
        if last is not None:
            last.click()
            page.keyboard.press("ArrowDown")
            page.wait_for_timeout(300)
        comps = fr.locator(".se-component:not(.se-documentTitle)")
        last = comps.last
    para = last.locator(".se-text-paragraph").last
    if para.count():
        para.scroll_into_view_if_needed()
        para.click()
    page.keyboard.press("Control+End")
    page.keyboard.press("End")
    page.wait_for_timeout(200)


def fill_post(page, fr, post: dict) -> int:
    title = first_visible(fr, SEL["title"], timeout=10.0)
    if title is None:
        raise PostError("제목 칸을 찾지 못함")
    title.click()
    page.keyboard.insert_text(post["title"])
    body = first_visible(fr, SEL["body"], timeout=10.0)
    if body is None:
        raise PostError("본문 칸을 찾지 못함")
    body.click()
    n_img = 0
    post["_links"] = {"cards": 0, "text_only": 0}
    blocks = build_blocks(post)
    for i, (kind, val) in enumerate(blocks):
        if kind == "text":
            type_text(page, val)
            if i < len(blocks) - 1:
                page.keyboard.press("Enter")
        elif kind == "link":
            ok = insert_link(page, fr, val)
            post["_links"]["cards" if ok else "text_only"] += 1
        else:
            insert_image(page, fr, Path(val))   # 끝나면 커서는 맨 끝 빈 문단
            n_img += 1
    return n_img


def save_draft(page, fr) -> None:
    btn = first_visible(fr, SEL["save_btn"], timeout=8.0)
    if btn is None:
        raise PostError("저장 버튼을 찾지 못함")
    btn.click()
    page.wait_for_timeout(2500)


def pick_category(fr, category: str, category_no: str = "") -> bool:
    """category_no(블로그 categoryNo)가 있으면 그 번호로, 없으면 이름으로 고른다."""
    if not category and not category_no:
        return False
    # 툴바 글꼴 드롭다운(selectbox_button)을 잘못 잡지 않도록 발행 레이어 안쪽을 먼저 찾는다 (22:56 rc=1 사고)
    dd_sels = ["[class*='layer_popup'] button[class*='selectbox_button']",
               "div[class*='option_category'] button", "button[aria-label*='카테고리']",
               "button[class*='selectbox_button']"]
    sels = [f"[data-testid='categoryBtn_{category_no}'] + label",
            f"label:has([data-testid='categoryItemText_{category_no}'])"] if category_no else []
    if category:
        sels += [f"label:has-text('{category}')", f"span[class*='text']:text-is('{category}')",
                 f"li:has-text('{category}')", f"[role='option']:has-text('{category}')",
                 f"text='{category}'"]
    for _ in range(2):              # 첫 클릭이 토글로 닫히는 경우 1회 재시도
        dd = first_visible(fr, dd_sels, timeout=4.0)
        if dd is None:
            return False
        dd.click()
        time.sleep(0.6)
        opt = first_visible(fr, sels, timeout=3.0)
        if opt is not None:
            opt.click()
            time.sleep(0.4)
            return True
    return False


def add_tags(page, fr, tags: list[str]) -> int:
    box = first_visible(fr, ["#tag-input", "input[class*='tag_input']", "input[placeholder*='태그']"], timeout=4.0)
    if box is None:
        return 0
    n = 0
    for t in tags[:TAG_MAX]:
        box.click()
        page.keyboard.insert_text(t)
        time.sleep(0.3)             # 입력 반영 전에 Enter 가 먹히면 태그가 이어붙는다(23:08 사고)
        page.keyboard.press("Enter")
        n += 1
        time.sleep(0.5)
    return n


LOADING_SEL = "[class*='loading']:visible, [class*='progress']:visible, [class*='uploading']:visible"


def wait_media_ready(page, fr, limit: float = 90.0) -> float:
    """GIF→동영상 변환·사진 업로드 표시가 사라질 때까지 기다린다 (변환 중 발행하면 무시됨). 기다린 초 반환."""
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            if fr.locator(LOADING_SEL).count() == 0:
                break
        except Exception:
            break
        page.wait_for_timeout(1000)
    page.wait_for_timeout(1500)
    return round(time.time() - t0, 1)


def visible_notices(fr) -> list[str]:
    """발행이 안 될 때 화면에 뜬 안내·토스트 문구 수집 (리포트용)."""
    try:
        return fr.evaluate("""() => [...document.querySelectorAll(
            "[class*='toast'], [class*='alert'], [class*='popup'], [role='alert'], [role='dialog']")]
            .filter(e => e.offsetParent !== null).map(e => e.innerText.trim()).filter(t => t).slice(0, 5)""")
    except Exception:
        return []


def parse_schedule(v: str, now: datetime | None = None) -> datetime:
    """'HH:MM'(오늘) 또는 'YYYY-MM-DD HH:MM'. 네이버 예약은 10분 단위·미래 시각만."""
    now = now or datetime.now()
    v = v.strip()
    if re.fullmatch(r"\d{1,2}:\d{2}", v):
        v = f"{now:%Y-%m-%d} {v}"
    at = datetime.strptime(v, "%Y-%m-%d %H:%M")
    if at.minute % 10:
        raise ValueError("예약 시각은 10분 단위여야 함")
    if at <= now:
        raise ValueError(f"예약 시각이 이미 지남: {at:%Y-%m-%d %H:%M}")
    return at


def set_schedule(fr, at: datetime) -> None:
    """발행 레이어에서 '예약' 을 고른다. 화면 값이 다르면 PostError (즉시 발행 방지)."""
    fr.locator("label[for='radio_time2']").first.click()
    time.sleep(0.8)
    hour = fr.locator("select[title*='예약 발행 시간']").first
    minute = fr.locator("select[title*='예약 발행 분']").first
    hour.select_option(f"{at.hour:02d}")
    minute.select_option(f"{at.minute:02d}")
    time.sleep(0.5)
    shown = fr.locator("input[class*='input_date']").first.input_value()
    got = [int(x) for x in re.findall(r"\d+", shown)]
    if (not fr.locator("#radio_time2").is_checked() or got != [at.year, at.month, at.day]   # 날짜 바꾸기는 미지원
            or hour.input_value() != f"{at.hour:02d}" or minute.input_value() != f"{at.minute:02d}"):
        raise PostError(f"예약 시각 설정 실패 (화면 날짜 {shown}) → 발행하지 않음")


def is_reserved(page, title: str, at: datetime) -> bool:
    """글쓰기 창의 '예약 발행 N건' 목록에 제목·시각이 있는지 확인."""
    fr = open_write(page)
    btn = first_visible(fr, ["button[class*='reserve_btn']"], timeout=8.0)
    if btn is None:
        return False
    btn.click()
    page.wait_for_timeout(2500)
    when = f"{at:%Y.%m.%d %H:%M}"
    return any(title in t and when in t
               for t in fr.locator("li:has(#post_delete_button)").all_inner_texts())


def publish(page, fr, post: dict, attempts: int = 3, schedule: datetime | None = None) -> dict:
    dialogs: list[str] = []

    def _on_dialog(d):
        dialogs.append(d.message)
        try:
            d.accept()
        except Exception:
            pass
    page.on("dialog", _on_dialog)
    waited = wait_media_ready(page, fr)
    cat_ok, opts, n_tags, url, notices = False, {}, 0, None, []
    if schedule:
        attempts = 1          # 예약은 주소가 안 바뀔 수 있어 재시도하면 중복 예약된다
    for attempt in range(1, attempts + 1):
        btn = first_visible(fr, SEL["publish_btn"], timeout=8.0)
        if btn is None:
            raise PostError("발행 버튼을 찾지 못함")
        btn.click()
        page.wait_for_timeout(1500)
        cat_ok = pick_category(fr, post["category"], post.get("category_no", "")) or cat_ok
        opts = ensure_public_search(fr)
        if post.get("notice") and not schedule:
            opts.update(ensure_notice(page, fr))
        if n_tags == 0:
            n_tags = add_tags(page, fr, post["tags"])
        confirm = first_visible(fr, ["button[class*='confirm_btn']", "div[class*='layer_btn'] button:has-text('발행')",
                                     "div[class*='layer_popup'] button:has-text('발행')"], timeout=8.0)
        if confirm is None:
            raise PostError("발행 확인 버튼을 찾지 못함")
        if post["category"] and not cat_ok:
            raise PostError("카테고리를 고르지 못함 → 발행하지 않음")
        if post["tags"] and n_tags == 0:
            raise PostError("태그를 입력하지 못함 → 발행하지 않음")
        if schedule:
            set_schedule(fr, schedule)
            shot(page, "schedule_layer")
        confirm.click()
        if schedule:
            try:                                   # 레이어가 닫힐 때까지 (바로 창을 닫으면 요청이 끊긴다)
                confirm.wait_for(state="hidden", timeout=40000)
            except Exception:
                pass
            page.wait_for_timeout(8000)
            notices = visible_notices(fr)
            shot(page, "schedule_clicked")
            return {"reserved": is_reserved(page, post["title"], schedule),"category_set": cat_ok, "tags_added": n_tags, "url": None, **opts,
                    "scheduled_at": f"{schedule:%Y-%m-%d %H:%M}", "after_url": page.url.split("?")[0],
                    "links": post.get("_links"), "publish_attempts": 1, "media_wait_sec": waited,
                    "notices": visible_notices(fr), "dialogs": dialogs}
        end = time.time() + 40
        while time.time() < end:
            page.wait_for_timeout(1000)
            if re.search(r"(logNo=\d+|blog\.naver\.com/[^/]+/\d+)", page.url):
                url = page.url
                break
        if url:
            break
        notices = visible_notices(fr)
        log(f"발행 후 주소가 안 바뀜 (시도 {attempt}/{attempts}) 안내={notices} 대화상자={dialogs}")
        shot(page, f"publish_retry{attempt}")
        page.keyboard.press("Escape")
        waited += wait_media_ready(page, fr, 60.0)
    return {"category_set": cat_ok, "tags_added": n_tags, "url": url, **opts,
            "links": post.get("_links"), "publish_attempts": attempt, "media_wait_sec": waited,
            "notices": notices, "dialogs": dialogs}


def ensure_public_search(fr) -> dict:
    """발행 레이어에서 전체공개·검색허용을 켠다."""
    out = {}
    for key, sel in (("open_public", "#open_public"), ("search_allowed", "#publish-option-search")):
        try:
            box = fr.locator(sel).first
            if box.count() and not box.is_checked():
                fr.locator(f"label[for='{sel[1:]}']").first.click()
                time.sleep(0.3)
            out[key] = bool(box.count() and box.is_checked())
        except Exception:
            out[key] = None
    return out


def ensure_notice(page, fr) -> dict:
    """발행 레이어의 '공지사항으로 등록' 체크 (--notice 일 때만). 실패해도 발행은 막지 않는다."""
    out = {"notice_set": False, "method": "B-failed", "notice_warning": None}
    try:
        lab = fr.locator("label:has-text('공지사항으로 등록')").first
        if not lab.count():
            lab = fr.locator("text=공지사항으로 등록").first
        DUMP_DIR = SHOT_DIR
        DUMP_DIR.mkdir(parents=True, exist_ok=True)
        try:
            html = fr.locator("div[class*='layer_popup']").first.evaluate("e => e.outerHTML")
        except Exception:
            html = fr.content()
        (DUMP_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_publish_layer.html").write_text(html, encoding="utf-8")
        if not lab.count():
            return out
        box = None
        fid = lab.get_attribute("for")
        if fid:
            box = fr.locator(f"[id='{fid}']").first
        if box is None or not box.count():
            box = lab.locator("xpath=preceding-sibling::input[@type='checkbox'] | .//input[@type='checkbox']").first
        if not box.count():
            return out
        if not box.is_checked():
            lab.click()
            time.sleep(0.5)
        shot(page, "notice_checked")
        if box.is_checked():
            out.update(notice_set=True, method="B")
        out["notice_warning"] = [t for t in visible_notices(fr) if "공지" in t] or None
    except Exception as e:  # noqa: BLE001
        out["notice_error"] = f"{type(e).__name__}: {e}"
    return out


# --------------------------------------------------------------------- 글 삭제 (#399)
LIST_URL = "https://blog.naver.com/PostList.naver?blogId={blog}&categoryNo=0&from=postList&currentPage={page}"
LOGOUT_MSG = "삭제되었거나 존재하지 않는 글"


def parse_log_no(v: str) -> str:
    """URL·`logNo=…`·숫자 문자열에서 글 번호만 뽑는다."""
    m = re.search(r"(\d{6,})", str(v or ""))
    return m.group(1) if m else ""


def post_alive(log_no: str, opener=urllib.request.urlopen, blog_id: str = "ohjooyoul", timeout: int = 15):
    """-> True 살아 있음 · False 없음(404) · None 판정 불가.

    m.blog 는 글 본문을 그대로 주므로 404 여부가 곧 삭제 여부다(2026-12-17 실측:
    살아 있는 글 200·54KB, 없는 글 404).
    """
    url = f"https://m.blog.naver.com/{blog_id}/{log_no}"
    try:
        with opener(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=timeout) as r:
            return 200 <= int(getattr(r, "status", 200)) < 300
    except urllib.error.HTTPError as e:
        return False if e.code == 404 else None
    except Exception:  # noqa: BLE001
        return None


def verify_published_url(url: str, opener=urllib.request.urlopen, tries: int = 3, wait: float = 3.0,
                         sleep=time.sleep) -> bool | None:
    """발행 후 URL 을 실제 GET 해 본다. True 살아 있음 · False 404 · None 판정 불가."""
    log_no, res = parse_log_no(url), None
    if not log_no:
        return None
    m = re.search(r"blog\.naver\.com/([^/?#]+)/\d+", url or "")
    for i in range(tries):
        res = post_alive(log_no, opener=opener, blog_id=m.group(1) if m else "ohjooyoul")
        if res:
            return True
        if i < tries - 1:
            sleep(wait)
    return res


FAILURES_LOG = ROOT / "state" / "approved_publish" / "failures.jsonl"


def record_failure(rep: dict, path: Path | None = None) -> None:
    """실패·미확인 결과를 failures.jsonl 한 줄로 남긴다(스샷 경로 포함). 쓰기 실패는 무시."""
    try:
        p = Path(path or FAILURES_LOG)
        p.parent.mkdir(parents=True, exist_ok=True)
        line = {"id": f"naver_blog_{rep.get('mode')}", "cause": f"{rep.get('status')}: {str(rep.get('error') or '')[:250]}",
                "screenshot": rep.get("screenshot"), "at": datetime.now().isoformat(timespec="seconds")}
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError:
        pass


def open_post_list(page, blog_id: str, page_no: int = 1):
    """내 글 목록으로 이동해 목록이 들어 있는 frame 을 돌려준다."""
    page.goto(LIST_URL.format(blog=blog_id, page=page_no), wait_until="domcontentloaded")
    page.wait_for_timeout(2500)
    for f in page.frames:
        try:
            if f.locator(f'a[href*="/{blog_id}/"]').count() or f.locator('a[href*="logNo="]').count():
                return f
        except Exception:  # noqa: BLE001
            continue
    return page


ACTION_WORDS = re.compile(r"^(수정|삭제|댓글|공감|복사|이동|비공개|전체공개|공개|주소복사|스크랩|신고|확인|취소)$")


def _texts_in(scope, sel: str = "a", limit: int = 20) -> list[str]:
    out = []
    try:
        for el in scope.locator(sel).all()[:limit]:
            try:
                t = re.sub(r"\s+", " ", el.inner_text() or "").strip()
            except Exception:  # noqa: BLE001
                continue
            if len(t) >= 6 and not ACTION_WORDS.match(t):
                out.append(t)
    except Exception:  # noqa: BLE001
        pass
    return out


def row_title(row, anchor=None) -> str:
    """행에서 글 제목을 고른다. '수정'·'삭제' 같은 버튼 글자가 아니라 가장 긴 링크 글자를 제목으로 본다."""
    cands = []
    for scope in (row, anchor):
        if scope is None:
            continue
        cands += _texts_in(scope)
        cands += _texts_in(scope, "strong, [class*='tit'], [class*='subject'], [class*='title']")
    if not cands:
        return ""
    return max(cands, key=len)[:120]


def find_post_row(fr, log_no: str):
    """목록에서 그 글의 링크 요소와, 있으면 행 컨테이너를 찾는다.

    같은 logNo 로 '수정'·'삭제' 링크도 걸리므로, **글 제목이 가장 길게 읽히는 앵커**를 고른다.
    """
    anchors = []
    for sel in (f'a[href*="{log_no}"]', f'a[href*="logNo={log_no}"]'):
        try:
            loc = fr.locator(sel)
            for i in range(min(loc.count(), 8)):
                anchors.append(loc.nth(i))
        except Exception:  # noqa: BLE001
            continue
    best = None
    for a in anchors:
        row = None
        for anc in ('xpath=ancestor::li[1]', 'xpath=ancestor::tr[1]',
                    'xpath=ancestor::div[contains(@class,"item")][1]'):
            try:
                cand = a.locator(anc).first
                if cand.count():
                    row = cand
                    break
            except Exception:  # noqa: BLE001
                continue
        title = row_title(row, a)
        if best is None or len(title) > len(best[2]):
            best = (a, row, title)
    if best is None:
        return None, None
    return best[0], best[1]


DELETE_SELECTORS = ("button:has-text('삭제')", "a:has-text('삭제')", "[class*='delete']:has-text('삭제')",
                    "button[title*='삭제']", "a[title*='삭제']", "[role='menuitem']:has-text('삭제')")
CLOSE_SELECTORS = ("button:has-text('닫기')", "[class*='close']:visible", "button[aria-label*='닫기']",
                   ".se-help-panel-close-button", "button[class*='today']:has-text('닫기')")


def find_delete_button(scope):
    for sel in DELETE_SELECTORS:
        try:
            loc = scope.locator(sel)
            if loc.count():
                for i in range(min(loc.count(), 4)):
                    el = loc.nth(i)
                    try:
                        if el.is_visible():
                            return el
                    except Exception:  # noqa: BLE001
                        continue
        except Exception:  # noqa: BLE001
            continue
    return None


def click_any(page, el, *, tag: str = "", timeout: int = 4000) -> str:
    """클릭이 막히는 화면(오버레이·애니메이션)에서도 눌리도록 3단으로 시도한다. -> 사용한 방법."""
    try:
        el.scroll_into_view_if_needed(timeout=2000)
    except Exception:  # noqa: BLE001
        pass
    for how, fn in (("click", lambda: el.click(timeout=timeout)),
                    ("force", lambda: el.click(force=True, timeout=timeout)),
                    ("dispatch", lambda: el.dispatch_event("click"))):
        try:
            fn()
            log(f"{tag} 삭제 클릭 방법={how}")
            return how
        except Exception as e:  # noqa: BLE001
            log(f"{tag} 삭제 클릭 {how} 실패: {type(e).__name__}")
    return ""


def close_overlays(page, fr=None) -> int:
    """목록 위에 뜬 팝업(마이 블로그 리포트 등)을 닫는다. 못 닫아도 계속한다."""
    n = 0
    scopes = [page] + ([fr] if fr is not None else [])
    for scope in scopes:
        for sel in CLOSE_SELECTORS:
            try:
                loc = scope.locator(sel)
                for i in range(min(loc.count(), 3)):
                    el = loc.nth(i)
                    try:
                        if el.is_visible():
                            el.click(timeout=1500)
                            n += 1
                            page.wait_for_timeout(300)
                    except Exception:  # noqa: BLE001
                        continue
            except Exception:  # noqa: BLE001
                continue
    return n


def delete_posts(page, blog_id: str, log_nos: list[str], *, dry: bool = False, expect_title: str = "",
                 sleeper=time.sleep) -> dict:
    """목록에서 글을 지우고 실제로 사라졌는지 확인한다. 오삭제 방지를 위해 제목 확인을 먼저 한다."""
    items: list[dict] = []
    dialogs: list[str] = []

    def _on_dialog(d):
        dialogs.append(d.message)
        try:
            d.accept()
        except Exception:  # noqa: BLE001
            pass
    page.on("dialog", _on_dialog)
    fr = open_post_list(page, blog_id)
    closed = close_overlays(page, fr)
    for log_no in log_nos:
        it = {"log_no": log_no, "status": "row_not_found", "title": "", "dialog": "", "alive_before": None, "alive_after": None}
        it["alive_before"] = post_alive(log_no, blog_id=blog_id)
        if it["alive_before"] is False:
            it["status"] = "already_gone"
            items.append(it)
            continue
        a, row = find_post_row(fr, log_no)
        if a is None:
            fr = open_post_list(page, blog_id, 2)
            a, row = find_post_row(fr, log_no)
        if a is None:
            items.append(it)
            continue
        it["title"] = row_title(row, a)
        row_text = ""
        if row is not None:
            try:
                row_text = re.sub(r"\s+", " ", row.inner_text() or "")
            except Exception:  # noqa: BLE001
                row_text = ""
        if expect_title and (expect_title not in it["title"]) and (expect_title not in row_text):
            it["row_text"] = row_text[:120]
            it["status"] = "title_mismatch"
            items.append(it)
            continue
        if dry:
            it["status"] = "located"
            items.append(it)
            continue
        btn = find_delete_button(row if row is not None else a.locator("xpath=ancestor::*[1]").first)
        if btn is None:
            it["status"] = "delete_button_missing"
            items.append(it)
            continue
        how = click_any(page, btn, tag=log_no)
        it["click"] = how
        if not how:
            shot(page, f"delete_clickfail_{log_no}")
            it["status"] = "click_failed"
            items.append(it)
            continue
        for _ in range(10):                      # 확인 다이얼로그(자동 수락)까지 최대 5초
            if dialogs:
                break
            page.wait_for_timeout(500)
        it["dialog"] = dialogs[-1] if dialogs else ""
        page.wait_for_timeout(1500)
        for _ in range(3):
            alive = post_alive(log_no, blog_id=blog_id)
            if alive is False:
                break
            sleeper(10)
        it["alive_after"] = post_alive(log_no, blog_id=blog_id)
        it["status"] = "deleted" if it["alive_after"] is False else (
            "verify_unknown" if it["alive_after"] is None else "still_alive")
        items.append(it)
        fr = open_post_list(page, blog_id)
    return {"ok": all(x["status"] in ("deleted", "already_gone") for x in items), "items": items, "dialogs": dialogs,
            "list_url": LIST_URL.format(blog=blog_id, page=1)}


# --------------------------------------------------------------------- 리포트
def write_report(data: dict, name: str = REPORT_NAME, to_drive: bool = True) -> Path:
    yu.REPORT_DIR.mkdir(parents=True, exist_ok=True)
    data = {"tool": "naver_blog_poster", "finished_at": datetime.now().isoformat(timespec="seconds"), **data}
    p = yu.REPORT_DIR / name
    tmp = p.with_name(p.name + ".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    log(f"리포트 저장: {p}")
    if to_drive:
        d = yu.find_drive_rendered()
        if d is None:
            log("구글 드라이브 shorts-queue 폴더를 못 찾아 드라이브 업로드는 건너뜀")
        else:
            try:
                t = d / (p.name + ".part")
                shutil.copy2(p, t)
                os.replace(t, d / p.name)
                log(f"드라이브 업로드: {d / p.name}")
                data["drive_report"] = str(d / p.name)
            except OSError as e:
                log(f"드라이브 복사 실패: {e}")
    return p


def find_blog_drafts(create: bool = True) -> Path | None:
    d = yu.find_drive_rendered()
    if d is None:
        return None
    q = d.parent / "blog_drafts"
    if create:
        for sub in (q, q / "done", q / "failed"):
            sub.mkdir(parents=True, exist_ok=True)
    return q if q.is_dir() else None


# --------------------------------------------------------------------- 실행
def _blog_anti_ai_warn(rep: dict, post: dict, mode: str) -> None:
    """#238 발행 전 AI 말투 경고만 — 발행을 막지 않는다."""
    try:
        from ai_gateway.anti_ai_check import OUT, check
        body = "\n".join(t for k, t in build_blocks(post) if k == "text")
        r = check(body, channel="blog")
        rules = sorted({i["rule"] for i in r["issues"]})
        rep["anti_ai"] = {k: r[k] for k in ("verdict", "score", "errors", "warnings")}
        OUT.mkdir(parents=True, exist_ok=True)
        row = {"ts": datetime.now().isoformat(timespec="seconds"), "title": post.get("title"), "mode": mode,
               **rep["anti_ai"], "rules": rules}
        with (OUT / f"blog_warn_{datetime.now():%Y%m%d}.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception as e:
        log(f"anti_ai 경고 생략: {e}")


def content_gate(rep: dict, post: dict) -> list[str]:
    """발행 전 QA — 이미지·링크·태그가 하나라도 0이면 사유를 돌려준다(224531676289 사고 재발 방지).
    2026-12-27 주열님 지시: 순수 정보글(safe)은 쿠팡 링크 0 허용(이미지·태그 ≥1 은 유지)."""
    errs = []
    if (rep.get("images_inserted") or 0) < 1:
        errs.append("QA FAIL: 삽입된 이미지 0개 (images_inserted=0)")
    lk = rep.get("links") or {}
    if post.get("mode") != "safe" and (lk.get("cards", 0) + lk.get("text_only", 0)) < 1:
        errs.append("QA FAIL: 쿠팡 링크 0개 (links=0)")
    if len(post.get("tags") or []) < 1:
        errs.append("QA FAIL: 태그 0개 (tags=0)")
    return errs


def run_one(pw, profile: Path, post: dict | None, mode: str, headless: bool,
            schedule: datetime | None = None, attempts: int = 3) -> dict:
    """mode: dry-run | draft | publish. 리포트용 dict 반환 (예외는 status 로 변환)."""
    rep = {"ok": False, "mode": mode, "status": "error", "profile": None, "write_url": None,
           "blog_id": None, "selectors": None, "post": None, "url": None, "error": None, "screenshot": None}
    if post:
        rep["post"] = {"title": post["title"], "category": post["category"], "tags": post["tags"],
                       "source": post.get("source"),
                       "blocks": [k for k, _ in build_blocks(post)]}
    ctx = page = None
    try:
        ctx, rep["profile"] = launch(pw, profile, headless)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        fr = open_write(page)
        rep["write_url"] = page.url.split("#")[0]
        rep["blog_id"] = blog_id_of(page.url) or blog_id_of(fr.url)
        rep["selectors"] = validate_selectors(fr)
        if mode == "dry-run":
            missing = [k for k in ("editor", "title", "body") if not rep["selectors"][k]]
            rep["ok"] = not missing
            rep["status"] = "logged_in_editor_ready" if not missing else "editor_incomplete"
            if missing:
                rep["error"] = f"화면에서 못 찾은 요소: {missing}"
        else:
            rep["images_inserted"] = fill_post(page, fr, post)
            rep["links"] = post.get("_links")
            rep["layout"] = editor_layout(fr)
            qa_errs = content_gate(rep, post)
            if qa_errs:
                rep.update(ok=False, status="qa_fail", error="; ".join(qa_errs))
                log(rep["error"])
                return rep
            if mode == "draft":
                save_draft(page, fr)
                rep["status"] = "draft_saved"
            else:
                _blog_anti_ai_warn(rep, post, mode)
                rep.update(publish(page, fr, post, attempts=attempts, schedule=schedule))
                rep["status"] = "scheduled" if schedule else "published" if rep.get("url") else "publish_clicked"
                if rep.get("url") and not schedule:
                    rep["url_alive"] = verify_published_url(rep["url"])
                    if rep["url_alive"] is False:
                        rep.update(status="published_url_dead", error="발행 URL GET 404 — 실제 공개 확인 실패")
                    elif rep["url_alive"] is None:
                        log("발행 URL GET 판정 불가(네트워크/비정상 응답) — 미확인으로 보고")
            rep["ok"] = rep["status"] != "published_url_dead"
            if schedule and not rep.get("reserved"):
                rep.update(ok=False, status="schedule_unconfirmed", error="예약 목록에서 글을 찾지 못함")
    except NeedsLogin as e:
        rep["status"], rep["error"] = "needs_login", str(e)
        log(f"로그인 필요 — 재시도하지 않음: {e}")
    except Exception as e:  # noqa: BLE001
        rep["error"] = f"{type(e).__name__}: {e}"
        log(f"실패: {rep['error']}")
    finally:
        if page is not None:
            rep["screenshot"] = shot(page, rep["status"])
        if not rep["ok"]:
            record_failure(rep)
        if ctx is not None:
            try:
                ctx.close()
            except Exception:
                pass
    return rep


def exit_code(rep: dict) -> int:
    return EXIT_OK if rep["ok"] else EXIT_LOGIN if rep["status"] == "needs_login" else EXIT_FAIL


def _sync_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise SystemExit("playwright 미설치: pip install playwright") from e
    return sync_playwright


def resolve_profile_or_report(args) -> Path | None:
    prof = find_profile(args.profile)
    if prof is None:
        rep = {"ok": False, "mode": "dry-run" if args.dry_run else "?", "status": "profile_not_found",
               "error": f"네이버 로그인 프로필을 못 찾음 (--profile 또는 NAVER_PROFILE 지정, 탐색 위치 {POINT_BOT})"}
        write_report(rep, to_drive=not args.no_drive)
        log(rep["error"])
    return prof


def cmd_single(args) -> int:
    post = None
    mode = "dry-run" if args.dry_run else "publish" if args.publish else "draft"
    if args.post:
        post = load_post(Path(args.post))
        if not args.publish and not args.draft and post["mode"] in ("draft", "publish") and not args.dry_run:
            mode = post["mode"]
        post["notice"] = bool(getattr(args, "notice", False))
        errs = validate_post(post)
        if errs:
            rep = {"ok": False, "mode": mode, "status": "invalid_post", "error": errs, "post": post["title"]}
            write_report(rep, to_drive=not args.no_drive)
            log(f"원고 오류: {errs}")
            return EXIT_FAIL
    elif mode != "dry-run":
        log("--post 원고가 필요함 (또는 --dry-run / --watch)")
        return EXIT_FAIL
    prof = resolve_profile_or_report(args)
    if prof is None:
        return EXIT_FAIL
    schedule = None
    if args.schedule:
        if mode != "publish":
            log("--schedule 은 --publish 와 함께만 사용")
            return EXIT_FAIL
        schedule = parse_schedule(args.schedule)
    with _sync_playwright()() as pw:
        rep = run_one(pw, prof, post, mode, args.headless, schedule, attempts=args.attempts)
    write_report(rep, to_drive=not args.no_drive)
    print(json.dumps({k: rep.get(k) for k in ("ok", "status", "blog_id", "url", "error")}, ensure_ascii=False))
    return exit_code(rep)


def cmd_watch(args) -> int:
    q = Path(args.queue) if args.queue else find_blog_drafts()
    if q is None:
        log("드라이브 shorts-queue 폴더를 못 찾음 (--queue 로 blog_drafts 경로 지정)")
        return EXIT_FAIL
    for sub in ("done", "failed"):
        (q / sub).mkdir(parents=True, exist_ok=True)
    log(f"감시 폴더: {q}")
    prof = resolve_profile_or_report(args)
    if prof is None:
        return EXIT_FAIL
    last = EXIT_OK
    while True:
        files = sorted(f for f in q.iterdir() if f.is_file() and f.suffix.lower() in DRAFT_EXT
                       and not f.name.startswith(("~", ".")))
        for f in files:
            log(f"원고 처리: {f.name}")
            try:
                post = load_post(f)
                errs = validate_post(post)
            except Exception as e:  # noqa: BLE001
                post, errs = None, [f"원고 읽기 실패: {e}"]
            mode = "publish" if args.publish else "draft" if args.draft else (
                post["mode"] if post and post["mode"] in ("draft", "publish") else "draft")
            if errs:
                rep = {"ok": False, "mode": mode, "status": "invalid_post", "error": errs}
            else:
                with _sync_playwright()() as pw:
                    rep = run_one(pw, prof, post, mode, args.headless, attempts=args.attempts)
            rep["draft_file"] = f.name
            write_report(rep, name=f"{f.stem}_blog_report.json", to_drive=not args.no_drive)
            last = exit_code(rep)
            dest = q / ("done" if rep["ok"] else "failed") / f.name
            try:
                os.replace(f, dest)
            except OSError as e:
                log(f"원고 이동 실패: {e}")
            if last == EXIT_LOGIN:
                log("로그인이 풀려 감시를 멈춤 (needs_login)")
                return EXIT_LOGIN
        if args.once:
            return last
        time.sleep(args.interval)


class PosterParser(argparse.ArgumentParser):
    """#399: --delete 와 --post 는 한 실행에서 같이 쓸 수 없다(삭제 중 원고 발행 사고 방지)."""

    def parse_args(self, args=None, namespace=None):
        ns = super().parse_args(args, namespace)
        if getattr(ns, "delete", None) and getattr(ns, "post", None):
            self.error("--delete 는 --post 와 함께 쓸 수 없습니다")
        return ns


def build_parser() -> argparse.ArgumentParser:
    ap = PosterParser(description="집 PC 네이버 블로그 자동 업로더 (스마트에디터 ONE)")
    ap.add_argument("--post", help="원고 파일 (.json / .md / .txt)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--draft", action="store_true", help="임시저장 (기본)")
    g.add_argument("--publish", action="store_true", help="발행")
    g.add_argument("--dry-run", action="store_true", help="로그인·글쓰기 창 진입·화면 요소 확인만")
    ap.add_argument("--schedule", help="--publish 예약 발행 시각 'HH:MM' 또는 'YYYY-MM-DD HH:MM' (10분 단위, 당일)")
    ap.add_argument("--watch", action="store_true", help="드라이브 shorts-queue/blog_drafts/ 감시")
    ap.add_argument("--once", action="store_true", help="--watch 를 한 번만 돌고 끝냄")
    ap.add_argument("--interval", type=int, default=60, help="--watch 확인 간격(초)")
    ap.add_argument("--queue", help="blog_drafts 폴더 경로 직접 지정")
    ap.add_argument("--profile", help=f"크롬 user-data 폴더 또는 storage_state JSON (기본: {POINT_BOT} 에서 자동 탐색)")
    ap.add_argument("--notice", action="store_true", help="--publish 시 '공지사항으로 등록' 체크 (기본 꺼짐)")
    ap.add_argument("--headless", action="store_true", help="창 없이 실행 (권장하지 않음)")
    ap.add_argument("--no-drive", action="store_true", help="리포트를 드라이브에 복사하지 않음")
    ap.add_argument("--attempts", type=int, default=3, choices=range(1, 6), metavar="N",
                    help="발행 버튼 클릭 시도 횟수 1~5 (기본 3, blog_auto 는 1)")
    ap.add_argument("--show-profile", action="store_true", help="찾은 프로필 경로만 출력")
    ap.add_argument("--delete", metavar="LOGNO[,LOGNO]", help="#399: 내 글 목록에서 그 글들을 삭제(쉼표 구분, URL 가능)")
    ap.add_argument("--expect-title", help="--delete 시 그 행 제목에 이 문자열이 없으면 지우지 않는다(오삭제 방지)")
    ap.add_argument("--blog-id", default="ohjooyoul", help="삭제 대상 블로그 아이디(기본 ohjooyoul)")
    return ap


def cmd_delete(args) -> int:
    """#399: 글 번호(또는 URL) 목록을 받아 내 글 목록에서 삭제하고 실제 삭제를 확인한다."""
    log_nos = [x for x in (parse_log_no(v) for v in re.split(r"[,\s]+", args.delete or "")) if x]
    if not log_nos:
        log("--delete 에 글 번호(logNo)나 글 주소가 필요함")
        return EXIT_FAIL
    prof = resolve_profile_or_report(args)
    if prof is None:
        return EXIT_FAIL
    blog_id = args.blog_id or "ohjooyoul"
    rep = {"ok": False, "mode": "delete", "status": "error", "blog_id": blog_id, "dry": bool(args.dry_run),
           "requested": log_nos, "items": []}
    with _sync_playwright()() as pw:
        ctx = page = None
        try:
            ctx, rep["profile"] = launch(pw, prof, args.headless)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            out = delete_posts(page, blog_id, log_nos, dry=bool(args.dry_run), expect_title=args.expect_title or "")
            rep.update(out)
            rep["status"] = "dry_ok" if args.dry_run and out["items"] else (
                "deleted" if out["ok"] and not args.dry_run else "partial")
        except NeedsLogin as e:
            rep["status"], rep["error"] = "needs_login", str(e)
            log(f"로그인 필요 — 재시도하지 않음: {e}")
        except Exception as e:  # noqa: BLE001
            rep["error"] = f"{type(e).__name__}: {e}"
            log(f"삭제 실패: {rep['error']}")
        finally:
            if page is not None:
                rep["screenshot"] = shot(page, f"delete_{rep['status']}")
            if ctx is not None:
                try:
                    ctx.close()
                except Exception:  # noqa: BLE001
                    pass
    write_report(rep, name="naver_blog_delete_report.json", to_drive=not args.no_drive)
    print(json.dumps({k: rep.get(k) for k in ("ok", "status", "items", "error")}, ensure_ascii=False))
    return EXIT_OK if rep.get("ok") or rep["status"] == "dry_ok" else EXIT_LOGIN if rep["status"] == "needs_login" else EXIT_FAIL


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.show_profile:
        p = find_profile(args.profile)
        print(json.dumps({"profile": str(p) if p else None}, ensure_ascii=False))
        return EXIT_OK if p else EXIT_FAIL
    if not args.dry_run and os.environ.get("NAVER_LOGIN_PREFLIGHT", "1") != "0":
        try:  # 실행 전 사전 로그인 확인(다이브 복구 1회, 실패 시 needs_login 1줄·재시도 0)
            from tools.login_preflight import ensure_login
            if not ensure_login("naver_blog")["ok"]:
                return EXIT_LOGIN
        except Exception as e:  # noqa: BLE001 — 훅 자체 오류는 본 작업을 막지 않는다
            log(f"login preflight 건너뜀: {e}")
    if args.delete:
        return cmd_delete(args)
    if args.watch:
        return cmd_watch(args)
    return cmd_single(args)


if __name__ == "__main__":
    sys.exit(main())
