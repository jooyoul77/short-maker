"""경제 쇼츠·롱폼(econ_youtube) + 구글 블로거(blogger) 정식 '1탭 승인 발행 큐'.

`hard_rule_guard` 는 건드리지 않는다. 사람이 승인 파일을 만들 때까지 실행기는 아무것도 발행하지 않는다.

흐름(모두 이 파일 하나):
  1) enqueue  : 산출물 등록. QA PASS + jitter_check PASS + audio_defects 0건(영상) / 원고 QA(블로거)를 통과해야만 큐에 들어간다.
  2) approve  : **주열님(owner) 이 터미널에서 직접** 1회. 대화형 TTY 에서 큐 ID 를 다시 입력해야 하고,
                owner·시각·큐 항목 해시를 묶은 SHA256 승인 파일(TTL 24시간)을 쓴다. 자동화(파이프·워커)는 거부된다.
  3) run      : 승인 파일 검증(해시·owner·TTL·산출물 변조·QA 재검증) 통과분만 실행. 기본은 **--dry-run(계획만)**, 실제 발행은 `--execute`.
  4) run --due: econ_youtube 는 일부 공개(unlisted) 업로드 → 1시간 후 공개(public) 전환을 같은 승인으로 처리.

econ_youtube : 일부 공개 → +1h 공개, AI 라벨=yes, 재생목록, 챕터(설명 0:00…), 고정댓글(메타의 [고정댓글]).
littly_edit  : 리틀리(litt.ly/livingpick26) 블록 `[번호]` 의 가격·썸네일 수정(`scripts/littly_sync.py --edit`). 번호·가격·썸네일 파일 묶음,
               썸네일은 `--require-image`(업로드 실패 시 중단). 실행 후 S10+ 실기기 재캡처 검증 대기(`verify_pending`)로 남긴다.
naver_blog_delete : 네이버 글 1건 삭제(post_id + expected_title 필수, 제목 불일치면 poster 가 삭제 안 함). 승인·TTL 24h 동일.
naver_blog   : 네이버 블로그 초안(.md). safe 모드만(쿠팡 직링크 0개·front matter mode: safe·플레이스홀더 없음·본문 1000~1500자).
               승인된 큐만 naver_blog_poster.py 로 실행.
blogger      : infra-tech-kr.blogspot.com 에 발행 후 blog_auto `ledger.jsonl` 에 동기화.

종료 코드: 0 정상(계획 포함) · 1 실패 · 3 거부(승인·QA·TTL 위반)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BASE = Path(os.environ["SM_APPROVED_BASE"]) if os.environ.get("SM_APPROVED_BASE") else ROOT / "state" / "approved_publish"  # 테스트가 임시 폴더로 돌린다(운영 기록 오염 방지)
QUEUE, APPROVALS, RUNS = BASE / "queue", BASE / "approvals", BASE / "runs"
KINDS = ("econ_youtube", "livingpick_youtube", "blogger", "littly_edit", "naver_blog", "naver_blog_delete",
         "naver_blog_update", "blogger_update", "blogger_delete", "naver_clip_update", "naver_clip_delete", "naver_clip_upload", "youtube_takedown", "youtube_visibility", "youtube_delete", "youtube_update")
# 4채널 수정·삭제 1탭 버튼 — tools/channel_ops.dispatch(confirm_title 가드) 직통. kind -> (channel, action, 완료 stage)
CH_KINDS = {"naver_blog_update": ("naver_blog", "update", "updated"), "blogger_update": ("blogger", "update", "updated"),
            "blogger_delete": ("blogger", "delete", "deleted"), "naver_clip_update": ("naver_clip", "update", "updated"),
            "naver_clip_delete": ("naver_clip", "delete", "deleted"),
            "youtube_takedown": ("youtube", "delete", "taken_down"),
            "youtube_visibility": ("youtube", "visibility", "visibility_set"),
            "youtube_delete": ("youtube", "purge", "purged"),
            "youtube_update": ("youtube", "update", "updated")}
YT_KINDS = ("econ_youtube", "livingpick_youtube")
# [TEST] 더미 전용 면제(주열님 컨펌 2026-12-28): 이 파일 + 제목 접두 + private 가 모두 맞을 때만 QA 면제·private 고정
TEST_DUMMY_VIDEO = BASE / "test_assets" / "dummy_e2e_20261228.mp4"
TEST_DUMMY_TITLE = "[TEST] 20261228 FULL E2E"


def is_test_dummy(video, title, visibility) -> bool:
    try:
        same = Path(str(video)).resolve() == TEST_DUMMY_VIDEO.resolve()
    except OSError:
        return False
    return bool(same and str(title or "").startswith(TEST_DUMMY_TITLE) and visibility == "private")


def entry_is_test_dummy(entry: dict) -> bool:
    return bool(entry.get("test_dummy")) and entry.get("kind") == "econ_youtube" and is_test_dummy(
        entry.get("video"), entry.get("title"), entry.get("visibility_first"))
AUTO_TEST_PREFIX = "[TEST]"
AUTO_TEST_DELETE_KINDS = ("naver_blog_delete", "blogger_delete", "naver_clip_delete",
                          "naver_clip_update", "blogger_update", "naver_blog_update")  # 수정도 [TEST]+draft 명시일 때만 자동


TEST_TARGETS = BASE / "test_targets.json"   # {채널: {post_id: 제목}} — 우리 테스트가 [TEST] 제목으로 직접 게시한 글만 등록


def register_test_target(channel: str, post_id: str, title: str, path: Path | None = None) -> None:
    p = path or TEST_TARGETS
    d = read_json(p, {}) or {}
    d.setdefault(channel, {})[str(post_id)] = str(title)
    write_json(p, d)


def is_registered_test_target(channel: str, post_id, title: str, path: Path | None = None) -> bool:
    d = read_json(path or TEST_TARGETS, {}) or {}
    return bool(post_id) and (d.get(channel) or {}).get(str(post_id)) == str(title) and str(title).startswith(AUTO_TEST_PREFIX)


def _from_test_assets(entry: dict) -> bool:
    """원고·영상 경로(manuscript_html·draft·video)가 모두 state/approved_publish/test_assets 아래일 때만 True — 실제 원고는 [TEST] 제목이어도 1탭."""
    paths = [entry.get(k) for k in ("manuscript_html", "draft", "video") if entry.get(k)]
    root = (BASE / "test_assets").resolve()
    try:
        return bool(paths) and all(root in Path(str(x)).resolve().parents for x in paths)
    except OSError:
        return False


def _auto_channel(kind: str) -> str | None:
    return "naver_blog" if kind == "naver_blog_delete" else (CH_KINDS.get(kind) or (None,))[0]


def is_safe_auto_test(entry: dict) -> bool:
    """[TEST] 제목 + (draft | private) 인 항목만 무클릭 자동 실행 허용(주열님 2026-12-29). 그 외는 전부 False(1탭 유지).
    블로그·블로거·클립 업로드: mode=="draft" / 유튜브: 더미 private(entry_is_test_dummy) /
    수정·삭제: 대상이 [TEST] 제목이며 (target_mode=="draft" | target_visibility=="private" | 테스트 대상 목록에 post_id+제목 정확 일치).
    공개 게시 자체는 목록과 무관하게 항상 1탭."""
    try:
        kind = entry.get("kind")
        if kind in AUTO_TEST_DELETE_KINDS or kind in ("youtube_delete", "youtube_update"):
            t = str(entry.get("expected_title") or "")
            if not t.startswith(AUTO_TEST_PREFIX):
                return False
            return bool(entry.get("target_mode") == "draft" or entry.get("target_visibility") == "private"
                        or is_registered_test_target(_auto_channel(kind), entry.get("post_id"), t))
        titles = [entry.get("title"), (entry.get("spec") or {}).get("title")]
        if not str(titles[0] or "").startswith(AUTO_TEST_PREFIX) or any(
                t is not None and not str(t).startswith(AUTO_TEST_PREFIX) for t in titles):
            return False
        if kind in ("blogger", "naver_blog", "naver_clip_upload"):
            # 초안은 그대로 자동. 공개 게시도 [TEST] 제목 + 원고가 test_assets 폴더 안일 때만 자동(주열님 2026-12-29 "승인 버튼도 알아서")
            return entry.get("mode") == "draft" or _from_test_assets(entry)
        if kind == "econ_youtube":
            return entry.get("visibility_first") == "private" and entry_is_test_dummy(entry)
    except (AttributeError, TypeError):
        pass
    return False


ALLOWED_OWNERS = ("ohjooyoul", "주열")
TTL_HOURS = 24
PUBLIC_DELAY_H = 1
ECON_CHANNEL = "숫자로 읽는 세상"
ECON_PLAYLIST_DEFAULT = "경제 쇼츠"
LIVINGPICK_CHANNEL = "오늘의 리빙픽"          # @livingpick26 — livingpick_youtube 는 이 채널로 고정
LIVINGPICK_PLAYLIST = "오늘의 리빙픽 제품 쇼츠"
BLOGGER_HOST = "infra-tech-kr.blogspot.com"
FMT = "%Y-%m-%dT%H:%M:%S"
EXIT_OK, EXIT_FAIL, EXIT_DENIED = 0, 1, 3


def now() -> datetime:
    return datetime.now()


def sha256_file(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def entry_digest(entry: dict) -> str:
    return hashlib.sha256(canon(entry).encode("utf-8")).hexdigest()


def approval_hash(owner: str, approved_at: str, digest: str) -> str:
    return hashlib.sha256(f"{owner}|{approved_at}|{digest}".encode("utf-8")).hexdigest()


def read_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(p, obj) -> Path:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return p


# ------------------------------------------------------------------ QA
def chapters_of(description: str) -> list[str]:
    return re.findall(r"(?m)^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s+\S", description or "")


def qa_video(video: Path, *, jitter=None, audio=None) -> dict:
    """영상 QA: jitter_check PASS + audio_defects 0건. 의존 함수는 주입 가능(테스트)."""
    if jitter is None:
        from ai_gateway import jitter_check
        jitter = jitter_check.analyze
    if audio is None:
        from ai_gateway import audio_defects
        audio = audio_defects.audit_video
    out = {"video": str(video), "jitter_pass": False, "audio_defects": None, "qa_pass": False, "problems": []}
    try:
        j = jitter(video)
        out["jitter_pass"] = bool(j.get("ok"))
        out["jitter"] = {k: j.get(k) for k in ("jitter_frames", "analyzed_frames", "ratio", "worst_acc")}
    except Exception as e:  # 측정 불가 = 통과 아님(승인 큐는 보수적으로)
        out["problems"].append(f"jitter_check 실행 실패: {type(e).__name__}")
    try:
        a = audio(video)
        out["audio_defects"] = len(a.get("issues") or [])
        out["audio_issues"] = list(a.get("issues") or [])[:8]
    except Exception as e:
        out["problems"].append(f"audio_defects 실행 실패: {type(e).__name__}")
    if not out["jitter_pass"] and not any("jitter_check" in x for x in out["problems"]):
        out["problems"].append("jitter_check FAIL")
    if out["audio_defects"]:
        out["problems"].append(f"audio_defects {out['audio_defects']}건")
    out["qa_pass"] = out["jitter_pass"] and out["audio_defects"] == 0 and not out["problems"]
    out["checked_at"] = now().strftime(FMT)
    return out


LONGFORM_SEC = 180          # 이 초과면 챕터 필수(쇼츠는 챕터 대상 아님)


def report_problems(video: Path) -> list[str]:
    """#8053311195: 영상 옆 `<영상이름>_report.json`(STT·숫자 비교 근거) 존재·유효성 사전 검사. 없으면 승인 뒤 qc_failed 로 뒤늦게 막힌다."""
    rp = video.with_name(f"{video.stem}_report.json")
    if not rp.is_file():
        return [f"missing_report_json: {rp.name} 없음(렌더 리포트·STT 비교 근거 필수)"]
    try:
        data = json.loads(rp.read_text(encoding="utf-8-sig"))
    except Exception as e:
        return [f"missing_report_json: {rp.name} 읽기 실패({type(e).__name__})"]
    if not isinstance(data, dict) or not data:
        return [f"missing_report_json: {rp.name} 내용 비어 있음/형식 오류"]
    return []


