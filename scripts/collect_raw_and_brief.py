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
  python scripts/collect_raw_and_brief.py --no-llm         # Python 요약만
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


def build_markdown(payload: dict, llm_text: str | None, llm_error: str | None) -> str:
    engine = f"{payload['model']} (로컬 Ollama)" if llm_text else "Python 요약만 (LLM 미사용)"
    head = [f"# {payload['date']} Raw Data 1차 요약", "",
            f"- 원본: `data/raw/{payload['date']}_local.json`",
            f"- 수집: {payload['collected_at']} · 요약 엔진: {engine}"]
    if llm_error:
        head.append(f"- LLM 메모: {llm_error}")
    if llm_text:
        body = ["## 1차 분석 (" + payload["model"] + ")", "", re.sub(r"(?m)^##\s+", "### ", strip_think(llm_text)),
                "", "## 원본 수치 요약 (Python)", ""] + python_summary(payload)
    else:
        body = ["## 원본 수치 요약 (Python)", ""] + python_summary(payload)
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
    a = ap.parse_args()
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
    md_text = build_markdown(payload, llm_text, llm_error)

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
