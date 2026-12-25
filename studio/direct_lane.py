"""직행 스크립트 레인: 허용 목록 스크립트만 venv 파이썬으로 직접 실행, 비용 0"""
import json
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "direct_lane_v1"
MAX_TEXT_BYTES = 64 * 1024
MAX_ARGS = 32
MAX_ARG_LEN = 400
TIMEOUT_DEFAULT = 1800
TIMEOUT_MIN, TIMEOUT_MAX = 30, 7200
DIRECTIVE_KEYS = ("DIRECT_SCRIPT", "DIRECT_ARGS", "DIRECT_TIMEOUT", "DIRECT_NAME")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
VENV_PY = ROOT / "studio" / ".venv" / "Scripts" / "python.exe"
VENV_PY_POSIX = ROOT / "studio" / ".venv" / "bin" / "python"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

ALLOWED_SCRIPTS: dict = {}

ALLOWED_SCRIPTS["scripts/rv_sian_html.py"] = {
    "mode": "file", "positional": 0,
    "flags": {"--workdir": "path", "--out": "path", "--url": "url",
              "--index": "bool", "--scan": "path"},
}

ALLOWED_SCRIPTS["scripts/wan22_5b_i2v.py"] = {
    "mode": "file", "positional": 0,
    "flags": {"--image": "path", "--out": "path", "--prompt": "text",
              "--seconds": "float", "--fps": "int", "--steps": "int",
              "--seed": "int", "--width": "int", "--height": "int",
              "--dry-run": "bool"},
}

ALLOWED_SCRIPTS["scripts/free_llm_sian_html.py"] = {
    "mode": "file", "positional": 0,
    "flags": {"--spec": "path", "--out": "path", "--json-out": "path",
              "--drive-dir": "path", "--no-upload": "bool", "--json-in": "path",
              "--attempts": "int", "--temperature": "float", "--max-tokens": "int"},
}

# #401: 같은 질문을 무료 제공자 여러 곳에 따로 물어 답·실패를 한 문서로 모은다(클로드 $0)
ALLOWED_SCRIPTS["scripts/free_llm_advisory.py"] = {
    "mode": "file", "positional": 0,
    "flags": {"--prompt": "path", "--out": "path", "--json-out": "path",
              "--providers": "text", "--max-tokens": "int", "--temperature": "float",
              "--drive-dir": "path", "--no-upload": "bool"},
}

# #392: shotkit 방식 시안(무료 LLM JSON → validate_shots → preview.html) 1커맨드
ALLOWED_SCRIPTS["scripts/shotkit_sian_html.py"] = {
    "mode": "file", "positional": 0,
    "flags": {"--spec": "path", "--channel": "text", "--out": "path", "--run-dir": "path",
              "--json-in": "path", "--check": "path", "--attempts": "int",
              "--temperature": "float", "--max-tokens": "int", "--rendered-at": "text",
              "--web-fonts": "bool", "--drive-dir": "path", "--keep-raw": "path",
              "--asset-kit": "path", "--strict-assets": "bool"},
}

# #406: 시안(shots.json+text-overlays.json) -> 실제 mp4 직행 조립 (Wan2.2 모션·Edge TTS·자막·효과음, 0원)
ALLOWED_SCRIPTS["scripts/sian_to_video.py"] = {
    "mode": "file", "positional": 0,
    "flags": {"--shots": "path", "--overlays": "path", "--visuals": "path", "--out-dir": "path",
              "--name": "text", "--asset-kit": "path", "--character": "text", "--real-dir": "path",
              "--motion": "text", "--max-i2v": "int", "--i2v-seconds": "float", "--i2v-hold": "float",
              "--tts": "text", "--voice": "text", "--rate": "text", "--sfx": "text", "--bgm": "path",
              "--width": "int", "--height": "int", "--fps": "int", "--font": "path",
              "--drive-dir": "path", "--no-copy-drive": "bool", "--dry-run": "bool", "--json-out": "path"},
}

ALLOWED_SCRIPTS["scripts/three3d_smoke.py"] = {
    "mode": "file", "positional": 0,
    "flags": {"--plan": "bool", "--out-dir": "path", "--drive-dir": "path",
              "--no-drive": "bool", "--allow-non-d": "bool"},
}

