"""리빙픽 쇼츠 1편을 '유튜브 공개 + 고정댓글 + 재생목록 + AI 라벨'과 '리틀리 카드', '네이버 클립(+쇼핑커넥트 태그)'까지 한 번에 (#405·#416).

0원·토큰 0: 집 PC 크롬 프로필(`chrome_youtube_profile`·`chrome_littly_profile`)의 로그인 세션만 쓴다.
기본은 **계획(dry-run)** — 네트워크·브라우저를 전혀 건드리지 않고 무엇을 할지·막는 것이 무엇인지만 보여 준다.
실제 발행은 `--approve` 를 준 사람의 명령에서만 일어난다.

  계획만:
    python scripts/publish_bundle.py --video out/xxx_final.mp4 --meta out/xxx_meta.txt \
        --number 28 --card-title "까르데코 현관문 가림막 커튼" --url https://link.coupang.com/a/abcd --price 11520
        → 리틀리 카드 제목은 `[28] 까르데코 현관문 가림막 커튼` (가격은 배지가 보여 준다, 2026-12-18)

  실제 발행(컨펌 후):
    ... --approve --image-file input/xxx/coupang_main.jpg

  이미 올라간 영상의 재생목록·AI 라벨만 다시 맞추고 확인(업로드 없음):
    python scripts/publish_bundle.py --only studio --video-url https://youtube.com/shorts/XXXXXXXXXXX

  네이버 클립까지(기본 꺼짐 — `--clip` 로 켠다. 초안·하루 1편 제한·게이트 때문):
    ... --clip --clip-product "자석 슬라이딩 랩 커터기" --clip-order out/xxx_order.json --approve
    ... --only clip --clip-login-check          (로그인만 확인, 업로드 없음)

단계: encode(<20MiB, CRF 23~25) → youtube(공개·고정댓글·재생목록·AI 라벨 예) → littly([NN] 카드·subId·썸네일)
      → clip(네이버 클립 설명·카테고리·커버·AI 표시 + 쇼핑커넥트 상품 태그, `--clip`)
      → studio_check(세부정보 화면에서 재생목록·AI 라벨 실제 저장 확인, `--no-studio-check` 로 생략)
클립 스펙은 `<영상이름>_clip_spec.json` 으로 영상 옆에 쓴다(`--clip-spec` 로 기존 스펙 재사용).
클립은 유튜브용 `[NN]` 번호·채널명·리틀리 안내 줄을 빼고 설명을 만들며, 등록은 업로더의
`publish_allowed` 게이트(2차 카테고리·쇼핑커넥트 선택 셀렉터)를 통과할 때만 일어난다.
종료 코드: 0 완료/계획 · 1 실패 · 2 로그인 필요 · 3 계획 오류(중복·메타·파일) · 4 일부 실패
          5 네이버 2단계 인증·캡차(needs_verification)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import youtube_uploader as yu  # noqa: E402  (파싱·리포트 경로·영상 ID 규칙 재사용)
import littly_sync as lts      # noqa: E402  (subId 규칙 재사용)

SCHEMA = "publish_bundle_v1"
CHANNEL = "오늘의 리빙픽"
PLAYLIST = yu.LIVINGPICK_PLAYLIST
MAX_UPLOAD_BYTES = 20 * 1024 * 1024          # 브라우저 업로드 한도(20MiB) — 넘으면 CRF 재인코딩
CRF_MIN, CRF_MAX, CRF_DEFAULT = 23, 25, 23
STEPS = ("encode", "youtube", "littly", "clip", "studio_check")
STEP_ORDER = {name: i for i, name in enumerate(STEPS)}
ONLY_ALIASES = {"studio": "studio_check", "check": "studio_check", "all": ",".join(STEPS[1:])}
DEFAULT_ONLY = "youtube,littly,studio_check"
LEDGER_PATH = ROOT / "state" / "publish_bundle_ledger.json"
UPLOAD_SUBDIR = "upload"

# 네이버 클립(#416) — 정식 진입점 studio.uploaders.naver_clip_uploader. 브라우저·셀렉터는 그 모듈에만 있다.
CLIP_MODULE = "studio.uploaders.naver_clip_uploader"
CLIP_REPORT_NAME = "naver_clip_upload_report.json"
CLIP_CATEGORY1, CLIP_CATEGORY2 = "리빙, 홈", "리빙"      # docs/naver-clip.md 실측 41개 중 리빙(1차)/리빙(2차)
CLIP_DESC_MAX, CLIP_TAG_MAX, CLIP_TAG_LEN = 3000, 30, 20
CLIP_TIMEOUT = 1800
CLIP_LOGIN_HINT = ("네이버 로그인이 풀렸습니다 — 집 PC 크롬의 기존 네이버 프로필(C:\\point-bot)에서 네이버에 "
                   "로그인한 뒤 `--only clip --clip-login-check` 로 확인하세요(비밀번호·QR·캡차는 도구가 입력하지 않습니다).")

EXIT_OK, EXIT_FAIL, EXIT_LOGIN, EXIT_BLOCKED, EXIT_PARTIAL = 0, 1, 2, 3, 4
EXIT_VERIFY = 5


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ------------------------------------------------------------------ 파일·값 도우미
def read_json(path, default=None):
    try:
        p = Path(path)
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return default
    return default


def write_json_atomic(path, obj) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    return p


def clamp_crf(crf) -> int:
    return max(CRF_MIN, min(CRF_MAX, int(crf)))


def parse_only(only: str | None) -> list[str]:
    """`--only` 문자열 → 단계 목록(별칭 `all`·`studio` 를 풀어서). STEPS 밖 이름도 그대로 돌려준다."""
    raw = [s.strip() for s in str(only or DEFAULT_ONLY).split(",") if s.strip()]
    out: list[str] = []
    for s in raw:
        out += [x.strip() for x in ONLY_ALIASES.get(s, s).split(",") if x.strip() and x.strip() not in out]
    return out


def needs_encode(nbytes: int) -> bool:
    """20MiB 이상이면 업로드용 재인코딩이 필요하다(같으면 필요)."""
    return int(nbytes) >= MAX_UPLOAD_BYTES


def encode_target(video: Path) -> Path:
    return Path(video).parent / UPLOAD_SUBDIR / f"{Path(video).stem}_upload.mp4"


def ffmpeg_cmd(src: Path, dst: Path, crf: int) -> list[str]:
    """CRF 23~25 · 오디오 96k 고정 (short_20 실측: 28.4MB → 16.65MB, PSNR 46.6dB)."""
    return ["ffmpeg", "-y", "-i", str(src), "-c:v", "libx264", "-crf", str(clamp_crf(crf)),
            "-preset", "slow", "-aq-mode", "3", "-c:a", "aac", "-b:a", "96k",
            "-movflags", "+faststart", str(dst)]


def card_title(number: int, name: str, price=None, emoji: str = "") -> str:
    """리틀리 카드 문구: `[27] 🚪 이름` — **가격은 넣지 않는다**(2026-12-18 확정).

    가격은 블록의 `price` 필드로만 보내 리틀리 실시간 가격 배지가 보여 준다.
    `price` 인자는 기존 호출 호환용으로 계속 받는다(제목에는 쓰지 않음).
    이름 끝에 `(11,520원)` 이 붙어 와도 뗀다.
    """
    name = lts.strip_price_suffix(name)
    if not name:
        raise ValueError("리틀리 카드 이름(--card-title)이 비어 있습니다.")
    head = f"[{int(number):02d}]"
    if emoji.strip():
        head += f" {emoji.strip()}"
    return f"{head} {name}"


def subid_url(url: str, number: int) -> str:
    return lts.plan_subid(url, int(number))


def published_url(report: dict) -> str | None:
    """업로드 리포트가 '실제로 올라간' 영상 주소를 담고 있으면 그 주소."""
    if not isinstance(report, dict) or report.get("dry_run"):
        return None
    url = str(report.get("url") or "").strip()
    return url or None


def episode_of_video(video) -> str:
    return yu.episode_of(Path(video)) if video else ""


# ------------------------------------------------------------------ 네이버 클립 스펙(#416)
# 유튜브 메타에서 클립으로 옮기면 안 되는 표기: 리틀리 [NN] 번호·채널 프로필 안내·채널 시리즈명.
# (클립 업로더 validate_spec 이 `[08]`·`28번]`·`오늘의 리빙픽` 이 있는 설명을 거부한다)
_TAG_RX = re.compile(r"#[^\s#]+")
CLIP_DROP_RX = re.compile(r"(?:\[|\()\s*\d{1,3}\s*번\s*(?:\]|\))|\[\s*\d{1,3}\s*\]"
                          r"|오늘의\s*리빙픽|litt\.ly/|채널\s*프로필")
CLIP_NUMBER_RX = re.compile(r"\d{1,3}\s*번\s*[\]\)]")


def clean_clip_text(text: str) -> str:
    """클립 설명에 옮기면 안 되는 줄(리틀리 안내·[NN] 번호·채널명)을 빼고 빈 줄을 정리한다."""
    lines: list[str] = []
    for raw in (text or "").splitlines():
        s = raw.strip()
        if s and CLIP_DROP_RX.search(s):
            continue
        if not s and (not lines or not lines[-1]):
            continue
        lines.append(raw.rstrip())
    return "\n".join(lines).strip()


def clip_tags(*texts) -> list[str]:
    """여러 텍스트의 #태그를 중복 없이 30개·20자로 맞춘다(클립 UI 제한)."""
    out: list[str] = []
    for t in texts:
        for m in _TAG_RX.findall(str(t or "")):
            tag = m.strip(".,;:!?()[]{}\"'")
            if len(tag) > 1 and tag not in out:
                out.append(tag[:CLIP_TAG_LEN])
    return out[:CLIP_TAG_MAX]


