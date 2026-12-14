"""대본 자연스러움 검수 — 어미 반복·비율, 질문·구어체·반전 유무, 문장 길이 리듬 (작업 지시서 #298, 규칙 STANDARDS.md §16).

표준 라이브러리만. 공개 함수는 어떤 입력에서도 예외를 밖으로 던지지 않는다(렌더·발행을 막지 않는다).
  analyze() 규칙 검사(0원) / check() = analyze + (선택) 로컬 Ollama 1차 감수 / natural_errors() 생성기 재생성용 오류 문장

  python -m studio.script_naturalness --script work/stats_06_jp_rates/script.json [--profile longform] [--llm] [--json] [--strict]
  python -m studio.script_naturalness --text "문장1. 문장2."
종료코드: 0 pass/warn, 6 fail, 5 입력 해석 실패, 4 파일 없음.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SCHEMA = "script_natural_v1"
NEWS_LIMIT = 0.5          # ~니다 계열 허용 비율
RUN_LIMIT = 2             # 이 개수 이상 연속이면 위반
PROFILES = ("shorts", "trailer", "longform")

OLLAMA = "http://127.0.0.1:11434"
LLM_MODEL_DEFAULT = "gemma4:12b"           # OLLAMA_AUDIT_MODEL 로 덮어쓰기
LLM_TIMEOUT = 25                            # 초. 넘으면 skipped

NEWS_RE = re.compile(r"(니다|니까)\s*[.!?…]?$")
PLAIN_RE = re.compile(r"(?<!니)다\s*[.!?…]?$")
SPOKEN_RE = re.compile(r"거든요|셈이죠|더라고요|잖아요|는데요|네요|죠[.!?…]?$|요[.!?…]?$")
TURN_RE = re.compile(r"근데|그런데|하지만|반대로|오히려|진짜 문제|그때|정작")
Q_TAIL_RE = re.compile(r"(까요|나요|가요)\s*[.!?…]?$")
FORMAL_Q_RE = re.compile(r"(니까|습니까)\s*\?")
_END_SPLIT_RE = re.compile(r"(?<=니다)\s+|(?<=니까)\s+|(?<=세요)\s+|(?<=어요)\s+|(?<=아요)\s+|(?<=해요)\s+|(?<=예요)\s+"
                           r"|(?<=거든요)\s+|(?<=죠)\s+|(?<=까요)\s+")
_TRIM_RE = re.compile(r"""[\s"'”’)\]」』]+$""")

_PENALTY = {"news_max_run": -3.0, "news_ratio": -3.0, "news_ratio_mid": -1.0, "plain_da": -1.0, "no_question": -1.0,
            "no_turn": -1.0, "monotone": -0.5, "no_hook": -0.5, "formal_question": -0.5, "unreadable": 0.0}


def log(msg: str) -> None:
    print(msg, flush=True)


# ------------------------------------------------------------------ 입력 해석
def split_sentences(text: str) -> list[str]:
    """문장부호·줄바꿈으로 자르고, 부호 없는 긴 덩어리는 어미 뒤 공백에서 한 번 더 자른다."""
    out: list[str] = []
    try:
        for line in str(text or "").replace("\r", "\n").split("\n"):
            for chunk in re.split(r"(?<=[.!?…])\s+", line.strip()):
                chunk = chunk.strip()
                if not chunk:
                    continue
                out += [p.strip() for p in _END_SPLIT_RE.split(chunk) if p and p.strip()]
    except Exception:
        return []
    return out


def _from_list(items) -> list[str]:
    out = []
    for it in items:
        if isinstance(it, str):
            if it.strip():
                out.append(it.strip())
        elif isinstance(it, (list, tuple)) and it and isinstance(it[0], str):
            if it[0].strip():
                out.append(it[0].strip())
    return out


def _extract(script) -> tuple[list[str], list[str]]:
    """(문장 목록, hook 목록). 해석 못 하면 ([], [])."""
    if isinstance(script, str):
        return split_sentences(script), []
    if isinstance(script, (list, tuple)):
        return _from_list(script), []
    if isinstance(script, dict):
        hook: list[str] = []
        for scope in (script.get("payload") if isinstance(script.get("payload"), dict) else None, script):
            if not isinstance(scope, dict):
                continue
            if not hook and isinstance(scope.get("hook"), list):
                hook = [h for h in scope["hook"] if isinstance(h, str)]
            beats = scope.get("beats")
            if isinstance(beats, list) and beats:
                return _from_list(beats), hook
            sc = scope.get("script")
            if isinstance(sc, str) and sc.strip():
                return split_sentences(sc), hook
            if isinstance(sc, list) and sc:
                return _from_list(sc), hook
            chs = scope.get("chapters")
            if isinstance(chs, list) and chs:
                sents: list[str] = []
                for c in chs:
                    if isinstance(c, dict):
                        sents += split_sentences(c.get("narration") or c.get("text") or "")
                if sents:
                    return sents, hook
            nar = scope.get("narration")
            if isinstance(nar, str) and nar.strip():
                return split_sentences(nar), hook
    return [], []