# #423: 3D 스튜디오 설치 — Blender 5.2.6 LTS + MPFB 2.0.18 + MakeHuman system assets(CC0)를
# D:\tools\3d-studio 에만 설치하고 1일차 스모크 S1~S5(모델 생성·리그·Rigify·GLB)를 실행한다.
ALLOWED_SCRIPTS["scripts/three3d_studio_install.py"] = {
    "mode": "file", "positional": 0,
    "flags": {"--plan": "bool"},
}
ALLOWED_SCRIPTS["scripts/collect_raw_and_brief.py"] = {
    "mode": "file", "positional": 0,
    "flags": {"--date": "date", "--queue": "path", "--dry-run": "bool",
              "--no-llm": "bool", "--model": "text", "--ollama-url": "url",
              "--no-gemini": "bool", "--gemini-model": "text",
              "--gemini-probe": "bool"},
}

# #399: 네이버 글 정리(삭제)만 허용 — 발행 플래그(--post/--publish)는 이 레인에서 쓸 수 없다.
ALLOWED_SCRIPTS["naver_blog_poster.py"] = {
    "mode": "file", "positional": 0,
    "flags": {"--delete": "text", "--expect-title": "text", "--blog-id": "text",
              "--dry-run": "bool", "--no-drive": "bool", "--headless": "bool"},
}

# #405: 리빙픽 쇼츠 유튜브 공개(+고정댓글·재생목록·AI 라벨) + 리틀리 카드 통합 퍼블리셔.
# 발행은 --approve 가 있는 주문에서만. 플래그가 없으면 계획만 — 네트워크·브라우저 0회.
ALLOWED_SCRIPTS["scripts/publish_bundle.py"] = {
    "mode": "file", "positional": 0,
    "flags": {"--video": "path", "--meta": "path", "--episode": "text", "--video-url": "url",
              "--number": "int", "--card-title": "text", "--emoji": "text", "--url": "url",
              "--price": "int", "--image": "url", "--image-file": "path", "--crf": "int",
              "--only": "text", "--approve": "bool", "--force": "bool", "--check-only": "bool",
              "--no-studio-check": "bool", "--littly-fixture": "path", "--ledger": "path",
              "--json-out": "path",
              # #416 네이버 클립 — 기본 꺼짐, `--clip` 로만
              "--clip": "bool", "--clip-spec": "path", "--clip-category1": "text",
              "--clip-category2": "text", "--clip-product": "text", "--clip-narration": "text",
              "--clip-order": "path", "--clip-cover-index": "int", "--clip-login-check": "bool"},
}

# #413: 이미 만든 *_final.mp4 를 유튜브 채널에 공개 업로드(+고정댓글·재생목록·AI 라벨)까지만 한다.
# 렌더·리틀리는 하지 않는다(publish_bundle 은 리빙픽 고정). 중복 업로드 가드는 업로더 자체 리포트가 맡는다.
ALLOWED_SCRIPTS["youtube_uploader.py"] = {
    "mode": "file", "positional": 0,
    "flags": {"--video": "path", "--meta": "path", "--script": "path", "--order": "path",
              "--episode": "text", "--channel": "text", "--visibility": "text",
              "--playlist": "text", "--ai-label": "text", "--paid-promo": "text",
              "--checks-timeout": "int", "--no-drive": "bool"},
}

ALLOWED_SCRIPTS["studio/ref_batch.py"] = {
    "mode": "module", "module": "studio.ref_batch", "positional": 0,
    "flags": {
        "--limit": "int", "--dry-run": "bool", "--min-views": "int",
        "--urls": "urls", "--days": "int", "--db": "path",
        "--db-dir": "path", "--radar-db": "path", "--out": "path",
        "--drive-dir": "path", "--no-drive": "bool", "--summary-top": "int",
        "--min-duration": "float", "--max-duration": "float",
    },
}
ALLOWED_SCRIPTS["studio/pipeline/focus_short.py"] = {
    "mode": "module", "module": "studio.pipeline.focus_short",
    "positional": 1, "positional_kind": "path",
    "flags": {"--out": "path", "--no-upload": "bool",
              "--reuse": "bool", "--clip": "bool"},
}
ALLOWED_SCRIPTS["studio/radar_batch.py"] = {
    "mode": "module", "module": "studio.radar_batch", "positional": 0,
    "flags": {
        "--keywords": "text", "--channels": "text", "--list": "bool",
        "--no-channels": "bool", "--refresh": "bool", "--dry-run": "bool",
        "--only": "text", "--max-keywords": "int", "--max-units": "int",
        "--transcripts": "int", "--force": "bool", "--selftest": "bool",
    },
}