def clip_description(meta: dict) -> tuple[str, list[str]]:
    """유튜브 메타 → 클립 설명(제목 첫 줄 + 정리된 설명 + 해시태그). (설명, 경고) 반환."""
    meta = meta or {}
    warnings: list[str] = []
    head = re.sub(r"\s*#\S+", "", str(meta.get("title") or "")).strip()
    body = clean_clip_text(str(meta.get("description") or ""))
    text = "\n\n".join(x for x in (head, body) if x)
    tags = clip_tags(meta.get("hashtags"), " ".join(meta.get("tags") or []), str(meta.get("title") or ""), head, body)
    if tags:
        have = set(_TAG_RX.findall(text))
        missing = [t for t in tags if t not in have]
        if missing:
            text += "\n\n" + " ".join(missing)
    if "#" not in text:
        warnings.append("해시태그가 없습니다 — 클립 설명에 #태그가 필요합니다")
    if len(text) > CLIP_DESC_MAX:
        warnings.append(f"클립 설명 {len(text)}자 → {CLIP_DESC_MAX}자로 자름")
        text = text[:CLIP_DESC_MAX]
    return text, warnings


def clip_spec_from_meta(meta: dict, video, *, category1: str = CLIP_CATEGORY1,
                        category2: str = CLIP_CATEGORY2, product: str = "", product_link: str = "",
                        narration: str = "", cover_index: int = 1,
                        ai_use: bool = True) -> tuple[dict, list[str]]:
    """클립 업로더 `--spec` 스펙(순수). 설명 정리 경고를 함께 돌려준다."""
    desc, warnings = clip_description(meta)
    spec = {"video": str(video), "description": desc,
            "category1": (category1 or CLIP_CATEGORY1).strip(),
            "category2": (category2 or CLIP_CATEGORY2).strip(),
            "product_name": (product or "").strip(), "product_link": (product_link or "").strip(),
            "cover_index": max(int(cover_index or 1), 1), "ai_use": bool(ai_use),
            "narration": (narration or "").strip(), "eye_checked": False}
    return spec, warnings


