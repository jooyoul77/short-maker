"""친절한 재승씨 차트·지표 강의 → 초등 1포인트 쇼츠 커리큘럼 (Phase 69, 작업 지시서 #62).

  studio\\.venv\\Scripts\\python.exe tools\\kindhan_curriculum.py --publish          # 목록→자막→LLM→드라이브
  studio\\.venv\\Scripts\\python.exe tools\\kindhan_curriculum.py --list-only        # 고른 강의 목록만
  studio\\.venv\\Scripts\\python.exe tools\\kindhan_curriculum.py --skip-subs --publish  # 받은 자막으로 LLM 만 다시

흐름: yt-dlp --flat-playlist(한국어 제목) → 제목 키워드로 최대 25편(키워드별 고르게) →
      자막만 받기(--write-sub --write-auto-sub --sub-lang ko --skip-download) → work/kindhan_subs/ →
      VTT 를 평문으로(자동자막 중복 줄 제거) → 4천 자 조각마다 qwen3.5:9b 메모 → 강의 1편당 JSON 1개
      (지표명·생활 비유·1편=1개념 쇼츠 에피소드: 제목·1줄 규칙·동그라미 1곳·예외 1개).
결과: output/kindhan/kindhan_chart_curriculum.json·.md (+ --publish 시 드라이브 shorts-queue/rendered/).
자막 원문은 work/ (커밋 안 됨). 강의 내용은 개념 정리용이며 문장·화면을 그대로 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CHANNEL = "https://www.youtube.com/@YouTube_KindHan/videos"
SUBS = ROOT / "work" / "kindhan_subs"
OUT = ROOT / "output" / "kindhan"
NAME = "kindhan_chart_curriculum"
KEYWORDS = ["볼린저", "RSI", "스토캐스틱", "MACD", "이동평균", "이격도", "골든", "데드크로스",
            "그랜빌", "캔들", "거래량", "심리지표", "급등주"]
MAX_VIDEOS = 25
MODEL = "qwen3_5_9b"
FALLBACK_MODEL = "gemma4_12b"
CHUNK = 4000

NOTE_SYSTEM = "너는 주식 차트 강의 자막을 정리하는 조교다. 자동 자막이라 오타가 많으니 문맥으로 바로잡아 읽는다."
NOTE_PROMPT = """강의 제목: {title}
아래는 강의 자막 일부({part}/{total})다. 차트·보조지표의 '규칙·신호·숫자 기준·예외·비유'만 한국어 메모 5~10줄로 뽑아라.
인사·광고·잡담은 버린다. 메모만 답한다.

[자막]
{text}"""

FINAL_SYSTEM = ("너는 초등학생도 1초 만에 이해하는 주식 차트 쇼츠 기획자다. 짧은 입말, 영어 혼입 금지(지표 약어 RSI·MACD·OBV 는 허용), "
                "'~을 통해'·'~측면에서'·'~제공합니다' 같은 번역투 금지. 반드시 JSON 객체만 답한다.")
FINAL_PROMPT = """강의 제목: {title}
강의 메모:
{notes}

