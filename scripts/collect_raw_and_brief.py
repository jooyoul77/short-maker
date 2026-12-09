"""#124 Raw Data 적재 + 로컬 qwen3 1차 요약 (0토큰 · 표준 라이브러리만).

하루 한 번 돌려 두면 아래 두 파일을 남긴다. 렌더·업로드·GPU 작업은 하지 않는다.

  data/raw/YYYY-MM-DD_local.json   원본 수치만 (해석 없음)
  data/brief/YYYY-MM-DD.md         1차 요약 (Ollama qwen3:14b, 없으면 Python 요약)

`data/raw/YYYY-MM-DD_youtube.json`(scripts/youtube_raw.py, #127)이 있으면 함께 읽어
유튜브 3채널 구독자·영상별 조회수까지 요약에 넣는다(없으면 '없음'으로 적고 계속).

사용:
  python scripts/collect_raw_and_brief.py                  # 오늘
  python scripts/collect_raw_and_brief.py --date 2026-12-08
  python scripts/collect_raw_and_brief.py --dry-run        # 파일 안 쓰고 결과만 출력 (LLM 호출 없음)
  python scripts/collect_raw_and_brief.py --no-llm         # Python 요약만 (Gemini 는 그대로)
  python scripts/collect_raw_and_brief.py --no-gemini      # Gemini 교차 분석 생략
  python scripts/collect_raw_and_brief.py --gemini-probe   # 키·사용 가능 모델만 확인

GEMINI_API_KEY 가 있으면 Gemini 교차 분석을 brief 에 병기한다(#138). 없거나 실패해도 로컬 요약은 저장한다.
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
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
BRIEF_DIR = ROOT / "data" / "brief"

DEFAULT_MODEL = "qwen3:14b"
DEFAULT_OLLAMA = "http://localhost:11434/api/generate"
GEMINI_API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_LIST_API = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200"
GEMINI_TIMEOUT = 90          # 초
GEMINI_MAX_WAIT = 30         # 429 retryDelay 상한(초). 넘으면 그날은 포기
GEMINI_DEFAULT_MODELS = ("gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3.8-flash")
GEMINI_NO_KEY = "GEMINI_API_KEY 미설정 → Gemini 분석 건너뜀"
GEMINI_KEY_NAMES = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GENAI_API_KEY", "GEMINI_KEY", "GOOGLE_GENAI_API_KEY")
GEMINI_STATE = ROOT / "studio" / "state" / "gemini_text_model.json"
_urlopen = urllib.request.urlopen        # 테스트에서 patch
RTK_TIMEOUT = 25
LLM_TIMEOUT = 180
RENDER_DAYS = 7
RENDER_MAX = 10
DONE_SCAN = 40
DONE_KEEP = 15
VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}

RESULT_RE = re.compile(r"^(\d{8})-(\d{6})_(.+)_result\.log$")
CODE_RE = re.compile(r"코드\s*(-?\d+)")
SEC_RE = re.compile(r",\s*(\d+(?:\.\d+)?)\s*s\)")


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


# ------------------------------------------------------------------ 큐 폴더 탐색
def find_queue(explicit: str | None = None) -> Path | None:
    """studio.worker.find_queue 와 같은 후보 규칙 (import 없이 가볍게)."""
    cands: list[Path] = []
    if explicit:
        cands.append(Path(explicit))
    if os.environ.get("SHORTS_QUEUE"):
        cands.append(Path(os.environ["SHORTS_QUEUE"]))
    drives = ([Path(f"{c}:/") for c in string.ascii_uppercase if Path(f"{c}:/").exists()]
              if os.name == "nt" else [Path("/")])
    for d in sorted(drives, key=lambda x: (str(x)[0] != "G", str(x))):
        for par in ("내 드라이브", "My Drive", "MyDrive", "Google Drive", "Google Drive/My Drive"):
            cands.append(d / par / "shorts-queue")
    home = Path.home()
    for par in ("Google Drive", "Google Drive/My Drive", "내 드라이브"):
        cands.append(home / par / "shorts-queue")
    for c in cands:
        try:
            if (c / "orders").is_dir() or c.is_dir():
                return c
        except OSError:
            continue
    return None


# ------------------------------------------------------------------ 수집 조각들
def collect_repo() -> dict:
    info = {"branch": None, "head": None, "dirty_files": None}
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT),
                              capture_output=True, text=True, timeout=20)
        info["head"] = (head.stdout or "").strip() or None
        br = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=str(ROOT),
                            capture_output=True, text=True, timeout=20)
        info["branch"] = (br.stdout or "").strip() or None
        st = subprocess.run(["git", "status", "--porcelain"], cwd=str(ROOT),
                            capture_output=True, text=True, timeout=30)
        info["dirty_files"] = len([x for x in (st.stdout or "").splitlines() if x.strip()])
    except Exception as e:  # noqa: BLE001 — 수집 실패는 기록만
        info["error"] = f"{type(e).__name__}: {e}"
    return info


def decode_out(raw: bytes) -> str:
    """Windows 콘솔(cp949)과 UTF-8 출력을 모두 받아들인다."""
    raw = raw or b""
    for enc in ("utf-8", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def collect_rtk() -> dict:
    """`rtk gain` 출력. rtk 가 없거나 실패해도 수집 전체는 계속한다."""
    out = {"command": "rtk gain", "ok": False, "returncode": None, "raw": "", "error": None}
    exe = shutil.which("rtk") or shutil.which("rtk.cmd") or shutil.which("rtk.exe")
    if not exe:
        out["error"] = "rtk 명령을 PATH 에서 찾지 못함 (설치 여부·PATH 확인)"
        return out
    out["exe"] = exe
    cmd = ["cmd", "/c", exe, "gain"] if os.name == "nt" else [exe, "gain"]
    try:
        r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, timeout=RTK_TIMEOUT)
        raw = (decode_out(r.stdout) + "\n" + decode_out(r.stderr)).strip()
        out["returncode"] = r.returncode
        out["raw"] = raw[:4000]
        out["ok"] = r.returncode == 0 and bool(raw)
        if not out["ok"]:
            out["error"] = f"종료 코드 {r.returncode}: {raw[:200] or '(출력 없음)'}"
    except subprocess.TimeoutExpired:
        out["error"] = f"{RTK_TIMEOUT}초 안에 끝나지 않음"
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def collect_renders(queue: Path | None, day: date) -> dict:
    roots = []
    if queue:
        roots.append(Path(queue) / "rendered")
    roots.append(ROOT / "rendered")
    cutoff = time.time() - RENDER_DAYS * 86400
    # 드라이브 rendered/ 와 로컬 rendered/ 에 같은 파일이 복사돼 있으므로 '파일 이름'으로 한 번만 센다
    # (같은 이름이면 mtime 이 가장 최근인 사본을 남긴다).
    by_name: dict[str, tuple[float, dict]] = {}
    dups = 0
    for root in roots:
        try:
            if not Path(root).is_dir():
                continue
            for p in Path(root).iterdir():
                if not p.is_file() or p.suffix.lower() not in VIDEO_EXT:
                    continue
                try:
                    st = p.stat()
                except OSError:
                    continue
                if st.st_mtime < cutoff or st.st_size <= 0:
                    continue
                key = p.name.lower()
                entry = {
                    "name": p.name,
                    "root": str(Path(root)),
                    "mtime": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                    "size_mb": round(st.st_size / 1048576, 1),
                    "has_script_sidecar": p.with_suffix(".script.txt").is_file(),
                }
                if key in by_name:
                    dups += 1
                    if st.st_mtime <= by_name[key][0]:
                        continue
                by_name[key] = (st.st_mtime, entry)
        except OSError:
            continue
    files = [e for _, e in by_name.values()]
    files.sort(key=lambda f: f["mtime"], reverse=True)
    today = [f for f in files if f["mtime"][:10] == day.isoformat()]
    return {"roots": [str(r) for r in roots], "days_scanned": RENDER_DAYS,
            "duplicate_copies_skipped": dups,
            "count_today": len(today), "count_7d": len(files), "recent": files[:RENDER_MAX]}


def collect_queue(queue: Path | None, day: date) -> dict:
    info = {"path": str(queue) if queue else None, "found": bool(queue),
            "tasks_ok_on_day": 0, "tasks_failed_on_day": 0, "failed_dir_on_day": 0,
            "done_logs_total": 0, "done_recent": [], "failed_recent": []}
    if not queue:
        return info
    stamp_day = day.strftime("%Y%m%d")
    done = Path(queue) / "done"
    try:
        if done.is_dir():
            logs = sorted((p for p in done.glob("*_result.log")), key=lambda p: p.name, reverse=True)
            info["done_logs_total"] = len(logs)
            for p in logs[:DONE_SCAN]:
                m = RESULT_RE.match(p.name)
                stamp = m.group(1) if m else ""
                try:
                    head = p.read_text(encoding="utf-8", errors="replace")[:400]
                except OSError:
                    continue
                code_m = CODE_RE.search(head)
                code = int(code_m.group(1)) if code_m else None
                sec_m = SEC_RE.search(head)
                ok = code == 0
                if stamp[:8] == stamp_day:
                    if ok:
                        info["tasks_ok_on_day"] += 1
                    else:
                        info["tasks_failed_on_day"] += 1
                if len(info["done_recent"]) < DONE_KEEP:
                    info["done_recent"].append({
                        "file": p.name,
                        "task": m.group(3) if m else p.stem,
                        "stamp": stamp, "ok": ok, "code": code,
                        "sec": float(sec_m.group(1)) if sec_m else None,
                    })
    except OSError as e:
        info["done_error"] = f"{type(e).__name__}: {e}"
    failed = Path(queue) / "failed"
    try:
        if failed.is_dir():
            for p in sorted(failed.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True):
                try:
                    st = p.stat()
                except OSError:
                    continue
                same_day = datetime.fromtimestamp(st.st_mtime).date() == day
                if same_day:
                    info["failed_dir_on_day"] += 1
                if len(info["failed_recent"]) < 5:
                    info["failed_recent"].append({"name": p.name, "mtime": datetime.fromtimestamp(
                        st.st_mtime).strftime("%Y-%m-%d %H:%M")})
    except OSError as e:
        info["failed_error"] = f"{type(e).__name__}: {e}"
    return info


def collect_keywords(day: date) -> dict | None:
    out_dir = ROOT / "output"
    try:
        cands = sorted(out_dir.glob("keywords_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    if not cands:
        return None
    p = cands[0]
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {"file": str(p), "error": f"{type(e).__name__}: {e}"}
    seeds: dict[str, dict] = {}
    own_rows: list[dict] = []
    for seed, v in data.items():
        if not isinstance(v, dict):
            continue
        own = v.get("seed") if isinstance(v.get("seed"), dict) else None
        related = [r for r in (v.get("related") or []) if isinstance(r, dict)][:5]
        seeds[seed] = {
            "own": ({k: own.get(k) for k in ("pc", "mobile", "total", "comp")} if own else None),
            "related_top5": [{"keyword": r.get("keyword"), "total": r.get("total"),
                              "comp": r.get("comp")} for r in related],
        }
        if own:
            own_rows.append({"keyword": own.get("keyword"), "total": own.get("total") or 0})
    own_rows.sort(key=lambda r: r["total"], reverse=True)
    return {"file": str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p),
            "is_target_day": p.stem == f"keywords_{day:%Y%m%d}",
            "seeds": seeds, "top_by_volume": own_rows[:10]}


def collect_external(day: date) -> dict | None:
    """금떵이가 모으는 조회수·클릭 수치(있으면 읽기만)."""
    p = RAW_DIR / f"{day.isoformat()}.json"
    if not p.is_file():
        return None
    try:
        return {"file": str(p), "data": json.loads(p.read_text(encoding="utf-8"))}
    except (OSError, ValueError) as e:
        return {"file": str(p), "error": f"{type(e).__name__}: {e}"}


def collect_youtube(day: date) -> dict | None:
    """scripts/youtube_raw.py 가 남긴 유튜브 3채널 원본 수치(있으면 읽기만)."""
    p = RAW_DIR / f"{day.isoformat()}_youtube.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {"file": str(p), "error": f"{type(e).__name__}: {e}"}
    channels = []
    for ch in data.get("channels") or []:
        vids = [v for v in (ch.get("videos") or []) if isinstance(v, dict)]
        top = sorted([v for v in vids if v.get("views") is not None],
                     key=lambda v: v["views"], reverse=True)[:3]
        channels.append({
            "name": ch.get("name"), "subscribers": ch.get("subscribers"),
            "total_views": ch.get("total_views"), "video_count": ch.get("video_count"),
            "videos_listed": len(vids), "videos_today": ch.get("videos_today"),
            "top_by_views": [{"title": v.get("title"), "views": v.get("views"),
                              "kind": v.get("kind"), "views_delta": v.get("views_delta")}
                             for v in top],
        })
    return {"file": str(p), "collected_at": data.get("collected_at"),
            "delta_from": data.get("delta_from"),
            "channels": channels, "errors": data.get("errors") or []}


# ------------------------------------------------------------------ 요약
def python_summary(payload: dict) -> list[str]:
    q, r, k, t = payload["queue"], payload["renders"], payload["keywords"], payload["rtk"]
    dup = r.get("duplicate_copies_skipped") or 0
    out = [f"- 렌더: 최근 {r['days_scanned']}일 {r['count_7d']}건 · 당일 {r['count_today']}건"
           + (f" (드라이브·로컬 중복 {dup}건 제외)" if dup else "")
           + (f" · 최신 {r['recent'][0]['name']} ({r['recent'][0]['mtime']})" if r["recent"] else "")]
    out.append(f"- 큐 작업: 당일 성공 {q['tasks_ok_on_day']}건 / 실패 {q['tasks_failed_on_day']}건 · "
               f"failed 폴더 당일 {q['failed_dir_on_day']}건"
               + ("" if q["found"] else " (큐 폴더를 찾지 못함)"))
    if k:
        top = ", ".join(f"{x['keyword']}({x['total']:,})" for x in k["top_by_volume"][:5])
        out.append(f"- 키워드: {k['file']} · 시드 {len(k['seeds'])}개 · 상위 {top}" if top
                   else f"- 키워드: {k['file']} · 시드 {len(k['seeds'])}개 (자체 시드 데이터 없음)")
    else:
        out.append("- 키워드: output/keywords_*.json 없음")
    out.append(f"- RTK: {'성공' if t['ok'] else '실패'}" + ("" if t["ok"] else f" ({t['error']})"))
    ext = payload.get("external_metrics")
    out.append("- 외부 지표(조회수·클릭): " + (f"{ext['file']} 포함" if ext else "없음"))
    yt = payload.get("youtube")
    if yt and yt.get("channels"):
        parts = [f"{c['name']} 구독자 {c['subscribers']}·영상 {c['videos_listed']}편" for c in yt["channels"]]
        out.append("- 유튜브: " + " / ".join(parts))
    elif yt and yt.get("error"):
        out.append(f"- 유튜브: 읽기 실패 ({yt['error']})")
    else:
        out.append("- 유튜브: data/raw/*_youtube.json 없음 — scripts/youtube_raw.py 를 먼저 돌린다")
    return out


LLM_PROMPT = """너는 영상 제작 파이프라인의 Raw Data를 요약하는 분석 보조다.
아래 JSON은 2026년 {day}에 자동 수집한 원본 수치다. 규칙:
1. JSON에 있는 숫자만 쓴다. 없는 수치를 새로 만들거나 추정하지 않는다.
2. 해석이 필요한 문장은 반드시 끝에 '후보'라고 붙인다(사실과 후보를 섞지 않는다).
3. 한국어로, 각 항목 한 줄. 전체 15줄을 넘기지 않는다.
4. 아래 네 제목만 쓴다: ## 오늘의 사실 / ## 터진 패턴 후보 / ## 막힌 패턴 후보 / ## 내일 확인할 것
5. JSON이 비었거나 실패로 표시된 항목은 '수집 실패'로만 적는다.

