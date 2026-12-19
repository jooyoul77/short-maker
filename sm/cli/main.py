"""테스트계 CLI: qa | sample | state | handoff-next."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from sm.core import qa as qa_mod
from sm.core.handoff import next_model
from sm.core.state import PassState

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output" / "sm"


def _sha() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def cmd_qa(_a) -> int:
    res = qa_mod.run_all(ROOT)
    for k, v in res.items():
        print(f"[{k}] {'OK' if not v else 'FAIL'}")
        for e in v:
            print("  -", e)
    ok = not res["spec"] and not res["syntax"] and not res["size"]
    PassState(OUT / "state.json", _sha()).mark("qa", ok, json.dumps({k: len(v) for k, v in res.items()}))
    return 0 if ok else 1


def cmd_mark(a) -> int:
    PassState(OUT / "state.json", _sha()).mark(a.stage, a.result == "pass", a.note or "")
    return 0


def cmd_sample(_a) -> int:
    from sm.collectors.local import load_order
    from sm.engines import gate, remotion_engine
    order = load_order(ROOT / "sm" / "samples" / "order.json")
    mp4 = remotion_engine.render(order, OUT / "sample.mp4")
    errs = gate.check(mp4)
    print("품질 게이트:", "PASS" if not errs else errs, mp4)
    PassState(OUT / "state.json", _sha()).mark("render", not errs, "; ".join(errs))
    return 0 if not errs else 1


def cmd_product(a) -> int:
    """제품 쇼츠 주문서 → 1차 필터 → TTS 정규화 → 로컬 Remotion 렌더 → 품질 게이트(발행 없음)."""
    from sm.collectors import product_short as col
    from sm.engines import product as eng
    order = col.load_product_order(Path(a.stage or ROOT / "sm" / "samples" / "product_order.json"))
    g = col.script_gate(order)
    print("대본 1차 필터:", "PASS" if g["passes"] else g["reasons"])
    lines = col.script_lines(order)
    plan = eng.tts_plan(lines)
    (OUT).mkdir(parents=True, exist_ok=True)
    (OUT / "tts_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    mp4, errs = eng.render_local(order, lines, OUT / "product.mp4")
    ok = g["passes"] and not errs
    print("품질 게이트:", "PASS" if not errs else errs, mp4)
    PassState(OUT / "state.json", _sha()).mark("render", ok, "; ".join(g["reasons"] + errs))
    return 0 if ok else 1


def cmd_econ(a) -> int:
    """경제 쇼츠 주문서 lint 드라이런(발행 없음)."""
    from sm.engines import econ
    res = econ.dry_run(a.stage, a.format)
    bad = {k: v for k, v in res.items() if v}
    for k, v in res.items():
        print(f"[{k}]", "OK" if not v else v)
    return 0 if res and not bad else 1


def cmd_blog(a) -> int:
    """블로그 초안 드라이런(발행 차단). stage=슬롯, result 생략."""
    from sm.engines import blog
    rc = blog.dry_run(a.stage or "naver_1500", preflight=a.preflight)
    return rc


def cmd_product_prep(a) -> int:
    """제품 사전조사→훅분석→L1~L6 시안 드라이런(SM_ENV=test, 외부 발행 없음). stage=제품 id, --src=시드 JSON."""
    import os
    os.environ.setdefault("SM_ENV", "test")
    from sm.artifacts import pipeline as p
    try:
        fetch = None
        if a.live:
            from sm.collectors import web_fetch
            tgt = a.keyword or a.stage
            fetch = lambda _pid: web_fetch.product_fetch(tgt)  # noqa: E731
        pid = a.stage or "sample"
        d = p.build_brief(pid, a.src, fetch=fetch, art_id=f"{pid}_short", keyword=a.keyword)
    except (PermissionError, ValueError) as e:
        print("BLOCKED/FAIL:", e)
        return 1
    print("시안:", d["id"], d["state"], "훅", d["meta"]["hook_type"], "→ 1탭 컨펌 후 sm-artifact qa/approve/publish --dry-run")
    return 0


def cmd_blog_prep(a) -> int:
    """블로그 상위 10위 벤치마킹 → 시안·초안 → SEO 게이트 드라이런(SM_ENV=test, 외부 발행 없음). stage=id, --src=시드 JSON, --keyword."""
    import os
    os.environ.setdefault("SM_ENV", "test")
    from sm.artifacts import pipeline as p
    try:
        fetch = None
        if a.live:
            from sm.collectors import web_fetch
            fetch = lambda kw: web_fetch.blog_fetch(kw)  # noqa: E731
        pid = a.stage or "sample"
        d = p.build_blog_brief(pid, a.src, a.keyword, fetch=fetch, art_id=f"{pid}_blog")
        os.environ["SM_ENV"] = "qa"
        d = p.qa(f"{pid}_blog")
    except (PermissionError, ValueError, RuntimeError) as e:
        print("BLOCKED/FAIL:", e)
        return 1
    print("블로그 시안:", d["id"], d["state"], "→ 1탭 컨펌 후 sm-artifact approve / publish --dry-run")
    return 0


def cmd_littly_audit(a) -> int:
    """리틀리 가격 불일치 감지(드라이런). --src=블록 스냅샷 JSON(없으면 공개 페이지), --yt=유튜브 제목 JSON, --apply 는 라이브 미연결."""
    from sm.artifacts.store import root as artifact_root
    from sm.engines import littly_audit as la
    if a.apply:
        print("BLOCKED: 라이브 반영은 1탭 컨펌 후 scripts/littly_sync.py 로만 합니다(sm 레일은 드라이런 전용).")
        return 2
    try:
        blocks = la.load_blocks(a.src)
    except (RuntimeError, ValueError, OSError) as e:
        print("FAIL:", e)
        return 1
    yt = json.loads(Path(a.yt).read_text(encoding="utf-8")) if a.yt else None
    res = la.audit(blocks, yt)
    paths = la.save(res, artifact_root())
    print(f"점검 {res['checked']} · 불일치 {len(res['findings'])} · 패치 {len(res['patches'])}", paths)
    return 0


def cmd_blog_audit(a) -> int:
    """발행 블로그 쿠팡 상품 가격 불일치·품절·삭제 감지(드라이런). --src=아티팩트 루트(기본 공유 루트). --apply 는 라이브 미연결."""
    from sm.artifacts.store import root as artifact_root
    from sm.engines import blog_audit as ba
    if a.apply:
        print("BLOCKED: 블로그 라이브 반영은 1탭 컨펌 후 별도 경로로만 합니다(sm 레일은 드라이런 전용).")
        return 2
    base = Path(a.src) if a.src else artifact_root()
    res = ba.audit(ba.load_posts(base))
    paths = ba.save(res, artifact_root())
    print(f"글 {res['posts']} · 상품 {res['checked']} · 문제 {len(res['findings'])} · 패치 {len(res['patches'])}", paths)
    return 0


def cmd_youtube_audit(a) -> int:
    """기발행 쇼츠 품절·가격변동 패치안(드라이런). --src=영상 스냅샷 JSON. 영상 삭제 없음, --apply 는 라이브 미연결."""
    from sm.artifacts.store import root as artifact_root
    from sm.engines import youtube_audit as ya
    if a.apply:
        print("BLOCKED: 유튜브·리틀리 라이브 반영은 1탭 컨펌 후 별도 경로로만 합니다(sm 레일은 드라이런 전용).")
        return 2
    if not a.src:
        print("FAIL: --src 영상 스냅샷 JSON 필요")
        return 1
    try:
        res = ya.audit(ya.load_videos(a.src))
    except (ValueError, OSError, KeyError) as e:
        print("FAIL:", e)
        return 1
    paths = ya.save(res, artifact_root())
    print(f"영상 {res['checked']} · 문제 {len(res['findings'])} · 패치 {len(res['patches'])}", paths)
    return 0


def cmd_revenue_audit(a) -> int:
    """죽은 수익 경로 점검(드라이런): 고정댓글 누락 전수 + 네이버 클립 블로커. 댓글·업로드·로그인 시도 없음."""
    from sm.artifacts.store import root as artifact_root
    from sm.engines import revenue_audit as ra
    res = ra.audit(Path(a.src) if a.src else ROOT)
    paths = ra.save(res, artifact_root())
    print(f"고정댓글 누락 {res['pin']['open']}건(전체 {res['pin']['total']}) · 클립 블로커 {len(res['clip']['blockers'])}건", paths)
    return 0


def cmd_weekly_audit(a) -> int:
    """주간 성과표 + 포맷 폐기/제목 교체 판정(드라이런). --src=성과 JSON(없으면 data/raw 최신 스냅샷)."""
    from sm.artifacts.store import root as artifact_root
    from sm.engines import weekly_audit as wa
    try:
        data = json.loads(Path(a.src).read_text(encoding="utf-8")) if a.src else wa.load_default(ROOT)
    except (OSError, ValueError) as e:
        print("FAIL:", e)
        return 1
    res = wa.audit(data)
    paths = wa.save(res, artifact_root())
    print(f"영상 {len(res['table'])} · 플래그 {len(res['flags'])}", [f"{x['flag']}:{x.get('format') or x.get('target')}" for x in res["flags"]], paths)
    return 0


def cmd_state(_a) -> int:
    s = PassState(OUT / "state.json", _sha())
    print(json.dumps(s.data, ensure_ascii=False, indent=2))
    return 0 if s.all_pass() else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="sm")
    ap.add_argument("cmd", choices=["qa", "sample", "state", "mark", "product", "econ", "blog", "product-prep", "blog-prep", "littly-audit", "blog-audit", "youtube-audit", "revenue-audit", "weekly-audit"])
    ap.add_argument("stage", nargs="?")
    ap.add_argument("result", nargs="?", choices=["pass", "fail"])
    ap.add_argument("--note")
    ap.add_argument("--src")
    ap.add_argument("--keyword")
    ap.add_argument("--live", action="store_true", help="실수집 어댑터(공개 웹) 사용")
    ap.add_argument("--yt", help="유튜브 제목 JSON {번호: 제목}")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--format", choices=["standard", "focus25"], help="econ 포맷 게이트(기본: 주문서 format, 없으면 standard)")
    ap.add_argument("--preflight", action="store_true")
    a = ap.parse_args(argv)
    return {"qa": cmd_qa, "sample": cmd_sample, "state": cmd_state, "mark": cmd_mark, "product": cmd_product, "econ": cmd_econ, "blog": cmd_blog, "product-prep": cmd_product_prep, "blog-prep": cmd_blog_prep, "littly-audit": cmd_littly_audit, "blog-audit": cmd_blog_audit, "youtube-audit": cmd_youtube_audit, "revenue-audit": cmd_revenue_audit, "weekly-audit": cmd_weekly_audit}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
