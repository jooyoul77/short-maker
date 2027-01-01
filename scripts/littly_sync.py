"""리틀리(litt.ly/livingpick26) 상품 링크 블록 자동 등록·수정 (작업 지시서 #129).

  추가:  python scripts/littly_sync.py --number 10 --title "[10] …" --url <쿠팡링크> [--price 9800]
  수정:  python scripts/littly_sync.py --edit 07 --price 9800

제목(title)에는 가격을 넣지 않는다 — `--price` 는 블록의 price 필드(리틀리 실시간 가격 배지)로만 간다.
제목 끝에 `(11,520원)` 처럼 가격이 붙어 오면 떼고 저장한다(strip_price_suffix, 2026-12-18 확정).
  확인:  python scripts/littly_sync.py --list
  최초:  python scripts/littly_sync.py --login-check   (전용 크롬 창에서 사람이 로그인)

--dry-run 은 저장하지 않고 예상 결과만 보여준다. 쓰기 직전에는 조회한 page 를 항상 백업한다.
종료 코드: 0 정상 / 1 오류 / 2 로그인 필요 / 3 계획 오류(중복 번호 등)
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import mimetypes
import secrets
import string
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

API_BASE = "https://api.litt.ly/v0"
APP_URL = "https://app.litt.ly/page"
PAGE_ID = 560413                      # litt.ly/livingpick26 (2026-12-09 확인)
ALIAS = "livingpick26"

ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = ROOT / "chrome_littly_profile"
BACKUP_DIR = ROOT / "output" / "littly_sync"
REPORT_PATH = ROOT / "rendered" / "littly_sync_report.json"

EXIT_OK, EXIT_ERROR, EXIT_LOGIN, EXIT_PLAN = 0, 1, 2, 3

FORMS = ("smallButton", "midiumCard", "largeCard", "twoColumn")   # midiumCard 는 리틀리 표기 그대로
NUMBER_RE = re.compile(r"^\[(\d{1,3})\]")
PRICE_TAIL_RE = re.compile(r"\s*[\[(]\s*\d[\d,\s]*\s*원\s*[\])]\s*$")     # 끝에 붙은 `(11,520원)`
JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
LOGIN_WAIT = 15 * 60
TOKEN_WAIT = 30
MEDIA_TYPE = "image"                  # app.litt.ly 번들 확인(#405): uploadMedia("image", blob) → POST /v0/media {type:"image"}


class LittlyError(Exception):
    pass


class NeedsLogin(LittlyError):
    pass


class PlanError(LittlyError):
    pass


# ------------------------------------------------------------------ 블록 규칙 (네트워크 없음)
def block_number(block: dict) -> int | None:
    m = NUMBER_RE.match(str(block.get("title") or ""))
    return int(m.group(1)) if m else None


def is_banner(block: dict) -> bool:
    return (f"youtube.com/@{ALIAS}" in str(block.get("url") or "")
            or str(block.get("title") or "").startswith("▶️"))


def label(n: int) -> str:
    return f"[{n:02d}]"


def normalize_form(form: str | None) -> str:
    return form if form in FORMS else "smallButton"


def strip_price_suffix(title: str) -> str:
    """제목 끝에 붙은 `(11,520원)` 같은 가격 괄호를 뗀다.

    리틀리 카드 제목에는 가격을 넣지 않는다(2026-12-18 확정) — 가격은 블록의 `price` 필드로
    리틀리 실시간 가격 배지가 보여 준다. 이름 자체에 든 `(2개입)` 같은 괄호는 건드리지 않는다.
    """
    return PRICE_TAIL_RE.sub("", " ".join(str(title or "").split())).strip()


def numbered_title(title: str, n: int) -> str:
    """제목 앞 번호를 확인한다. 번호가 없으면 붙이고, 다른 번호면 PlanError."""
    title = strip_price_suffix(title)
    m = NUMBER_RE.match(title)
    if not m:
        return f"{label(n)} {title}"
    if int(m.group(1)) != n:
        raise PlanError(f"제목의 번호 {m.group(0)} 가 지정한 번호 {label(n)} 와 다릅니다.")
    return title


def random_key() -> str:
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(7))


def subid_label(n: int) -> str:
    """광고 링크에 붙일 subId (lp01 ~ lp99)."""
    return f"lp{n:02d}"


def plan_subid(url: str, n: int) -> str:
    """쿠팡 단축 링크에 subId 가 없으면 붙인 주소. 이미 있거나 쿠팡 링크가 아니면 원본 그대로 (#405)."""
    u = str(url or "").strip()
    if not u or "subid=" in u.lower():
        return u
    try:
        host = (urlsplit(u).hostname or "").lower()
    except ValueError:
        return u
    if host != "link.coupang.com":
        return u
    sep = "&" if urlsplit(u).query else "?"
    return f"{u}{sep}subId={subid_label(n)}"


def normalize_image(v):
    """블록 image 정규화. 정상 형식은 dict {"url": "/images/..", "mediaId": N}. 상대경로 문자열·도메인 빠진 주소는 dict 로 복구."""
    if not isinstance(v, str):
        return v
    m = re.match(r"^https?://images(/.*)$", v)
    if m:
        return {"url": "/images" + m.group(1)}
    if v.startswith("/images/"):
        return {"url": v}
    return v


def new_block(title: str, url: str, price: int | None = None, original_price: int | None = None,
              image=None, form: str | None = None) -> dict:
    return {"folded": False, "type": "link", "key": random_key(), "use": True,
            "reservation": {"openAt": None, "closeAt": None}, "emphasized": False,
            "image": normalize_image(image), "title": title, "url": url,
            "peerLink": {"key": random_key(), "image": None, "title": "", "url": ""},
            "form": normalize_form(form),
            "bypassQuery": False, "tags": [], "price": price, "originalPrice": original_price}


def insert_index(blocks: list, n: int) -> int:
    """배너 다음부터 번호 내림차순이 유지되는 자리."""
    banner = next((i for i, b in enumerate(blocks) if is_banner(b)), -1)
    last_numbered = None
    for i in range(banner + 1, len(blocks)):
        m = block_number(blocks[i])
        if m is None:
            continue
        if m < n:
            return i
        last_numbered = i
    # 더 작은 번호가 없으면 마지막 번호 블록 뒤, 번호 블록이 아예 없으면 배너 바로 다음
    return last_numbered + 1 if last_numbered is not None else banner + 1


def position_of(blocks: list, index: int) -> int:
    """번호 블록들 중 몇 번째인지 (1부터)."""
    return sum(1 for b in blocks[:index] if block_number(b) is not None) + 1


def plan_add(blocks: list, n: int, title: str, url: str, price: int | None = None,
             original_price: int | None = None, image: str | None = None,
             form: str | None = None) -> tuple[list, int]:
    """(새 블록 목록, 삽입 index). 입력 목록은 바꾸지 않는다."""
    if any(block_number(b) == n for b in blocks):
        raise PlanError(f"{label(n)} 번호가 이미 있습니다. 고치려면 --edit {n:02d} 를 쓰세요.")
    out = copy.deepcopy(blocks)
    idx = insert_index(out, n)
    out.insert(idx, new_block(numbered_title(title, n), url, price, original_price, image, form))
    return out, idx


def plan_edit(blocks: list, n: int, changes: dict) -> tuple[list, int]:
    """(새 블록 목록, 수정 index). changes 에 준 값만 바꾼다."""
    hits = [i for i, b in enumerate(blocks) if block_number(b) == n]
    if not hits:
        raise PlanError(f"{label(n)} 번호 블록이 없습니다.")
    if len(hits) > 1:
        raise PlanError(f"{label(n)} 번호가 {len(hits)}개입니다. 에디터에서 중복을 먼저 정리하세요.")
    allowed = ("title", "url", "price", "originalPrice", "image", "form")
    changes = {k: v for k, v in changes.items() if k in allowed and v is not None}
    if not changes:
        raise PlanError("바꿀 값이 없습니다 (--title/--url/--price/--original-price/--image/--form).")
    if "image" in changes:
        changes["image"] = normalize_image(changes["image"])
    if "title" in changes:
        changes["title"] = numbered_title(changes["title"], n)
    if "form" in changes:
        changes["form"] = normalize_form(changes["form"])
    out = copy.deepcopy(blocks)
    out[hits[0]].update(changes)
    tidy_prices(out)
    return out, hits[0]


def tidy_prices(blocks: list) -> None:
    """가격 표기 통일: 빈 문자열·0 이하는 '가격 없음' 으로 보고 null 로 맞춘다(없는 건 빼기)."""
    for b in blocks:
        for k in ("price", "originalPrice"):
            if k in b and (b[k] == "" or (isinstance(b[k], (int, float)) and b[k] <= 0)):
                b[k] = None


def list_warnings(blocks: list) -> list[str]:
    items = [(block_number(b), b) for b in blocks if block_number(b) is not None]
    nums = [n for n, _ in items]
    warns = []
    dup = sorted({n for n in nums if nums.count(n) > 1})
    if dup:
        warns.append("중복 번호: " + ", ".join(label(n) for n in dup))
    if nums:
        missing = [n for n in range(min(nums), max(nums) + 1) if n not in nums]
        if missing:
            warns.append("빠진 번호: " + ", ".join(label(n) for n in missing))
    if any(a < b for a, b in zip(nums, nums[1:])):
        warns.append("내림차순 아님: " + " → ".join(label(n) for n in nums))
    no_image = [n for n, b in items if not b.get("image")]
    if no_image:
        warns.append("썸네일 없음: " + ", ".join(label(n) for n in no_image))
    return warns


def describe(block: dict) -> str:
    price = block.get("price")
    return (f"{block.get('title')} | 가격 {price if price is not None else '-'} | "
            f"썸네일 {'있음' if block.get('image') else '없음'} | {block.get('url')}")


def print_list(blocks: list) -> None:
    for b in blocks:
        if block_number(b) is not None:
            print("  " + describe(b))
        elif is_banner(b):
            print(f"  (배너) {b.get('title')}")


def extract_page(payload) -> dict:
    """응답의 data(또는 최상위) 중 blocks 배열을 가진 page 객체."""
    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, dict) and isinstance(data.get("blocks"), list):
            return data
        if isinstance(payload.get("blocks"), list):
            return payload
    raise LittlyError("응답에서 blocks 배열을 찾지 못했습니다.")