JSON:
{data}
"""


def ollama_generate(prompt: str, model: str, url: str) -> tuple[str | None, str | None]:
    base = {"model": model, "prompt": prompt, "stream": False,
            "options": {"temperature": 0.2, "num_predict": 900, "num_ctx": 8192}}
    last_err = None
    for extra in ({"think": False}, {}):        # think 미지원 버전이면 빼고 한 번 더
        body = dict(base)
        body.update(extra)
        req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=LLM_TIMEOUT) as res:
                j = json.load(res)
            text = (j.get("response") or "").strip()
            if text:
                return text, None
            last_err = "응답이 비어 있음"
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:300]
            last_err = f"HTTP {e.code}: {msg}"
            if e.code in (400, 404, 422) and extra:
                continue
            return None, last_err
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            return None, f"Ollama 연결 실패: {e}"
        except ValueError as e:
            return None, f"응답 JSON 해석 실패: {e}"
    return None, last_err


def strip_think(text: str) -> str:
    """qwen3 가 사고 블록을 붙였으면 걷어낸다 (태그가 없으면 그대로)."""
    close_tag = '<' + '/think' + '>'
    t = (text or "").strip()
    while close_tag in t:
        nxt = re.sub(r"(?s)^.*?" + re.escape(close_tag), "", t, count=1).strip()
        if nxt == t:
            break
        t = nxt
    return t


# ------------------------------------------------------------------ Gemini 교차 분석 (#138)
GEMINI_PROMPT = """너는 영상 제작 파이프라인의 Raw Data를 교차 분석하는 두 번째 분석가다.
아래 JSON은 2026년 {day}에 자동 수집한 원본 수치다. 규칙:
1. JSON에 있는 숫자만 쓴다. 없는 수치를 새로 만들거나 추정하지 않는다. 계산해서 만든 비율은 '계산'이라고 표시한다.
2. 해석이 필요한 문장은 반드시 끝에 '후보'라고 붙인다(사실과 후보를 섞지 않는다).
3. 한국어로, 각 항목 한 줄. 전체 18줄을 넘기지 않는다. 표를 쓰지 않는다.
4. 아래 여섯 제목만 쓴다:
   ## 오늘의 사실 / ## 터진 패턴 후보 / ## 막힌 패턴 후보 / ## 개선 포인트 / ## 내일 확인할 것 /
   ## 로컬 AI와 다른 판단