def clip_spec_problems(spec: dict) -> list[str]:
    """계획 단계에서 막을 만한 스펙 문제(업로더 validate_spec 과 같은 규칙)."""
    spec = spec or {}
    errs: list[str] = []
    desc = str(spec.get("description") or "")
    if not desc.strip():
        errs.append("클립 설명이 비었습니다 (--meta/--clip-spec)")
    if CLIP_DROP_RX.search(desc) or CLIP_NUMBER_RX.search(desc):
        errs.append("클립 설명에 리틀리 번호/채널 표기가 남아 있습니다")
    if "#" not in desc:
        errs.append("클립 설명에 해시태그(#)가 없습니다")
    for k in ("category1", "category2"):
        if not str(spec.get(k) or "").strip():
            errs.append(f"클립 {k} 가 비었습니다")
    return errs


def clip_plan_warnings(spec: dict, report: dict | None = None) -> list[str]:
    """게시를 막지는 않지만 알려야 하는 것(검수 대본·상품 태그·하루 1편·남은 초안)."""
    spec, rep = spec or {}, report or {}
    w: list[str] = []
    if not str(spec.get("narration") or "").strip():
        w.append("클립 검수(narration) 대본이 없습니다 — 게시하려면 --clip-narration/--clip-order "
                 "(또는 영상 옆 대본 sidecar)가 필요합니다")
    if not str(spec.get("product_name") or "").strip():
        w.append("쇼핑커넥트 상품명이 없습니다 — 상품 태그 없이 올라갑니다(--clip-product)")
    if str(rep.get("status") or "") == "limit_reached":
        w.append("오늘 이미 클립 1편을 올렸습니다(하루 1편 제한) — 다음 날 다시 실행하세요")
    if (rep.get("cleanup") or {}).get("leftover"):
        w.append("지난 실행에서 남은 클립 초안이 있습니다 — 중복 초안이 생길 수 있습니다")
    return w


def clip_report_path() -> Path:
    return yu.REPORT_DIR / CLIP_REPORT_NAME


def clip_report() -> dict:
    rep = read_json(clip_report_path(), {})
    return rep if isinstance(rep, dict) else {}


def _clip_video_key(name) -> str:
    """업로드용 재인코딩 파일(`x_upload.mp4`)과 원본(`x_final.mp4`)을 같은 영상으로 본다."""
    stem = Path(str(name or "")).stem.lower()
    return stem[:-7] if stem.endswith("_upload") else stem


def clip_published_url(report: dict | None, video=None) -> str | None:
    """클립 리포트가 '이 영상이 실제로 올라갔다'고 말할 때만 그 주소(중복 업로드 방지)."""
    rep = report or {}
    if not rep.get("published"):
        return None
    url = str(rep.get("public_url") or "").strip()
    if not url:
        return None
    name = str((rep.get("payload") or {}).get("video") or "")
    if video is not None and name and _clip_video_key(name) != _clip_video_key(video):
        return None
    return url


def clip_spec_path_for(video, episode: str | None = None) -> Path:
    video = Path(video)
    name = episode or (video.stem[:-6] if video.stem.endswith("_final") else video.stem)
    return video.parent / f"{name}_clip_spec.json"


def load_order(path) -> dict:
    """주문서 JSON(상품명·narration). 없으면 빈 dict."""
    data = read_json(path, {}) if path else {}
    return data if isinstance(data, dict) else {}


def find_order_path(video, episode: str | None = None) -> Path | None:
    """영상 옆/rendered 의 `<이름>_order.json` — 클립 상품명·검수 대본 출처."""
    cands: list[Path] = []
    name = episode or (episode_of_video(video) if video else "")
    if video is not None:
        cands.append(Path(video).parent / f"{name}_order.json")
    if name:
        cands.append(ROOT / "rendered" / f"{name}_order.json")
    return next((p for p in cands if p.is_file()), None)


# ------------------------------------------------------------------ 원장(중복 방지)
def load_ledger(path=None) -> dict:
    data = read_json(path or LEDGER_PATH, {})
    if not isinstance(data, dict) or not isinstance(data.get("items"), dict):
        data = {"schema": "publish_bundle_ledger_v1", "items": {}}
    data.setdefault("schema", "publish_bundle_ledger_v1")
    return data


def ledger_hit(ledger: dict, episode: str, number: int | None) -> dict | None:
    """같은 에피소드(또는 같은 리틀리 번호)가 이미 발행 기록에 있으면 그 항목."""
    items = (ledger or {}).get("items") or {}
    for key, item in items.items():
        if not isinstance(item, dict):
            continue
        if episode and key == episode and str(item.get("status") or "") not in ("failed", "needs_login"):
            return {"key": key, **item}
        if number is not None and int(item.get("number") or 0) == int(number):
            return {"key": key, **item}
    return None


def record_ledger(ledger: dict, entry: dict, path=None) -> dict:
    """원장에 항목을 쓴다. `--only clip` 같은 부분 재실행이 앞선 유튜브·리틀리 기록을 지우지 않게,
    새 값이 None 인 키는 이전 값을 남긴다."""
    key = entry.get("episode") or entry.get("url") or "unknown"
    items = ledger.setdefault("items", {})
    prev = items.get(key) if isinstance(items.get(key), dict) else {}
    merged = {**prev}
    for k, v in entry.items():
        if v is None and prev.get(k) is not None:
            continue
        merged[k] = v
    merged["at"] = entry.get("at") or merged.get("at")
    items[key] = merged
    write_json_atomic(path or LEDGER_PATH, ledger)
    return ledger