# ------------------------------------------------------------------ 규칙 검사
def _core(s: str) -> str:
    return _TRIM_RE.sub("", s)


def _is_question(s: str) -> bool:
    c = _core(s)
    return c.endswith("?") or bool(Q_TAIL_RE.search(c))


def _runs(flags: list[bool]) -> list[list[int]]:
    runs, cur = [], []
    for i, f in enumerate(flags, 1):
        if f:
            cur.append(i)
        else:
            if cur:
                runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return runs


def _level(code: str) -> str:
    return "fail" if code in ("news_max_run", "news_ratio") else "warn"


def analyze(script, *, profile: str = "shorts") -> dict:
    """규칙 검사(순수 함수). 예외 없음."""
    profile = profile if profile in PROFILES else "shorts"
    base = {"schema": SCHEMA, "profile": profile, "verdict": "pass", "score": 10.0,
            "metrics": {"sentences": 0, "news": 0, "news_ratio": 0.0, "news_max_run": 0, "questions": 0, "spoken": 0,
                        "plain": 0, "turn": 0, "len_mean": 0.0, "len_sd": 0.0, "has_hook_number": False},
            "issues": []}
    try:
        sents, hook = _extract(script)
        if not sents:
            base["verdict"] = "warn"
            base["issues"].append({"code": "unreadable", "level": "warn", "detail": "대본에서 문장을 찾지 못했습니다", "sentences": []})
            return base
        cores = [_core(s) for s in sents]
        n = len(sents)
        news = [bool(NEWS_RE.search(c)) for c in cores]
        plain = [bool(PLAIN_RE.search(c)) and not nw for c, nw in zip(cores, news)]
        quest = [_is_question(s) for s in sents]
        spoken = [bool(SPOKEN_RE.search(c)) for c in cores]
        turn = [bool(TURN_RE.search(s)) for s in sents]
        lens = [len(re.sub(r"\s", "", s)) for s in sents]
        runs = _runs(news)
        max_run = max((len(r) for r in runs), default=0)
        n_news = sum(news)
        ratio = n_news / n
        sd = statistics.pstdev(lens) if n > 1 else 0.0
        first = sents[0] if sents else ""
        hook_pool = [first] + hook
        has_num = any(re.search(r"\d", h) for h in hook_pool)
        has_hook = has_num or any(_is_question(h) or TURN_RE.search(h) for h in hook_pool)
        m = {"sentences": n, "news": n_news, "news_ratio": round(ratio, 3), "news_max_run": max_run,
             "questions": sum(quest), "spoken": sum(spoken), "plain": sum(plain), "turn": sum(turn),
             "len_mean": round(statistics.mean(lens), 1), "len_sd": round(sd, 1), "has_hook_number": bool(has_num)}
        issues: list[dict] = []

        def add(code, detail, idx=None):
            issues.append({"code": code, "level": _level(code), "detail": detail, "sentences": idx or []})

        if max_run >= RUN_LIMIT:
            longest = max(runs, key=len)
            add("news_max_run", f"{longest[0]}~{longest[-1]}번 문장이 '~니다'로 연속({len(longest)}개)", longest)
        if ratio > NEWS_LIMIT:
            add("news_ratio", f"'~니다' 종결 {n_news}/{n}문장({ratio:.0%}) — 50% 이하여야 합니다", [i for i, f in enumerate(news, 1) if f])
        elif ratio > 0.30:
            add("news_ratio_mid", f"'~니다' 종결 {n_news}/{n}문장({ratio:.0%}) — 30% 안팎이 이상적입니다")
        if any(plain):
            add("plain_da", "'~다'체 문장이 있습니다", [i for i, f in enumerate(plain, 1) if f])
        if n >= 4 and not any(quest):
            add("no_question", "질문형 문장이 없습니다")
        if n >= 4 and not any(turn):
            add("no_turn", "반전 표지(그런데·반대로·오히려 등)가 없습니다")
        if n >= 4 and sd < 3.0:
            add("monotone", f"문장 길이 표준편차 {sd:.1f}자 — 로봇 리듬(3자 미만)")
        if profile != "longform" and not has_hook:
            add("no_hook", "첫 문장·hook 에 숫자·질문·반전 표지가 없습니다", [1])
        fq = [i for i, s in enumerate(sents, 1) if FORMAL_Q_RE.search(s)]
        if len(fq) >= 2:
            add("formal_question", "'~ㅂ니까?' 질문이 2개 이상입니다", fq)
        base["metrics"], base["issues"] = m, issues
        base["verdict"] = "fail" if any(i["level"] == "fail" for i in issues) else ("warn" if issues else "pass")
        base["score"] = round(max(0.0, min(10.0, 10 + sum(_PENALTY.get(i["code"], 0.0) for i in issues))), 1)
    except Exception as e:                       # 계약: 절대 raise 하지 않는다
        base["verdict"] = "warn"
        base["issues"].append({"code": "unreadable", "level": "warn", "detail": f"분석 중 오류 {type(e).__name__}", "sentences": []})
    return base