# ------------------------------------------------------------------ API
def api_request(method: str, token: str, body: dict | None = None):
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json",
               "Origin": "https://app.litt.ly", "Referer": "https://app.litt.ly/"}
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"{API_BASE}/page/{PAGE_ID}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise NeedsLogin("401 — 리틀리 로그인이 필요합니다.") from e
        text = e.read().decode("utf-8", errors="replace")[:300]
        raise LittlyError(f"{method} 실패: HTTP {e.code} {text}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise LittlyError(f"{method} 연결 실패: {e}") from e
    if not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise LittlyError(f"{method} 응답이 JSON 이 아닙니다: {raw[:300]}") from e


# ------------------------------------------------------------------ 이미지 업로드 (#405)
def api_upload(path: str, token: str, body: dict) -> dict:
    """페이지 밖 엔드포인트(`/media` 등) POST. api_request 와 같은 토큰·헤더를 쓴다."""
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json",
               "Content-Type": "application/json", "Origin": "https://app.litt.ly",
               "Referer": "https://app.litt.ly/"}
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(f"{API_BASE}{path}", data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise NeedsLogin("401 — 리틀리 로그인이 필요합니다.") from e
        text = e.read().decode("utf-8", errors="replace")[:300]
        raise LittlyError(f"POST {path} 실패: HTTP {e.code} {text}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise LittlyError(f"POST {path} 연결 실패: {e}") from e
    return json.loads(raw) if raw.strip() else {}


def presigned_post(post: dict, file_path: Path) -> None:
    """S3 presigned POST 로 파일 바이트를 올린다(응답 204)."""
    url = str((post or {}).get("url") or "")
    fields = (post or {}).get("fields") or {}
    if not url:
        raise LittlyError("업로드 주소(presignedPost.url)가 없습니다.")
    boundary = "----littly" + secrets.token_hex(8)
    body = bytearray()
    fields = dict(fields)
    if not any(str(k).lower() == "content-type" for k in fields):
        fields["Content-Type"] = mimetypes.guess_type(file_path.name)[0] or "image/png"
    for k, v in fields.items():
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8")
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
             f"Content-Type: {mimetypes.guess_type(file_path.name)[0] or 'image/png'}\r\n\r\n").encode("utf-8")
    body += file_path.read_bytes() + b"\r\n"
    body += f"--{boundary}--\r\n".encode("utf-8")
    req = urllib.request.Request(url, data=bytes(body), method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            r.read()
    except urllib.error.HTTPError as e:
        raise LittlyError(f"이미지 업로드 실패: HTTP {e.code} {e.read()[:200]!r}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise LittlyError(f"이미지 업로드 연결 실패: {e}") from e


def upload_image(file_path: Path, token: str, media_type: str = MEDIA_TYPE) -> dict:
    """`/media` 로 업로드하고 블록 image 값 {"url": "/images/..", "mediaId": N} 을 돌려준다(상대경로는 리틀리가 cdn 으로 푼다)."""
    payload = api_upload("/media", token, {"pageId": PAGE_ID, "type": media_type})
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    presigned = data.get("presignedPost") or data.get("presigned_post") or {}
    presigned_post(presigned, Path(file_path))
    url = str(data.get("url") or "")
    if not url:
        url = f"/images/{data.get('id', '')}".rstrip("/")
    res = {"url": url}
    # /media 응답은 {"id": 숫자, "url": "/images/..", "presignedPost": {...}} — 숫자 id 가 블록 image.mediaId (정상 블록 [33] 과 같은 형식, 없으면 썸네일이 안 나온다)
    mid = data.get("mediaId") if data.get("mediaId") is not None else data.get("id")
    if isinstance(mid, int) and not isinstance(mid, bool):
        res["mediaId"] = mid
    return res


# ------------------------------------------------------------------ 토큰 (전용 크롬 프로필)
def _storage_token(page) -> str | None:
    try:
        dump = page.evaluate("() => JSON.stringify([Object.values(localStorage), Object.values(sessionStorage)])")
    except Exception:       # 로그인 리다이렉트 중에는 evaluate 가 실패할 수 있다
        return None
    m = JWT_RE.search(dump or "")
    return m.group(0) if m else None


def get_token(headless: bool = True, wait: int = TOKEN_WAIT, verify: bool = False) -> str:
    """api.litt.ly 요청의 Bearer 토큰. 없으면 저장소의 JWT. verify=True 면 조회가 되는 토큰만 인정."""
    from playwright.sync_api import sync_playwright

    seen: list[str] = []

    def on_request(req):
        if req.url.startswith("https://api.litt.ly"):
            auth = req.headers.get("authorization", "")
            if auth.startswith("Bearer ") and auth[7:].strip():
                seen.append(auth[7:].strip())

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(user_data_dir=str(PROFILE_DIR), channel="chrome",
                                                   headless=headless, locale="ko-KR")
        try:
            ctx.on("request", on_request)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(APP_URL, wait_until="domcontentloaded", timeout=60000)
            end = time.time() + wait
            rejected: set[str] = set()
            while time.time() < end:
                page.wait_for_timeout(2000)
                token = seen[-1] if seen else None
                if not token and time.time() > end - wait + 8:     # 요청 가로채기를 먼저 기다린다
                    token = _storage_token(page)
                if not token or token in rejected:
                    continue
                if verify:
                    try:
                        api_request("GET", token)
                    except NeedsLogin:
                        rejected.add(token)
                        continue
                return token
            token = _storage_token(page)
            if token and not verify:
                return token
        finally:
            ctx.close()
    raise NeedsLogin("토큰을 얻지 못했습니다. `python scripts/littly_sync.py --login-check` 로 로그인하세요.")


# ------------------------------------------------------------------ 저장
def backup_page(page: dict) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    path = BACKUP_DIR / f"page_{PAGE_ID}_{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(page, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def write_report(report: dict) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


# ------------------------------------------------------------------ 자체 검사
def self_test() -> int:
    def blk(title, url="https://link.coupang.com/a/x", image="https://img/x.jpg", price=1000):
        return {"type": "link", "title": title, "url": url, "image": image, "price": price}

    banner = blk("▶️ 오늘의 리빙픽", url=f"https://www.youtube.com/@{ALIAS}")
    page = {"blocks": [banner, blk("[09] 아홉"), blk("[07] 일곱")]}
    blocks = page["blocks"]

    def t1():
        assert block_number(blk("[07] x")) == 7
        assert block_number(blk("미니 실링기")) is None

    def t2():
        assert is_banner(blk("채널", url=f"https://youtube.com/@{ALIAS}"))
        assert is_banner(blk("▶️ 채널", url="https://example.com"))
        assert not is_banner(blk("[07] x"))

    def t3():
        out, idx = plan_add(blocks, 8, "[08] 여덟", "https://link.coupang.com/a/8")
        assert idx == 2
        assert [block_number(b) for b in out] == [None, 9, 8, 7]

    def t4():
        have, _ = plan_add(blocks, 8, "[08] 여덟", "https://link.coupang.com/a/8")
        try:
            plan_add(have, 8, "[08] 또", "https://link.coupang.com/a/8b")
        except PlanError as e:
            assert "--edit 08" in str(e)
        else:
            raise AssertionError("PlanError 가 나지 않음")

    def t5():
        out, idx = plan_edit(blocks, 7, {"price": 9800, "title": "[07] 새 제목", "url": None})
        assert idx == 2
        assert out[idx] == {**blocks[idx], "price": 9800, "title": "[07] 새 제목"}
        assert out[:idx] == blocks[:idx]

    def t6():
        b = new_block("[10] 열", "https://link.coupang.com/a/10", form="bogus")
        required = {"folded", "type", "key", "use", "reservation", "emphasized", "image", "title", "url",
                    "peerLink", "form", "bypassQuery", "tags", "price", "originalPrice"}
        assert required <= set(b)
        assert b["form"] in FORMS and b["form"] == "smallButton"
        assert len(b["key"]) == 7 and b["key"].isalnum() and len(b["peerLink"]["key"]) == 7

    def t7():
        before = copy.deepcopy(blocks)
        plan_add(blocks, 8, "[08] 여덟", "https://link.coupang.com/a/8")
        plan_edit(blocks, 7, {"price": 1})
        assert blocks == before

    def t8():
        warns = "\n".join(list_warnings([blk("[07] a"), blk("[09] b", image=None), blk("[07] c")]))
        for key in ("중복 번호", "내림차순 아님", "썸네일 없음"):
            assert key in warns, key

    def t9():
        assert plan_subid("https://link.coupang.com/a/x", 7) == "https://link.coupang.com/a/x?subId=lp07"
        assert plan_subid("https://link.coupang.com/a/x?a=1", 12) == "https://link.coupang.com/a/x?a=1&subId=lp12"
        assert plan_subid("https://link.coupang.com/a/x?subId=z", 7) == "https://link.coupang.com/a/x?subId=z"
        assert plan_subid("https://example.com/a", 7) == "https://example.com/a"

    def t10():
        assert strip_price_suffix("[10] 🚪 커튼 (11,520원)") == "[10] 🚪 커튼"
        assert strip_price_suffix("커튼 (9,900 원)") == "커튼"
        assert strip_price_suffix("커튼 [11520원]") == "커튼"
        assert strip_price_suffix("물티슈 (2개입)") == "물티슈 (2개입)"
        assert numbered_title("[10] 커튼 (11,520원)", 10) == "[10] 커튼"
        out, idx = plan_edit(blocks, 7, {"title": "[07] 새 제목 (9,900원)"})
        assert out[idx]["title"] == "[07] 새 제목"

    cases = [("번호 추출", t1), ("배너 판별", t2), ("삽입 위치", t3), ("중복 차단", t4),
             ("수정", t5), ("새 블록 스키마", t6), ("dry-run 무저장", t7), ("목록 경고", t8),
             ("subId 부여", t9), ("제목 가격 제거", t10)]
    passed = 0
    for i, (name, fn) in enumerate(cases, 1):
        try:
            fn()
            passed += 1
            print(f"PASS {i} {name}")
        except Exception as e:
            print(f"FAIL {i} {name}: {type(e).__name__} {e}")
    print(f"self-test: {passed}/{len(cases)} 통과")
    return EXIT_OK if passed == len(cases) else EXIT_ERROR


# ------------------------------------------------------------------ 명령줄
class _Parser(argparse.ArgumentParser):
    def error(self, message):          # argparse 기본 종료 코드 2 는 '로그인 필요'와 겹친다
        self.print_usage(sys.stderr)
        self.exit(EXIT_ERROR, f"{self.prog}: 오류: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    ap = _Parser(prog="littly_sync.py", description=f"litt.ly/{ALIAS} 상품 블록 자동 등록·수정",
                 epilog="종료 코드: 0 정상 / 1 오류 / 2 로그인 필요 / 3 계획 오류(중복 번호 등)")
    ap.add_argument("--number", type=int, help="추가할 상품 번호 (예: 10)")
    ap.add_argument("--edit", type=int, metavar="NN", help="수정할 상품 번호 (예: 07)")
    ap.add_argument("--title", help='블록 제목 (예: "[10] 상품명")')
    ap.add_argument("--url", help="쿠팡 링크")
    ap.add_argument("--price", type=int, help="판매가 (실시간 가격 배지용, 제목에는 넣지 않음)")
    ap.add_argument("--original-price", type=int, help="정가")
    ap.add_argument("--image", help="썸네일 URL")
    ap.add_argument("--image-file", help="썸네일로 올릴 이미지 파일 (cdn.litt.ly 업로드, #405)")
    ap.add_argument("--image-type", default=MEDIA_TYPE, help=f"/media 업로드 타입 (기본 {MEDIA_TYPE})")
    ap.add_argument("--require-image", action="store_true", help="이미지 업로드 실패 시 중단")
    ap.add_argument("--no-subid", action="store_true", help="쿠팡 링크에 subId 를 자동으로 붙이지 않음 (#405)")
    ap.add_argument("--form", help=f"{' | '.join(FORMS)} (기본 smallButton)")
    ap.add_argument("--dry-run", action="store_true", help="저장하지 않고 예상 결과만")
    ap.add_argument("--list", action="store_true", help="현재 번호 목록과 경고")
    ap.add_argument("--offline", action="store_true", help="네트워크 없이 --fixture 로만")
    ap.add_argument("--fixture", help="--offline 에서 읽을 page JSON")
    ap.add_argument("--self-test", action="store_true", help="브라우저·네트워크 없는 자체 검사 10종")
    ap.add_argument("--login-check", action="store_true", help="크롬 창을 띄워 로그인 확인 (최대 15분)")
    return ap


def run(a: argparse.Namespace) -> int:
    if a.self_test:
        return self_test()
    if a.offline != bool(a.fixture):
        raise LittlyError("--offline 과 --fixture 는 함께 써야 합니다.")
    if a.login_check:
        if a.offline:
            raise LittlyError("--login-check 는 --offline 과 함께 쓸 수 없습니다.")
        get_token(headless=False, wait=LOGIN_WAIT, verify=True)
        print("로그인 확인: 토큰을 얻었습니다.")
        return EXIT_OK

    adding, editing = a.number is not None, a.edit is not None
    if adding + editing + a.list != 1:
        raise LittlyError("--number(추가), --edit(수정), --list 중 하나만 지정하세요.")
    n = a.number if adding else a.edit
    if n is not None and not 1 <= n <= 999:
        raise PlanError("번호는 1~999 입니다.")
    if adding and not (a.title and a.url):
        raise LittlyError("추가에는 --title 과 --url 이 필요합니다.")
    if a.url is not None and not a.url.startswith(("https://", "http://")):
        raise PlanError("--url 은 http(s) 주소여야 합니다.")
    if a.offline and not a.list and not a.dry_run:
        raise LittlyError("--offline 은 저장할 수 없습니다. --dry-run 을 함께 쓰세요.")

    token = None
    if a.offline:
        page = extract_page(json.loads(Path(a.fixture).read_text(encoding="utf-8-sig")))
    else:
        token = get_token()
        page = extract_page(api_request("GET", token))
    blocks = page["blocks"]

    if a.image_file and not Path(a.image_file).is_file():
        raise LittlyError(f"--image-file 파일이 없습니다: {a.image_file}")

    if a.list:
        print_list(blocks)
        for w in list_warnings(blocks):
            print(f"경고: {w}")
        return EXIT_OK

    url = a.url
    if url and n is not None and not a.no_subid:
        url = plan_subid(url, n)
        if url != a.url:
            print(f"subId 추가: {url}")
    image = a.image
    image_note = None
    if a.image_file:
        if a.offline or a.dry_run:
            image_note = f"(dry-run) 이미지 업로드 예정: {a.image_file}"
        else:
            try:
                image = upload_image(Path(a.image_file), token, a.image_type)
                print(f"이미지 업로드 완료: {image.get('url') if isinstance(image, dict) else image}")
            except NeedsLogin:
                raise
            except LittlyError as e:
                if a.require_image:
                    raise
                image_note = f"이미지 업로드 실패(썸네일 없이 계속): {e}"
                print(f"경고: {image_note}")

    if adding:
        new_blocks, idx = plan_add(blocks, n, a.title, url, a.price, a.original_price, image, a.form)
        action = "추가"
    else:
        new_blocks, idx = plan_edit(blocks, n, {"title": a.title, "url": url, "price": a.price,
                                                "originalPrice": a.original_price, "image": image,
                                                "form": a.form})
        action = "수정"
    position = position_of(new_blocks, idx)
    print(f"{label(n)} {action} → 위치 {position}번째")
    prev = next((block_number(b) for b in reversed(new_blocks[:idx]) if block_number(b) is not None), None)
    nxt = next((block_number(b) for b in new_blocks[idx + 1:] if block_number(b) is not None), None)
    around = ([f"{label(prev)} 다음"] if prev is not None else []) + ([f"{label(nxt)} 앞"] if nxt is not None else [])
    print(f"반영 후 예상 목록 ({', '.join(around) or '번호 블록은 이것뿐'}):")
    print_list(new_blocks)

    if a.dry_run:
        print("(dry-run) 저장하지 않았습니다.")
        return EXIT_OK

    backup = backup_page(page)          # 쓰기 직전, 항상
    print(f"백업: {backup}")
    api_request("PATCH", token, {"data": {**page, "blocks": new_blocks}})
    write_report({"at": datetime.now().isoformat(timespec="seconds"),
                  "number" if adding else "edit": n, "position": position, "page_id": PAGE_ID,
                  "backup_path": str(backup), "blocks_before": len(blocks), "blocks_after": len(new_blocks),
                  "url": url, "image": image, "image_note": image_note})
    print(f"저장 완료. 리포트: {REPORT_PATH}")
    return EXIT_OK


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = build_parser().parse_args(argv)
    try:
        return run(a)
    except NeedsLogin as e:
        print(f"로그인 필요: {e}", file=sys.stderr)
        return EXIT_LOGIN
    except PlanError as e:
        print(f"계획 오류: {e}", file=sys.stderr)
        return EXIT_PLAN
    except Exception as e:
        print(f"오류: {type(e).__name__}: {e}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