# ------------------------------------------------------------------ 계획
def build_plan(*, episode: str, number: int | None, card_name: str, url: str, price, emoji: str = "",
               image: str | None = None, image_file: str | None = None, video: Path | None = None,
               video_bytes: int = 0, meta: dict | None = None, meta_errors: list | None = None,
               existing_numbers: list | None = None, upload_report: dict | None = None,
               ledger: dict | None = None, approve: bool = False, force: bool = False,
               only: str = DEFAULT_ONLY, video_url: str | None = None, crf: int = CRF_DEFAULT,
               clip: bool = False, clip_spec: dict | None = None, clip_spec_path: Path | None = None,
               clip_report: dict | None = None) -> dict:
    """무엇을 할지·무엇이 막는지. 부수효과 없음(순수)."""
    meta = meta or {}
    meta_errors = list(meta_errors or [])
    want = parse_only(only)
    if clip and "clip" not in want:
        want.append("clip")
    bad = [s for s in want if s not in STEPS]
    want = [s for s in want if s in STEPS]
    want.sort(key=lambda s: STEP_ORDER[s])
    blockers: list[str] = []
    warnings: list[str] = []
    steps: list[dict] = []

    if bad:
        blockers.append(f"--only 에 모르는 단계: {', '.join(bad)} (가능: {', '.join(STEPS)})")
    if "encode" in want:
        want.remove("encode")               # encode 는 youtube 단계 앞에 자동으로 붙는다

    # 1) 메타·영상
    if "youtube" in want:
        if meta_errors:
            blockers.extend(f"메타: {e}" for e in meta_errors)
        if video is None:
            blockers.append("영상 파일이 없습니다 (--video)")
        elif video_bytes and needs_encode(video_bytes):
            steps.append({"name": "encode", "state": "planned", "crf": clamp_crf(crf),
                          "bytes": video_bytes, "out": str(encode_target(video))})
        elif video_bytes:
            steps.append({"name": "encode", "state": "skip",
                          "detail": f"{video_bytes / 1024 / 1024:.1f}MiB < 20MiB — 원본 그대로"})

    # 2) 중복(업로드 리포트·원장)
    hit = ledger_hit(ledger or {}, episode, number)
    prev = published_url(upload_report or {})
    if "youtube" in want and prev and not force:
        blockers.append(f"이미 업로드된 영상이 있습니다: {prev} (다시 올리려면 --force)")
    if hit and not force and "youtube" in want:
        blockers.append(f"발행 기록에 이미 있습니다: {hit.get('key')} (리틀리 [{hit.get('number')}] {hit.get('url', '')})")
    if "youtube" in want:
        steps.append({"name": "youtube", "state": "blocked" if (prev and not force) else "planned",
                      "url": prev, "channel": CHANNEL, "playlist": PLAYLIST,
                      "ai_label": "yes", "paid_promo": "no", "visibility": "public"})

    # 3) 리틀리
    if "littly" in want:
        if number is None:
            blockers.append("리틀리 번호가 없습니다 (--number)")
        else:
            try:
                title = card_title(number, card_name, price, emoji)
            except ValueError as e:
                title = ""
                blockers.append(str(e))
            if existing_numbers is not None and int(number) in {int(x) for x in existing_numbers} and not force:
                blockers.append(f"리틀리 [{int(number):02d}] 번호가 이미 있습니다 — 고치려면 `--edit {int(number):02d}`")
            if url and not str(url).startswith(("https://", "http://")):
                blockers.append("--url 은 http(s) 주소여야 합니다")
            steps.append({"name": "littly", "state": "planned", "number": number, "title": title,
                          "url": subid_url(url, int(number)) if url else "",
                          "price": price, "image": image or (f"file:{image_file}" if image_file else None)})

    # 4) 네이버 클립(+쇼핑커넥트 상품 태그)
    if "clip" in want:
        spec = clip_spec or {}
        step_clip: dict = {"name": "clip", "state": "planned", "channel": "네이버 클립",
                           "screen": "clipcreators.naver.com",
                           "spec": str(clip_spec_path) if clip_spec_path else None,
                           "category": f"{spec.get('category1') or CLIP_CATEGORY1}/{spec.get('category2') or CLIP_CATEGORY2}",
                           "product": spec.get("product_name") or None,
                           "product_link": spec.get("product_link") or None,
                           "cover_index": spec.get("cover_index"), "ai_use": spec.get("ai_use"),
                           "narration": bool(str(spec.get("narration") or "").strip()),
                           "description_chars": len(str(spec.get("description") or "")),
                           "description_head": (str(spec.get("description") or "").splitlines() or [""])[0][:80],
                           "hashtags": len(clip_tags(str(spec.get("description") or "")))}
        prev_clip = clip_published_url(clip_report or {}, video)
        led_clip = ((ledger or {}).get("items", {}).get(episode) or {}).get("clip") or {}
        led_url = str(led_clip.get("url") or "") if isinstance(led_clip, dict) else ""
        if prev_clip or led_url:
            step_clip["state"] = "blocked" if not force else "planned"
            step_clip["url"] = prev_clip or led_url
            if not force:
                blockers.append(f"이미 네이버 클립에 올라갔습니다: {prev_clip or led_url} (다시 올리려면 --force)")
        if video is None and "영상 파일이 없습니다 (--video)" not in blockers:
            blockers.append("영상 파일이 없습니다 (--video)")
        problems = clip_spec_problems(spec) if spec else ["클립 스펙이 없습니다 (--clip-spec 또는 --video/--meta)"]
        blockers.extend(f"클립: {e}" for e in problems)
        warnings.extend(f"클립: {w}" for w in clip_plan_warnings(spec, clip_report))
        steps.append(step_clip)

    # 5) 세부정보 확인 — 업로드 단계가 있으면 그 주소로 확인하므로 주소 없이도 계획에 넣는다
    if "studio_check" in want:
        target = prev or video_url
        if target is None and "youtube" not in want:
            blockers.append("세부정보 확인에는 올라간 영상 주소가 필요합니다 (--video-url 또는 업로드 리포트)")
        steps.append({"name": "studio_check", "state": "planned", "video_url": target,
                      "checks": ["playlist", "ai_label", "paid_promo"]})

    # 6) 제목 중복 경고
    for key, item in ((ledger or {}).get("items") or {}).items():
        if isinstance(item, dict) and key != episode and meta.get("title") and item.get("title") == meta.get("title"):
            warnings.append(f"같은 제목이 이미 있습니다: {key}")
    if video_bytes and video_bytes >= MAX_UPLOAD_BYTES:
        warnings.append(f"원본 {video_bytes / 1024 / 1024:.1f}MiB — CRF {clamp_crf(crf)} 로 재인코딩 후 업로드")

    return {"schema": SCHEMA, "at": now(), "episode": episode, "channel": CHANNEL, "number": number,
            "approve": bool(approve), "dry_run": not approve, "only": want, "steps": steps,
            "blockers": blockers, "warnings": warnings,
            "meta": {k: meta.get(k) for k in ("title", "pinned_comment") if meta.get(k)},
            "video": {"path": str(video) if video else None, "bytes": video_bytes,
                      "encode": bool(video and video_bytes and needs_encode(video_bytes)),
                      "crf": clamp_crf(crf)}}