5. '## 로컬 AI와 다른 판단'에는 아래 로컬(qwen3) 요약과 비교해 결론이 갈리는 지점만 1~3줄. 같으면
   '- 로컬과 같은 판단', 로컬 요약이 '(없음)'이면 '- 로컬 요약 없음(비교 불가)'.
6. 이 JSON에는 개인정보가 없다. 없는 사람 이름·주소·연락처를 지어내지 않는다.
7. JSON이 비었거나 실패로 표시된 항목은 '수집 실패'로만 적는다.

로컬 요약(qwen3):
{local}

JSON:
{data}
"""


def load_env_lite(paths=None) -> dict:
    """studio/env.py 와 같은 .env 규칙. 실제 환경변수가 우선, 앞 파일이 우선."""
    paths = paths if paths is not None else (ROOT / "studio" / ".env", ROOT / ".env")
    out: dict[str, str] = {}
    for p in paths:
        try:
            text = Path(p).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            line = line.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue
            if line.lower().startswith("export "):
                line = line[7:].strip()
            if "=" not in line:
                continue
            k, v = (x.strip() for x in line.split("=", 1))
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            elif " #" in v:
                v = v.split(" #", 1)[0].strip()
            if k and v and k not in out:
                out[k] = v
    for k, v in out.items():
        if k not in os.environ:
            os.environ[k] = v
    return out


def gemini_key() -> str | None:
    load_env_lite()
    for name in GEMINI_KEY_NAMES:
        v = (os.environ.get(name) or "").strip()
        if v:
            return v
    return None


def mask_key(v: str | None) -> str:
    if not v:
        return "(없음)"
    return v[:4] + "****" + v[-4:] if len(v) > 8 else "****"


def gemini_models() -> tuple[str, ...]:
    load_env_lite()
    forced = [m.strip() for m in (os.environ.get("GEMINI_TEXT_MODEL") or "").split(",") if m.strip()]
    if forced:
        return tuple(dict.fromkeys(forced))
    models = list(GEMINI_DEFAULT_MODELS)
    try:
        saved = json.loads(GEMINI_STATE.read_text(encoding="utf-8")).get("model")
        if isinstance(saved, str) and saved.strip():
            models.insert(0, saved.strip())
    except (OSError, ValueError, AttributeError):
        pass
    return tuple(dict.fromkeys(models))


def remember_model(model: str) -> None:
    try:
        write_atomic(GEMINI_STATE, json.dumps(
            {"model": model, "at": datetime.now().isoformat(timespec="seconds")}) + "\n")
    except OSError:
        pass


# ---- 전송 필터: 화이트리스트 → scrub → 전송 직전 재검사
# 순서가 중요하다: 키·토큰을 먼저 지워야 그 안의 숫자가 전화번호로 잘려 남지 않는다.
SECRET_PATTERNS = (
    ("key", re.compile(r"AIza[0-9A-Za-z_\-]{20,}|AQ\.[0-9A-Za-z_\-]{20,}"), "<key>"),
    ("token", re.compile(r"sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|Bearer\s+\S+"), "<token>"),
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]{2,}"), "<email>"),
    # 'G:\내 드라이브\...' 처럼 공백이 낀 경로도 끝까지 지운다 ('https://' 는 제외)
    ("path", re.compile(r"""(?:(?<![A-Za-z])[A-Za-z]:[\\/]|/(?:home|Users)/)[^\s"']*"""
                        r"""(?:[ ][^\s"'\\/]+[\\/][^\s"']*)*"""), "<path>"),
    ("phone", re.compile(r"\+?\d{2,3}[- ]?\d{3,4}[- ]?\d{4}"), "<phone>"),
)
SECRET_NAME_RE = re.compile(r"key|token|secret|pass|계좌|주민|카드|cvc", re.I)
PATHLIKE_RE = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\|/(?:home|Users|mnt|var|tmp)/)|^[^\n\\]+(?:\\[^\n\\]+)+$")