# ------------------------------------------------------------------ 로컬 LLM 1차 감수
def _llm_empty(status="skipped", reason=None, model=None, elapsed=0.0, score=None, one_line=None) -> dict:
    return {"status": status, "score": score, "one_line": one_line, "model": model,
            "elapsed_sec": round(elapsed, 2), "reason": reason}


def _default_transport(method: str, url: str, body: dict | None, timeout: float) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _parse_llm_json(text: str):
    t = (text or "").strip()
    t = re.sub(r"^```[A-Za-z]*\s*", "", t)
    t = re.sub(r"\s*```\s*$", "", t).strip()
    try:
        return json.loads(t)
    except ValueError:
        a, b = t.find("{"), t.rfind("}")
        if a != -1 and b > a:
            return json.loads(t[a:b + 1])
        raise


def _llm_prompt(sents: list[str]) -> str:
    body = "\n".join(f"{i}. {s}" for i, s in enumerate(sents[:40], 1))
    return ("다음은 한국어 경제 쇼츠 내레이션 대본이다(번호 문장). 평가 축 3개: ① 훅→원인→반전→마무리 흐름이 있는가 "
            "② 사람이 말하듯 읽히는가(보고서 낭독체가 아닌가) ③ 같은 어미·같은 길이 반복이 남았는가.\n"
            "JSON 하나만 출력: {\"score\": 0~10 숫자, \"weak\": [\"기승전결이 약한 지점\"], \"one_line\": \"고칠 점 한 줄\"}\n\n" + body)


def _llm_review(sents: list[str], model: str | None, transport) -> dict:
    t0 = time.time()
    model = model or os.environ.get("OLLAMA_AUDIT_MODEL") or LLM_MODEL_DEFAULT
    tr = transport or _default_transport
    try:
        tags = tr("GET", OLLAMA + "/api/tags", None, 4)
        names = [str(m.get("name") or "") for m in (tags.get("models") or []) if isinstance(m, dict)]
        if not (model in names or (":" not in model and any(x.startswith(model + ":") for x in names))):
            return _llm_empty("skipped", "model_not_installed", model, time.time() - t0)
        res = tr("POST", OLLAMA + "/api/generate",
                 {"model": model, "prompt": _llm_prompt(sents), "stream": False, "think": False,
                  "options": {"temperature": 0.1, "num_predict": 220}}, LLM_TIMEOUT)
    except (urllib.error.URLError, TimeoutError, OSError) as e:      # ConnectionRefusedError 는 OSError
        log(f"[natural] local skip: {type(e).__name__}")
        return _llm_empty("skipped", type(e).__name__, model, time.time() - t0)
    except Exception as e:
        return _llm_empty("error", type(e).__name__, model, time.time() - t0)
    try:
        j = _parse_llm_json(str(res.get("response") or ""))
        score = max(0.0, min(10.0, float(j["score"])))
        score = int(score) if score == int(score) else round(score, 1)
        return _llm_empty("ok", None, model, time.time() - t0, score, str(j.get("one_line") or "")[:200] or None)
    except Exception as e:
        return _llm_empty("error", "parse:" + type(e).__name__, model, time.time() - t0)


def check(script, *, profile: str = "shorts", llm: bool = False, llm_model: str | None = None, transport=None) -> dict:
    """analyze() + llm 키. 예외 없음."""
    res = analyze(script, profile=profile)
    res["llm"] = _llm_empty("skipped", "disabled")
    if llm:
        try:
            sents, _ = _extract(script)
            res["llm"] = _llm_review(sents, llm_model, transport) if sents else _llm_empty("skipped", "no_script")
        except Exception as e:
            res["llm"] = _llm_empty("error", type(e).__name__)
    return res