# ------------------------------------------------------------------ 실행
def default_runner(argv: list[str], timeout: int = 4 * 3600) -> tuple[int, str]:
    env = dict(os.environ, PYTHONUTF8="1")
    try:
        p = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env=env)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return EXIT_FAIL, f"{type(e).__name__}: {e}"


def py_exe() -> str:
    for cand in (ROOT / "studio" / ".venv" / "Scripts" / "python.exe",
                 ROOT / "studio" / ".venv" / "bin" / "python"):
        if cand.is_file():
            return str(cand)
    return sys.executable


def run_encode(video: Path, crf: int, runner) -> dict:
    dst = encode_target(video)
    dst.parent.mkdir(parents=True, exist_ok=True)
    code, out = runner(ffmpeg_cmd(video, dst, crf), timeout=3600)
    size = dst.stat().st_size if dst.is_file() else 0
    ok = code == 0 and 0 < size < MAX_UPLOAD_BYTES
    return {"name": "encode", "state": "done" if ok else "failed", "out": str(dst), "bytes": size,
            "detail": "" if ok else out.splitlines()[-1][:300] if out else f"ffmpeg exit {code}"}


def run_youtube(*, video: Path, meta_path: Path, episode: str, runner) -> dict:
    argv = [py_exe(), str(ROOT / "youtube_uploader.py"), "--video", str(video), "--meta", str(meta_path),
            "--channel", CHANNEL, "--visibility", "public", "--episode", episode,
            "--playlist", PLAYLIST, "--ai-label", "yes", "--paid-promo", "no"]
    code, out = runner(argv)
    rep = read_json(yu.report_path(episode), {}) or {}
    url = published_url(rep)
    if code == EXIT_OK and url:
        missing = rep.get("extras_missing") or []
        state = "partial" if missing else "done"
        return {"name": "youtube", "state": state, "status": rep.get("status"), "url": url,
                "extras": rep.get("extras") or {}, "extras_missing": missing,
                "pinned_comment": rep.get("pinned_comment"), "report": str(yu.report_path(episode))}
    if code == yu.EXIT_DUP:
        return {"name": "youtube", "state": "skip", "url": url, "detail": "이미 업로드됨(리포트 기준)"}
    if code == yu.EXIT_LOGIN:
        return {"name": "youtube", "state": "needs_login", "detail": rep.get("error") or out[-300:]}
    return {"name": "youtube", "state": "failed", "status": rep.get("status"),
            "detail": (rep.get("error") or out.strip().splitlines()[-1] if out.strip() else f"exit {code}")[:400]}


def run_littly(*, number: int, title: str, url: str, price, image: str | None, image_file: str | None,
               runner, dry_run: bool = False) -> dict:
    argv = [py_exe(), str(ROOT / "scripts" / "littly_sync.py"), "--number", str(int(number)),
            "--title", title, "--url", url]
    if price:
        argv += ["--price", str(int(price))]
    if image_file:
        argv += ["--image-file", str(image_file)]
    elif image:
        argv += ["--image", str(image)]
    if dry_run:
        argv.append("--dry-run")
    code, out = runner(argv)
    rep = read_json(lts.REPORT_PATH, {}) or {}
    if code == lts.EXIT_OK:
        return {"name": "littly", "state": "done", "number": number, "url": url, "report": str(lts.REPORT_PATH),
                "image": rep.get("image"), "detail": rep.get("image_note") or None}
    if code == lts.EXIT_PLAN:
        return {"name": "littly", "state": "skip", "number": number, "detail": out.strip()[-300:]}
    if code == lts.EXIT_LOGIN:
        return {"name": "littly", "state": "needs_login", "detail": out.strip()[-300:]}
    return {"name": "littly", "state": "failed", "detail": out.strip().splitlines()[-1][:400] if out.strip() else f"exit {code}"}


def run_studio_check(*, video_url: str, runner, dry_run: bool = False, read_only: bool = False) -> dict:
    argv = [py_exe(), str(ROOT / "youtube_uploader.py"), "--fix-extras", video_url, "--channel", CHANNEL,
            "--playlist", PLAYLIST, "--ai-label", "yes", "--paid-promo", "no",
            "--episode", yu.video_id_of(video_url) or "studio_check"]
    if read_only:
        argv.append("--read-only")
    if dry_run:
        argv.append("--dry-run")
    code, out = runner(argv)
    vid = yu.video_id_of(video_url) or ""
    rep = read_json(yu.report_path(vid), {}) or {}
    if code == EXIT_OK:
        return {"name": "studio_check", "state": "done", "video_url": video_url, "read_only": bool(read_only),
                "status": rep.get("status"), "state_read": rep.get("state") or {}, "shot": rep.get("shot")}
    if code == yu.EXIT_LOGIN:
        return {"name": "studio_check", "state": "needs_login", "detail": rep.get("error") or out[-300:]}
    return {"name": "studio_check", "state": "failed", "missing": rep.get("missing"),
            "detail": (rep.get("error") or out.strip()[-300:]) if out.strip() else f"exit {code}"}