def video_seconds(video: Path) -> float | None:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                           creationflags=0x08000000 if sys.platform == "win32" else 0, capture_output=True, text=True, timeout=30)
        return float(r.stdout.strip())
    except Exception:
        return None


def meta_problems(meta_path: Path, video: Path | None = None) -> list[str]:
    import youtube_uploader as yu
    meta = yu.parse_meta(meta_path.read_text(encoding="utf-8-sig"))
    errs = list(yu.validate_meta(meta))
    sec = video_seconds(video) if video else None
    ch = chapters_of(meta.get("description", ""))
    if (sec is None or sec > LONGFORM_SEC) and (len(ch) < 3 or not ch[0].startswith("0:00")):
        errs.append("챕터 없음: 롱폼은 설명에 '0:00 …' 로 시작하는 타임스탬프 3개 이상 필요")
    if not (meta.get("pinned_comment") or "").strip():
        errs.append("고정댓글 없음")
    return errs


def livingpick_title_problems(meta_path: Path) -> list[str]:
    """#8020445251: 리빙픽 제목에 가격·모델명(영문+숫자 조합) 금지. 브랜드는 목록 없이 판별 불가 → 사람이 검수."""
    import youtube_uploader as yu
    title = yu.parse_meta(meta_path.read_text(encoding="utf-8-sig")).get("title", "")
    errs = []
    if re.search(r"\d[\d,.]*\s*(만\s*)?원", title):
        errs.append("제목에 가격 포함(#8020445251)")
    if re.search(r"(?=[A-Za-z0-9-]*\d)(?=[A-Za-z0-9-]*[A-Za-z])[A-Za-z0-9-]{4,}", title):
        errs.append("제목에 모델명 포함(#8020445251)")
    return errs


def qa_blogger(manuscript_md: Path, manuscript_html: Path) -> dict:
    out = {"qa_pass": False, "problems": []}
    if not manuscript_md.is_file() or not manuscript_html.is_file():
        out["problems"].append("manuscript.md/.html 없음")
        return out
    fm = front_matter(manuscript_md)
    html = manuscript_html.read_text(encoding="utf-8-sig")
    if not fm.get("title"):
        out["problems"].append("제목(front matter title) 없음")
    if len(re.sub(r"<[^>]+>", "", html)) < 800:
        out["problems"].append("본문 800자 미만")
    if re.search(r"\bTODO\b|\{\{|\bXXX\b|lorem ipsum", html, re.I):
        out["problems"].append("플레이스홀더 잔존")
    if "<h2" not in html:
        out["problems"].append("h2 소제목 없음")
    out["title"] = fm.get("title", "")
    out["qa_pass"] = not out["problems"]
    out["checked_at"] = now().strftime(FMT)
    return out


NAVER_MIN, NAVER_MAX = 1000, 1500
PLACEHOLDER_RE = re.compile(r"\[[^\]\n]*확인 대기[^\]\n]*\]|\bTODO\b|\{\{|\bXXX\b|lorem ipsum", re.I)


def naver_body(text: str) -> str:
    """front matter·HTML 주석·제목줄·해시태그줄·표 구분선을 뺀 본문."""
    if text.startswith("---"):
        end = text.find("\n---", 4)
        text = text[end + 4:] if end > 0 else text
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    keep = [ln for ln in text.splitlines()
            if not re.match(r"^\s*#\s", ln) and not re.match(r"^\s*(#\S+\s*)+$", ln)
            and not re.match(r"^\s*\|?[-:| ]+\|?\s*$", ln)]
    return "\n".join(keep)


def qa_naver_blog(draft: Path, title: str | None = None) -> dict:
    out = {"qa_pass": False, "problems": [], "title": ""}
    if not draft.is_file():
        out["problems"].append(f"초안 파일 없음: {draft}")
        return out
    text = draft.read_text(encoding="utf-8-sig")
    fm = front_matter(draft)
    out["title"] = (title or fm.get("title") or "").strip()
    if not out["title"]:
        out["problems"].append("제목 없음")
    if (fm.get("channel") or "").split("#")[0].strip() != "naver_blog":
        out["problems"].append("front matter channel: naver_blog 아님")
    mode = (fm.get("mode") or "").split("#")[0].strip()
    out["mode"] = mode
    if mode not in ("safe", "normal"):
        out["problems"].append("mode 는 safe 또는 normal 이어야 함")
    body = naver_body(text)
    if mode == "normal":
        # normal: 파트너스 단축링크 1개 이상 + 대가성 문구 + 실제 파일이 있는 {{img:N}} 만 허용
        if not re.search(r"https?://link\.coupang\.com/\S+", text):
            out["problems"].append("normal 모드: 파트너스 단축링크(link.coupang.com) 1개 이상 필요")
        if re.search(r"(?<!link\.)coupang\.com|coupa\.ng", text, re.I):
            out["problems"].append("쿠팡 직링크 포함(link.coupang.com 단축링크만 허용)")
        if not ("파트너스" in body and "수수료" in body):
            out["problems"].append("normal 모드: 대가성 문구(쿠팡 파트너스·수수료) 필요")
        imgs = _fm_images(text)
        for m in re.finditer(r"\{\{img:(\d+)\}\}", body):
            i = int(m.group(1))
            if i >= len(imgs):
                out["problems"].append(f"{{{{img:{i}}}}} 에 해당하는 images 항목 없음")
            elif not (draft.parent / imgs[i]).is_file():
                out["problems"].append(f"{{{{img:{i}}}}} 이미지 파일 없음: {imgs[i]}")
        body = re.sub(r"\{\{img:\d+\}\}|\{\{link:[^}\s]+\}\}", "", body)
    else:
        if re.search(r"coupang\.com|link\.coupang|coupa\.ng", text, re.I):
            out["problems"].append("쿠팡 직링크 포함(safe 모드는 0개)")
        if (fm.get("coupang_direct_links") or "0").split("#")[0].strip() != "0":
            out["problems"].append("coupang_direct_links 가 0 이 아님")
    if PLACEHOLDER_RE.search(body) or re.search(r"\[\d+\]|REPLACE_ME", body):
        out["problems"].append("[확인 대기]/플레이스홀더 잔존")
    n = len(re.sub(r"\s", "", body))
    if True:  # 링크 URL 은 글자수에서 제외(safe·normal 공통)
        n = len(re.sub(r"\s", "", re.sub(r"https?://\S+", "", body)))
    out["chars"] = n
    if not NAVER_MIN <= n <= NAVER_MAX:
        out["problems"].append(f"본문 {n}자(공백 제외) — {NAVER_MIN}~{NAVER_MAX}자 필요")
    out["qa_pass"] = not out["problems"]
    out["checked_at"] = now().strftime(FMT)
    return out


def _fm_images(text: str) -> list[str]:
    """front matter images: 목록(여러 줄 `- 경로` 또는 인라인 [a, b])."""
    if not text.startswith("---"):
        return []
    end = text.find("\n---", 4)
    lines = text[4:end].split("\n") if end > 0 else []
    out, on = [], False
    for ln in lines:
        m = re.match(r"^images\s*:\s*(.*)$", ln)
        if m:
            on, rest = True, m.group(1).split("#")[0].strip()
            if rest.startswith("["):
                return [x.strip().strip("\"'") for x in rest.strip("[]").split(",") if x.strip()]
            continue
        if on:
            m = re.match(r"^\s*-\s*(\S+)", ln)
            if m:
                out.append(m.group(1))
            elif ln.strip() and not ln.lstrip().startswith("#"):
                break
    return out


