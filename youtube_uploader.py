"""집 PC 유튜브 0원 자동 업로더 (작업 지시서 #28).

`*_final.mp4` + `*_meta.txt` 만으로 유튜브 스튜디오에
업로드 → 공개 게시 → 고정댓글 작성·고정까지 처리한다.
클라우드 토큰·API 키 없이 집 PC 크롬(전용 프로필)의 로그인 세션만 쓴다.

사용 예:
  # 최초 1회: 전용 크롬 프로필에 직접 로그인 (창이 뜨면 로그인, 최대 10분 대기)
  python youtube_uploader.py --login-check

  # 파싱 + 로그인 + 채널 전환까지만 테스트
  python youtube_uploader.py --video rendered/bollinger_macd_02_final.mp4 \
      --meta rendered/bollinger_macd_02_meta.txt --channel "숫자로 읽는 세상" --dry-run

  # 실제 업로드
  python youtube_uploader.py --video rendered/bollinger_macd_02_final.mp4 \
      --meta rendered/bollinger_macd_02_meta.txt --channel "숫자로 읽는 세상"

종료 코드: 0 성공 · 1 실패 · 2 로그인 필요(needs_login) · 3 이미 업로드됨(--force 로 무시)
결과: rendered/{episode}_upload_report.json (+ 구글 드라이브 shorts-queue/rendered/ 로 복사)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import string
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from studio.pipeline import product_meta

ROOT = Path(__file__).resolve().parent
DEFAULT_PROFILE = ROOT / "chrome_youtube_profile"
REPORT_DIR = ROOT / "rendered"
SHOT_DIR = ROOT / "output" / "youtube_uploader"
STUDIO = "https://studio.youtube.com/"
CHANNELS = ("뜨하하", "숫자로 읽는 세상", "오늘의 리빙픽", "Cozy Block Lofi")

LITTLY_URL = product_meta.LITTLY_URL


def livingpick_note(number: str) -> str:
    """오늘의 리빙픽 설명란·고정댓글 기본 문구 (쿠팡 직링크는 유튜브에서 클릭 불가)."""
    return f"{product_meta.note_block(number)}\n{product_meta.DISCLOSURE}"

TITLE_MAX = 100
DESC_MAX = 5000
COMMENT_MAX = 10000

EXIT_OK, EXIT_FAIL, EXIT_LOGIN, EXIT_DUP = 0, 1, 2, 3


class NeedsLogin(Exception):
    """로그인 풀림 / 2단계 인증 화면. 억지로 재시도하지 않고 멈춘다."""


class UploadError(Exception):
    pass


class NeedsVerification(UploadError):
    """15분 초과 영상인데 채널 전화번호 인증이 안 됨. 사람이 인증해야 하므로 재시도하지 않는다."""


VERIFY_MARKERS = ("우선 전화번호를 인증", "verify your phone number")
# #114: 인증 직후엔 "설정 완료 · 이미 이 기능을 이용할 수 있습니다 · 새로고침" 안내가 뜨고 첨부한 파일이 버려진다
REFRESH_MARKERS = ("이미 이 기능을 이용할 수 있습니다", "You already have access to this feature")


def check_verification(page, wait_s: float = 8.0) -> bool:
    """파일 첨부 직후 팝업 감지. '전화번호 인증' 필요면 예외(#112), '새로고침' 안내면 True(#114)."""
    # visible=true: '확인' 으로 닫힌 이전 팝업이 숨은 채 남아도 새 팝업을 놓치지 않는다 (#115)
    sels = [f"text={m} >> visible=true" for m in VERIFY_MARKERS + REFRESH_MARKERS]
    if first_visible(page, sels, wait_s) is None:
        return False
    if first_visible(page, [f"text={m} >> visible=true" for m in VERIFY_MARKERS], 0) is not None:
        raise NeedsVerification("15분 초과 영상은 채널 전화번호 인증이 필요 (https://www.youtube.com/verify)")
    return True


POPUP_OK_SELECTORS = [
    "[role=dialog] button:has-text('확인') >> visible=true", "ytcp-button:has-text('확인') >> visible=true",
    "button:has-text('확인') >> visible=true", "button:has-text('OK') >> visible=true",
]
ROUND_REST_S = 5 * 60


def attach_video(page, video: Path, channel: str | None = None, attempts: list | None = None,
                 rounds: int = 3, rest_s: int = ROUND_REST_S) -> None:
    """업로드 창을 열고 파일을 넣는다. '새로고침' 안내가 뜨면 (#115) 라운드마다
    ① '확인' 후 같은 창에 재첨부 ② about:blank 를 거쳐 스튜디오를 새로 열고 재첨부, 라운드 사이 5분 휴식."""
    attempts = [] if attempts is None else attempts

    def try_attach(rnd: int, method: str) -> bool:
        if channel:
            cur = current_channel(page)
            if cur != channel:
                raise UploadError(f"채널이 다름 (현재 '{cur}', 원하는 '{channel}') — 올리지 않고 중단")
        box = page.locator("input[type=file]").first
        if method == "same_dialog":
            box.set_input_files([])
        box.set_input_files(str(video))
        blocked = check_verification(page)
        rec = {"round": rnd, "method": method, "at": datetime.now().isoformat(timespec="seconds"),
               "popup": visible_dialog_text(page).split("---")[-1].strip() if blocked else None,
               "shot": screenshot(page, video.stem, f"r{rnd}_{method}")}
        attempts.append(rec)
        log(f"{rnd}라운드 {method}: " + ("'새로고침' 안내" if blocked else "파일 접수"))
        return not blocked

    for rnd in range(1, rounds + 1):
        if rnd > 1:
            log(f"{rest_s // 60}분 쉬고 {rnd}라운드")
            time.sleep(rest_s)
            page.goto("about:blank")
        log(f"업로드 창 열림 ({open_upload_dialog(page)})")
        if try_attach(rnd, "fresh_open"):
            return
        ok_btn = first_visible(page, POPUP_OK_SELECTORS, 5)
        if ok_btn is not None:
            ok_btn.click()
            page.wait_for_timeout(2000)
            if file_picker_ready(page, 5) and try_attach(rnd, "same_dialog"):
                return
        page.goto("about:blank")
        page.wait_for_timeout(2000)
        log(f"업로드 창 열림 ({open_upload_dialog(page)})")
        if try_attach(rnd, "blank_reload"):
            return
    raise UploadError(f"'페이지를 새로고침해 보세요' 안내가 {rounds}라운드 동안 반복됨 (첨부 {len(attempts)}회)")


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


# --------------------------------------------------------------------- 메타 파싱
SECTION_RE = re.compile(r"^\[(.+?)\]\s*$")


def parse_sections(text: str) -> dict[str, str]:
    """`[이름]` 줄로 나뉜 섹션을 {이름: 본문} 으로. 본문 앞뒤 빈 줄은 제거."""
    secs: dict[str, list[str]] = {}
    cur: str | None = None
    for raw in text.replace("\r\n", "\n").lstrip("﻿").split("\n"):
        m = SECTION_RE.match(raw.strip())
        if m:
            cur = m.group(1).strip()
            secs.setdefault(cur, [])
            continue
        if cur is not None:
            secs[cur].append(raw.rstrip())
    return {k: "\n".join(v).strip("\n").strip() for k, v in secs.items()}


def parse_meta(text: str) -> dict:
    """[제목]·[설명]·[고정댓글] 을 꺼낸다. 설명에 해시태그가 없으면 [해시태그] 를 붙인다."""
    secs = parse_sections(text)
    title_block = secs.get("제목", "")
    title = next((ln.strip() for ln in title_block.split("\n") if ln.strip()), "")
    desc = secs.get("설명", "")
    tags = secs.get("해시태그", "").strip()
    if tags and "#" not in desc:
        desc = (desc + "\n\n" + tags).strip()
    pinned = secs.get("고정댓글", "")
    number = secs.get("상품번호", "").strip().strip("[]").removesuffix("번").strip()
    link = next((ln.strip() for ln in secs.get("쿠팡링크", "").split("\n") if ln.strip()), "")
    if number:                                   # 작업 지시서 #85: 직링크 대신 리틀리 안내문을 기본으로
        note = livingpick_note(number)
        if LITTLY_URL not in desc:
            desc = (note + "\n\n" + desc).strip() if desc else note
        if LITTLY_URL not in pinned:
            pinned = (note + "\n\n" + pinned).strip() if pinned else note
    language = secs.get("언어", "").strip().split(chr(10))[0].strip()      # 예: English (작업 지시서 #105)
    video_tags = [t.strip().lstrip("#") for t in secs.get("태그", "").replace(chr(10), ",").split(",") if t.strip()]
    return {"title": title, "description": desc, "pinned_comment": pinned, "hashtags": tags, "language": language,
            "tags": video_tags,
            "product_number": number, "coupang_link": link}


def validate_meta(meta: dict) -> list[str]:
    errs = []
    if not meta["title"]:
        errs.append("[제목] 섹션이 비어 있음")
    if len(meta["title"]) > TITLE_MAX:
        errs.append(f"제목이 {TITLE_MAX}자 초과 ({len(meta['title'])}자)")
    if not meta["description"]:
        errs.append("[설명] 섹션이 비어 있음")
    if len(meta["description"]) > DESC_MAX:
        errs.append(f"설명이 {DESC_MAX}자 초과 ({len(meta['description'])}자)")
    for k, label in (("title", "제목"), ("description", "설명")):
        if "<" in meta[k] or ">" in meta[k]:
            errs.append(f"{label}에 '<' '>' 문자가 있음 (유튜브가 거부함)")
    if len(meta["pinned_comment"]) > COMMENT_MAX:
        errs.append("고정댓글이 너무 김")
    return errs


def episode_of(video: Path) -> str:
    stem = video.stem
    return stem[: -len("_final")] if stem.endswith("_final") else stem


def video_id_of(url: str) -> str | None:
    m = re.search(r"(?:shorts/|youtu\.be/|[?&]v=|/video/)([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else None


def episode_for(video: Path | None, video_url: str | None, episode: str | None) -> str:
    """#264 D: --episode > 영상 파일명 > --video-url 의 영상 id. 아무것도 없으면 ValueError."""
    if episode:
        return episode
    if video is not None:
        return episode_of(video)
    vid = video_id_of(video_url or "")
    if vid:
        return vid
    raise ValueError("에피소드를 정할 수 없음 (--video, --video-url, --episode 중 하나 필요)")


def shorts_url(vid: str) -> str:
    return f"https://youtube.com/shorts/{vid}"


def watch_url(vid: str) -> str:
    return f"https://www.youtube.com/watch?v={vid}"


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def is_login_url(url: str) -> bool:
    u = (url or "").lower()
    return ("accounts.google.com" in u or "/signin" in u or "servicelogin" in u
            or "/challenge" in u or "/v3/signin" in u)


# --------------------------------------------------------------------- 리포트 / 드라이브
def report_path(episode: str) -> Path:
    return REPORT_DIR / f"{episode}_upload_report.json"


def note_alert(rep: dict, episode: str, args=None) -> None:
    """#295: 업로더 직행 경로(롱폼·트레일러)의 qc_failed·고정댓글 실패를 queue/alerts 에 남긴다. 예외 없음, dry-run 무시."""
    try:
        if getattr(args, "dry_run", False) or rep.get("dry_run"):
            return
        st = str(rep.get("status") or "")
        kind = "qc_failed" if st == "qc_failed" else "pin_fail" if st in ("published_pin_failed", "published_pin_unverified") else ""
        if not kind:
            return
        from studio import alerts
        reason = rep.get("error") or (rep.get("qc") or {}).get("reason") or st
        try:
            rp = str(report_path(episode).relative_to(ROOT))
        except ValueError:
            rp = str(report_path(episode))
        alerts.record(kind, episode, str(reason)[:160], rp, source="uploader")
    except Exception:
        pass


def find_drive_rendered() -> Path | None:
    """구글 드라이브 데스크톱의 shorts-queue/rendered 폴더 (worker.py 와 같은 규칙)."""
    try:
        sys.path.insert(0, str(ROOT))
        from studio.worker import find_queue  # type: ignore
        q = find_queue()
    except Exception:
        q = None
        cands = []
        if os.environ.get("SHORTS_QUEUE"):
            cands.append(Path(os.environ["SHORTS_QUEUE"]))
        for c in string.ascii_uppercase:
            for par in ("내 드라이브", "My Drive", "MyDrive"):
                cands.append(Path(f"{c}:/") / par / "shorts-queue")
        for c in cands:
            try:
                if c.is_dir():
                    q = c
                    break
            except OSError:
                continue
    if q is None:
        return None
    d = Path(q) / "rendered"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    return d


def write_report(episode: str, data: dict, to_drive: bool = True) -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    data = {"episode": episode, "finished_at": datetime.now().isoformat(timespec="seconds"), **data}
    p = report_path(episode)
    tmp = p.with_name(p.name + ".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    log(f"리포트 저장: {p}")
    if to_drive:
        d = find_drive_rendered()
        if d is None:
            log("구글 드라이브 shorts-queue 폴더를 못 찾아 드라이브 업로드는 건너뜀")
        else:
            dst = d / p.name
            try:
                t = dst.with_name(dst.name + ".part")
                shutil.copy2(p, t)
                os.replace(t, dst)
                log(f"드라이브 업로드: {dst}")
            except OSError as e:
                log(f"드라이브 복사 실패: {e}")
    return p


def drive_shot(local: str | None, name: str) -> str | None:
    """증빙 캡처를 드라이브 rendered 폴더로 복사해 경로를 돌려준다(실패는 None, 예외 없음)."""
    if not local:
        return None
    d = find_drive_rendered()
    if d is None:
        return None
    try:
        dst = d / name
        tmp = dst.with_name(dst.name + ".part")
        shutil.copy2(local, tmp)
        os.replace(tmp, dst)
        log(f"드라이브 업로드: {dst}")
        return str(dst)
    except OSError as e:
        log(f"드라이브 캡처 복사 실패: {e}")
        return None


def base_report(channel: str | None) -> dict:
    return {"ok": False, "status": "error", "channel": channel, "url": None,
            "pinned_comment": False, "comment_text": None, "error": None}


# --------------------------------------------------------------------- 브라우저
def launch(pw, profile: Path, headless: bool = False):
    profile.mkdir(parents=True, exist_ok=True)
    try:
        return pw.chromium.launch_persistent_context(
            user_data_dir=str(profile),
            channel="chrome",
            headless=headless,
            locale="ko-KR",
            viewport={"width": 1400, "height": 950},
            args=["--disable-blink-features=AutomationControlled"],
            ignore_default_args=["--enable-automation"],
        )
    except Exception as e:
        msg = str(e)
        if ("ProcessSingleton" in msg or "already in use" in msg or "user data directory" in msg.lower()
                or "기존 브라우저 세션" in msg or "existing browser session" in msg.lower()):
            raise UploadError(f"전용 크롬 프로필이 이미 열려 있음 — 그 창을 닫고 다시 실행: {profile}") from e
        raise


def first_visible(page, selectors: list[str], timeout: float = 10.0):
    """여러 후보 셀렉터 중 먼저 보이는 것을 돌려준다. 없으면 None."""
    end = time.time() + timeout
    while True:
        for sel in selectors:
            try:
                loc = page.locator(sel).first
                if loc.count() and loc.is_visible():
                    return loc
            except Exception:
                pass
        if time.time() > end:
            return None
        page.wait_for_timeout(300)


def must(page, selectors: list[str], what: str, timeout: float = 20.0):
    loc = first_visible(page, selectors, timeout)
    if loc is None:
        check_login(page)
        raise UploadError(f"화면에서 '{what}' 을(를) 찾지 못함")
    return loc


def check_login(page) -> None:
    if is_login_url(page.url):
        raise NeedsLogin(f"로그인/2단계 인증 화면: {page.url.split('?')[0]}")


def open_studio(page) -> None:
    page.goto(STUDIO, wait_until="domcontentloaded", timeout=60_000)
    page.wait_for_timeout(2500)
    check_login(page)
    if first_visible(page, ["#avatar-btn", "#create-icon", "ytcp-button#create-icon",
                            "button[aria-label*='만들기']"], 30) is None:
        check_login(page)
        raise UploadError("유튜브 스튜디오가 열리지 않음")


def current_channel(page) -> str:
    loc = first_visible(page, ["ytcp-navigation-drawer #entity-name", "#entity-name",
                               ".entity-name", "#channel-title"], 15)
    return norm(loc.inner_text()) if loc is not None else ""


def ensure_channel(page, want: str) -> str:
    """스튜디오의 현재 채널이 want 가 아니면 프로필 → 계정 전환으로 맞춘다."""
    open_studio(page)
    cur = current_channel(page)
    log(f"현재 채널: {cur or '(확인 불가)'}")
    if cur == want:
        return cur

    switched = False
    # 1) 스튜디오 우측 상단 프로필 → 계정 전환
    try:
        must(page, ["#avatar-btn", "ytcp-account-avatar button", "button#avatar-btn"], "프로필 버튼", 10).click()
        page.wait_for_timeout(800)
        item = first_visible(page, ["text=계정 전환", "text=Switch account", "text=채널 전환"], 5)
        if item is not None:
            item.click()
            page.wait_for_timeout(1500)
            target = first_visible(page, [
                f"ytd-account-item-renderer:has-text('{want}')",
                f"ytcp-account-item:has-text('{want}')",
                f"tp-yt-paper-item:has-text('{want}')",
                f"[role=menuitem]:has-text('{want}')",
            ], 8)
            if target is not None:
                target.click()
                switched = True
    except UploadError:
        pass
    # 2) 대안: 유튜브 채널 전환 페이지
    if not switched:
        page.keyboard.press("Escape")
        log("메뉴에서 채널을 못 찾아 채널 전환 페이지로 시도")
        page.goto("https://www.youtube.com/channel_switcher?next=%2F", wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_timeout(2500)
        check_login(page)
        target = first_visible(page, [
            f"ytd-account-item-renderer:has(#channel-title:text-is('{want}'))",
            f"ytd-account-item-renderer:has-text('{want}')",
            f"text='{want}'",
        ], 15)
        if target is None:
            raise UploadError(f"이 구글 계정에서 '{want}' 채널을 찾지 못함")
        target.click()
    page.wait_for_timeout(3000)
    check_login(page)
    open_studio(page)
    cur = current_channel(page)
    log(f"전환 후 채널: {cur}")
    if cur != want:
        raise UploadError(f"채널 전환 실패 (현재 '{cur}', 원하는 '{want}')")
    return cur


def fill_textbox(page, loc, text: str) -> None:
    """스튜디오 제목/설명 칸(contenteditable)을 비우고 줄바꿈 포함 텍스트 입력."""
    loc.click()
    page.keyboard.press("Control+A")
    page.keyboard.press("Delete")
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        if ln:
            page.keyboard.insert_text(ln)
        if i < len(lines) - 1:
            page.keyboard.press("Shift+Enter")
    page.wait_for_timeout(300)


# Phase 45: 스튜디오 문구가 "검사 완료. 발견된 문제가 없습니다." 로 바뀌어 예전 목록으로는 영영 못 찾았다.
CHECK_OK = ("발견된 문제가 없습니다", "문제가 발견되지 않았습니다", "검사가 완료", "검사 완료",
            "No issues found", "Checks complete")
CHECK_BAD = ("저작권 보호를 받는 콘텐츠", "Copyright-protected content", "저작권 침해 신고",
             "Copyright claim", "콘텐츠 ID", "Content ID claim")
CHECKS_TIMEOUT_DEFAULT = 300   # 쇼츠 검사는 보통 1~2분. 예전 900초는 멈춘 것처럼 보였다.


def wait_checks(page, timeout_s: int, poll_ms: int = 2000, next_grace_s: float = 10.0) -> str:
    """'검사' 단계 대기. 아래 중 하나면 바로 끝낸다.
    - 완료 문구(CHECK_OK)가 보이면 "passed"
    - '다음' 버튼이 켜진 상태로 next_grace_s 초 동안 문제 문구가 안 나오면 "next_enabled"
    문제 문구(CHECK_BAD)가 보이면 UploadError."""
    end = time.time() + timeout_s
    next_since = None
    while time.time() < end:
        txt = dialog_text(page)
        if any(k in txt for k in CHECK_BAD):
            raise UploadError("저작권 검사에서 문제가 발견됨 — 게시하지 않고 비공개 초안으로 둠")
        if any(k in txt for k in CHECK_OK):
            return "passed"
        nxt = first_visible(page, NEXT_SELECTORS, 0)
        if nxt is not None and is_enabled(nxt):
            next_since = next_since or time.time()
            if time.time() - next_since >= next_grace_s:
                return "next_enabled"
        else:
            next_since = None
        page.wait_for_timeout(poll_ms)
    raise UploadError(f"저작권 검사가 {timeout_s}초 안에 끝나지 않음 — 게시하지 않고 초안으로 둠")


# --------------------------------------------------------------------- 업로드 창 단계 넘기기 (Phase 44)
# 세부정보 → 동영상 요소 → 검사 → 공개 상태. 쇼츠는 '동영상 요소' 가 빠질 때도 있어
# 클릭 횟수를 세지 않고 '지금 어느 단계인지' 를 보고 공개 상태가 나올 때까지 '다음' 을 누른다.
NEXT_SELECTORS = [
    "ytcp-uploads-dialog ytcp-button#next-button", "ytcp-uploads-dialog #next-button",
    "ytcp-button#next-button", "#next-button",
    "ytcp-uploads-dialog button:has-text('다음')", "ytcp-uploads-dialog button:has-text('Next')",
    "ytcp-uploads-dialog ytcp-button:has-text('다음')", "ytcp-uploads-dialog ytcp-button:has-text('Next')",
]
DONE_SELECTORS = [
    "ytcp-uploads-dialog ytcp-button#done-button", "ytcp-uploads-dialog #done-button",
    "ytcp-button#done-button", "#done-button",
    "ytcp-uploads-dialog button:has-text('게시')", "ytcp-uploads-dialog button:has-text('저장')",
    "ytcp-uploads-dialog button:has-text('Publish')", "ytcp-uploads-dialog button:has-text('Save')",
]
NOT_KIDS_SELECTORS = [
    "tp-yt-paper-radio-button[name='VIDEO_MADE_FOR_KIDS_NOT_MFK']",
    "tp-yt-paper-radio-button[name='NOT_MADE_FOR_KIDS']",
    "[role=radio][name='VIDEO_MADE_FOR_KIDS_NOT_MFK']",
    "tp-yt-paper-radio-button:has-text('아니요, 아동용이 아닙니다')",
    "tp-yt-paper-radio-button:has-text('아동용이 아닙니다')",
    "tp-yt-paper-radio-button:has-text(\"No, it's not made for kids\")",
]
PUBLIC_SELECTORS = [
    "tp-yt-paper-radio-button[name='PUBLIC']", "[role=radio][name='PUBLIC']",
    "ytcp-uploads-dialog tp-yt-paper-radio-button:has-text('공개'):not(:has-text('비공개')):not(:has-text('일부 공개'))",
    "ytcp-uploads-dialog tp-yt-paper-radio-button:has-text('Public')",
]
# 작업 지시서 #172: 일부 공개(unlisted)·비공개(private) 선택
UNLISTED_SELECTORS = [
    "tp-yt-paper-radio-button[name='UNLISTED']", "[role=radio][name='UNLISTED']",
    "ytcp-uploads-dialog tp-yt-paper-radio-button:has-text('일부 공개')",
    "ytcp-uploads-dialog tp-yt-paper-radio-button:has-text('Unlisted')",
]
PRIVATE_SELECTORS = [
    "tp-yt-paper-radio-button[name='PRIVATE']", "[role=radio][name='PRIVATE']",
    "ytcp-uploads-dialog tp-yt-paper-radio-button:has-text('비공개')",
    "ytcp-uploads-dialog tp-yt-paper-radio-button:has-text('Private')",
]
VISIBILITY_SELECTORS = {"public": PUBLIC_SELECTORS, "unlisted": UNLISTED_SELECTORS, "private": PRIVATE_SELECTORS}
VISIBILITY_LABEL = {"public": "공개", "unlisted": "일부 공개", "private": "비공개"}
STILL_PROCESSING_CLOSE = [
    "ytcp-uploads-still-processing-dialog #close-button",
    "ytcp-uploads-still-processing-dialog ytcp-button:has-text('닫기')",
    "ytcp-uploads-still-processing-dialog ytcp-button:has-text('Close')",
]
# 단계 표식: 앞에 있는 것부터 검사 (공개 상태가 보이면 바로 그 단계)
STEP_MARKERS = [
    ("visibility", ["tp-yt-paper-radio-button[name='PUBLIC']", "ytcp-uploads-review"]),
    ("checks", ["ytcp-uploads-checks"]),
    ("elements", ["ytcp-uploads-video-elements"]),
    ("details", ["ytcp-uploads-dialog #title-textarea", "ytcp-video-metadata-editor-basics"]),
]
_ENABLED_JS = """el => {
  const b = el.matches('button') ? el : (el.querySelector('button') || el);
  const off = x => x.hasAttribute('disabled') || x.getAttribute('aria-disabled') === 'true' || x.disabled === true;
  return !(off(el) || off(b));
}"""


def is_enabled(loc) -> bool:
    try:
        return bool(loc.evaluate(_ENABLED_JS))
    except Exception:
        try:
            return loc.is_enabled()
        except Exception:
            return False


def is_checked(loc) -> bool:
    try:
        return (loc.get_attribute("aria-checked") == "true" or loc.get_attribute("checked") is not None
                or loc.get_attribute("active") is not None)
    except Exception:
        return False


def robust_click(page, loc) -> bool:
    """보통 클릭 → (가림막이 있으면) 강제 클릭 → 자바스크립트 클릭 순서로 시도."""
    for how in ("normal", "force", "js"):
        try:
            if how == "normal":
                loc.scroll_into_view_if_needed(timeout=3000)
                loc.click(timeout=5000)
            elif how == "force":
                loc.click(timeout=5000, force=True)
            else:
                loc.evaluate("el => (el.querySelector('button') || el).click()")
            return True
        except Exception:
            close_popups(page)
    return False


def click_when_enabled(page, selectors: list[str], what: str, timeout: float = 60.0) -> bool:
    """버튼이 보이고 disabled 가 풀릴 때까지 기다렸다 누른다. 끝까지 안 풀리면 False."""
    end = time.time() + timeout
    while time.time() < end:
        loc = first_visible(page, selectors, 2)
        if loc is not None and is_enabled(loc):
            return robust_click(page, loc)
        page.wait_for_timeout(700)
    log(f"'{what}' 버튼이 {int(timeout)}초 동안 눌리지 않는 상태(disabled)")
    return False


def upload_step(page) -> str:
    for name, sels in STEP_MARKERS:
        if first_visible(page, sels, 0.1) is not None:
            return name
    return "unknown"


def ensure_not_for_kids(page, timeout: float = 5.0) -> bool:
    """'아니요, 아동용이 아닙니다' 가 선택돼 있지 않으면 고른다 (필수 항목이라 비어 있으면 '다음' 이 막힘)."""
    loc = first_visible(page, NOT_KIDS_SELECTORS, timeout)
    if loc is None:
        return False
    if not is_checked(loc):
        robust_click(page, loc)
        page.wait_for_timeout(500)
        log("'아동용 아님' 선택")
    return is_checked(loc)


LANGUAGE_LABELS = {"English": ("영어", "English"), "en": ("영어", "English")}


def set_video_language(page, language: str) -> bool:
    """'더보기'(Show more) 의 동영상 언어 드롭다운을 고른다. 실패해도 업로드는 계속(경고만)."""
    if not language:
        return False
    try:
        more = first_visible(page, ["ytcp-button#toggle-button", "#toggle-button",
                                    "ytcp-button:has-text('더보기')", "ytcp-button:has-text('Show more')"], 3)
        if more is not None:
            robust_click(page, more)
            page.wait_for_timeout(800)
        dd = first_visible(page, ["ytcp-form-language-input ytcp-dropdown-trigger",
                                  "ytcp-form-language-input #trigger", "ytcp-form-language-input"], 4)
        if dd is None:
            log(f"동영상 언어 드롭다운을 못 찾음 — 수동 확인 필요 ({language})")
            return False
        robust_click(page, dd)
        page.wait_for_timeout(600)
        labels = LANGUAGE_LABELS.get(language, (language,))
        opt = first_visible(page, [f"tp-yt-paper-item:text-is('{x}')" for x in labels]
                            + [f"yt-formatted-string:text-is('{x}')" for x in labels]
                            + [f"tp-yt-paper-item:has-text('{x}')" for x in labels], 4)
        if opt is None:
            log(f"언어 항목 '{language}' 없음 — 수동 확인 필요")
            return False
        robust_click(page, opt)
        page.wait_for_timeout(500)
        log(f"동영상 언어 설정: {language}")
        return True
    except Exception as e:  # noqa: BLE001
        log(f"동영상 언어 설정 실패(무시): {e}")
        return False


def set_video_tags(page, tags: list[str]) -> bool:
    """'더보기' 안의 태그 칸에 쉼표로 입력. 실패해도 업로드는 계속(설명의 해시태그는 남는다)."""
    if not tags:
        return False
    try:
        sels = ["ytcp-uploads-dialog #tags-container input#text-input", "#tags-container input",
                "ytcp-uploads-dialog input[aria-label='태그']", "ytcp-uploads-dialog input[aria-label='Tags']"]
        box = first_visible(page, sels, 2)
        if box is None:
            more = first_visible(page, ["ytcp-button#toggle-button", "#toggle-button"], 3)
            if more is not None:
                robust_click(page, more)
                page.wait_for_timeout(800)
            box = first_visible(page, sels, 4)
        if box is None:
            log("태그 칸을 못 찾음 — 수동 확인 필요")
            return False
        box.click()
        page.keyboard.insert_text(",".join(tags) + ",")
        page.wait_for_timeout(500)
        log(f"태그 {len(tags)}개 입력")
        return True
    except Exception as e:  # noqa: BLE001
        log(f"태그 입력 실패(무시): {e}")
        return False


# --------------------------------------------------------------------- #405 재생목록·유료 프로모션·AI 사용 라벨
# 화면 순서(2026-12-17 short_20 실측): 재생목록 선택 → 아동용 아님 → '고급 설정 표시' → 유료 프로모션 아니요
#   → '예, AI가 사용되었습니다' → 태그 → 공개 상태 → 게시. 실패해도 업로드는 계속하고 결과만 리포트에 남긴다.
LIVINGPICK_PLAYLIST = "오늘의 리빙픽 제품 쇼츠"

ADVANCED_MARKERS = ["ytcp-uploads-dialog #tags-container input",
                    "tp-yt-paper-radio-button[name='VIDEO_PAID_PRODUCT_PLACEMENT_NO']",
                    "tp-yt-paper-radio-button[name='VIDEO_HAS_ALTERED_CONTENT_YES']",
                    "ytcp-video-metadata-edited-content"]
ADVANCED_TOGGLE = ["ytcp-uploads-dialog ytcp-button#toggle-button", "ytcp-button#toggle-button", "#toggle-button",
                   "ytcp-uploads-dialog ytcp-button:has-text('고급 설정 표시')", "ytcp-button:has-text('고급 설정 표시')",
                   "ytcp-button:has-text('자세히 보기')", "ytcp-button:has-text('더보기')",
                   "ytcp-button:has-text('Show more')"]
# 2026-12-17 실제 스튜디오 DOM(jECRXDOuzyo 세부정보) 확인: 재생목록은 `ytcp-video-metadata-playlists` 안에
# 현재 목록 이름이 텍스트로 있고, 드롭다운(role=button)을 누르면 `ytcp-playlist-dialog` 가 열린다.
PLAYLIST_HOLDER = ["ytcp-video-metadata-playlists", "ytcp-playlist-editor"]
PLAYLIST_TRIGGER = ["ytcp-video-metadata-playlists #select-button",
                    "ytcp-video-metadata-playlists ytcp-dropdown-trigger",
                    "ytcp-video-metadata-playlists [role=button]",
                    "ytcp-video-metadata-playlists button",
                    "ytcp-playlist-editor #select-button", "ytcp-playlist-editor ytcp-dropdown-trigger",
                    "ytcp-playlist-editor", "#playlist-editor"]
PLAYLIST_DIALOG = ["ytcp-playlist-dialog", "tp-yt-paper-dialog[aria-label='재생목록 선택']"]
PLAYLIST_DONE = ["ytcp-playlist-dialog ytcp-button:has-text('완료')",
                 "ytcp-playlist-dialog button:has-text('완료')",
                 "ytcp-playlist-dialog ytcp-button:has-text('Done')",
                 "ytcp-playlist-editor #done-button",
                 "ytcp-uploads-dialog ytcp-button:has-text('완료')", "ytcp-uploads-dialog ytcp-button:has-text('Done')"]
# 2026-12-17 DOM 확인: 유료 프로모션 라디오 이름은 VIDEO_PAID_PRODUCT_PLACEMENT_NOTIFY / _NO
PAID_YES = ["tp-yt-paper-radio-button[name='VIDEO_PAID_PRODUCT_PLACEMENT_NOTIFY']",
            "tp-yt-paper-radio-button[name='VIDEO_HAS_PAID_PRODUCT_PLACEMENT_YES']",
            "tp-yt-paper-radio-button:has-text('예, 동영상에 유료 프로모션이 포함되어 있습니다')"]
PAID_NO = ["tp-yt-paper-radio-button[name='VIDEO_PAID_PRODUCT_PLACEMENT_NO']",
           "tp-yt-paper-radio-button[name='VIDEO_HAS_PAID_PRODUCT_PLACEMENT_NO']",
           "tp-yt-paper-radio-button:has-text('아니요, 동영상에 유료 프로모션이 포함되어 있지 않습니다')"]
AI_YES = ["tp-yt-paper-radio-button[name='VIDEO_HAS_ALTERED_CONTENT_YES']",
          "ytcp-video-metadata-edited-content tp-yt-paper-radio-button[name*='YES']",
          "tp-yt-paper-radio-button:has-text('예, AI가 사용되었습니다')",
          "tp-yt-paper-radio-button:has-text('Yes, altered content')"]
AI_NO = ["tp-yt-paper-radio-button[name='VIDEO_HAS_ALTERED_CONTENT_NO']",
         "ytcp-video-metadata-edited-content tp-yt-paper-radio-button[name*='NO']",
         "tp-yt-paper-radio-button:has-text('아니요, AI가 사용되지 않았습니다')"]
EXTRAS_VALUES = ("yes", "no", "skip")


def aria_checked(loc) -> bool | None:
    """tp-yt-paper-radio-button/checkbox 의 선택 상태. 알 수 없으면 None."""
    try:
        v = loc.get_attribute("aria-checked")
        if v is not None:
            return v == "true"
        if loc.get_attribute("checked") is not None:
            return True
        return "selected" in (loc.get_attribute("class") or "")
    except Exception:
        return None


def expand_advanced(page, timeout: float = 5.0) -> bool:
    """'고급 설정 표시' 를 펼친다. 이미 펼쳐져 있으면 그대로 True."""
    if first_visible(page, ADVANCED_MARKERS, 0.8) is not None:
        return True
    btn = first_visible(page, ADVANCED_TOGGLE, timeout)
    if btn is None:
        log("'고급 설정 표시' 버튼을 못 찾음")
        return False
    robust_click(page, btn)
    page.wait_for_timeout(900)
    return first_visible(page, ADVANCED_MARKERS, 6.0) is not None


def select_playlist(page, name: str, timeout: float = 8.0) -> bool:
    """재생목록을 체크한다. 현재 목록에 이미 있으면 그대로 True.

    edit 화면: `ytcp-video-metadata-playlists` 안에 현재 목록 이름이 텍스트로 있고,
    드롭다운(role=button)을 누르면 `ytcp-playlist-dialog` 가 열린다([role=listitem] → [role=checkbox]).
    업로드 창: 같은 위젯이 없으면 펼침 목록(checkbox/item)에서 직접 고른다.
    """
    if not name:
        return False
    holder = first_visible(page, PLAYLIST_HOLDER, 2.0)
    if holder is not None:
        try:
            if name in norm(holder.inner_text()):
                log(f"재생목록 이미 선택됨: {name}")
                return True
        except Exception:
            pass
    trig = first_visible(page, PLAYLIST_TRIGGER, timeout)
    if trig is None:
        log(f"재생목록 드롭다운을 못 찾음 — '{name}' 수동 확인 필요")
        return False
    robust_click(page, trig)
    page.wait_for_timeout(1200)
    dlg = first_visible(page, PLAYLIST_DIALOG, 6.0)
    if dlg is None:                       # 업로드 창: 펼침 목록에서 바로 고르는 형태
        opt = first_visible(page, [f"tp-yt-paper-checkbox:has-text('{name}')",
                                   f"ytcp-checkbox-lit:has-text('{name}')",
                                   f"[role=listitem]:has-text('{name}')",
                                   f"tp-yt-paper-item:has-text('{name}')"], 4.0)
        if opt is None:
            page.keyboard.press("Escape")
            log(f"재생목록 항목 '{name}' 없음 — 수동 확인 필요")
            return False
        if aria_checked(opt) is False:
            robust_click(page, opt)
            page.wait_for_timeout(600)
        done = first_visible(page, PLAYLIST_DONE, 1.5)
        if done is not None:
            robust_click(page, done)
            page.wait_for_timeout(700)
        log(f"재생목록 선택: {name}")
        return True
    row = box = None
    try:
        r = dlg.locator(f"[role=listitem]:has-text('{name}')").first
        row = r if r.count() else None
        if row is not None:
            b = row.locator("[role=checkbox]").first
            box = b if b.count() else None
    except Exception:
        row = None
    if row is None:
        page.keyboard.press("Escape")
        log(f"재생목록 항목 '{name}' 없음(다이얼로그) — 수동 확인 필요")
        return False
    checked = aria_checked(box) if box is not None else None
    if checked is False:
        robust_click(page, box if box is not None else row)
        page.wait_for_timeout(600)
        checked = aria_checked(box) if box is not None else None
    done = first_visible(page, PLAYLIST_DONE, 3.0)
    if done is not None:
        robust_click(page, done)
        page.wait_for_timeout(800)
    log(f"재생목록 선택: {name}" + (" (상태 확인 불가)" if checked is None else ""))
    return checked is not False


def set_radio(page, value: str, yes_sels: list[str], no_sels: list[str], what: str) -> bool:
    """value(yes/no) 라디오를 고른다. 이미 그 값이면 클릭하지 않는다."""
    if value not in ("yes", "no"):
        return False
    sels = yes_sels if value == "yes" else no_sels
    loc = first_visible(page, sels, 2.0)
    if loc is None:                       # 고급 설정이 접혀 있을 수 있다
        expand_advanced(page)
        loc = first_visible(page, sels, 5.0)
    if loc is None:
        log(f"{what} 항목을 못 찾음 — 수동 확인 필요")
        return False
    if aria_checked(loc) is False:
        robust_click(page, loc)
        page.wait_for_timeout(400)
    checked = aria_checked(loc)
    log(f"{what}: {'예' if value == 'yes' else '아니요'}" + ("" if checked is not False else " (클릭 후에도 미선택)"))
    return checked is not False


def set_paid_promo(page, value: str) -> bool:
    return set_radio(page, value, PAID_YES, PAID_NO, "유료 프로모션")


def set_ai_label(page, value: str) -> bool:
    return set_radio(page, value, AI_YES, AI_NO, "AI 사용 여부")


def read_details_state(page) -> dict:
    """세부정보 화면에서 지금 값을 읽는다(쓰기 없음). --check-studio 검증용."""
    out: dict = {"playlist": None, "ai_label": None, "paid_promo": None, "for_kids": None,
                 "visibility": None, "radios": []}
    pl = first_visible(page, ["ytcp-video-metadata-playlists", "ytcp-playlist-editor", "#playlist-editor"], 4.0)
    if pl is not None:
        try:
            out["playlist"] = norm(pl.inner_text())[:300]
        except Exception:
            pass
    # 증빙: 화면에 있는 라디오 이름·선택 상태를 전부 모은다 (셀렉터가 틀렸을 때 바로 잡기 위함)
    try:
        for loc in page.locator("tp-yt-paper-radio-button[name]").all():
            try:
                out["radios"].append({"name": loc.get_attribute("name"),
                                      "checked": loc.get_attribute("aria-checked"),
                                      "text": norm(loc.inner_text())[:60]})
            except Exception:
                continue
    except Exception:
        pass
    for key, sels in (("ai_label", AI_YES), ("paid_promo", PAID_YES)):
        loc = first_visible(page, sels, 1.0)
        if loc is not None:
            out[key] = aria_checked(loc)
    for key, sels in (("ai_label", AI_NO), ("paid_promo", PAID_NO)):
        loc = first_visible(page, sels, 0.5)
        if loc is not None and out[key] is None:
            checked = aria_checked(loc)
            out[key] = None if checked is None else not checked     # '아니요'가 켜졌으면 False
    vis = first_visible(page, ["ytcp-video-metadata-visibility", "#visibility-text"], 1.5)
    if vis is not None:
        try:
            out["visibility"] = norm(vis.inner_text())[:40]
        except Exception:
            pass
    # 화면 조각(셀렉터 재조정용): 제목 근처 문구만 짧게
    try:
        body = norm(page.locator("ytcp-video-metadata-editor, ytcp-uploads-dialog, body").first.inner_text())
        for kw in ("재생목록", "유료 프로모션", "AI 사용", "변경된 내용"):
            i = body.find(kw)
            if i >= 0:
                out.setdefault("snippets", {})[kw] = body[i:i + 120]
    except Exception:
        pass
    return out


# 대용량(10시간 본편): '게시' 버튼은 전송 중에도 눌리므로, 전송이 끝나기 전에 브라우저를 닫으면 업로드가 끊긴다.
BIG_FILE_BYTES = 500 * 1024 * 1024   # 로그 표시용 (전송 대기는 크기와 무관하게 항상)
PROGRESS_SELECTORS = ["ytcp-uploads-dialog ytcp-video-upload-progress .progress-label",
                      "ytcp-uploads-dialog .progress-label", "ytcp-uploads-dialog ytcp-video-upload-progress"]
UPLOADING_RE = re.compile(r"업로드 중|% ?업로드|Uploading|% uploaded", re.I)
UPLOADED_RE = re.compile(r"업로드 완료|업로드가 완료|처리|검사|Upload complete|Processing|Checks", re.I)
UPLOAD_BROKEN = ("업로드 실패", "업로드 한도", "동영상이 너무 깁니다", "처리 중단", "Upload failed",
                 "upload limit", "Video is too long", "Processing abandoned")


def progress_text(page) -> str:
    for sel in PROGRESS_SELECTORS:
        try:
            loc = page.locator(sel).first
            if loc.count():
                t = norm(loc.inner_text(timeout=3000))
                if t:
                    return t
        except Exception:
            continue
    return ""


def upload_done_label(label: str, seen_100: bool = False) -> bool:
    """진행 라벨이 '전송 100% 완료' 후보인지. %가 100 미만이거나 '업로드 중' 이면 아니다."""
    if not label or re.search(r"업로드 중|Uploading", label, re.I):
        return False
    m = re.search(r"(\d+)\s*%", label)
    if m:
        return int(m.group(1)) >= 100 and bool(UPLOADED_RE.search(label))
    if re.search(r"업로드 완료|업로드가 완료|Upload complete", label, re.I):
        return True
    # % 없는 처리·검사 문구는 100 이후 단계일 때만
    after = seen_100 or re.search(r"(처리|검사)(가)? ?완료|(Processing|Checks) complete", label, re.I)
    return bool(after and UPLOADED_RE.search(label))


def wait_upload_complete(page, timeout_s: int, poll_ms: int = 10_000, log_every_s: float = 300) -> str:
    """파일 전송 완료(100%) 문구가 연속 2번 보일 때까지 기다린다. 실패 문구·시간 초과면 UploadError."""
    end = time.time() + timeout_s
    ok, last_log, last_label, seen_100 = 0, 0.0, "", False
    while time.time() < end:
        check_login(page)
        label = progress_text(page)
        last_label = label or last_label
        whole = label + " " + dialog_text(page)
        bad = next((k for k in UPLOAD_BROKEN if k.lower() in whole.lower()), None)
        if bad:
            raise UploadError(f"업로드 실패 문구: {bad} / {label[:120]}")
        seen_100 = seen_100 or bool(re.search(r"(?<!\d)100\s*%", label))
        ok = ok + 1 if upload_done_label(label, seen_100) else 0
        if ok >= 2:
            log(f"파일 전송 완료: {label[:100]}")
            return label
        if time.time() - last_log >= log_every_s:
            log(f"전송 중: {label[:100] or '(진행 문구 없음)'}")
            last_log = time.time()
        page.wait_for_timeout(poll_ms)
    raise UploadError(f"전송 미완료 — {timeout_s // 60}분 안에 100% 확인 못 함 "
                      f"(마지막 진행 라벨: {last_label[:120] or '없음'})")


def dialog_text(page) -> str:
    try:
        return norm(page.locator("ytcp-uploads-dialog").first.inner_text(timeout=3000))
    except Exception:
        return ""


def advance_to_visibility(page, checks_timeout: int, max_clicks: int = 10) -> None:
    """공개 상태 단계가 보일 때까지 '다음' 을 누른다. 검사 단계에선 '문제 없음' 까지 기다린다."""
    checks_done = False
    step = upload_step(page)
    for _ in range(max_clicks):
        check_login(page)
        step = upload_step(page)
        if step == "visibility":
            log("공개 상태 단계 도착")
            return
        if any(k in dialog_text(page) for k in CHECK_BAD):
            raise UploadError("저작권 검사에서 문제가 발견됨 — 게시하지 않고 비공개 초안으로 둠")
        if step == "details":
            ensure_not_for_kids(page)
        if step == "checks" and not checks_done:
            log("저작권 검사 대기 중")
            how = wait_checks(page, checks_timeout)
            checks_done = True
            log("저작권 검사 통과" + (" (완료 문구 확인)" if how == "passed" else " ('다음' 버튼 켜짐)"))
        close_popups(page)
        if not click_when_enabled(page, NEXT_SELECTORS, "다음", 60):
            ensure_not_for_kids(page, 2)
            continue
        log(f"'다음' 클릭 ({step})")
        # 단계가 바뀔 때까지 최대 10초
        end = time.time() + 10
        while time.time() < end and upload_step(page) == step:
            page.wait_for_timeout(500)
        if upload_step(page) == step == "details":
            log("세부정보에서 넘어가지 않음 — 필수 항목(아동용 여부) 다시 확인")
            ensure_not_for_kids(page)
    if upload_step(page) != "visibility":
        raise UploadError(f"'다음' 으로 공개 상태 단계까지 넘어가지 못함 (마지막 단계: {step})")


def select_visibility(page, visibility: str = "public") -> None:
    """공개 상태 라디오(공개·일부 공개·비공개)를 고른다 (작업 지시서 #172)."""
    label = VISIBILITY_LABEL.get(visibility, "공개")
    loc = must(page, VISIBILITY_SELECTORS.get(visibility, PUBLIC_SELECTORS), f"{label} 선택", 20)
    for _ in range(3):
        if is_checked(loc):
            break
        robust_click(page, loc)
        page.wait_for_timeout(700)
    if not is_checked(loc):
        raise UploadError(f"'{label}' 를 선택하지 못함")
    log(f"'{label}' 선택")


def select_public(page) -> None:
    select_visibility(page, "public")


def publish(page, upload_wait_s: int = 1800) -> None:
    """공개 상태에서 '게시'(또는 '저장') 클릭. 업로드가 끝나야 켜지므로 최대 30분 기다린다."""
    if not click_when_enabled(page, DONE_SELECTORS, "게시", upload_wait_s):
        raise UploadError(f"{upload_wait_s // 60}분 안에 '게시' 버튼이 켜지지 않음 (업로드 미완료)")
    log("게시 클릭, 완료 팝업 대기")
    # 눌렀는데 그대로면 한 번 더 (가림막·애니메이션 때문에 첫 클릭이 씹히는 경우)
    page.wait_for_timeout(5000)
    btn = first_visible(page, DONE_SELECTORS[:4], 0.5)
    if btn is not None and is_enabled(btn) and upload_step(page) == "visibility":
        log("게시 창이 그대로라 한 번 더 클릭")
        robust_click(page, btn)


def grab_video_url(page) -> str | None:
    for sel in ["ytcp-uploads-dialog .video-url-fadeable a", "ytcp-video-info a.ytcp-video-info",
                "ytcp-video-share-dialog #share-url", "ytcp-video-share-dialog a[href*='youtu']",
                "a[href*='youtube.com/shorts/']", "a[href*='youtu.be/']"]:
        try:
            loc = page.locator(sel).first
            if loc.count():
                href = loc.get_attribute("href") or loc.inner_text()
                if video_id_of(href or ""):
                    return href
        except Exception:
            continue
    return None


# 2026-12 스튜디오 개편: 우측 상단 '만들기'가 글자 있는 알약 버튼으로 바뀌어 #create-icon 이 사라짐
CREATE_SELECTORS = [
    "ytcp-button#create-icon", "#create-icon",
    "button[aria-label*='만들기']", "button[aria-label*='Create']",
    "ytcp-button:has-text('만들기')", "ytcp-button:has-text('Create')",
    "button:has-text('만들기')", "button:has-text('Create')",
    "[role=button][aria-label*='만들기']",
]
UPLOAD_MENU_SELECTORS = [
    "#text-item-0", "tp-yt-paper-item:has-text('동영상 업로드')",
    "[role=menuitem]:has-text('동영상 업로드')", "[role=menuitem]:has-text('Upload videos')",
    "text=동영상 업로드", "text=Upload videos",
]
# 대시보드 오른쪽 위 ↑ 아이콘(동영상 업로드 바로가기)
UPLOAD_ICON_SELECTORS = [
    "ytcp-icon-button#upload-icon", "#upload-icon",
    "[aria-label='동영상 업로드']", "[aria-label='Upload videos']",
    "ytcp-icon-button[aria-label*='업로드']", "button[aria-label*='업로드']",
]
FILE_PICKER_SELECTORS = ["ytcp-uploads-file-picker", "#select-files-button", "ytcp-uploads-dialog"]
POPUP_CLOSE_SELECTORS = [
    "ytcp-warm-welcome-dialog #dismiss-button", "ytcp-feature-discovery-callout #dismiss-button",
    "tp-yt-paper-dialog[opened] #close-button", "tp-yt-paper-dialog[opened] #dismiss-button",
    "ytcp-dialog[opened] #close-button", "ytcp-dialog[opened] #dismiss-button",
    "tp-yt-paper-dialog[opened] button[aria-label='닫기']", "tp-yt-paper-dialog[opened] button[aria-label='Close']",
]


def selector_groups() -> dict[str, list[str]]:
    return {
        "create": CREATE_SELECTORS, "upload_menu": UPLOAD_MENU_SELECTORS, "upload_icon": UPLOAD_ICON_SELECTORS,
        "next": NEXT_SELECTORS, "done": DONE_SELECTORS, "not_for_kids": NOT_KIDS_SELECTORS,
        "public": PUBLIC_SELECTORS, "still_processing_close": STILL_PROCESSING_CLOSE,
        "step_markers": [s for _, sels in STEP_MARKERS for s in sels],
        "pin": PIN_BADGE_SELECTORS + PIN_MENU_SELECTORS,
    }


def validate_selectors(page) -> dict:
    """dry-run 용: 모든 셀렉터를 실제 페이지에 넣어 문법 오류가 없는지, 지금 몇 개가 보이는지 센다."""
    out = {}
    for name, sels in selector_groups().items():
        bad, found = [], 0
        for sel in sels:
            try:
                found += page.locator(sel).count()
            except Exception as e:
                bad.append({"selector": sel, "error": str(e).splitlines()[0][:160]})
        out[name] = {"total": len(sels), "invalid": bad, "matched_now": found}
    return out


def close_popups(page) -> int:
    """온보딩·안내 팝업이 버튼을 가리면 닫는다. 닫은 개수를 돌려준다."""
    closed = 0
    for sel in POPUP_CLOSE_SELECTORS:
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible():
                loc.click(timeout=3000)
                page.wait_for_timeout(500)
                closed += 1
        except Exception:
            pass
    return closed


def file_picker_ready(page, timeout: float = 10.0) -> bool:
    end = time.time() + timeout
    while True:
        try:
            if page.locator("input[type=file]").count() and first_visible(page, FILE_PICKER_SELECTORS, 0.1):
                return True
        except Exception:
            pass
        if time.time() > end:
            return False
        page.wait_for_timeout(300)


def channel_id_of(url: str) -> str | None:
    m = re.search(r"/channel/(UC[\w-]{10,})", url or "")
    return m.group(1) if m else None


def open_upload_dialog(page) -> str:
    """'동영상 업로드' 파일 선택 창까지 연다. 사용한 경로(create_menu·upload_icon·direct_url)를 돌려준다."""
    open_studio(page)
    if close_popups(page):
        log("안내 팝업 닫음")
    # 1) 만들기 → 동영상 업로드
    btn = first_visible(page, CREATE_SELECTORS, 15)
    if btn is not None:
        try:
            btn.click()
            page.wait_for_timeout(800)
            item = first_visible(page, UPLOAD_MENU_SELECTORS, 8)
            if item is not None:
                item.click()
                if file_picker_ready(page, 10):
                    return "create_menu"
            page.keyboard.press("Escape")
        except Exception as e:
            log(f"만들기 메뉴 실패: {str(e).splitlines()[0][:120]}")
    # 2) 대시보드 ↑ 업로드 아이콘
    if close_popups(page):
        log("안내 팝업 닫음")
    icon = first_visible(page, UPLOAD_ICON_SELECTORS, 5)
    if icon is not None:
        try:
            icon.click()
            if file_picker_ready(page, 10):
                return "upload_icon"
        except Exception as e:
            log(f"업로드 아이콘 실패: {str(e).splitlines()[0][:120]}")
    # 3) 업로드 직접 주소 (?d=ud)
    cid = channel_id_of(page.url)
    url = f"https://studio.youtube.com/channel/{cid}/videos/upload?d=ud" if cid else STUDIO + "?d=ud"
    log(f"업로드 직접 주소로 시도: {url}")
    page.goto(url, wait_until="domcontentloaded", timeout=60_000)
    page.wait_for_timeout(2500)
    check_login(page)
    close_popups(page)
    if file_picker_ready(page, 20):
        return "direct_url"
    check_login(page)
    raise UploadError("화면에서 '만들기 버튼' 을(를) 찾지 못함 (업로드 아이콘·직접 주소도 실패)")


def upload_video(page, video: Path, meta: dict, checks_timeout: int, landscape: bool = False,
                 upload_timeout: int = 10 * 3600, channel: str | None = None, attempts: list | None = None,
                 visibility: str = "public", playlist: str | None = None, ai_label: str | None = None,
                 paid_promo: str | None = None, extras: dict | None = None) -> str:
    attach_video(page, video, channel, attempts)
    log("파일 첨부 완료, 세부정보 입력 중")

    title_box = must(page, ["ytcp-uploads-dialog #title-textarea #textbox",
                            "#title-textarea #textbox"], "제목 칸", 90)
    page.wait_for_timeout(2000)   # 파일명이 자동으로 들어간 뒤 덮어쓴다
    fill_textbox(page, title_box, meta["title"])
    desc_box = must(page, ["ytcp-uploads-dialog #description-textarea #textbox",
                           "#description-textarea #textbox"], "설명 칸")
    fill_textbox(page, desc_box, meta["description"])

    if not ensure_not_for_kids(page, 20):
        raise UploadError("화면에서 '아동용 아님 선택' 을(를) 찾지 못함")
    page.wait_for_timeout(500)
    set_video_language(page, meta.get("language", ""))
    set_video_tags(page, meta.get("tags") or [])
    if extras is not None:            # #405: 재생목록·유료 프로모션·AI 사용 라벨 (실패해도 업로드는 계속)
        if playlist:
            extras["playlist"] = select_playlist(page, playlist)
        for key, value, setter in (("paid_promo", paid_promo, set_paid_promo), ("ai_label", ai_label, set_ai_label)):
            if value and value != "skip":
                extras[key] = setter(page, value)
    early_url = grab_video_url(page)

    advance_to_visibility(page, checks_timeout)   # 세부정보 → (동영상 요소) → 검사 → 공개 상태
    early_url = grab_video_url(page) or early_url
    select_visibility(page, visibility)
    log(f"파일 전송 100% 대기 ({video.stat().st_size / 1024 / 1024:.0f}MB)")
    done_label = wait_upload_complete(page, upload_timeout)
    note_yt_message(extras, "transfer_done", done_label)
    if visibility != "private" or os.environ.get("YT_CHECK_RESULT_RECORD"):   # 후자: 비공개에서도 결과 문구·시간을 기록하는 조사용 스위치(기본 꺼짐)
        # 검사 결과(문제 없음/소유권 주장)는 전송 완료 '뒤'에 나온다(2026-12-29 실측) → 공개·일부 공개는 결과를 보고 게시한다
        result_label = wait_check_result(page, CHECK_RESULT_WAIT_S)
        note_yt_message(extras, "check_result", result_label)
        done_label = result_label or done_label
    if classify_check_label(done_label) == "claim" and visibility != "private":
        # 2026-12-29 실측: 전송 뒤 '소유권 주장이 제기된 콘텐츠가 발견되었습니다' 가 떠도 그대로 게시했다 → 비공개 외에는 게시 전 차단
        raise UploadError(f"저작권·소유권 주장 감지 — 게시하지 않고 초안으로 둠 ({done_label[:100]})")
    publish(page)
    # 창을 닫기 전 최종 확인: 아직 전송 중이면 최대 30분 더 기다린다 (실패해도 게시는 유효)
    label = progress_text(page)
    log(f"게시 후 진행 라벨: {label[:100] or '(없음)'}")
    if UPLOADING_RE.search(label):
        try:
            wait_upload_complete(page, 1800)
        except Exception as e:  # noqa: BLE001 — URL 리포트는 남긴다
            log(f"게시 후 전송 확인 실패: {str(e)[:200]}")

    url = None
    # 세부정보 단계에서 이미 주소를 얻었으면(비공개는 완료 팝업에 링크가 안 뜬다) 팝업은 20초만 기다린다 — 실측: 4초 영상이 180초 헛대기
    end = time.time() + (EARLY_URL_POPUP_WAIT_S if early_url else 180)
    while time.time() < end and not url:
        page.wait_for_timeout(2000)
        url = grab_video_url(page)
    url = url or early_url
    vid = video_id_of(url or "")
    if not vid:
        raise UploadError("게시 완료 팝업에서 영상 주소를 찾지 못함")
    for sel in STILL_PROCESSING_CLOSE + ["ytcp-video-share-dialog #close-button", "#close-button"]:
        try:
            b = page.locator(sel).first
            if b.count() and b.is_visible():
                b.click()
                break
        except Exception:
            pass
    verify_not_draft(page, vid)
    verify_saved_description(page, vid, meta["description"])
    return watch_url(vid) if landscape else shorts_url(vid)


EARLY_URL_POPUP_WAIT_S = 20

# 유튜브 스튜디오 업로드 안내문 분류. 관찰된 문구(2026-12-29 로그): "검사 중 N% ... N분 남음"(진행) /
# "검사가 완료되었습니다. 발견된 문제가 없습니다."(clean) / "검사가 완료되었습니다. 소유권 주장이 제기된 콘텐츠가 발견되었습니다."(claim).
# 그 밖의 문구는 'unknown' 으로 리포트(extras.yt_messages)에 쌓아 두고 보강한다.
CHECK_CLAIM_RE = re.compile(r"소유권 주장|저작권 보호를 받는|저작권 침해|Copyright[- ]protected|Copyright claim|Content ID", re.I)
CHECK_CLEAN_RE = re.compile(r"발견된 문제가 없습니다|문제가 발견되지 않았습니다|No issues found", re.I)
CHECK_PENDING_RE = re.compile(r"검사 중|Checking|Checks? in progress", re.I)


def classify_check_label(label: str) -> str:
    """'claim'(소유권·저작권 주장) > 'clean' > 'pending'(검사 진행 중) > 'unknown'. 문구가 비면 'none'."""
    t = label or ""
    if not t.strip():
        return "none"
    if CHECK_CLAIM_RE.search(t):
        return "claim"
    if CHECK_CLEAN_RE.search(t):
        return "clean"
    if CHECK_PENDING_RE.search(t):
        return "pending"
    return "unknown"


CHECK_RESULT_WAIT_S = 600   # shortcut: 시간 초과면 막지 않고 진행(예전 동작 유지) — 실제 긴 영상 검사 시간을 쌓은 뒤 조정


def wait_check_result(page, timeout_s: int = CHECK_RESULT_WAIT_S, poll_ms: int = 5000) -> str:
    """진행 라벨이 '문제 없음'(clean) 또는 '소유권 주장'(claim) 으로 확정될 때까지 기다린다. 라벨만 본다
    (대화상자 전체에는 '저작권 침해' 같은 고정 안내가 있어 오탐). 시간 초과면 마지막 라벨을 돌려주고 진행."""
    end = time.time() + timeout_s
    last = ""
    while time.time() < end:
        label = progress_text(page)
        last = label or last
        if classify_check_label(label) in ("clean", "claim"):
            return label
        page.wait_for_timeout(poll_ms)
    log(f"검사 결과 {timeout_s}초 안에 확정 안 됨 — 마지막 라벨: {last[:100] or '(없음)'} (게시는 계속)")
    return last


def note_yt_message(extras, phase: str, text: str) -> None:
    """업로드 중 본 안내문을 리포트에 누적(새 문구 조사용). extras 가 없으면 무시."""
    if extras is None or not (text or "").strip():
        return
    extras.setdefault("yt_messages", []).append({"phase": phase, "text": text[:200], "class": classify_check_label(text),
                                                 "at": datetime.now().isoformat(timespec="seconds")})

DRAFT_ERROR_RE = re.compile(r"오류가 발생했습니다|문제가 발생했습니다|Something went wrong|An error occurred", re.I)


def edit_page_is_draft_error(text: str) -> bool:
    """스튜디오 /video/<id>/edit 가 오류 화면이면 영상이 정상 게시되지 않고 초안으로 남은 것(실측: 깨진 더미 영상)."""
    return bool(DRAFT_ERROR_RE.search(text or ""))


def verify_not_draft(page, vid: str) -> None:
    """게시 직후 편집 화면을 열어 초안·오류로 남았는지 확인. 확인 자체가 불가능하면(예외) 통과 — 정상 업로드를 막지 않는다.
    두 번 연속 오류 화면일 때만 UploadError(거짓 성공 보고 방지)."""
    try:   # 아직 파일 전송 중이면 화면을 옮기지 않는다(전송이 끊긴다) — 서버 쪽 검사·HD 처리는 창을 옮겨도 계속된다
        if UPLOADING_RE.search(progress_text(page)):
            log("전송 중이라 게시 검증 건너뜀")
            return
    except Exception:  # noqa: BLE001
        pass
    bad = 0
    for _ in range(2):
        try:
            page.goto(f"https://studio.youtube.com/video/{vid}/edit", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)
            body = page.locator("body").inner_text(timeout=8000)
        except Exception as e:  # noqa: BLE001
            log(f"게시 검증 건너뜀: {type(e).__name__}")
            return
        if not edit_page_is_draft_error(body):
            return
        bad += 1
        page.wait_for_timeout(5000)
    if bad >= 2:
        raise UploadError(f"게시 후 편집 화면이 오류 — 영상 {vid} 이 초안으로 남았을 가능성(게시 실패로 처리)")


def verify_saved_description(page, vid: str, want_desc: str) -> None:
    """게시 직후 편집 화면을 다시 읽어 설명란(파트너스 링크·대가성 문구 포함)이 요청과 같게 저장됐는지 확인(주열님 2027-01-01).
    다르면 1회 복구(재입력→저장→새로고침) 뒤 재확인, 그래도 다르면 UploadError. 화면을 못 읽으면(예외) 통과 — 정상 업로드를 막지 않는다."""
    for attempt in (0, 1):
        try:
            box = must(page, UM_DESC, "설명 칸", 15)
            got = norm(box.inner_text())
        except Exception as e:  # noqa: BLE001
            log(f"설명 저장 검증 건너뜀: {type(e).__name__}")
            return
        why = saved_mismatch(None, "", want_desc, got)
        if why is None:
            log("설명 저장 확인(재조회 일치)")
            return
        if attempt == 1:
            raise UploadError(f"게시 후 설명란이 요청과 다름 — 영상 {vid} 설명 수동 확인 필요(링크·대가성 문구 누락 가능)")
        log("설명 저장 불일치 — 1회 복구 시도")
        try:
            fill_textbox(page, box, want_desc)
            robust_click(page, must(page, TD_PAGE_SAVE, "저장 버튼", 10))
            for _ in range(25):
                page.wait_for_timeout(1000)
                try:
                    if not is_enabled(must(page, TD_PAGE_SAVE, "저장 버튼", 3)):
                        break
                except UploadError:
                    break
            page.wait_for_timeout(1500)
            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(3500)
            close_popups(page)
        except Exception as e:  # noqa: BLE001
            raise UploadError(f"게시 후 설명 복구 실패({type(e).__name__}) — 영상 {vid} 설명 수동 확인 필요")


# 고정 배지·메뉴 (#133): 유튜브가 ytd- → ytw- 로 바꿔도 깨지지 않게 후보를 함께 본다. 배지 문구(로케일)로는 판정하지 않는다.
PIN_BADGE_SELECTORS = ["#pinned-comment-badge",
                       "ytw-pinned-comment-badge-renderer",
                       "ytd-pinned-comment-badge-renderer"]     # 옛 이름도 남긴다
PIN_MENU_SELECTORS = ["ytd-menu-service-item-renderer:has-text('고정'):not(:has-text('해제'))",
                      "tp-yt-paper-item:has-text('고정'):not(:has-text('해제'))",
                      "ytd-menu-service-item-renderer:has-text('Pin'):not(:has-text('Unpin'))"]
UNPIN_MENU_SELECTORS = ["ytd-menu-service-item-renderer:has-text('고정 해제')",
                        "tp-yt-paper-item:has-text('고정 해제')",
                        "ytd-menu-service-item-renderer:has-text('Unpin')"]
COMMENT_THREAD = "ytd-comment-thread-renderer"
COMMENT_MENU = "#action-menu button, #action-menu yt-icon-button"


def comment_key(text: str) -> str:
    """댓글 비교용 글자만. 유튜브가 ▶ 같은 기호를 그림으로 바꿔 보여줘서 기호·공백은 뺀다 (#119)."""
    return re.sub(r"[\W_]+", "", text or "")


def find_comment(page, text: str):
    """같은 내용의 댓글 중 고정된 것을 우선해 (댓글, 고정 여부)를 돌려준다. 없으면 (None, False)."""
    key, first = comment_key(text), None
    for thread in page.locator(COMMENT_THREAD).all():
        body = thread.locator("#content-text").first
        if not body.count():
            continue
        body_key = comment_key(body.inner_text())
        # 긴 댓글은 접히거나 일부만 렌더될 수 있어 앞 40자 일치도 같은 댓글로 본다 (중복 게시 방지)
        if key not in body_key and not (len(key) >= 40 and key[:40] in body_key):
            continue
        badge = thread.locator(", ".join(PIN_BADGE_SELECTORS)).first
        if badge.count() and badge.is_visible():
            return thread, True
        first = first or thread
    return first, False


def find_same_first_line(page, text: str):
    """첫 줄이 같게 시작하는 댓글. 있으면 새로 달지 않는다."""
    head = comment_key(next((ln for ln in text.split("\n") if comment_key(ln)), ""))
    if not head:
        return None
    for thread in page.locator(COMMENT_THREAD).all():
        body = thread.locator("#content-text").first
        if body.count() and comment_key(body.inner_text()).startswith(head):
            return thread
    return None


def comment_excerpt(thread, n: int = 30) -> str:
    try:
        return norm(thread.locator("#content-text").first.inner_text())[:n]
    except Exception:
        return ""


def pinned_via_menu(page, thread) -> bool:
    """배지가 안 보일 때의 보조 판정: 점3개 메뉴에 '고정 해제'가 있는지 열어 보고 닫는다. 항목은 누르지 않는다."""
    try:
        thread.scroll_into_view_if_needed()
        thread.hover()
        thread.locator(COMMENT_MENU).first.click(timeout=5000)
        page.wait_for_timeout(800)
        return first_visible(page, UNPIN_MENU_SELECTORS, 3) is not None
    except Exception as e:  # noqa: BLE001 — 확인을 못 하면 고정 아님으로 본다
        log(f"메뉴 확인 실패: {str(e).splitlines()[0][:120]}")
        return False
    finally:
        try:
            page.keyboard.press("Escape")
            page.wait_for_timeout(500)
        except Exception:
            pass


def wait_pinned(page, text: str, timeout: float = 15.0) -> bool:
    """고정 표시가 늦게 뜨는 것까지 기다린다."""
    end = time.time() + timeout
    while time.time() < end:
        thread, pinned = find_comment(page, text)
        if pinned:
            return True
        if thread:
            thread.scroll_into_view_if_needed()
        page.mouse.wheel(0, -400)      # 고정된 댓글은 목록 맨 위로 올라간다
        page.wait_for_timeout(800)
    return False


def comments_loaded(page, timeout: float = 20.0) -> bool:
    """기존 댓글이 화면에 떴거나 '댓글 0개'가 확인돼야 True — 못 읽은 채로 새로 달지 않기 위함."""
    end = time.time() + timeout
    while time.time() < end:
        if page.locator("ytd-comment-thread-renderer").count():
            return True
        head = page.locator("ytd-comments-header-renderer #count").first
        if head.count() and re.search(r"(?<!\d)0(?!\d)", head.inner_text()):
            return True
        page.mouse.wheel(0, 500)
        page.wait_for_timeout(900)
    return False


def open_comments(page, vid: str) -> bool:
    """watch 페이지를 열고 댓글 목록까지 불러온다. 목록을 못 읽으면 False."""
    page.goto(watch_url(vid), wait_until="domcontentloaded", timeout=60_000)
    page.wait_for_timeout(4000)
    check_login(page)
    for _ in range(6):   # 댓글 영역은 스크롤해야 불러온다
        page.mouse.wheel(0, 700)
        page.wait_for_timeout(900)
        if first_visible(page, ["#simplebox-placeholder", "#placeholder-area"], 1):
            break
    return comments_loaded(page)


def post_and_pin(page, vid: str, text: str, tries: int = 3) -> dict:
    """watch 페이지(댓글 영역이 쇼츠 화면보다 안정적)에서 댓글 작성 → 점3개 → 고정.
    같은 댓글이 있으면 새로 달지 않고, 한 번 실행에 댓글 등록은 최대 1회.
    돌려주는 값: pinned·posted(댓글이 올라가 있음)·pin_clicked·check(badge|menu|none)·attempts·errors·match."""
    res = {"pinned": False, "posted": False, "pin_clicked": False, "check": "none",
           "attempts": 0, "errors": [], "match": ""}
    submitted = False

    def judged(check: str, thread) -> None:
        res.update(check=check, match=comment_excerpt(thread) if thread is not None else "")
        log(f"고정 판정: {check} · 댓글 '{res['match']}'")

    def done(check: str, thread, msg: str) -> dict:
        judged(check, thread)
        res.update(pinned=True, posted=True)
        log(msg)
        return res

    for attempt in range(1, tries + 1):
        res["attempts"] = attempt
        try:
            if not open_comments(page, vid):
                raise UploadError("댓글 목록을 읽지 못함 — 중복 방지를 위해 새로 달지 않음")
            mine, pinned = find_comment(page, text)
            if pinned:
                return done("badge", mine, "같은 댓글이 이미 고정돼 있음 — 아무것도 바꾸지 않음")
            if mine is not None:
                res["posted"] = True
                if pinned_via_menu(page, mine):
                    return done("menu", mine, "같은 댓글이 이미 고정돼 있음 (메뉴 확인) — 아무것도 바꾸지 않음")
                judged("none", mine)
                log("같은 댓글이 이미 있음 — 새로 달지 않고 고정만 시도")      # 재시도 때 중복 게시 방지
            elif submitted:
                raise UploadError("등록한 댓글이 아직 안 보임 — 다시 달지 않음")
            elif (similar := find_same_first_line(page, text)) is not None:
                res["posted"] = True
                judged("none", similar)
                raise UploadError("같은 첫 줄의 댓글이 이미 있음 — 새로 달지 않음 (사람이 확인)")
            else:
                must(page, ["#simplebox-placeholder", "#placeholder-area"], "댓글 입력칸", 15).click()
                box = must(page, ["#contenteditable-root", "ytd-commentbox #contenteditable-root"], "댓글 입력칸", 10)
                box.click()
                lines = text.split("\n")
                for i, ln in enumerate(lines):
                    if ln:
                        page.keyboard.insert_text(ln)
                    if i < len(lines) - 1:
                        page.keyboard.press("Shift+Enter")
                must(page, ["ytd-commentbox #submit-button button", "#submit-button button",
                            "#submit-button"], "댓글 버튼").click()
                submitted = res["posted"] = True
                log("댓글 등록")
                page.wait_for_timeout(4000)
                mine, _ = find_comment(page, text)
                if mine is None:
                    raise UploadError("등록한 댓글이 아직 안 보임")
            mine.scroll_into_view_if_needed()
            mine.hover()
            mine.locator(COMMENT_MENU).first.click()
            page.wait_for_timeout(800)
            must(page, PIN_MENU_SELECTORS, "고정 메뉴", 8).click()
            page.wait_for_timeout(800)
            must(page, ["yt-confirm-dialog-renderer #confirm-button",
                        "#confirm-button button", "#confirm-button"], "고정 확인", 8).click()
            res["pin_clicked"] = True
            if wait_pinned(page, text, 15):
                return done("badge", find_comment(page, text)[0], "고정댓글 완료")
            mine = find_comment(page, text)[0]
            if mine is not None and pinned_via_menu(page, mine):
                return done("menu", mine, "고정댓글 완료")
            judged("none", mine)
            raise UploadError("고정 표시가 확인되지 않음")
        except NeedsLogin:
            raise
        except Exception as e:
            msg = str(e).splitlines()[0][:160]
            res["errors"].append(msg)
            log(f"고정댓글 시도 {attempt}/{tries} 실패: {msg}")
            if attempt < tries:
                page.wait_for_timeout(15_000 * attempt)   # 게시 직후엔 댓글창이 늦게 열린다
    return res


def skip_pin_for_private(visibility: str, pin_only: bool = False) -> bool:
    """비공개 업로드는 유튜브가 댓글창을 열어 주지 않아 고정댓글이 항상 실패 → 자동 스킵(rc=0)."""
    return visibility == "private" and not pin_only


def pin_cause(res: dict) -> str:
    """post_and_pin 이 모은 errors 앞 3개를 한 줄(200자 이내)로. 없으면 '기록된 오류 없음'."""
    errs = [str(e).strip() for e in (res.get("errors") or []) if str(e).strip()]
    return ("; ".join(errs[:3]) or "기록된 오류 없음")[:200]


def pin_fail_record(res: dict, shot: str | None) -> dict:
    """리포트 rep['pin_fail'] — 고정댓글 실패 원인·캡처 경로(사후 추적용)."""
    return {"check": res.get("check"), "attempts": res.get("attempts"), "reason": pin_cause(res), "shot": shot}


def pin_outcome(res: dict) -> tuple[str, str | None]:
    """post_and_pin 결과 → (status, error). '실패'와 '확인 못 함'을 구분하고 실패면 원인을 뒤에 붙인다."""
    if res["pinned"]:
        return "published", None
    cause = f" · 원인: {pin_cause(res)}"
    if res["pin_clicked"]:
        return ("published_pin_unverified",
                "고정은 시도했지만 고정 표시를 확인하지 못함 — 새 댓글을 다시 달지 말고 사람이 화면에서 한 번만 확인" + cause)
    if res["posted"]:
        return ("published_pin_failed",
                "영상은 공개됐고 댓글도 있지만 고정 실패 — 새 댓글을 달지 말고 화면에서 고정만 확인" + cause)
    return "published_pin_failed", "영상은 공개됐지만 고정댓글 실패 — 화면에 댓글이 없는지 먼저 확인" + cause


def run_pin_check(args) -> int:
    """읽기 전용 감사: 댓글 게시·수정·삭제·고정/해제 클릭·리포트 쓰기·채널 전환 없음."""
    video, meta_p = Path(args.video), Path(args.meta)
    episode = episode_of(video)
    out = {"status": "error", "url": None, "check": "none", "matched_text": "", "threads": 0}

    def finish(**kw) -> int:
        out.update(kw)
        print(json.dumps(out, ensure_ascii=False))
        return EXIT_OK if out["status"] == "pinned_ok" else EXIT_FAIL

    try:
        out["url"] = json.loads(report_path(episode).read_text(encoding="utf-8")).get("url")
    except (OSError, json.JSONDecodeError):
        pass
    vid = video_id_of(out["url"] or "")
    if not vid:
        return finish(error="이전 리포트에 영상 주소가 없음")
    if not meta_p.is_file():
        return finish(error=f"메타 파일 없음: {meta_p}")
    text = parse_meta(meta_p.read_text(encoding="utf-8-sig"))["pinned_comment"]
    if not comment_key(text):
        return finish(error="메타에 [고정댓글] 이 없음")

    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        try:
            ctx = launch(pw, Path(args.profile), headless=args.headless)
        except UploadError as e:
            return finish(error=str(e))
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(30_000)
        try:
            if not open_comments(page, vid):
                return finish(error="댓글 목록을 읽지 못함")
            check = "badge" if wait_pinned(page, text, 15) else "none"
            thread = find_comment(page, text)[0]
            if check == "none" and thread is not None and pinned_via_menu(page, thread):
                check = "menu"
            status = "comment_missing" if thread is None else ("not_pinned" if check == "none" else "pinned_ok")
            if thread is not None:
                thread.scroll_into_view_if_needed()
            SHOT_DIR.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(SHOT_DIR / f"{episode}_pin_check.png"))
            return finish(status=status, check=check,
                          matched_text=comment_excerpt(thread, 60) if thread is not None else "",
                          threads=page.locator(COMMENT_THREAD).count())
        except NeedsLogin as e:
            return finish(status="needs_login", error=str(e))
        except Exception as e:  # noqa: BLE001
            return finish(error=str(e).splitlines()[0][:300])
        finally:
            ctx.close()


def screenshot(page, episode: str, tag: str) -> str | None:
    try:
        SHOT_DIR.mkdir(parents=True, exist_ok=True)
        p = SHOT_DIR / f"{episode}_{tag}_{datetime.now():%H%M%S}.png"
        page.screenshot(path=str(p), full_page=False)
        log(f"화면 캡처: {p}")
        return str(p)
    except Exception:
        return None


BLOCK_TEXT_SELECTORS = ["ytcp-uploads-dialog", "ytcp-confirmation-dialog", "ytcp-dialog", "tp-yt-paper-dialog",
                        "[role=dialog]"]


def visible_dialog_text(page) -> str:
    """화면에 보이는 대화상자들의 안내 문구 원문 (#113). 겹친 중복은 뺀다."""
    found: list[str] = []
    for sel in BLOCK_TEXT_SELECTORS:
        try:
            for loc in page.locator(sel).all():
                if loc.is_visible():
                    t = loc.inner_text(timeout=3000).strip()
                    if t and not any(t in f for f in found):
                        found.append(t)
        except Exception:
            continue
    return "\n---\n".join(found)[:3000]


def probe_verify_page(page, episode: str) -> dict:
    """현재 채널 세션으로 youtube.com/verify 를 열어 읽기만 한다 (아무것도 입력·클릭하지 않음)."""
    try:
        page.goto("https://www.youtube.com/verify", wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_timeout(5000)
        return {"url": page.url.split("?")[0], "text": page.locator("body").inner_text(timeout=5000).strip()[:1500],
                "shot": screenshot(page, episode, "verify_page")}
    except Exception as e:
        return {"error": str(e).splitlines()[0][:200]}


# --------------------------------------------------------------------- 실행 모드
def run_login_check(profile: Path, wait_min: int) -> int:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        ctx = launch(pw, profile)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(STUDIO, wait_until="domcontentloaded", timeout=60_000)
        log(f"크롬 창에서 구글 로그인을 끝내 주세요 (최대 {wait_min}분 대기)")
        end = time.time() + wait_min * 60
        ok = False
        while time.time() < end:
            page.wait_for_timeout(3000)
            if not is_login_url(page.url) and "studio.youtube.com" in page.url:
                if first_visible(page, ["#avatar-btn", "#create-icon", "button[aria-label*='만들기']"], 3) is not None:
                    ok = True
                    break
        ch = current_channel(page) if ok else ""
        ctx.close()
    print(json.dumps({"status": "logged_in" if ok else "needs_login", "channel": ch or None},
                     ensure_ascii=False))
    return EXIT_OK if ok else EXIT_LOGIN


def finish_simple(episode: str, rep: dict, args, error: str) -> int:
    rep.update(error=error)
    print(json.dumps(rep, ensure_ascii=False))
    return EXIT_FAIL


def probe_size(video: Path) -> tuple[int, int]:
    """ffprobe 로 (가로, 세로). 실패하면 (0, 0)."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height", "-of", "csv=p=0:s=x", str(video)],
                             capture_output=True, text=True, timeout=60, check=True).stdout
        m = re.search(r"(\d+)x(\d+)", out)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    except Exception:  # noqa: BLE001
        return (0, 0)


def qc_script(video: Path, args) -> str:
    """STT 비교 대본: --script > --order narration > 영상 옆 {에피소드}_report.json 의 tts_text."""
    if getattr(args, "script", None):
        return Path(args.script).read_text(encoding="utf-8-sig")
    if getattr(args, "order", None):
        return str(json.loads(Path(args.order).read_text(encoding="utf-8-sig")).get("narration") or "")
    # 에피소드명(_final 제거) 우선, 없으면 파일명 그대로(econ_..._final_report.json) 도 본다. 게이트 자체는 그대로.
    for name in (episode_of(video), video.stem):
        rp = video.with_name(name + "_report.json")
        if rp.is_file():
            try:
                d = json.loads(rp.read_text(encoding="utf-8"))
                t = str(d.get("tts_text") or "")
                if t.strip():
                    return t
            except (OSError, json.JSONDecodeError):
                pass
    return ""


TEST_DUMMY_VIDEO = ROOT / "state" / "approved_publish" / "test_assets" / "dummy_e2e_20261228.mp4"
TEST_DUMMY_TITLE = "[TEST] 20261228 FULL E2E"


def is_test_dummy_private(video: Path, title: str, visibility: str) -> bool:
    """품질 게이트 면제 조건: 더미 파일 + 제목 접두 + private 가 모두 맞을 때만(공개·일반 영상은 항상 게이트)."""
    try:
        return (Path(video).resolve() == TEST_DUMMY_VIDEO.resolve() and str(title).startswith(TEST_DUMMY_TITLE)
                and visibility == "private")
    except OSError:
        return False


def qc_gate(video: Path, args) -> dict:
    try:
        from ai_gateway import quality_gate as qg
        if getattr(args, "instrumental", False):   # 음악·무대사 영상(Cozy Block Lofi 쇼츠 #106): 대본이 없으니 4프레임 검수만
            fa = qg.frame_audit(video, None, "landscape" if args.qc_landscape else "portrait")
            return {"video": str(video), "frames": fa, "stt": {"ok": True, "skipped": "instrumental"},
                    "ok": bool(fa["ok"]), "status": "PASS" if fa["ok"] else "qc_failed"}
        script = qc_script(video, args)
        if not script.strip():
            return {"ok": False, "status": "qc_failed", "error": "STT 비교 대본 없음 (--script/--order 또는 *_report.json 필요)"}
        rr = (qg.make_focus_short_rerender(args.order, video.parent, video.name)
              if getattr(args, "order", None) else None)
        return qg.run_upload_gate(video, script, rr, expect="landscape" if args.qc_landscape else "portrait")
    except Exception as e:  # noqa: BLE001 — 게이트가 못 돌면 통과시키지 않는다
        return {"ok": False, "status": "qc_failed", "error": f"게이트 실행 실패: {str(e)[:300]}"}


def qc_reason(qc: dict) -> str:
    bits = []
    if qc.get("error"):
        bits.append(qc["error"])
    bits += (qc.get("frames") or {}).get("problems", [])
    st = qc.get("stt") or {}
    if st and not st.get("ok"):
        bits.append(f"STT 유사도 {st.get('ratio')} · 숫자 누락률 {st.get('number_miss_rate')} {st.get('missing_numbers') or ''}")
        bits += [f"컷 {c['cut']}: " + " / ".join(r["detail"] for r in c["reasons"]) for c in st.get("error_cuts") or []]
    return "; ".join(str(b) for b in bits)[:600]


def video_identity(video: Path | None) -> dict:
    """리포트용 영상 식별자 {name, bytes, mtime, path}. 파일이 없으면 name 만(예외 없음)."""
    if video is None:
        return {}
    video = Path(video)
    out: dict = {"name": video.name}
    try:
        st = video.stat()
    except OSError:
        return out
    out["bytes"] = st.st_size
    out["mtime"] = datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")
    try:
        out["path"] = video.resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError):
        out["path"] = video.name
    return out


def product_identity(order_arg: str | None, video: Path | None, episode: str) -> dict:
    """리포트용 상품 식별자 {number, name, output_name, order}. 주문서가 없거나 깨지면 {} (업로드를 막지 않는다)."""
    name = f"{episode}_order.json"
    cands = [Path(order_arg)] if order_arg else [(video.parent if video else REPORT_DIR) / name, REPORT_DIR / name]
    src = next((p for p in cands if p.is_file()), None)
    if src is None:
        return {}
    try:
        order = json.loads(src.read_text(encoding="utf-8-sig"))
        vals = {"number": product_meta.littly_number(order), "name": product_meta.product_name(order),
                "output_name": str(order.get("output_name") or order.get("name") or "").strip(), "order": src.name}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}
    return {k: v for k, v in vals.items() if v} if any(vals[k] for k in ("number", "name", "output_name")) else {}


def auto_meta(video: Path | None, meta_p: Path, order_arg: str | None, episode: str | None = None) -> Path | None:
    """메타 파일이 없을 때 주문서(리틀리 번호 있는 것)로 만든다 (작업 지시서 #193). 만든 주문서 경로를 돌려준다."""
    name = f"{episode or episode_of(video)}_order.json"
    cands = [Path(order_arg)] if order_arg else [(video.parent if video else REPORT_DIR) / name, REPORT_DIR / name]
    src = next((p for p in cands if p.is_file()), None)
    if src is None:
        return None
    try:
        order = json.loads(src.read_text(encoding="utf-8-sig"))
        if not product_meta.littly_number(order):
            return None
        product_meta.write_file(order, meta_p)
    except (OSError, ValueError, TypeError, AttributeError) as e:
        log(f"메타 자동 생성 실패: {src}: {e}")
        return None
    pinned = product_meta.build_meta(order)["pinned_comment"]
    log(f"메타 자동 생성(주문서): {src} · 고정댓글 {len(pinned)}자")
    return src


def run(args) -> int:
    video = Path(args.video) if args.video else None
    video_url = getattr(args, "video_url", None)
    if video_url and not video_id_of(video_url):
        return finish_simple("", base_report(args.channel), args, f"--video-url 에서 영상 id 를 찾을 수 없음: {video_url}")
    try:
        episode = episode_for(video, video_url, getattr(args, "episode", None))
    except ValueError as e:
        return finish_simple("", base_report(args.channel), args, str(e))
    meta_p = Path(args.meta) if args.meta else (video.with_name(episode_of(video) + "_meta.txt") if video else REPORT_DIR / f"{episode}_meta.txt")
    if video is None and not args.meta and not getattr(args, "order", None):
        return finish_simple(episode, base_report(args.channel), args, "고정댓글 본문이 없습니다(--meta 또는 --order)")
    rep = base_report(args.channel)
    rep["visibility"] = getattr(args, "visibility", "public")

    # 중복 업로드 방지: 이전 리포트에 영상 주소가 있으면(고정댓글 실패 포함) 멈춘다
    old = report_path(episode)
    prev_url, prev_rep = None, {}
    if old.is_file():
        try:
            prev_rep = json.loads(old.read_text(encoding="utf-8"))
            prev_url = prev_rep.get("url")
        except (OSError, json.JSONDecodeError):
            prev_rep = {}
    if video_url:     # #264 D: 수동 업로드분 — --video-url 이 리포트보다 우선
        prev_url = video_url
    if args.pin_only and prev_rep:     # 핀 전용 실행은 업로드 이력(aspect·popup_attempts 등)을 다시 만들지 않으므로 보존
        rep.update({**base_report(args.channel), **{k: v for k, v in prev_rep.items() if k not in ("error", "dry_run")}})
        rep["visibility"] = prev_rep.get("visibility") or rep["visibility"]
    if args.pin_only and prev_url:
        rep["url"] = prev_url      # --video-url 이 리포트 주소보다 우선, 실패해도 주소는 남긴다
    if args.pin_only and not prev_url:
        return finish_simple(episode, rep, args, "--pin-only: 이전 리포트에 영상 주소가 없음")
    if not args.dry_run and not args.force and not args.pin_only and old.is_file():
        try:
            prev = json.loads(old.read_text(encoding="utf-8"))
            if prev.get("url") and not prev.get("dry_run"):
                log(f"이미 업로드됨: {prev['url']} (다시 올리려면 --force)")
                print(json.dumps(prev, ensure_ascii=False))
                return EXIT_DUP
        except (OSError, json.JSONDecodeError):
            pass

    def finish(code: int, **kw) -> int:
        rep.update(kw)
        if args.dry_run:
            rep["dry_run"] = True
        note_alert(rep, episode, args)
        write_report(episode, rep, to_drive=not args.no_drive)
        print(json.dumps(rep, ensure_ascii=False))
        return code

    if args.channel not in CHANNELS:
        return finish(EXIT_FAIL, error=f"지원하지 않는 채널: {args.channel} (가능: {', '.join(CHANNELS)})")
    rep["meta_generated"] = False
    if not meta_p.is_file():
        src = auto_meta(video, meta_p, getattr(args, "order", None), episode)
        if src:
            rep["meta_generated"], rep["meta_source"] = True, str(src)
    if not meta_p.is_file():
        return finish(EXIT_FAIL, error=f"메타 파일 없음: {meta_p}")
    if not args.dry_run and not args.pin_only and (video is None or not video.is_file()):
        return finish(EXIT_FAIL, error=f"영상 파일 없음: {video}")
    if video is not None and video.is_file():       # 해상도로 가로/세로 자동 판별 (판별이 --qc-landscape 보다 우선)
        w, h = probe_size(video)
        if w and h:
            landscape = w >= h
            log(f"해상도 {w}x{h} → " + ("가로 자동 판별 (--qc-landscape 자동 적용)" if landscape
                                       else "세로 자동 판별 (--qc-landscape 해제)"))
            if args.qc_landscape and not landscape:
                log("--qc-landscape 지정됐지만 영상이 세로라 판별 결과를 따름")
            args.qc_landscape = landscape
        else:
            log("경고: 해상도 판별 실패 — --qc-landscape 지정값 그대로 사용")
        rep["aspect"] = {"width": w, "height": h, "landscape": bool(args.qc_landscape)}
    if video is not None:                           # #285: 사후 추적용 식별자(--pin-only 는 이전 리포트 값을 유지)
        rep["video"] = video_identity(video)
    prod = product_identity(getattr(args, "order", None), video, episode)
    if prod:
        rep["product"] = prod
    meta = parse_meta(meta_p.read_text(encoding="utf-8-sig"))
    errs = validate_meta(meta)
    if errs:
        return finish(EXIT_FAIL, error="; ".join(errs))
    if meta.get("product_number"):
        rep["product_number"] = meta["product_number"]
    if meta.get("coupang_link"):
        rep["coupang_link"] = meta["coupang_link"]      # 리틀리 등록용으로 리포트에만 기록
    log(f"제목: {meta['title']}")
    log(f"설명 {len(meta['description'])}자 · 고정댓글 {len(meta['pinned_comment'])}자")
    if args.dry_run and rep["meta_generated"]:
        log(f"dry-run 자동 생성 고정댓글:\n{meta['pinned_comment']}")

    if not args.dry_run and not args.pin_only:      # Phase 95(#103): 4프레임 + Whisper STT 게이트 — 둘 다 PASS 여야 업로드
        if is_test_dummy_private(video, meta["title"], getattr(args, "visibility", "public")):
            qc = {"ok": True, "status": "PASS", "skipped": "test_dummy_private"}   # [TEST] 더미+private 한정 면제
        else:
            qc = qc_gate(video, args)
        rep["qc"] = qc
        if not qc.get("ok"):
            log("품질 게이트 불합격 — 업로드 중단 (qc_failed)")
            return finish(EXIT_FAIL, ok=False, status="qc_failed", error="품질 게이트 불합격: " + qc_reason(qc))

    req_extras = {k: v for k, v in (("playlist", getattr(args, "playlist", None)),
                                    ("ai_label", getattr(args, "ai_label", None)),
                                    ("paid_promo", getattr(args, "paid_promo", None))) if v and v != "skip"}

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return finish(EXIT_FAIL, error="playwright 미설치: pip install playwright (크롬은 설치된 것을 사용)")

    with sync_playwright() as pw:
        try:
            ctx = launch(pw, Path(args.profile), headless=args.headless)
        except UploadError as e:
            return finish(EXIT_FAIL, error=str(e))
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(30_000)
        try:
            if args.pin_only:       # #119: 고정댓글만 달 때는 채널을 바꾸지 않고, 다르면 중단
                rep["url"] = prev_url      # 실패해도 리포트의 영상 주소는 남긴다 (중복 업로드 방지)
                open_studio(page)
                cur = current_channel(page)
                log(f"현재 채널: {cur or '(확인 불가)'}")
                if cur != args.channel:
                    raise UploadError(f"화면 채널이 '{cur}' — '{args.channel}' 이 아니라서 중단")
                rep["channel"] = cur
            else:
                rep["channel"] = ensure_channel(page, args.channel)
            if args.dry_run:
                how = open_upload_dialog(page)   # 만들기 → 파일 선택 창까지만, 파일은 넣지 않음
                log(f"dry-run: 업로드 창 열림 ({how}) — 파일 선택 직전에서 멈춤, 업로드는 하지 않음")
                screenshot(page, episode, "dryrun_upload")
                sel_check = validate_selectors(page)
                invalid = sum(len(v["invalid"]) for v in sel_check.values())
                log(f"dry-run: 셀렉터 {sum(v['total'] for v in sel_check.values())}개 검사, 문법 오류 {invalid}개")
                page.keyboard.press("Escape")
                return finish(EXIT_OK if not invalid else EXIT_FAIL, ok=not invalid,
                              status="dry_run_ok" if not invalid else "dry_run_selector_error",
                              upload_entry=how, selector_check=sel_check,
                              comment_text=meta["pinned_comment"] or None)

            if args.pin_only:
                url = prev_url
                log(f"고정댓글만 다시 시도: {url}")
            else:
                url = upload_video(page, video, meta, args.checks_timeout, landscape=args.qc_landscape,
                                   channel=args.channel, attempts=rep.setdefault("popup_attempts", []),
                                   visibility=getattr(args, "visibility", "public"),
                                   playlist=getattr(args, "playlist", None),
                                   ai_label=getattr(args, "ai_label", None),
                                   paid_promo=getattr(args, "paid_promo", None),
                                   extras=rep.setdefault("extras", {}))
                yt_msgs = rep.get("extras", {}).get("yt_messages")
                rep["extras"] = {k: bool(rep.get("extras", {}).get(k)) for k in req_extras} or rep.get("extras", {})
                if yt_msgs:   # 유튜브가 띄운 안내문(분류 포함) — 새 문구 조사용으로 리포트 최상위에 보존
                    rep["yt_messages"] = yt_msgs
                missing = [k for k in req_extras if not rep["extras"].get(k)]
                if missing:
                    rep["extras_missing"] = missing
                    log(f"세부 설정 미적용: {', '.join(missing)} — 업로드는 유지, --fix-extras 로 재시도")
                log(f"게시 완료: {url}")
            rep["url"] = url
            if not meta["pinned_comment"]:
                return finish(EXIT_OK, ok=True, status="published", pinned_comment=False)
            if skip_pin_for_private(getattr(args, "visibility", "public"), args.pin_only):
                # 비공개 영상은 유튜브가 댓글창을 열어 주지 않는다 — 고정댓글 자동 스킵(rc=0)
                log("비공개 업로드 — 고정댓글 스킵")
                return finish(EXIT_OK, ok=True, status="published", pinned_comment=False, pin_skipped="private")
            res = post_and_pin(page, video_id_of(url), meta["pinned_comment"])
            rep["comment_text"] = meta["pinned_comment"]
            rep["pin_check"] = {k: res[k] for k in ("check", "attempts", "errors")}
            status, error = pin_outcome(res)
            if not res["pinned"]:
                shot = screenshot(page, episode, "pin_fail")
                return finish(EXIT_FAIL, ok=False, status=status, pinned_comment=False, error=error,
                              pin_fail=pin_fail_record(res, shot),
                              pin_shot=drive_shot(shot, f"{episode}_pinned.png"))
            # #413: 고정 배지가 보이는 화면을 캡처해 드라이브에 증빙으로 남긴다
            shot = screenshot(page, episode, "pinned")
            return finish(EXIT_OK, ok=True, status=status, pinned_comment=True,
                          pin_shot=drive_shot(shot, f"{episode}_pinned.png"))
        except NeedsLogin as e:
            log(f"로그인 필요: {e} — 재시도하지 않고 종료")
            return finish(EXIT_LOGIN, ok=False, status="needs_login", error=str(e))
        except NeedsVerification as e:
            text = visible_dialog_text(page)
            log(f"화면 안내 문구:\n{text}")
            shot = screenshot(page, episode, "needs_verification")
            verify = probe_verify_page(page, episode)
            log(f"youtube.com/verify ({rep['channel']} 세션): {verify.get('text') or verify.get('error')}")
            return finish(EXIT_FAIL, ok=False, status="needs_verification", error=str(e),
                          block_text=text, block_shot=shot, verify_page=verify)
        except Exception as e:
            text = visible_dialog_text(page)
            log(f"오류: {str(e).splitlines()[0][:500]}\n화면 안내 문구:\n{text}")
            shot = screenshot(page, episode, "error")
            return finish(EXIT_FAIL, ok=False, status="error", error=str(e).splitlines()[0][:500],
                          block_text=text, block_shot=shot)
        finally:
            try:
                ctx.close()
            except Exception:
                pass


# --------------------------------------------------------------------- #299 내리기(비공개)
TD_TRIGGER = ["ytcp-video-metadata-visibility #select-button", "ytcp-video-metadata-visibility ytcp-icon-button",
              "ytcp-video-metadata-visibility", "#visibility-text"]
TD_PRIVATE = ["ytcp-video-visibility-select-dialog tp-yt-paper-radio-button[name='PRIVATE']",
              "#visibility-radios tp-yt-paper-radio-button[name='PRIVATE']",
              "tp-yt-paper-radio-button[name='PRIVATE']", "[role=radio][name='PRIVATE']",
              "tp-yt-paper-radio-button:has-text('비공개')", "tp-yt-paper-radio-button:has(:text-is('Private'))"]
TD_PUBLIC = ["ytcp-video-visibility-select-dialog tp-yt-paper-radio-button[name='PUBLIC']",
             "#visibility-radios tp-yt-paper-radio-button[name='PUBLIC']",
             "tp-yt-paper-radio-button[name='PUBLIC']", "[role=radio][name='PUBLIC']",
             # '공개' 부분일치는 '비공개'·'일부 공개' 를 먼저 잡는다 → 정확히 같은 글자만(:text-is)
             "tp-yt-paper-radio-button:has(:text-is('공개'))", "tp-yt-paper-radio-button:has(:text-is('Public'))"]
TD_DIALOG_SAVE = ["ytcp-video-visibility-select-dialog ytcp-button#save-button", "ytcp-video-visibility-select-dialog #save-button",
                  "ytcp-video-visibility-select-dialog ytcp-button:has-text('저장')",
                  "ytcp-video-visibility-select-dialog ytcp-button:has-text('완료')",
                  "tp-yt-paper-dialog ytcp-button:has-text('완료')", "ytcp-button:has-text('완료')",
                  "button:has-text('완료')", "ytcp-button#save-button"]
TD_PAGE_SAVE = ["ytcp-button#save", "#save", "ytcp-button#save-button", "ytcp-button:has-text('저장')",
                "ytcp-button:has-text('Save')"]


def _td_state(page) -> str:
    """편집 화면의 공개 상태 문구 → 공개/일부 공개/비공개/(확인 불가)."""
    loc = first_visible(page, ["ytcp-video-metadata-visibility", "#visibility-text"], 15)
    t = norm(loc.inner_text()) if loc is not None else ""
    if "비공개" in t or "Private" in t:
        return "비공개"
    if "일부" in t or "Unlisted" in t:
        return "일부 공개"
    if "공개" in t or "Public" in t:
        return "공개"
    return "(확인 불가)"


def run_take_down(args, target: str = "비공개") -> int:
    """영상 1개를 비공개로 바꾼다(삭제 아님). 결과는 rendered/takedown_<id>_report.json.

    target="공개" 이면 반대로 공개 전환(승인 큐의 '1시간 뒤 공개' 단계, `--make-public`)."""
    raw = (args.make_public if target == "공개" else args.take_down).strip()
    vid = raw if re.fullmatch(r"[A-Za-z0-9_-]{11}", raw) else video_id_of(raw)
    if not vid:
        print("영상 ID 를 읽지 못함:", raw)
        return EXIT_FAIL
    want = args.channel or "숫자로 읽는 세상"
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    shot_p = REPORT_DIR / f"takedown_{vid}.png"
    rep = {"schema": "takedown_v1", "video_id": vid, "url": f"https://youtu.be/{vid}", "channel": want,
           "before": None, "after": None, "ok": False, "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
           "shot": str(shot_p), "note": None}

    def save(code: int) -> int:
        (REPORT_DIR / f"takedown_{vid}_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(rep, ensure_ascii=False))
        return code

    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        try:
            ctx = launch(pw, Path(args.profile), headless=args.headless)
        except UploadError as e:
            rep["note"] = str(e)[:200]
            return save(EXIT_FAIL)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(30_000)
        try:
            ensure_channel(page, want)
            close_popups(page)
            for attempt in (1, 2):
                try:
                    page.goto(f"https://studio.youtube.com/video/{vid}/edit", wait_until="domcontentloaded", timeout=60_000)
                    page.wait_for_timeout(3000)
                    check_login(page)
                    close_popups(page)
                    before = _td_state(page)
                    rep["before"] = rep["before"] or before
                    if before != target:
                        trig = must(page, TD_TRIGGER, "공개 상태 버튼", 20)
                        log(f"[take-down] trigger 클릭 (시도 {attempt})")
                        robust_click(page, trig)
                        page.wait_for_timeout(1200)
                        tsel = TD_PRIVATE if target == "비공개" else TD_PUBLIC
                        radio = must(page, tsel, f"{target} 선택", 15)
                        for sel in tsel:
                            if first_visible(page, [sel], 0.5) is not None:
                                log(f"[take-down] selector={sel}")
                                break
                        robust_click(page, radio)
                        page.wait_for_timeout(600)
                        d = first_visible(page, TD_DIALOG_SAVE, 6)
                        if d is not None:
                            robust_click(page, d)
                            page.wait_for_timeout(1200)
                        sv = first_visible(page, TD_PAGE_SAVE, 10)
                        if sv is not None and is_enabled(sv):
                            robust_click(page, sv)
                            page.wait_for_timeout(4000)
                    page.reload(wait_until="domcontentloaded")
                    page.wait_for_timeout(3500)
                    close_popups(page)
                    after = _td_state(page)
                    rep["after"] = after
                    page.screenshot(path=str(shot_p))
                    if after == target:
                        rep["ok"] = True
                        break
                except UploadError as e:
                    rep["note"] = str(e)[:200]
            if not rep["ok"] and not rep["note"]:
                rep["note"] = f"저장 뒤에도 공개 상태가 {rep['after']}"
            return save(EXIT_OK if rep["ok"] else EXIT_FAIL)
        except NeedsLogin as e:
            rep["note"] = "needs_login: " + str(e)[:150]
            return save(EXIT_LOGIN)
        except Exception as e:  # noqa: BLE001
            rep["note"] = str(e).splitlines()[0][:200]
            return save(EXIT_FAIL)
        finally:
            ctx.close()


TD_UNLISTED = ["ytcp-video-visibility-select-dialog tp-yt-paper-radio-button[name='UNLISTED']",
               "#visibility-radios tp-yt-paper-radio-button[name='UNLISTED']",
               "tp-yt-paper-radio-button[name='UNLISTED']", "[role=radio][name='UNLISTED']",
               "tp-yt-paper-radio-button:has-text('일부 공개')", "tp-yt-paper-radio-button:has(:text-is('Unlisted'))"]
VISIBILITIES = ("private", "unlisted", "public")
_VIS = {"private": ("비공개", TD_PRIVATE), "unlisted": ("일부 공개", TD_UNLISTED), "public": ("공개", TD_PUBLIC)}

UM_TITLE = ["ytcp-video-metadata-editor #title-textarea #textbox", "#title-textarea #textbox",
            "ytcp-social-suggestion-input#title-textarea #textbox", "#textbox[contenteditable][aria-label*='제목']",
            "#textbox[contenteditable][aria-label*='title' i]"]


def visibility_guard(current_title: str | None, confirm_title: str, visibility: str) -> str | None:
    """공개 상태 전환 안전 가드. 통과면 None. 허용값 3종 + confirm_title 정확 일치(공백 정규화 후)."""
    if visibility not in VISIBILITIES:
        return f"visibility 는 {'/'.join(VISIBILITIES)} 중 하나"
    if not (confirm_title or "").strip() or confirm_title != confirm_title.strip():
        return "confirm_title 필수(앞뒤 공백 금지)"
    if current_title is not None and norm(current_title) != norm(confirm_title):
        return f"현재 제목 불일치 — 중단(현재: {norm(current_title)[:40]})"
    return None


def run_set_visibility(args) -> int:
    """영상 1개의 공개 상태를 private/unlisted/public 으로 전환. 현재 제목 == --confirm-title 일 때만 저장.
    결과는 rendered/setvis_<id>_report.json. 실행은 승인 큐 1탭 버튼(youtube_visibility)에서만 호출한다."""
    raw = args.set_visibility.strip()
    vid = raw if re.fullmatch(r"[A-Za-z0-9_-]{11}", raw) else video_id_of(raw)
    to = args.to
    want = args.channel or "숫자로 읽는 세상"
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    shot_p = REPORT_DIR / f"setvis_{vid}.png"
    rep = {"schema": "setvis_v1", "video_id": vid, "channel": want, "to": to, "before_title": None, "before": None,
           "after": None, "ok": False, "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "shot": str(shot_p), "note": None}

    def save(code: int) -> int:
        if vid:
            (REPORT_DIR / f"setvis_{vid}_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(rep, ensure_ascii=False))
        return code

    why = visibility_guard(None, args.confirm_title or "", to or "")
    if not vid:
        rep["note"] = f"영상 ID 를 읽지 못함: {raw}"
        return save(EXIT_FAIL)
    if why:
        rep["note"] = why
        return save(EXIT_FAIL)
    label, tsel = _VIS[to]
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        try:
            ctx = launch(pw, Path(args.profile), headless=args.headless)
        except UploadError as e:
            rep["note"] = str(e)[:200]
            return save(EXIT_FAIL)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(30_000)
        try:
            ensure_channel(page, want)
            close_popups(page)
            page.goto(f"https://studio.youtube.com/video/{vid}/edit", wait_until="domcontentloaded", timeout=60_000)
            page.wait_for_timeout(3000)
            check_login(page)
            close_popups(page)
            cur = must(page, UM_TITLE, "제목 칸", 20).inner_text()
            rep["before_title"] = norm(cur)
            why = visibility_guard(cur, args.confirm_title, to)
            if why:
                rep["note"] = why
                return save(EXIT_FAIL)
            rep["before"] = _td_state(page)
            if args.dry_run:
                rep["note"] = "dry_run — 저장 안 함"
                rep["ok"] = True
                return save(EXIT_OK)
            if rep["before"] != label:
                robust_click(page, must(page, TD_TRIGGER, "공개 상태 버튼", 20))
                page.wait_for_timeout(1200)
                robust_click(page, must(page, tsel, f"{label} 선택", 15))
                page.wait_for_timeout(600)
                d = first_visible(page, TD_DIALOG_SAVE, 6)
                if d is not None:
                    robust_click(page, d)
                    page.wait_for_timeout(1200)
                sv = first_visible(page, TD_PAGE_SAVE, 10)
                if sv is not None and is_enabled(sv):
                    robust_click(page, sv)
                    page.wait_for_timeout(4000)
            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(3500)
            close_popups(page)
            rep["after"] = _td_state(page)
            page.screenshot(path=str(shot_p))
            rep["ok"] = rep["after"] == label
            if not rep["ok"]:
                rep["note"] = f"저장 뒤에도 공개 상태가 {rep['after']}"
            return save(EXIT_OK if rep["ok"] else EXIT_FAIL)
        except NeedsLogin as e:
            rep["note"] = "needs_login: " + str(e)[:150]
            return save(EXIT_LOGIN)
        except Exception as e:  # noqa: BLE001
            rep["note"] = str(e).splitlines()[0][:200]
            return save(EXIT_FAIL)
        finally:
            ctx.close()


def set_visibility(video_id: str, visibility: str, confirm_title: str, channel: str | None = None,
                   dry_run: bool = False) -> dict:
    """공개 상태 전환 API. 허용값·confirm_title 은 브라우저 열기 전에 먼저 거부한다. 리포트 dict 반환."""
    why = visibility_guard(None, confirm_title, visibility)
    if why:
        return {"ok": False, "note": why, "video_id": video_id}
    argv = ["--set-visibility", video_id, "--to", visibility, "--confirm-title", confirm_title]
    if channel:
        argv += ["--channel", channel]
    if dry_run:
        argv.append("--dry-run")
    ns = build_parser().parse_args(argv)
    code = run_set_visibility(ns)
    vid = video_id if re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id) else video_id_of(video_id)
    rp = REPORT_DIR / f"setvis_{vid}_report.json"
    rep = json.loads(rp.read_text(encoding="utf-8")) if rp.is_file() else {}
    return {**rep, "ok": code == EXIT_OK and bool(rep.get("ok")), "exit_code": code}


# --------------------------------------------------------------------- 영구 삭제(비공개 + 제목 일치만)
DV_MENU = ["ytcp-icon-button[aria-label='옵션']", "ytcp-icon-button[aria-label='Options']",
           "ytcp-icon-button#overflow-menu-button", "#overflow-menu-button", "ytcp-icon-button[aria-label*='옵션']",
           "ytcp-icon-button[aria-label*='More' i]", "ytcp-video-metadata-editor-header ytcp-icon-button[icon='icons:more-vert']"]
DV_ITEM = ["tp-yt-paper-item:has-text('영구 삭제')", "ytcp-text-menu tp-yt-paper-item:has-text('영구 삭제')",
           "tp-yt-paper-item:has-text('Delete forever')", "[role=menuitem]:has-text('영구 삭제')",
           "[role=menuitem]:has-text('Delete forever')",
           # 실측 menu_dump(오프라인 저장/삭제/광고/…): 항목명이 정확히 '삭제'. 원인: text-matches 는 가장 안쪽 텍스트 노드 요소
           # (paper-item 의 자식)에 걸려 'tp-yt-paper-item:text-matches' 가 빗나감 → has-text 정규식(요소 전체 텍스트, 완전 일치)로 매칭.
           "tp-yt-paper-item:has-text(/^\\s*삭제\\s*$/)", "ytcp-text-menu tp-yt-paper-item:has-text(/^\\s*삭제\\s*$/)",
           "[role=menuitem]:has-text(/^\\s*삭제\\s*$/)", "tp-yt-paper-item:has(:text-is('삭제'))",
           # 문구 변형(완전 삭제·Delete permanently) 폴백 — 다운로드 등 다른 항목은 잡지 않는 정규식
           "tp-yt-paper-item:text-matches('영구|완전.*삭제|^\\s*삭제\\s*$|Delete (forever|permanently)', 'i')",
           "ytcp-text-menu [role=menuitem]:text-matches('영구|완전.*삭제|^\\s*삭제\\s*$|Delete (forever|permanently)', 'i')"]
DV_MENU_DUMP_JS = ("() => [...document.querySelectorAll('tp-yt-paper-item,[role=menuitem],ytcp-text-menu *')]"
                   ".filter(e => e.offsetParent && e.children.length === 0).map(e => (e.innerText||'').trim()).filter(Boolean).slice(0, 30)")
DV_CHECK = ["ytcp-video-confirmation-dialog ytcp-checkbox-lit", "ytcp-confirmation-dialog ytcp-checkbox-lit",
            "tp-yt-paper-dialog ytcp-checkbox-lit", "tp-yt-paper-dialog tp-yt-paper-checkbox",
            "ytcp-confirmation-dialog #confirm-checkbox", "ytcp-confirmation-dialog [role=checkbox]",
            "tp-yt-paper-dialog [role=checkbox]"]
DV_CONFIRM = ["ytcp-confirmation-dialog ytcp-button#confirm-button", "#confirm-button",
              "tp-yt-paper-dialog ytcp-button:has-text('영구 삭제')", "ytcp-confirmation-dialog ytcp-button:has-text('Delete forever')",
              "ytcp-button:has-text('영구 삭제')"]


def delete_guard(current_title: str | None, confirm_title: str, state: str | None) -> str | None:
    """영구 삭제 안전 가드. 통과면 None. 비공개 + 제목 정확 일치(공백 정규화)일 때만 허용.
    state=None 은 브라우저 열기 전 사전 점검(제목·상태는 화면에서 다시 확인)."""
    if not (confirm_title or "").strip() or confirm_title != confirm_title.strip():
        return "confirm_title 필수(앞뒤 공백 금지)"
    if current_title is not None and norm(current_title) != norm(confirm_title):
        return f"현재 제목 불일치 — 중단(현재: {norm(current_title)[:40]})"
    if state is not None and state != "비공개":
        return f"공개 상태가 '{state}' — 비공개 영상만 삭제 가능(차단)"
    return None


def run_delete_video(args) -> int:
    """영상 1개를 YouTube Studio 에서 영구 삭제(⋮ → 영구 삭제 → 확인 체크 → 영구 삭제).
    현재 제목 == --confirm-title 이고 상태가 비공개일 때만. 되돌릴 수 없으므로 --dry-run 은 가드까지만 확인.
    결과는 rendered/deletevideo_<id>_report.json. 실행은 승인 큐 1탭 버튼(youtube_delete)에서만 호출한다."""
    raw = args.delete_video.strip()
    vid = raw if re.fullmatch(r"[A-Za-z0-9_-]{11}", raw) else video_id_of(raw)
    want = args.channel or "숫자로 읽는 세상"
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    shot_p = REPORT_DIR / f"deletevideo_{vid}.png"
    rep = {"schema": "deletevideo_v1", "video_id": vid, "channel": want, "before_title": None, "before": None,
           "deleted": False, "ok": False, "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
           "shot": str(shot_p), "note": None}

    def save(code: int) -> int:
        if vid:
            (REPORT_DIR / f"deletevideo_{vid}_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(rep, ensure_ascii=False))
        return code

    if not vid:
        rep["note"] = f"영상 ID 를 읽지 못함: {raw}"
        return save(EXIT_FAIL)
    why = delete_guard(None, args.confirm_title or "", None)
    if why:
        rep["note"] = why
        return save(EXIT_FAIL)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        try:
            ctx = launch(pw, Path(args.profile), headless=args.headless)
        except UploadError as e:
            rep["note"] = str(e)[:200]
            return save(EXIT_FAIL)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(30_000)
        try:
            ensure_channel(page, want)
            close_popups(page)
            page.goto(f"https://studio.youtube.com/video/{vid}/edit", wait_until="domcontentloaded", timeout=60_000)
            page.wait_for_timeout(3000)
            check_login(page)
            close_popups(page)
            cur = must(page, UM_TITLE, "제목 칸", 20).inner_text()
            rep["before_title"] = norm(cur)
            rep["before"] = _td_state(page)
            why = delete_guard(cur, args.confirm_title, rep["before"])  # 공개·일부 공개·확인 불가 → 모두 차단
            if why:
                rep["note"] = why
                return save(EXIT_FAIL)
            if args.dry_run:
                rep["note"] = "dry_run — 삭제 안 함(가드 통과)"
                rep["ok"] = True
                return save(EXIT_OK)
            robust_click(page, must(page, DV_MENU, "옵션(⋮) 버튼", 15))
            page.wait_for_timeout(800)
            if first_visible(page, DV_ITEM, 10) is None:  # 실패 시 읽기 전용으로 메뉴 문구만 리포트에 남긴다(클릭 없음)
                try:
                    rep["menu_dump"] = page.evaluate(DV_MENU_DUMP_JS)
                except Exception:  # noqa: BLE001
                    rep["menu_dump"] = None
                page.screenshot(path=str(shot_p))
            robust_click(page, must(page, DV_ITEM, "영구 삭제 메뉴", 2))
            page.wait_for_timeout(1200)
            robust_click(page, must(page, DV_CHECK, "삭제 확인 체크박스", 10))
            page.wait_for_timeout(500)
            page.screenshot(path=str(shot_p))
            robust_click(page, must(page, DV_CONFIRM, "영구 삭제 확인 버튼", 10))
            page.wait_for_timeout(4000)
            page.goto(f"https://studio.youtube.com/video/{vid}/edit", wait_until="domcontentloaded", timeout=60_000)
            page.wait_for_timeout(3000)
            gone = first_visible(page, UM_TITLE, 5) is None  # 편집 화면이 더는 열리지 않아야 삭제 성공
            rep["deleted"] = rep["ok"] = gone
            if not gone:
                rep["note"] = "삭제 뒤에도 편집 화면이 열림 — 실패로 처리"
            return save(EXIT_OK if gone else EXIT_FAIL)
        except NeedsLogin as e:
            rep["note"] = "needs_login: " + str(e)[:150]
            return save(EXIT_LOGIN)
        except Exception as e:  # noqa: BLE001
            rep["note"] = str(e).splitlines()[0][:200]
            return save(EXIT_FAIL)
        finally:
            ctx.close()


def delete_video(video_id: str, confirm_title: str, channel: str | None = None, dry_run: bool = False) -> dict:
    """영구 삭제 API. confirm_title 불량은 브라우저 열기 전에 거부한다. 리포트 dict 반환."""
    why = delete_guard(None, confirm_title, None)
    if why:
        return {"ok": False, "note": why, "video_id": video_id}
    argv = ["--delete-video", video_id, "--confirm-title", confirm_title]
    if channel:
        argv += ["--channel", channel]
    if dry_run:
        argv.append("--dry-run")
    code = run_delete_video(build_parser().parse_args(argv))
    vid = video_id if re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id) else video_id_of(video_id)
    rp = REPORT_DIR / f"deletevideo_{vid}_report.json"
    rep = json.loads(rp.read_text(encoding="utf-8")) if rp.is_file() else {}
    return {**rep, "ok": code == EXIT_OK and bool(rep.get("ok")), "exit_code": code}


UM_DESC = ["ytcp-video-metadata-editor #description-textarea #textbox", "#description-textarea #textbox",
           "ytcp-social-suggestion-input#description-textarea #textbox", "#textbox[contenteditable][aria-label*='설명']",
           "#textbox[contenteditable][aria-label*='description' i]"]


def update_guard(current_title: str, confirm_title: str, new_title: str | None, new_desc: str | None) -> str | None:
    """제목·설명 수정 안전 가드. 통과면 None, 아니면 차단 사유. 현재 제목이 confirm 과 다르면 다른 영상이다."""
    if not (confirm_title or "").strip() or confirm_title != confirm_title.strip():
        return "confirm_title 필수(앞뒤 공백 금지)"
    if new_title is None and new_desc is None:
        return "수정할 제목·설명이 없음"
    if new_title is not None and not new_title.strip():
        return "새 제목이 비어 있음"
    if norm(current_title) != norm(confirm_title):
        return f"현재 제목 불일치 — 중단(현재: {norm(current_title)[:40]})"
    return None


def saved_mismatch(new_title: str | None, after_title: str, new_desc: str | None, after_desc: str | None) -> str | None:
    """저장 뒤 화면 값이 요청과 같은지. 같으면 None, 다르면 사유(제목·설명 둘 다 본다)."""
    if new_title is not None and after_title != norm(new_title):
        return "저장 뒤 제목이 요청과 다름"
    if new_desc is not None and (after_desc or "") != norm(new_desc):
        return "저장 뒤 설명이 요청과 다름(저장 안 됨)"
    return None


def run_update_meta(args) -> int:
    """이미 올라간 영상 1개의 제목·설명만 수정(공개 상태 불변). 현재 제목이 --confirm-title 과 같을 때만 저장.
    결과는 rendered/updatemeta_<id>_report.json."""
    raw = args.update_meta.strip()
    vid = raw if re.fullmatch(r"[A-Za-z0-9_-]{11}", raw) else video_id_of(raw)
    if not vid:
        print("영상 ID 를 읽지 못함:", raw)
        return EXIT_FAIL
    want = args.channel or "숫자로 읽는 세상"
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    shot_p = REPORT_DIR / f"updatemeta_{vid}.png"
    rep = {"schema": "updatemeta_v1", "video_id": vid, "channel": want, "before_title": None, "after_title": None,
           "ok": False, "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "shot": str(shot_p), "note": None}

    def save(code: int) -> int:
        (REPORT_DIR / f"updatemeta_{vid}_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(rep, ensure_ascii=False))
        return code

    new_t, new_d = args.new_title, args.new_desc
    if not args.confirm_title:
        rep["note"] = "confirm_title 필수"
        return save(EXIT_FAIL)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        try:
            ctx = launch(pw, Path(args.profile), headless=args.headless)
        except UploadError as e:
            rep["note"] = str(e)[:200]
            return save(EXIT_FAIL)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(30_000)
        try:
            ensure_channel(page, want)
            close_popups(page)
            page.goto(f"https://studio.youtube.com/video/{vid}/edit", wait_until="domcontentloaded", timeout=60_000)
            page.wait_for_timeout(3000)
            check_login(page)
            close_popups(page)
            tbox = must(page, UM_TITLE, "제목 칸", 20)
            cur = tbox.inner_text()
            rep["before_title"] = norm(cur)
            why = update_guard(cur, args.confirm_title, new_t, new_d)
            if why:
                rep["note"] = why
                return save(EXIT_FAIL)
            if args.dry_run:
                rep["note"] = "dry_run — 저장 안 함"
                rep["ok"] = True
                return save(EXIT_OK)
            if new_t is not None:
                fill_textbox(page, tbox, new_t)
            if new_d is not None:
                dbox = must(page, UM_DESC, "설명 칸", 15)
                fill_textbox(page, dbox, new_d)
                if norm(dbox.inner_text()) != norm(new_d):  # 입력이 안 먹었으면 1회 재입력
                    fill_textbox(page, dbox, new_d)
                if norm(dbox.inner_text()) != norm(new_d):
                    rep["note"] = "설명 칸 입력 실패(입력 뒤 내용이 다름) — 저장 안 함"
                    return save(EXIT_FAIL)
            sv = must(page, TD_PAGE_SAVE, "저장 버튼", 10)
            if not is_enabled(sv):
                rep["note"] = "저장 버튼 비활성(변경 없음?)"
                return save(EXIT_FAIL)
            robust_click(page, sv)
            # 저장이 끝나면 저장 버튼이 다시 비활성이 된다. 고정 4초 뒤 새로고침하면 저장 전에 변경이 날아갈 수 있다.
            for _ in range(25):
                page.wait_for_timeout(1000)
                try:
                    if not is_enabled(must(page, TD_PAGE_SAVE, "저장 버튼", 3)):
                        break
                except UploadError:
                    break
            page.wait_for_timeout(1500)
            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(3500)
            close_popups(page)
            after = norm(must(page, UM_TITLE, "제목 칸", 20).inner_text())
            rep["after_title"] = after
            after_d = norm(must(page, UM_DESC, "설명 칸", 15).inner_text()) if new_d is not None else None
            rep["after_desc_head"] = (after_d or "")[:60] if new_d is not None else None
            page.screenshot(path=str(shot_p))
            why = saved_mismatch(new_t, after, new_d, after_d)
            rep["ok"] = why is None
            if why:
                rep["note"] = why
            return save(EXIT_OK if rep["ok"] else EXIT_FAIL)
        except NeedsLogin as e:
            rep["note"] = "needs_login: " + str(e)[:150]
            return save(EXIT_LOGIN)
        except Exception as e:  # noqa: BLE001
            rep["note"] = str(e).splitlines()[0][:200]
            return save(EXIT_FAIL)
        finally:
            ctx.close()


# --------------------------------------------------------------------- #405 세부 설정 재적용(재생목록·AI 라벨)
def run_fix_extras(args) -> int:
    """이미 올라간 영상의 재생목록·유료 프로모션·AI 사용 라벨만 다시 맞춘다 (업로드 없음)."""
    raw = args.fix_extras or ""
    vid = video_id_of(raw)
    if not vid:
        print(json.dumps({"ok": False, "status": "bad_args", "error": "--fix-extras 에는 영상 ID/URL 이 필요합니다"},
                         ensure_ascii=False))
        return EXIT_FAIL
    if not args.channel:
        print(json.dumps({"ok": False, "status": "bad_args", "error": "--channel 이 필요합니다"}, ensure_ascii=False))
        return EXIT_FAIL
    req = {k: v for k, v in (("playlist", args.playlist), ("ai_label", args.ai_label),
                             ("paid_promo", args.paid_promo)) if v and v != "skip"}
    episode = args.episode or vid
    rep = base_report(args.channel)
    rep.update({"mode": "fix_extras", "url": watch_url(vid), "visibility": None, "requested": req})
    if not req:
        print(json.dumps({"ok": False, "status": "bad_args",
                          "error": "바꿀 항목이 없습니다 (--playlist/--ai-label/--paid-promo)"}, ensure_ascii=False))
        return EXIT_FAIL

    def finish(code: int, **kw) -> int:
        rep.update(kw)
        if args.dry_run:
            rep["dry_run"] = True
        write_report(episode, rep, to_drive=not args.no_drive)
        print(json.dumps(rep, ensure_ascii=False))
        return code

    if args.dry_run:
        return finish(EXIT_OK, ok=True, status="dry_run_plan")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return finish(EXIT_FAIL, ok=False, status="error", error="playwright 미설치")
    with sync_playwright() as pw:
        try:
            ctx = launch(pw, Path(args.profile), headless=args.headless)
        except UploadError as e:
            return finish(EXIT_FAIL, ok=False, status="error", error=str(e))
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(30_000)
        try:
            open_studio(page)
            rep["channel"] = ensure_channel(page, args.channel)
            page.goto(f"https://studio.youtube.com/video/{vid}/edit", wait_until="domcontentloaded", timeout=60_000)
            page.wait_for_timeout(4000)
            check_login(page)
            if first_visible(page, ["ytcp-video-metadata-editor", "#title-textarea", "ytcp-video-metadata-visibility"], 20) is None:
                raise UploadError("영상 세부정보 화면이 열리지 않음")
            expand_advanced(page, 10)
            if args.read_only:        # #405: 읽기만 — 저장·클릭 없이 현재 값만 확인
                state = read_details_state(page)
                rep["state"] = state
                shot = screenshot(page, episode, "read_only")
                missing = []
                if args.playlist and args.playlist not in str(state.get("playlist") or ""):
                    missing.append("playlist")
                if args.ai_label and args.ai_label != "skip" and state.get("ai_label") is not (args.ai_label == "yes"):
                    missing.append("ai_label")
                if args.paid_promo and args.paid_promo != "skip" and state.get("paid_promo") is not (args.paid_promo == "yes"):
                    missing.append("paid_promo")
                if missing:
                    return finish(EXIT_FAIL, ok=False, status="read_only_mismatch", missing=missing, shot=shot,
                                  error="화면 값이 기대와 다름: " + ", ".join(missing))
                return finish(EXIT_OK, ok=True, status="read_only", shot=shot)
            setd: dict = {}
            if req.get("playlist"):
                setd["playlist"] = select_playlist(page, req["playlist"])
            if "paid_promo" in req:
                setd["paid_promo"] = set_paid_promo(page, req["paid_promo"])
            if "ai_label" in req:
                setd["ai_label"] = set_ai_label(page, req["ai_label"])
            rep["set"] = setd
            save = first_visible(page, ["ytcp-button#save", "#save", "ytcp-button:has-text('저장')",
                                        "ytcp-button:has-text('Save')"], 8)
            if save is not None:
                robust_click(page, save)
                page.wait_for_timeout(3500)
                log("저장 누름")
            state = read_details_state(page)
            rep["state"] = state
            missing = []
            if req.get("playlist") and req["playlist"] not in str(state.get("playlist") or ""):
                missing.append("playlist")
            if "ai_label" in req and state.get("ai_label") is not (req["ai_label"] == "yes"):
                missing.append("ai_label")
            if "paid_promo" in req and state.get("paid_promo") is not (req["paid_promo"] == "yes"):
                missing.append("paid_promo")
            shot = screenshot(page, episode, "fix_extras")
            if missing:
                return finish(EXIT_FAIL, ok=False, status="extras_unverified", missing=missing, shot=shot,
                              error="저장 후 확인 실패: " + ", ".join(missing))
            return finish(EXIT_OK, ok=True, status="extras_ok", shot=shot)
        except NeedsLogin as e:
            return finish(EXIT_LOGIN, ok=False, status="needs_login", error=str(e))
        except Exception as e:  # noqa: BLE001
            shot = screenshot(page, episode, "fix_extras_error")
            return finish(EXIT_FAIL, ok=False, status="error", error=str(e).splitlines()[0][:400], shot=shot)
        finally:
            try:
                ctx.close()
            except Exception:
                pass


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="집 PC 유튜브 쇼츠 자동 업로더")
    ap.add_argument("--video", help="*_final.mp4 경로")
    ap.add_argument("--video-url", help="이미 올라간 영상 주소(shorts/·youtu.be/·watch?v=) — --pin-only 와 함께 수동 업로드분 고정댓글용")
    ap.add_argument("--episode", help="리포트 이름으로 쓸 에피소드(기본: 영상 파일명, --video-url 만 있으면 영상 id)")
    ap.add_argument("--meta", help="*_meta.txt 경로 (없으면 영상 옆에서 찾음)")
    ap.add_argument("--channel", choices=CHANNELS, help="올릴 채널")
    ap.add_argument("--profile", default=str(DEFAULT_PROFILE), help="전용 크롬 프로필 폴더")
    ap.add_argument("--login-check", action="store_true", help="최초 1회 로그인 / 로그인 상태 확인")
    ap.add_argument("--login-wait", type=int, default=10, help="--login-check 대기 시간(분)")
    ap.add_argument("--dry-run", action="store_true", help="파싱·로그인·채널 전환·업로드 창 열기까지만 (파일은 안 넣음)")
    ap.add_argument("--force", action="store_true", help="이미 업로드된 에피소드도 다시 업로드")
    ap.add_argument("--pin-only", action="store_true", help="업로드 없이 리포트의 영상에 고정댓글만 다시 달기")
    ap.add_argument("--pin-check", action="store_true", help="리포트의 영상에 댓글이 고정돼 있는지 읽기만 하고 확인")
    ap.add_argument("--headless", action="store_true", help="창 없이 실행 (권장하지 않음)")
    ap.add_argument("--no-drive", action="store_true", help="리포트를 드라이브에 복사하지 않음")
    ap.add_argument("--order", help="주문서 JSON (STT 대본·불합격 시 1회 자동 재렌더용)")
    ap.add_argument("--script", help="STT 비교용 TTS 대본 텍스트 파일")
    ap.add_argument("--instrumental", action="store_true", help="대사 없는 음악 영상: STT 게이트 생략, 프레임 검수만")
    ap.add_argument("--qc-landscape", action="store_true", help="가로(16:9) 영상 품질 게이트")
    ap.add_argument("--checks-timeout", type=int, default=CHECKS_TIMEOUT_DEFAULT, help="저작권 검사 대기 최대 초")
    ap.add_argument("--take-down", help="(#299) 영상 ID/URL 1개를 비공개로 바꾸고 종료 (삭제 아님, 업로드와 함께 쓰지 않음)")
    ap.add_argument("--make-public", help="(승인 큐) 영상 ID/URL 1개를 공개로 전환하고 종료 (--take-down 의 반대)")
    ap.add_argument("--visibility", choices=("public", "unlisted", "private"), default="public",
                    help="공개 상태 (기본 public, 작업 지시서 #172)")
    ap.add_argument("--playlist", help=f"재생목록 이름 (#405, 리빙픽은 '{LIVINGPICK_PLAYLIST}')")
    ap.add_argument("--ai-label", choices=EXTRAS_VALUES, default="skip", help="AI 사용 여부 라벨 (#405)")
    ap.add_argument("--paid-promo", choices=EXTRAS_VALUES, default="skip", help="유료 프로모션 (#405)")
    ap.add_argument("--fix-extras", help="(#405) 이미 올라간 영상 ID/URL — 재생목록·AI 라벨만 다시 맞추고 종료")
    ap.add_argument("--read-only", action="store_true", help="(#405) --fix-extras 와 함께: 클릭·저장 없이 값만 확인")
    ap.add_argument("--update-meta", help="영상 ID/URL 1개의 제목·설명만 수정(--confirm-title 필수, 공개 상태 불변)")
    ap.add_argument("--set-visibility", help="영상 ID/URL 1개의 공개 상태 전환(--to·--confirm-title 필수, 승인 큐 1탭 버튼 전용)")
    ap.add_argument("--delete-video", help="영상 ID/URL 1개 영구 삭제(비공개 + --confirm-title 정확 일치일 때만, 승인 큐 1탭 버튼 전용)")
    ap.add_argument("--to", choices=VISIBILITIES, help="--set-visibility: 목표 상태(기본값 없음 — 명시 필수)")
    ap.add_argument("--confirm-title", help="--update-meta/--set-visibility: 현재 제목과 정확히 같아야 저장")
    ap.add_argument("--new-title", help="--update-meta: 새 제목")
    ap.add_argument("--new-desc", help="--update-meta: 새 설명")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.login_check:
        return run_login_check(Path(args.profile), args.login_wait)
    if args.update_meta:
        return run_update_meta(args)
    if args.set_visibility:
        return run_set_visibility(args)
    if args.delete_video:
        return run_delete_video(args)
    if args.make_public:
        return run_take_down(args, "공개")
    if args.take_down:
        return run_take_down(args)
    if args.fix_extras:
        return run_fix_extras(args)
    if args.video_url and not args.video:
        if not (args.pin_only and args.channel):
            build_parser().error("--video-url 만 줄 때는 --pin-only 와 --channel 이 필요합니다")
    elif not args.video or not (args.channel or args.pin_check):
        build_parser().error("--video 와 --channel 이 필요합니다 (또는 --login-check, --pin-check 는 --video 만)")
    if not args.meta and args.video:
        v = Path(args.video)
        args.meta = str(v.with_name(episode_of(v) + "_meta.txt"))
    return run_pin_check(args) if args.pin_check else run(args)


if __name__ == "__main__":
    sys.exit(main())