def run_clip(*, spec_path: Path | None = None, publish: bool = True, runner, login_check: bool = False) -> dict:
    """네이버 클립 업로더를 subprocess 로 부른다(브라우저는 그 모듈만 연다). 결과는 리포트로 읽는다.

    publish=True 여도 업로더의 `publish_allowed` 게이트가 닫혀 있으면 브라우저를 열지 않고
    `publish_blocked_selectors` 로 끝난다(등록 없음). 로그인 풀림은 상태 `needs_login`(종료 2).
    """
    if login_check:
        argv = [py_exe(), "-m", CLIP_MODULE, "--login-check"]
    else:
        if spec_path is None:
            return {"name": "clip", "state": "failed", "detail": "클립 스펙 경로가 없습니다"}
        argv = [py_exe(), "-m", CLIP_MODULE, "--spec", str(spec_path)]
        if publish:
            argv.append("--publish")
    code, out = runner(argv, timeout=CLIP_TIMEOUT)
    rep = clip_report()
    status = str(rep.get("status") or "")
    url = str(rep.get("public_url") or "").strip() or None
    why = rep.get("why") or []
    base = {"name": "clip", "status": status, "report": str(clip_report_path()), "url": url,
            "published": bool(rep.get("published")), "mode": rep.get("mode")}
    qa = rep.get("qa") or {}
    if qa:
        base["qa"] = {k: qa.get(k) for k in ("ok", "ratio", "threshold") if qa.get(k) is not None}
    if (rep.get("cleanup") or {}).get("leftover"):
        base["leftover"] = rep["cleanup"]["leftover"]
    tail = out.strip().splitlines()[-1][:300] if out.strip() else f"exit {code}"
    if login_check:
        if code == 0 and status == "login_ok":
            return {**base, "state": "done", "detail": (rep.get("profile_desc") or "로그인 확인됨")}
        if code == 2:
            return {**base, "state": "needs_login", "detail": CLIP_LOGIN_HINT}
        return {**base, "state": "failed", "detail": tail}
    if code == 0 and rep.get("published") and url:
        return {**base, "state": "done"}
    if code == 0:
        return {**base, "state": "partial",
                "detail": "검토 화면까지만 도달 — 등록은 하지 않았습니다" if status == "review_ready" else "게시 확인 실패"}
    if code == 2:
        return {**base, "state": "needs_login", "detail": CLIP_LOGIN_HINT}
    if code == 3:
        return {**base, "state": "needs_verification",
                "detail": "네이버 2단계 인증·자동입력방지 — 집 PC에서 직접 인증한 뒤 다시 실행하세요"}
    if code == 4:
        return {**base, "state": "failed", "detail": "네이버 접근 제한(blocked) — 잠시 뒤 다시 시도하세요"}
    if code == 5:
        return {**base, "state": "failed", "detail": f"시간 초과({CLIP_TIMEOUT}초) — {tail}"}
    if status == "publish_blocked_selectors":
        return {**base, "state": "partial", "why": why,
                "detail": "등록 게이트 닫힘 — " + (", ".join(str(w) for w in why) or "셀렉터 미검증")}
    if status == "limit_reached":
        return {**base, "state": "skip", "detail": rep.get("error") or "오늘 이미 1편 업로드(하루 1편 제한)"}
    if status == "invalid_spec":
        return {**base, "state": "failed", "detail": "; ".join(str(e) for e in (rep.get("errors") or [])) or tail}
    if status == "qc_failed":
        return {**base, "state": "failed", "detail": f"검수 불합격(ratio {qa.get('ratio')}) — {tail}"}
    return {**base, "state": "failed", "detail": (rep.get("reason") or tail)[:400]}


def summarize(results: list[dict]) -> tuple[str, int]:
    """단계 결과 → (상태, 종료 코드)."""
    states = {r.get("state") for r in results}
    if "needs_login" in states:
        return "needs_login", EXIT_LOGIN
    if "needs_verification" in states:
        return "needs_verification", EXIT_VERIFY
    if "failed" in states:
        done_any = any(r.get("state") in ("done", "skip", "partial") for r in results)
        return "partial" if done_any else "failed", EXIT_PARTIAL if done_any else EXIT_FAIL
    if "partial" in states:
        return "partial", EXIT_PARTIAL
    return "done", EXIT_OK


