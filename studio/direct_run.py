"""direct_run_*.json — 클로드 없이 워커가 파이썬만으로 영상을 만드는 직행 계약 (작업 지시서 #149).

  {"schema": "direct_run_v1", "name": "...", "job": "issue_short|product_short", "payload": {...},
   "options": {"dry_run": false, "no_upload": false, "reuse": false}}

fail-closed: 모르는 키·금지 키·제어문자·경로 탈출·길이 초과는 전부 ValueError(한 줄 이유)로 거부한다.
하위 프로세스는 리스트 argv + shell=False 로만 부르고, 사용자 문자열은 argv 에 들어가지 않는다(검증된 경로만).
새 키를 열려면 아래 화이트리스트 상수 표(ALLOWED_JOBS·JOB_KEYS·OPTION_KEYS·FORBIDDEN_KEYS)만 고친다.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# ------------------------------------------------------------------ 화이트리스트 표 (여기만 고친다)
SCHEMA = "direct_run_v1"
TOP_KEYS = frozenset({"schema", "name", "job", "payload", "options"})
ALLOWED_JOBS = ("product_short", "issue_short")
OPTION_KEYS = ("dry_run", "no_upload", "reuse")
FORBIDDEN_KEYS = frozenset({"cmd", "command", "shell", "exec", "args", "module", "script", "python", "env", "cwd", "steps"})
JOB_KEYS = {
    "issue_short": frozenset({"title", "hook", "beats", "cta", "source_badge", "facts", "meta", "bg",
                              "vtuber", "badge", "news_head", "next_teaser", "anchor", "anchor_loop", "anchor_mood",
                              "video_precheck", "strict_kpi", "pauses", "emphasis", "graph_cut", "tts_engine", "script_mode"}),
    # product_short 는 기존 주문서 키 그대로 — 키 목록은 worker.validate_order·guards 가 해석한다(None = 키 이름 형식만 검사).
    "product_short": None,
}
ALLOWED_PATH_DIRS = ("kits", "assets", "input", "work")      # ROOT 아래 (+ 큐 폴더)
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
MAX_BYTES = 64 * 1024
LIM_SENTENCE, LIM_CARD, LIM_TITLE, LIM_LINE, LIM_FREE = 300, 60, 200, 300, 5000
BEATS_MIN, BEATS_MAX = 2, 24
GRAPH_KEYS = ("beat", "title", "subtitle", "date_label", "close_label", "prev", "close", "delta", "pct", "source", "unit")
GRAPH_TEXT = {"title": 24, "subtitle": 40, "date_label": 12, "close_label": 12, "source": 60, "unit": 4}
ISSUE_DEFAULTS = {"cta": "결과 정리는 구독해서 받아보세요", "source_badge": "출처 · 숫자로 읽는 세상", "vtuber": True}
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


# ------------------------------------------------------------------ 검증 도우미
def _str(v, what: str, limit: int, *, multiline: bool = False, empty: bool = False) -> str:
    if not isinstance(v, str):
        raise ValueError(f"{what}: 문자열이어야 합니다")
    s = v.strip()
    if not s and not empty:
        raise ValueError(f"{what}: 비어 있습니다")
    if _CTRL.search(v.replace("\n", "").replace("\t", "") if multiline else v):   # strip 전 원문 검사(끝 개행도 거부)
        raise ValueError(f"{what}: NUL·개행·제어문자는 쓸 수 없습니다")
    if len(s) > limit:
        raise ValueError(f"{what}: {limit}자를 넘습니다({len(s)}자)")
    return s


def _scan_forbidden(obj, where: str = "payload") -> None:
    """중첩 포함 금지 키 + 키 이름 형식 검사."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str):
                raise ValueError(f"{where}: 키는 문자열이어야 합니다")
            if k.lower() in FORBIDDEN_KEYS:
                raise ValueError(f"{where}.{k}: 금지된 키입니다(직행 계약은 실행 지시를 받지 않음)")
            _scan_forbidden(v, f"{where}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _scan_forbidden(v, f"{where}[{i}]")


def _scan_strings(obj, where: str, limit: int) -> None:
    """product_short 용: 모든 문자열의 NUL·제어문자(개행·탭은 허용) 거부 + 길이 상한."""
    if isinstance(obj, str):
        _str(obj, where, limit, multiline=True, empty=True)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _scan_strings(v, f"{where}.{k}", limit)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _scan_strings(v, f"{where}[{i}]", limit)


def allowed_roots(queue: Path) -> list[Path]:
    return [Path(queue).resolve()] + [(ROOT / d).resolve() for d in ALLOWED_PATH_DIRS]


def safe_path(value: str, queue: Path, what: str, *, must_exist: bool = True) -> Path:
    """큐 / kits / assets / input / work 밖으로 나가는 경로를 거부한다. 상대 경로는 큐 → ROOT 순으로 찾는다."""
    s = _str(value, what, 400)
    if ".." in Path(s.replace("\\", "/")).parts:
        raise ValueError(f"{what}: '..' 로 상위 폴더를 가리킬 수 없습니다")
    roots = allowed_roots(queue)
    p = Path(s)
    cands = [p] if p.is_absolute() else [Path(queue) / p, ROOT / p]
    for c in cands:
        try:
            r = c.resolve()
        except OSError:
            continue
        if any(r == b or b in r.parents for b in roots):
            if not must_exist or r.is_file():
                return r
    if any(c.exists() for c in cands):
        raise ValueError(f"{what}: 허용 폴더(큐·kits·assets·input·work) 밖입니다")
    raise ValueError(f"{what}: 파일이 없습니다")


# ------------------------------------------------------------------ issue_short
def check_issue(p: dict, queue: Path) -> dict:
    """issue_short payload 검증 + 기본값 채우기(새 dict). name 은 다루지 않는다."""
    unknown = sorted(set(p) - JOB_KEYS["issue_short"])
    if unknown:
        raise ValueError(f"payload: 모르는 키 {unknown[0]}")
    out: dict = {}
    out["title"] = _str(p.get("title"), "title", LIM_TITLE)
    hook = p.get("hook")
    if not (isinstance(hook, list) and len(hook) == 2):
        raise ValueError("hook: 문자열 2개 목록이어야 합니다")
    out["hook"] = [_str(h, f"hook[{i}]", LIM_CARD) for i, h in enumerate(hook)]
    beats = p.get("beats")
    if not isinstance(beats, list) or not BEATS_MIN <= len(beats) <= BEATS_MAX:
        raise ValueError(f"beats: {BEATS_MIN}~{BEATS_MAX}개 목록이어야 합니다")
    nb = []
    for i, b in enumerate(beats):
        if not (isinstance(b, (list, tuple)) and len(b) == 2 and isinstance(b[1], (list, tuple)) and len(b[1]) == 3):
            raise ValueError(f"beats[{i}]: [문장, [칩, 큰 글자, 부제]] 형식이어야 합니다")
        say = _str(b[0], f"beats[{i}] 문장", LIM_SENTENCE)
        card = [_str(c, f"beats[{i}] 카드{j + 1}", LIM_CARD) for j, c in enumerate(b[1])]
        nb.append([say, card])
    out["beats"] = nb
    if p.get("tts_engine") is not None:
        if p["tts_engine"] not in ("edge_sunhi", "anchor_v2", "qwen"):
            raise ValueError("tts_engine: edge_sunhi | anchor_v2 | qwen 중 하나여야 합니다")
        out["tts_engine"] = p["tts_engine"]
    if p.get("script_mode") is not None:
        if p["script_mode"] not in ("complete", "trailer"):
            raise ValueError("script_mode: complete | trailer 중 하나여야 합니다")
        out["script_mode"] = p["script_mode"]
    out["cta"] = _str(p.get("cta", ISSUE_DEFAULTS["cta"]), "cta", LIM_CARD)
    out["source_badge"] = _str(p.get("source_badge", ISSUE_DEFAULTS["source_badge"]), "source_badge", LIM_CARD)
    facts = p.get("facts")
    if not isinstance(facts, list) or not facts:
        raise ValueError("facts: [{text, source, as_of}] 1개 이상이 필요합니다")
    nf = []
    for i, f in enumerate(facts):
        if not isinstance(f, dict) or set(f) - {"text", "source", "as_of"}:
            raise ValueError(f"facts[{i}]: text·source·as_of 만 쓸 수 있습니다")
        nf.append({k: _str(f.get(k), f"facts[{i}].{k}", LIM_LINE) for k in ("text", "source", "as_of")})
    out["facts"] = nf
    if "meta" in p:
        m = p["meta"]
        if not isinstance(m, dict) or set(m) - {"description", "pinned", "hashtags"}:
            raise ValueError("meta: description·pinned·hashtags 만 쓸 수 있습니다")
        nm: dict = {}
        if "description" in m:
            d = m["description"]
            if not isinstance(d, list):
                raise ValueError("meta.description: 문자열 목록이어야 합니다")
            nm["description"] = [_str(x, f"meta.description[{i}]", LIM_LINE) for i, x in enumerate(d)]
        if "pinned" in m:
            nm["pinned"] = _str(m["pinned"], "meta.pinned", LIM_LINE * 2)
        if "hashtags" in m:
            nm["hashtags"] = _str(m["hashtags"], "meta.hashtags", LIM_LINE)
        out["meta"] = nm
    if p.get("bg") is not None:
        out["bg"] = str(safe_path(p["bg"], queue, "bg"))
    vt = p.get("vtuber", ISSUE_DEFAULTS["vtuber"])
    if not isinstance(vt, bool):
        raise ValueError("vtuber: true/false 여야 합니다")
    out["vtuber"] = vt
    for k in ("video_precheck", "strict_kpi"):
        if k in p:
            if not isinstance(p[k], bool):
                raise ValueError(f"{k}: true/false 여야 합니다")
            out[k] = p[k]
    for k in ("badge", "news_head"):
        if p.get(k) is not None:
            out[k] = _str(p[k], k, LIM_TITLE if k == "news_head" else 12)
    if p.get("emphasis") is not None:
        em = p["emphasis"]
        if not isinstance(em, list) or len(em) > len(nb):
            raise ValueError("emphasis: beats 개수 이하 목록이어야 합니다")
        out["emphasis"] = [None if v is None else _str(v, f"emphasis[{i}]", LIM_CARD) for i, v in enumerate(em)]
    if p.get("next_teaser") is not None:
        out["next_teaser"] = _str(p["next_teaser"], "next_teaser", LIM_CARD)
    if p.get("anchor") is not None:
        if p["anchor"] not in ("none", "opening", "pip"):
            raise ValueError("anchor: none | opening | pip 중 하나여야 합니다")
        out["anchor"] = p["anchor"]
    if p.get("anchor_mood") is not None:
        if p["anchor_mood"] not in ("serious", "default"):
            raise ValueError("anchor_mood: serious | default 중 하나여야 합니다")
        out["anchor_mood"] = p["anchor_mood"]
    if p.get("pauses") is not None:
        ps = p["pauses"]
        if not isinstance(ps, dict) or set(ps) - {"sentence", "topic"}:
            raise ValueError("pauses: sentence·topic 키만 허용합니다")
        for k, v in ps.items():
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0.1 <= v <= 1.2:
                raise ValueError(f"pauses.{k}: 0.1~1.2 사이 숫자여야 합니다")
        out["pauses"] = {k: float(v) for k, v in ps.items()}
    if p.get("anchor_loop") is not None:
        out["anchor_loop"] = str(safe_path(p["anchor_loop"], queue, "anchor_loop"))
    if p.get("graph_cut") is not None:                 # #243: 3초 그래프 컷(Manim) 삽입 지정
        out["graph_cut"] = check_graph_cut(p["graph_cut"], len(nb))
    return out


def check_graph_cut(g, nbeats: int) -> dict:
    """payload.graph_cut 검증. 숫자는 graph_cut.py 게이트와 같은 규칙으로 미리 대조한다(모순은 주문 오류)."""
    if not isinstance(g, dict):
        raise ValueError("graph_cut: 객체여야 합니다")
    bad = sorted(set(g) - set(GRAPH_KEYS))
    if bad:
        raise ValueError(f"graph_cut: 모르는 키 '{bad[0]}' (허용: {', '.join(GRAPH_KEYS)})")
    out: dict = {}
    beat = g.get("beat", 1)
    if isinstance(beat, bool) or not isinstance(beat, int) or not 1 <= beat <= nbeats:
        raise ValueError(f"graph_cut.beat: 1~{nbeats} 사이 정수여야 합니다")
    out["beat"] = beat
    out["title"] = _str(g.get("title"), "graph_cut.title", GRAPH_TEXT["title"])
    for k, lim in GRAPH_TEXT.items():
        if k != "title" and g.get(k) is not None:
            out[k] = _str(g[k], f"graph_cut.{k}", lim, empty=(k == "source"))
    for k in ("prev", "close", "delta", "pct"):
        if g.get(k) is None:
            continue
        v = g[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
            raise ValueError(f"graph_cut.{k}: 숫자여야 합니다")
        out[k] = float(v)
    if "prev" not in out or "close" not in out:
        raise ValueError("graph_cut: prev·close 숫자가 필요합니다")
    if out["prev"] == 0:
        raise ValueError("graph_cut.prev: 0 은 쓸 수 없습니다")
    calc_delta = round(out["close"] - out["prev"], 2)
    calc_pct = round((out["close"] - out["prev"]) / out["prev"] * 100.0, 2)
    for k, calc, unit in (("delta", calc_delta, ""), ("pct", calc_pct, "%")):
        if k in out and abs(out[k] - calc) > 0.005:
            raise ValueError(f"graph_cut.{k}: 계산값 {calc:+.2f}{unit} 과 다릅니다({out[k]:+.2f}{unit})")
    return out


# ------------------------------------------------------------------ product_short
def check_product(p: dict, queue: Path) -> dict:
    if not p:
        raise ValueError("payload: 비어 있습니다")
    for k in p:
        if not KEY_RE.match(k):
            raise ValueError(f"payload.{k}: 키 이름 형식이 올바르지 않습니다")
    _scan_strings(p, "payload", LIM_FREE)
    out = dict(p)
    for i, r in enumerate(p.get("reference_images") or []):
        s = r.get("path") if isinstance(r, dict) else r
        if isinstance(s, str) and not re.match(r"^https?://", s):
            if ".." in Path(s.replace("\\", "/")).parts:
                raise ValueError(f"reference_images[{i}]: '..' 로 상위 폴더를 가리킬 수 없습니다")
            if Path(s).is_absolute():
                safe_path(s, queue, f"reference_images[{i}]", must_exist=False)
    return out


# ------------------------------------------------------------------ 파싱
def parse_direct_obj(d, queue: Path) -> dict:
    if not isinstance(d, dict):
        raise ValueError("최상위는 JSON 객체여야 합니다")
    unknown = sorted(set(d) - TOP_KEYS)
    if unknown:
        raise ValueError(f"최상위에 모르는 키 '{unknown[0]}' (허용: {', '.join(sorted(TOP_KEYS))})")
    if d.get("schema") != SCHEMA:
        raise ValueError(f"schema 는 '{SCHEMA}' 여야 합니다")
    name = d.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise ValueError("name 은 영문·숫자·-·_ 1~64자(첫 글자 영숫자)여야 합니다")
    job = d.get("job")
    if job not in ALLOWED_JOBS:
        raise ValueError(f"job 은 {' | '.join(ALLOWED_JOBS)} 중 하나여야 합니다")
    payload = d.get("payload")
    if not isinstance(payload, dict):
        raise ValueError("payload 는 객체여야 합니다")
    opts = d.get("options", {})
    if not isinstance(opts, dict):
        raise ValueError("options 는 객체여야 합니다")
    bad = sorted(set(opts) - set(OPTION_KEYS))
    if bad:
        raise ValueError(f"options 에 모르는 키 '{bad[0]}' (허용: {', '.join(OPTION_KEYS)})")
    for k, v in opts.items():
        if not isinstance(v, bool):
            raise ValueError(f"options.{k}: true/false 여야 합니다")
    options = {k: bool(opts.get(k, False)) for k in OPTION_KEYS}
    _scan_forbidden(payload)
    if job == "issue_short":
        payload = check_issue(payload, queue)
    else:
        payload = check_product(payload, queue)
        payload.setdefault("output_name", name)
    return {"name": name, "job": job, "payload": payload, "options": options}


def parse_direct(path: Path, queue: Path) -> dict:
    """direct_run_*.json 파일 → 정규화 dict(name, job, payload, options). 실패는 ValueError(이유 한 줄)."""
    path = Path(path)
    try:
        size = path.stat().st_size
    except OSError as e:
        raise ValueError(f"파일을 읽을 수 없습니다: {e}")
    if size > MAX_BYTES:
        raise ValueError(f"파일이 너무 큽니다(>{MAX_BYTES} bytes)")
    try:
        d = json.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError) as e:
        raise ValueError(f"JSON 을 읽을 수 없습니다: {e}")
    return parse_direct_obj(d, queue)


# ------------------------------------------------------------------ 실행
def fixed_env() -> dict:
    """환경변수는 코드가 고정한다 — payload 는 env 를 넘길 수 없다."""
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    return env


def issue_argv(order_json: Path, out_root: Path, *, vtuber: bool, dry_run: bool, reuse: bool = False) -> list[str]:
    """argv 원소 = 코드가 만든 고정 문자열 + 검증된 경로뿐 (사용자 문장은 order.json 파일 안에만 있다)."""
    argv = [sys.executable, "-m", "stats_longform.shorts_issue_json", "--order", str(order_json), "--out-root", str(out_root)]
    if reuse:
        argv.append("--reuse")
    if not vtuber:
        argv.append("--no-vtuber")
    if dry_run:
        argv.append("--dry-run")
    return argv


def _parse_output(stdout: str) -> list[str] | None:
    for line in reversed(stdout.splitlines()):
        if line.startswith("@@OUTPUT"):
            try:
                return [str(x) for x in json.loads(line[len("@@OUTPUT"):].strip())["files"]]
            except (ValueError, KeyError, TypeError):
                return None
    return None


def run_issue(name: str, payload: dict, options: dict, dry_run: bool, progress) -> dict:
    work = ROOT / "work" / f"issue_{name}"
    work.mkdir(parents=True, exist_ok=True)
    order = work / "order.json"
    order.write_text(json.dumps({**payload, "name": name}, ensure_ascii=False, indent=2), encoding="utf-8")
    argv = issue_argv(order, work, vtuber=bool(payload.get("vtuber", True)), dry_run=dry_run, reuse=options.get("reuse", False))
    progress.update(10, "issue_short 검수" if dry_run else "issue_short 렌더(음성·영상)")
    r = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", shell=False, env=fixed_env())
    lines = (r.stdout or "").splitlines() + (r.stderr or "").splitlines()
    tail = lines[-60:]
    if r.returncode != 0:
        raise RuntimeError(f"issue_short 렌더러 종료 코드 {r.returncode}\n" + "\n".join(lines[-40:]))
    found = _parse_output(r.stdout or "")
    if found is None and not dry_run:
        found = [str(p) for p in sorted((work / "shorts").glob(f"{name}_*")) if p.is_file()]
    files = []
    for f in found or []:
        p = Path(f).resolve()
        if work.resolve() in p.parents and p.is_file():
            files.append((str(p), p.name))
    return {"files": files, "result": {"returncode": r.returncode, "stdout_tail": tail, "work": str(work)}}


def run_product(name: str, payload: dict, queue: Path, fh, progress, dry_run: bool) -> dict:
    from studio import worker                       # 지연 import — worker 가 이 모듈을 import 하므로 순환 방지
    order = worker.validate_order(payload)
    use_focus = worker.use_focus_short(order)
    from ai_gateway.quality_gate import check_shorts_order
    gate = check_shorts_order(order)
    plan = {"output_name": order["output_name"], "pipeline": "focus_short" if use_focus else "runner",
            "gate_passes": bool(gate["passes"]), "gate_reasons": gate.get("reasons", []),
            "warnings": order.get("_warnings", [])}
    if dry_run:
        return {"files": [], "result": {"plan": plan, "stdout_tail": [json.dumps(plan, ensure_ascii=False)]}}
    if not worker.quality_gate_ok(queue, name, order, fh, progress):
        raise RuntimeError("1차 필터 차단: " + "; ".join(gate.get("reasons", [])[:3]))
    res = worker.run_focus_short(queue, order, fh, progress) if use_focus else worker.Runner(order, fh, progress).run()
    return {"files": [(str(src), dst) for src, dst in res.values()], "result": {"plan": plan, "stdout_tail": []}}


def _anti_ai_gate(job: str, payload: dict, fh) -> dict | None:
    """#238 대본 AI 티 게이트 — 경고 로그만. payload 불변·예외 없음·흐름 불변."""
    try:
        from ai_gateway.anti_ai_check import gate_script
        if job == "issue_short":
            beats = [b[0] for b in (payload.get("beats") or []) if isinstance(b, (list, tuple)) and b]
            parts = list(payload.get("hook") or []) + beats + [payload.get("cta") or ""]
            text, ch = " ".join(str(x) for x in parts if x), "econ_short"
        elif job == "product_short":
            text, ch = str(payload.get("narration") or payload.get("hook_text") or ""), "product_review"
        else:
            return None
        g = gate_script(text, job=job, channel=ch)
        if fh:
            print(f"[anti_ai] gate {g['verdict'] or 'skip'} score={g['score']} rules={g['rules']}", file=fh)
        return {k: g[k] for k in ("verdict", "score", "errors", "warnings", "log")}
    except Exception:
        return None


def run_direct(job: str, payload: dict, queue: Path, fh, progress, dry_run: bool = False,
               name: str | None = None, options: dict | None = None) -> dict:
    """{"files": [(원본경로, rendered 에 쓸 이름)], "result": {...}}. name 은 payload(output_name) 로도 정해진다."""
    options = options or {}
    name = name or payload.get("output_name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise ValueError("name 이 올바르지 않습니다")
    gate = _anti_ai_gate(job, payload, fh)
    if job == "issue_short":
        out = run_issue(name, payload, options, dry_run, progress)
    elif job == "product_short":
        out = run_product(name, payload, Path(queue), fh, progress, dry_run)
    else:
        raise ValueError(f"알 수 없는 job: {job}")
    if gate and isinstance(out, dict) and isinstance(out.get("result"), dict):
        out["result"]["anti_ai_gate"] = gate
    return out
