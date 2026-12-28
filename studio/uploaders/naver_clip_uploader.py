"""네이버 클립(clipcreators.naver.com) + 쇼핑 커넥트 PC 웹 자동 업로더 — 정식 진입점(#286).

기존 세션(집 PC 크롬 프로필, naver_blog_poster.find_profile)을 재사용한다. 비밀번호·인증번호·캡차는 입력하지 않는다.

모드(resolve_mode)
  login_check  로그인만 확인                       --login-check
  dry_run      업로드 화면까지, 요소 존재만 센다     --dry-run
  dump_form    파일을 골라 폼 DOM 을 단계별 덤프     --dump-form --video x.mp4  (등록·임시저장 클릭 안 함)
  review       폼을 채우고 검토 화면에서 멈춤        --spec 스펙.json  (기본값, 게시 안 함)
  publish      실제 `등록`                          --spec 스펙.json --publish  (publish_allowed 게이트 통과 시만)
               스펙에 product_name 이 있으면 쇼핑커넥트 상품 태그 셀렉터까지 검증된 뒤에만 등록(#416)
  qa           4프레임·Whisper 검수만                --qa-only --spec 스펙.json

안전 규칙: `등록`/`임시저장`/`발행`/`게시`/`다시 보지 않기`/`오늘 하루…` 는 safe_click 이 거부한다(publish 모드의 등록만 예외).
로그인 풀림·2단계 인증·접근 제한은 재시도 없이 종료(needs_login 2 · needs_verification 3 · blocked 4).

종료 코드: 0 성공 · 1 실패/검수 불합격/오늘 이미 업로드/publish_blocked_selectors · 2 needs_login(clip_upload_blocked)
          3 needs_verification · 4 blocked · 5 timeout
정본 리포트: rendered/naver_clip_upload_report.json (+ 드라이브 shorts-queue/rendered/). 스크린샷·DOM 덤프는 output/naver_clip/.
스펙(JSON): {"video","description","category1","category2","product_name","cover_index","ai_use","narration","tts_text",
            "eye_checked","order","skip_qa"}  (skip_qa 는 publish 모드에서 무시 — 게시는 항상 검수 필요)
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import naver_blog_poster as nbp  # noqa: E402  (프로필 탐색·launch·리포트 규칙 재사용)
import youtube_uploader as yu  # noqa: E402

STUDIO_URL = "https://clipcreators.naver.com"
UPLOAD_URL = "https://clipcreators.naver.com/web/upload"
REPORT_NAME = "naver_clip_upload_report.json"
OUT_DIR = ROOT / "output" / "naver_clip"          # 스크린샷·DOM 덤프(gitignore)
WORK = ROOT / "output" / "naver_clip_uploader"    # state.json·검수 프레임
STATE = WORK / "state.json"
DAILY_LIMIT = 1
STT_MIN_RATIO = 0.80
EXIT = {"ok": 0, "fail": 1, "needs_login": 2, "needs_verification": 3, "blocked": 4, "timeout": 5}
EXIT_OK, EXIT_FAIL, EXIT_LOGIN, EXIT_DUP = 0, 1, 2, 1     # 하루 1편 초과는 실패(1) — 3 은 needs_verification 전용
log = nbp.log

TITLE_MAX = 100          # 클립 UI 에 제목칸 없음 → 설명 첫 줄로 합침
TAG_MAX, TAG_LEN = 30, 20
DESC_MAX = 3000                   # 화면 카운터 '0/3,000' (2026-12-13 실측)
MAX_BYTES: int | None = None
MAX_SECONDS: float | None = None

STEPS = ["login_check", "open_upload", "attach_video", "wait_upload", "fill_fields",
         "pick_cover", "attach_product", "review_or_publish"]
MODES = ("login_check", "dry_run", "dump_form", "review", "draft", "publish", "qa")
REPORT_KEYS = ("mode", "status", "ok", "published", "finished_at", "url", "page", "selector_map", "found_elements",
               "missing_elements", "skipped_fields", "payload", "steps", "qa", "public_url", "cleanup",
               "screenshots", "dumps", "elapsed_s")

# 실측(clipcreators.naver.com)으로 확인한 셀렉터만 SEL 에 둔다. 키당 후보 ≤3. 근거 덤프는 docs/naver-clip.md 표.
# 근거 덤프(output/naver_clip/, 2026-12-14 01:27~01:29 실측). CSS-module 해시가 바뀌면 아래 실제 클래스로 다시 맞춘다.
SEL: dict[str, list[str]] = {
    # dump_20261214_012721_dashboard.json — class "AnnouncementPopup_closeButton__qbGOR", aria-label=닫기 (다시 보지 않기는 neverShowButton, 누르지 않음)
    "popup_close": ["button[aria-label='닫기'][class*=AnnouncementPopup_closeButton]",
                    "button[class*=AnnouncementPopup_closeButton]"],
    # dump_20261214_012900_dashboard.json — class "UploadButton_trigger__NK5Ik", aria-label=업로드, aria-haspopup=true
    "entry": ["button[aria-label='업로드'][class*=UploadButton_trigger]", "button[class*=UploadButton_trigger]"],
    # dump_20261214_012901_entry_menu.json — div role=menuitem class "UploadButton_menuItem__xUuSK" text 동영상 업로드
    "entry_menu": ["[role=menuitem][class*=UploadButton_menuItem]:has-text('동영상 업로드')"],
    # dump_20261214_012901_upload_page.json — input type=file class "page_hiddenInput__jx7a4"(1x1). form 안에는 cover 용 file input 이 따로 있음(업로드 화면에서만 사용)
    "file_input": ["input[type=file]"],
    # dump_20261214_012907_form_top.json — textarea name=description class "ClipDetailForm_textarea__bU_8J" aria-required=true (maxlength 속성 없음, 카운터 0/3,000)
    "description": ["textarea[name=description]"],
    # form_top — button class "ClipDetailForm_dropdown__7H_Jp ClipDetailForm_dropdownPrimary__6ZbSU" text 1차 카테고리
    "category1": ["button[class*=ClipDetailForm_dropdownPrimary]"],
    # dump_20261214_012908_category_panel.json — 옵션 41개: button class "ClipDetailForm_dropdownOption__KunGJ" (예: 리빙, 홈 / 쇼핑 / 라이프스타일)
    "category_option": ["button[class*=ClipDetailForm_dropdownOption]"],
    # 실기 검증 2026-12-29: --draft 실행 step category2 ok, 검토 화면에 '리빙, 홈 > 리빙, 홈' 표시(output/naver_clip/080509_review.png)
    "category2": ["button[class*=ClipDetailForm_dropdownSecondary]"],
    # 실기 검증 2026-12-29: --draft 실행 step product ok, 검토 화면에 쇼핑커넥트 상품 카드 표시(080509_review.png)
    "product_pick": ["button:has-text('선택')"],
    # dump_20261214_012911_category_after_1.json — 커버 6개: button class "ClipDetailForm_coverItem__jEB5r", 선택됨 = "ClipDetailForm_coverSelected__oTHTm"(기본 3번째)
    "cover": ["button[class*=ClipDetailForm_coverSelected]"],
    "cover_item": ["button[class*=ClipDetailForm_coverItem]"],
    # form_top — button role=switch aria-label='AI 활용 설정' aria-checked=false class "Toggle_toggle__oXTU6" (옆의 '광고・협찬 설정' 스위치와 구분)
    "ai_use": ["button[role=switch][aria-label='AI 활용 설정']"],
    # form_top — 정보 태그 버튼 class "ClipDetailForm_tagBtn__6yUvA" text 쇼핑커넥트 (패널·상품 선택 버튼은 미확인)
    "product_tag": ["button[class*=ClipDetailForm_tagBtn]:has-text('쇼핑커넥트')"],
    # form_top — footer: 취소 class "ClipDetailForm_cancelBtn__2rl_s" / 임시저장 "ClipDetailForm_saveDraftBtn__vY1gN"(aria-disabled=false)
    #            / 등록 "ClipDetailForm_submitBtn__8PUrw" type=submit, 필수값 전엔 disabled+aria-disabled=true. 임시저장·등록은 누르지 않았다.
    "cancel": ["button[class*=ClipDetailForm_cancelBtn]"],
    "draft": ["button[class*=ClipDetailForm_saveDraftBtn]"],
    "publish": ["button[class*=ClipDetailForm_submitBtn]"],
}
SKIP: list[str] = []
# 요소는 form_top 덤프에 있으나 옵션·패널을 못 열어 본 것(셀렉터만 후보). 검증되면 SEL 로 옮긴다(둘을 섞지 않는다).
CANDIDATES: dict[str, list[str]] = {
}
PUBLISH_KEYS = ("category1", "category2", "cover", "publish")


class Blocked(Exception):
    """로그인 풀림 등 사람이 해결해야 하는 상태. args[0] 은 분류(needs_login 등)."""


class ClipError(Exception):
    pass


def skip_fields(sel: dict | None = None) -> list[str]:
    """SEL 에 셀렉터가 없는 폼 항목. title(입력칸 없음)·hashtag(설명에 포함)는 구조상 항상 건너뜀."""
    s = SEL if sel is None else sel
    out = ["title", "hashtag"]
    if not (s.get("category1") and s.get("category2")):
        out.append("category")
    if not (s.get("cover") or s.get("cover_item")):
        out.append("cover")
    if not (s.get("product_tag") and s.get("product_pick")):
        out.append("product")
    return out


def sels(key: str) -> list[str]:
    return SEL.get(key) or CANDIDATES.get(key, [])


def all_keys() -> list[str]:
    return list(SEL) + [k for k in CANDIDATES if k not in SEL]


# ------------------------------------------------------------------ 순수 함수
FORBIDDEN_CLICK = re.compile(r"등록|임시\s*저장|발행|게시|다시\s*보지|오늘\s*하루|하루\s*동안")


def is_forbidden_click(text: str) -> bool:
    """계정 상태를 바꾸는 버튼(등록·임시저장·다시 보지 않기 등)은 어떤 모드에서도 safe_click 이 거부한다."""
    return bool(FORBIDDEN_CLICK.search(text or ""))


def resolve_mode(args) -> str:
    g = lambda k: bool(getattr(args, k, False))  # noqa: E731
    if g("login_check"):
        return "login_check"
    if g("dry_run"):
        return "dry_run"
    if g("dump_form"):
        return "dump_form"
    if g("qa_only"):
        return "qa"
    if g("publish"):
        return "publish"
    if g("draft"):
        return "draft"
    if g("dump") and not (getattr(args, "spec", None) or getattr(args, "video", None)):
        return "login_check"          # --dump 단독 = 로그인 확인 + 현재 화면 덤프
    return "review"                   # --spec 만 → 검토 화면에서 멈춤


def publish_allowed(sel: dict | None = None, skipped: list[str] | None = None,
                    need_product: bool = False) -> tuple[bool, list[str]]:
    """`등록` 클릭 허용 여부. 필수 키가 SEL 에 다 차 있고 category·cover 가 skip 이 아닐 때만.

    need_product: 스펙에 쇼핑커넥트 상품명이 있을 때는 상품 태그(패널·선택) 셀렉터까지 검증된 뒤에만 등록한다.
    셀렉터가 없으면 상품 카드 없이 올라가 상품 링크가 빠지므로 입구에서 막는다.
    """
    s = SEL if sel is None else sel
    sk = skip_fields(s) if skipped is None else skipped
    why = [f"SEL.{k} 없음" for k in PUBLISH_KEYS if not s.get(k)]
    why += [f"skipped_fields 에 {k}" for k in ("category", "cover") if k in sk]
    if need_product and not (s.get("product_tag") and s.get("product_pick")):
        why.append("SEL.product_tag/product_pick 없음(쇼핑커넥트 상품 태그 미검증)")
    return (not why), why


def normalize_report(rep: dict) -> dict:
    """리포트 키를 전부 채운다(없으면 null). 게시 안 한 실행은 published=false."""
    out = {k: None for k in REPORT_KEYS}
    out.update(rep)
    for k in ("steps", "screenshots", "dumps"):
        out[k] = out.get(k) or []
    out["published"] = bool(rep.get("published", False))
    out["ok"] = bool(rep.get("ok", False))
    return out


def exit_code(rep: dict) -> int:
    if rep.get("ok"):
        return EXIT["ok"]
    st = rep.get("status")
    if st in EXIT:
        return EXIT[st]
    return {"clip_upload_blocked": EXIT["needs_login"]}.get(st, EXIT["fail"])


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
    if nbp.is_login_url(url_after) or "네이버 로그인" in body or ("로그인" in body and "로그아웃" not in body):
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


def split_category(cat: str) -> tuple[str, str]:
    a, _, b = (cat or "").partition("/")
    return a.strip(), b.strip()


# --------------------------------------------------------------------- 스펙
def load_spec_dict(s: dict, base: Path | None = None) -> dict:
    v = Path(s.get("video", ""))
    s["video"] = str(v if (v.is_absolute() or base is None) else (base / v))
    s.setdefault("cover_index", 1)
    s.setdefault("ai_use", True)
    s.setdefault("eye_checked", False)
    return s


def load_spec(path: Path) -> dict:
    return load_spec_dict(json.loads(path.read_text(encoding="utf-8-sig")), path.parent)


def validate_spec(s: dict, strict: bool = True) -> list[str]:
    errs = []
    if not Path(s.get("video", "")).is_file():
        errs.append(f"영상 파일 없음: {s.get('video')}")
    for k in (("description", "category1", "category2", "product_name") if strict else ("description", "category1", "category2")):
        if not str(s.get(k) or "").strip():
            errs.append(f"스펙에 {k} 필요")
    if re.search(r"\[\s*\d{1,3}\s*\]|\d+\s*번\]|오늘의 리빙픽", str(s.get("description", ""))):
        errs.append("설명에 유튜브용 번호 표기([08] 등)/채널 시리즈명이 있음 — 네이버 클립은 번호 없이")
    if s.get("product_number"):
        errs.append("product_number 는 유튜브 전용 — 클립 스펙에서 제거")
    if "#" not in str(s.get("description", "")):
        errs.append("설명에 해시태그(#) 필요")
    return errs


# --------------------------------------------------------------------- 하루 1편 제한
def uploads_today(state_path: Path = STATE, today: date | None = None) -> int:
    try:
        d = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    return int(d.get(str((today or date.today()).isoformat()), {}).get("count", 0))


def record_upload(url: str, state_path: Path = STATE, today: date | None = None) -> None:
    try:
        d = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    k = str((today or date.today()).isoformat())
    e = d.setdefault(k, {"count": 0, "urls": []})
    e["count"] += 1
    e["urls"].append(url)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def release_upload(state_path: Path = STATE, today: date | None = None) -> int:
    """삭제된 `[TEST]` 클립이 하루 1편 한도를 계속 차지하지 않도록 오늘 카운트를 1 되돌린다(0 미만 금지). 남은 카운트 반환."""
    try:
        d = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    e = d.get(str((today or date.today()).isoformat()))
    if not e or int(e.get("count", 0)) <= 0:
        return 0
    e["count"] = int(e["count"]) - 1
    if e.get("urls"):
        e["urls"].pop()
    state_path.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    return e["count"]


# --------------------------------------------------------------------- 검수(4프레임 + Whisper)
def _probe_duration(video: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def extract_frames(video: Path, out_dir: Path) -> dict:
    """25/50/75/95% 4프레임 + contact sheet. 평균 밝기·분산으로 빈/검은 화면을 자동 판정."""
    from PIL import Image, ImageStat
    out_dir.mkdir(parents=True, exist_ok=True)
    dur = _probe_duration(video)
    if dur <= 0:
        return {"ok": False, "error": "영상 길이를 못 읽음", "frames": []}
    frames, bad = [], []
    for i, frac in enumerate((0.25, 0.5, 0.75, 0.95), 1):
        p = out_dir / f"{video.stem}_f{i}.jpg"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{dur * frac:.2f}", "-i", str(video),
                        "-frames:v", "1", "-q:v", "3", str(p)], check=False)
        if not p.is_file():
            bad.append(i)
            continue
        with Image.open(p) as im:
            g = im.convert("L")
            st = ImageStat.Stat(g)
            mean, sd = st.mean[0], st.stddev[0]
        frames.append({"path": str(p), "mean": round(mean, 1), "std": round(sd, 1)})
        if mean < 12 or sd < 6:
            bad.append(i)
    if len(frames) == 4:
        sheet = Image.new("RGB", (4 * 270, 480))
        for i, f in enumerate(frames):
            with Image.open(f["path"]) as im:
                sheet.paste(im.convert("RGB").resize((270, 480)), (i * 270, 0))
        sp = out_dir / f"{video.stem}_sheet.jpg"
        sheet.save(sp, quality=88)
        sheet_path = str(sp)
    else:
        sheet_path = None
    return {"ok": not bad and len(frames) == 4, "bad_frames": bad, "frames": frames, "sheet": sheet_path,
            "duration": round(dur, 2)}


def _norm(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]", "", s or "")


def stt_ratio(expected: str, heard: str) -> float:
    a, b = _norm(expected), _norm(heard)
    return difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def whisper_check(video: Path, spec: dict, transcribe=None) -> dict:
    """영상 오디오 STT ↔ TTS 대본(가격·수량은 한글 읽기) 유사도. transcribe 는 테스트용 주입."""
    exp = spec.get("tts_text") or ""
    if not exp:
        narr = spec.get("narration") or ""
        if not narr:
            return {"ok": False, "error": "스펙에 narration/tts_text 없음 — STT 비교 불가"}
        from studio.pipeline.number_ko import normalize_tts_text
        exp = normalize_tts_text(narr)
    if transcribe is None:
        from ai_gateway import kinetic_subs as ks

        def transcribe(v):  # noqa: E306
            return " ".join(w["word"] for w in ks.transcribe_words(v, model_size="small"))
    heard = transcribe(str(video))
    r = stt_ratio(exp, heard)
    return {"ok": r >= STT_MIN_RATIO, "ratio": round(r, 3), "threshold": STT_MIN_RATIO,
            "heard": heard[:400], "expected": exp[:400]}


def run_qa(spec: dict, transcribe=None) -> dict:
    """Phase 95(#103): ai_gateway.quality_gate 의 4프레임 + Whisper STT 자동 게이트. 둘 다 PASS 여야 ok.
    스펙에 "order": "주문서.json" 이 있으면 STT 불합격 시 띄어쓰기를 다시 잡아 1회 자동 재렌더."""
    from ai_gateway import quality_gate as qg
    from studio.pipeline.number_ko import normalize_tts_text
    video = Path(spec["video"])
    script = spec.get("tts_text") or normalize_tts_text(spec.get("narration") or "")
    rr = None
    if spec.get("order") and Path(spec["order"]).is_file():
        rr = qg.make_focus_short_rerender(spec["order"], video.parent, video.name)
    g = qg.run_upload_gate(video, script, rr, transcribe, out_dir=WORK / "frames")
    g["eye_checked"] = bool(spec.get("eye_checked"))      # 참고용 기록 (더는 필수 아님)
    return g


# --------------------------------------------------------------------- 화면 조작
class Budget:
    def __init__(self, total: float):
        self.end = time.time() + total

    def left(self) -> float:
        return self.end - time.time()

    def check(self, step: str) -> None:
        if self.left() <= 0:
            raise TimeoutError(step)


def snap(page, tag: str, rep: dict | None = None) -> str | None:
    try:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        p = OUT_DIR / f"{datetime.now():%H%M%S}_{tag}.png"
        page.screenshot(path=str(p))
    except Exception:  # noqa: BLE001
        return None
    if rep is not None:
        rep.setdefault("screenshots", []).append(str(p))
    return str(p)


def body_text(page) -> str:
    try:
        return page.inner_text("body", timeout=5000)[:20000]
    except Exception:  # noqa: BLE001
        return ""


def classify_now(page) -> str:
    return classify_page(page.url, body_text(page))


def find(page, key: str, rep: dict, timeout: float = 4.0):
    """후보를 순서대로 시도. 맞은 셀렉터만 selector_map 에 기록."""
    loc = nbp.first_visible(page, sels(key), timeout)
    if loc is not None:
        for s in sels(key):
            try:
                if page.locator(s).first.count():
                    rep.setdefault("selector_map", {})[key] = s
                    break
            except Exception:  # noqa: BLE001
                continue
    return loc


def _label_of(loc) -> str:
    try:
        return " ".join(filter(None, [(loc.inner_text(timeout=1500) or "").strip(),
                                      loc.get_attribute("aria-label") or ""]))
    except Exception:  # noqa: BLE001
        return ""


def safe_click(loc, *, allow_publish: bool = False, allow_draft: bool = False) -> None:
    """등록·임시저장·'다시 보지 않기' 류는 누르지 않는다. allow_publish 는 publish 모드의 `등록` 전용,
    allow_draft 는 draft 모드의 `임시저장` 전용(등록 버튼은 여전히 거부)."""
    label = _label_of(loc)
    if allow_draft and re.search(r"임시\s*저장", label) and not re.search(r"등록|발행|게시", label):
        loc.click()
        return
    if is_forbidden_click(label) and not (allow_publish and re.search(r"등록", label)):
        raise ClipError(f"금지된 버튼 클릭 거부: {label[:40]!r}")
    loc.click()


def click_text(page, texts: list[str], timeout: float = 6.0, exact: bool = False, scope=None):
    """보이는 버튼/라벨 중 텍스트가 맞는 것을 safe_click. 성공한 텍스트 반환."""
    sc = scope or page
    end = time.time() + timeout
    while time.time() < end:
        for t in texts:
            for loc in (sc.get_by_role("button", name=t, exact=exact), sc.get_by_text(t, exact=exact)):
                try:
                    for i in range(min(loc.count(), 6)):
                        el = loc.nth(i)
                        if el.is_visible():
                            safe_click(el)
                            return t
                except ClipError:
                    raise
                except Exception:  # noqa: BLE001
                    continue
        time.sleep(0.4)
    raise ClipError(f"클릭할 요소를 못 찾음: {texts}")


# 덤프 JS: DOM 속성만 읽는다. 쿠키·localStorage·input value 는 읽지 않는다.
DUMP_JS = """() => {
  const vis = e => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
  const txt = e => (e.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 80);
  const cls = x => { const c = x.className; return String(c && c.baseVal !== undefined ? c.baseVal : c || '').slice(0, 200); };
  const pre = (e, p) => { const o = {}; for (const a of e.attributes) if (a.name.startsWith(p)) o[a.name] = a.value.slice(0, 120); return o; };
  const par = x => x ? {tag: x.tagName, cls: cls(x), role: x.getAttribute('role') || ''} : null;
  const info = e => { const r = e.getBoundingClientRect(); const p = e.parentElement;
    return {tag: e.tagName, type: e.type || '', name: e.name || '', id: e.id || '', cls: cls(e),
      role: e.getAttribute('role') || '', aria: pre(e, 'aria-'), data: pre(e, 'data-'),
      placeholder: e.placeholder || '', maxlength: (e.maxLength > 0 && e.maxLength < 1e6) ? e.maxLength : null,
      required: !!e.required, disabled: !!e.disabled || e.getAttribute('aria-disabled') === 'true',
      checked: (e.type === 'checkbox' || e.type === 'radio') ? !!e.checked : null,
      text: txt(e), visible: vis(e), box: {w: Math.round(r.width), h: Math.round(r.height)},
      parent2: [par(p), par(p && p.parentElement)]}; };
  const q = 'input,textarea,select,button,[role],[contenteditable=true],label,img,[aria-label],a[href]';
  const els = [...document.querySelectorAll(q)].slice(0, 600);
  const lines = (document.body.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean);
  return {
    url: location.origin + location.pathname, title: document.title,
    elements: els.map(info),
    iframes: [...document.querySelectorAll('iframe')].map(f => ({src: (f.src || '').split('?')[0], name: f.name || ''})),
    labels: [...document.querySelectorAll('label')].map(txt).filter(Boolean).slice(0, 60),
    buttons: [...document.querySelectorAll('button,[role=button]')].map(txt).filter(Boolean).slice(0, 100),
    selects: [...document.querySelectorAll('select')].map(s => ({name: s.name || s.id || '',
      options: [...s.options].map(o => o.text.trim()).slice(0, 60)})),
    links: [...document.querySelectorAll('a[href]')].map(a => ({text: txt(a), href: (a.getAttribute('href') || '').split('?')[0]})).slice(0, 60),
    text_lines: lines.slice(0, 160),
    limit_lines: lines.filter(s => /(제한|이하|이상|MB|GB|분|초|해상도|코덱|mp4|MP4)/.test(s)).slice(0, 40)
  };
}"""


def dump_page(page, rep: dict, stage: str = "page") -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    try:
        data = page.evaluate(DUMP_JS)
    except Exception as e:  # noqa: BLE001
        data = {"error": str(e)[:200], "url": page.url.split("?")[0]}
    base = OUT_DIR / f"dump_{stamp}_{stage}"
    base.with_suffix(".json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        page.screenshot(path=str(base.with_suffix(".png")))
        rep.setdefault("screenshots", []).append(str(base.with_suffix(".png")))
    except Exception:  # noqa: BLE001
        pass
    rep.setdefault("dumps", []).append(str(base.with_suffix(".json")))
    log(f"덤프 저장: {base.with_suffix('.json').name}")
    return data


def read_contents(page, rep: dict, tag: str) -> dict:
    """클립 스튜디오 콘텐츠 목록의 텍스트 줄을 읽는다(제목만). 목록 링크를 못 찾으면 reason 기록. 실패해도 진행."""
    res: dict = {"lines": None, "reason": None}
    try:
        try:
            page.goto(STUDIO_URL, wait_until="domcontentloaded", timeout=30000)
        except Exception as e:  # noqa: BLE001
            # 실측 2026-12-28: draft 페이지에서 루트로 가면 사이트 리다이렉트가 먼저 끊어 ERR_ABORTED — 도착 URL 이 스튜디오면 계속
            if "ERR_ABORTED" not in str(e):
                raise
            page.wait_for_timeout(2500)
            if STUDIO_URL not in page.url:
                raise
        page.wait_for_timeout(2000)
        href = page.evaluate("""() => { const a = [...document.querySelectorAll('a[href]')]
            .find(x => x.pathname === '/web/contents'); return a ? a.href.split('?')[0] : null; }""")
        if not href:
            res["reason"] = "목록 링크를 못 찾음"
            return res
        try:
            page.goto(href, wait_until="domcontentloaded", timeout=30000)
        except Exception as e:  # noqa: BLE001
            if "ERR_ABORTED" not in str(e):
                raise
            page.wait_for_timeout(2500)
            if "/web/contents" not in page.url:
                try:
                    page.goto(href, wait_until="commit", timeout=30000)
                except Exception as e2:  # noqa: BLE001   실측: 재시도도 ERR_ABORTED 면 리다이렉트가 끝난 뒤 URL 로 판단
                    if "ERR_ABORTED" not in str(e2):
                        raise
                page.wait_for_timeout(3000)
                if "/web/contents" not in page.url:   # 실측: draft 화면에선 주소 이동이 막힘 → 사이드바 링크 클릭(SPA 이동)
                    page.evaluate("() => { const a = [...document.querySelectorAll('a[href]')].find(x => x.pathname === '/web/contents'); if (a) a.click(); }")
                    page.wait_for_timeout(3500)
                if "/web/contents" not in page.url:
                    raise RuntimeError("목록 이동 실패: " + page.url.split("?")[0])
        page.wait_for_timeout(3000)
        res["path"] = href.replace(STUDIO_URL, "")
        res["lines"] = page.evaluate("""() => ((document.querySelector('main') || document.body).innerText || '')
            .split('\\n').map(s => s.trim()).filter(s => s.length > 1).slice(0, 80)""")
        dump_page(page, rep, f"contents_{tag}")
    except Exception as e:  # noqa: BLE001
        res["reason"] = f"{type(e).__name__}: {str(e)[:120]}"
    return res


def close_popups(page) -> int:
    n = 0
    for _ in range(3):
        loc = page.locator(", ".join(sels("popup_close"))).first if sels("popup_close") else None
        if loc is None or not loc.count() or not loc.is_visible():
            break
        safe_click(loc)                  # '닫기'(aria-label)만. 다시 보지 않기 류는 safe_click 이 거부
        page.wait_for_timeout(500)
        n += 1
    return n


def offline_guard(page) -> bool:
    """페이지가 열린 직후 navigator.onLine 이 False 면 True(오프라인). 평가 실패는 온라인으로 간주."""
    try:
        return page.evaluate("() => navigator.onLine") is False
    except Exception:  # noqa: BLE001
        return False


def open_upload(page, rep: dict, dump: bool = False) -> tuple[bool, dict]:
    if offline_guard(page):
        print("[naver_clip] navigator.onLine=false — 네트워크 오프라인, 업로드 중단")
        return False, {"reason": "offline", "navigator_onLine": False, "url": page.url}
    closed = close_popups(page)
    if dump:
        dump_page(page, rep, "dashboard")
    if "/web/upload" not in page.url:
        btn = find(page, "entry", rep)
        if btn is None:
            return False, {"selector_unknown": sels("entry"), "url": page.url}
        safe_click(btn)
        page.wait_for_timeout(1000)
        if dump:
            dump_page(page, rep, "entry_menu")
        item = find(page, "entry_menu", rep)
        if item is None:
            return False, {"selector_unknown": sels("entry_menu"), "url": page.url}
        safe_click(item)                   # 동영상 업로드 → /web/upload (파일 선택기는 안 뜸, 실측)
        try:
            page.wait_for_url("**/web/upload*", timeout=10000)
        except Exception:  # noqa: BLE001
            return False, {"reason": "업로드 화면으로 이동 못 함", "url": page.url}
    return True, {"url": page.url.split("?")[0], "popups_closed": closed}


def attach_video(page, video: Path, rep: dict) -> tuple[bool, dict]:
    inp = page.locator(", ".join(sels("file_input"))).first
    if not inp.count():
        return False, {"selector_unknown": sels("file_input")}
    inp.set_input_files(str(video))
    return True, {"file": video.name}


def wait_upload(page, budget: Budget, limit: float = 90.0) -> tuple[bool, dict]:
    """파일 선택 뒤 설명 입력칸이 나타나면 폼이 열린 것(실측: 25초 안에 열림)."""
    end = time.time() + min(limit, max(budget.left(), 1))
    n = 0
    sel = ", ".join(sels("description") or ["textarea"])
    while time.time() < end:
        loc = page.locator(sel).first
        if loc.count() and loc.is_visible():
            return True, {"waited_s": n * 3}
        n += 1
        if n % 5 == 0:
            log(f"업로드 폼 대기 {n * 3}s")
        page.wait_for_timeout(3000)
    return False, {"reason": "upload_form_timeout", "selector_unknown": sels("description")}


def _pick_option(page, text: str, timeout: float = 5.0) -> bool:
    """열린 드롭다운에서 text 와 정확히 일치하는 옵션 하나를 고른다(category_option → role=option → 텍스트 일치)."""
    end = time.time() + timeout
    rx = re.compile(rf"^\s*{re.escape(text)}\s*$")
    while time.time() < end:
        locs = [page.locator(sels("category_option")[0]).filter(has_text=rx)] if sels("category_option") else []
        locs += [page.get_by_role("option", name=text, exact=True), page.get_by_text(text, exact=True)]
        for loc in locs:
            try:
                for i in range(min(loc.count(), 6)):
                    el = loc.nth(i)
                    if el.is_visible():
                        safe_click(el)
                        page.wait_for_timeout(400)
                        return True
            except ClipError:
                raise
            except Exception:  # noqa: BLE001
                continue
        time.sleep(0.3)
    return False


def pick_dropdown(page, key: str, option: str, rep: dict) -> tuple[bool, dict]:
    trig = find(page, key, rep, 3.0)
    if trig is None:
        return False, {"selector_unknown": sels(key)}
    safe_click(trig)
    page.wait_for_timeout(500)
    if not _pick_option(page, option):
        return False, {"reason": f"옵션 '{option}' 를 못 찾음", "key": key}
    return True, {"picked": option}


def fill_description(page, text: str, rep: dict) -> tuple[bool, dict]:
    loc = find(page, "description", rep)
    if loc is None:
        return False, {"selector_unknown": sels("description")}
    loc.fill(text)
    return True, {"chars": len(text)}


def set_ai_use(page, want: bool, rep: dict) -> tuple[bool, dict]:
    sw = find(page, "ai_use", rep, 3.0)
    if sw is None:
        return False, {"selector_unknown": sels("ai_use")}
    before = sw.get_attribute("aria-checked")
    if want and before != "true":
        safe_click(sw)
        page.wait_for_timeout(400)
    after = sw.get_attribute("aria-checked")
    return (after == "true") == want, {"aria_checked_before": before, "aria_checked_after": after}


def pick_cover(page, idx: int, rep: dict) -> tuple[bool, dict]:
    items = sels("cover_item")
    if not items:
        return True, {"cover_skipped": True, "note": "cover_item 셀렉터 미확인(기본 선택 유지)", "wanted": idx}
    loc = page.locator(items[0]).nth(max(idx - 1, 0))
    if not loc.count():
        return False, {"selector_unknown": items, "wanted": idx}
    safe_click(loc)
    return True, {"picked_index": idx}


def attach_product(page, name: str | None, rep: dict) -> tuple[bool, dict]:
    if not name:
        return True, {"product_tag_skipped": "상품 미지정"}
    if not (sels("product_tag") and sels("product_pick")):
        return True, {"product_tag_skipped": "쇼핑커넥트 패널 셀렉터 미확인"}
    tag = find(page, "product_tag", rep, 3.0)
    if tag is None:
        return False, {"selector_unknown": sels("product_tag")}
    safe_click(tag)
    page.wait_for_timeout(800)
    card = page.locator(f"xpath=//*[contains(normalize-space(.), {json.dumps(name, ensure_ascii=False)}) "
                        "and .//button[contains(normalize-space(.), '선택')]]").last
    if not card.count():
        return False, {"reason": f"product_blocked_no_items: '{name}' 를 최근 링크 발급 상품에서 못 찾음"}
    safe_click(card.locator("button", has_text="선택").first)
    return True, {"picked": name}


def extract_public_url(page, timeout: float = 40.0) -> str | None:
    end = time.time() + timeout
    rx = re.compile(r"https://naver\.me/[A-Za-z0-9]+")
    while time.time() < end:
        try:
            m = rx.search(page.content())
            if m:
                return m.group(0)
            for a in page.locator("a[href*='naver.me'], input[value*='naver.me']").all():
                v = a.get_attribute("href") or a.get_attribute("value") or ""
                m = rx.search(v)
                if m:
                    return m.group(0)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1.0)
    return None


DISCARD_TEXTS = ("나가기", "폐기", "그만두기", "중단", "확인", "예")


def cancel_form(page, rep: dict) -> dict:
    """`취소` 로 폼을 닫는다. 확인창이 뜨면 폐기/나가기 쪽만 누른다(임시저장 포함 문구는 safe_click 이 거부)."""
    out = {"cancelled": False, "dialog_text": None}
    btn = find(page, "cancel", rep, 2.0)
    if btn is None:
        btn = page.get_by_role("button", name="취소", exact=True).first
        if not btn.count():
            out["note"] = "취소 버튼 없음 → 브라우저 닫기로 정리"
            return out
    try:
        safe_click(btn)
        out["cancelled"] = True
        page.wait_for_timeout(1000)
        dlg = page.locator("[role=dialog], [role=alertdialog], [class*=Modal], [class*=Dialog], [class*=Popup]").first
        if dlg.count() and dlg.is_visible():
            out["dialog_text"] = (dlg.inner_text(timeout=2000) or "").strip()[:200]
            dump_page(page, rep, "cancel_dialog")
            for t in DISCARD_TEXTS:
                b = dlg.get_by_role("button", name=t, exact=True)
                if b.count() and b.first.is_visible():
                    safe_click(b.first)
                    out["dialog_clicked"] = t
                    page.wait_for_timeout(800)
                    break
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {str(e)[:120]}"
    return out


def fill_form(page, spec: dict, payload: dict, rep: dict, step, publish: bool) -> bool:
    """폼 채우기(설명→카테고리→커버→AI→상품). 각 단계 결과는 steps[] 에 남는다. 등록은 여기서 누르지 않는다."""
    if not step("description", fill_description(page, payload["clip_text"], rep)):
        return False
    if sels("category1") and sels("category2"):
        if not step("category1", pick_dropdown(page, "category1", spec["category1"], rep)):
            return False
        page.wait_for_timeout(600)
        if not step("category2", pick_dropdown(page, "category2", spec["category2"], rep)):
            return False
    else:
        step("category1", (True, {"skipped": "셀렉터 미확인"}))
        step("category2", (True, {"skipped": "셀렉터 미확인"}))
    if not step("cover", pick_cover(page, int(spec.get("cover_index") or 1), rep)):
        return False
    if not step("ai_use", set_ai_use(page, bool(spec.get("ai_use", True)), rep)):
        return False
    if not step("product", attach_product(page, spec.get("product_name"), rep)):
        return False
    return True


def click_publish(page, rep: dict, need_product: bool = False) -> tuple[bool, dict]:
    """publish 모드 + publish_allowed 통과 시에만 호출된다. 이 모듈에서 `등록` 을 누르는 유일한 곳."""
    ok, why = publish_allowed(need_product=need_product)
    if not ok:
        return False, {"reason": "publish_blocked_selectors", "why": why}
    btn = find(page, "publish", rep)
    if btn is None:
        return False, {"selector_unknown": sels("publish")}
    safe_click(btn, allow_publish=True)
    return True, {"clicked": "publish"}


# --------------------------------------------------------------------- dump-form
def _opened(page, key: str, rep: dict, stage: str, probes: dict) -> bool:
    loc = find(page, key, rep, 3.0)
    if loc is None:
        probes[f"{stage}_trigger"] = "셀렉터로 못 찾음"
        return False
    try:
        safe_click(loc)
    except ClipError as e:
        probes[f"{stage}_trigger"] = str(e)
        return False
    page.wait_for_timeout(800)
    return True


def delete_new_draft(page, rep: dict, filename: str, before_lines: list[str] | None) -> dict:
    """우리가 방금 올려 생긴 초안(파일명 일치 + 업로드 전 목록에 없음)만 지운다. 확인창 문구를 덤프한 뒤 삭제 쪽만 누른다."""
    out: dict = {"target": filename, "deleted": False}
    if before_lines is None or any(filename in x for x in before_lines):
        out["skipped"] = "삭제 대상이 업로드 전부터 있었거나 비교 목록 없음 → 건드리지 않음"
        return out
    marked = page.evaluate("""(fn) => {
        const rows = [...document.querySelectorAll('*')].filter(e => e.children.length === 0 && (e.textContent || '').trim() === fn);
        if (rows.length !== 1) return rows.length;
        let e = rows[0];
        while (e && e.parentElement) {
          const bs = [...e.querySelectorAll('button,[role=button]')].filter(x => /더보기|관리/.test((x.innerText || '') + (x.getAttribute('aria-label') || '')));
          if (bs.length > 1) return 'ambiguous';
          if (bs.length === 1) { if (!/초안/.test(e.innerText || '')) return 'not-draft'; bs[0].setAttribute('data-clipdel', '1'); return 'ok'; }
          e = e.parentElement;
        }
        return 'no-row-menu'; }""", filename)
    out["row_match"] = marked
    if marked != "ok":
        return out
    opened = _open_row_menu(page)
    dump_page(page, rep, "row_menu")
    if not opened or not _click_menu_item(page, "삭제"):
        out["skipped"] = "행 메뉴에 '삭제' 없음"
        page.keyboard.press("Escape")
        return out
    return _confirm_delete_dialog(page, rep, out)


_DLG_CANCEL = "button[class*=page_dialogCancelBtn]"
_DLG_CONFIRM = "button[class*=page_dialogConfirmBtn]"


def _confirm_delete_dialog(page, rep: dict, out: dict) -> dict:
    """행 메뉴에서 '삭제' 를 누른 뒤 확인창의 삭제/확인만 누른다."""
    page.wait_for_timeout(800)
    # 실측 2026-12-28: "클립을 삭제할까요? / 삭제하면 되돌릴 수 없습니다." 버튼 page_dialogCancelBtn·page_dialogConfirmBtn(Danger)
    ok_btn = page.locator(_DLG_CONFIRM).locator("visible=true")
    out["dialog_text"] = page.locator("[class*=page_dialog]").first.inner_text(timeout=2000).strip()[:200] if page.locator("[class*=page_dialog]").count() else None
    dump_page(page, rep, "delete_dialog")
    if ok_btn.count() == 1 and "삭제" in (out["dialog_text"] or ""):
        ok_btn.first.click()
        out["deleted"] = True
        page.wait_for_timeout(1500)
    return out


# --------------------------------------------------------------------- 임시저장 수정·삭제 (channel_ops 연결)
DRAFT_URL = STUDIO_URL + "/web/draft/{id}"
_DRAFT_ID = re.compile(r"[\w-]{4,64}")


def draft_id_of(post_id) -> str:
    """post_id 는 draft id 또는 /web/draft/<id> 주소만 허용. 공개 클립 주소·빈 값은 거부."""
    s = str(post_id or "").strip()
    m = re.search(r"/web/draft/([\w-]+)", s)
    did = m.group(1) if m else s
    if not _DRAFT_ID.fullmatch(did) or "/" in s and not m:
        raise ClipError("post_id 는 임시저장 draft id(또는 /web/draft/<id> 주소)여야 함 — 공개 클립은 대상 아님")
    return did


def _first_line(text: str) -> str:
    return (text or "").strip().split("\n", 1)[0].strip()


def _open_draft(page, did: str, rep: dict, confirm_title: str, allow_empty_desc: bool = False) -> tuple[bool, dict]:
    """draft 페이지를 열고 로그인·제목(설명 첫 줄) 정확 일치를 확인한다. 불일치면 아무것도 건드리지 않는다."""
    page.goto(DRAFT_URL.format(id=did), wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(2500)
    cls = classify_now(page)
    if cls != "ok":
        return False, {"status": cls}
    close_popups(page)
    if "/web/draft/" not in page.url:
        return False, {"status": "not_a_draft", "url": page.url.split("?")[0]}
    loc = find(page, "description", rep, 8.0)
    if loc is None:
        return False, {"status": "selector_unknown", "selector_unknown": sels("description")}
    cur = _first_line(loc.input_value())
    if allow_empty_desc and not cur:
        return True, {"loc": loc, "empty_desc": True}   # 설명 없는 초안은 목록 행 제목=파일명. 호출자가 목록 행 일치를 따로 검증
    if cur != confirm_title:
        return False, {"status": "title_mismatch", "found_title": cur}
    return True, {"loc": loc}


def update_draft(page, post_id, spec: dict, confirm_title: str) -> dict:
    """임시저장 클립의 설명·카테고리·AI 활용을 고쳐 다시 `임시저장` 한다. `등록` 은 누르지 않는다."""
    did, rep = draft_id_of(post_id), {"steps": [], "selector_map": {}, "screenshots": [], "dumps": []}
    ok, det = _open_draft(page, did, rep, confirm_title)
    if not ok:
        return {"ok": False, **det}
    payload = build_payload(Path(spec.get("video") or "x.mp4"), spec, title=spec.get("title"),
                            description=spec.get("description"), tags=spec.get("tags"))
    if not fill_description(page, payload["clip_text"], rep)[0]:
        return {"ok": False, "status": "selector_unknown"}
    if spec.get("category1") and sels("category1") and sels("category2"):
        if not pick_dropdown(page, "category1", spec["category1"], rep)[0]:
            return {"ok": False, "status": "category_failed"}
        page.wait_for_timeout(600)
        if spec.get("category2") and not pick_dropdown(page, "category2", spec["category2"], rep)[0]:
            return {"ok": False, "status": "category_failed"}
    if "ai_use" in spec and not set_ai_use(page, bool(spec["ai_use"]), rep)[0]:
        return {"ok": False, "status": "ai_use_failed"}
    ok, det = click_draft(page, rep)
    return {"ok": ok, "status": "draft_saved" if ok else "draft_not_saved", "draft_id": did,
            "url": rep.get("draft_url"), "no_url_ok": True}


def delete_draft(page, post_id, confirm_title: str) -> dict:
    """draft 한 건 삭제. draft 페이지의 제목 정확 일치 → 콘텐츠 목록에서 같은 제목의 '초안' 행이 정확히 1개일 때만 삭제.
    공개 클립(초안 표시 없음)·중복 제목은 건드리지 않는다."""
    did, rep = draft_id_of(post_id), {"steps": [], "selector_map": {}, "screenshots": [], "dumps": []}
    ok, det = _open_draft(page, did, rep, confirm_title, allow_empty_desc=True)
    if not ok:
        return {"ok": False, **det}
    cl = read_contents(page, rep, "before_delete")
    if cl.get("lines") is None:
        return {"ok": False, "status": "list_unreadable", "reason": cl.get("reason")}
    marked = page.evaluate("""(t) => {
        const rows = [...document.querySelectorAll('*')].filter(e => e.children.length === 0 && (e.textContent || '').trim().split('\\n')[0].trim() === t);
        if (rows.length !== 1) return rows.length ? 'duplicate' : 'not-found';
        let e = rows[0];
        while (e && e.parentElement) {
          const bs = [...e.querySelectorAll('button,[role=button]')].filter(x => /더보기|관리/.test((x.innerText || '') + (x.getAttribute('aria-label') || '')));
          if (bs.length > 1) return 'ambiguous';
          if (bs.length === 1) { if (!/초안/.test(e.innerText || '')) return 'not-draft'; bs[0].setAttribute('data-clipdel', '1'); return 'ok'; }
          e = e.parentElement;
        }
        return 'no-row-menu'; }""", confirm_title)
    if marked != "ok":
        return {"ok": False, "status": "row_" + str(marked).replace("-", "_")}
    if not _open_row_menu(page) or not _click_menu_item(page, "삭제"):
        page.keyboard.press("Escape")
        return {"ok": False, "status": "no_delete_menu"}
    out = _confirm_delete_dialog(page, rep, {"deleted": False})
    return {"ok": bool(out["deleted"]), "status": "deleted" if out["deleted"] else "delete_not_confirmed",
            "dialog_text": out.get("dialog_text")}


def confirm_public_row(page, title: str, rep: dict) -> bool:
    """콘텐츠 목록에서 제목이 정확히 일치하고 상태가 '공개' 인 행이 있는지 읽기만 한다(클릭 없음)."""
    if not title or read_contents(page, rep, "after_publish").get("lines") is None:
        return False
    return bool(page.evaluate("""(t) => [...document.querySelectorAll('*')].some(e => {
        if (e.children.length || (e.textContent || '').trim().split('\\n')[0].trim() !== t) return false;
        let r = e; for (let i = 0; i < 8 && r.parentElement; i++) { r = r.parentElement; if (r.tagName === 'TR') break; }
        return /공개/.test(r.innerText || '') && !/초안/.test(r.innerText || ''); })""", title))


def read_public_url(page, title: str, rep: dict) -> str | None:
    """목록의 '공개' 행 → 수정 화면을 열어 naver.me 링크만 읽고 저장 없이 나온다(실측 2026-12-29: 수정 화면에 링크 표시)."""
    js = _ROW_JS.replace("!/초안/.test(e.innerText || '')", "!/공개/.test(e.innerText || '') || /초안/.test(e.innerText || '')")
    if page.evaluate(js, title) != "ok" or not _open_row_menu(page) or not _click_menu_item(page, "수정"):
        return None
    page.wait_for_timeout(2500)
    url = extract_public_url(page, timeout=10.0) if "/web/clip/" in page.url else None
    try:
        page.goto(STUDIO_URL, wait_until="domcontentloaded", timeout=30000)   # 수정 화면은 저장 없이 이탈
    except Exception:  # noqa: BLE001
        pass
    return url


def update_public_test_clip(page, confirm_title: str, new_description: str) -> dict:
    """공개된 `[TEST]` 더미 클립의 설명(=목록 제목)만 고쳐 다시 `등록` 한다. 같은 제목 '공개' 행이 1개이고
    수정 화면의 설명 첫 줄이 confirm_title 과 정확히 같을 때만. 새 설명도 `[TEST]` 로 시작해야 한다."""
    rep: dict = {"steps": [], "selector_map": {}, "screenshots": [], "dumps": []}
    if not confirm_title.startswith("[TEST]") or not new_description.startswith("[TEST]"):
        return {"ok": False, "status": "not_test_title"}
    if read_contents(page, rep, "before_update_public").get("lines") is None:
        return {"ok": False, "status": "list_unreadable"}
    js = _ROW_JS.replace("!/초안/.test(e.innerText || '')", "!/공개/.test(e.innerText || '') || /초안/.test(e.innerText || '')")
    marked = page.evaluate(js, confirm_title)
    if marked != "ok":
        return {"ok": False, "status": "row_" + str(marked).replace("-", "_")}
    if not _open_row_menu(page) or not _click_menu_item(page, "수정"):
        page.keyboard.press("Escape")
        return {"ok": False, "status": "no_edit_menu"}
    page.wait_for_timeout(2500)
    loc = find(page, "description", rep, 8.0)
    if loc is None or "/web/clip/" not in page.url:
        return {"ok": False, "status": "edit_page_unreachable", "url": page.url.split("?")[0]}
    cur = _first_line(loc.input_value())
    if cur != confirm_title:
        return {"ok": False, "status": "title_mismatch", "found_title": cur}
    loc.fill(new_description)
    ok, det = click_publish(page, rep)
    if not ok:
        return {"ok": False, "status": "publish_blocked", **det}
    page.wait_for_timeout(3000)
    snap(page, "public_updated", rep)
    return {"ok": True, "status": "updated", "screenshots": rep.get("screenshots")}


def delete_public_test_clip(page, confirm_title: str) -> dict:
    """공개된 `[TEST]` 더미 클립 1건 삭제(주열님 2026-12-29 공개 테스트 허용). 제목이 `[TEST]` 로 시작하고 목록에서
    같은 제목 '공개' 행이 정확히 1개일 때만. 그 외 공개 클립은 거부한다(shortcut: 제목 접두 가드만, 운영 클립 삭제는 별도 승인 설계 시점에)."""
    rep: dict = {"steps": [], "selector_map": {}, "screenshots": [], "dumps": []}
    if not confirm_title.startswith("[TEST]") or confirm_title != confirm_title.strip():
        return {"ok": False, "status": "not_test_title"}
    cl = read_contents(page, rep, "before_delete_public")
    if cl.get("lines") is None:
        return {"ok": False, "status": "list_unreadable", "reason": cl.get("reason")}
    marked = page.evaluate(_ROW_JS.replace("!/초안/.test(e.innerText || '')", "!/공개/.test(e.innerText || '') || /초안/.test(e.innerText || '')"),
                           confirm_title)
    if marked != "ok":
        return {"ok": False, "status": "row_" + str(marked).replace("-", "_")}
    if not _open_row_menu(page) or not _click_menu_item(page, "삭제"):
        page.keyboard.press("Escape")
        return {"ok": False, "status": "no_delete_menu"}
    out = _confirm_delete_dialog(page, rep, {"deleted": False})
    if out["deleted"]:
        release_upload()   # [TEST] 더미는 하루 1편 한도에서 뺀다
    return {"ok": bool(out["deleted"]), "status": "deleted" if out["deleted"] else "delete_not_confirmed",
            "dialog_text": out.get("dialog_text"), "screenshots": rep.get("screenshots")}


_ROW_JS = """(t) => {
    const rows = [...document.querySelectorAll('*')].filter(e => e.children.length === 0 && (e.textContent || '').trim().split('\\n')[0].trim() === t);
    if (rows.length !== 1) return rows.length ? 'duplicate' : 'not-found';
    let e = rows[0];
    while (e && e.parentElement) {
      const bs = [...e.querySelectorAll('button,[role=button]')];
      const ms = bs.filter(x => /더보기|관리|메뉴|more/i.test((x.innerText || '') + (x.getAttribute('aria-label') || '') + (x.className || '')));
      if (ms.length > 1) return 'ambiguous';
      if (ms.length === 1) { if (!/초안/.test(e.innerText || '')) return 'not-draft'; ms[0].setAttribute('data-clipdel', '1'); return 'ok'; }
      e = e.parentElement;
    }
    return 'no-row-menu'; }"""


_MENU_ITEM = "button[class*=page_moreMenuItem]"   # 실측 2026-12-28: 행 ⋮(aria-label=더보기) → page_moreMenu 안 '수정'·'삭제'


def _open_row_menu(page) -> bool:
    """표시된 행(data-clipdel)의 ⋮ 메뉴를 연다. 요소 click 으로 안 열리면 좌표 클릭 1회 재시도."""
    btn = page.locator("[data-clipdel='1']").first
    safe_click(btn)
    page.wait_for_timeout(1500)
    if not page.locator(_MENU_ITEM).count():
        bb = btn.bounding_box()
        if bb:
            page.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
            page.wait_for_timeout(1500)
    return page.locator(_MENU_ITEM).count() > 0


def _click_menu_item(page, name: str) -> bool:
    """열린 행 메뉴에서 이름이 정확히 일치하는 항목 1개만 누른다."""
    it = page.locator(_MENU_ITEM).filter(has_text=re.compile(rf"^\s*{re.escape(name)}\s*$"))
    if it.count() != 1:
        return False
    it.first.click()
    return True


def _probe_menu_item(page, rep: dict, name: str) -> dict:
    """메뉴 항목을 눌러 뜨는 화면만 덤프하고 즉시 취소한다(삭제 확정 금지). name: 삭제|수정."""
    res: dict = {"item": name}
    if name not in ("삭제", "수정") or not _click_menu_item(page, name):
        res["clicked"] = False
        return res
    res["clicked"] = True
    page.wait_for_timeout(1200)
    if name == "수정":
        res["url"] = page.url.split("?")[0]
        dump_page(page, rep, "edit_entry")
        return res
    dlg = page.locator("[class*=page_dialog]").first
    res["dialog_text"] = dlg.inner_text(timeout=2000).strip()[:200] if dlg.count() else None
    res["has_confirm_btn"] = page.locator(_DLG_CONFIRM).count()
    dump_page(page, rep, "delete_dialog")
    cancel = page.locator(_DLG_CANCEL).locator("visible=true")
    if cancel.count():
        cancel.first.click(timeout=3000)
        res["cancelled"] = "cancel_button"
    else:
        page.keyboard.press("Escape")
        res["cancelled"] = "escape"
    page.wait_for_timeout(800)
    res["confirm_btn_after_cancel"] = page.locator(_DLG_CONFIRM).locator("visible=true").count()
    return res


def dump_drafts(page, row_title: str | None = None, open_menu: bool = False, probe_item: str | None = None) -> dict:
    """읽기 전용 점검: 콘텐츠 목록 줄·'초안' 행·행 메뉴 항목을 덤프한다. 어떤 메뉴 항목도 누르지 않는다(Escape 로 닫음)."""
    rep: dict = {"steps": [], "selector_map": {}, "screenshots": [], "dumps": []}
    cls = classify_now(page)
    if cls != "ok":
        page.goto(STUDIO_URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(2500)
        cls = classify_now(page)
    if cls != "ok":
        return {"ok": False, "status": cls}
    close_popups(page)
    cl = read_contents(page, rep, "drafts")
    out: dict = {"ok": cl.get("lines") is not None, "status": "dump_drafts_ok" if cl.get("lines") is not None else "list_unreadable",
                 "lines": cl.get("lines"), "dumps": rep["dumps"], "screenshots": rep["screenshots"]}
    if not out["ok"] or not row_title:
        return out
    marked = page.evaluate(_ROW_JS, row_title)
    out["row_match"] = marked
    if marked == "not-found":   # 진단: 제목 앞 8자를 포함하는 리프의 실제 textContent(공백·줄바꿈 포함)를 남긴다
        out["row_candidates"] = page.evaluate(
            """(t) => [...document.querySelectorAll('body *')].filter(e => e.children.length === 0 && (e.textContent || '').includes(t))
                .slice(0, 6).map(e => ({tag: e.tagName, cls: String(e.className || '').slice(0, 40), text: e.textContent}))""", row_title[:8])
    if marked != "ok" or not open_menu:
        return out
    out["menu_opened"] = _open_row_menu(page)
    dump_page(page, rep, "row_menu")
    if out["menu_opened"] and probe_item:
        out["probe"] = _probe_menu_item(page, rep, probe_item)
        return out
    # 메뉴 항목: 짧은 텍스트 리프 중 수정/삭제 류 + 행 버튼 바로 뒤에 새로 뜬 팝업의 모든 짧은 리프(항목 클릭은 하지 않는다)
    out["menu_items"] = page.evaluate("""() => {
        const vis = e => e.offsetParent !== null || getComputedStyle(e).position === 'fixed';
        const leaf = [...document.querySelectorAll('body *')].filter(e => vis(e) && e.children.length === 0);
        const kw = leaf.filter(e => /수정|삭제|편집|공유|복사|이동|숨김|비공개|공개/.test((e.innerText || '').trim()) && (e.innerText || '').trim().length < 14)
            .map(e => ({t: e.innerText.trim(), tag: e.tagName, cls: String(e.className || '').slice(0, 50), parent: String(e.parentElement.className || '').slice(0, 50)}));
        const pop = [...document.querySelectorAll('[role=menu],[role=listbox],[role=dialog],[class*=Layer],[class*=Popup],[class*=Menu],[class*=Dropdown],[class*=Popover],[class*=Tooltip]')]
            .filter(vis).map(e => (e.innerText || '').trim().slice(0, 80)).filter(Boolean);
        return {keyword_leaves: kw.slice(0, 20), popups: pop.slice(0, 10)}; }""")
    page.keyboard.press("Escape")
    out["dumps"], out["screenshots"] = rep["dumps"], rep["screenshots"]
    return out


def launch_retry(pw, prof, headless, *, tries: int = 4, wait_s: float = 8.0, launcher=None, sleep=time.sleep):
    """직전 실행의 Chrome 이 프로필을 놓기 전에 열면 TargetClosedError 로 즉시 죽는다(실측 2026-12-29). 그 오류만 대기 후 재시도."""
    launcher = launcher or nbp.launch
    for i in range(tries):
        try:
            return launcher(pw, prof, headless)
        except Exception as e:  # noqa: BLE001
            if "has been closed" not in str(e) and "TargetClosed" not in type(e).__name__ or i == tries - 1:
                raise
            sleep(wait_s)


def run_with_page(fn, *, profile=None, headless: bool = True) -> dict:
    """로그인 프로필로 브라우저를 열어 fn(page) 실행. 로그인 풀림이면 재시도 없이 needs_login."""
    prof = nbp.find_profile(profile)
    if prof is None:
        return {"ok": False, "status": "needs_login", "error": "프로필을 못 찾음"}
    with nbp._sync_playwright()() as pw:
        ctx = None
        try:
            ctx, _ = launch_retry(pw, prof, headless)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            # 예기치 않은 브라우저 대화상자는 승인하지 않는다. 단 beforeunload(초안 화면 이탈 확인)는 승인 —
            # 거절하면 draft 화면에서 목록 이동이 막혀 삭제가 list_unreadable 로 실패한다(실측 2026-12-28).
            page.on("dialog", lambda d: d.accept() if d.type == "beforeunload" else d.dismiss())
            return fn(page)
        except (nbp.NeedsLogin, Blocked):
            return {"ok": False, "status": "needs_login"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "status": "fail", "error": f"{type(e).__name__}: {str(e)[:160]}"}
        finally:
            if ctx is not None:
                try:
                    ctx.close()
                except Exception:  # noqa: BLE001
                    pass


def dump_form_flow(page, video: Path, spec_hint: dict, budget: Budget, rep: dict, step) -> bool:
    """파일을 골라 폼이 열린 뒤 화면을 단계별로 덤프한다. 등록·임시저장은 누르지 않는다."""
    log("dump-form: 업로드 화면으로")
    if not step("open_upload", open_upload(page, rep, dump=True)):
        return False
    dump_page(page, rep, "upload_page")
    budget.check("attach_video")
    if not step("attach_video", attach_video(page, video, rep)):
        return False
    ok, det = wait_upload(page, budget, 90.0)
    step("wait_upload", (ok, det))
    if not ok:
        rep["status_detail"] = "upload_form_timeout"
        dump_page(page, rep, "form_timeout")
        return False
    page.wait_for_timeout(2500)
    dump_page(page, rep, "form_top")
    probes = rep.setdefault("probes", {})
    # 카테고리: 1차를 열어 옵션 덤프 → 예시 값 선택 → 2차 열어 덤프 → 선택
    if _opened(page, "category1", rep, "category1", probes):
        dump_page(page, rep, "category_panel")
        probes["category1_picked"] = _pick_option(page, spec_hint["category1"], 3.0)
        dump_page(page, rep, "category_after_1")
        if spec_hint["category2"] and _opened(page, "category2", rep, "category2", probes):
            dump_page(page, rep, "category2_panel")
            probes["category2_picked"] = _pick_option(page, spec_hint["category2"], 3.0)
            dump_page(page, rep, "category_after_2")
    # 커버: 두 번째 썸네일을 눌러 선택 표시 변화를 덤프
    items = sels("cover_item")
    if items and page.locator(items[0]).count() >= 2:
        safe_click(page.locator(items[0]).nth(1))
        page.wait_for_timeout(500)
        probes["cover_clicked_index"] = 2
    dump_page(page, rep, "cover_panel")
    # 상품(쇼핑커넥트): 정보 태그 버튼 → 패널 → '최근 링크 발급한 상품'
    if _opened(page, "product_tag", rep, "product", probes):
        dump_page(page, rep, "product_tag_panel")
        try:
            click_text(page, ["최근 링크 발급한 상품"], timeout=2.5)
            page.wait_for_timeout(900)
        except ClipError:
            probes["product_recent_tab"] = "없음"
        pd = dump_page(page, rep, "product_panel")
        n_pick = sum(1 for e in pd.get("elements", []) if e.get("visible") and (e.get("text") or "").strip() == "선택")
        probes["product_pick_buttons"] = n_pick
        if not n_pick:
            probes["product_blocked_no_items"] = True
        page.keyboard.press("Escape")
    # AI 활용 설정: 켜 보고 상태 변화를 덤프(광고·협찬 토글은 건드리지 않는다)
    sw = find(page, "ai_use", rep, 3.0)
    if sw is not None:
        probes["ai_use_before"] = sw.get_attribute("aria-checked")
        if probes["ai_use_before"] != "true":
            safe_click(sw)
            page.wait_for_timeout(500)
        probes["ai_use_after"] = sw.get_attribute("aria-checked")
    dump_page(page, rep, "ai_use")
    dump_page(page, rep, "footer")
    return True


def click_draft(page, rep: dict) -> tuple[bool, dict]:
    """draft 모드 전용: `임시저장` 만 누르고 /web/draft/<id> 로 이동하는지 확인한다. 등록 버튼은 건드리지 않는다."""
    btn = find(page, "draft", rep)
    if btn is None:
        return False, {"selector_unknown": sels("draft")}
    safe_click(btn, allow_draft=True)
    page.wait_for_timeout(2500)
    end = time.time() + 30
    while time.time() < end:
        m = re.search(r"/web/draft/([\w-]+)", page.url)
        if m:
            rep["draft_saved"], rep["draft_id"], rep["draft_url"] = True, m.group(1), page.url.split("?")[0]
            rep["url"] = rep["draft_url"]
            snap(page, "draft_saved", rep)
            return True, {"clicked": "draft", "draft_id": m.group(1), "url": rep["draft_url"]}
        page.wait_for_timeout(1000)
    snap(page, "draft_no_url", rep)
    return False, {"reason": "draft_url_not_reached", "url_now": page.url.split("?")[0]}


def review_flow(page, spec: dict, payload: dict, budget: Budget, rep: dict, step, publish: bool,
                draft: bool = False) -> bool:
    for name, fn in (("attach_video", lambda: attach_video(page, Path(spec["video"]), rep)),
                     ("wait_upload", lambda: wait_upload(page, budget))):
        budget.check(name)
        if not step(name, fn()):
            return False
    page.wait_for_timeout(1500)
    if not fill_form(page, spec, payload, rep, step, publish):
        return False
    snap(page, "review", rep)
    rep["review_screenshot"] = (rep.get("screenshots") or [None])[-1]
    if draft:
        return step("draft", click_draft(page, rep))
    if not publish:
        rep["stopped_at"] = "review"
        return True
    ok = step("publish", click_publish(page, rep, need_product=bool(str(spec.get("product_name") or "").strip())))
    if not ok:
        return False
    url = extract_public_url(page, timeout=10.0)
    rep["public_url"] = url
    rep["published"] = True
    step("public_url", (bool(url), {"url": url}))
    if url:
        return True
    # 실측 2026-12-29: 등록 후 대시보드로 이동하고 naver.me 링크가 없다 → 콘텐츠 목록의 '공개' 행으로 등록 성공을 확인
    title = _first_line(payload.get("clip_text") or spec.get("description") or "")
    row = confirm_public_row(page, title, rep)
    step("public_row", (row, {"title": title}))
    if row:
        rep["public_url"] = read_public_url(page, title, rep)   # 못 읽어도 등록 성공은 유지(url=None)
    return row


# --------------------------------------------------------------------- 실행
def run_browser(mode: str, args, spec: dict | None, payload: dict | None, rep: dict) -> str:
    """브라우저 모드 실행. 상태 문자열 반환(ok 면 모드별 성공 상태)."""
    t_budget = Budget(args.timeout)
    profile = nbp.find_profile(args.profile)
    if profile is None:
        rep["reason"] = "프로필을 못 찾음(집 PC 크롬에서 네이버 로그인 필요)"
        return "needs_login"

    def step(name: str, res: tuple[bool, dict]) -> bool:
        ok, detail = res
        rep["steps"].append({"name": name, "ok": ok, **detail})
        if not ok:
            rep["failed_step"] = name
            if "selector_unknown" in detail:
                rep["selector_unknown"] = detail["selector_unknown"]
        return ok

    sp = nbp._sync_playwright()
    with sp() as pw:
        ctx, desc = launch_retry(pw, profile, args.headless)
        rep["profile_desc"] = desc
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            dialogs: list[str] = []
            page.on("dialog", lambda d: (dialogs.append(f"{d.type}: {d.message[:120]}"), d.accept()))
            page.goto(STUDIO_URL, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3000)
            cls = classify_now(page)
            rep["page"] = rep["url"] = page.url.split("?")[0]
            step("login_check", (cls == "ok", {"classify": cls, "url": rep["url"]}))
            if cls != "ok":
                snap(page, cls, rep)
                return cls
            if args.dump or mode == "dump_form":
                dump_page(page, rep, "login_check")
            if mode == "login_check":
                return "login_ok"
            t_budget.check("open_upload")
            cl = rep["cleanup"] = rep.get("cleanup") or {}
            if mode in ("dump_form", "review"):
                cl["contents_before"] = read_contents(page, rep, "before")
                page.goto(STUDIO_URL, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(1500)
            if mode == "dry_run":
                if not step("open_upload", open_upload(page, rep, dump=bool(args.dump))):
                    snap(page, "open_upload_fail", rep)
                    return "fail"
                found = [k for k in all_keys() if k not in ("file_input",) and find(page, k, rep, 1.0) is not None]
                if page.locator(", ".join(sels("file_input"))).count():
                    found.append("file_input")      # 숨김 input 이라 count 로 확인
                rep["found_elements"] = found
                rep["missing_elements"] = [k for k in all_keys() if k not in found
                                           and k not in ("description", "ai_use", "draft", "publish", "category1",
                                                         "category2", "cover", "cover_item", "product_tag",
                                                         "product_pick", "cancel")]
                snap(page, "dry_run", rep)
                return "dry_run_ok" if "file_input" in found else "fail"
            video = Path(args.video) if mode == "dump_form" else Path(spec["video"])
            hint = {"category1": "리빙, 홈", "category2": ""}
            err = None
            try:
                if mode == "dump_form":
                    ok = dump_form_flow(page, video, hint, t_budget, rep, step)
                elif not step("open_upload", open_upload(page, rep)):
                    snap(page, "open_upload_fail", rep)
                    return "fail"
                else:
                    ok = review_flow(page, spec, payload, t_budget, rep, step, mode == "publish", mode == "draft")
            except Exception as e:  # noqa: BLE001  — 실패해도 아래 정리(취소)는 반드시 수행
                err, ok = e, False
                rep["reason"] = f"{type(e).__name__}: {str(e)[:200]}"
                snap(page, "flow_error", rep)
            if not rep.get("published") and not rep.get("draft_saved"):  # 등록·임시저장 안 한 모든 경우 → 취소로 정리
                cl.update(cancel_form(page, rep))
                if dialogs:
                    cl["browser_dialogs"] = dialogs
                if cl.get("contents_before") is not None:
                    after = read_contents(page, rep, "after")
                    cl["contents_after"] = after
                    b, a = (cl["contents_before"] or {}).get("lines"), after.get("lines")
                    cl["leftover"] = [x for x in (a or []) if b is not None and x not in b]
                    cl["deleted"] = []
                    if mode == "dump_form" and Path(args.video).name in " ".join(cl["leftover"]):
                        cl["delete_attempt"] = delete_new_draft(page, rep, Path(args.video).name, b)
                        if cl["delete_attempt"].get("deleted"):
                            cl["deleted"].append({"title": Path(args.video).name, "at": datetime.now().isoformat(timespec="seconds")})
                        again = read_contents(page, rep, "after_delete")
                        cl["contents_after_delete"] = again
                        cl["leftover"] = [x for x in (again.get("lines") or []) if b is not None and x not in b]
            if err is not None and isinstance(err, (TimeoutError, Blocked, nbp.NeedsLogin)):
                raise err
            if not ok:
                return "fail"
            return ("dump_form_ok" if mode == "dump_form" else "review_ready" if mode == "review"
                    else "draft_saved" if mode == "draft" else "published")
        finally:
            try:
                ctx.close()
            except Exception:  # noqa: BLE001
                pass


def run_mode(mode: str, args, spec: dict | None, payload: dict | None) -> dict:
    t0 = time.time()
    rep: dict = {"mode": mode, "status": "fail", "ok": False, "published": False, "steps": [],
                 "selector_map": {}, "screenshots": [], "dumps": [], "skipped_fields": skip_fields(),
                 "public_url": None, "cleanup": None, "qa": None}
    if payload:
        rep["payload"] = {"title": payload["title"], "hashtag_count": len(payload["hashtags"]),
                          "warnings": payload["warnings"], "video": Path(payload["video"]).name,
                          "size": payload.get("size"), "category": payload.get("category"),
                          "product": payload.get("product"), "product_link": payload.get("product_link")}
    ok_status = {"login_ok", "dry_run_ok", "dump_form_ok", "review_ready", "draft_saved", "published"}
    try:
        status = run_browser(mode, args, spec, payload, rep)
    except TimeoutError as e:
        rep["failed_step"], status = str(e), "timeout"
    except (nbp.NeedsLogin, Blocked):
        status = "needs_login"
    except Exception as e:  # noqa: BLE001
        rep["reason"] = f"{type(e).__name__}: {str(e)[:200]}"
        status = "fail"
    rep["status"] = rep.get("status_detail") if status == "fail" and rep.get("status_detail") else status
    rep["ok"] = status in ok_status
    rep["elapsed_s"] = round(time.time() - t0, 1)
    return rep


def write_report(rep: dict, no_drive: bool) -> None:
    rep = normalize_report({"tool": "naver_clip_uploader", **rep})
    nbp.write_report(rep, name=REPORT_NAME, to_drive=not no_drive)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="네이버 클립 + 쇼핑커넥트 PC 웹 자동 업로더(기본: 게시 안 함)")
    ap.add_argument("--spec", help="클립 스펙 JSON (단독이면 review: 검토 화면에서 멈춤)")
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
    ap.add_argument("--timeout", type=float, default=None, help="전체 상한(초). 기본 300, dump-form 600")
    ap.add_argument("--no-drive", action="store_true")
    ap.add_argument("--dump", action="store_true", help="현재 페이지 구조를 output/naver_clip/ 에 저장")
    ap.add_argument("--row-title", help="--dump-drafts 에서 점검할 행 제목(정확 일치)")
    ap.add_argument("--open-menu", action="store_true", help="--dump-drafts: 행 메뉴를 열어 항목만 덤프(항목 클릭 안 함)")
    ap.add_argument("--probe-item", choices=["삭제", "수정"], help="--dump-drafts --row-title: 메뉴 항목을 눌러 뜨는 화면만 덤프하고 취소(삭제 확정 안 함)")
    ap.add_argument("--headed", action="store_true", help="--dump-drafts: 브라우저 창 표시")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dump-drafts", action="store_true", help="임시저장 목록·행 메뉴 읽기 전용 덤프(수정·삭제·등록 없음)")
    g.add_argument("--login-check", action="store_true", help="로그인만 확인")
    g.add_argument("--dry-run", action="store_true", help="로그인·업로드 화면 요소 확인만")
    g.add_argument("--dump-form", action="store_true", help="파일을 골라 폼 DOM 을 단계별 덤프(게시·임시저장 안 함)")
    g.add_argument("--qa-only", action="store_true", help="4프레임·Whisper 검수만")
    g.add_argument("--draft", action="store_true", help="폼을 채우고 `임시저장` 까지만(등록 클릭 금지)")
    g.add_argument("--publish", action="store_true", help="실제 `등록`(기본 꺼짐, publish_allowed 게이트)")
    return ap


def spec_from_args(args) -> dict:
    """--video/--meta/--title… 구형 호출을 스펙으로 변환(검수 생략)."""
    meta = yu.parse_meta(Path(args.meta).read_text(encoding="utf-8-sig")) if args.meta else None
    desc = Path(args.description_file).read_text(encoding="utf-8-sig") if args.description_file else None
    p = build_payload(Path(args.video), meta, title=args.title, description=desc, tags=args.tags,
                      category=args.category, product=args.product, product_link=args.product_link,
                      cover_index=args.cover_index, ai_use=args.ai_use)
    c1, c2 = split_category(args.category)
    return {"video": str(Path(args.video).resolve()), "description": p["clip_text"], "category1": c1,
            "category2": c2, "product_name": args.product or "", "cover_index": args.cover_index,
            "ai_use": args.ai_use, "skip_qa": True, "eye_checked": False}


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if getattr(args, "dump_drafts", False):
        res = run_with_page(lambda p: dump_drafts(p, args.row_title, args.open_menu or bool(args.probe_item), args.probe_item),
                            profile=args.profile,
                            headless=not args.headed)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else (2 if res.get("status") == "needs_login" else 1)
    mode = resolve_mode(args)
    if args.timeout is None:
        args.timeout = 600.0 if mode == "dump_form" else 300.0
    rep: dict
    spec = payload = None
    if mode in ("login_check", "dry_run"):
        rep = run_mode(mode, args, None, None)
    elif mode == "dump_form":
        v = Path(args.video or "")
        if not v.is_file() or v.suffix.lower() != ".mp4":
            ap.error("--dump-form 은 --video 로 mp4 파일이 필요합니다")
        rep = run_mode(mode, args, None, None)
    else:
        if args.spec:
            spec = load_spec(Path(args.spec))
        elif args.video:
            if not (args.meta or args.title):
                ap.error("--meta 또는 --title 이 필요합니다")
            spec = load_spec_dict(spec_from_args(args))
        else:
            ap.error("--spec 또는 --video 가 필요합니다")
        errs = validate_spec(spec, strict=(mode in ("publish", "qa")))
        if errs:
            rep = {"mode": mode, "ok": False, "status": "invalid_spec", "errors": errs}
        elif mode == "publish" and not publish_allowed(need_product=bool(str(spec.get("product_name") or "").strip()))[0]:
            rep = {"mode": mode, "ok": False, "status": "publish_blocked_selectors",
                   "why": publish_allowed(need_product=bool(str(spec.get("product_name") or "").strip()))[1],
                   "skipped_fields": skip_fields()}
        elif mode == "publish" and uploads_today() >= DAILY_LIMIT:
            rep = {"mode": mode, "ok": False, "status": "limit_reached",
                   "error": f"오늘 이미 {DAILY_LIMIT}편 업로드함 (하루 {DAILY_LIMIT}편 이하)"}
        else:
            w, h = yu.probe_size(Path(spec["video"]))
            okv, why = video_ok({"w": w, "h": h, "bytes": Path(spec["video"]).stat().st_size},
                                max_bytes=MAX_BYTES, max_seconds=MAX_SECONDS)
            payload = build_payload(Path(spec["video"]), None, description=spec["description"],
                                    category=f"{spec.get('category1', '')}/{spec.get('category2', '')}".strip("/"),
                                    product=spec.get("product_name") or None,
                                    product_link=spec.get("product_link") or None,
                                    cover_index=spec["cover_index"], ai_use=spec["ai_use"])
            payload["size"] = f"{w}x{h}"
            qa = None
            if mode == "publish" or (mode == "qa") or not spec.get("skip_qa"):
                qa = run_qa(spec)
            if not okv:
                rep = {"mode": mode, "ok": False, "status": "fail", "failed_step": "video_check", "reason": why}
            elif mode == "qa":
                rep = {"mode": mode, "qa": qa, "ok": qa["ok"], "status": "qa_pass" if qa["ok"] else "qc_failed"}
            elif qa is not None and not qa["ok"]:
                rep = {"mode": mode, "qa": qa, "ok": False, "status": "qc_failed"}
            else:
                rep = run_mode(mode, args, spec, payload)
                rep["qa"] = qa
                if rep.get("published") and rep.get("public_url"):
                    record_upload(rep["public_url"])
    write_report(rep, args.no_drive)
    code = exit_code(rep)
    log(f"결과: status={rep.get('status')} exit={code} published={rep.get('published', False)}")
    return code


if __name__ == "__main__":
    sys.exit(main())