# ------------------------------------------------------------------ 입력 해석
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="publish_bundle.py", description="리빙픽 쇼츠 유튜브+리틀리 통합 발행 (#405)",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--video", help="*_final.mp4")
    ap.add_argument("--meta", help="*_meta.txt (기본: 영상 옆)")
    ap.add_argument("--episode", help="리포트 이름 (기본: 영상 파일명)")
    ap.add_argument("--video-url", help="이미 올라간 영상 주소 (--only studio 확인·보정용)")
    ap.add_argument("--number", type=int, help="리틀리 번호 (1~999)")
    ap.add_argument("--card-title", help='리틀리 카드 이름 (예: "까르데코 현관문 가림막 커튼")')
    ap.add_argument("--emoji", default="", help="카드 이름 앞 이모지 (선택)")
    ap.add_argument("--url", default="", help="쿠팡 파트너스 링크 (subId 자동)")
    ap.add_argument("--price", default="", help="판매가 (예: 11520) — 리틀리 실시간 가격 배지용, 카드 제목에는 넣지 않음")
    ap.add_argument("--image", help="리틀리 썸네일 URL")
    ap.add_argument("--image-file", help="리틀리 썸네일에 올릴 이미지 파일")
    ap.add_argument("--crf", type=int, default=CRF_DEFAULT, help=f"재인코딩 CRF ({CRF_MIN}~{CRF_MAX}, 기본 {CRF_DEFAULT})")
    ap.add_argument("--only", default=DEFAULT_ONLY, help=f"실행 단계 ({','.join(STEPS)})")
    ap.add_argument("--approve", action="store_true", help="실제 발행 (없으면 계획만)")
    ap.add_argument("--check-only", action="store_true",
                    help="읽기만: 계획 단계를 건너뛰고 studio_check 만 실행(저장·업로드 0회)")
    ap.add_argument("--force", action="store_true", help="중복 발행 기록을 무시")
    ap.add_argument("--no-studio-check", action="store_true", help="발행 후 세부정보 확인 단계 생략")
    ap.add_argument("--littly-fixture", help="(계획용) 리틀리 page JSON — 번호 중복 검사")
    ap.add_argument("--ledger", help=f"발행 원장 경로 (기본 {LEDGER_PATH})")
    ap.add_argument("--json-out", help="계획/결과 JSON 저장 경로")
    # --- 네이버 클립(#416) — 기본 꺼짐. `--clip` 또는 `--only clip` 로만 돌린다.
    ap.add_argument("--clip", action="store_true",
                    help="네이버 클립(+쇼핑커넥트 상품 태그) 단계를 함께 실행(기본 꺼짐)")
    ap.add_argument("--clip-spec", help="클립 스펙 JSON 재사용(예: focus_short <name>_clip_spec.json)")
    ap.add_argument("--clip-category1", default=CLIP_CATEGORY1, help=f"클립 1차 카테고리 (기본 {CLIP_CATEGORY1})")
    ap.add_argument("--clip-category2", default=CLIP_CATEGORY2, help=f"클립 2차 카테고리 (기본 {CLIP_CATEGORY2})")
    ap.add_argument("--clip-product", help="쇼핑커넥트 상품명 (정보 태그 → 쇼핑커넥트 → 선택)")
    ap.add_argument("--clip-narration", help="클립 검수(STT) 대본 — 없으면 주문서 narration")
    ap.add_argument("--clip-order", help="주문서 JSON (상품명·narration 출처, 기본: 영상 옆 <이름>_order.json)")
    ap.add_argument("--clip-cover-index", type=int, default=1, help="클립 커버 썸네일 순번 (기본 1)")
    ap.add_argument("--clip-login-check", action="store_true",
                    help="네이버 클립 로그인만 확인(브라우저 1회, 업로드·초안 없음)")
    return ap


def resolve(args) -> dict:
    """args → 실행 문맥. 파일·메타·기존 번호 등을 읽는다(쓰기 없음)."""
    video = Path(args.video) if args.video else None
    if video is not None and not video.is_file():
        raise ValueError(f"영상 파일이 없습니다: {video}")
    episode = args.episode or (episode_of_video(video) if video else "")
    meta_path = Path(args.meta) if args.meta else (video.with_name(episode + "_meta.txt") if video else None)
    meta, errors = {}, []
    if meta_path is not None and meta_path.is_file():
        meta = yu.parse_meta(meta_path.read_text(encoding="utf-8-sig"))
        errors = yu.validate_meta(meta)
    elif video is not None:
        errors = [f"메타 파일이 없습니다: {meta_path}"]
    if args.number is None and meta.get("product_number"):
        args.number = int(meta["product_number"])
    if args.url == "" and meta.get("coupang_link"):
        args.url = meta["coupang_link"]
    existing = None
    if args.littly_fixture:
        page = lts.extract_page(read_json(args.littly_fixture, {}))
        existing = [n for n in (lts.block_number(b) for b in page["blocks"]) if n is not None]
    order_path = args.clip_order or find_order_path(video, episode)
    order = load_order(order_path)
    clip_spec, clip_warnings, clip_spec_path = None, [], None
    if args.clip_spec:
        clip_spec = load_order(args.clip_spec) or None
        clip_spec_path = Path(args.clip_spec)
    elif video is not None and (args.clip or "clip" in parse_only(args.only)):
        clip_spec, clip_warnings = clip_spec_from_meta(
            meta, video, category1=args.clip_category1, category2=args.clip_category2,
            product=args.clip_product or str(order.get("product_name") or order.get("product_ko") or ""),
            product_link=args.url or str(meta.get("coupang_link") or ""),
            narration=args.clip_narration or str(order.get("narration") or order.get("tts_text") or ""),
            cover_index=args.clip_cover_index)
        clip_spec_path = clip_spec_path_for(video, episode)
    return {"video": video, "episode": episode, "meta_path": meta_path, "meta": meta, "meta_errors": errors,
            "video_bytes": video.stat().st_size if video and video.is_file() else 0,
            "existing_numbers": existing, "upload_report": read_json(yu.report_path(episode), {}) if episode else {},
            "ledger": load_ledger(args.ledger), "clip_spec": clip_spec, "clip_warnings": clip_warnings,
            "clip_spec_path": clip_spec_path, "clip_report": clip_report(), "order": order,
            "order_path": order_path}


