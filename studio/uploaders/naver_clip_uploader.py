"""네이버 클립(@livingpick26) + 쇼핑 커넥트 PC 웹 자동 업로더 (Phase 94, 작업 지시서 #102).

https://clipcreators.naver.com/web/upload 에서
 파일 업로드 → 설명(해시태그) → 커버 → 1·2차 카테고리 → `AI 활용 설정` ON →
 정보 태그 `쇼핑커넥트` → `최근 링크 발급한 상품` 에서 상품 `선택` → `등록` → 공개 URL(naver.me) 추출.

로그인 세션은 naver_blog_poster 와 같은 집 PC 크롬 프로필(`C:\\point-bot`, NAVER_PROFILE/--profile)을 쓴다.
로그인이 풀려 있으면 재시도·재가입 없이 `clip_upload_blocked` 리포트만 남기고 종료 코드 2.

안전장치(등록 직전 필수)
  1) 4프레임 검수(Phase 95): 15·40·65·85% 프레임의 해상도·검은 화면·여백·자막 잘림 자동 검증 + contact sheet.
  2) Whisper STT 발음 검수: 영상 음성을 faster-whisper(GPU)로 받아 TTS 대본(가격·수량은 한글 읽기)과 비교
     (유사도 >= 0.80, 숫자·단위 누락률 <= 20%). 불합격이고 스펙에 "order"(주문서 JSON)가 있으면 number_ko 띄어쓰기를
     다시 잡아 1회 자동 재렌더 후 재검수. 둘 다 PASS 여야 등록, 아니면 status `qc_failed`.
  3) 하루 1편 이하: output/naver_clip_uploader/state.json 에 성공 건수를 기록, 오늘 이미 올렸으면 거부(우회 옵션 없음).

스펙(JSON)
  {"video": "...mp4", "description": "설명 #해시태그 ...", "category1": "...", "category2": "...",
   "product_name": "쇼핑커넥트 목록에서 고를 상품명 일부", "cover_index": 1, "ai_use": true,
   "narration": "TTS 대본(원문)", "tts_text": "(선택) 한글 읽기 대본", "eye_checked": false}
  유튜브용 `product_number`([08] 등)는 클립 스펙/주문서에 넣지 않는다(번호 표기 없음).

사용
  python -m studio.uploaders.naver_clip_uploader --dry-run                 # 로그인·업로드 화면 요소만 확인
  python -m studio.uploaders.naver_clip_uploader --qa-only --spec 스펙.json # 검수만
  python -m studio.uploaders.naver_clip_uploader --spec 스펙.json          # 검수 통과 시 실제 등록

종료 코드: 0 성공 · 1 실패/검수 불합격 · 2 로그인 필요(clip_upload_blocked) · 3 오늘 이미 업로드
리포트: rendered/naver_clip_upload_report.json (+ 드라이브 shorts-queue/rendered/)
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import naver_blog_poster as nbp  # noqa: E402  (프로필 탐색·launch·리포트 규칙 재사용)

UPLOAD_URL = "https://clipcreators.naver.com/web/upload"
REPORT_NAME = "naver_clip_upload_report.json"
WORK = ROOT / "output" / "naver_clip_uploader"
STATE = WORK / "state.json"
DAILY_LIMIT = 1
STT_MIN_RATIO = 0.80
EXIT_OK, EXIT_FAIL, EXIT_LOGIN, EXIT_DUP = 0, 1, 2, 3
log = nbp.log


class Blocked(Exception):
    """로그인 풀림 등 사람이 해결해야 하는 상태."""


class ClipError(Exception):
    pass


# --------------------------------------------------------------------- 스펙
def load_spec(path: Path) -> dict:
    s = json.loads(path.read_text(encoding="utf-8-sig"))
    base = path.parent
    v = Path(s.get("video", ""))
    s["video"] = str(v if v.is_absolute() else (base / v))
    s.setdefault("cover_index", 1)
    s.setdefault("ai_use", True)
    s.setdefault("eye_checked", False)
    return s


def validate_spec(s: dict) -> list[str]:
    errs = []
    if not Path(s.get("video", "")).is_file():
        errs.append(f"영상 파일 없음: {s.get('video')}")
    for k in ("description", "category1", "category2", "product_name"):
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
def snap(page, tag: str) -> str | None:
    try:
        WORK.mkdir(parents=True, exist_ok=True)
        p = WORK / f"{datetime.now():%H%M%S}_{tag}.png"
        page.screenshot(path=str(p))
        return str(p)
    except Exception:
        return None


def check_login(page) -> None:
    if nbp.is_login_url(page.url) or page.locator("text=/로그인/").first.is_visible(timeout=1500) \
            and page.locator("input[type=file]").count() == 0 and "upload" not in page.url:
        raise Blocked(f"네이버 로그인 필요: {page.url.split('?')[0]}")


def click_text(page, texts: list[str], timeout: float = 6.0, exact: bool = False, scope=None) -> str:
    """보이는 버튼/라벨 중 텍스트가 맞는 것을 클릭. 성공한 텍스트 반환."""
    sc = scope or page
    end = time.time() + timeout
    while time.time() < end:
        for t in texts:
            for loc in (sc.get_by_role("button", name=t, exact=exact), sc.get_by_text(t, exact=exact)):
                try:
                    n = loc.count()
                    for i in range(min(n, 6)):
                        el = loc.nth(i)
                        if el.is_visible():
                            el.click()
                            return t
                except Exception:
                    continue
        time.sleep(0.4)
    raise ClipError(f"클릭할 요소를 못 찾음: {texts}")


def set_toggle_on(page, label: str) -> bool:
    """`label` 옆 스위치/체크박스를 ON 으로. 이미 ON 이면 그대로."""
    row = page.locator(f"xpath=//*[contains(normalize-space(.), '{label}')][.//input[@type='checkbox'] or .//*[@role='switch'] or self::label]").last
    cand = [row.locator("[role='switch']"), row.locator("input[type='checkbox']")]
    for c in cand:
        try:
            if c.count():
                el = c.first
                on = el.get_attribute("aria-checked") == "true" or (el.get_attribute("type") == "checkbox" and el.is_checked())
                if not on:
                    try:
                        el.click(timeout=2000)
                    except Exception:
                        el.click(force=True)
                    time.sleep(0.5)
                    on = el.get_attribute("aria-checked") == "true" or (el.get_attribute("type") == "checkbox" and el.is_checked())
                return bool(on)
        except Exception:
            continue
    click_text(page, [label])
    return True


def fill_description(page, text: str) -> None:
    for sel in ("textarea", "[contenteditable='true']", "div[role='textbox']"):
        loc = page.locator(sel)
        for i in range(loc.count()):
            el = loc.nth(i)
            if el.is_visible():
                el.click()
                page.keyboard.press("Control+A")
                page.keyboard.insert_text(text)
                return
    raise ClipError("설명 입력칸을 못 찾음")


def select_product(page, name: str) -> None:
    click_text(page, ["쇼핑커넥트"])
    time.sleep(0.8)
    try:
        click_text(page, ["최근 링크 발급한 상품"], timeout=4)
    except ClipError:
        pass
    time.sleep(1.0)
    card = page.locator(f"xpath=//*[contains(normalize-space(.), {json.dumps(name, ensure_ascii=False)}) "
                        "and .//button[contains(normalize-space(.), '선택')]]").last
    if not card.count():
        raise ClipError(f"최근 링크 발급 상품에서 '{name}' 를 못 찾음 (브랜드커넥트에서 링크 먼저 발급)")
    btn = card.locator("button", has_text="선택").first
    btn.click()
    time.sleep(0.8)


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
        except Exception:
            pass
        time.sleep(1.0)
    return None


def upload_flow(page, spec: dict, steps: list) -> str | None:
    def step(name, fn):
        t0 = time.time()
        try:
            fn()
            steps.append({"step": name, "ok": True, "sec": round(time.time() - t0, 1)})
        except Exception as e:
            steps.append({"step": name, "ok": False, "error": str(e)[:300], "shot": snap(page, f"fail_{name}")})
            raise ClipError(f"{name} 실패: {str(e)[:200]}") from e

    step("file", lambda: (page.locator("input[type=file]").first.set_input_files(spec["video"]),
                          page.wait_for_timeout(3000)))
    step("description", lambda: fill_description(page, spec["description"]))
    step("cover", lambda: click_text(page, [f"커버 {spec['cover_index']}", "커버"], timeout=8))
    step("category1", lambda: click_text(page, ["카테고리"], timeout=6) or None)
    step("category1_pick", lambda: click_text(page, [spec["category1"]], timeout=6))
    step("category2_pick", lambda: click_text(page, [spec["category2"]], timeout=6))
    if spec.get("ai_use", True):
        step("ai_use", lambda: set_toggle_on(page, "AI 활용 설정") or (_ for _ in ()).throw(ClipError("AI 활용 설정 ON 실패")))
    step("shopping_connect", lambda: select_product(page, spec["product_name"]))
    step("register", lambda: click_text(page, ["등록"], timeout=10, exact=True))
    url = extract_public_url(page)
    steps.append({"step": "public_url", "ok": bool(url), "url": url, "final_page": page.url.split("?")[0]})
    return url


def dry_probe(page) -> dict:
    labels = ["커버", "카테고리", "AI 활용 설정", "쇼핑커넥트", "등록"]
    return {"file_input": page.locator("input[type=file]").count(),
            "labels": {t: page.get_by_text(t).count() > 0 for t in labels}}


# --------------------------------------------------------------------- 실행
def run(spec: dict | None, mode: str, args) -> dict:
    rep: dict = {"mode": mode, "status": "start", "ok": False, "steps": []}
    if spec is not None:
        rep["video"] = spec["video"]
    prof = nbp.find_profile(args.profile)
    if prof is None:
        rep.update(status="clip_upload_blocked", error="네이버 로그인 프로필을 못 찾음 (--profile/NAVER_PROFILE)")
        return rep
    sp = nbp._sync_playwright()
    with sp() as pw:
        ctx, desc = nbp.launch(pw, prof, args.headless)
        rep["profile"] = desc
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(UPLOAD_URL, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2500)
            check_login(page)
            if mode == "dry-run":
                rep.update(status="dry_run_ok", ok=True, probe=dry_probe(page), page=page.url.split("?")[0])
                return rep
            url = upload_flow(page, spec, rep["steps"])
            if not url:
                raise ClipError("등록은 눌렀지만 공개 URL(naver.me)을 못 찾음 — 수동 확인 필요")
            record_upload(url)
            rep.update(status="uploaded", ok=True, public_url=url)
        except Blocked as e:
            rep.update(status="clip_upload_blocked", error=str(e), shot=snap(page, "blocked"))
        except Exception as e:
            rep.update(status="failed", error=str(e)[:400])
        finally:
            ctx.close()
    return rep


def write_report(rep: dict, no_drive: bool) -> None:
    rep = {"tool": "naver_clip_uploader", **rep}
    nbp.write_report(rep, name=REPORT_NAME, to_drive=not no_drive)


def exit_code(rep: dict) -> int:
    if rep.get("ok"):
        return EXIT_OK
    return {"clip_upload_blocked": EXIT_LOGIN, "limit_reached": EXIT_DUP}.get(rep.get("status"), EXIT_FAIL)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="네이버 클립 + 쇼핑커넥트 PC 웹 자동 업로더")
    ap.add_argument("--spec", help="클립 스펙 JSON")
    ap.add_argument("--dry-run", action="store_true", help="로그인·업로드 화면 요소 확인만")
    ap.add_argument("--qa-only", action="store_true", help="4프레임·Whisper 검수만")
    ap.add_argument("--profile")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--no-drive", action="store_true")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.dry_run:
        rep = run(None, "dry-run", args)
    else:
        if not args.spec:
            build_parser().error("--spec 필요 (또는 --dry-run)")
        spec = load_spec(Path(args.spec))
        errs = validate_spec(spec)
        if errs:
            rep = {"mode": "upload", "ok": False, "status": "invalid_spec", "errors": errs}
        elif not args.qa_only and uploads_today() >= DAILY_LIMIT:
            rep = {"mode": "upload", "ok": False, "status": "limit_reached",
                   "error": f"오늘 이미 {DAILY_LIMIT}편 업로드함 (하루 {DAILY_LIMIT}편 이하)"}
        else:
            qa = run_qa(spec)
            rep = {"mode": "qa" if args.qa_only else "upload", "qa": qa}
            if args.qa_only:
                rep.update(ok=qa["ok"], status="qa_pass" if qa["ok"] else "qc_failed")
            elif not qa["ok"]:
                rep.update(ok=False, status="qc_failed")
            else:
                rep = {**run(spec, "upload", args), "qa": qa}
    write_report(rep, args.no_drive)
    log(f"결과: {rep.get('status')} {rep.get('public_url', '')}")
    return exit_code(rep)


if __name__ == "__main__":
    sys.exit(main())