def front_matter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8-sig")
    out = {}
    if text.startswith("---"):
        end = text.find("\n---", 4)
        for ln in (text[4:end].split("\n") if end > 0 else []):
            m = re.match(r"^([A-Za-z_가-힣]+)\s*:\s*(.*)$", ln)
            if m:
                out[m.group(1)] = m.group(2).strip().strip('"')
    if "title" not in out:
        # front matter 안의 `# 주석` 줄을 제목으로 잡지 않도록 본문(--- 뒤)에서만 찾는다
        body_start = text.find("\n---", 4) + 4 if text.startswith("---") and text.find("\n---", 4) > 0 else 0
        m = re.search(r"(?m)^#\s+(.+)$", text[body_start:])
        if m:
            out["title"] = m.group(1).strip()
    return out


# ------------------------------------------------------------------ 큐
def make_id(kind: str, key: str) -> str:
    return f"{kind}_{re.sub(r'[^0-9A-Za-z가-힣]+', '_', key).strip('_')[:40]}"


def _put_target(entry: dict, target_mode, target_visibility) -> None:
    """삭제 대상의 draft/private 표지(current.json 기록값)만 그대로 옮긴다. 값이 없으면 안 넣는다 → is_safe_auto_test False(1탭)."""
    if target_mode in ("draft", "live"):
        entry["target_mode"] = target_mode
    if target_visibility in ("private", "unlisted", "public"):
        entry["target_visibility"] = target_visibility


def enqueue(kind: str, *, video=None, meta=None, manuscript_dir=None, playlist=None, slot=None, day=None,
            number=None, price=None, image_file=None, source=None, draft=None, title=None, post_id=None, expected_title=None, spec=None,
            jitter=None, audio=None, visibility=None, queue_dir: Path | None = None,
            mode=None, id_suffix=None, target_mode=None, target_visibility=None) -> tuple[dict | None, list[str]]:
    qd = queue_dir or QUEUE
    if kind not in KINDS:
        return None, [f"지원하지 않는 종류: {kind}"]
    problems: list[str] = []
    if kind == "littly_edit":
        entry, problems = littly_entry(number, price, image_file, source)
        if problems:
            return None, problems
    elif kind == "naver_blog_delete":
        pid, et = str(post_id or "").strip(), str(expected_title or "").strip()
        if not re.fullmatch(r"\d{6,}", pid):
            problems.append("post_id(숫자 logNo) 필요")
        if not et:
            problems.append("expected_title 필요(제목 일치 시에만 삭제)")
        if problems:
            return None, problems
        entry = {"schema": "approved_publish_v1", "id": make_id(kind, pid), "kind": kind, "post_id": pid,
                 "expected_title": et, "title": et,
                 "qa": {"qa_pass": True, "problems": [], "checked_at": now().strftime(FMT)}}
        _put_target(entry, target_mode, target_visibility)
    elif kind in CH_KINDS:
        pid, et = str(post_id or "").strip(), str(expected_title or "").strip()
        if not pid:
            problems.append("post_id 필요")
        if not et:
            problems.append("expected_title 필요(confirm_title 가드)")
        if CH_KINDS[kind][1] == "update" and not isinstance(spec, (dict, str)):
            problems.append("update 는 spec(dict 또는 파일 경로) 필요")
        if CH_KINDS[kind][1] == "visibility" and not (isinstance(spec, dict) and spec.get("visibility") in ("private", "unlisted", "public")):
            problems.append("visibility 는 spec={'visibility': private|unlisted|public} 필요")
        if problems:
            return None, problems
        entry = {"schema": "approved_publish_v1", "id": make_id(kind, pid), "kind": kind, "post_id": pid,
                 "expected_title": et, "title": et, "spec": spec,
                 "qa": {"qa_pass": True, "problems": [], "checked_at": now().strftime(FMT)}}
        if id_suffix:
            entry["id"] += f"_{re.sub(r'[^0-9A-Za-z]+', '', str(id_suffix))}"
        _put_target(entry, target_mode, target_visibility)
        if mode == "live":  # 명시했을 때만 실공개 수정. 미지정이면 exec_channel 이 draft 기본값 유지
            entry["mode"] = "live"
    elif kind == "naver_clip_upload":  # 클립 올려: draft(임시저장)까지만 — 등록 클릭·공개 플래그 없음(channel_ops 고정)
        v, t = Path(video or ""), str(title or "").strip()
        if not v.is_file():
            problems.append(f"영상 없음: {v}")
        if not t:
            problems.append("title 필요")
        live = mode == "live"
        real_live = isinstance(spec, dict) and spec.get("real_live") is True   # 주열님 지시 2027-01-01: 실제 클립 공개(1탭 승인 필수)
        if live and real_live:
            if not str(spec.get("description") or "").strip():
                problems.append("실제 공개 게시는 description 필요")
        elif live:   # 공개 게시: 목록 제목 = 설명 첫 줄 → 둘 다 [TEST] 일 때만 큐에 넣는다
            first = str((spec or {}).get("description") or "").strip().split("\n")[0].strip() if isinstance(spec, dict) else ""
            if not t.startswith(AUTO_TEST_PREFIX) or not first.startswith(AUTO_TEST_PREFIX):
                problems.append("클립 공개(live) 게시는 [TEST] 제목·설명 첫 줄 더미만 허용(실제 공개는 spec.real_live=True)")
            else:
                t = first   # 공개 클립은 설명 첫 줄로 식별 → 큐 제목·테스트 대상 목록 제목을 그것으로 통일
        if problems:
            return None, problems
        entry = {"schema": "approved_publish_v1", "id": make_id(kind, v.stem), "kind": kind, "mode": "live" if live else "draft",
                 "video": str(v.resolve()), "video_sha256": sha256_file(v), "title": t,
                 "spec": {**(spec if isinstance(spec, dict) else {}), "title": t, "video": str(v.resolve())},
                 "qa": {"qa_pass": True, "problems": [], "checked_at": now().strftime(FMT)}}
    elif kind == "naver_blog":
        d = Path(draft or "")
        qa = qa_naver_blog(d, title)
        if qa["problems"]:
            return None, qa["problems"]
        entry = {"schema": "approved_publish_v1", "id": make_id(kind, d.stem), "kind": kind, "mode": "draft" if mode == "draft" else qa.get("mode", "safe"),
                 "draft": str(d.resolve()), "draft_sha256": sha256_file(d), "title": qa["title"], "qa": qa}
    elif kind in YT_KINDS:
        v, m = Path(video or ""), Path(meta or "")
        if not v.is_file():
            return None, [f"영상 없음: {v}"]
        if not m.is_file():
            return None, [f"메타(제목·설명·고정댓글) 없음: {m}"]
        title = ""
        try:
            import youtube_uploader as yu
            title = yu.parse_meta(m.read_text(encoding="utf-8-sig")).get("title", "")
        except Exception:
            pass
        dummy = kind == "econ_youtube" and is_test_dummy(v, title, visibility)
        if dummy:   # 더미 면제: QA·리포트·챕터 검사 생략(그 외 영상은 아래 그대로)
            qa = {"qa_pass": True, "test_dummy": True, "problems": [], "checked_at": now().strftime(FMT)}
        else:
            qa = qa_video(v, jitter=jitter, audio=audio)
            problems += qa["problems"]
            problems += report_problems(v)
            try:
                problems += meta_problems(m, v)
            except Exception as e:
                problems.append(f"메타 검증 실패: {type(e).__name__}")
        if kind == "livingpick_youtube":
            channel, playlist = LIVINGPICK_CHANNEL, LIVINGPICK_PLAYLIST      # 채널·재생목록 고정(인자 무시)
            try:
                problems += livingpick_title_problems(m)
            except Exception:
                pass
        else:
            channel, playlist = ECON_CHANNEL, playlist or ECON_PLAYLIST_DEFAULT
        entry = {"schema": "approved_publish_v1", "id": make_id(kind, v.stem), "kind": kind,
                 "channel": channel, "playlist": playlist, "ai_label": "yes",
                 "visibility_first": "private" if dummy else "unlisted", "public_after_h": PUBLIC_DELAY_H,
                 "video": str(v.resolve()), "video_sha256": sha256_file(v),
                 "meta": str(m.resolve()), "meta_sha256": sha256_file(m), "qa": qa}
        if dummy:
            entry["test_dummy"] = True
            entry["title"] = title
    else:
        d = Path(manuscript_dir or "")
        md, html = d / "manuscript.md", d / "manuscript.html"
        qa = qa_blogger(md, html)
        problems += qa["problems"]
        if problems:
            return None, problems
        slot = slot or d.name.split("_", 1)[-1]
        day = day or (f"{d.name[:4]}-{d.name[4:6]}-{d.name[6:8]}" if re.match(r"\d{8}_", d.name) else now().strftime("%Y-%m-%d"))
        entry = {"schema": "approved_publish_v1", "id": make_id(kind, d.name), "kind": kind, "host": BLOGGER_HOST,
                 "manuscript_html": str(html.resolve()), "html_sha256": sha256_file(html),
                 "manuscript_md": str(md.resolve()), "md_sha256": sha256_file(md),
                 "title": qa["title"], "slot": slot, "day": day, "qa": qa}
        if mode == "draft":   # 명시했을 때만 임시저장 고정(공개 안 함). 미지정이면 기존 경로 유지
            entry["mode"] = "draft"
    if problems:
        return None, problems
    if id_suffix and kind not in CH_KINDS:   # CH_KINDS 는 위에서 이미 붙임. 재시도용 새 ID(_r4 등)
        entry["id"] += f"_{re.sub(r'[^0-9A-Za-z]+', '', str(id_suffix))}"
    entry["enqueued_at"] = now().strftime(FMT)
    write_json(qd / f"{entry['id']}.json", entry)
    return entry, []


