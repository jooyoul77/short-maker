#!/usr/bin/env python3
"""#401 무료 모델 자문 — 같은 질문을 무료 제공자 여러 곳에 각각 물어 답·실패를 한 문서로 모은다.

집 PC(리포 루트):

    studio\\.venv\\Scripts\\python.exe scripts/free_llm_advisory.py ^
      --prompt docs/specs/401_free_llm_advisory_prompt.md ^
      --out out/401_free_llm_advisory.md ^
      --json-out out/401_free_llm_advisory.json ^
      --providers groq,nvidia,exaone,openrouter ^
      --drive-dir "G:\\내 드라이브\\shorts-queue\\ref_reports"

- **클로드 0토큰**: `studio.gemini_text` 의 무료 제공자(Groq · NVIDIA NIM · K-EXAONE · OpenRouter)를
  제공자마다 **따로** 호출한다. 체인처럼 하나 성공하면 멈추지 않고, 각 제공자의 답을 모두 남긴다.
- 요약·평가는 하지 않는다(사람이 비교). 스크립트는 사실만 모은다: 제공자·모델·성공/실패·초·글자수·본문.
- 키가 없는 제공자는 `건너뜀(키 없음)` 으로 표기하고 넘어간다.
- 마지막 줄 `RESULT {"ok": ...}` 1줄. 종료코드 0(하나 이상 성공) / 1(전부 실패) / 2(인자 오류).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import gemini_text  # noqa: E402

DEFAULT_DRIVE_DIR = r"G:\내 드라이브\shorts-queue\ref_reports"
DEFAULT_PROVIDERS = "groq,nvidia,exaone,openrouter"
SCHEMA_VERSION = "free_llm_advisory_v1"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def provider_table() -> dict:
    """`gemini_text.FALLBACKS` → {이름: {key, url, models}}. 로컬(ollama)은 넣지 않는다."""
    out = {}
    for name, key_name, url, models in gemini_text.FALLBACKS:
        if name == "ollama":
            continue
        out[name] = {"key_name": key_name, "url": url, "models": tuple(models)}
    return out


def ask_provider(spec: dict, prompt: str, config: dict, name: str = "") -> dict:
    """한 제공자에 대해 모델을 앞에서부터 시도하고, 첫 성공 답을 돌려준다.

    #407: 죽은(404)·한도 넘은(429) 슬러그는 상태 파일(`gemini_text.HEALTH_STATE`) 기억으로 건너뛰고,
    이번 실패도 기록해 다음 실행이 같은 헛호출을 되풀이하지 않게 한다.
    """
    key = gemini_text.fallback_key(spec["key_name"]) if spec.get("key_name") else None
    if not key:
        return {"status": "skipped", "reason": f"{spec.get('key_name')} 없음", "model": None,
                "text": "", "error": None, "seconds": 0.0, "tried": []}
    wanted = list(spec["models"][:2])
    usable = wanted if not name else gemini_text.live_models(name, wanted)
    tried = [{"model": m, "ok": False, "seconds": 0.0,
              "error": f"건너뜀({gemini_text.model_block(name, m)})"} for m in wanted if m not in usable]
    if not usable:
        return {"status": "failed", "reason": "쓸 수 있는 슬러그 없음(죽음·한도)", "model": None,
                "text": "", "error": " | ".join(t["error"] for t in tried)[:200], "seconds": 0.0, "tried": tried}
    last_err, t0 = None, time.monotonic()
    for model in usable:
        started = time.monotonic()
        text, err = gemini_text._openai_chat(spec["url"], key, prompt, model, config, None)
        secs = round(time.monotonic() - started, 1)
        tried.append({"model": model, "ok": bool(text), "seconds": secs, "error": (err or "")[:200]})
        if text:
            if name:
                gemini_text.mark_model_ok(name, model)
            return {"status": "ok", "reason": "", "model": model, "text": text.strip(),
                    "error": err, "seconds": round(time.monotonic() - t0, 1), "tried": tried}
        if name:
            gemini_text.mark_model_failure(name, model, err)
        last_err = err
    return {"status": "failed", "reason": "응답 없음", "model": tried[-1]["model"] if tried else None,
            "text": "", "error": last_err, "seconds": round(time.monotonic() - t0, 1), "tried": tried}


def render_markdown(prompt_file: Path, prompt: str, results: dict, started_at: str) -> str:
    ok = [k for k, v in results.items() if v["status"] == "ok"]
    lines = [
        "# 무료 모델 자문 결과 (#401)",
        "",
        f"- 실행: {started_at}",
        f"- 질문 파일: `{prompt_file}`",
        f"- 응답 성공: **{len(ok)}/{len(results)}** 제공자 ({', '.join(ok) if ok else '없음'})",
        "- 이 문서는 각 제공자의 원문을 그대로 모은 것이다(자동 요약 없음).",
        "",
        "## 제공자별 결과",
        "",
        "| 제공자 | 모델 | 상태 | 시간(초) | 글자수 | 비고 |",
        "|---|---|---|---|---|---|",
    ]
    for name, r in results.items():
        note = r.get("reason") or (r.get("error") or "")
        lines.append(
            f"| {name} | {r.get('model') or '-'} | {r['status']} | {r.get('seconds', 0)} | "
            f"{len(r.get('text') or '')} | {' '.join(str(note).split())[:80]} |"
        )
    lines += ["", "## 질문 원문", "", "```text", prompt.strip(), "```", ""]
    for name, r in results.items():
        lines += [f"## {name} 답변", ""]
        if r["status"] == "ok":
            lines += [r["text"], ""]
        else:
            lines += [f"_(응답 없음 — {r['status']}: {r.get('reason') or r.get('error') or ''})_", ""]
        if r.get("tried"):
            lines += ["<details><summary>시도 기록</summary>", ""]
            for t in r["tried"]:
                lines.append(f"- `{t['model']}` · {'성공' if t['ok'] else '실패'} · {t['seconds']}초"
                             + (f" · {t['error']}" if t["error"] else ""))
            lines += ["", "</details>", ""]
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="#401 무료 모델 자문 수집")
    ap.add_argument("--prompt", required=True, help="질문 텍스트 파일(.md/.txt)")
    ap.add_argument("--out", required=True, help="결과 마크다운 경로")
    ap.add_argument("--json-out", default="", help="결과 JSON 경로(선택)")
    ap.add_argument("--providers", default=DEFAULT_PROVIDERS, help=f"쉼표 목록 (기본 {DEFAULT_PROVIDERS})")
    ap.add_argument("--max-tokens", type=int, default=3000)
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--drive-dir", default=DEFAULT_DRIVE_DIR)
    ap.add_argument("--no-upload", action="store_true")
    args = ap.parse_args(argv)

    prompt_file = Path(args.prompt)
    if not prompt_file.is_file():
        print(f"RESULT {json.dumps({'ok': False, 'error': f'질문 파일 없음: {prompt_file}'}, ensure_ascii=False)}")
        return 2
    prompt = prompt_file.read_text(encoding="utf-8-sig").strip()
    if not prompt:
        print(f"RESULT {json.dumps({'ok': False, 'error': '질문이 비었습니다'}, ensure_ascii=False)}")
        return 2

    table = provider_table()
    wanted = [p.strip() for p in args.providers.split(",") if p.strip()]
    unknown = [p for p in wanted if p not in table]
    if unknown:
        print(f"RESULT {json.dumps({'ok': False, 'error': f'모르는 제공자: {unknown}', 'known': sorted(table)}, ensure_ascii=False)}")
        return 2

    config = {"temperature": args.temperature, "maxOutputTokens": args.max_tokens}
    started_at = _now()
    results = {}
    for name in wanted:
        t0 = time.monotonic()
        r = ask_provider(table[name], prompt, config, name)
        results[name] = r
        print(f"[{name}] {r['status']} model={r.get('model')} {round(time.monotonic() - t0, 1)}s "
              f"chars={len(r.get('text') or '')}")

    md = render_markdown(prompt_file, prompt, results, started_at)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8", newline="\n")
    payload = {
        "schema": SCHEMA_VERSION, "started_at": started_at,
        "prompt_file": str(prompt_file), "prompt": prompt,
        "providers": {k: {**{kk: vv for kk, vv in v.items() if kk != "text"},
                          "chars": len(v.get("text") or "")}
                      for k, v in results.items()},
        "answers": {k: v.get("text") or "" for k, v in results.items()},
    }
    json_out = Path(args.json_out) if args.json_out else out.with_suffix(".json")
    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    uploaded = []
    if not args.no_upload and args.drive_dir:
        drive = Path(args.drive_dir)
        try:
            if drive.is_dir():
                for src in (out, json_out):
                    dst = drive / src.name
                    shutil.copyfile(src, dst)
                    uploaded.append(str(dst))
            else:
                print(f"[drive] 폴더 없음, 업로드 건너뜀: {drive}")
        except OSError as exc:
            print(f"[drive] 업로드 실패: {exc}")

    ok = [k for k, v in results.items() if v["status"] == "ok"]
    summary = {"ok": bool(ok), "schema": SCHEMA_VERSION, "providers_ok": ok,
               "providers_failed": [k for k, v in results.items() if v["status"] == "failed"],
               "providers_skipped": [k for k, v in results.items() if v["status"] == "skipped"],
               "out": str(out), "json_out": str(json_out), "uploaded": uploaded,
               "chars": {k: len(v.get("text") or "") for k, v in results.items()}}
    print(f"RESULT {json.dumps(summary, ensure_ascii=False)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
