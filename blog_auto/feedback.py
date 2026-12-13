"""피드백 룰 로딩·추가·렌더. json(원본) + md 의 '## 추가 피드백' 줄(warn/free_text 로 승격)."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys

from . import config

JSON_PATH = config.CONFIG_DIR / "blog_feedback_rules.json"
MD_PATH = config.CONFIG_DIR / "blog_feedback_rules.md"
EXTRA_HEAD = "## 추가 피드백 (여기에 한 줄씩 적으면 다음 회차부터 자동 적용)"
MD_HEADER = "<!-- 자동 생성 · 수정 금지 (아래 '추가 피드백' 섹션만 손으로 편집) -->"
SCOPES = {"all", "naver_info", "naver_revenue", "naver_foreign", "magazine", "blogger_econ"}
CHECKS = {"banned_phrases", "no_affiliate", "affiliate_required", "length", "table_required", "tag_count",
          "title_longtail", "zero_width", "number_grounding", "free_text"}

# 슬롯 → 적용 범위
SLOT_SCOPES = {
    "naver_1030": ["all", "naver_info"],
    "naver_1500": ["all", "naver_info", "naver_foreign"],
    "naver_1930": ["all", "naver_revenue"],
    "magazine_sat": ["all", "magazine"],
    "blogger_0800": ["all", "blogger_econ"],
}
SLOT_PARAM_SCOPE = {"naver_1030": "naver_info", "naver_1500": "naver_info", "naver_1930": "naver_revenue",
                    "magazine_sat": "magazine", "blogger_0800": "blogger_econ"}


def _valid_rule(r) -> bool:
    return (isinstance(r, dict) and r.get("id") and r.get("rule") and r.get("scope") in SCOPES
            and r.get("severity") in ("block", "warn") and r.get("check") in CHECKS)


def _md_extra_lines(text: str) -> list[str]:
    if EXTRA_HEAD.split(" (")[0] not in text:
        return []
    tail = text.split(EXTRA_HEAD.split(" (")[0], 1)[1]
    tail = tail.split("\n", 1)[1] if "\n" in tail else ""
    return [ln.strip()[2:].strip() for ln in tail.splitlines() if ln.strip().startswith("- ") and ln.strip()[2:].strip()]


def load(json_path=None, md_path=None) -> dict:
    """매 실행 처음에 호출. -> {rules, banned_phrases, check_params, rules_hash, warnings}"""
    json_path, md_path = json_path or JSON_PATH, md_path or MD_PATH
    warnings, rules, banned, params = [], [], [], {}
    raw_j = raw_m = ""
    try:
        raw_j = json_path.read_text(encoding="utf-8-sig")
        data = json.loads(raw_j)
        good = [r for r in data.get("rules", []) if _valid_rule(r)]
        if not isinstance(data.get("rules"), list) or len(good) != len(data["rules"]):
            warnings.append("feedback_json_invalid")
        rules = good
        banned = [str(x) for x in data.get("banned_phrases", []) if str(x).strip()]
        params = data.get("check_params", {}) if isinstance(data.get("check_params"), dict) else {}
    except (OSError, ValueError, AttributeError):
        warnings.append("feedback_json_invalid")
    try:
        raw_m = md_path.read_text(encoding="utf-8-sig")
        for n, line in enumerate(_md_extra_lines(raw_m), 1):
            rules.append({"id": f"F-MD-{n}", "scope": "all", "rule": line, "severity": "warn", "check": "free_text"})
    except OSError:
        pass
    h = hashlib.sha1((raw_j + "\n" + raw_m).encode("utf-8")).hexdigest()[:12]
    return {"rules": rules, "banned_phrases": banned, "check_params": params, "rules_hash": h,
            "warnings": sorted(set(warnings))}


def for_slot(fb: dict, slot: str) -> list[dict]:
    scopes = SLOT_SCOPES.get(slot, ["all"])
    return [r for r in fb["rules"] if r["scope"] in scopes]


def chars_range(fb: dict, slot: str):
    p = fb["check_params"].get(SLOT_PARAM_SCOPE.get(slot, ""), {})
    c = p.get("chars")
    return tuple(c) if isinstance(c, list) and len(c) == 2 else None


def prompt_text(fb: dict, slot: str) -> str:
    lines = [f"- [{r['id']}/{r['severity']}] {r['rule']}" for r in for_slot(fb, slot)]
    if fb["banned_phrases"]:
        lines.append("- 금지어(절대 쓰지 않는다): " + ", ".join(fb["banned_phrases"]))
    return "\n".join(lines)


def render_md(fb: dict | None = None, existing: str | None = None) -> str:
    fb = fb or load()
    keep = ""
    if existing is None:
        try:
            existing = MD_PATH.read_text(encoding="utf-8-sig")
        except OSError:
            existing = ""
    key = EXTRA_HEAD.split(" (")[0]
    if key in existing:
        keep = existing.split(key, 1)[1].split("\n", 1)[1] if "\n" in existing.split(key, 1)[1] else ""
    out = [MD_HEADER, "", "# 블로그 피드백 룰", ""]
    for scope in ["all", "naver_info", "naver_foreign", "naver_revenue", "magazine", "blogger_econ"]:
        rs = [r for r in fb["rules"] if r["scope"] == scope and not r["id"].startswith("F-MD")]
        if rs:
            out += [f"## {scope}", ""] + [f"- **{r['id']}** ({r['severity']}/{r['check']}) {r['rule']}" for r in rs] + [""]
    out += ["## 금지어", "", ", ".join(fb["banned_phrases"]), "", EXTRA_HEAD]
    return "\n".join(out) + "\n" + (keep if keep.strip() else "\n")


def add_rule(text: str, scope: str, severity="warn", check="free_text", path=None) -> str:
    path = path or JSON_PATH
    data = config.read_json(path, {"version": 1, "rules": [], "banned_phrases": [], "check_params": {}})
    ids = [int(m.group(1)) for r in data["rules"] if (m := re.match(r"F-(\d+)$", r.get("id", "")))]
    rid = f"F-{(max(ids) + 1 if ids else 1):03d}"
    data["rules"].append({"id": rid, "scope": scope, "rule": text, "severity": severity, "check": check})
    data["updated_at"] = config.now_kst().strftime("%Y-%m-%d")
    if check == "banned_phrases" and text not in data.setdefault("banned_phrases", []):
        data["banned_phrases"].append(text)
    config.write_json(path, data)
    return rid


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="블로그 피드백 룰")
    ap.add_argument("--add")
    ap.add_argument("--scope", default="all", choices=sorted(SCOPES))
    ap.add_argument("--severity", default="warn", choices=["block", "warn"])
    ap.add_argument("--check", default="free_text", choices=sorted(CHECKS))
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--render-md", action="store_true")
    a = ap.parse_args(argv)
    if a.add:
        print("added", add_rule(a.add, a.scope, a.severity, a.check))
    if a.add or a.render_md:
        MD_PATH.write_text(render_md(), encoding="utf-8")
        print("md 재생성:", MD_PATH)
    if a.list or not (a.add or a.render_md):
        fb = load()
        print("rules_hash", fb["rules_hash"], fb["warnings"])
        for r in fb["rules"]:
            print(f"{r['id']:8} {r['scope']:14} {r['severity']:5} {r['check']:18} {r['rule'][:60]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