def littly_entry(number, price, image_file, source=None) -> tuple[dict | None, list[str]]:
    """littly_edit 큐 항목. 번호(1~999)·가격(양의 정수)·썸네일 파일(실재) 필수. 이미지는 항상 require_image."""
    problems: list[str] = []
    try:
        n = int(number)
        if not 1 <= n <= 999:
            problems.append("번호는 1~999")
    except (TypeError, ValueError):
        n = 0
        problems.append("번호 필요(--number)")
    try:
        pr = int(price)
        if pr <= 0:
            problems.append("가격은 양수")
    except (TypeError, ValueError):
        pr = 0
        problems.append("가격 필요(--price, 실측가)")
    img = Path(image_file or "")
    if not img.is_file():
        problems.append(f"썸네일 파일 없음: {img}")
    if problems:
        return None, problems
    entry = {"schema": "approved_publish_v1", "id": make_id("littly_edit", f"{n:02d}"), "kind": "littly_edit",
             "number": n, "price": pr, "image_file": str(img.resolve()), "image_sha256": sha256_file(img),
             "require_image": True, "price_source": str(source or ""), "verify": "S10+ 실기기 재캡처",
             "qa": {"qa_pass": True, "problems": [], "checked_at": now().strftime(FMT)}}
    return entry, []


def approval_path(entry_id: str, approvals_dir: Path | None = None) -> Path:
    return (approvals_dir or APPROVALS) / f"{entry_id}.approval.json"


def write_approval(entry: dict, owner: str, *, approvals_dir: Path | None = None, at: datetime | None = None) -> dict:
    if owner not in ALLOWED_OWNERS:
        raise PermissionError(f"owner 가 허용 목록에 없음: {owner}")
    at_s = (at or now()).strftime(FMT)
    digest = entry_digest(entry)
    rec = {"schema": "approval_v1", "id": entry["id"], "owner": owner, "approved_at": at_s,
           "ttl_hours": TTL_HOURS, "entry_digest": digest, "approval_sha256": approval_hash(owner, at_s, digest)}
    write_json(approval_path(entry["id"], approvals_dir), rec)
    return rec


def verify(entry: dict, *, approvals_dir: Path | None = None, at: datetime | None = None,
           jitter=None, audio=None, recheck_qa: bool = True) -> list[str]:
    """거부 사유 목록. 비어 있어야 실행 가능."""
    why: list[str] = []
    ap = read_json(approval_path(entry["id"], approvals_dir))
    if not ap:
        return ["승인 파일 없음(owner 승인 필요)"]
    if ap.get("owner") not in ALLOWED_OWNERS:
        why.append("owner 가 허용 목록에 없음")
    digest = entry_digest(entry)
    if ap.get("entry_digest") != digest:
        why.append("큐 항목이 승인 후 변경됨(다이제스트 불일치)")
    if ap.get("approval_sha256") != approval_hash(str(ap.get("owner")), str(ap.get("approved_at")), str(ap.get("entry_digest"))):
        why.append("승인 SHA256 불일치(위조·손상)")
    try:
        age = (at or now()) - datetime.strptime(ap["approved_at"], FMT)
        if age < timedelta(0) or age > timedelta(hours=int(ap.get("ttl_hours") or TTL_HOURS)):
            why.append(f"승인 TTL {TTL_HOURS}시간 초과(또는 미래 시각) — 재승인 필요")
    except (KeyError, ValueError):
        why.append("승인 시각 읽기 실패")
    files = ([("video", "video_sha256"), ("meta", "meta_sha256")] if entry["kind"] in YT_KINDS
             else [("image_file", "image_sha256")] if entry["kind"] == "littly_edit"
             else [("draft", "draft_sha256")] if entry["kind"] == "naver_blog"
             else [("video", "video_sha256")] if entry["kind"] == "naver_clip_upload"
             else [] if entry["kind"] == "naver_blog_delete" or entry["kind"] in CH_KINDS
             else [("manuscript_html", "html_sha256"), ("manuscript_md", "md_sha256")])
    for f, hk in files:
        p = Path(entry[f])
        if not p.is_file():
            why.append(f"산출물 없음: {p.name}")
        elif sha256_file(p) != entry[hk]:
            why.append(f"산출물이 큐 등록 후 변경됨: {p.name}")
    if entry["kind"] == "livingpick_youtube" and (entry.get("channel") != LIVINGPICK_CHANNEL
                                                  or entry.get("playlist") != LIVINGPICK_PLAYLIST):
        why.append("livingpick_youtube 는 '오늘의 리빙픽' 채널·전용 재생목록으로만 발행 가능")
    if not (entry.get("qa") or {}).get("qa_pass"):
        why.append("큐 등록 시 QA PASS 가 아님")
    if entry["kind"] == "naver_blog_delete" and not (entry.get("post_id") and entry.get("expected_title")):
        why.append("naver_blog_delete 는 post_id 와 expected_title 이 필요")
    if entry["kind"] in CH_KINDS and not (entry.get("post_id") and entry.get("expected_title")):
        why.append(f"{entry['kind']} 는 post_id 와 expected_title 이 필요")
    if entry["kind"] == "littly_edit" and not (entry.get("require_image") and int(entry.get("price") or 0) > 0):
        why.append("littly_edit 는 가격>0 과 require_image 가 필요")
    if entry.get("test_dummy") and not entry_is_test_dummy(entry):
        why.append("test_dummy 조건(더미 파일·[TEST] 제목·private) 불일치")
    if recheck_qa and not why and entry["kind"] not in ("littly_edit", "naver_blog_delete", "naver_clip_upload", *CH_KINDS) \
            and not entry_is_test_dummy(entry):
        if entry["kind"] in YT_KINDS:
            q = qa_video(Path(entry["video"]), jitter=jitter, audio=audio)
        elif entry["kind"] == "naver_blog":
            q = qa_naver_blog(Path(entry["draft"]), entry.get("title"))
        else:
            q = qa_blogger(Path(entry["manuscript_md"]), Path(entry["manuscript_html"]))
        if not q["qa_pass"]:
            why.append("실행 직전 QA 재검증 실패: " + "; ".join(q["problems"]))
    return why


# ------------------------------------------------------------------ 실행기
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW
LOGS = ROOT / "logs" / "publish"


def run_hidden(cmd, **kw):
    """subprocess.run 대체: 콘솔 창 없이 실행하고, 출력은 logs/publish/<시각>_<스크립트>.log 로 남긴다.
    capture_output/stdout 을 호출자가 지정했으면 그대로 두고 창만 숨긴다."""
    kw.setdefault("creationflags", NO_WINDOW if sys.platform == "win32" else 0)
    LOGS.mkdir(parents=True, exist_ok=True)
    name = Path(str(cmd[1])).stem if len(cmd) > 1 else "run"
    log = LOGS / f"{datetime.now():%Y%m%d_%H%M%S}_{name}.log"
    if kw.get("capture_output") or "stdout" in kw:
        r = subprocess.run(cmd, **kw)
        try:  # 출력을 호출자가 받아도 파일 로그는 남긴다
            with open(log, "ab") as f:
                f.write(("$ " + " ".join(map(str, cmd)) + f"\n[rc={r.returncode}]\n").encode("utf-8"))
                for s in (getattr(r, "stdout", None), getattr(r, "stderr", None)):
                    if isinstance(s, bytes):
                        s = s.decode("utf-8", "replace")
                    if isinstance(s, str) and s:
                        f.write(s.encode("utf-8", "replace") + b"\n")
        except OSError:
            pass
        return r
    with open(log, "ab") as f:
        f.write(("$ " + " ".join(map(str, cmd)) + "\n").encode("utf-8"))
        f.flush()
        return subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, **kw)


def py() -> str:
    v = ROOT / "studio" / ".venv" / "Scripts" / "python.exe"
    return str(v) if v.is_file() else sys.executable


def econ_upload_cmd(entry: dict) -> list[str]:
    return [py(), str(ROOT / "youtube_uploader.py"), "--video", entry["video"], "--meta", entry["meta"],
            "--channel", entry["channel"], "--visibility", "private" if entry_is_test_dummy(entry) else "unlisted",
            "--playlist", entry["playlist"],
            "--ai-label", "yes", "--episode", entry["id"]]


def econ_public_cmd(video_id_or_url: str, channel: str) -> list[str]:
    return [py(), str(ROOT / "youtube_uploader.py"), "--make-public", video_id_or_url, "--channel", channel]


def run_path(entry_id: str, runs_dir: Path | None = None) -> Path:
    return (runs_dir or RUNS) / f"{entry_id}.run.json"


def upload_report_url(entry_id: str) -> str:
    import youtube_uploader as yu
    rep = read_json(yu.report_path(entry_id), {}) or {}
    return str(rep.get("url") or "") if not rep.get("dry_run") else ""


def _youtube_api_upload(entry: dict, *, api=None, service=None) -> str | None:
    """오늘의 리빙픽 전용 공식 YouTube API 경로 → 영상 URL. 토큰 없음·채널 불일치·실패면 None(→ Playwright 폴백).
    shortcut: 재생목록은 best-effort(실패해도 영상 유지), 썸네일·AI 라벨 미지원 — 필요 시 보강."""
    if entry.get("kind") != "livingpick_youtube":   # 숫자로 읽는 세상 등 다른 채널은 기존 경로 유지
        return None
    if api is None and service is None and os.environ.get("PYTEST_CURRENT_TEST"):
        return None   # 테스트가 실계정 API 를 건드리지 않게
    try:
        if api is None:
            from tools import google_official_api as api
        if service is None:
            if not api.oauth_status().get("ok"):
                return None
            service = api.build_service("youtube")
        items = service.channels().list(part="snippet", mine=True).execute().get("items") or []
        if not any("리빙픽" in (i.get("snippet") or {}).get("title", "") for i in items):
            return None   # 토큰 채널이 리빙픽이 아니면 다른 채널에 올리지 않는다
        from youtube_uploader import parse_meta
        meta = parse_meta(Path(entry["meta"]).read_text(encoding="utf-8-sig"))
        privacy = "private" if entry_is_test_dummy(entry) else "unlisted"
        res = api.youtube_upload(Path(entry["video"]), meta["title"], meta["description"], meta.get("tags") or [], privacy)
        if not res.get("ok"):
            return None
        vid = res["id"]
        try:
            pls = service.playlists().list(part="snippet", mine=True, maxResults=50).execute().get("items") or []
            pid = next((p["id"] for p in pls if p["snippet"]["title"] == entry.get("playlist")), None)
            if pid:
                service.playlistItems().insert(part="snippet", body={"snippet": {"playlistId": pid, "resourceId": {
                    "kind": "youtube#video", "videoId": vid}}}).execute()
        except Exception:  # noqa: BLE001
            pass
        return f"https://www.youtube.com/watch?v={vid}"
    except Exception as exc:  # noqa: BLE001
        print(f"youtube API 폴백: {type(exc).__name__}")
        return None