def allowed_path_roots() -> list[Path]:
    raw = [ROOT, ROOT.parent / "cache"]
    if os.name == "nt":
        raw += [Path("G:/내 드라이브/shorts-queue"), Path("G:/My Drive/shorts-queue")]
    env = os.environ.get("SHORTS_DIRECT_LANE_ROOTS", "")
    raw += [Path(p) for p in env.split(os.pathsep) if p.strip()]
    out: list[Path] = []
    for p in raw:
        try:
            p = p.resolve()
        except OSError:
            pass
        if p not in out:
            out.append(p)
    return out


def _bad_ctrl(s: str) -> bool:
    return any(ord(c) < 32 or ord(c) == 127 for c in s)

def _check_path(v: str) -> str:
    if not v or len(v) > 400 or _bad_ctrl(v) or ".." in re.split(r"[/\\]", v):
        raise ValueError(f"경로가 올바르지 않습니다: {v!r}")
    roots = allowed_path_roots()
    target = Path(v).resolve() if (v[0] in "/\\" or re.match(r"^[A-Za-z]:[\\/]", v)) else (ROOT / v).resolve()
    for r in roots:
        try:
            target.relative_to(r)
            return v
        except ValueError:
            continue
    raise ValueError(f"경로가 허용 범위 밖입니다: {v!r}")


def _check_url(v: str) -> str:
    if not v or len(v) > 300 or re.search(r"\s", v) or _bad_ctrl(v):
        raise ValueError(f"url 이 올바르지 않습니다: {v!r}")
    u = urlsplit(v)
    if u.scheme not in ("http", "https") or not u.netloc:
        raise ValueError(f"url 이 올바르지 않습니다: {v!r}")
    return v

def _check_urls(v: str) -> str:
    """urls 검증: 1~500자, 1~10개 토큰, 각 토큰은 11자리 video id 또는 URL."""
    if not isinstance(v, str) or not (1 <= len(v) <= 500):
        raise ValueError("urls 가 올바르지 않습니다")
    tokens = [t for t in re.split(r"[,\s]+", v.strip()) if t]
    if not (1 <= len(tokens) <= 10):
        raise ValueError("urls 가 올바르지 않습니다")
    for t in tokens:
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", t):
            continue
        if _check_url(t):
            continue
        raise ValueError("urls 가 올바르지 않습니다")
    return v


def _check_text(v: str) -> str:
    """text 검증: 1~200자, 제어문자 없음."""
    if not isinstance(v, str) or not (1 <= len(v) <= 200):
        raise ValueError("text 가 올바르지 않습니다")
    if any(ord(c) < 32 or ord(c) == 127 for c in v):
        raise ValueError("text 가 올바르지 않습니다")
    return v

def _check_value(kind: str, v: str) -> str:
    """kind 별 값 검증 후 v 반환, 실패는 ValueError."""
    if kind == "int":
        if not re.fullmatch(r"\d{1,7}", v):
            raise ValueError(f"{kind} 값이 올바르지 않습니다: {v!r}")
        return v
    if kind == "float":
        if not re.fullmatch(r"\d{1,5}(\.\d{1,3})?", v):
            raise ValueError(f"{kind} 값이 올바르지 않습니다: {v!r}")
        return v
    if kind == "date":
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            raise ValueError(f"{kind} 값이 올바르지 않습니다: {v!r}")
        date.fromisoformat(v)
        return v
    if kind == "path":
        return _check_path(v)
    if kind == "url":
        return _check_url(v)
    if kind == "urls":
        return _check_urls(v)
    if kind == "text":
        return _check_text(v)
    raise ValueError("알 수 없는 종류")

def _as_text(text) -> str:
    """bytes/bytearray 는 utf-8-sig 로 디코딩, str 은 앞 BOM 만 제거, 그 외는 빈 문자열."""
    if isinstance(text, (bytes, bytearray)):
        return bytes(text).decode("utf-8-sig", "replace")
    if isinstance(text, str):
        return text[1:] if text.startswith("\ufeff") else text
    return ""

def _first_line(text: str):
    """빈 줄과 '#' 주석 줄을 건너뛴 첫 유의미한 줄을 반환, 없으면 None."""
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        return line
    return None

def is_direct_order(text) -> bool:
    """앞 8192자의 첫 유의미한 줄이 DIRECT_SCRIPT: 지시이면 True, 예외는 삼키고 False."""
    try:
        line = _first_line(_as_text(text)[:8192])
        return line is not None and bool(re.match(r"^DIRECT_SCRIPT\s*:", line))
    except Exception:
        return False

