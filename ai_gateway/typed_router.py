"""task_type 별 무료 LLM 라우터 (docs/specs/free_llm_routing.md). 스위치 USE_TYPED_ROUTER=1 일 때만 켜진다(기본 꺼짐 → 끄면 즉시 롤백).

  from ai_gateway.typed_router import route_text
  route_text("meta_gen", "제목 3개")  → {"text","provider","model","needs_escalation","error","attempts"}

단(stage): local(Ollama) | gemini(KEY_1→429→KEY_2, 키별 60초 쿨다운) | parallel(Groq→OpenRouter→NVIDIA, 45초·서킷브레이커 30분).
escalate_design·pinpoint_debug 는 모델을 부르지 않고 needs_escalation=True 만 돌려준다(클로드 자동 호출 금지).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

LOCAL_TYPES = ("log_summary", "classify", "html_fill", "tone_scrub")
GEMINI_TYPES = ("fast_extract", "json_schema", "table_draft", "meta_gen")
PARALLEL_TYPES = ("parallel_assist", "draft_alt")
ESCALATE_TYPES = ("escalate_design", "pinpoint_debug")
ROUTES = {**{t: ("local",) for t in LOCAL_TYPES}, **{t: ("gemini",) for t in GEMINI_TYPES},
          **{t: ("parallel",) for t in PARALLEL_TYPES}, **{t: () for t in ESCALATE_TYPES}}
GEMINI_MODEL = "gemini-3.5-flash-lite"
KEY_COOLDOWN = 60          # 초: 429 난 키는 이 시간 건너뜀
TIMEOUT = 45
BREAK_MIN = 30             # 서킷브레이커 분
CUT_LIMIT, FAIL_LIMIT = 2, 3
BREAKER_PATH = Path(os.environ.get("LLM_BREAKER_PATH") or r"D:\_scratch\_llm_breaker.json")


def enabled() -> bool:
    return (os.environ.get("USE_TYPED_ROUTER") or "").strip().lower() in ("1", "true", "yes", "on")


class State:
    """키 쿨다운·서킷브레이커·모델별 통계. 브레이커만 파일에 저장(재시작 복원)."""

    def __init__(self, path=None, clock=time.time):
        self.path, self.clock = (Path(path) if path else None), clock
        self.key_until: dict[str, float] = {}
        self.cuts: dict[str, int] = {}
        self.fails: dict[str, int] = {}
        self.until: dict[str, float] = {}
        self.stats: dict[str, dict] = {}
        if self.path and self.path.exists():
            try:
                self.until = {k: float(v) for k, v in json.loads(self.path.read_text(encoding="utf-8")).items()}
            except (OSError, ValueError, AttributeError):
                pass

    def _save(self):
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.until), encoding="utf-8")
        except OSError:
            pass

    def blocked(self, model: str) -> bool:
        return self.clock() < self.until.get(model, 0)

    def key_ready(self, slot: str) -> bool:
        return self.clock() >= self.key_until.get(slot, 0)

    def key_429(self, slot: str):
        self.key_until[slot] = self.clock() + KEY_COOLDOWN

    def record(self, model: str, ok: bool, secs: float, err: str | None = None, cut: bool = False) -> str | None:
        s = self.stats.setdefault(model, {"n": 0, "fail": 0, "secs": 0.0})
        s["n"] += 1
        s["secs"] += secs
        if ok and not cut:
            self.cuts[model] = self.fails[model] = 0
            return None
        s["fail"] += 1
        if cut:
            self.cuts[model] = self.cuts.get(model, 0) + 1
            self.fails[model] = 0
        else:
            self.cuts[model] = 0
            self.fails[model] = self.fails.get(model, 0) + 1
        if self.cuts.get(model, 0) >= CUT_LIMIT or self.fails.get(model, 0) >= FAIL_LIMIT:
            self.until[model] = self.clock() + BREAK_MIN * 60
            self.cuts[model] = self.fails[model] = 0
            self._save()
            return f"{model} 서킷브레이커 {BREAK_MIN}분 스킵({'MAX_TOKENS' if cut else (err or '실패')[:40]})"
        return None

    def summary(self) -> str:
        """모델별 `모델=평균초s/실패율%(n)` 1줄."""
        parts = [f"{m}={s['secs'] / s['n']:.1f}s/{100 * s['fail'] / s['n']:.0f}%({s['n']})"
                 for m, s in sorted(self.stats.items()) if s["n"]]
        return "LLM_ROUTE " + (" ".join(parts) or "(호출 없음)")


_STATE = None


def state() -> State:
    global _STATE
    if _STATE is None:
        _STATE = State(BREAKER_PATH)
    return _STATE


def _gm():
    from studio import gemini_text
    return gemini_text


def _run_local(prompt, config, transport, st, att):
    gm = _gm()
    m = gm.pick_ollama_model(None, transport=transport)
    if not m or st.blocked(f"ollama:{m}"):
        return None
    t0 = time.time()
    try:
        r = gm.ollama_chat(prompt, m, temperature=(config or {}).get("temperature", 0.2), transport=transport)
    except Exception as e:
        r = {"text": None, "error": str(e) or "로컬 실패"}
    return _finish(st, att, "ollama", r.get("model") or m, r.get("text"), r.get("error"), time.time() - t0)


def _finish(st, att, prov, model, text, err, secs):
    cut = bool(text) and (_gm()._is_cut(err))
    ok = bool(text) and not cut
    note = st.record(f"{prov}:{model}", ok, secs, err, cut)
    att.append({"provider": prov, "model": model, "ok": ok, "secs": round(secs, 2), "error": None if ok else (err or "빈 응답"), "breaker": note})
    return {"text": text, "provider": prov, "model": model} if ok else None


def _run_gemini(prompt, config, transport, st, att):
    gm = _gm()
    k1 = gm.api_key()
    k2 = (os.environ.get("GEMINI_API_KEY_2") or "").strip()
    mid = f"gemini:{GEMINI_MODEL}"
    if st.blocked(mid):
        return None
    slots = [("KEY_1", k1)] + ([("KEY_2", k2)] if k2 and k2 != k1 else [])
    for slot, key in slots:
        if not key or not st.key_ready(slot):
            continue
        t0 = time.time()
        r = gm._generate_gemini(prompt, key, (GEMINI_MODEL,), config, transport, max_calls=1)
        err = r.get("error")
        if "HTTP 429" in (err or "") and not r.get("text"):
            st.key_429(slot)
            att.append({"provider": "gemini", "model": GEMINI_MODEL, "ok": False, "key": slot, "error": "429 → 키 회전", "secs": round(time.time() - t0, 2)})
            continue
        out = _finish(st, att, "gemini", GEMINI_MODEL, r.get("text"), err, time.time() - t0)
        if out:
            out["key"] = slot
            return out
        return None
    return None


def _run_parallel(prompt, config, transport, st, att):
    gm = _gm()
    for prov, kname, url, defaults in gm.FALLBACKS:
        if prov not in ("groq", "openrouter", "nvidia"):
            continue
        key = gm.fallback_key(kname)
        if not key:
            continue
        for model in gm.fallback_models(defaults, gm.MODELS_ENV.get(prov, prov.upper() + "_MODELS")):
            mid = f"{prov}:{model}"
            if st.blocked(mid):
                att.append({"provider": prov, "model": model, "ok": False, "error": "서킷브레이커 스킵"})
                continue
            t0 = time.time()
            text, err = gm._openai_chat(url, key, prompt, model, config, transport)
            out = _finish(st, att, prov, model, text, err, time.time() - t0)
            if out:
                return out
    return None


_RUN = {"local": _run_local, "gemini": _run_gemini, "parallel": _run_parallel}


def route_text(task_type: str, prompt: str, config: dict | None = None, transport=None, st: State | None = None) -> dict:
    """작업 유형에 배정된 단만 시도한다(다른 단으로 마구 폴백하지 않음). 실패하면 text=None + error."""
    st = st or state()
    base = {"text": None, "provider": None, "model": None, "needs_escalation": False, "error": None, "attempts": [], "task_type": task_type}
    if task_type not in ROUTES:
        return {**base, "error": f"모르는 task_type: {task_type}"}
    if task_type in ESCALATE_TYPES:
        return {**base, "needs_escalation": True, "error": "클로드 판단 필요(자동 호출 안 함)"}
    for stage in ROUTES[task_type]:
        out = _RUN[stage](prompt, config, transport, st, base["attempts"])
        if out:
            return {**base, **out}
    return {**base, "error": "배정된 모델 모두 실패: " + "; ".join(str(a.get("error")) for a in base["attempts"])[:200]}


# ── 코드 검증 재시도 루프 (최대 2회 재요청, route_text 는 무변경) ──────────────
MAX_RETRIES = 2


def min_chars(n: int, label: str = "분량"):
    def v(text: str):
        c = len((text or "").strip())
        return None if c >= n else f"{label} 부족: {c}자 (최소 {n}자 필요)"
    return v


def require_sections(*names: str):
    def v(text: str):
        miss = [n for n in names if n not in (text or "")]
        return None if not miss else "필수 섹션 누락: " + ", ".join(miss)
    return v


def no_bom(text: str):
    return "BOM(\\ufeff) 포함" if (text or "").lstrip("\r\n ").startswith("﻿") or "﻿" in (text or "") else None


def route_text_validated(task_type: str, prompt: str, validators, config: dict | None = None,
                         transport=None, st: State | None = None, max_retries: int = MAX_RETRIES) -> dict:
    """route_text 결과를 validators(text→실패사유|None) 로 검사. 실패 항목만 피드백으로 붙여 최대 max_retries 회 재요청.
    반환: route_text 결과 + validated(bool)·retries(int)·violations(list)."""
    cur = prompt
    r: dict = {}
    viol: list[str] = []
    for n in range(max_retries + 1):
        r = route_text(task_type, cur, config, transport, st)
        if not r.get("text"):
            return {**r, "validated": False, "retries": n, "violations": viol}
        viol = [m for m in (v(r["text"]) for v in validators) if m]
        if not viol:
            return {**r, "validated": True, "retries": n, "violations": []}
        cur = (prompt + "\n\n[검수 실패 — 아래 항목만 고쳐서 전체를 다시 출력]\n- " + "\n- ".join(viol)
               + "\n\n[직전 출력]\n" + r["text"])
    return {**r, "validated": False, "retries": max_retries, "violations": viol}
