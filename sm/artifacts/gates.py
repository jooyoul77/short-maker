"""QA 게이트: 쇼츠(해상도·길이·음량·싱크·금지어) / 블로그(분량·1인칭·금지어·SEO). 재렌더 없음."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from sm.engines import gate as video_gate

BANNED = ["을 통해", "측면에서", "제공합니다", "최고의", "무조건", "100% 보장", "링크 클릭"]


def _banned(text: str) -> list[str]:
    return [f"금지어: {w}" for w in BANNED if w in text]


def _loudnorm(mp4: Path) -> tuple[float | None, list[str]]:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return (float(m[-1]) if m else None), []


def check_shorts(adir: Path, meta: dict) -> list[str]:
    mp4 = adir / "video.mp4"
    errs = list(video_gate.check(mp4))
    if errs:
        return errs
    d = video_gate.probe(mp4)
    streams = d.get("streams", [])
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    v = next(s for s in streams if s.get("codec_type") == "video")
    if a is None:
        errs.append("오디오 스트림 없음(음량 검사 불가)")
    else:
        lufs, _ = _loudnorm(mp4)
        if lufs is None or not -24.0 <= lufs <= -8.0:
            errs.append(f"음량 {lufs} LUFS 범위(-24~-8) 밖")
        da, dv = float(a.get("duration") or 0), float(v.get("duration") or 0)
        if da and dv and abs(da - dv) > 0.5:
            errs.append(f"싱크: 오디오 {da:.2f}s vs 영상 {dv:.2f}s")
    if not (adir / "cover.png").is_file():
        errs.append("커버 없음")
    errs += _banned(json.dumps(meta, ensure_ascii=False))
    errs += _exact_price_errs(meta)
    if not meta.get("title_candidates"):
        errs.append("title_candidates 없음")
    return errs


def _exact_price_errs(meta: dict, lines: list | None = None) -> list[str]:
    """영상 노출 텍스트(커버 제목·후보·음성·자막 대본)에 정확한 가격 금지 — meta.txt·리틀리 배지만 허용."""
    from sm.engines.price_range import violations
    errs = violations("제목", str(meta.get("title") or ""))
    for t in meta.get("title_candidates") or []:
        errs += violations("제목 후보", str(t))
    for ln in lines if lines is not None else [str(x) for x in (meta.get("tts_plan") or [])]:
        errs += violations("대본", str(ln))
    return errs


def check_blog(adir: Path, meta: dict) -> list[str]:
    p = adir / "draft.md"
    if not p.is_file():
        return ["초안 없음"]
    t = p.read_text(encoding="utf-8")
    errs = _banned(t)
    body = re.sub(r"\s+", "", t)
    if len(body) < 200:
        errs.append(f"본문 {len(body)}자 < 200자")
    if not re.search(r"(저는|제가|내가|나는|저의|제 )", t):
        errs.append("1인칭 서술 없음")
    title = meta.get("title", "")
    kw = meta.get("keyword", "")
    if not title or not 10 <= len(title) <= 40:
        errs.append("SEO: 제목 10~40자 아님")
    if kw and kw not in title:
        errs.append("SEO: 제목에 핵심 키워드 없음")
    if kw and kw not in t[:300]:
        errs.append("SEO: 도입부 키워드 없음")
    if not meta.get("disclosure"):
        errs.append("리뷰 게이트: 광고/협찬 고지(disclosure) 없음")
    return errs


def check_news(adir: Path, meta: dict) -> list[str]:
    """뉴스 번들: props 스키마·샷 규칙·대본 금지어·TTS 계획 일치. 재렌더 없음."""
    errs = []
    try:
        props = json.loads((adir / "news_props.json").read_text(encoding="utf-8"))
        script = json.loads((adir / "script.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"뉴스 번들 읽기 실패: {e}"]
    if props.get("schema") != "storygen_news_props_v1" or props.get("template") != "news":
        errs.append("props 스키마/템플릿 불일치")
    f = props.get("format", {})
    if (f.get("width"), f.get("height")) != (1080, 1920):
        errs.append("format 1080x1920 아님")
    shots = props.get("shots") or []
    if not shots:
        errs.append("shots 없음")
    for s in shots:
        if len(s.get("stats", [])) > 4:
            errs.append(f"{s.get('id')}: stats 4개 초과")
        if s.get("photo") not in ("real", "graphic"):
            errs.append(f"{s.get('id')}: photo 값 오류")
    lines = script.get("lines", [])
    if not lines or len(lines) != len(script.get("tts_plan", [])):
        errs.append("대본/TTS 계획 개수 불일치")
    au = props.get("audio", {})
    if au.get("file") is None and not au.get("muted"):
        errs.append("audio 계약 위반(file 없는데 muted=false)")
    errs += _banned(json.dumps(script, ensure_ascii=False) + json.dumps(meta, ensure_ascii=False))
    return errs


def check_brief(adir: Path, meta: dict) -> list[str]:
    """시안: §3-1A L1~L6 슬롯·단점 선공개·CTA 규칙. 재렌더 없음."""
    try:
        b = json.loads((adir / "brief.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"시안 읽기 실패: {e}"]
    errs = []
    slots = {s.get("slot"): s for s in b.get("slots", [])}
    if list(slots) != ["L1", "L2", "L3", "L4", "L5", "L6"]:
        errs.append("슬롯이 L1~L6 아님")
        return errs
    if b.get("hook_type") not in ("pain", "number", "compare", "mistake", "before_after"):
        errs.append("hook_type 5종 아님")
    if not slots["L4"]["line"].startswith("다만"):
        errs.append("L4 단점 선공개('다만') 없음")
    if "설명란" in slots["L1"]["line"] or "고정댓글" in slots["L1"]["line"]:
        errs.append("L1 에 CTA 금지")
    from sm.engines.product_brief import price_conflicts
    for c in price_conflicts(slots["L1"]["line"], (b.get("facts") or {}).get("price_min")):
        errs.append(f"L1 훅 가격 불일치: '{c}' vs 최저가 {b['facts']['price_min']:,}원")
    if "설명란" not in slots["L6"]["line"]:
        errs.append("L6 CTA(설명란·고정댓글) 없음")
    if slots["L6"]["end"] != 45:
        errs.append("45초 규격 아님")
    if not b.get("facts", {}).get("specs"):
        errs.append("실측 스펙 facts 없음")
    errs += _banned(json.dumps(b, ensure_ascii=False))
    errs += _exact_price_errs(meta, [str(s.get("line", "")) for s in b.get("slots", [])])
    if not meta.get("title_candidates"):
        errs.append("title_candidates 없음")
    return errs


def check_blog_brief(adir: Path, meta: dict) -> list[str]:
    """블로그 시안·초안: 기존 SEO 게이트(naver_1500, SEO-N03 포함) + 금지어 0건 + 랭커 복제 0건 + 단점·1인칭·고지. 재생성 없음."""
    try:
        b = json.loads((adir / "brief.json").read_text(encoding="utf-8"))
        md = (adir / "draft.md").read_text(encoding="utf-8")
        raw = json.loads(Path(meta["raw_path"]).read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError) as e:
        return [f"블로그 시안 읽기 실패: {e}"]
    errs = _banned(md + json.dumps(meta, ensure_ascii=False))
    from sm.engines import blog_brief
    for h in blog_brief.copy_hits(md, raw):
        errs.append(f"랭커 제목·소제목 복제: {h}")
    if not re.search(r"(저는|제가|내가|나는|제 )", md):
        errs.append("1인칭 서술 없음")
    if "다만" not in md:
        errs.append("단점 선공개('다만') 없음")
    if not meta.get("disclosure"):
        errs.append("광고/협찬 고지(disclosure) 없음")
    if not meta.get("title_candidates"):
        errs.append("title_candidates 없음")
    try:
        from studio.tools import blog_seo_gate
        r = blog_seo_gate.gate({"title": meta.get("title", ""), "body_markdown": md, "table_rows": b.get("table_rows", [])}, b.get("slot", "naver_1500"))
        errs += [f"SEO 게이트: {v['msg']}" for v in r["block"]]
    except ImportError as e:
        errs.append(f"SEO 게이트 로드 실패: {e}")
    return errs
