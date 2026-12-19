"""죽은 수익 경로 복구 점검(감사 §0·§6-1) — 읽기 전용 드라이런. 댓글·업로드·로그인 시도 없음.

1) 고정댓글 누락: state/publish_status.json + rendered/*_upload_report.json 전수 → 복구 패치 목록
   (실제 댓글은 1탭 컨펌 후 `python scripts/pin_retry.py --run`)
2) 네이버 클립: publish_bundle ledger·클립 리포트·--dump-form 덤프·셀렉터 근거를 읽어 블로커/연결 조건 보고
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BAD = ("published_pin_failed", "published_pin_unverified")
GOOD = ("pinned_ok", "already_pinned")


def _j(p: Path):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def pin_missing(root: Path = ROOT) -> dict:
    items: dict[str, dict] = {}
    st = _j(root / "state" / "publish_status.json") or {}
    for ch in (st.get("channels") or {}).values():
        for it in ch.get("items") or []:
            if it.get("status") in BAD:
                items[it["episode"]] = {"episode": it["episode"], "status": it["status"], "url": it.get("url", ""),
                                        "at": it.get("at", ""), "source": "publish_status"}
    for p in (root / "rendered").glob("*_upload_report.json"):
        d = _j(p) or {}
        if d.get("status") in BAD:
            ep = p.name[: -len("_upload_report.json")]
            items.setdefault(ep, {"episode": ep, "status": d["status"], "url": d.get("url", ""), "at": "", "source": "upload_report"})
            items[ep]["pin_fix"] = (d.get("pin_fix") or {}).get("result", "")
            items[ep]["reason"] = str((d.get("pin_fail") or {}).get("reason", ""))[:120]
    rows = sorted(items.values(), key=lambda r: r.get("at", ""))
    for r in rows:
        r["recovered"] = r.get("pin_fix", "") in GOOD
        r["patch"] = {"action": "pin_comment", "cmd": f"python scripts/pin_retry.py --run --episode {r['episode']}",
                      "needs": "1탭 컨펌(유튜브 라이브 댓글)"}
    open_ = [r for r in rows if not r["recovered"]]
    return {"total": len(rows), "open": len(open_), "recovered": len(rows) - len(open_), "items": rows}


def clip_state(root: Path = ROOT) -> dict:
    led = (_j(root / "state" / "publish_bundle_ledger.json") or {}).get("items", {})
    clip_items = {k: v for k, v in led.items() if v.get("clip") or any(r.get("name") == "clip" for r in v.get("results", []))}
    rep = _j(root / "rendered" / "naver_clip_upload_report.json") or {}
    blockers: list[dict] = []
    if rep.get("status") in ("invalid_spec", "needs_login", "needs_verification", "blocked", "fail"):
        blockers.append({"id": f"report_{rep['status']}", "detail": "; ".join(map(str, rep.get("errors") or [])) or rep["status"]})
    for k, v in led.items():
        if v.get("status") == "needs_login" or v.get("littly") == "needs_login":
            blockers.append({"id": "littly_needs_login", "detail": f"{k}: 리틀리 로그인 필요(클립 동시 발행 순서상 littly 선행)"})
        c = v.get("clip") or {}
        if c.get("state") == "failed":
            blockers.append({"id": "clip_failed", "detail": f"{k}: {c.get('status')}"})
    src = root / "studio" / "uploaders" / "naver_clip_uploader.py"
    unverified, verified = [], []
    if src.is_file():
        text = src.read_text(encoding="utf-8")
        m = re.search(r"^SEL:[^\n]*=\s*\{(.*?)^\}", text, re.S | re.M)
        block = m.group(1) if m else ""
        prev_dump = False
        for ln in block.splitlines():
            s = ln.strip()
            if s.startswith("#"):
                prev_dump = True
                continue
            km = re.match(r'"(\w+)"\s*:', s)
            if km:
                (verified if prev_dump else unverified).append(km.group(1))
                prev_dump = False
    for key in unverified:
        blockers.append({"id": "selector_unverified", "detail": f"셀렉터 '{key}' 는 --dump-form 실측 근거 없음 → dump 후 확정"})
    dumps = sorted((root / "output" / "naver_clip").glob("dump_*.json")) if (root / "output" / "naver_clip").is_dir() else []
    login_dumps = [d for d in dumps if d.name.endswith("login_check.json")]
    sess = None
    if login_dumps:
        d = _j(login_dumps[-1]) or {}
        sess = {"file": login_dumps[-1].name, "url": d.get("url", ""),
                "logged_in": "nid.naver.com" not in str(d.get("url", ""))}
        if not sess["logged_in"]:
            blockers.append({"id": "clip_session_expired", "detail": "마지막 로그인 확인 덤프가 로그인 페이지 — 사람이 로그인 후 --only clip --clip-login-check"})
    else:
        blockers.append({"id": "clip_session_unknown", "detail": "로그인 확인 덤프 없음 — --only clip --clip-login-check 필요"})
    cond = ["1) `--only clip --clip-login-check` 로 세션 확인(로그인 풀림이면 사람이 로그인; 도구는 비번·QR·캡차 미입력)",
            "2) `--dump-form --video <mp4>` 로 쇼핑커넥트 상품 태그·AI 표시·등록 버튼 DOM 덤프 후 셀렉터 확정",
            "3) 영상 파일 경로 존재 + 스펙 product_name(--clip-product) + 검수 대본(--clip-order) 준비",
            "4) 리틀리 단계 done 이어야 번들 순서(littly→clip) 통과, 하루 1편·초안 제한 준수",
            "5) 실제 등록은 1탭 컨펌 후에만(본 감사는 클릭·등록 없음)"]
    return {"ledger_clip_items": len(clip_items), "last_report": {k: rep.get(k) for k in ("mode", "status", "ok", "published")},
            "session": sess, "dump_files": len(dumps), "selectors_verified": verified, "selectors_unverified": unverified,
            "blockers": blockers, "conditions": cond, "ready": not blockers}


def audit(root: Path = ROOT) -> dict:
    return {"generated_at": datetime.now().isoformat(timespec="seconds"), "pin": pin_missing(root), "clip": clip_state(root)}


def render_md(res: dict) -> str:
    p, c = res["pin"], res["clip"]
    out = [f"# 수익 경로 복구 점검 ({res['generated_at']})", "",
           f"## 고정댓글 누락 {p['open']}건 (전체 {p['total']} · 복구됨 {p['recovered']})", "",
           "| 에피소드 | 상태 | URL | 복구 명령(1탭 컨펌 후) |", "|---|---|---|---|"]
    out += [f"| {r['episode']} | {'복구됨' if r['recovered'] else r['status']} | {r['url']} | `{r['patch']['cmd']}` |" for r in p["items"]]
    out += ["", f"## 네이버 클립 — {'연결 가능' if c['ready'] else '블로커 ' + str(len(c['blockers'])) + '건'}", ""]
    out += [f"- [{b['id']}] {b['detail']}" for b in c["blockers"]] or ["- 없음"]
    out += ["", "### 클립 동시 발행 연결 조건", *c["conditions"], ""]
    return "\n".join(out)


def save(res: dict, out_dir: Path, stamp: str | None = None) -> dict:
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    j, m = out_dir / f"revenue_audit_{stamp}.json", out_dir / f"revenue_audit_{stamp}.md"
    j.write_text(json.dumps({"confirm": "1탭 컨펌 전 라이브 댓글·업로드 금지", **res}, ensure_ascii=False, indent=1), encoding="utf-8")
    m.write_text(render_md(res), encoding="utf-8")
    return {"json": str(j), "md": str(m)}