def validate_args(script: str, args) -> list[str]:
    if script not in ALLOWED_SCRIPTS:
        raise ValueError(f"허용 목록에 없습니다: {script}")
    if not isinstance(args, list):
        raise ValueError("args 는 list 여야 합니다")
    if len(args) > MAX_ARGS:
        raise ValueError(f"인자가 너무 많습니다: {len(args)} > {MAX_ARGS}")
    for item in args:
        if not isinstance(item, str):
            raise ValueError("인자는 문자열이어야 합니다")
        if not 1 <= len(item) <= MAX_ARG_LEN:
            raise ValueError(f"인자 길이가 범위 밖입니다: {item!r}")
        if any(ord(c) < 32 or ord(c) == 127 for c in item):
            raise ValueError(f"제어문자를 포함합니다: {item!r}")
    spec = ALLOWED_SCRIPTS[script]
    out: list[str] = []
    i = 0
    npos = 0
    while i < len(args):
        a = args[i]
        if a == "--": raise ValueError("-- 는 허용하지 않습니다")
        if a.startswith("-") and not a.startswith("--"):
            raise ValueError(f"허용하지 않는 인자: {a}")
        if a.startswith("--"):
            flag, eq, val = a.partition("=")
            kind = spec["flags"].get(flag)
            if kind is None:
                raise ValueError(f"허용하지 않는 인자: {flag}")
            if kind == "bool":
                if eq:
                    raise ValueError(f"{flag} 는 값을 받지 않습니다")
                out.append(flag)
            else:
                if eq:
                    value = val
                else:
                    i += 1
                    if i >= len(args):
                        raise ValueError(f"{flag} 값이 없습니다")
                    value = args[i]
                out += [flag, _check_value(kind, value)]
        else:
            npos += 1
            if npos > spec["positional"]:
                raise ValueError(f"위치 인자는 허용하지 않습니다: {a}")
            out.append(_check_value(spec["positional_kind"], a))
        i += 1
    return out

_DIRECTIVE_RE = re.compile(r"^([A-Z][A-Z0-9_]*)\s*:\s*(.*)$")


def parse_order(text) -> dict:
    s = _as_text(text)
    if len(s.encode("utf-8")) > MAX_TEXT_BYTES:
        raise ValueError("주문서가 너무 큽니다")
    lines = s.splitlines()
    i = 0
    while i < len(lines) and (not lines[i].strip() or lines[i].strip().startswith("#")):
        i += 1
    if i >= len(lines) or not re.match(r"^DIRECT_SCRIPT\s*:", lines[i]):
        raise ValueError("직행 주문서가 아닙니다: 첫 지시어는 DIRECT_SCRIPT 여야 합니다")
    d: dict = {}
    for line in lines[i:]:
        if not line.strip(): break
        m = _DIRECTIVE_RE.match(line)
        if m is None: break
        key, val = m.group(1), m.group(2).strip()
        if key not in DIRECTIVE_KEYS and key.startswith("DIRECT_"):
            raise ValueError(f"모르는 지시어: {key}")
        if key not in DIRECTIVE_KEYS: break
        if key in d: raise ValueError(f"중복 지시어: {key}")
        d[key] = val
    script = d["DIRECT_SCRIPT"].replace("\\", "/")
    while script.startswith("./"):
        script = script[2:]
    if script not in ALLOWED_SCRIPTS:
        raise ValueError(f"허용 목록에 없습니다: {script}")
    raw = d.get("DIRECT_ARGS", "[]")
    try:
        args = json.loads(raw)
    except ValueError:
        raise ValueError("DIRECT_ARGS 는 JSON 문자열 목록이어야 합니다")
    if not isinstance(args, list) or any(not isinstance(a, str) for a in args):
        raise ValueError("DIRECT_ARGS 는 JSON 문자열 목록이어야 합니다")
    args = validate_args(script, args)
    t = d.get("DIRECT_TIMEOUT")
    if t is None:
        timeout = TIMEOUT_DEFAULT
    elif re.fullmatch(r"\d{1,5}", t) and TIMEOUT_MIN <= int(t) <= TIMEOUT_MAX:
        timeout = int(t)
    else:
        raise ValueError(f"DIRECT_TIMEOUT 이 올바르지 않습니다: {t}")
    name = d.get("DIRECT_NAME", "")
    if name and NAME_RE.fullmatch(name) is None:
        raise ValueError(f"DIRECT_NAME 이 올바르지 않습니다: {name}")
    spec = ALLOWED_SCRIPTS[script]
    return {"name": name, "script": script, "args": args, "timeout": timeout, "mode": spec["mode"], "module": spec.get("module", "")}

def _to_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (bytes, bytearray)):
        return bytes(v).decode("utf-8", "replace")
    return str(v)