def _basename(v):
    if not isinstance(v, str):
        return v
    return re.split(r"[\\/]", v.rstrip("\\/"))[-1]


def scrub(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            # 'keyword(s)' 는 'key' 규칙에서 뺀다 (키워드 수치는 보내야 한다)
            secret = SECRET_NAME_RE.search(re.sub(r"(?i)keywords?", "", str(k)))
            out[scrub(str(k))] = "<secret>" if secret else scrub(v)
        return out
    if isinstance(obj, (list, tuple)):
        return [scrub(v) for v in obj]
    if isinstance(obj, str):
        for _, rx, repl in SECRET_PATTERNS:
            obj = rx.sub(repl, obj)
    return obj


def secret_hit(text: str) -> str | None:
    for name, rx, _ in SECRET_PATTERNS:
        if rx.search(text or ""):
            return name
    return None


def _plain(v):
    """숫자·문자열만 재귀로 남긴다. 경로 문자열은 파일 이름만."""
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_plain(x) for x in v]
    if isinstance(v, str):
        return _basename(v) if PATHLIKE_RE.match(v) else v
    return v if isinstance(v, (int, float)) or v is None else None


def _pick(d, keys) -> dict:
    d = d if isinstance(d, dict) else {}
    return {k: d[k] for k in keys if k in d}