def exec_econ(entry: dict, *, runner=run_hidden, runs_dir=None, url_of=upload_report_url, api_upload=None) -> dict:
    rec = read_json(run_path(entry["id"], runs_dir), {}) or {}
    if rec.get("stage") in ("unlisted_done", "public_done", "private_done"):
        return {**rec, "note": "이미 업로드됨 — 중복 업로드 안 함"}
    api_url = (api_upload or _youtube_api_upload)(entry)
    if api_url:
        r, url = type("R", (), {"returncode": 0})(), api_url
    else:
        r = runner(econ_upload_cmd(entry), cwd=str(ROOT), env=_env())
        url = url_of(entry["id"]) if r.returncode == 0 else ""
    if r.returncode != 0 or not url:
        rec = {"id": entry["id"], "stage": "failed", "rc": r.returncode, "at": now().strftime(FMT)}
        write_json(run_path(entry["id"], runs_dir), rec)
        return rec
    t = now()
    if entry_is_test_dummy(entry):   # private 고정 — 공개 전환 단계 없음
        rec = {"id": entry["id"], "stage": "private_done", "url": url, "uploaded_at": t.strftime(FMT)}
        write_json(run_path(entry["id"], runs_dir), rec)
        return rec
    rec = {"id": entry["id"], "stage": "unlisted_done", "url": url, "uploaded_at": t.strftime(FMT),
           "public_at": (t + timedelta(hours=entry["public_after_h"])).strftime(FMT)}
    write_json(run_path(entry["id"], runs_dir), rec)
    return rec


def exec_econ_public(entry: dict, *, runner=run_hidden, runs_dir=None, at: datetime | None = None) -> dict:
    rec = read_json(run_path(entry["id"], runs_dir), {}) or {}
    if rec.get("stage") != "unlisted_done" or entry_is_test_dummy(entry):
        return rec
    if (at or now()) < datetime.strptime(rec["public_at"], FMT):
        return {**rec, "note": "아직 1시간 전"}
    r = runner(econ_public_cmd(rec["url"], entry["channel"]), cwd=str(ROOT), env=_env())
    rec = {**rec, "stage": "public_done" if r.returncode == 0 else "public_failed", "public_rc": r.returncode,
           "public_done_at": now().strftime(FMT)}
    write_json(run_path(entry["id"], runs_dir), rec)
    return rec


def _env() -> dict:
    import os
    return {**os.environ, "PYTHONUTF8": "1"}


def _blogger_api_publish(title: str, html: str, draft: bool, *, api=None, blog_id: str | None = None) -> dict | None:
    """공식 Blogger API 우선 경로. 사용 불가(needs_oauth·차단·예외)면 None → 호출자가 기존 Playwright 로 폴백.
    성공 시 publisher 와 같은 형태({state,url,error})를 돌려준다. 공개 발행 중복은 blogger_insert 의 feed 검사가 막는다."""
    if api is None and os.environ.get("PYTEST_CURRENT_TEST"):
        return None   # 테스트가 실계정 API 를 건드리지 않게
    try:
        if api is None:
            from tools import google_official_api as api
        if blog_id is None:
            from blog_auto import config
            blog_id = config.BLOGGER_ID
        res = api.blogger_insert(blog_id, title, html, is_draft=draft)
    except Exception as exc:  # noqa: BLE001 — API 실패는 폴백으로 흡수(발행 자체를 막지 않음)
        print(f"blogger API 폴백: {type(exc).__name__}")
        return None
    if res.get("status") == "blocked":   # 중복·빈 본문 등 정책 차단은 폴백 금지(Playwright 로 우회 발행 방지)
        return {"state": "failed", "url": "", "error": str(res.get("reason") or "blocked"), "via": "api"}
    if not res.get("ok"):
        return None
    if not draft:
        try:
            from blog_auto import publish_blogger
            publish_blogger.lock_set(title, res.get("url") or "")
        except Exception:  # noqa: BLE001
            pass
    return {"state": "draft_saved" if draft else "published", "url": res.get("url") or "", "via": "api"}


def exec_blogger(entry: dict, *, publisher=None, runs_dir=None, ledger_path=None) -> dict:
    rec = read_json(run_path(entry["id"], runs_dir), {}) or {}
    draft = entry.get("mode") == "draft"   # draft: do_publish=False 고정(블로거 자동저장 초안만, 게시·ledger 없음)
    if rec.get("stage") in ("published", "draft_saved"):
        return {**rec, "note": "이미 처리됨"}
    html = Path(entry["manuscript_html"]).read_text(encoding="utf-8-sig")
    r = None
    if publisher is None:
        r = _blogger_api_publish(entry["title"], html, draft)   # token.json 정상이면 API 직통, 아니면 None → Playwright 폴백
        from blog_auto import publish_blogger
        publisher = lambda t, h: publish_blogger.publish(t, h, do_publish=not draft)  # noqa: E731
    if r is None:
        r = publisher(entry["title"], html)
    if draft:
        ok = r.get("state") in ("preflight_ok", "draft_saved")
        rec = {"id": entry["id"], "stage": "draft_saved" if ok else "failed", "url": r.get("url", ""),
               "error": (r.get("error") or "")[:160], "at": now().strftime(FMT)}
        write_json(run_path(entry["id"], runs_dir), rec)
        return rec
    ok = r.get("state") == "published"
    rec = {"id": entry["id"], "stage": "published" if ok else "failed", "url": r.get("url", ""),
           "error": (r.get("error") or "")[:160], "at": now().strftime(FMT)}
    write_json(run_path(entry["id"], runs_dir), rec)
    from blog_auto import ledger
    ledger.append({"date": entry["day"], "slot": entry["slot"], "state": "published" if ok else "failed",
                   "title": entry["title"], "url": r.get("url", ""), "at": now().strftime("%H:%M"),
                   "rules_hash": "", "image_count": 0, "keyword": "", "layout": "approved_queue"}, ledger_path)
    return rec


def littly_cmd(entry: dict, *, dry_run: bool = False) -> list[str]:
    cmd = [py(), str(ROOT / "scripts" / "littly_sync.py"), "--edit", str(entry["number"]),
           "--price", str(entry["price"]), "--image-file", entry["image_file"], "--require-image"]
    return cmd + (["--dry-run"] if dry_run else [])


def exec_littly(entry: dict, *, runner=run_hidden, runs_dir=None) -> dict:
    rec = read_json(run_path(entry["id"], runs_dir), {}) or {}
    if rec.get("stage") in ("synced", "verified"):
        return {**rec, "note": "이미 반영됨"}
    r = runner(littly_cmd(entry), cwd=str(ROOT), env=_env())
    ok = r.returncode == 0
    rec = {"id": entry["id"], "stage": "synced" if ok else "failed", "rc": r.returncode,
           "verify_pending": "S10+ 실기기 재캡처" if ok else "", "at": now().strftime(FMT)}
    write_json(run_path(entry["id"], runs_dir), rec)
    return rec


def naver_cmd(entry: dict) -> list[str]:
    flag = "--draft" if entry.get("mode") == "draft" else "--" + "publish"   # draft 는 공개 플래그 없이 임시저장만
    return [py(), str(ROOT / "naver_blog_poster.py"), "--post", entry["draft"], flag]


def _last_json_line(text: str) -> dict:
    for ln in reversed(text.strip().splitlines()):
        ln = ln.strip()
        if ln.startswith("{"):
            try:
                d = json.loads(ln)
                return d if isinstance(d, dict) else {}
            except ValueError:
                continue
    return {}


def _verify_naver_result(result: dict) -> dict:
    from Test.blog_ops.naver_post_verify import verify_post_result
    return verify_post_result(result)


def exec_naver(entry: dict, *, runner=run_hidden, runs_dir=None) -> dict:
    rec = read_json(run_path(entry["id"], runs_dir), {}) or {}
    if rec.get("stage") == "published":
        return {**rec, "note": "이미 발행됨"}
    r = runner(naver_cmd(entry), cwd=str(ROOT), env=_env(), capture_output=True, text=True, encoding="utf-8", errors="replace")
    res = _last_json_line(getattr(r, "stdout", "") or "")
    if entry.get("mode") == "draft":   # 임시저장: URL 없음이 정상 — status=draft_saved 확인만
        ok = r.returncode == 0 and res.get("status") == "draft_saved"
        rec = {"id": entry["id"], "stage": "draft_saved" if ok else "failed", "rc": r.returncode, "at": now().strftime(FMT)}
        if not ok:
            rec["reason"] = f"draft_saved 미확인(status={res.get('status')})"
        write_json(run_path(entry["id"], runs_dir), rec)
        return rec
    v = _verify_naver_result({"url": res.get("url"), "rc": r.returncode})   # url:null 성공 오탐 차단
    ok = v["ok"]
    rec = {"id": entry["id"], "stage": "published" if ok else "failed", "rc": r.returncode, "at": now().strftime(FMT)}
    if ok:
        rec["url"] = v["url"]
    else:
        rec["reason"] = v["reason"]
    write_json(run_path(entry["id"], runs_dir), rec)
    return rec


