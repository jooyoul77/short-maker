"""주제 + 팩트 → issue_short direct_run_v1 주문서 JSON (Gemini 무료 API, 작업 지시서 #150).

  python scripts/generate_issue_script.py --topic "..." --facts docs/issue-script-gen/example_facts.json [--dry-run]
  python scripts/generate_issue_script.py --selftest | --probe

종료 코드: 0 성공 / 2 입력 오류(키 없음 포함) / 3 검증 실패 / 4 API 실패. 규칙: docs/issue-script-gen.md
렌더·업로드는 하지 않는다. 기본 출력은 work/gemini150/out/ (orders·드라이브·rendered 에는 쓰지 않는다).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import gemini_text as gt  # noqa: E402

WORK = ROOT / "work" / "gemini150"
OUT_DIR = WORK / "out"
SCHEMA = "direct_run_v1"
TOP_KEYS = {"schema", "name", "job", "payload", "options"}
PAYLOAD_KEYS = {"title", "hook", "beats", "cta", "source_badge", "facts", "meta", "vtuber", "badge", "news_head", "script_mode"}
SCRIPT_MODES = ("complete", "trailer")
FORBIDDEN_KEYS = {"cmd", "command", "shell", "exec", "args", "module", "script", "python", "env", "cwd", "steps"}
OPTION_KEYS = ("dry_run", "no_upload", "reuse")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
BANNED_RE = re.compile(r"보유|계좌|증권계좌|수익률 보장|원금 보장|매수하|매도하|무조건|대박|추천종목")
LIM_SENTENCE, LIM_CARD, LIM_TITLE, LIM_LINE = 300, 60, 200, 300
CARD_SOFT = (8, 12, 16)
DEFAULT_CTA = "결과 정리는 구독해서 받아보세요"
TRAILER_CTA = "전체 데이터와 해결책은 아래 관련 동영상에 있습니다"      # 29자 (유입형 trailer, #285)
TRAILER_FORBIDDEN_RE = re.compile(r"감사합니다|고맙습니다|이상입니다|마치겠습니다|구독|좋아요|다음에 만나요|다음 영상에서")
TRAILER_SEC = (28.0, 42.0)
TRAILER_BEATS = (6, 8)
TRAILER_LAST_MAX = 45
DEFAULT_BADGE = "출처 · 숫자로 읽는 세상"
MAX_CALLS = 3


class Fail(Exception):
    def __init__(self, code: int, msg: str):
        super().__init__(msg)
        self.code, self.msg = code, msg


# ------------------------------------------------------------------ 입력
def load_facts_file(path) -> list[dict]:
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        items = data["facts"]
    except (OSError, ValueError, KeyError, TypeError):
        raise Fail(2, f"facts 파일을 읽을 수 없거나 형식 오류({{\"facts\":[…]}} 필요): {p.name}")
    if not isinstance(items, list) or not items:
        raise Fail(2, "facts: 1개 이상 필요합니다")
    out = []
    for i, f in enumerate(items, 1):
        if not (isinstance(f, dict) and all(isinstance(f.get(k), str) and f[k].strip() for k in ("text", "source", "as_of"))):
            raise Fail(2, f"facts {i}번: text·source·as_of 가 모두 비어 있지 않아야 합니다")
        out.append({k: f[k].strip() for k in ("text", "source", "as_of")})
    return out


def check_topic(topic: str) -> str:
    topic = (topic or "").strip()
    if not topic or len(topic) > 80 or CTRL_RE.search(topic):
        raise Fail(2, "--topic: 1~80자 한 줄이어야 합니다(개행·제어문자 금지)")
    return topic


def load_brief(path) -> str:
    try:
        lines = Path(path).read_text(encoding="utf-8-sig", errors="replace").splitlines()[:40]
    except OSError:
        raise Fail(2, "--brief 파일을 읽을 수 없습니다")
    return "\n".join(lines)[:4000]


def make_name(topic: str, given: str | None) -> str:
    if given is not None:
        if not NAME_RE.match(given):
            raise Fail(2, "--name: 영문·숫자·-·_ 1~64자(첫 글자 영숫자)여야 합니다")
        return given
    slug = re.sub(r"[^a-z0-9]+", "_", topic.lower()).strip("_")[:30].strip("_")
    if not slug:
        slug = hashlib.md5(topic.encode("utf-8")).hexdigest()[:6]
    return f"issue_{datetime.now():%Y%m%d}_{slug}"


# ------------------------------------------------------------------ 프롬프트
TRAILER_RULES = [
    "⑨ 비트는 정확히 4단계다: 1번=훅(0~3초) / 2~4번=문제 제기·전개(3~15초, 카드가 1.5~2초마다 바뀌게 짧게) / "
    "5~6번=클라이맥스(15~30초) / 7번=유도(30~40초).",
    "⑩ 전체 30~40초(공백 제외 195~260자), 문장 20~45자, 비트 7개(6~8 허용).",
    "⑪ 결론·정답·확정 수치를 마지막에 말하지 않는다. '실제로 계산해 보니 전혀 다른 결과가 나왔습니다'처럼 예고만 한다.",
    "⑫ '감사합니다·고맙습니다·이상입니다·구독·좋아요·다음에 만나요' 금지. 마지막 비트는 관련 동영상으로 넘기는 한 문장(45자 이하).",
    "⑬ 클라이맥스 카드 큰 글자는 수치를 가린 표기('결과는?', '○○○')를 쓴다. 숫자는 규칙①의 facts 값만 쓴다.",
]
TRAILER_NATURAL_NOTE = "※ 유입형은 ⑭~⑯의 어미 규칙을 그대로 따르되, 반전·질문은 클라이맥스 예고 문장에서 쓴다(정답·확정 수치는 여전히 말하지 않는다)."
NATURAL_RULES = [
    "⑭ 문장 끝을 '~습니다·~입니다·~됩니다'로 끝내지 않는다. 같은 어미를 두 문장 연속 쓰지 않고, 전체 비트의 절반을 넘기지 않는다(7비트면 최대 3개, 8비트면 최대 4개).",
    "⑮ 질문 1개('~일까요?'), 구어체 설명 2개('~거든요'·'~셈이죠'·'~더라고요'), 반전 1개('그런데 진짜 문제는'·'그런데 여기서 반대로 갑니다')를 넣는다. 문장 길이는 10~30자로 섞는다.",
    "⑯ 4단은 ① 충격 훅(1~2번) → ② 원인(3~4번) → ③ 반전(5~6번) → ④ 내 지갑 연결·유도(마지막) 순서다. 반전 비트에는 '그런데'로 시작하는 문장을 하나 둔다.",
]


def build_prompt(topic: str, facts: list[dict], name: str, beats: int, brief: str = "",
                 cta: str = DEFAULT_CTA, badge_src: str = DEFAULT_BADGE, vtuber: bool = True,
                 badge: str | None = None, mode: str = "complete") -> str:
    trailer = mode == "trailer"
    facts_json = json.dumps({"facts": facts}, ensure_ascii=False, indent=2)
    example = {"schema": SCHEMA, "name": name, "job": "issue_short",
               "payload": {"title": "…", "hook": ["…", "…"],
                           "beats": [["말할 문장", ["칩", "큰 글자", "부제"]]],
                           "cta": cta, "source_badge": badge_src, "facts": "(위 facts 를 글자 그대로 복사)",
                           "meta": {"description": ["…", "…"], "pinned": "…", "hashtags": "#… #…"},
                           "vtuber": vtuber, **({"badge": badge} if badge else {}), "news_head": "…"},
               "options": {"dry_run": False, "no_upload": False, "reuse": False}}
    parts = [
        "너는 한국어 경제·생활 이슈 쇼츠(세로 영상) 대본 작가다. 아래 주제와 근거(facts)로 쇼츠 주문서 JSON 하나를 만든다.",
        f"주제: {topic}",
        "근거(facts):\n" + facts_json,
        "규칙:",
        "① 숫자는 facts[].text 에 적힌 값만 쓴다. facts 에 없는 숫자·비율·금액·날짜는 연도를 포함해 쓰지 않는다. 이 밖의 수치는 쓰지 말라.",
        "② 개인 보유 종목·계좌·증권사 계좌번호·수익률·개인 자산 언급 금지. 특정 상품 매수·매도 권유 금지.",
        "③ 세무·투자 단정 금지. 마지막 비트나 meta.pinned 에 '기준일·출처 기준이며 자문이 아님' 취지를 1회 넣는다.",
        (f"④ 존댓말, 짧은 문장(25~45자). 비트 {beats}개(6~10개 범위), 전체 50~70초 분량." if not trailer else
         f"④ 존댓말, 짧은 문장. 비트 {beats}개(6~8개 범위). 분량은 ⑩ 을 따른다."),
        "⑤ 비트마다 카드 [칩 8자 이하, 큰 글자 12자 이하(숫자 1개까지), 부제 16자 이하].",
        "⑥ 영어 금지(facts 에 있는 IRP·FOMC 같은 고유명사만 예외). 이모지·말줄임표·물음표 도배 금지.",
        "⑦ 클릭베이트·공포 조장('지금 안 하면 큰일') 금지. 순서는 사실 → 왜 중요한가 → 무엇을 하면 되는가.",
        "⑧ 출력은 아래 스키마의 JSON 객체 하나뿐. 코드펜스·설명·주석 금지. hook 은 정확히 2개. title 은 200자 이하.",
        f"name 은 반드시 '{name}' 로 쓴다.",
        "스키마 예시:\n" + json.dumps(example, ensure_ascii=False, indent=2),
    ]
    if trailer:
        parts[-1:-1] = TRAILER_RULES      # 스키마 예시 앞에 ⑨~⑬
    parts[-1:-1] = NATURAL_RULES + ([TRAILER_NATURAL_NOTE] if trailer else [])      # 스키마 예시 앞에 ⑭~⑯ (#298)
    if brief:
        parts.append("배경 메모(참고 문맥일 뿐, 이 메모의 숫자는 절대 쓰지 말고 facts 의 숫자만 쓴다):\n" + brief)
    return "\n\n".join(parts)


# ------------------------------------------------------------------ 응답 파싱·검증
def parse_response(text: str):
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


def _scan_forbidden(obj, where="payload"):
    bad = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_KEYS:
                bad.append(f"{where}.{k}: 금지된 키")
            bad += _scan_forbidden(v, f"{where}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            bad += _scan_forbidden(v, f"{where}[{i}]")
    return bad


def _s(v, what, limit, errs) -> str:
    if not isinstance(v, str) or not v.strip():
        errs.append(f"{what}: 비어 있지 않은 문자열이어야 합니다")
        return ""
    if CTRL_RE.search(v):
        errs.append(f"{what}: 개행·제어문자 금지")
    if len(v.strip()) > limit:
        errs.append(f"{what}: {limit}자 초과({len(v.strip())}자)")
    return v.strip()


def schema_errors(d) -> list[str]:
    """자체 스키마 검증(149 문서의 상수 표를 옮긴 것)."""
    errs: list[str] = []
    if not isinstance(d, dict):
        return ["최상위는 JSON 객체여야 합니다"]
    for k in sorted(set(d) - TOP_KEYS):
        errs.append(f"최상위에 모르는 키 '{k}'")
    if d.get("schema") != SCHEMA:
        errs.append(f"schema 는 '{SCHEMA}' 여야 합니다")
    if not isinstance(d.get("name"), str) or not NAME_RE.match(d["name"]):
        errs.append("name: 영문·숫자·-·_ 1~64자(첫 글자 영숫자)여야 합니다")
    if d.get("job") != "issue_short":
        errs.append("job 은 issue_short 여야 합니다")
    p = d.get("payload")
    if not isinstance(p, dict):
        return errs + ["payload 는 객체여야 합니다"]
    errs += _scan_forbidden(p)
    for k in sorted(set(p) - PAYLOAD_KEYS):
        errs.append(f"payload: 모르는 키 '{k}'")
    _s(p.get("title"), "title", LIM_TITLE, errs)
    hook = p.get("hook")
    if not (isinstance(hook, list) and len(hook) == 2):
        errs.append("hook: 정확히 2개여야 합니다")
    else:
        for i, h in enumerate(hook):
            _s(h, f"hook[{i}]", LIM_CARD, errs)
    beats = p.get("beats")
    if not isinstance(beats, list) or not 6 <= len(beats) <= 10:
        errs.append(f"beats: 6~10개여야 합니다(현재 {len(beats) if isinstance(beats, list) else '목록 아님'})")
    else:
        for i, b in enumerate(beats, 1):
            if not (isinstance(b, list) and len(b) == 2 and isinstance(b[1], list) and len(b[1]) == 3):
                errs.append(f"beats[{i}]: [문장, [칩, 큰 글자, 부제]] 형식(카드 원소 3개)이어야 합니다")
                continue
            _s(b[0], f"beats[{i}] 문장", LIM_SENTENCE, errs)
            for j, c in enumerate(b[1], 1):
                _s(c, f"beats[{i}] 카드{j}", LIM_CARD, errs)
    for k in ("cta", "source_badge", "badge", "news_head"):
        if k in p and p[k] is not None:
            _s(p[k], k, LIM_TITLE if k == "news_head" else LIM_CARD, errs)
    if not isinstance(p.get("facts"), list) or not p.get("facts"):
        errs.append("facts: 1개 이상 필요합니다")
    if "script_mode" in p and p["script_mode"] not in SCRIPT_MODES:
        errs.append("script_mode: complete·trailer 중 하나여야 합니다")
    if "vtuber" in p and not isinstance(p["vtuber"], bool):
        errs.append("vtuber: true/false 여야 합니다")
    if "meta" in p:
        m = p["meta"]
        if not isinstance(m, dict) or set(m) - {"description", "pinned", "hashtags"}:
            errs.append("meta: description·pinned·hashtags 만 쓸 수 있습니다")
        else:
            for i, x in enumerate(m.get("description") or []):
                _s(x, f"meta.description[{i}]", LIM_LINE, errs)
            for k in ("pinned", "hashtags"):
                if k in m:
                    _s(m[k], f"meta.{k}", LIM_LINE * 2, errs)
    opts = d.get("options", {})
    if not isinstance(opts, dict):
        errs.append("options 는 객체여야 합니다")
    else:
        for k, v in opts.items():
            if k not in OPTION_KEYS:
                errs.append(f"options 에 모르는 키 '{k}'")
            elif not isinstance(v, bool):
                errs.append(f"options.{k}: true/false 여야 합니다")
    return errs


def contract_errors(d) -> list[str] | None:
    """149 의 parse_direct 로 실제 검증. import 불가면 None(건너뜀)."""
    try:
        from studio.direct_run import parse_direct
    except Exception:
        return None
    WORK.mkdir(parents=True, exist_ok=True)
    tmp = WORK / f"_contract_{os.getpid()}.json"
    try:
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        parse_direct(tmp, WORK)
        return []
    except ValueError as e:
        return [f"direct_run 계약: {e}"]
    finally:
        tmp.unlink(missing_ok=True)


def _all_texts(p: dict) -> list[str]:
    out = [str(p.get("title") or "")] + [str(h) for h in p.get("hook") or []]
    for b in p.get("beats") or []:
        if isinstance(b, list) and len(b) == 2:
            out.append(str(b[0]))
            out += [str(c) for c in (b[1] if isinstance(b[1], list) else [])]
    for k in ("cta", "badge", "news_head"):
        out.append(str(p.get(k) or ""))
    m = p.get("meta") if isinstance(p.get("meta"), dict) else {}
    out += [str(x) for x in m.get("description") or []] + [str(m.get("pinned") or ""), str(m.get("hashtags") or "")]
    return out


def number_errors(p: dict, facts: list[dict]) -> list[str]:
    from ai_gateway.fact_check import fact_whitelist_check, short_texts
    WORK.mkdir(parents=True, exist_ok=True)
    tmp = WORK / f"_facts_{os.getpid()}.json"
    try:
        tmp.write_text(json.dumps({"facts": facts}, ensure_ascii=False), encoding="utf-8")
        beats = [(b[0], tuple(b[1])) for b in p["beats"]]
        rep = fact_whitelist_check(short_texts(beats, p["hook"], p["title"]), tmp)
    finally:
        tmp.unlink(missing_ok=True)
    errs = [f"숫자 잠금: {v['where']} '{v['number']}' — {v['why']}" for v in rep["violations"]]
    return errs + [f"숫자 잠금: {e}" for e in rep["errors"]]


def banned_errors(p: dict) -> list[str]:
    errs = []
    for t in _all_texts(p):
        m = BANNED_RE.search(t)
        if m:
            errs.append(f"금지어 '{m.group(0)}': {t[:40]}")
    return errs


def estimate_seconds(p: dict) -> float:
    n = sum(len(re.sub(r"\s", "", b[0])) for b in p["beats"])
    n += sum(len(re.sub(r"\s", "", h)) for h in p["hook"])
    return n / 6.5


def trailer_errors(p: dict) -> list[str]:
    """유입형(trailer) 전용 검사. complete 는 호출하지 않는다."""
    errs = []
    cta = str(p.get("cta") or "")
    if not ("관련 동영상" in cta or "본편" in cta):
        errs.append("trailer: cta 가 관련 동영상·본편으로 유도하지 않습니다")
    pinned = (p.get("meta") or {}).get("pinned") if isinstance(p.get("meta"), dict) else ""
    texts = [cta, str(pinned or "")]
    for b in p.get("beats") or []:
        texts += [str(b[0])] + [str(c) for c in b[1]]
    for t in texts:
        m = TRAILER_FORBIDDEN_RE.search(t)
        if m:
            errs.append(f"trailer: 금지 표현 '{m.group(0)}': {t[:40]}")
    sec = estimate_seconds(p)
    if not TRAILER_SEC[0] <= sec <= TRAILER_SEC[1]:
        errs.append(f"trailer: 길이 추정 {sec:.0f}초(허용 {TRAILER_SEC[0]:.0f}~{TRAILER_SEC[1]:.0f}초 밖)")
    n = len(p.get("beats") or [])
    if not TRAILER_BEATS[0] <= n <= TRAILER_BEATS[1]:
        errs.append(f"trailer: 비트 {n}개(6~8개여야 합니다)")
    elif len(str(p["beats"][-1][0]).strip()) > TRAILER_LAST_MAX:
        errs.append(f"trailer: 마지막 비트 {len(str(p['beats'][-1][0]).strip())}자(45자 이하여야 합니다)")
    return errs


def validate(d, facts: list[dict], mode: str = "complete", *, natural: bool = True) -> tuple[list[str], list[str]]:
    """(오류, 경고). 오류가 비어 있어야 통과. mode=trailer 면 유입형 규칙을 오류로 더한다."""
    errs = schema_errors(d)
    c = contract_errors(d) if isinstance(d, dict) else None
    errs += [e for e in (c or []) if e not in errs]
    if errs:
        return errs, []                      # 구조가 틀렸으면 아래 검사는 의미 없다
    p = d["payload"]
    errs += number_errors(p, facts)
    errs += banned_errors(p)
    if mode == "trailer":
        errs += trailer_errors(p)
    if natural and not errs:                 # #298: 어미 반복·비율 위반은 기존 2회 재생성 루프의 오류로 돌려준다(새 호출 없음)
        from studio import script_naturalness as sn
        errs += sn.natural_errors(p, profile="trailer" if mode == "trailer" else "shorts")
    warns = []
    sec = estimate_seconds(p)
    if mode != "trailer" and not 45 <= sec <= 80:
        warns.append(f"길이 추정 {sec:.0f}초(권장 50~70초, 45~80초 밖)")
    for i, b in enumerate(p["beats"], 1):
        for j, c in enumerate(b[1]):
            if len(c) > CARD_SOFT[j]:
                warns.append(f"beats[{i}] 카드{j + 1} {len(c)}자(권장 {CARD_SOFT[j]}자 이하)")
    if os.environ.get("CLAIM_CHECK") == "1" and not errs:      # #396 Test 한정: 반증 1패스(경고만, 기본 꺼짐)
        from ai_gateway.claim_check import run_claim_check
        txt = " ".join([p["title"], *map(str, p["hook"])] + [str(b[0]) for b in p["beats"]])
        cr = run_claim_check(txt, facts)
        warns += [f"반증 {f['issue']}: '{f['text']}'" + (f" → {f['fix']}" if f["fix"] else "") for f in cr["flags"]]
        if cr["table"]:
            print("[근거 표]\n" + cr["table"])
    if c is None:
        warns.append("149 parse_direct 를 import 하지 못해 자체 스키마만 검증")
    return errs, warns


def finalize(d: dict, name: str, facts: list[dict], a) -> dict:
    """모델이 만든 문서에 결정적인 값(name·facts·옵션·CTA 등)을 덮어쓴다."""
    p = d.get("payload") if isinstance(d.get("payload"), dict) else d.setdefault("payload", {})
    if isinstance(d.get("name"), str) and NAME_RE.match(d["name"]):
        d["name"] = name                     # 유효한 이름이면 기대 이름으로 통일(틀린 이름은 그대로 두어 검증에서 거부)
    p["facts"] = [dict(f) for f in facts]
    trailer = getattr(a, "mode", "complete") == "trailer"
    p["cta"] = a.cta or (TRAILER_CTA if trailer else (p.get("cta") or DEFAULT_CTA))
    if trailer:
        p["script_mode"] = "trailer"
    p["source_badge"] = p.get("source_badge") or DEFAULT_BADGE
    p["vtuber"] = bool(a.vtuber)
    if a.badge:
        p["badge"] = a.badge
    if isinstance(d.get("options"), dict) or "options" not in d:
        d["options"] = {k: False for k in OPTION_KEYS}
    return d


# ------------------------------------------------------------------ 생성
def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def log(msg: str) -> None:
    print(msg, flush=True)


def repair_prompt(prompt: str, errs: list[str], prev: str) -> str:
    return (prompt + "\n\n직전 출력이 아래 이유로 거부됐다:\n" + "\n".join(f"- {e}" for e in errs[:20])
            + "\n\n직전 출력(앞 4000자):\n" + (prev or "")[:4000]
            + "\n\n같은 스키마로 고쳐서 JSON 만 다시 출력하라. 설명·코드펜스 금지.")


def run(a, transport=None) -> tuple[int, dict | None, list[str]]:
    topic = check_topic(a.topic)
    facts = load_facts_file(a.facts)
    mode = getattr(a, "mode", "complete")
    if a.beats is None:
        a.beats = 7 if mode == "trailer" else 8
    if not 6 <= a.beats <= (TRAILER_BEATS[1] if mode == "trailer" else 10):
        raise Fail(2, "--beats: " + ("6~8" if mode == "trailer" else "6~10") + " 만 허용합니다")
    name = make_name(topic, a.name)
    brief = gt.scrub(load_brief(a.brief)) if a.brief else ""
    if gt.scrub({"t": topic, "f": facts}) != {"t": topic, "f": facts}:
        raise Fail(2, "topic·facts 에 키·이메일·경로·전화번호처럼 보이는 문자열이 있습니다(전송 중단)")
    prompt = build_prompt(topic, facts, name, a.beats, brief, a.cta or (TRAILER_CTA if mode == "trailer" else DEFAULT_CTA),
                          DEFAULT_BADGE, a.vtuber, a.badge, mode=mode)
    hit = gt.secret_hit(prompt)
    if hit:
        raise Fail(2, f"프롬프트에서 비밀 패턴({hit}) 감지 — 전송 중단")
    if a.dry_run:
        log(prompt)
        return 0, None, []
    key = gt.api_key()
    if not key:
        raise Fail(2, "GEMINI_API_KEY 미설정 (studio/.env 에 넣는다)")
    models = tuple(m.strip() for m in a.model.split(",")) if a.model else None
    cfg = {"maxOutputTokens": a.max_tokens} if a.max_tokens else None
    used, last_text, errs, warns, model = 0, "", [], [], None
    for attempt in (1, 2):
        pr = prompt if attempt == 1 else repair_prompt(prompt, errs, last_text)
        if gt.secret_hit(pr):
            raise Fail(2, "재요청 프롬프트에서 비밀 패턴 감지 — 전송 중단")
        r = gt.generate(pr, api_key=key, models=models, config=cfg, transport=transport, max_calls=MAX_CALLS - used)
        used += r["calls"]
        model = r["model"] or model
        if not r["text"]:
            raise Fail(4, "Gemini 호출 실패: " + gt._redact(str(r["error"]), key))
        last_text = r["text"]
        try:
            d = parse_response(last_text)
        except ValueError as e:
            errs, warns = [f"JSON 파싱 실패: {e}"], []
            log(f"[파싱 실패] {e}\n원문 앞 2000자: {gt._redact(last_text[:2000], key)}")
        else:
            d = finalize(d, name, facts, a) if isinstance(d, dict) else d
            errs, warns = validate(d, facts, mode, natural=getattr(a, "natural", True))
            if not errs:
                return 0, {"doc": d, "model": model, "calls": used, "warnings": warns, "seconds": estimate_seconds(d["payload"])}, warns
        log(f"[검증 실패 {attempt}/2] " + " | ".join(errs[:6]))
    raise Fail(3, "검증 실패: " + " | ".join(errs[:8]))


# ------------------------------------------------------------------ selftest
def _mock_doc(name: str) -> dict:
    sentences = [
        ("지난달 카드 승인액은 전년보다 3.2퍼센트 늘었습니다.", ["소비", "3.2%", "전년 같은 달 대비"]),
        ("한 사람이 쓴 카드값은 평균 팔십이만 원이었어요.", ["평균", "82만 원", "1인당 카드 사용액"]),
        ("연말정산 카드 공제는 문턱이 있거든요.", ["공제", "문턱 있음", "아무리 써도 전부는 아님"]),
        ("총급여의 25퍼센트를 넘게 쓴 금액부터 공제됩니다.", ["기준", "25%", "총급여 대비"]),
        ("그래서 올해 쓴 금액이 문턱을 넘었는지가 먼저예요.", ["확인", "문턱 확인", "올해 사용액부터"]),
        ("국세청 홈택스에서 내 사용액을 미리 볼 수 있어요.", ["방법", "홈택스", "미리 조회"]),
        ("기준일과 출처 기준의 정리이며 세무 자문이 아닙니다.", ["안내", "자문 아님", "기준일 확인"]),
    ]
    return {"schema": SCHEMA, "name": name, "job": "issue_short",
            "payload": {"title": "카드 소비 3.2% 늘었다, 연말정산 문턱 25% 확인하세요", "hook": ["카드값 늘었다면", "연말정산 먼저"],
                        "beats": [[s, c] for s, c in sentences], "cta": DEFAULT_CTA, "source_badge": DEFAULT_BADGE,
                        "facts": [], "meta": {"description": ["지난달 카드 소비와 공제 기준을 정리했습니다."],
                                              "pinned": "기준일·출처 기준이며 세무 자문이 아닙니다.", "hashtags": "#연말정산 #카드공제 #shorts"},
                        "vtuber": True},
            "options": {"dry_run": False, "no_upload": False, "reuse": False}}


def selftest() -> int:
    facts = load_facts_file(ROOT / "docs" / "issue-script-gen" / "example_facts.json")
    ok_doc = _mock_doc("issue_selftest")
    ok_doc["payload"]["facts"] = facts
    bad = json.loads(json.dumps(ok_doc))
    bad["payload"]["beats"][0][0] = "지난달 카드 승인액은 전년보다 7.9퍼센트 늘었습니다."
    cases = [("정상", json.dumps(ok_doc, ensure_ascii=False), True),
             ("펜스 포함", "```json\n" + json.dumps(ok_doc, ensure_ascii=False) + "\n```", True),
             ("숫자 위반", json.dumps(bad, ensure_ascii=False), False)]
    fails = 0
    for label, text, want in cases:
        try:
            errs, warns = validate(parse_response(text), facts)
        except ValueError as e:
            errs, warns = [f"파싱 실패 {e}"], []
        got = not errs
        fails += got != want
        log(f"[{'OK' if got == want else 'NG'}] {label}: {'통과' if got else '거부 — ' + ' | '.join(errs[:3])}"
            + (f" (경고 {len(warns)})" if warns else ""))
    fails += _selftest_trailer(facts)
    return 1 if fails else 0


def _mock_trailer(name: str, facts: list[dict]) -> dict:
    sentences = [
        ("지난달 카드 승인액이 전년보다 3.2퍼센트 늘었는데 연말정산은 오히려 불리할 수 있습니다.", ["충격", "3.2%", "전년 같은 달 대비"]),
        ("그런데 카드를 많이 쓸수록 돌려받는 돈이 정말 그만큼 늘어날까요?", ["질문", "정말일까?", "쓴 만큼 돌려받나"]),
        ("대부분은 카드로 쓴 금액 전부가 그대로 공제된다고 믿고 계세요.", ["통념", "전부 공제?", "많이들 오해합니다"]),
        ("하지만 카드 공제에는 먼저 반드시 넘어야 하는 높은 문턱이 있습니다.", ["문턱", "문턱 있음", "공제 시작 기준"]),
        ("그 문턱을 넘은 금액만 계산에 들어가고 나머지는 모두 빠지죠.", ["계산", "넘은 금액만", "나머지는 제외"]),
        ("실제로 직접 계산해 보니 생각과는 전혀 다른 결과가 나왔습니다.", ["결과", "결과는?", "계산해 보니"]),
        ("전체 데이터와 해결책은 아래 관련 동영상에 있어요.", ["본편", "본편에서", "아래 관련 동영상"]),
    ]
    return {"schema": SCHEMA, "name": name, "job": "issue_short",
            "payload": {"title": "카드 소비 3.2% 늘었다, 공제는 왜 못 받을까", "hook": ["카드값 늘었다면", "공제는 다릅니다"],
                        "beats": [[s, c] for s, c in sentences], "cta": TRAILER_CTA, "source_badge": DEFAULT_BADGE,
                        "facts": facts, "script_mode": "trailer",
                        "meta": {"description": ["카드 소비와 공제 기준 이야기입니다."],
                                 "pinned": "기준일·출처 기준이며 세무 자문이 아닙니다. 전체 내용은 관련 동영상에서 확인하세요.",
                                 "hashtags": "#연말정산 #카드공제 #shorts"},
                        "vtuber": True},
            "options": {"dry_run": False, "no_upload": False, "reuse": False}}


def _selftest_trailer(facts: list[dict]) -> int:
    ok = _mock_trailer("issue_selftest_trailer", facts)
    thanks = json.loads(json.dumps(ok))
    thanks["payload"]["beats"][6][0] = "시청해 주셔서 감사합니다."
    nocta = json.loads(json.dumps(ok))
    nocta["payload"]["cta"] = DEFAULT_CTA
    fails = 0
    for label, doc, want in (("trailer 정상", ok, True), ("trailer 감사 인사 거부", thanks, False), ("trailer cta 미유도 거부", nocta, False)):
        errs, warns = validate(doc, facts, "trailer")
        got = not errs
        fails += got != want
        log(f"[{'OK' if got == want else 'NG'}] {label}: {'통과' if got else '거부 — ' + ' | '.join(errs[:3])}")
    return fails


def probe() -> int:
    key = gt.api_key()
    if not key:
        log("GEMINI_API_KEY 미설정")
        return 2
    names, err = gt.probe(key)
    log(f"GEMINI_API_KEY 있음 {gt.mask(key)}")
    if err:
        log(err)
        return 4
    log("모델: " + ", ".join(names[:20]))
    return 0


def main(argv=None, transport=None) -> int:
    ap = argparse.ArgumentParser(description="주제+팩트 → issue_short direct_run_v1 JSON (Gemini)")
    ap.add_argument("--topic")
    ap.add_argument("--facts")
    ap.add_argument("--brief")
    ap.add_argument("--out")
    ap.add_argument("--name")
    ap.add_argument("--beats", type=int, default=None, help="기본 complete=8, trailer=7")
    ap.add_argument("--mode", choices=SCRIPT_MODES, default="complete", help="complete(완결형) | trailer(롱폼 유입형 4단계)")
    ap.add_argument("--cta")
    ap.add_argument("--badge")
    ap.add_argument("--vtuber", type=lambda s: s.lower() not in ("0", "false", "no", "off"), default=True)
    ap.add_argument("--model")
    ap.add_argument("--max-tokens", type=int, dest="max_tokens")
    ap.add_argument("--no-natural", dest="natural", action="store_false", help="어미 자연스러움 검사 끄기(#298, 기본 ON)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--probe", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.probe:
        return probe()
    try:
        if not a.topic or not a.facts:
            raise Fail(2, "--topic 과 --facts 는 필수입니다")
        code, res, _ = run(a, transport)
        if res is None:
            return code
        doc = res["doc"]
        out = Path(a.out) if a.out else OUT_DIR / f"direct_run_issue_{datetime.now():%Y%m%d}_{doc['name']}.json"
        write_atomic(out, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
        log(f"OK 저장: {out}")
        log(f"모델 {res['model']} · 호출 {res['calls']}회 · 비트 {len(doc['payload']['beats'])}개 · 길이 추정 {res['seconds']:.0f}초 · fact check 통과")
        for w in res["warnings"]:
            log(f"경고: {w}")
        return 0
    except Fail as e:
        log(f"실패({e.code}): {e.msg}")
        return e.code


if __name__ == "__main__":
    sys.exit(main())