def venv_python() -> str:
    for cand in (VENV_PY, VENV_PY_POSIX):
        if Path(cand).exists():
            return str(cand)
    return sys.executable


def build_argv(order: dict, *, python: str | None = None) -> list[str]:
    py = python or venv_python()
    args = [str(a) for a in order.get("args", [])]
    if order.get("mode") == "module":
        return [py, "-m", str(order["module"]), *args]
    return [py, str(ROOT / order["script"]), *args]


def fixed_env() -> dict:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _fail(order: dict, error: str, rc=None, seconds: float = 0.0, out="", err="") -> dict:
    result = {"ok": False, "rc": rc, "seconds": seconds, "claude_cost": 0.0,
              "script": order["script"], "error": error}
    return {
        "ok": False, "rc": rc, "seconds": seconds, "claude_cost": 0.0,
        "script": order["script"], "args": order["args"], "error": error,
        "result": result,
        "stdout_tail": _to_text(out).splitlines()[-60:],
        "stderr_tail": _to_text(err).splitlines()[-40:],
    }


def run_order(order: dict, *, timeout: float | None = None, python: str | None = None) -> dict:
    if order.get("mode") == "file" and not (ROOT / order["script"]).is_file():
        return _fail(order, f"스크립트 파일이 없습니다: {order['script']}")
    argv = build_argv(order, python=python)
    limit = timeout or order.get("timeout") or TIMEOUT_DEFAULT
    t0 = time.monotonic()
    try:
        from studio import terminal_exec  # CREATE_NO_WINDOW·오류 분류·process_events 기록
        j = terminal_exec.run_and_judge(argv, cwd=str(ROOT), timeout_s=limit, env=fixed_env())
    except Exception:
        j = None
    if j is not None:
        if j.get("blocked"):
            return _fail(order, f"차단: {j['blocked']}", None, round(time.monotonic() - t0, 1))
        if j.get("timed_out"):
            return _fail(order, f"시간 초과({int(limit)}초)", 124,
                         round(time.monotonic() - t0, 1), j["stdout"], j["stderr"])
        if j["exit_code"] == 127 and not j["stdout"]:
            return _fail(order, f"실행 실패: {j['stderr']}", None, round(time.monotonic() - t0, 1))
        p = subprocess.CompletedProcess(argv, j["exit_code"], j["stdout"], j["stderr"])
    else:
        try:
            p = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=limit,
                               shell=False, env=fixed_env(), creationflags=NOWIN)
        except subprocess.TimeoutExpired as e:
            return _fail(order, f"시간 초과({int(limit)}초)", 124,
                         round(time.monotonic() - t0, 1), e.stdout, e.stderr)
        except OSError as e:
            return _fail(order, f"실행 실패: {e}", None, round(time.monotonic() - t0, 1))
    sec = round(time.monotonic() - t0, 1)
    rc = p.returncode
    ok = rc == 0
    result = {"ok": ok, "rc": rc, "seconds": sec, "claude_cost": 0.0,
              "script": order["script"]}
    return {
        "ok": ok, "rc": rc, "seconds": sec, "claude_cost": 0.0,
        "script": order["script"], "args": order["args"], "result": result,
        "stdout_tail": _to_text(p.stdout).splitlines()[-60:],
        "stderr_tail": _to_text(p.stderr).splitlines()[-40:],
        "error": "",
    }

def result_line(result: dict) -> str:
    return "RESULT " + json.dumps(result, ensure_ascii=False, separators=(",", ":"))


def format_report(name: str, order: dict | None, res: dict,
                  outputs: list[str] | None = None) -> str:
    L = [f"[{datetime.now():%Y-%m-%d %H:%M:%S}] task {name} (direct_script, "
         f"rc {res.get('rc')}, {float(res.get('seconds') or 0):.1f}s)",
         "---- direct_script ----",
         f"script: {res.get('script') or (order or {}).get('script', '')}",
         "args: " + json.dumps(res.get("args", []), ensure_ascii=False),
         "claude_cost: $0.00",
         f"seconds: {res.get('seconds')}"]
    if res.get("error"):
        L.append(f"error: {res['error']}")
    L += ["---- stdout tail ----", *res.get("stdout_tail", []),
          "---- stderr tail ----", *res.get("stderr_tail", []),
          "---- 출력 파일 ----", *(outputs or ["(없음)"])]
    L.append(result_line(res.get("result") or {"ok": bool(res.get("ok")),
                                               "rc": res.get("rc"),
                                               "claude_cost": 0.0}))
    return "\n".join(L) + "\n"

# end of direct_lane
