"""Test(build) → QA(qa) → 컨펌(approve) → Prod(publish --dry-run) 단계 함수."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from . import gates
from .store import Artifact, require_env

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "sm" / "samples"


def _mux_sample_voice(mp4: Path) -> None:
    """샘플 한정: GPU TTS 대신 -16LUFS 부근 대역제한 노이즈 가이드 음성을 입힌다(영상 스트림 복사, 재렌더 아님)."""
    tmp = mp4.with_suffix(".mux.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4), "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.5",
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-shortest", str(tmp)], check=True)
    tmp.replace(mp4)


def build_shorts(aid: str, order_path: Path | None = None) -> dict:
    """Test: Remotion 렌더 + 커버 + 메타 → TEST_BUILT. (여기서만 렌더한다)"""
    require_env("build")
    from sm.collectors import product_short as col
    from sm.engines import product as eng
    order = col.load_product_order(Path(order_path or SAMPLES / "product_order.json"))
    g = col.script_gate(order)
    if not g["passes"]:
        raise ValueError(f"대본 1차 필터 실패: {g['reasons']}")
    lines = col.script_lines(order)
    a = Artifact(aid)
    a.dir.mkdir(parents=True, exist_ok=True)
    mp4, errs = eng.render_local(order, lines, a.dir / "video.mp4")
    if errs:
        raise RuntimeError(f"렌더 게이트 실패: {errs}")
    _mux_sample_voice(mp4)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", str(mp4), "-frames:v", "1", str(a.dir / "cover.png")], check=True)
    cands = order.get("title_candidates") or [order["title"]]
    meta = {"title": cands[0], "title_candidates": cands, "tts_plan": eng.tts_plan(lines)}
    (a.dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (a.dir / "video.props.json").unlink(missing_ok=True)
    return a.create("shorts", ["video.mp4", "cover.png", "meta.json"], meta)


def build_blog(aid: str, sample: Path | None = None) -> dict:
    """Test: 블로그 초안 + 메타 → TEST_BUILT. 샘플은 로컬 파일(외부 LLM/발행 없음)."""
    require_env("build")
    s = json.loads(Path(sample or SAMPLES / "blog_sample.json").read_text(encoding="utf-8"))
    a = Artifact(aid)
    a.dir.mkdir(parents=True, exist_ok=True)
    (a.dir / "draft.md").write_text(s["body"], encoding="utf-8")
    meta = {k: s[k] for k in ("title", "keyword", "disclosure") if k in s}
    (a.dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return a.create("blog", ["draft.md", "meta.json"], meta)


def build_news(aid: str, raw_path: Path) -> dict:
    """Test: 레이더 raw → StoryGenNews props + 대본 + voice_studio 계획 → TEST_BUILT (렌더·발행 없음)."""
    require_env("build")
    from sm.collectors import radar
    from sm.engines import news
    raw = radar.load_raw(raw_path)
    a = Artifact(aid)
    meta = news.build_bundle(raw, a.dir)
    return a.create("news", ["news_props.json", "script.json", "meta.json"], meta)


def build_brief(aid: str, seed_path: Path | None = None, recent_types: list[str] | None = None, fetch=None, art_id: str | None = None, keyword: str | None = None) -> dict:
    """Test: 사전조사 → 훅분석 → L1~L6 시안 → TEST_BUILT (외부 발행·렌더 없음). raw 는 product_{id}.json 적재."""
    require_env("build")
    from sm.analyzers import hook_research
    from sm.collectors import product_research
    from sm.engines import product_brief
    seed = _load_seed(seed_path, "product_prep_seed.json", fetch)
    from sm.engines import keyword_filter
    kw = keyword or seed.get("keyword") or seed.get("name")
    kcheck = keyword_filter.enforce(kw, "brief", art_id or aid) if kw else {"status": "warn", "reason": "키워드 미지정", "duplicate": False}
    raw_path = product_research.ingest(aid, seed, fetch)
    raw = product_research.load(raw_path)
    hooks = hook_research.analyze(raw["competitor_videos"])
    brief = product_brief.build(raw, hooks, recent_types)
    a = Artifact(art_id or aid)  # aid = 제품 raw 공통 id, art_id = 산출물 id({aid}_short)
    meta = product_brief.write_bundle(brief, a.dir)
    (a.dir / "hooks.json").write_text(json.dumps(hooks, ensure_ascii=False, indent=2), encoding="utf-8")
    meta["raw_path"] = str(raw_path)
    meta["keyword_check"] = kcheck
    return a.create("brief", ["brief.json", "brief.md", "hooks.json", "meta.json", "meta.txt"], meta)


def _load_seed(seed_path, default_name: str, fetch) -> dict:
    """fetch(실수집) 모드에서 --src 가 없으면 샘플 시드를 섞지 않는다(가짜 값이 raw 에 섞이는 것 방지)."""
    if seed_path is None and fetch is not None:
        return {}
    return json.loads(Path(seed_path or SAMPLES / default_name).read_text(encoding="utf-8"))


def build_blog_brief(aid: str, seed_path: Path | None = None, keyword: str | None = None, fetch=None, art_id: str | None = None) -> dict:
    """Test: 상위 10위 랭커 수집·분석 → 공통 구조 → 시안·초안(SEO 게이트 대상) → TEST_BUILT (외부 발행 없음)."""
    require_env("build")
    from sm.analyzers import blog_structure
    from sm.collectors import blog_ranker
    from sm.engines import blog_brief
    seed = _load_seed(seed_path, "blog_bench_seed.json", fetch)
    kw = keyword or seed.get("keyword") or seed.get("facts", {}).get("name")
    if not kw:
        raise ValueError("keyword 필요(--keyword)")
    if fetch is not None and not seed.get("facts"):  # 실수집은 스펙·단점 사실을 못 만든다 → 같은 id 제품 raw 에서 이어받는다
        seed = {**seed, "facts": _facts_from_product_raw(aid)}
    from sm.engines import keyword_filter
    kcheck = keyword_filter.enforce(kw, "blog_brief", art_id or aid)
    raw_path = blog_ranker.ingest(aid, kw, seed, fetch)
    bench = blog_ranker.load(raw_path)
    struct = blog_structure.analyze(bench)
    brief = blog_brief.build(bench, struct)
    a = Artifact(art_id or aid)  # aid = 제품 raw 공통 id, art_id = 산출물 id({aid}_blog)
    meta = blog_brief.write_bundle(brief, a.dir)
    (a.dir / "structure.json").write_text(json.dumps(struct, ensure_ascii=False, indent=2), encoding="utf-8")
    meta["raw_path"] = str(raw_path)
    meta["keyword_check"] = kcheck
    return a.create("blog_brief", ["draft.md", "brief.json", "structure.json", "meta.json"], meta)


def _facts_from_product_raw(aid: str) -> dict:
    from sm.collectors import product_research, radar
    f = radar.raw_root() / f"product_{aid}.json"
    if not f.exists():
        return {}
    d = product_research.load(f)
    r = d["reviews"]
    return {"name": d["name"], "specs": d["specs"], "price_min": d["price_min"], "cons": r["cons"][:3], "safety": r["safety"],
            "compare_rows": d.get("compare_rows", [])}


def qa(aid: str) -> dict:
    """QA: 재렌더 없이 해시 검증 + 게이트. 통과 시 QA_PASSED."""
    require_env("qa")
    a = Artifact(aid)
    errs = a.verify_hash()
    d = a.data
    if not errs:
        errs = {"shorts": gates.check_shorts, "news": gates.check_news, "brief": gates.check_brief, "blog_brief": gates.check_blog_brief}.get(d["kind"], gates.check_blog)(a.dir, d["meta"])
    if errs:
        raise RuntimeError(f"QA 실패: {errs}")
    return a.transition("TEST_BUILT", "QA_PASSED", qa={"pass": True, "bundle_sha": d["bundle_sha"]})


def approve(aid: str, by: str = "mock") -> dict:
    """컨펌 기록(QA_PASSED 에서만). 실운영에선 사람의 1탭 컨펌이 호출한다."""
    return Artifact(aid).transition("QA_PASSED", "APPROVED", approval={"by": by})


def publish(aid: str, dry_run: bool = True) -> dict:
    """Prod: QA_PASSED+APPROVED 둘 다 + 해시 일치여야 PROD_READY. 실발행은 이 레일에서 금지."""
    require_env("publish")
    a = Artifact(aid)
    d = a.data
    if not d.get("qa", {}).get("pass") or not d.get("approval"):
        raise PermissionError("발행 차단: QA_PASSED 와 APPROVED(컨펌) 둘 다 필요")
    if d["state"] != "APPROVED":
        raise PermissionError(f"발행 차단: 상태 {d['state']}")
    errs = a.verify_hash()
    if errs or d["qa"]["bundle_sha"] != d["bundle_sha"]:
        raise PermissionError(f"발행 차단: 합격 후 변조 {errs}")
    if not dry_run:
        raise PermissionError("실발행은 이 레일에서 비활성(외부 공개 금지) — --dry-run 만")
    return a.transition("APPROVED", "PROD_READY", prod={"dry_run": True})