def _short_error(v) -> str | None:
    # 자르기 전에 지운다 (잘린 키·이메일이 패턴을 빠져나가지 않게)
    return scrub(str(v))[:200] if v else None


def gemini_payload(payload: dict) -> dict:
    """보낼 것만 새로 만든다. host·repo·notes·폴더 경로는 담지 않는다."""
    out: dict = _pick(payload, ("date", "collected_at"))
    r = payload.get("renders") or {}
    out["renders"] = _pick(r, ("days_scanned", "count_today", "count_7d", "duplicate_copies_skipped"))
    out["renders"]["recent"] = [
        {**_pick(x, ("size_mb", "mtime")), "name": _basename(x.get("name"))} for x in r.get("recent") or []]
    q = payload.get("queue") or {}
    out["queue"] = _pick(q, ("tasks_ok_on_day", "tasks_failed_on_day", "failed_dir_on_day", "done_logs_total"))
    out["queue"]["done_recent"] = [_pick(x, ("task", "ok", "code", "sec")) for x in q.get("done_recent") or []]
    k = payload.get("keywords")
    if k:
        kw = _pick(k, ("is_target_day",))
        kw["file"] = _basename(k.get("file"))
        kw["seeds"] = {
            seed: {"own": _pick(v["own"], ("pc", "mobile", "total", "comp")) if v.get("own") else None,
                   "related_top5": [_pick(x, ("keyword", "total", "comp")) for x in v.get("related_top5") or []]}
            for seed, v in (k.get("seeds") or {}).items()}
        kw["top_by_volume"] = [_pick(x, ("keyword", "total")) for x in k.get("top_by_volume") or []]
        if k.get("error"):
            kw["error"] = _short_error(k["error"])
        out["keywords"] = kw
    else:
        out["keywords"] = None
    t = payload.get("rtk") or {}
    out["rtk"] = {"ok": t.get("ok"), "error": _short_error(t.get("error"))}
    out["external_metrics"] = _plain(payload.get("external_metrics"))
    y = payload.get("youtube")
    if y:
        yt = {"channels": [
            {**_pick(c, ("name", "subscribers", "total_views", "video_count", "videos_listed", "videos_today")),
             "top_by_views": [_pick(v, ("title", "views", "kind", "views_delta"))
                              for v in c.get("top_by_views") or []]}
            for c in y.get("channels") or []],
            "errors": [_short_error(e) for e in y.get("errors") or []]}
        if y.get("error"):
            yt["error"] = _short_error(y["error"])
        out["youtube"] = yt
    else:
        out["youtube"] = None
    return out