def head_tail(s: str, head: int = 500, tail: int = 500) -> str:
    """긴 로그는 앞·뒤를 모두 남긴다(앞부분 실제 에러가 꼬리 자르기로 사라지는 문제 방지)."""
    s = s or ""
    if len(s) <= head + tail:
        return s
    return s[:head] + "\n...[중략]...\n" + s[-tail:]


def naver_delete_cmd(entry: dict) -> list[str]:
    return [py(), str(ROOT / "naver_blog_poster.py"), "--delete", entry["post_id"],
            "--expect-title", entry["expected_title"]]


def exec_naver_delete(entry: dict, *, runner=run_hidden, runs_dir=None, sleep=time.sleep,
                      retry_wait: float = 25) -> dict:
    rec = read_json(run_path(entry["id"], runs_dir), {}) or {}
    if rec.get("stage") == "deleted":
        return {**rec, "note": "이미 삭제됨"}
    # 동시에 눌린 삭제 2건이 같은 크롬 프로필을 두고 부딪혀 rc=1 로 죽는 사례(224531936749) → 1회 재시도.
    # 삭제는 제목 일치 가드 + 이미 지워진 글은 성공 처리라 재시도해도 오삭제 위험 없음.
    for attempt in range(2):
        r = runner(naver_delete_cmd(entry), cwd=str(ROOT), env=_env(), capture_output=True, text=True,
                   encoding="utf-8", errors="replace")
        if r.returncode == 0 or attempt:
            break
        sleep(retry_wait)
    ok = r.returncode == 0
    rec = {"id": entry["id"], "stage": "deleted" if ok else "failed", "rc": r.returncode, "at": now().strftime(FMT)}
    if not ok:  # 원인 추적용: 앞·뒤 모두 보존 + 전체 로그 파일 경로
        full = str((getattr(r, "stdout", "") or "") + (getattr(r, "stderr", "") or ""))
        rec["error_tail"] = head_tail(full)
        try:
            lp = run_path(entry["id"], runs_dir).with_suffix(".log")
            lp.write_text(full, encoding="utf-8")
            rec["log_path"] = str(lp)
        except OSError:
            pass
    write_json(run_path(entry["id"], runs_dir), rec)
    return rec


def ensure_error_tail(rec: dict, ch: str, action: str, out: dict | None = None) -> dict:
    """error_tail 빈칸 금지."""
    if not str(rec.get("error_tail") or "").strip():
        rec["error_tail"] = f"원인 불명: {ch}/{action}/state={(out or {}).get('state')}/status={(out or {}).get('status')} found={str((out or {}).get('found_title') or '')[:60]}"
    return rec


def default_screenshot() -> str | None:
    """실패 시점 화면 캡처 → 경로. 화면 없음(헤드리스·세션 0·pytest)·PIL 없음·저장 실패는 모두 None."""
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("APPROVED_PUBLISH_NO_SHOT"):
        return None
    try:
        from PIL import ImageGrab
        img = ImageGrab.grab()
        d = BASE / "failure_shots"
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"fail_{now().strftime('%Y%m%d_%H%M%S_%f')}.png"
        img.save(p)
        return str(p)
    except Exception:  # noqa: BLE001
        return None


