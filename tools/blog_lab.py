"""블로그 품질 실험실: 같은 키워드·같은 스위치 조합을 돌려 객관 점수표로 비교한다(발행·게이트 없음, 시험 전용).
사용: python -m tools.blog_lab [--variants a,b] [--keywords "k1,k2"] [--workers 2]
각 실행은 별도 프로세스(스위치가 환경변수라서). 결과: output/lab/<시각>.md + .jsonl
shortcut: 게이트·로컬 검수는 건너뛴다(생성 품질만 비교) — 통과율은 본선 dry-run 으로 따로 본다."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "lab"
KEYWORDS = ["Bareos 백업", "리눅스 백업 자동화", "rsync 오류 해결"]
OFF = {"BLOG_FACTS_PERSPECTIVES": "0", "BLOG_SECTION_DEDUP": "0", "BLOG_POLISH": "0", "BLOG_SECTION_PAR": "3", "BLOG_FACTS_CMDS": "0", "BLOG_POLISH_GEN": "", "BLOG_HOOK_FIRST": "0", "BLOG_VERIFY": "0"}
VARIANTS: dict[str, dict] = {
    "base": dict(OFF),                                                    # 어제 아침 수준(관점조사·반복재작성·윤문 없음)
    "current": {**OFF, "BLOG_FACTS_PERSPECTIVES": "1", "BLOG_SECTION_DEDUP": "1"},   # 지금 운영 기본
    "polish": {**OFF, "BLOG_FACTS_PERSPECTIVES": "1", "BLOG_SECTION_DEDUP": "1", "BLOG_POLISH": "1"},
}
_CUR = VARIANTS["current"]
VARIANTS["cmds"] = {**_CUR, "BLOG_FACTS_CMDS": "1"}                                    # 명령어·예제 근거 관점 추가
VARIANTS["hook"] = {**_CUR, "BLOG_FACTS_CMDS": "1", "BLOG_HOOK_FIRST": "1"}                # 서론을 숫자·질문으로 시작
VARIANTS["verify"] = {**_CUR, "BLOG_FACTS_CMDS": "1", "BLOG_VERIFY": "1"}                    # 근거 밖 숫자 문장만 고치는 검증
VARIANTS["claude"] = {**_CUR, "BLOG_POLISH": "1", "BLOG_POLISH_GEN": "claude"}          # 클로드로 마무리 윤문
VARIANTS["cmds_claude"] = {**_CUR, "BLOG_FACTS_CMDS": "1", "BLOG_POLISH": "1", "BLOG_POLISH_GEN": "claude"}


def claude_gen(prompt: str, config=None, *, runner=subprocess.run, timeout: int = 240) -> dict:
    """실험 전용: `claude -p` 한 번 호출(글 1편당 1회, 텍스트만). 운영 코드(blog_auto)에는 두지 않는다(selftest 규칙)."""
    try:
        p = runner(["claude", "-p", "--model", os.environ.get("BLOG_POLISH_MODEL", "sonnet")], input=prompt, capture_output=True, text=True,
                   encoding="utf-8", timeout=timeout, env={**os.environ, "PYTHONUTF8": "1"})
        return {"text": p.stdout if p.returncode == 0 else "", "error": None if p.returncode == 0 else (p.stderr or "")[-120:]}
    except Exception as e:      # 타임아웃·실행 파일 없음 등 — 원본 유지로 이어진다
        return {"text": "", "error": f"{type(e).__name__}"}


def run_one(variant: str, keyword: str) -> dict:
    """현재 프로세스에서 1건: 근거 수집 → 칸 작성(+윤문) → 점수. 스위치는 이미 환경변수에 들어 있다."""
    from blog_auto import draft, facts as facts_mod, feedback, lab_score, polish, run as brun, sectioned, slots, typed_gen, verify
    t0 = time.monotonic()
    slot = "blogger_0800"
    day = time.strftime("%Y-%m-%d")
    asg = slots.assignment(slot, day)
    fb = feedback.load()
    gen = typed_gen.make_gen(brun.default_gen)
    f = facts_mod.collect(slot, asg["kind"], keyword, day)
    ft = draft.facts_text(f)
    if f.get("source") == "none":
        return {"variant": variant, "keyword": keyword, "ok": False, "why": "facts_empty", "sec": round(time.monotonic() - t0)}
    d = sectioned.build(gen, draft.system_prompt(slot, asg, fb), ft, keyword, chars=tuple(asg.get("chars") or (1300, 2000)))
    if not d:
        return {"variant": variant, "keyword": keyword, "ok": False, "why": "sectioned_none:" + sectioned.LAST_FAIL[:80], "sec": round(time.monotonic() - t0)}
    why = ""
    if os.environ.get("BLOG_POLISH") == "1":
        d, why = polish.polish(claude_gen if os.environ.get("BLOG_POLISH_GEN") == "claude" else gen, d, ft)
    if os.environ.get("BLOG_VERIFY") == "1":
        d, vwhy = verify.verify(gen, d, ft)
        why = (why + " " + "verify:" + vwhy).strip()
    s = lab_score.score(d["body_markdown"], ft)
    return {"variant": variant, "keyword": keyword, "ok": True, "polish": why, **s, "facts_chars": len(ft),
            "sec": round(time.monotonic() - t0), "body": d["body_markdown"]}


def _spawn(variant: str, keyword: str) -> dict:
    env = {**os.environ, **VARIANTS[variant], "PYTHONUTF8": "1"}
    p = subprocess.run([sys.executable, "-m", "tools.blog_lab", "--one", variant, "--keyword", keyword], cwd=ROOT, env=env,
                       capture_output=True, text=True, encoding="utf-8", timeout=900)
    for line in reversed((p.stdout or "").splitlines()):
        if line.startswith("{"):
            return json.loads(line)
    return {"variant": variant, "keyword": keyword, "ok": False, "why": "crash:" + (p.stderr or "")[-120:], "sec": 0}


def table(rows: list[dict]) -> str:
    out = ["| 조합 | 키워드 | 통과 | 글자 | 반복문장 | 구체행동 | 근거숫자% | 훅 | 초 | 비고 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r.get("ok"):
            out.append(f"| {r['variant']} | {r['keyword']} | O | {r['chars']} | {r['dup']} | {r['actions']} | {round(r['grounded'] * 100)} | {r.get('hook', '-')} | {r['sec']} | {r.get('polish', '')} |")
        else:
            out.append(f"| {r['variant']} | {r['keyword']} | X | - | - | - | - | - | {r['sec']} | {r.get('why', '')} |")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--keywords", default=",".join(KEYWORDS))
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--one")
    ap.add_argument("--keyword")
    a = ap.parse_args(argv)
    if a.one:
        print(json.dumps(run_one(a.one, a.keyword), ensure_ascii=False))
        return 0
    jobs = [(v, k) for k in a.keywords.split(",") for v in a.variants.split(",")]
    with ThreadPoolExecutor(a.workers) as ex:
        def job(j):
            r = _spawn(*j)
            print(f"[{time.strftime('%H:%M:%S')}] {r['variant']} | {r['keyword']} | " + ("O" if r.get("ok") else "X " + str(r.get("why", ""))[:60]), flush=True)
            return r
        rows = list(ex.map(job, jobs))
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M")
    (OUT / f"{stamp}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    (OUT / f"{stamp}.md").write_text(table(rows), encoding="utf-8")
    print(table(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
