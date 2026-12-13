"""네이버 클립(clipcreators.naver.com) 자동 업로더 — 기존 네이버 세션 재사용.

기본은 안전한 쪽: 게시(--publish)를 주지 않으면 검토 화면에서 멈춘다.
로그인·인증·차단 화면이 나오면 재시도 없이 즉시 종료한다(비밀번호·인증번호·캡차 입력 안 함).
종료 코드: 0 성공 · 1 실패 · 2 needs_login · 3 needs_verification · 4 blocked · 5 timeout
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import naver_blog_poster as nb  # noqa: E402
import youtube_uploader as yu  # noqa: E402

log = nb.log
OUT_DIR = ROOT / "output" / "naver_clip"
REPORT_NAME = "naver_clip_uploader_report.json"
STUDIO_URL = "https://clipcreators.naver.com"

TITLE_MAX = 100          # 실제 UI maxlength 를 실행 중 읽으면 더 좁힌다
TAG_MAX, TAG_LEN = 30, 20
DESC_MAX = 3000                   # 화면 카운터 '0/3,000' (2026-12-13 실측)
MAX_BYTES: int | None = None      # 업로드 화면에 길이·용량 제한 문구가 없었음 → 검사 안 함
MAX_SECONDS: float | None = None

EXIT = {"ok": 0, "fail": 1, "needs_login": 2, "needs_verification": 3, "blocked": 4, "timeout": 5}

STEPS = ["login_check", "open_upload", "attach_video", "wait_upload", "fill_fields",
         "pick_cover", "attach_product", "review_or_publish"]

# 실측(2026-12-13, clipcreators.naver.com/web/upload)으로 확인한 셀렉터만 SEL 에 둔다.
SEL: dict[str, list[str]] = {
    "popup_close": ["button[class*=AnnouncementPopup_closeButton]"],      # 공지 팝업(떠 있으면 페이지가 inert)
    "entry": ["button[class*=UploadButton_trigger]"],                      # 상단 '+업로드' → 메뉴
    "entry_menu": ["[class*=UploadButton_menuItem]:has-text('동영상 업로드')"],
    "file_input": ["input[type=file]"],                                    # 숨김 input, accept=.mp4,...
    "description": ["textarea[name=description]"],                         # 필수, 최대 3,000자
    "ai_use": ["button[role=switch][aria-label='AI 활용 설정']"],
    "draft": ["button[class*=ClipDetailForm_saveDraftBtn]"],
    "publish": ["button[class*=ClipDetailForm_submitBtn]"],                # '등록'
}
# 못 확인한 필드: 제목(클립 UI 에 입력칸 없음 → 설명 첫 줄로 합침), 해시태그(설명에 포함),
# 카테고리 1·2차(필수, 드롭다운 옵션 미조사), 커버 썸네일(셀렉터 미확인), 쇼핑커넥트 정보 태그(패널 미조사)
SKIP: list[str] = ["title", "hashtag", "category", "cover", "product"]
CANDIDATES: dict[str, list[str]] = {}


def sels(key: str) -> list[str]:
    return SEL.get(key) or CANDIDATES.get(key, [])


def all_keys() -> list[str]:
    return list(SEL) + [k for k in CANDIDATES if k not in SEL]


# ------------------------------------------------------------------ 순수 함수
def _meta_get(meta: dict, *keys: str) -> str:
    for k in keys:
        if meta.get(k):
            return str(meta[k])
    return ""


def _norm_tags(raw, warnings: list[str]) -> list[str]:
    if isinstance(raw, str):
        raw = re.split(r"[,\s]+", raw)
    out: list[str] = []
    for t in raw or []:
        t = re.sub(r"\s+", "", str(t))
        if not t or t == "#":
            continue
        if not t.startswith("#"):
            t = "#" + t
        if len(t) > TAG_LEN:
            warnings.append(f"태그 {len(t)}자 → {TAG_LEN}자 절단: {t[:TAG_LEN]}")
            t = t[:TAG_LEN]
        if t not in out:
            out.append(t)
    if len(out) > TAG_MAX:
        warnings.append(f"태그 {len(out)}개 → {TAG_MAX}개로 자름")
        out = out[:TAG_MAX]
    return out


def _tags_from_description(desc: str) -> list[str]:
    for line in reversed([ln.strip() for ln in desc.splitlines() if ln.strip()]):
        toks = line.split()
        if toks and all(t.startswith("#") for t in toks):
            return re.findall(r"#[^\s#]+", line)
        break
    return []


def build_payload(video: Path, meta: dict | None, *, title=None, description=None, tags=None,
                  category="라이프/리빙", product=None, product_link=None,
                  cover_index=1, ai_use=True) -> dict:
    warnings: list[str] = []
    meta = meta or {}
    t = (_meta_get(meta, "title", "제목") or title or "").strip()
    desc = _meta_get(meta, "description", "설명") or description or ""
    if len(t) > TITLE_MAX:
        warnings.append(f"제목 원문 {len(t)}자 → {TITLE_MAX}자로 자름")
        t = t[:TITLE_MAX]
    raw_tags = tags if tags else _tags_from_description(desc)
    if _meta_get(meta, "pinned_comment", "고정댓글"):
        warnings.append("고정댓글 미사용")
    head = re.sub(r"\s*#\S+", "", t).strip()                    # 클립엔 제목칸이 없다 → 설명 첫 줄로
    tags_line = " ".join(_norm_tags(raw_tags, []))
    clip_text = "\n\n".join(x for x in (head, desc.strip()) if x)
    if tags_line and not _tags_from_description(clip_text):
        clip_text += "\n\n" + tags_line
    if len(clip_text) > DESC_MAX:
        warnings.append(f"설명 {len(clip_text)}자 → {DESC_MAX}자로 자름")
        clip_text = clip_text[:DESC_MAX]
    return {"video": str(video), "title": t, "description": desc, "clip_text": clip_text,
            "hashtags": _norm_tags(raw_tags, warnings), "category": category,
            "product": product, "product_link": product_link,
            "cover_index": cover_index, "ai_use": ai_use, "warnings": warnings}


def classify_page(url_after: str, body_text: str) -> str:
    body = body_text or ""
    low = body.lower()
    if "접근이 제한" in body or "비정상적인 접근" in body:
        return "blocked"
    if any(k in body for k in ("2단계 인증", "인증번호", "보안 인증", "자동 입력 방지")) or "captcha" in low:
        return "needs_verification"
    if nb.is_login_url(url_after) or "네이버 로그인" in body or ("로그인" in body and "로그아웃" not in body):
        return "needs_login"
    return "ok"


def video_ok(probe: dict, *, max_bytes: int | None = None,
             max_seconds: float | None = None) -> tuple[bool, list[str]]:
    why: list[str] = []
    w, h = int(probe.get("w") or 0), int(probe.get("h") or 0)
    if not (w and h):
        why.append("해상도를 읽지 못함")
    elif w >= h:
        why.append(f"세로(9:16) 영상이 아님: {w}x{h}")
    if max_bytes is not None and int(probe.get("bytes") or 0) > max_bytes:
        why.append(f"용량 {probe.get('bytes')}B > 상한 {max_bytes}B")
    if max_seconds is not None and float(probe.get("seconds") or 0) > max_seconds:
        why.append(f"길이 {probe.get('seconds')}s > 상한 {max_seconds}s")
    return (not why), why


def plan_steps(payload: dict) -> list[str]:
    return list(STEPS)


# ------------------------------------------------------------------ 실행 보조
class Budget:
    def __init__(self, total: float):
        self.end = time.time() + total

    def left(self) -> float:
        return self.end - time.time()

    def check(self, step: str) -> None:
        if self.left() <= 0:
            raise TimeoutError(step)


def body_text(page) -> str:
    try:
        return page.inner_text("body", timeout=5000)[:20000]
    except Exception:  # noqa: BLE001
        return ""


def classify_now(page) -> str:
    return classify_page(page.url, body_text(page))


def shot(page, tag: str, rep: dict) -> str | None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p = OUT_DIR / f"{datetime.now():%H%M%S}_{tag}.png"
    try:
        page.screenshot(path=str(p))
    except Exception:  # noqa: BLE001
        return None
    rep.setdefault("screenshots", []).append(str(p))
    return str(p)


def find(page, key: str, rep: dict, timeout: float = 4.0):
    """후보를 순서대로 시도. 맞은 셀렉터만 selector_map 에 기록."""
    loc = nb.first_visible(page, sels(key), timeout)
    if loc is not None:
        for s in sels(key):
            try:
                if page.locator(s).first.count():
                    rep.setdefault("selector_map", {})[key] = s
                    break
            except Exception:  # noqa: BLE001
                continue
    return loc


DUMP_JS = """() => {
  const t = e => (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().slice(0, 80);
  const lab = e => { const l = e.id && document.querySelector('label[for="' + e.id + '"]');
                     return l ? t(l) : (e.closest('label') ? t(e.closest('label')) : ''); };
  return {
    url: location.href, title: document.title,
    fields: [...document.querySelectorAll('input,textarea,select,[contenteditable=true]')].map(e => ({
      tag: e.tagName, type: e.type || '', name: e.name || '', id: e.id || '', cls: String(e.className).slice(0, 80),
      placeholder: e.placeholder || '', maxlength: e.maxLength > 0 ? e.maxLength : null,
      required: !!e.required, aria: e.getAttribute('aria-label') || '', label: lab(e),
      visible: !!(e.offsetWidth || e.offsetHeight)})),
    buttons: [...document.querySelectorAll('button,a[role=button],[role=button],a')].map(t)
      .filter(Boolean).slice(0, 80),
    limit_lines: document.body.innerText.split('\\n').map(s => s.trim())
      .filter(s => /(제한|이하|이상|MB|GB|분|초|해상도|코덱|mp4|MP4)/.test(s)).slice(0, 40)
  };
}"""


def dump_page(page, rep: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    try:
        data = page.evaluate(DUMP_JS)
    except Exception as e:  # noqa: BLE001
        data = {"error": str(e)[:200], "url": page.url}
    (OUT_DIR / f"dump_{stamp}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        page.screenshot(path=str(OUT_DIR / f"dump_{stamp}.png"))
    except Exception:  # noqa: BLE001
        pass
    rep.setdefault("dumps", []).append(str(OUT_DIR / f"dump_{stamp}.json"))
    log(f"덤프 저장: output/naver_clip/dump_{stamp}.json")


def write_report(rep: dict, to_drive: bool = True) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rep = {"tool": "naver_clip_uploader", "finished_at": datetime.now().isoformat(timespec="seconds"), **rep}
    p = OUT_DIR / REPORT_NAME
    p.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"리포트 저장: {p}")
    if to_drive:
        try:
            d = yu.find_drive_rendered()
            if d is not None:
                shutil.copy2(p, d / p.name)
        except Exception as e:  # noqa: BLE001
            log(f"드라이브 사본 실패(무시): {e}")
    return p


# ------------------------------------------------------------------ UI 단계 (ok, detail)
def close_popups(page) -> int:
    n = 0
    for _ in range(3):
        loc = page.locator(", ".join(sels("popup_close"))).first
        if not loc.count() or not loc.is_visible():
            break
        loc.click()
        page.wait_for_timeout(500)
        n += 1
    return n


def open_upload(page, rep: dict) -> tuple[bool, dict]:
    closed = close_popups(page)
    if "/web/upload" not in page.url:
        btn = find(page, "entry", rep)
        if btn is None:
            return False, {"selector_unknown": sels("entry"), "url": page.url}
        btn.click()
        page.wait_for_timeout(1000)
        item = find(page, "entry_menu", rep)
        if item is None:
            return False, {"selector_unknown": sels("entry_menu"), "url": page.url}
        item.click()                       # 동영상 업로드 → /web/upload (파일 선택기는 안 뜸, 실측)
        try:
            page.wait_for_url("**/web/upload*", timeout=10000)
        except Exception:  # noqa: BLE001
            return False, {"reason": "업로드 화면으로 이동 못 함", "url": page.url}
    return True, {"url": page.url, "popups_closed": closed}


def attach_video(page, video: Path, rep: dict) -> tuple[bool, dict]:
    inp = page.locator(", ".join(sels("file_input"))).first
    if not inp.count():
        return False, {"selector_unknown": sels("file_input")}
    inp.set_input_files(str(video))
    return True, {"file": video.name}


def wait_upload(page, budget: Budget, limit: float = 240.0) -> tuple[bool, dict]:
    """파일 선택 뒤 설명 입력칸이 나타나면 폼이 열린 것(실측: 25초 안에 열림)."""
    end = time.time() + min(limit, budget.left())
    n = 0
    while time.time() < end:
        loc = page.locator(", ".join(sels("description"))).first
        if loc.count() and loc.is_visible():
            return True, {"waited_s": n * 5}
        n += 1
        if n % 2 == 0:
            log(f"업로드 폼 대기 {n * 5}s")
        page.wait_for_timeout(5000)
    return False, {"reason": "업로드 폼이 상한까지 안 열림", "selector_unknown": sels("description")}


def fill_fields(page, payload: dict, rep: dict) -> tuple[bool, dict]:
    loc = find(page, "description", rep)
    if loc is None:
        return False, {"selector_unknown": sels("description")}
    loc.fill(payload["clip_text"])
    detail = {"filled": ["description"], "chars": len(payload["clip_text"]), "skipped_fields": list(SKIP)}
    sw = find(page, "ai_use", rep, 2.0)
    if sw is not None and payload["ai_use"]:
        if "Toggle_toggleOn" not in (sw.get_attribute("class") or ""):
            sw.click()
        detail["filled"].append("ai_use")
    return True, detail


def pick_cover(page, idx: int, rep: dict) -> tuple[bool, dict]:
    return True, {"cover_skipped": True, "note": "커버 썸네일 셀렉터 미확인(기본 선택 유지)", "wanted": idx}


def attach_product(page, payload: dict, rep: dict) -> tuple[bool, dict]:
    if not payload.get("product"):
        return True, {"product_tag_skipped": "상품 미지정"}
    return True, {"product_tag_skipped": "쇼핑커넥트 정보 태그 패널 셀렉터 미확인"}


def review_or_publish(page, publish: bool, rep: dict) -> tuple[bool, dict]:
    shot(page, "review", rep)
    if not publish:
        return True, {"stopped_at": "review"}
    if "category" in SKIP:
        return False, {"reason": "필수 카테고리 셀렉터 미확인 → 게시 불가", "selector_unknown": ["category 1차/2차"]}
    btn = find(page, "publish", rep)
    if btn is None:
        return False, {"selector_unknown": sels("publish")}
    btn.click()
    return True, {"published": True}


# ------------------------------------------------------------------ 실행
def run(args) -> tuple[dict, int]:
    t0 = time.time()
    budget = Budget(args.timeout)
    mode = "login_check" if args.login_check else "dry_run" if args.dry_run else \
        "publish" if args.publish else "review"
    rep: dict = {"mode": mode, "status": "fail", "steps": [], "url": None, "selector_map": {}, "screenshots": []}
    payload = None
    if args.video:
        video = Path(args.video)
        meta = yu.parse_meta(Path(args.meta).read_text(encoding="utf-8-sig")) if args.meta else None
        desc = Path(args.description_file).read_text(encoding="utf-8-sig") if args.description_file else None
        log("입력: --meta 사용" if meta else "입력: --title/--description-file 사용")
        payload = build_payload(video, meta, title=args.title, description=desc, tags=args.tags,
                                category=args.category, product=args.product, product_link=args.product_link,
                                cover_index=args.cover_index, ai_use=args.ai_use)
        w, h = yu.probe_size(video)
        ok, why = video_ok({"w": w, "h": h, "bytes": video.stat().st_size}, max_bytes=MAX_BYTES, max_seconds=MAX_SECONDS)
        rep["payload"] = {"title": payload["title"], "hashtag_count": len(payload["hashtags"]),
                          "warnings": payload["warnings"], "video": video.name, "size": f"{w}x{h}"}
        if not ok:
            rep["failed_step"], rep["reason"] = "video_check", why
            return rep, finish(rep, "fail", t0)

    profile = nb.find_profile(args.profile)
    if profile is None:
        rep["profile_설명"] = "프로필을 못 찾음(집 PC 크롬에서 네이버 로그인 필요)"
        return rep, finish(rep, "needs_login", t0)

    def step(name: str, res: tuple[bool, dict]) -> bool:
        ok, detail = res
        rep["steps"].append({"name": name, "ok": ok, **detail})
        if not ok:
            rep["failed_step"] = name
            if "selector_unknown" in detail:
                rep["selector_unknown"] = detail["selector_unknown"]
        return ok

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        rep["reason"] = "playwright 미설치"
        return rep, finish(rep, "fail", t0)
    status = "fail"
    try:
        with sync_playwright() as pw:
            ctx, desc_p = nb.launch(pw, profile, args.headless)
            rep["profile_설명"] = desc_p
            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                page.goto(STUDIO_URL, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(3000)
                cls = classify_now(page)
                rep["url"] = page.url
                step("login_check", (cls == "ok", {"classify": cls, "url": page.url.split("?")[0]}))
                if cls != "ok":
                    shot(page, cls, rep)
                    return rep, finish(rep, cls, t0)
                if args.dump:
                    dump_page(page, rep)
                if mode == "login_check":
                    return rep, finish(rep, "ok", t0, "login_ok")
                budget.check("open_upload")
                if not step("open_upload", open_upload(page, rep)):
                    shot(page, "open_upload_fail", rep)
                    return rep, finish(rep, "fail", t0)
                rep["url"] = page.url
                if args.dump:
                    dump_page(page, rep)
                cls = classify_now(page)
                if cls != "ok":
                    shot(page, cls, rep)
                    return rep, finish(rep, cls, t0)
                if mode == "dry_run":
                    found = [k for k in all_keys() if k not in ("file_input", "description", "ai_use", "draft", "publish")
                             and find(page, k, rep, 1.0) is not None]
                    if page.locator(", ".join(sels("file_input"))).count():
                        found.append("file_input")      # 숨김 input 이라 count 로 확인
                    rep["found_elements"] = found
                    rep["missing_elements"] = [k for k in all_keys() if k not in found]
                    rep["skipped_fields"] = list(SKIP)
                    shot(page, "dry_run", rep)
                    okd = "file_input" in found
                    if not okd:
                        rep["failed_step"], rep["selector_unknown"] = "attach_video", sels("file_input")
                    return rep, finish(rep, "ok" if okd else "fail", t0, "dry_run_ok" if okd else None)
                # review / publish
                for name, fn in (
                        ("attach_video", lambda: attach_video(page, Path(args.video), rep)),
                        ("wait_upload", lambda: wait_upload(page, budget)),
                        ("fill_fields", lambda: fill_fields(page, payload, rep)),
                        ("pick_cover", lambda: pick_cover(page, payload["cover_index"], rep)),
                        ("attach_product", lambda: attach_product(page, payload, rep)),
                        ("review_or_publish", lambda: review_or_publish(page, mode == "publish", rep))):
                    budget.check(name)
                    cls = classify_now(page)
                    if cls != "ok":
                        shot(page, cls, rep)
                        return rep, finish(rep, cls, t0)
                    if not step(name, fn()):
                        shot(page, f"{name}_fail", rep)
                        return rep, finish(rep, "fail", t0)
                return rep, finish(rep, "ok", t0, "published" if mode == "publish" else "review_ready")
            finally:
                try:
                    ctx.close()
                except Exception:  # noqa: BLE001
                    pass
    except TimeoutError as e:
        rep["failed_step"] = str(e)
        status = "timeout"
    except nb.NeedsLogin:
        status = "needs_login"
    except Exception as e:  # noqa: BLE001
        rep["reason"] = f"{type(e).__name__}: {str(e)[:200]}"
    return rep, finish(rep, status, t0)


def finish(rep: dict, status: str, t0: float, detail: str | None = None) -> int:
    rep["status"] = detail or status
    rep["elapsed_s"] = round(time.time() - t0, 1)
    return EXIT.get(status, 1)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="네이버 클립 업로더(기본: 게시 안 함)")
    ap.add_argument("--video")
    ap.add_argument("--meta")
    ap.add_argument("--title")
    ap.add_argument("--description-file")
    ap.add_argument("--tags")
    ap.add_argument("--category", default="라이프/리빙")
    ap.add_argument("--product")
    ap.add_argument("--product-link")
    ap.add_argument("--cover-index", type=int, default=1)
    ap.add_argument("--ai-use", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--profile")
    ap.add_argument("--headless", action=argparse.BooleanOptionalAction, default=False)
    ap.add_argument("--timeout", type=float, default=300.0)
    ap.add_argument("--retries", type=int, default=0)
    ap.add_argument("--dump", action="store_true", help="현재 페이지 구조를 output/naver_clip/ 에 저장")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--login-check", action="store_true")
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--publish", action="store_true", help="실제 게시(기본 꺼짐)")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if not args.login_check and not args.dump:
        if not args.video:
            ap.error("--video 가 필요합니다(--login-check/--dump 제외)")
        v = Path(args.video)
        if not v.is_file() or v.suffix.lower() != ".mp4":
            ap.error(f"mp4 파일이 아님/없음: {v}")
        if not (args.meta or args.title):
            ap.error("--meta 또는 --title 이 필요합니다")
    if args.dump and not args.video and not args.login_check:
        args.login_check = True       # --dump 단독 = 로그인 확인 + 현재 화면 덤프
    rep, code = run(args)
    write_report(rep)
    log(f"결과 status={rep['status']} exit={code}")
    return code


if __name__ == "__main__":
    sys.exit(main())