이 강의를 쇼츠 시리즈로 쪼개라. 1편 = 1개념. 아래 키만 가진 JSON 으로 답한다.
{{
  "indicator": "지표 이름 (예: 볼린저밴드)",
  "analogy": "초등학생용 생활 비유 1개 (예: 볼린저밴드 = 도로 차선)",
  "one_liner": "이 지표를 한 문장(25자 이내)으로",
  "episodes": [
    {{
      "title": "쇼츠 제목 (숫자나 혜택이 들어간 20자 이내)",
      "rule": "1줄 핵심 규칙 (30자 이내, 초등학생 말투)",
      "circle_point": "차트에서 동그라미 칠 딱 1곳 (구체적 위치)",
      "exception": "주의할 예외 1가지 (30자 이내)"
    }}
  ]
}}
episodes 는 2~4개. 강의에 없는 내용은 지어내지 않는다."""


def _yt(args: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "yt_dlp", *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def list_videos() -> list[dict]:
    r = _yt(["--flat-playlist", "--dump-json", "--extractor-args", "youtube:lang=ko", CHANNEL])
    vids = []
    for line in r.stdout.splitlines():
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        vids.append({"id": d["id"], "title": d.get("title", ""), "duration": d.get("duration")})
    SUBS.mkdir(parents=True, exist_ok=True)
    (SUBS / "_videos.json").write_text(json.dumps(vids, ensure_ascii=False, indent=1), encoding="utf-8")
    return vids


def keywords_of(title: str) -> list[str]:
    t = title.lower()
    return [k for k in KEYWORDS if k.lower() in t]


def select(vids: list[dict], limit: int = MAX_VIDEOS) -> list[dict]:
    """키워드별로 돌아가며 1편씩(목록 순서 = 최신순) 골라 모든 지표가 고르게 들어가게 한다."""
    pools = {k: [v for v in vids if k in keywords_of(v["title"])] for k in KEYWORDS}
    picked, seen = [], set()
    while len(picked) < limit and any(pools.values()):
        for k in KEYWORDS:
            while pools[k] and pools[k][0]["id"] in seen:
                pools[k].pop(0)
            if pools[k] and len(picked) < limit:
                v = pools[k].pop(0)
                seen.add(v["id"])
                picked.append({**v, "keywords": keywords_of(v["title"])})
    return picked


def fetch_subs(videos: list[dict]) -> None:
    ids = [f"https://www.youtube.com/watch?v={v['id']}" for v in videos
           if not list(SUBS.glob(f"{v['id']}*.vtt"))]
    if not ids:
        return
    r = _yt(["--write-sub", "--write-auto-sub", "--sub-lang", "ko", "--sub-format", "vtt", "--skip-download",
             "--sleep-subtitles", "2", "--ignore-errors", "-o", str(SUBS / "%(id)s.%(ext)s"), *ids], timeout=3600)
    (SUBS / "_subs_log.txt").write_text(r.stdout[-6000:] + "\n---\n" + r.stderr[-6000:], encoding="utf-8")


def vtt_to_text(path: Path) -> str:
    lines, last = [], ""
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if not s or s == "WEBVTT" or "-->" in s or s.startswith(("Kind:", "Language:", "NOTE")) or s.isdigit():
            continue
        s = re.sub(r"<[^>]+>", "", s).strip()
        if s and s != last and not (lines and s in lines[-1]):
            lines.append(s)
            last = s
    return " ".join(lines)


def sub_file(vid: str) -> Path | None:
    c = sorted(SUBS.glob(f"{vid}*.vtt"), key=lambda p: (".ko.vtt" not in p.name, p.name))
    return c[0] if c else None


def _ask(prompt: str, system: str, json_mode: bool, max_tokens: int) -> str:
    from ai_gateway import TextRequest, generate_text
    err = ""
    for model in (MODEL, FALLBACK_MODEL):
        r = generate_text(TextRequest(model=model, system=system, prompt=prompt, json_mode=json_mode,
                                      temperature=0.2, max_tokens=max_tokens, timeout_sec=600))
        if r.ok and r.text.strip():
            return r.text
        err = r.error or "빈 답"
    raise RuntimeError(err)


def _parse_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        return json.loads(m.group(0)) if m else {}


def summarize(video: dict, text: str) -> dict:
    parts = [text[i:i + CHUNK] for i in range(0, len(text), CHUNK)] or [""]
    notes = []
    for i, p in enumerate(parts, 1):
        notes.append(_ask(NOTE_PROMPT.format(title=video["title"], part=i, total=len(parts), text=p),
                          NOTE_SYSTEM, False, 500).strip())
    joined = "\n".join(notes)[:6000]
    j = _parse_json(_ask(FINAL_PROMPT.format(title=video["title"], notes=joined), FINAL_SYSTEM, True, 1400))
    eps = [{k: str(e.get(k, "")).strip() for k in ("title", "rule", "circle_point", "exception")}
           for e in (j.get("episodes") or []) if isinstance(e, dict)]
    return {"indicator": str(j.get("indicator", "")).strip(), "analogy": str(j.get("analogy", "")).strip(),
            "one_liner": str(j.get("one_liner", "")).strip(), "episodes": eps[:4]}


def to_markdown(doc: dict) -> str:
    md = [f"# 친절한 재승씨 차트 강의 → 초등 1포인트 쇼츠 커리큘럼",
          f"", f"- 만든 시각: {doc['created_at']} · 강의 {len(doc['lectures'])}편 · 쇼츠 {doc['episode_count']}편 · 모델 {doc['model']}",
          f"- 원칙: 1편 = 1개념, 동그라미는 딱 1곳, 예외 1개. 강의 문장·화면은 그대로 쓰지 않는다.", ""]
    n = 0
    for lec in doc["lectures"]:
        md += [f"## {lec['indicator'] or lec['title']}", f"",
               f"- 강의: [{lec['title']}]({lec['url']})",
               f"- 비유: **{lec['analogy']}**", f"- 한 줄: {lec['one_liner']}", ""]
        if lec.get("error"):
            md += [f"> 정리 실패: {lec['error']}", ""]
            continue
        md += ["| # | 쇼츠 제목 | 1줄 규칙 | 동그라미 1곳 | 주의 예외 |", "|---|---|---|---|---|"]
        for e in lec["episodes"]:
            n += 1
            cells = [e[k].replace("|", "/") for k in ("title", "rule", "circle_point", "exception")]
            md.append(f"| {n} | " + " | ".join(cells) + " |")
        md.append("")
    if doc["failed"]:
        md += ["## 자막을 못 받은 강의", ""] + [f"- {f['title']} ({f['reason']})" for f in doc["failed"]]
    return "\n".join(md) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--max", type=int, default=MAX_VIDEOS)
    ap.add_argument("--list-only", action="store_true")
    ap.add_argument("--skip-subs", action="store_true", help="이미 받은 자막만 사용")
    ap.add_argument("--publish", action="store_true", help="드라이브 shorts-queue/rendered/ 로 복사")
    a = ap.parse_args(argv)

    vids = (json.loads((SUBS / "_videos.json").read_text(encoding="utf-8"))
            if a.skip_subs and (SUBS / "_videos.json").exists() else list_videos())
    picked = select(vids, a.max)
    print(f"채널 영상 {len(vids)}편 → 차트·지표 강의 {len(picked)}편 선택", flush=True)
    for v in picked:
        print(f"  {v['id']}  {v['title']}", flush=True)
    if a.list_only:
        return 0
    if not a.skip_subs:
        fetch_subs(picked)

    lectures, failed = [], []
    for i, v in enumerate(picked, 1):
        url = f"https://www.youtube.com/watch?v={v['id']}"
        f = sub_file(v["id"])
        if not f:
            failed.append({"id": v["id"], "title": v["title"], "url": url, "reason": "한국어 자막 없음"})
            continue
        text = vtt_to_text(f)
        (SUBS / f"{v['id']}.txt").write_text(text, encoding="utf-8")
        print(f"[{i}/{len(picked)}] {v['title']} ({len(text)}자)", flush=True)
        lec = {"id": v["id"], "title": v["title"], "url": url, "keywords": v["keywords"],
               "subtitle_file": f.name, "subtitle_chars": len(text)}
        try:
            lec.update(summarize(v, text))
        except Exception as e:  # noqa: BLE001 — 한 편 실패가 전체를 멈추지 않게
            lec.update({"indicator": "", "analogy": "", "one_liner": "", "episodes": [], "error": str(e)[:300]})
        lectures.append(lec)

    doc = {"schema": "kindhan_chart_curriculum_v1", "created_at": datetime.now().isoformat(timespec="seconds"),
           "source_channel": CHANNEL, "model": MODEL, "keywords": KEYWORDS,
           "episode_count": sum(len(l["episodes"]) for l in lectures), "lectures": lectures, "failed": failed}
    OUT.mkdir(parents=True, exist_ok=True)
    js, md = OUT / f"{NAME}.json", OUT / f"{NAME}.md"
    js.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    md.write_text(to_markdown(doc), encoding="utf-8")
    print(f"저장: {js.relative_to(ROOT)} · {md.name}  (강의 {len(lectures)} · 쇼츠 {doc['episode_count']} · 실패 {len(failed)})",
          flush=True)
    if a.publish:
        from studio_v2.rhythm_extractor import publish
        for p in publish([js, md]):
            print("드라이브 복사:", p, flush=True)
    return 0 if lectures else 1


if __name__ == "__main__":
    raise SystemExit(main())