# ---- 호출 (키는 헤더로만 보낸다)
def _redact(text: str, api_key: str) -> str:
    return text.replace(api_key, mask_key(api_key)) if api_key else text


def _retry_delay(body: str) -> float | None:
    try:
        for d in json.loads(body).get("error", {}).get("details") or []:
            m = re.match(r"([\d.]+)s", str(d.get("retryDelay") or ""))
            if m:
                return float(m.group(1))
    except (ValueError, AttributeError):
        pass
    return None


def _parse_gemini(j: dict) -> tuple[str | None, str | None]:
    block = (j.get("promptFeedback") or {}).get("blockReason")
    if block:
        return None, f"차단됨: {block}"
    cand = (j.get("candidates") or [{}])[0]
    parts = (cand.get("content") or {}).get("parts") or []
    text = "".join(p.get("text") or "" for p in parts if not p.get("thought")).strip()
    if cand.get("finishReason") == "MAX_TOKENS":
        return text or None, "응답이 잘림(MAX_TOKENS)"
    return (text, None) if text else (None, "응답이 비어 있음")


def gemini_generate(prompt: str, api_key: str, models=None) -> tuple[str | None, str | None, str | None]:
    """(본문, 오류, 모델). 429 는 짧은 retryDelay 일 때만 1회 다시 시도한다."""
    models = tuple(models or gemini_models())[:3]
    last_err, model = "사용할 모델이 없음", None
    for model in models:
        use_thinking, waited = True, False
        while True:
            config: dict = {"temperature": 0.2, "maxOutputTokens": 2048}
            if use_thinking:
                config["thinkingConfig"] = {"thinkingBudget": 0}
            req = urllib.request.Request(
                GEMINI_API.format(model=model),
                data=json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                                 "generationConfig": config}).encode("utf-8"),
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key})
            try:
                with _urlopen(req, timeout=GEMINI_TIMEOUT) as res:
                    text, err = _parse_gemini(json.load(res))
            except urllib.error.HTTPError as e:
                body = _redact(e.read().decode("utf-8", "replace"), api_key)
                short = " ".join(body[:300].split())
                last_err = f"HTTP {e.code}: {short}"
                if e.code == 400 and use_thinking and "thinking" in body.lower():
                    use_thinking = False
                    log(f"Gemini {model}: thinkingConfig 거절(HTTP 400) → 빼고 1회 재시도")
                    continue
                if e.code == 404 or (e.code == 400 and "model" in body.lower()):
                    log(f"Gemini 모델 건너뜀: {model} — {last_err}")
                    break                       # 다음 모델
                if e.code == 429:
                    delay = _retry_delay(body)
                    if not waited and delay is not None and delay <= GEMINI_MAX_WAIT and "PerDay" not in body:
                        waited = True
                        time.sleep(delay)
                        continue
                return None, last_err, model
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                return None, _redact(f"연결 실패: {e}", api_key), model
            except (ValueError, AttributeError, TypeError) as e:
                return None, _redact(f"응답 해석 실패: {e}", api_key), model
            if text:
                remember_model(model)
                log(f"Gemini 분석 완료: {model}")
            return text, err, model
    return None, last_err, model


def gemini_probe(api_key: str) -> tuple[list[str], str | None]:
    """생성 호출 없이 모델 목록만 본다."""
    req = urllib.request.Request(GEMINI_LIST_API, headers={"x-goog-api-key": api_key})
    try:
        with _urlopen(req, timeout=GEMINI_TIMEOUT) as res:
            j = json.load(res)
    except urllib.error.HTTPError as e:
        body = _redact(e.read().decode("utf-8", "replace"), api_key)
        return [], f"HTTP {e.code}: {' '.join(body[:300].split())}"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        return [], _redact(f"연결 실패: {e}", api_key)
    names = []
    for m in j.get("models") or []:
        name = str(m.get("name") or "").removeprefix("models/")
        if ("generateContent" in (m.get("supportedGenerationMethods") or []) and "flash" in name
                and not any(x in name for x in ("tts", "image", "embed", "live", "native-audio"))):
            names.append(name)
    return names, None