# ------------------------------------------------------------------ 생성기 재생성 루프용
def natural_errors(script, *, profile: str = "shorts") -> list[str]:
    """fail 등급만 한국어 오류 문장으로. pass/warn 이면 []."""
    try:
        a = analyze(script, profile=profile)
        errs = []
        n = a["metrics"]["sentences"]
        for it in a["issues"]:
            if it["level"] != "fail":
                continue
            idx = it["sentences"]
            if it["code"] == "news_max_run" and idx:
                pick = [idx[1]] + ([idx[len(idx) // 2]] if len(idx) > 3 else [])
                tip = " ".join(f"{p}번은 {t}로" for p, t in zip(pick, ("'~일까요?'", "'~거든요'")))
                errs.append(f"어미 반복: {idx[0]}~{idx[-1]}번 문장이 '~니다'로 끝납니다. {tip} 다시 쓰세요.")
            elif it["code"] == "news_ratio":
                m = a["metrics"]
                errs.append(f"어미 비율: {n}문장 중 {m['news']}문장({m['news_ratio']:.0%})이 '~니다'입니다. "
                            f"50% 이하(최대 {int(math.floor(n * NEWS_LIMIT))}문장)로 줄이세요.")
        return errs
    except Exception:
        return []


def enforce(script, *, profile: str = "shorts", llm: bool = False) -> tuple[int, dict]:
    """CLI용. 0=pass/warn, 6=fail, 5=검사 불가."""
    res = check(script, profile=profile, llm=llm)
    if res["metrics"]["sentences"] == 0:
        return 5, res
    return (6 if res["verdict"] == "fail" else 0), res


def write_report(path: Path, res: dict) -> None:
    """work/<name>/naturalness.json 원자적 기록. 실패해도 조용히."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        pass


def enabled(order: dict | None = None) -> bool:
    """렌더 단계 연결용 스위치: 환경변수 SHORTS_NATURAL=0 또는 주문서 natural_ok:false 면 끈다."""
    if (os.environ.get("SHORTS_NATURAL") or "").strip() == "0":
        return False
    return not (isinstance(order, dict) and order.get("natural_ok") is False)


def render_check(script, work: Path | None, *, profile: str = "shorts", order: dict | None = None) -> dict | None:
    """렌더 단계 연결 헬퍼: 검수 1회 + naturalness.json 기록 + 로그 1줄. 경고만, 예외 없음. 꺼져 있으면 None."""
    try:
        if not enabled(order):
            return None
        res = check(script, profile=profile)
        if work is not None:
            write_report(Path(work) / "naturalness.json", res)
        m = res["metrics"]
        log(f"[natural] {res['verdict']} {res['score']}/10 · {m['news']}/{m['sentences']} 니다 · 최대 연속 {m['news_max_run']}")
        return res
    except Exception:
        return None


# ------------------------------------------------------------------ CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="대본 자연스러움 검수(어미 반복·비율·4단 흐름)")
    ap.add_argument("--script", help=".json(주문서·script.json) 또는 .txt")
    ap.add_argument("--text")
    ap.add_argument("--profile", choices=PROFILES, default="shorts")
    ap.add_argument("--llm", action="store_true", help="로컬 Ollama 1차 감수(수동 전용)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="warn 도 종료코드 6")
    a = ap.parse_args(argv)
    if a.script:
        p = Path(a.script)
        if not p.is_file():
            log(f"파일 없음: {p.name}")
            return 4
        try:
            raw = p.read_text(encoding="utf-8-sig")
            script = json.loads(raw) if p.suffix.lower() == ".json" else raw
        except (OSError, ValueError):
            log("입력 해석 실패")
            return 5
    elif a.text is not None:
        script = a.text
    else:
        ap.error("--script 또는 --text 가 필요합니다")
    code, res = enforce(script, profile=a.profile, llm=a.llm)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        m = res["metrics"]
        log(f"verdict={res['verdict']} score={res['score']}/10 · 문장 {m['sentences']} · '~니다' {m['news']}({m['news_ratio']:.0%}) "
            f"· 최대 연속 {m['news_max_run']} · 질문 {m['questions']} · 구어체 {m['spoken']} · 반전 {m['turn']}")
        sents, _ = _extract(script)
        for it in res["issues"]:
            idx = it["sentences"][:6]
            head = " / ".join(f"{i}번 '{sents[i - 1][:20]}'" for i in idx if 0 < i <= len(sents))
            log(f"- [{it['level']}] {it['code']}: {it['detail']}" + (f" · {head}" if head else ""))
        if res["llm"]["status"] != "skipped" or a.llm:
            log(f"- llm: {res['llm']['status']} {res['llm']['score']} {res['llm']['one_line'] or res['llm']['reason'] or ''}")
    if a.strict and code == 0 and res["verdict"] == "warn":
        return 6
    return code


if __name__ == "__main__":
    sys.exit(main())