def run(args, runner=None) -> int:
    runner = runner or default_runner
    ctx = resolve(args)
    want = parse_only(args.only)
    if args.clip and "clip" not in want:
        want.append("clip")
    want = [s for s in want if s in STEP_ORDER]
    want.sort(key=lambda s: STEP_ORDER[s])
    plan = build_plan(episode=ctx["episode"], number=args.number, card_name=args.card_title or "",
                      url=args.url or "", price=args.price, emoji=args.emoji, image=args.image,
                      image_file=args.image_file, video=ctx["video"], video_bytes=ctx["video_bytes"],
                      meta=ctx["meta"], meta_errors=ctx["meta_errors"],
                      existing_numbers=ctx["existing_numbers"], upload_report=ctx["upload_report"],
                      ledger=ctx["ledger"], approve=args.approve, force=args.force, only=args.only,
                      video_url=args.video_url, crf=args.crf, clip=args.clip, clip_spec=ctx["clip_spec"],
                      clip_spec_path=ctx["clip_spec_path"], clip_report=ctx["clip_report"])
    plan["warnings"].extend(f"클립: {w}" for w in ctx["clip_warnings"] if f"클립: {w}" not in plan["warnings"])
    if args.no_studio_check and "studio_check" in [s.get("name") for s in plan["steps"]]:
        plan["steps"] = [s for s in plan["steps"] if s.get("name") != "studio_check"]
    out_path = Path(args.json_out) if args.json_out else None
    if out_path:
        write_json_atomic(out_path, plan)
    log(f"{'발행' if args.approve else '계획'} · 에피소드 {ctx['episode'] or '(없음)'} · 단계 {', '.join(want)}")
    for w in plan["warnings"]:
        log(f"경고: {w}")
    if plan["blockers"]:
        for b in plan["blockers"]:
            log(f"막힘: {b}")
        print(json.dumps({**plan, "status": "blocked"}, ensure_ascii=False))
        return EXIT_BLOCKED

    results: list[dict] = []
    if not args.approve and not args.check_only:                      # ---- 계획만
        for s in plan["steps"]:
            log(f"계획: {s['name']} → {s.get('detail') or s.get('out') or s.get('video_url') or s.get('url') or ''}")
        print(json.dumps({**plan, "status": "planned", "results": []}, ensure_ascii=False))
        return EXIT_OK

    # ---- 실제 발행(또는 --check-only 읽기 확인)
    upload_video_path = ctx["video"]
    upload_url = published_url(ctx["upload_report"] or {}) or (args.video_url if args.video_url else None)
    if "youtube" in want and args.approve and ctx["video"] is not None:
        if ctx["video_bytes"] and needs_encode(ctx["video_bytes"]):
            enc = run_encode(ctx["video"], args.crf, runner)
            results.append(enc)
            log(f"재인코딩: {enc['state']} {enc.get('bytes', 0) / 1024 / 1024:.1f}MiB")
            if enc["state"] != "done":
                return finish(plan, results, args, out_path)
            upload_video_path = Path(enc["out"])
        res = run_youtube(video=upload_video_path, meta_path=ctx["meta_path"], episode=ctx["episode"], runner=runner)
        results.append(res)
        log(f"유튜브: {res['state']} {res.get('url') or res.get('detail') or ''}")
        upload_url = res.get("url") or upload_url
        if res["state"] == "needs_login":
            return finish(plan, results, args, out_path)

    has_video_url = bool(upload_url or args.video_url)
    if "littly" in want and args.approve and args.number is not None and (args.card_title or "").strip():
        title = card_title(args.number, args.card_title, args.price, args.emoji)
        res = run_littly(number=args.number, title=title, url=subid_url(args.url or "", args.number),
                         price=args.price, image=args.image, image_file=args.image_file, runner=runner)
        results.append(res)
        log(f"리틀리: {res['state']} {res.get('detail') or res.get('url') or ''}")

    if "clip" in want and args.approve:
        if ctx["clip_spec"] is None:
            results.append({"name": "clip", "state": "failed", "detail": "클립 스펙이 없습니다 (--clip-spec/--video/--meta)"})
            log("네이버 클립: failed — 스펙 없음")
        else:
            spec_path = Path(ctx["clip_spec_path"])
            spec_obj = dict(ctx["clip_spec"])
            if ctx["video"] is not None:                       # 재인코딩했으면 업로드용 파일을 올린다
                spec_obj["video"] = str(upload_video_path)
            write_json_atomic(spec_path, spec_obj)
            res = run_clip(spec_path=spec_path, publish=True, runner=runner)
            results.append(res)
            log(f"네이버 클립: {res['state']} {res.get('url') or res.get('detail') or ''}")
            if res["state"] == "needs_login":
                return finish(plan, results, args, out_path)

    if "studio_check" in want and has_video_url and not args.no_studio_check:
        res = run_studio_check(video_url=upload_url or args.video_url, runner=runner, read_only=args.check_only)
        results.append(res)
        log(f"세부정보 확인: {res['state']} {res.get('state_read') or res.get('detail') or ''}")

    entry = {"episode": ctx["episode"], "number": args.number, "title": ctx["meta"].get("title"),
             "url": upload_url, "at": now(), "status": "pending-verify",
             "littly": next((r.get("state") for r in results if r["name"] == "littly"), None),
             "clip": next(({"state": r.get("state"), "url": r.get("url"), "status": r.get("status")}
                           for r in results if r["name"] == "clip"), None),
             "studio": next((r.get("state_read") for r in results if r["name"] == "studio_check"), None),
             "results": [{k: v for k, v in r.items() if k in ("name", "state", "url", "detail")} for r in results]}
    return finish(plan, results, args, out_path, entry=entry if args.approve else None)


def finish(plan, results, args, out_path, entry=None) -> int:
    status, code = summarize(results)
    if entry is not None:
        entry["status"] = status
        try:
            record_ledger(load_ledger(args.ledger), entry, args.ledger)
        except OSError as e:
            log(f"원장 기록 실패(무시): {e}")
    out = {**plan, "status": status, "results": results, "finished_at": now()}
    if out_path:
        write_json_atomic(out_path, out)
    print(json.dumps(out, ensure_ascii=False))
    log(f"결과: {status} (종료 코드 {code})")
    return code


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    args = build_parser().parse_args(argv)
    if args.number is not None and not 1 <= args.number <= 999:
        print("번호는 1~999 입니다.", file=sys.stderr)
        return EXIT_BLOCKED
    if args.clip_login_check:                     # 읽기 전용: 브라우저 1회, 업로드·초안 없음
        res = run_clip(login_check=True, runner=default_runner)
        print(json.dumps(res, ensure_ascii=False))
        log(f"클립 로그인 확인: {res['state']} {res.get('detail') or ''}")
        return EXIT_OK if res["state"] == "done" else EXIT_LOGIN if res["state"] == "needs_login" else EXIT_FAIL
    try:
        return run(args)
    except ValueError as e:
        print(f"계획 오류: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    except Exception as e:  # noqa: BLE001
        print(f"오류: {type(e).__name__}: {e}", file=sys.stderr)
        return EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