def run_gemini(payload: dict, local_text: str | None, forced_model: str | None = None) -> dict:
    """어떤 실패도 예외로 올리지 않는다 (로컬 요약 저장이 우선)."""
    result = {"model": None, "text": None, "error": None, "skipped": None, "pool": ""}
    api_key = None
    try:
        api_key = gemini_key()
        if not api_key:
            print(GEMINI_NO_KEY, flush=True)
            result["skipped"] = GEMINI_NO_KEY
            return result
        data = json.dumps(scrub(gemini_payload(payload)), ensure_ascii=False)[:12000]
        local = scrub(strip_think(local_text))[:12000] if local_text else "(없음)"
        prompt = GEMINI_PROMPT.format(day=payload["date"], local=local, data=data)
        hit = secret_hit(prompt) or ("key" if api_key in prompt else None)
        if hit:
            log(f"민감정보 패턴 감지({hit}) → Gemini 전송 중단")
            result["skipped"] = f"건너뜀: 민감정보 패턴 감지({hit})"
            return result
        result["pool"] = data
        models = (forced_model,) if forced_model else gemini_models()
        log(f"Gemini 교차 분석 요청: {models[0]}")
        result["text"], result["error"], result["model"] = gemini_generate(prompt, api_key, models)
        if result["error"]:
            log(f"Gemini 메모: {result['error']}")
    except Exception as e:  # noqa: BLE001
        result["error"] = _redact(f"{type(e).__name__}: {e}", api_key or "")
        log(f"Gemini 건너뜀: {result['error']}")
    return result


# ---- 두 모델 수치 대조
NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str | None) -> set[str]:
    nums = (m.rstrip(",").replace(",", "") for m in NUM_RE.findall(text or ""))
    return {n.rstrip("0").rstrip(".") if "." in n else n for n in nums}     # 1144.0 == 1144


def unverified_numbers(text: str | None, pool_text: str) -> list[str]:
    extra = numbers_in(text) - numbers_in(pool_text)
    extra = [n for n in extra if not re.fullmatch(r"(?:19|20)\d\d", n)]
    return sorted(extra, key=lambda n: (-len(n), n))[:12]


def gemini_sections(payload: dict, llm_text: str | None, gemini: dict) -> list[str]:
    text, model = gemini.get("text"), gemini.get("model")
    out = ["## Gemini 교차 분석" + (f" ({model})" if model else ""), ""]
    if text:
        out.append(re.sub(r"(?m)^##\s+", "### ", strip_think(text)))
        if gemini.get("error"):
            out += ["", f"- 메모: {gemini['error']}"]
    elif gemini.get("skipped") == GEMINI_NO_KEY:
        out.append(f"- {GEMINI_NO_KEY}")
    else:
        reason = gemini.get("skipped") or f"건너뜀: {gemini.get('error') or '알 수 없음'}"
        out.append(f"- {reason}")
    out += ["", "## 두 모델 시각 비교 (Python)", ""]
    if not text:
        return out + ["- Gemini 섹션 없음 → 비교 생략", ""]

    def tally(name: str, body: str | None) -> str:
        if not body:
            return f"{name} 요약 없음"
        nums = unverified_numbers(strip_think(body), gemini.get("pool") or "")
        return f"{name} 무근거 {len(nums)}개" + (f" ({', '.join(nums)})" if nums else "")

    return out + [f"- 수치 대조(참고): {tally(payload['model'], llm_text)} / {tally(model, text)}",
                  "- 무근거 = 두 모델이 쓴 수치 중 전송 JSON 에 없는 값. 계산·비율·연도도 걸릴 수 있으니 참고용.", ""]


def build_markdown(payload: dict, llm_text: str | None, llm_error: str | None,
                   gemini: dict | None = None) -> str:
    engine = f"{payload['model']} (로컬 Ollama)" if llm_text else "Python 요약만 (LLM 미사용)"
    if gemini and gemini.get("text"):
        engine = (engine if llm_text else "Python 요약") + f" + {gemini['model']} (Gemini 교차)"
    head = [f"# {payload['date']} Raw Data 1차 요약", "",
            f"- 원본: `data/raw/{payload['date']}_local.json`",
            f"- 수집: {payload['collected_at']} · 요약 엔진: {engine}"]
    if llm_error:
        head.append(f"- LLM 메모: {llm_error}")
    body = []
    if llm_text:
        body = ["## 1차 분석 (" + payload["model"] + ")", "", re.sub(r"(?m)^##\s+", "### ", strip_think(llm_text)),
                ""]
    if gemini:
        body += gemini_sections(payload, llm_text, gemini)
    body += ["## 원본 수치 요약 (Python)", ""] + python_summary(payload)
    if payload.get("notes"):
        body += ["", "## 수집 메모", ""] + [f"- {n}" for n in payload["notes"]]
    return "\n".join(head + [""] + body) + "\n"