def log_failure(rec: dict, screenshot=None) -> None:
    shot = None
    try:
        shot = (screenshot or default_screenshot)()
    except Exception:  # noqa: BLE001
        shot = None
    try:
        BASE.mkdir(parents=True, exist_ok=True)
        line = {"id": rec.get("id"), "cause": str(rec.get("error_tail", "")).splitlines()[0][:300],
                "screenshot": shot, "at": rec.get("at")}
        with open(BASE / "failures.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError:
        pass


def exec_channel(entry: dict, *, dispatch=None, runs_dir=None, screenshot=None) -> dict:
    """수정·삭제 1탭 — channel_ops.dispatch(dry_run=False). confirm_title=expected_title(불일치·공백이면 거부)."""
    ch, action, done = CH_KINDS[entry["kind"]]
    rec = read_json(run_path(entry["id"], runs_dir), {}) or {}
    if rec.get("stage") == done:
        return {**rec, "note": "이미 처리됨"}
    if dispatch is None:
        from tools import channel_ops
        dispatch = channel_ops.dispatch
    spec = entry.get("spec")
    # 네이버 블로그 임시저장(logNo 없음): spec={"draft": True, ...} → channel_ops 가 draft_update/draft_delete 로 보낸다.
    draft = ch == "naver_blog" and isinstance(spec, dict) and bool(spec.get("draft"))
    if draft:
        from tools import naver_blog_ops  # 보호 글·[TEST] 가드는 ops 에서 한 번 더 확인
        try:
            naver_blog_ops._guard_draft_title(entry["expected_title"], post_id=entry.get("post_id"))
        except ValueError as e:
            rec = {"id": entry["id"], "stage": "failed", "rc": 1, "at": now().strftime(FMT), "error_tail": str(e)[-800:]}
            write_json(run_path(entry["id"], runs_dir), rec)
            return rec
        spec = {k: v for k, v in spec.items() if k != "draft"}
    payload = {"post_id": entry["post_id"]} | ({"spec": spec} if action in ("update", "visibility") else {})
    if draft:
        payload["draft"] = True
    from tools import mode_contract
    try:
        pmode = mode_contract.publish_mode(entry)  # draft|live 계약 — 그 외 값은 dispatch 전에 차단
    except ValueError as e:
        rec = ensure_error_tail({"id": entry["id"], "stage": "failed", "rc": 1, "at": now().strftime(FMT),
                                 "error_tail": str(e)}, ch, action)
        write_json(run_path(entry["id"], runs_dir), rec)
        log_failure(rec, screenshot)
        return rec
    out = dispatch(ch, action, payload, entry["expected_title"], dry_run=False, mode=pmode)
    ok = bool(out.get("ok")) and out.get("state") not in ("unsupported", "blocked", "failed")
    rec = {"id": entry["id"], "stage": done if ok else "failed", "rc": 0 if ok else 1, "at": now().strftime(FMT)}
    if out.get("url"):
        rec["url"] = out["url"]
    if not ok:
        rec["error_tail"] = head_tail(str(out.get("error") or out.get("stderr_tail") or out.get("reason") or ""
                                          or " ".join(str(out[k]) for k in ("status", "found_title", "note") if out.get(k))
                                          or out.get("state") or ""))  # status(예: row_not_found)가 state="failed"에 가려지지 않게
    if not ok:
        ensure_error_tail(rec, ch, action, out)
        log_failure(rec, screenshot)
    write_json(run_path(entry["id"], runs_dir), rec)
    return rec


def exec_clip_upload(entry: dict, *, dispatch=None, runs_dir=None, screenshot=None) -> dict:
    """클립 올려 1탭 — channel_ops create(draft 고정: 폼 채우고 임시저장까지, 공개 안 함)."""
    rec = read_json(run_path(entry["id"], runs_dir), {}) or {}
    if rec.get("stage") in ("draft_saved", "published"):
        return {**rec, "note": "이미 처리됨"}
    from tools import mode_contract
    if dispatch is None:
        from tools import channel_ops
        dispatch = channel_ops.dispatch
    try:
        pmode = mode_contract.publish_mode(entry)
        if pmode == "live" and (entry.get("spec") or {}).get("real_live") is not True \
                and not (str(entry.get("title") or "").startswith(AUTO_TEST_PREFIX)
                         and str((entry.get("spec") or {}).get("title") or "").startswith(AUTO_TEST_PREFIX)):
            raise ValueError("naver_clip_upload 공개(live) 는 [TEST] 더미 또는 spec.real_live=True 만 허용")   # 큐 입구·channel_ops 에 이어 실행기에서도 한 번 더
    except ValueError as e:
        rec = ensure_error_tail({"id": entry["id"], "stage": "failed", "rc": 1, "at": now().strftime(FMT),
                                 "error_tail": str(e)}, "naver_clip", "create")
        write_json(run_path(entry["id"], runs_dir), rec)
        log_failure(rec, screenshot)
        return rec
    spec = dict(entry["spec"])
    if not (spec.get("narration") or spec.get("tts_text")):   # STT QC 는 대본 필요 — 렌더 산출물 옆 script.json 에서 보충
        try:
            vp = Path(str(spec.get("video") or entry.get("video") or ""))
            sj = Path(__file__).resolve().parents[1] / "work" / vp.stem / f"{vp.stem}_script.json"
            txt = (read_json(sj, {}) or {}).get("script")
            if txt:
                spec["narration"] = str(txt).replace("\n", " ")
        except Exception:  # shortcut: 보충 실패 시 기존 동작 유지, 근본 수정은 enqueue 단계에서 narration 포함
            pass
    out = dispatch("naver_clip", "create", {"spec": spec}, entry["title"], dry_run=False, mode=pmode)
    ok = bool(out.get("ok")) and out.get("state") not in ("unsupported", "blocked", "failed")
    done_stage = "published" if pmode == "live" else "draft_saved"
    rec = {"id": entry["id"], "stage": done_stage if ok else "failed", "rc": 0 if ok else 1, "at": now().strftime(FMT)}
    if ok:
        url = _clip_public_url_from_report(entry) if pmode == "live" else _clip_draft_url_from_report(entry)
        if url:
            rec["url"] = url   # 수정·삭제 버튼이 대상 id 를 알도록 current.json·테스트 대상 목록에 기록되게 한다
    if not ok:
        rec["error_tail"] = head_tail(str(out.get("error") or out.get("stderr_tail") or out.get("tail") or out.get("state") or ""))
        ensure_error_tail(rec, "naver_clip", "create", out)
        log_failure(rec, screenshot)
    write_json(run_path(entry["id"], runs_dir), rec)
    return rec


def _clip_draft_url_from_report(entry: dict, report: Path | None = None) -> str:
    """클립 업로더 리포트에서 방금 저장한 draft 주소를 읽는다(10분 이내·draft_saved 일 때만)."""
    p = report or Path(__file__).resolve().parents[1] / "rendered" / "naver_clip_upload_report.json"
    try:
        if time.time() - p.stat().st_mtime > 600:
            return ""
        d = read_json(p, {}) or {}
        if d.get("status") != "draft_saved":
            return ""
        for s in reversed(d.get("steps") or []):
            if s.get("name") == "draft" and s.get("url"):
                return str(s["url"])
    except OSError:
        pass
    return ""


def _clip_public_url_from_report(entry: dict, report: Path | None = None) -> str:
    """클립 업로더 리포트에서 방금 공개한 naver.me 주소(public_url)를 읽는다(10분 이내·게시 성공일 때만)."""
    p = report or Path(__file__).resolve().parents[1] / "rendered" / "naver_clip_upload_report.json"
    try:
        if time.time() - p.stat().st_mtime > 600:
            return ""
        d = read_json(p, {}) or {}
        u = str(d.get("public_url") or "")
        return u if d.get("ok") and u.startswith("http") else ""
    except OSError:
        return ""


def plan_lines(entry: dict) -> list[str]:
    if entry["kind"] == "naver_clip_upload" and entry.get("mode") == "live":
        return [f"[계획] 네이버 클립 [TEST] 더미 공개 게시 '{entry['title'][:40]}' — {Path(entry['video']).name}"]
    if entry["kind"] == "naver_clip_upload":
        return [f"[계획] 네이버 클립 임시저장(draft·공개 안 함) '{entry['title'][:40]}' — {Path(entry['video']).name}"]
    if entry["kind"] in CH_KINDS:
        ch, action, _ = CH_KINDS[entry["kind"]]
        extra = f" → {entry['spec']['visibility']}" if action == "visibility" and isinstance(entry.get("spec"), dict) else ""
        return [f"[계획] {ch} {action}{extra} {entry['post_id']} — 제목 '{entry['expected_title'][:50]}' 일치 시에만"]
    if entry["kind"] == "naver_blog_delete":
        return [f"[계획] 네이버 블로그 글 삭제 {entry['post_id']} — 제목 '{entry['expected_title'][:50]}' 일치 시에만"]
    if entry["kind"] in ("naver_blog", "blogger") and entry.get("mode") == "draft":
        ch = "네이버 블로그" if entry["kind"] == "naver_blog" else "구글 블로거"
        return [f"[계획] {ch} 임시저장(draft·공개 안 함) '{entry['title'][:40]}'"]
    if entry["kind"] == "naver_blog":
        return [f"[계획] 네이버 블로그(safe·쿠팡 직링크 0) '{entry['title'][:40]}' — {Path(entry['draft']).name}"]
    if entry["kind"] == "littly_edit":
        return [f"[계획] 리틀리 [{entry['number']:02d}] 가격 {entry['price']:,}원(실측: {entry.get('price_source') or '-'}) · "
                f"썸네일 {Path(entry['image_file']).name} · require-image · 반영 후 S10+ 재캡처 검증"]
    if entry_is_test_dummy(entry):
        return [f"[계획] 유튜브 [TEST] 더미 업로드 '{entry['channel']}' · 비공개(private) 고정 · 공개 전환 없음 — {Path(entry['video']).name}"]
    if entry["kind"] in YT_KINDS:
        return [f"[계획] 유튜브 업로드 '{entry['channel']}' · 일부 공개 → {entry['public_after_h']}시간 뒤 공개 · AI 라벨=yes · "
                f"재생목록 '{entry['playlist']}' · 챕터·고정댓글(메타) — {Path(entry['video']).name}"]
    return [f"[계획] 블로거 {entry['host']} 발행 '{entry['title'][:40]}' → ledger.jsonl({entry['slot']}) 동기화"]


# ------------------------------------------------------------------ CLI
def load_entries(only: str | None = None, queue_dir: Path | None = None) -> list[dict]:
    out = []
    for p in sorted((queue_dir or QUEUE).glob("*.json")):
        e = read_json(p)
        if e and (not only or e["id"] == only):
            out.append(e)
    return out


DIAG_ORDERS = ROOT / "queue" / "orders"
# 사람이 직접 풀어야 하는 실패(로그인 만료·삭제된 글 등)는 자동 진단 대신 최종 1줄 알림만
_HUMAN_RE = re.compile(r"needs_login|login|로그인|2단계|삭제된|not found|404|captcha", re.I)


def auto_diag(e: dict, out: dict, *, orders_dir: Path | None = None, runs_dir: Path | None = None) -> Path | None:
    """rc!=0 실패 직후 클로 진단 작업 파일 1개(항목당 1회, run.json 의 auto_diag_sent 가드). 발행 재실행 지시는 넣지 않는다."""
    if out.get("stage") != "failed" and not out.get("rc"):
        return None
    rp = run_path(e["id"], runs_dir)
    rec = read_json(rp, {}) or {}
    if rec.get("auto_diag_sent"):
        return None
    tail = str(out.get("error_tail") or rec.get("error_tail") or "")
    human = bool(_HUMAN_RE.search(tail))
    rec = {**rec, **{k: v for k, v in out.items() if k in ("stage", "rc", "at", "error_tail")}, "auto_diag_sent": True}
    write_json(rp, rec)
    if human:
        print(f"[사람 필요] {e['id']}: 로그인 만료·삭제된 글 등 — 자동 진단 생략")
        return None
    d = orders_dir or DIAG_ORDERS
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"claude_task_auto_diag_{re.sub(r'[^0-9A-Za-z_-]', '_', str(e['id']))}.txt"
    f.write_text(
        "# route: claude\n# lane: side\n"
        f"# title: 발행 실패 자동 진단 {e['id']}\n\n"
        f"approved_publish 실패 자동 진단(항목당 1회). item_id={e['id']} kind={e.get('kind')} rc={out.get('rc')}\n"
        f"report_path={e.get('report') or (e.get('meta') or '')}\nlog_path={LOGS}\nrun_json={rp}\n"
        f"error_tail(앞500)={tail[:500]}\nerror_tail(뒤500)={tail[-500:]}\n\n"
        "원인만 진단·수리. 금지: 기존 보호 글·영상 수정/삭제, 발행 재실행, hard_rule_guard 우회, 승인 파일 생성.\n"
        "사람 개입 필요(로그인 만료·삭제된 글 등)하면 최종 1줄 알림만.\n", encoding="utf-8")
    return f


DELETE_DONE = {"naver_blog_delete": ("naver_blog", "deleted"), "blogger_delete": ("blogger", "deleted"),
               "naver_clip_delete": ("naver_clip", "deleted"), "youtube_takedown": ("youtube", "taken_down")}


def clear_current_after_delete(e: dict, out: dict, base=None) -> bool:
    """삭제 rc=0 성공(stage 완료 + rc 0)일 때만 해당 채널 current.json 슬롯을 비운다(같은 post_id 일 때만)."""
    ch_done = DELETE_DONE.get(e.get("kind"))
    if not ch_done or out.get("stage") != ch_done[1] or out.get("rc") not in (0, None) or not e.get("post_id"):
        return False
    from tools import channel_current
    return channel_current.clear_after_delete(ch_done[0], e["post_id"], base)


UPLOAD_DONE = {"econ_youtube": "youtube", "livingpick_youtube": "youtube", "blogger": "blogger",
               "naver_blog": "naver_blog", "naver_clip_upload": "naver_clip"}
UPLOAD_OK_STAGES = ("published", "draft_saved", "unlisted_done", "private_done")


def _post_id_of(url: str) -> str:
    for pat in (r"[?&]v=([\w-]+)", r"logNo=(\d+)", r"/(\d{6,})(?:[/?#]|$)", r"/([^/?#]+?)(?:\.html)?/?(?:[?#].*)?$"):
        m = re.search(pat, url or "")
        if m:
            return m.group(1)
    return ""


def _blogger_blog_id() -> str:
    from blog_auto import config
    return str(config.BLOGGER_ID)


def _blogger_post_id_by_title(title, search=None) -> str:
    """제목이 정확히 같은 글이 1개일 때만 그 ID. 0개·중복이면 빈 문자열(잘못된 글을 삭제 대상으로 기록하지 않는다)."""
    if not title:
        return ""
    try:
        if search is None:
            from tools import google_official_api as g
            svc, st = g._svc("blogger", None)
            if st:
                return ""
            search = lambda q: (svc.posts().search(blogId=_blogger_blog_id(), q=q).execute().get("items", [])
                                or svc.posts().list(blogId=_blogger_blog_id(), maxResults=50, fetchBodies=False).execute().get("items", []))  # 검색 색인 지연 시 최근 목록으로 폴백
        hits = [p for p in search(title) if str(p.get("title", "")).strip() == str(title).strip()]
        return str(hits[0]["id"]) if len(hits) == 1 else ""
    except Exception:  # noqa: BLE001
        return ""


def record_after_upload(e: dict, out: dict, base=None) -> bool:
    """올리기 성공(stage 완료 + url)이면 해당 채널 current.json 을 live 로 기록(+target_mode/visibility).
    삭제 자동판정(is_safe_auto_test)이 current.json 의 target_mode 를 읽으므로 이 기록이 없으면 삭제가 막힌다.
    shortcut: url 없는 임시저장(네이버 draft)은 post_id 불명 → 기록 생략, 실제 post_id 확보 시 보강."""
    ch = UPLOAD_DONE.get(e.get("kind"))
    url = out.get("url") or ""
    if not ch or out.get("stage") not in UPLOAD_OK_STAGES or not url:
        return False
    pid = e.get("post_id") or _post_id_of(url)
    if e.get("kind") == "blogger" and (not str(pid or "").isdigit() or len(str(pid)) < 6 or pid == _blogger_blog_id()):
        pid = _blogger_post_id_by_title(e.get("title"))   # 화면 조작 경로는 글 목록 URL(블로그 ID)만 돌려준다 → 제목으로 실제 글 ID 확보
    if not pid:
        return False
    ttl = e.get("title") or (e.get("spec") or {}).get("title")
    if str(ttl or "").startswith(AUTO_TEST_PREFIX):   # 이후 수정·삭제 자동 승인 근거(우리가 직접 게시한 [TEST] 글만)
        register_test_target(ch, pid, ttl)
    from tools import channel_current
    draft = e.get("mode") == "draft" or (e.get("kind") == "naver_clip_upload" and e.get("mode") != "live") \
        or out.get("stage") == "draft_saved"
    private = out.get("stage") == "private_done" or entry_is_test_dummy(e)
    try:
        channel_current.record_live(ch, pid, url, base, target_mode="draft" if draft else e.get("target_mode"),
                                    target_visibility="private" if private else e.get("target_visibility"))
    except LookupError:   # 현재 작업 슬롯 없음(주문서 직접 실행) → 기록 대상 없음
        return False
    return True


def exec_entry(e: dict) -> dict:
    from tools.profile_lock import profile_lock
    t0 = time.time()
    import contextlib
    # 블로거는 공식 API 우선 — 브라우저 잠금을 미리 잡지 않는다(화면 조작 폴백이 필요하면 launch 시점에 잠금을 잡는다)
    lock = contextlib.nullcontext() if e.get("kind") in ("blogger", "blogger_update", "blogger_delete") else \
        profile_lock(label=str(e.get("id", "")))
    with lock:   # 같은 로그인 Chrome 프로필 동시 사용 금지 → 버튼 연타해도 순차 실행
        t1 = time.time()
        out = _exec_entry(e)
    out = {**out, "wait_s": int(t1 - t0), "run_s": int(time.time() - t1)}   # 대기·실행 시간 분리(어디서 오래 걸렸는지 보고용)
    try:
        if out.get("stage") == "failed":
            auto_diag(e, out)
        else:
            clear_current_after_delete(e, out)
            record_after_upload(e, out)
    except Exception as exc:  # noqa: BLE001 — 진단 연결 실패가 발행 결과를 가리지 않게
        print(f"auto_diag 실패: {type(exc).__name__}")
    return out


def _exec_entry(e: dict) -> dict:
    """kind 별 실행기 디스패치(cmd_run·텔레그램 승인 경로 공용)."""
    return (exec_econ(e) if e["kind"] in YT_KINDS else exec_littly(e) if e["kind"] == "littly_edit"
            else exec_naver(e) if e["kind"] == "naver_blog"
            else exec_naver_delete(e) if e["kind"] == "naver_blog_delete"
            else exec_channel(e) if e["kind"] in CH_KINDS
            else exec_clip_upload(e) if e["kind"] == "naver_clip_upload"
            else exec_blogger(e))


def approve_tg(entry: dict, tg_user_id, owner_ids, *, approvals_dir: Path | None = None,
               at: datetime | None = None) -> dict:
    """텔레그램 버튼 승인. TELEGRAM_OWNER_USER_ID 목록(비면 거부)에 든 본인 클릭일 때만 승인 파일을 쓴다.
    승인 파일 구조·TTL·다이제스트·QA 재검증은 터미널 승인과 동일(verify 가 그대로 검사)."""
    ids = {str(x).strip() for x in (owner_ids or ()) if str(x).strip()}
    if not ids or str(tg_user_id).strip() not in ids:
        raise PermissionError("텔레그램 owner 본인이 아님")
    rec = write_approval(entry, ALLOWED_OWNERS[0], approvals_dir=approvals_dir, at=at)
    rec = {**rec, "via": "telegram", "tg_user_id": str(tg_user_id)}  # 해시 대상 밖의 감사 필드
    write_json(approval_path(entry["id"], approvals_dir), rec)
    return rec


def approve_auto_test(entry: dict, *, approvals_dir: Path | None = None, at: datetime | None = None) -> dict:
    """is_safe_auto_test 통과 항목에만 승인 파일을 쓴다(verify 는 TTL·다이제스트·QA 를 그대로 검사)."""
    if not is_safe_auto_test(entry):
        raise PermissionError("자동 승인 불가: [TEST]+draft/private 항목이 아님")
    rec = write_approval(entry, ALLOWED_OWNERS[0], approvals_dir=approvals_dir, at=at)
    rec = {**rec, "via": "auto_test"}
    write_json(approval_path(entry["id"], approvals_dir), rec)
    return rec


def cmd_run(args) -> int:
    entries = load_entries(args.id)
    if not entries:
        print("큐가 비어 있음")
        return EXIT_OK
    rc = EXIT_OK
    for e in entries:
        rec = read_json(run_path(e["id"]), {}) or {}
        if args.due:
            if e["kind"] in YT_KINDS and rec.get("stage") == "unlisted_done":
                if args.execute:
                    out = exec_econ_public(e)
                    print(f"{e['id']}: {out.get('stage')} {out.get('note', '')}")
                else:
                    print(f"[계획] {e['id']}: {rec.get('public_at')} 이후 공개 전환(--execute 시 실행)")
            continue
        if rec.get("stage") in ("unlisted_done", "private_done", "public_done", "published", "synced", "verified", "deleted"):
            print(f"{e['id']}: 이미 처리됨({rec['stage']})")
            continue
        if getattr(args, "auto_safe", False) and is_safe_auto_test(e) and verify(e):
            approve_auto_test(e)
        why = verify(e)
        if why:
            print(f"{e['id']}: 거부 — " + " / ".join(why))
            rc = EXIT_DENIED
            continue
        for ln in plan_lines(e):
            print(ln)
        if not args.execute:
            print(f"{e['id']}: dry-run — 승인·QA·TTL 검증 통과, 발행하지 않음(실제 실행은 --execute)")
            continue
        out = exec_entry(e)
        print(f"{e['id']}: {out.get('stage')} {out.get('url', '')}")
        if out.get("stage") == "failed":
            rc = EXIT_FAIL
    return rc


def cmd_approve(args) -> int:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("거부: 승인은 owner 가 터미널에서 직접 해야 합니다(파이프·워커·자동화 불가).")
        return EXIT_DENIED
    entries = load_entries(args.id)
    if not entries:
        print("승인할 큐 항목 없음")
        return EXIT_DENIED
    for e in entries:
        print("-" * 60)
        for ln in plan_lines(e):
            print(ln)
        print(f"QA: {json.dumps({k: v for k, v in e['qa'].items() if k != 'video'}, ensure_ascii=False)[:300]}")
        typed = input(f"승인하려면 큐 ID 를 그대로 입력({e['id']}), 건너뛰기는 엔터: ").strip()
        if typed != e["id"]:
            print("건너뜀")
            continue
        rec = write_approval(e, args.owner)
        print(f"승인됨 · owner={rec['owner']} · TTL {TTL_HOURS}시간 · sha256={rec['approval_sha256'][:16]}…")
    return EXIT_OK


def _load_spec(v):
    if not v:
        return None
    p = Path(v)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else v


def cmd_enqueue(args) -> int:
    e, problems = enqueue(args.kind, video=args.video, meta=args.meta, manuscript_dir=args.manuscript_dir,
                          playlist=args.playlist, slot=args.slot, day=args.day, number=args.number,
                          price=args.price, image_file=args.image_file, source=args.source,
                          draft=args.draft, title=args.title,
                          post_id=args.post_id, expected_title=args.expected_title,
                          spec=_load_spec(args.spec))
    if problems:
        print("큐 등록 거부:")
        for p in problems:
            print(" -", p)
        return EXIT_DENIED
    print(f"큐 등록: {e['id']} (QA PASS)")
    return EXIT_OK


def cmd_list(_args) -> int:
    for e in load_entries():
        ap = read_json(approval_path(e["id"]))
        rec = read_json(run_path(e["id"]), {}) or {}
        print(f"{e['id']}  qa={'PASS' if e['qa'].get('qa_pass') else 'FAIL'}  "
              f"approved={'Y ' + ap['approved_at'] if ap else 'N'}  stage={rec.get('stage', '-')}")
    return EXIT_OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("enqueue")
    e.add_argument("--kind", choices=KINDS, required=True)
    e.add_argument("--video")
    e.add_argument("--meta")
    e.add_argument("--manuscript-dir")
    e.add_argument("--playlist")
    e.add_argument("--slot")
    e.add_argument("--day")
    e.add_argument("--draft", help="naver_blog: 초안 .md 경로")
    e.add_argument("--title", help="naver_blog: 제목(생략 시 초안 '# 제목')")
    e.add_argument("--post-id", help="naver_blog_delete: 삭제할 글 번호(logNo)")
    e.add_argument("--expected-title", help="naver_blog_delete: 이 제목이 일치할 때만 삭제")
    e.add_argument("--spec", help="*_update: 수정 spec JSON 파일 경로")
    e.add_argument("--number", type=int, help="littly_edit: 상품 번호")
    e.add_argument("--price", type=int, help="littly_edit: 실측 판매가")
    e.add_argument("--image-file", help="littly_edit: 썸네일 파일(require-image)")
    e.add_argument("--source", help="littly_edit: 가격 실측 출처(상품 ID·시각)")
    e.set_defaults(fn=cmd_enqueue)
    a = sub.add_parser("approve")
    a.add_argument("--id")
    a.add_argument("--owner", default=ALLOWED_OWNERS[0])
    a.set_defaults(fn=cmd_approve)
    r = sub.add_parser("run")
    r.add_argument("--id")
    r.add_argument("--dry-run", action="store_true", help="(기본) 계획만")
    r.add_argument("--execute", action="store_true", help="실제 발행")
    r.add_argument("--auto-safe", action="store_true", help="[TEST]+draft/private 항목만 무클릭 자동 승인 후 실행")
    r.add_argument("--due", action="store_true", help="1시간 경과한 econ 영상 공개 전환")
    r.set_defaults(fn=cmd_run)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    args = ap.parse_args(argv)
    if getattr(args, "dry_run", False):
        args.execute = False
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
