"""리빙픽 쇼츠 1편을 '유튜브 공개 + 고정댓글 + 재생목록 + AI 라벨'과 '리틀리 카드'까지 한 번에 (#405).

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

단계: encode(<20MiB, CRF 23~25) → youtube(공개·고정댓글·재생목록·AI 라벨 예) → littly([NN] 카드·subId·썸네일)
      → studio_check(세부정보 화면에서 재생목록·AI 라벨 실제 저장 확인, `--no-studio-check` 로 생략)
종료 코드: 0 완료/계획 · 1 실패 · 2 로그인 필요 · 3 계획 오류(중복·메타·파일) · 4 일부 실패
"""
from __future__ import annotations

import argparse
import json
import os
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
STEPS = ("encode", "youtube", "littly", "studio_check")
ONLY_ALIASES = {"studio": "studio_check", "check": "studio_check", "all": "youtube,littly,studio_check"}
DEFAULT_ONLY = "youtube,littly,studio_check"
LEDGER_PATH = ROOT / "state" / "publish_bundle_ledger.json"
UPLOAD_SUBDIR = "upload"

EXIT_OK, EXIT_FAIL, EXIT_LOGIN, EXIT_BLOCKED, EXIT_PARTIAL = 0, 1, 2, 3, 4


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
    key = entry.get("episode") or entry.get("url") or "unknown"
    ledger.setdefault("items", {})[key] = entry
    write_json_atomic(path or LEDGER_PATH, ledger)
    return ledger


# ------------------------------------------------------------------ 계획
def build_plan(*, episode: str, number: int | None, card_name: str, url: str, price, emoji: str = "",
               image: str | None = None, image_file: str | None = None, video: Path | None = None,
               video_bytes: int = 0, meta: dict | None = None, meta_errors: list | None = None,
               existing_numbers: list | None = None, upload_report: dict | None = None,
               ledger: dict | None = None, approve: bool = False, force: bool = False,
               only: str = DEFAULT_ONLY, video_url: str | None = None, crf: int = CRF_DEFAULT) -> dict:
    """무엇을 할지·무엇이 막는지. 부수효과 없음(순수)."""
    meta = meta or {}
    meta_errors = list(meta_errors or [])
    want = [s.strip() for s in str(only or DEFAULT_ONLY).split(",") if s.strip()]
    want = [ONLY_ALIASES.get(s, s) for s in want]
    bad = [s for s in want if s not in STEPS]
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

    # 4) 세부정보 확인 — 업로드 단계가 있으면 그 주소로 확인하므로 주소 없이도 계획에 넣는다
    if "studio_check" in want:
        target = prev or video_url
        if target is None and "youtube" not in want:
            blockers.append("세부정보 확인에는 올라간 영상 주소가 필요합니다 (--video-url 또는 업로드 리포트)")
        steps.append({"name": "studio_check", "state": "planned", "video_url": target,
                      "checks": ["playlist", "ai_label", "paid_promo"]})

    # 5) 제목 중복 경고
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


def summarize(results: list[dict]) -> tuple[str, int]:
    """단계 결과 → (상태, 종료 코드)."""
    states = {r.get("state") for r in results}
    if "needs_login" in states:
        return "needs_login", EXIT_LOGIN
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
    return {"video": video, "episode": episode, "meta_path": meta_path, "meta": meta, "meta_errors": errors,
            "video_bytes": video.stat().st_size if video and video.is_file() else 0,
            "existing_numbers": existing, "upload_report": read_json(yu.report_path(episode), {}) if episode else {},
            "ledger": load_ledger(args.ledger)}


def run(args, runner=None) -> int:
    runner = runner or default_runner
    ctx = resolve(args)
    want = [ONLY_ALIASES.get(s.strip(), s.strip()) for s in str(args.only or DEFAULT_ONLY).split(",") if s.strip()]
    plan = build_plan(episode=ctx["episode"], number=args.number, card_name=args.card_title or "",
                      url=args.url or "", price=args.price, emoji=args.emoji, image=args.image,
                      image_file=args.image_file, video=ctx["video"], video_bytes=ctx["video_bytes"],
                      meta=ctx["meta"], meta_errors=ctx["meta_errors"],
                      existing_numbers=ctx["existing_numbers"], upload_report=ctx["upload_report"],
                      ledger=ctx["ledger"], approve=args.approve, force=args.force, only=args.only,
                      video_url=args.video_url, crf=args.crf)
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

    if "studio_check" in want and has_video_url and not args.no_studio_check:
        res = run_studio_check(video_url=upload_url or args.video_url, runner=runner, read_only=args.check_only)
        results.append(res)
        log(f"세부정보 확인: {res['state']} {res.get('state_read') or res.get('detail') or ''}")

    entry = {"episode": ctx["episode"], "number": args.number, "title": ctx["meta"].get("title"),
             "url": upload_url, "at": now(), "status": "pending-verify",
             "littly": next((r.get("state") for r in results if r["name"] == "littly"), None),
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