# ------------------------------------------------------------------ 저장
def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description="Raw Data 적재 + 로컬 qwen3 1차 요약 (#124)")
    ap.add_argument("--date", default=date.today().isoformat(), help="YYYY-MM-DD (기본 오늘)")
    ap.add_argument("--queue", default=None, help="shorts-queue 경로 (기본 자동 탐색)")
    ap.add_argument("--dry-run", action="store_true", help="파일 쓰기·LLM 호출 없이 결과만 출력")
    ap.add_argument("--no-llm", action="store_true", help="Ollama 호출 없이 Python 요약만")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--ollama-url", default=DEFAULT_OLLAMA)
    ap.add_argument("--no-gemini", action="store_true", help="Gemini 교차 분석 생략(레거시 동작과 동일)")
    ap.add_argument("--gemini-model", default=None, help="모델 1개 강제(예: gemini-2.5-flash)")
    ap.add_argument("--gemini-probe", action="store_true", help="키 존재·사용 가능한 텍스트 모델만 확인(생성 호출 없음)")
    a = ap.parse_args()
    if a.gemini_probe:
        api_key = gemini_key()
        if not api_key:
            print(GEMINI_NO_KEY)
            return 1
        print(f"GEMINI_API_KEY 있음 {mask_key(api_key)}")
        names, err = gemini_probe(api_key)
        if err:
            print(f"모델 목록 실패: {err}")
            return 1
        print("\n".join(names) or "(사용 가능한 텍스트 모델 없음)")
        return 0
    try:
        day = date.fromisoformat(a.date)
    except ValueError:
        print(f"날짜 형식 오류: {a.date} (YYYY-MM-DD)", file=sys.stderr)
        return 2

    queue = find_queue(a.queue)
    log(f"수집 시작: {day} · 큐 {queue or '(찾지 못함)'}")
    payload: dict = {
        "schema": 1, "date": day.isoformat(),
        "collected_at": datetime.now().isoformat(timespec="seconds"),
        "host": os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or "",
        "repo": collect_repo(), "rtk": collect_rtk(),
        "renders": collect_renders(queue, day), "queue": collect_queue(queue, day),
        "keywords": collect_keywords(day), "external_metrics": collect_external(day),
        "youtube": collect_youtube(day),
        "notes": [], "model": a.model,
    }
    if not payload["queue"]["found"]:
        payload["notes"].append("shorts-queue 폴더를 찾지 못해 큐 집계는 0으로 기록")
    if payload["keywords"] is None:
        payload["notes"].append("output/keywords_*.json 없음 — sa_keywords.py 를 아직 안 돌린 상태")
    if payload["youtube"] is None:
        payload["notes"].append("data/raw/*_youtube.json 없음 — scripts/youtube_raw.py 를 아직 안 돌린 상태")
    log(f"렌더 7일 {payload['renders']['count_7d']}건 · 큐 성공 {payload['queue']['tasks_ok_on_day']} / "
        f"실패 {payload['queue']['tasks_failed_on_day']} · RTK {'ok' if payload['rtk']['ok'] else 'fail'}")

    llm_text, llm_error = None, None
    if a.dry_run or a.no_llm:
        llm_error = "dry-run" if a.dry_run else "no-llm 지정"
    else:
        prompt = LLM_PROMPT.format(day=day.isoformat(),
                                   data=json.dumps({k: payload[k] for k in
                                                    ("renders", "queue", "keywords", "rtk", "external_metrics", "youtube")},
                                                   ensure_ascii=False)[:12000])
        log(f"로컬 요약 요청: {a.model}")
        llm_text, llm_error = ollama_generate(prompt, a.model, a.ollama_url)
        llm_text = strip_think(llm_text) if llm_text else None
        if llm_error:
            log(f"LLM 건너뜀: {llm_error} → Python 요약만 저장")

    raw_path = RAW_DIR / f"{day.isoformat()}_local.json"
    brief_path = BRIEF_DIR / f"{day.isoformat()}.md"
    raw_text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    gemini = None
    if not a.no_gemini:
        if a.dry_run:
            print("dry-run → Gemini 호출 생략", flush=True)
        else:
            gemini = run_gemini(payload, llm_text, a.gemini_model)
    md_text = build_markdown(payload, llm_text, llm_error, gemini)

    if a.dry_run:
        log("dry-run: 파일을 쓰지 않습니다")
        print(json.dumps({k: payload[k] for k in ("date", "renders", "queue")}, ensure_ascii=False)[:1500])
        print("---- 요약 미리보기 ----")
        print(md_text[:1200])
        return 0

    try:
        write_atomic(raw_path, raw_text)
        write_atomic(brief_path, md_text)
    except OSError as e:
        print(f"저장 실패: {e}", file=sys.stderr)
        return 1
    log(f"저장: {raw_path}\n저장: {brief_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
