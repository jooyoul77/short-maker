"""진입점: python -m blog_auto.run --slot <slot> [--date D] [--publish] [--dry-run] [--force] [--again] [--preflight] | --due
기본은 드라이런. 스케줄러만 --publish 를 준다. 실행 경로에 외부 코딩 에이전트 호출은 없다(파이썬·제미나이 API·Ollama 만)."""
from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

from studio import alerts
from studio.tools import blog_seo_gate, blogger_indexing
from . import sectioned, drive_drafts, parity
from . import muse_fallback, typed_gen
from . import (alert, checks, gates, circuit, config, draft as draft_mod, facts as facts_mod, feedback, guard, images, inventory,
               index_check, keywords, ledger, local_review, publish_blogger, publish_naver, slots)

STATE_FOR = {"llm_unavailable": "failed", "review_failed": "review_failed", "fact_check_failed": "failed"}


class Log:
    def __init__(self, path: Path | None):
        self.path = path
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, msg: str) -> None:
        key = config.get_env("GEMINI_API_KEY")
        line = f"{datetime.now():%H:%M:%S} {msg}"
        if key:
            line = line.replace(key, "***")
        print(line, flush=True)
        if self.path:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")


def default_gen(prompt, config=None):
    from studio import gemini_text
    return gemini_text.generate(prompt, config=config)


def chat_send(text: str) -> None:
    from scripts import github_chat_worker as chat
    chat.post_comment(chat.load_room(), text, "blog_auto")


def notify_result(e: dict, slot: str, day: str, *, sender=None) -> bool:
    """초안·발행 결과를 채팅방에 알린다. skipped 등은 조용히. 알림 실패는 본 작업을 막지 않는다."""
    from studio import gemini_text
    head = {"dry_run": "초안 생성 성공(발행 안 함)", "published": "발행 완료",
            "failed": "실패", "review_failed": "검수 실패"}.get(e.get("state"))
    if not head:
        return False
    lines = [f"[blog_auto] {day} {slot} {head}"]
    if e.get("title"):
        lines.append(f"제목: {e['title']} ({e.get('chars', 0):,}자, 생성 {e.get('gen_provider') or '-'})")
    if e["state"] in ("failed", "review_failed"):
        lines.append(f"사유: {e.get('error_code', '')} {str(e.get('error') or '')[:200]}")
    elif e.get("url"):
        lines.append(e["url"])
    try:
        (sender or chat_send)(gemini_text.scrub("\n".join(lines)))
        return True
    except Exception as ex:
        print("채팅방 알림 실패:", type(ex).__name__, flush=True)
        return False


def commit_state(msg: str, runner=subprocess.run) -> bool:
    paths = ["blog_auto/state/status.json", "blog_auto/state/published.md", "blog_auto/state/ledger.jsonl", "blog_auto/state/magazine.json",
             "blog_auto/state/index_health.json", "blog_auto/state/youtube_recent.json",
             "queue/alerts/latest.json", "queue/alerts/history.jsonl"]
    try:
        paths = [p for p in paths if (config.ROOT / p).exists()]
        runner(["git", "add", "--"] + paths, cwd=str(config.ROOT), check=True, capture_output=True)
        runner(["git", "commit", "-m", msg, "--"] + paths, cwd=str(config.ROOT), check=True, capture_output=True)
        runner(["git", "push", "origin", "HEAD:main"], cwd=str(config.ROOT), check=True, capture_output=True, timeout=120)
        return True
    except Exception:
        return False


def _mask(text) -> str:
    """리포트·알림에 남는 오류 문구에서 제미나이 키 값을 가린다(#321)."""
    s = str(text or "")
    key = config.get_env("GEMINI_API_KEY")
    return s.replace(key, "***") if key else s


def _archive_previous(p: Path) -> None:
    """같은 날 같은 슬롯을 다시 돌려도 앞 실행 기록이 지워지지 않게 기존 리포트를 <이름>__HHMMSS.json 으로 보존한다(#321).
    보존본 이름은 `*_report.json` 패턴에 걸리지 않는다. 실패해도 본 작업은 계속한다."""
    try:
        if not p.exists():
            return
        ts = datetime.fromtimestamp(p.stat().st_mtime).strftime("%H%M%S")
        dest = p.with_name(f"{p.stem}__{ts}{p.suffix}")
        n = 1
        while dest.exists():
            n += 1
            dest = p.with_name(f"{p.stem}__{ts}_{n}{p.suffix}")
        p.replace(dest)
    except OSError:
        pass


def _drive_copy(ms, files, day, slot, log) -> None:
    try:
        d = drive_drafts.copy_draft(ms, files, day, slot)
        if d:
            log(f"시안 복사 {d}")
    except Exception:
        pass


def write_report(rep: dict, day: str, slot: str) -> Path:
    p = config.REPORTS / f"{day.replace('-', '')}_{slot}_report.json"
    _archive_previous(p)
    config.write_json(p, rep)
    if (config.ROOT / "shorts-queue").exists():
        try:
            _archive_previous(config.DRIVE_REPORTS / p.name)
            config.write_json(config.DRIVE_REPORTS / p.name, rep)
        except OSError:
            pass
    return p


def finish(slot, day, now, entry, rows_dry, *, dry, status_path=None, commit=commit_state, record=True, alert_root=None) -> None:
    """status.json·ledger·published.md 갱신. 드라이런은 status 만 건드리지 않는다(실제 상태 보호)."""
    if dry:
        return
    prev = config.read_json(status_path or ledger.STATUS, None)
    st = ledger.build_status(prev, day, slot, entry, alert.open_errors(), now.strftime("%Y-%m-%d %H:%M:%S"))
    ledger.write_status(st, status_path)
    if record and entry["state"] in ("published", "failed", "review_failed"):
        rec = {"date": day, "slot": slot, "state": entry["state"] if entry["state"] != "review_failed" else "failed",
               "title": entry.get("title", ""), "url": entry.get("url", ""), "at": now.strftime("%H:%M"),
               "rules_hash": entry.get("rules_hash", ""), "image_count": entry.get("image_count", 0),
               "keyword": entry.get("keyword", ""), "layout": entry.get("layout", "")}
        ledger.append(rec)
        if entry["state"] == "published":
            ledger.update_published_md(rec)
            alert.clear_hard_blocks()
    aroot = alert_root or (Path(status_path).parent if status_path else None)
    if entry["state"] in ("failed", "review_failed"):
        alerts.record(entry.get("error_code") or entry["state"], slot, str(entry.get("error"))[:160], entry.get("report", ""),
                      source="blog_auto", day=day, root=aroot)
    if entry["state"] in ("published", "failed", "review_failed"):
        at = config.load_schedule().get("slots", {}).get(slot, {}).get("at", "")
        commit(alerts.take_tag(aroot) + f"[blog_auto] {day} {at} {entry['state']} {entry.get('chars', 0):,}자 {entry.get('url', '')}".strip())


def run_slot(slot: str, now: datetime, *, publish=False, force=False, again=False, preflight=False, date_str=None,
             deps: dict | None = None) -> dict:
    deps = deps or {}
    dry = not publish
    day = date_str or now.strftime("%Y-%m-%d")
    log = deps.get("log") or Log(config.LOGS / f"{now:%Y%m%d_%H%M}_{slot}.log")
    t0 = time.time()
    entry = {"state": "skipped", "title": "", "url": "", "keyword": "", "started_at": now.strftime("%H:%M:%S"), "finished_at": "",
             "duration_sec": 0, "jitter_wait_min": 0, "work_sec": 0, "attempts": 0, "chars": 0, "image_count": 0, "links": 0, "rules_hash": "", "warnings": [],
             "unverified_numbers": [], "review_model": "", "review_model_source": "", "error_code": "", "error": "", "report": "", "subid_added": 0, "subid": "", "seo_score": None, "seo_gate": "", "seo_violations": [], "blogger_index": {}, "mode": "dry" if dry else "publish"}
    fb = deps.get("fb") or feedback.load()
    entry["rules_hash"] = fb["rules_hash"]
    entry["warnings"] += fb["warnings"]
    cfg = deps.get("cfg") if deps.get("cfg") is not None else config.load_schedule()
    rows = deps.get("rows") if deps.get("rows") is not None else ledger.read()
    sender = deps.get("sender")
    status_path = deps.get("status_path")
    log(f"시작 slot={slot} day={day} mode={entry['mode']} rules_hash={fb['rules_hash']}")

    def end(state, code="", err=""):
        entry.update(state=state, error_code=code, error=err, finished_at=datetime.now().strftime("%H:%M:%S"),
                     duration_sec=round(time.time() - t0, 1))
        entry["work_sec"] = max(0.0, round(entry["duration_sec"] - entry.get("jitter_wait_min", 0) * 60, 1))
        lr = entry.pop("_local_review", None)
        rp = write_report({**entry, "day": day, "slot": slot, **({"local_review": lr} if lr else {})}, day, slot)
        entry["report"] = str(rp.relative_to(config.ROOT)) if str(rp).startswith(str(config.ROOT)) else str(rp)
        if code and not dry:
            alert.raise_error(code, slot, day, err, sender=sender, now_s=now.strftime("%Y-%m-%d %H:%M"))
        log(f"끝 state={state} code={code} {entry['duration_sec']}s report={rp}")
        if not preflight and state not in ("skipped", "outside_window", "not_active", "disabled") and deps.get("record_run", True):
            try:
                ledger.append_run(day, slot, entry, deps.get("runs_path") or (Path(status_path).parent / "runs.jsonl" if status_path else None))   # 테스트는 실제 runs.jsonl 오염 금지
            except OSError:
                pass
        if not preflight and deps.get("record_run", True) and deps.get("process_log", True):
            gates.log_process_event(slot, entry, day, file=deps.get("process_events_path"))   # 진화 로그(domain=blog)
        finish(slot, day, now, entry, rows, dry=dry or preflight, status_path=status_path, commit=deps.get("commit", commit_state))
        return entry

    # ① guard (+ #289 서킷 브레이커 모드 게이트)
    pol = circuit.policy(cfg)
    mode = circuit.current(cfg, deps.get("circuit_state"))
    entry["circuit"] = mode["mode"]
    if mode["stale"]:
        entry["warnings"].append("index_health_stale")
    blocked = guard.check(slot, now, cfg, rows, force=force, again=again, dry=dry or preflight, date_str=day,
                          allowed_slots=mode["allowed"], hold=pol["hold"])
    if blocked:
        return end(blocked)
    if (publish and not preflight and mode["mode"] == "safe" and mode["jitter_min"] > 0
            and slots.SLOTS[slot]["platform"] == "naver" and slot not in pol["exempt_slots"]
            and not ledger.is_published(day, slot, rows)):
        w = random.Random(f"{day}{slot}").randint(0, min(mode["jitter_min"], 25))
        entry["jitter_wait_min"] = int(w)
        log(f"지터 {w}분 대기 (safe)")
        deps.get("sleep", time.sleep)(w * 60)
    lock = deps.get("lock_path")
    if not guard.acquire_lock(slot, now, path=lock) :
        return end("skipped", err="다른 실행이 진행 중")
    try:
        return _pipeline(slot, now, day, dry, preflight, fb, rows, entry, end, log, deps, mode=mode)
    except Exception as e:
        log("예외: " + traceback.format_exc()[-600:])
        return end("failed", "publish_failed", f"{type(e).__name__}")
    finally:
        guard.release_lock(lock)


def _preflight_blogger(entry, end, log, deps):
    """로그인 확인 + HTML 보기 진입 + 임시저장까지만(게시 금지). LLM 을 쓰지 않는다."""
    stub = {"title": "[preflight] blog_auto 점검", "body_markdown": "점검용 임시 글입니다. 게시하지 않습니다.", "table_rows": [["항목", "값"]]}
    r = publish_blogger.publish(stub["title"], publish_blogger.build_html(stub, []), do_publish=False, driver=deps.get("blogger_driver"))
    entry.update(attempts=r["attempts"], url=r.get("url", ""))
    entry["preflight"] = "ok" if r["state"] == "preflight_ok" else "fail"
    log(f"preflight {entry['preflight']} {r.get('error_code', '')} {r.get('error', '')}")
    return end("dry_run") if entry["preflight"] == "ok" else end("failed", r.get("error_code") or "publish_failed", r.get("error", ""))


def _pipeline(slot, now, day, dry, preflight, fb, rows, entry, end, log, deps, mode=None):
    if preflight and slots.SLOTS[slot]["platform"] == "blogger":
        return _preflight_blogger(entry, end, log, deps)
    asg = slots.assignment(slot, day)
    asg["safe_mode"] = bool(mode and mode["mode"] == "safe" and asg["platform"] == "naver" and slot != "magazine_sat")
    if asg["safe_mode"]:
        asg.update(revenue=False, kind="info", chars=slots.INFO_CHARS)   # #399: 400~600 → 1,000~1,500
        if slot == "naver_1930":
            asg["degraded"] = True
            entry["warnings"].append("safe_mode_degraded_to_info")
    gen = deps.get("gen") or muse_fallback.make_muse_fallback(typed_gen.make_gen(default_gen, log=log))   # 전 단계 실패 시에만 S10+ 뮤즈(BLOG_MUSE_FALLBACK=1)
    out_dir = config.DRAFTS / f"{day.replace('-', '')}_{slot}"
    out_dir.mkdir(parents=True, exist_ok=True)
    # ② keywords
    kw = keywords.select(slot, day, fetch=deps.get("kw_fetch"), rows=rows)
    entry["warnings"] += kw["warnings"]
    keyword = kw["keyword"]
    if not keyword and slot != "magazine_sat":
        return end("failed", "keyword_duplicate", "최근 14일 발행·초안과 겹치지 않는 키워드 없음")
    if slot == "magazine_sat":
        keyword = f"{asg['theme']} Vol.{asg['vol']}"
    entry["keyword"] = keyword
    log(f"keyword={keyword} 후보={len(kw['candidates'])} source={kw.get('source', '')}")
    # ③ facts (+ 수익형 인벤토리·강등)
    products = []
    if asg["revenue"]:
        products, warn = inventory.pick(inventory.load(deps.get("inv_path")), asg.get("theme", ""), now)
        products = inventory.apply_subid(products, slot)
        if warn:
            entry["warnings"].append(warn)

    def _facts(kw_val):
        return facts_mod.collect(slot, asg["kind"], kw_val, day, grounder=deps.get("grounder", facts_mod.gemini_grounded),
                                 rss=deps.get("rss", facts_mod.news_rss), products=products,
                                 stock=deps.get("stock", facts_mod.stock_check),
                                 ref_getter=(deps.get("ref_getter") or
                                           (facts_mod.ref_brief if config.get_env("BLOG_REF_ONLINE", "1") != "0" else None))
                                 if asg["kind"] == "info" else None)

    facts = _facts(keyword)
    # #399: 상위 노출이 공식·대형 블로그로만 차 있으면 일반 블로거가 뚫기 어렵다 → 다음 후보로 한 번 더
    if asg["kind"] == "info" and not asg.get("revenue"):
        for alt in [c["keyword"] for c in kw["candidates"] if c["keyword"] != keyword][:2]:
            if not (facts.get("ref") or {}).get("crowded", {}).get("crowded"):
                break
            log(f"keyword={keyword} 는 공식·대형 블로그 점령 → 다음 후보 {alt}")
            entry["warnings"].append(f"keyword_crowded:{keyword}")
            keyword, facts = alt, _facts(alt)
            entry["keyword"] = keyword
    # 근거 0건이면 글을 쓰기 전에 다음 후보로 넘어간다(최대 2번). 끝까지 비면 아래 게이트가 그대로 중단한다.
    keyword, facts, skipped = gates.pick_keyword_with_facts(
        keyword, facts, [c["keyword"] for c in kw["candidates"]], _facts)
    for s_kw in skipped:
        log(f"keyword={s_kw} 는 근거 자료 0건 → 다음 후보로")
        entry["warnings"].append(f"keyword_no_facts:{s_kw}")
    entry["keyword"] = keyword
    entry["warnings"] += facts["warnings"]
    fg = gates.facts_gate(facts)       # facts·출처 0건이면 pass 오판 없이 즉시 중단
    if fg["block"]:
        log(f"[gate] {fg['reason']}")
        return end("review_failed", fg["code"], fg["reason"])
    st_fresh = gates.stale_check(facts, day)
    if st_fresh["stale"]:
        entry["warnings"].append("facts_stale:" + ",".join(st_fresh["why"]))
    if _parity_on() and asg["kind"] in ("info", "econ"):   # 경제 동일 기준: 1차 자료 수집 선행 게이트(Test, BLOG_PARITY=1)
        parity.collect_axes(facts, "fx" if re.search(r"환율|환전", keyword) else "econ", keyword,
                            deps.get("grounder", facts_mod.gemini_grounded))
        th = parity.facts_thin(facts, "fx" if re.search(r"환율|환전", keyword) else "econ")
        if th["thin"]:
            entry["warnings"].append("facts_thin")
            log(f"facts_thin 채운 축 {th['filled']}/{th['need']} → 초안 생성 차단")
            return end("facts_failed", "facts_failed", f"자료 축 {th['filled']}/{th['need']}")
    if asg["revenue"] and not facts["products"]:
        asg.update(revenue=False, degraded=True, kind="info", chars=slots.INFO_CHARS)
        entry["warnings"].append("revenue_degraded_to_info")
        log("수익형 → 링크 없는 정보글로 강등")
    # ④ draft
    res = draft_mod.make_draft(slot, asg, facts, fb, gen=gen, review=deps.get("review", draft_mod.local_review.review),
                               safe=asg["safe_mode"], keyword=keyword)
    entry["gen_provider"] = res.get("gen_provider") or ""
    cs = sectioned.CALL_SECS
    log(f"[gen] provider={entry['gen_provider'] or '-'} review_sec={draft_mod.LAST_REVIEW_SEC:.0f} calls={len(cs)} call_sum={sum(cs):.0f}s call_max={max(cs, default=0):.0f}s")
    entry["warnings"] += [w for w in res["warnings"] if w not in entry["warnings"]]
    rv = res.get("review")
    model, source = ((rv or {}).get("model"), (rv or {}).get("source")) if (rv or {}).get("model") else local_review.last_pick()
    entry["review_model"], entry["review_model_source"] = model, source
    entry["local_review_warn"] = len(((rv or {}).get("violations") or [])) - len(res.get("local_block") or [])
    if entry["local_review_warn"] > 0:      # #398b: 되뇌기·근거 없는 지적은 경고로 남겨 사후에 볼 수 있게
        entry["warnings"].append(f"local_review_warn:{entry['local_review_warn']}")
    entry["_local_review"] = {"model": model, "source": source, "verdict": (rv or {}).get("verdict", "unavailable"),
                              "violations": (rv or {}).get("violations", []), "muse": (rv or {}).get("muse")}
    log(f"[review] model={model or '-'} source={source} verdict={entry['_local_review']['verdict']}")
    if res["status"] != "ok":
        d = res.get("draft") or {}
        entry["title"] = d.get("title", "")
        if res.get("checks"):
            entry["unverified_numbers"] = res["checks"]["unverified_numbers"]
            entry["chars"] = res["checks"]["chars"]
        (out_dir / "draft_failed.json").write_text(json.dumps({"draft": d, "checks": res.get("checks")}, ensure_ascii=False, indent=2), encoding="utf-8")
        err = str(res.get("block_summary") or "") or "; ".join(v["msg"] for v in (res.get("checks") or {}).get("block", []))[:200]
        if not err and res.get("error"):  # #321: 제미나이 실패 사유를 리포트에 남긴다
            err = _mask(res["error"])[:300]
        return end(STATE_FOR[res["status"]], res["status"], err)
    d, ck = res["draft"], res["checks"]
    for gname, g in (("verdict", gates.review_verdict_gate(rv, draft_mod.local_violations(rv, fb, slot, d)[0])), ("tense", gates.tense_gate(d, st_fresh, slot)),
                     ("leak", gates.leak_gate(d)), ("it_topic", gates.it_topic_gate(slot, keyword, d))):
        if g.get("block"):
            entry["title"], entry["chars"] = d.get("title", ""), ck.get("chars", 0)
            log(f"[gate:{gname}] {g.get('reason', '')}")
            return end("review_failed", g.get("code") or "review_failed", g.get("reason", gname))
    entry["subid_added"] = int(res.get("subid_added") or 0) + inventory.stamp_subids_in_draft(d, slot)
    if asg.get("revenue"):
        entry["subid"] = inventory.subid_for(slot)
    if entry["subid_added"]:
        log(f"subId +{entry['subid_added']} ({inventory.subid_for(slot)})")
    (out_dir / "draft.json").write_text(json.dumps({"draft": d, "checks": ck, "review": rv}, ensure_ascii=False, indent=2), encoding="utf-8")
    entry["draft_path"] = str(out_dir / "draft.json")
    entry.update(title=d["title"], chars=ck["chars"], links=ck["links"], unverified_numbers=ck["unverified_numbers"])
    entry["warnings"] += [v["msg"] for v in ck["warn"]][:6]
    (out_dir / "facts.json").write_text(json.dumps(facts, ensure_ascii=False, indent=2), encoding="utf-8")
    # ⑥ images
    n = ledger.pick_image_count(slot, day, rows)
    layout = ledger.pick_layout(day, slot, rows)
    img = images.build(out_dir, d, facts, n, layout, seed=now.toordinal(), comfy=deps.get("comfy", images.comfy_cover),
                       product_urls=[p.get("image") for p in facts["products"] if p.get("image")] or None,
                       real_photos=deps["real_photos"] if "real_photos" in deps else images.real_photo_paths(day),
                       revenue=bool(asg.get("revenue")), spec_confirmed=bool(facts.get("spec_ok")),
                       spec_line=str(facts.get("spec_text") or "").replace("\n", " ")[:80])
    entry["warnings"] += img["warnings"]
    entry.update(place_caption=(img.get("captions") or {}).get("place", ""), spec_confirmed=bool(facts.get("spec_ok")),
                 spec_ok=facts.get("spec_ok"))
    entry["image_count"], entry["layout"] = img["count"], ledger.layout_signature(layout)
    log(f"이미지 {img['count']}장: " + ", ".join(p.name for _, p in img["files"]))
    ck2 = checks.run_checks(d, slot, fb, facts, image_count=img["count"], asg=asg, safe=asg["safe_mode"], keyword=keyword)
    if ck2["block"]:
        return end("review_failed", "review_failed", "; ".join(v["msg"] for v in ck2["block"])[:200])
    if _parity_on() and asg["kind"] in ("info", "econ"):   # Test: 6단·근거3분류·행동표 검사 + 비교/체크리스트 카드 + 컨펌 패키지
        pr = _parity_report(out_dir, d, img, entry)
        if pr["reject"]:
            entry["warnings"].append("parity_rejected")
            log(f"[parity] 반려: {pr['reject']}")
            if not dry:
                return end("review_failed", "parity_rejected", "; ".join(pr["reject"])[:200])
    # ⑦ publish
    def seo_record(sg):
        entry.update(seo_score=sg["score"], seo_gate="pass" if sg["pass"] else "block",
                     seo_violations=[v["msg"] for v in sg["block"] + sg["warn"]][:6])

    def seo_fail(sg):
        return end("review_failed", "seo_gate_failed", "; ".join(v["msg"] for v in sg["block"][:3])[:300])

    if asg["platform"] == "naver":
        sg = (deps.get("seo_gate") or blog_seo_gate.gate)(d, slot, fb=fb)
        seo_record(sg)
        log(f"[seo] score={sg['score']} pass={sg['pass']}")
        if not sg["pass"]:
            return seo_fail(sg)
        ms = publish_naver.write_manuscript(out_dir, d, asg, img["files"], entry["rules_hash"], captions=img.get("captions"))
        entry["manuscript"] = str(ms)
        log(f"원고 {ms}")
        _drive_copy(ms, img["files"], day, slot, log)
        if dry:
            return end("dry_run")
        r = publish_naver.publish(ms, d["title"], keyword, runner=deps.get("poster"), rss=deps.get("rss_titles", publish_naver.rss_titles))
        entry.update(attempts=r["attempts"], url=r.get("url", ""))
        if r["state"] == "published":
            entry["verify"] = publish_naver.verify(r.get("report", {}), d, img["count"], asg["revenue"])
            return end("published")
        if r["state"] == "already_published":
            return end("already_published")
        return end("failed", r["error_code"], r.get("error") or "발행 실패")
    # blogger
    graphs = images.econ_charts(out_dir, d.get("table_rows") or []) if not any(k.startswith("graph") for k, _ in img["files"]) else []
    urls = None
    if graphs and not dry and not preflight:
        urls = (deps.get("push_assets") or publish_blogger.push_assets)(graphs, day)
        if urls is None:
            entry["warnings"].append("blogger_images_local_only")
    imgs = list(zip(urls or [], ["지표 그래프"] * len(urls or []))) if urls else []
    try:
        prev = (deps.get("recent_posts") or blog_seo_gate.fetch_recent_posts)()
    except Exception:
        prev = []
        entry["warnings"].append("prev_missing")
    d["_prev_links"] = [{"url": x["url"], "title": x["title"]} for x in prev if x.get("published") != day][:2]
    vid = None
    try:
        vids = (deps.get("load_videos") or blog_seo_gate.load_videos)()
        vid = blog_seo_gate.pick_video(d, vids)
        if not vids:
            entry["warnings"].append("video_rss_failed")
    except Exception:
        entry["warnings"].append("video_rss_failed")
    if vid:
        entry["cross_video"] = {"video_id": vid["video_id"], "match": vid["match"]}
    it_slot = slots.is_it_slot(slot)    # IT 글에는 경제 채널 안내·투자 면책을 붙이지 않는다(지난 글 링크는 이 블로그 자신의 내부 링크라 유지: SEO-B05)
    html_body = publish_blogger.build_html(d, imgs, prev_links=d["_prev_links"], video=vid, econ_footer=not it_slot)
    sg = (deps.get("seo_gate") or blog_seo_gate.gate)(d, slot, html_text=html_body, prev_posts=prev, fb=fb)
    seo_record(sg)
    log(f"[seo] score={sg['score']} pass={sg['pass']}")
    if not sg["pass"]:
        return seo_fail(sg)
    hp = out_dir / "blogger.html"
    hp.write_text(html_body, encoding="utf-8")
    entry["manuscript"] = str(hp)
    _drive_copy(hp, img["files"], day, slot, log)
    if dry and not preflight:
        return end("dry_run")
    r = publish_blogger.publish(d["title"] if not preflight else f"[preflight] {d['title']}", html_body, do_publish=not preflight,
                                driver=deps.get("blogger_driver"), feed=deps.get("feed", publish_blogger.feed_has))
    entry.update(attempts=r["attempts"], url=r.get("url", ""))
    if r["state"] == "preflight_ok":
        entry["preflight"] = "ok"
        return end("dry_run")
    if r["state"] == "published":
        try:
            entry["blogger_index"] = (deps.get("index_submit") or blogger_indexing.submit_one)(r.get("url") or "") or {}
        except Exception as e:
            entry["blogger_index"] = {}
            entry["warnings"].append(f"blogger_index_failed:{type(e).__name__}")
        return end("published")
    if preflight:
        entry["preflight"] = "fail"
    return end("failed", r["error_code"], r.get("error", ""))


MANUSCRIPT = "manuscript.md"


def _front_matter(path: Path) -> dict:
    """`---` 머리말에서 title·keyword 만 읽는다(포스터를 import 하지 않는다)."""
    out = {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return out
    if not text.startswith("---"):
        return out
    end = text.find("\n---", 4)
    for ln in text[4:end].split("\n") if end > 0 else []:
        m = re.match(r"^([A-Za-z_가-힣]+)\s*:\s*(.*)$", ln)
        if m and m.group(1) in ("title", "keyword", "tags"):
            out[m.group(1)] = m.group(2).strip()
    return out


def _parity_on() -> bool:
    return config.get_env("BLOG_PARITY", "0") == "1"


def _parity_report(out_dir: Path, d: dict, img: dict, entry: dict) -> dict:
    """BLOG_PARITY=1 전용. 검사 결과·카드·컨펌 패키지를 만들고 parity_report.json 에 남긴다(발행과 무관)."""
    from . import images as im
    body = d.get("body_markdown", "")
    reject = [f"structure_missing:{s}" for s in parity.check_structure(body)]
    reject += parity.check_basis(d.get("fact_used") if isinstance(d.get("fact_used"), list) and d.get("fact_used")
                                 and isinstance(d["fact_used"][0], dict) else [])
    reject += parity.check_actiontable(body)
    files = [Path(p) for _, p in img["files"]]
    cards = []
    try:
        rows = d.get("table_rows") or []
        if rows:
            cards.append(im.compare_card(out_dir / "card_compare.png", d.get("title", ""), rows))
        items = re.findall(r"^\s*[-*]\s*\[[ xX]\]\s*(.+)$", body, re.M)[:6]
        if items:
            cards.append(im.checklist_card(out_dir / "card_checklist.png", d.get("title", ""), items))
    except Exception as e:
        entry["warnings"].append(f"parity_card_failed:{type(e).__name__}")
    charts = sorted(str(p) for p in out_dir.glob("graph*.png"))
    fu = [f for f in (d.get("fact_used") or []) if isinstance(f, dict)]
    pkg = parity.build_confirm_package(out_dir, body, files + cards, fu, list(entry.get("warnings") or []))
    rep = {"reject": reject, "pass": not reject, "plan": parity.image_plan(d.get("title", ""), d.get("keyword", ""), body[:300]),
           "cards": [str(c) for c in cards], "charts": charts, "confirm": pkg, "draft": str(out_dir / "draft.json")}
    (out_dir / "parity_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


def approve_slot(slot: str, day: str, now: datetime, *, deps: dict | None = None) -> dict:
    """#399 컨펌 후 발행: 이미 만들어 둔 초안(manuscript.md)을 **그대로** 1회 발행한다.

    새로 쓰지 않고(LLM 0회), 지터도 걸지 않는다. 발행 성공/실패만 원장에 남긴다.
    """
    deps = deps or {}
    ms = config.DRAFTS / f"{day.replace('-', '')}_{slot}" / MANUSCRIPT
    entry = {"state": "approve_failed", "title": "", "url": "", "keyword": "", "chars": 0, "links": 0, "attempts": 0,
             "image_count": 0, "rules_hash": "", "error_code": "", "error": "", "report": "", "approved": True,
             "mode": "approve", "started_at": now.strftime("%H:%M:%S"), "finished_at": "", "duration_sec": 0,
             "warnings": [], "preview": str(ms)}
    if not ms.exists():
        entry["error"] = f"원고 없음: {ms}"
        return entry
    gate = parity.approve_gate(ms.parent)   # 컨펌 패키지 요구 글은 시안 사인 전 발행 금지
    if not gate["ok"]:
        entry["error"] = f"컨펌 게이트: {gate['reason']}"
        entry["error_code"] = "confirm_required"
        return entry
    meta = _front_matter(ms)
    title = meta.get("title") or ms.parent.name
    keyword = meta.get("keyword") or ""
    entry.update(title=title, keyword=keyword, chars=len(ms.read_text(encoding="utf-8")),
                 image_count=len(re.findall(r"!\[[^\]]*\]\([^)]+\)", ms.read_text(encoding="utf-8"))))
    r = publish_naver.publish(ms, title, keyword, runner=deps.get("poster"),
                              rss=deps.get("rss_titles", publish_naver.rss_titles))
    entry.update(attempts=r.get("attempts", 0), url=r.get("url", ""))
    if r["state"] == "published":
        entry["state"] = "published"
        entry["verify"] = publish_naver.verify(r.get("report", {}), {"title": title, "tags": []}, entry["image_count"], False)
    elif r["state"] == "already_published":
        entry["state"] = "already_published"
    else:
        entry.update(state="failed", error_code=r.get("error_code") or "publish_failed",
                     error=(r.get("error") or "발행 실패")[:200])
    entry["finished_at"] = datetime.now().strftime("%H:%M:%S")
    p = write_report({**entry, "day": day, "slot": slot}, day, slot)
    entry["report"] = str(p.relative_to(config.ROOT)) if str(p).startswith(str(config.ROOT)) else str(p)
    finish(slot, day, now, entry, deps.get("rows") or ledger.read(), dry=False,
           status_path=deps.get("status_path"), commit=deps.get("commit", commit_state))
    print(f"approve {slot} {day} state={entry['state']} url={entry['url']}", flush=True)
    return entry


def set_blogger_enabled(ok: bool) -> None:
    cfg = config.load_schedule()
    sc = cfg.setdefault("slots", {}).setdefault("blogger_0800", {})
    sc["enabled"] = bool(ok)
    config.write_json(config.SCHEDULE_FILE, cfg)


def _is_check_time(now, cfg=None) -> bool:
    ic = (cfg or config.load_schedule()).get("index_check") or {}
    try:
        hh, mm = str(ic.get("run_at", "22:00")).split(":")
        t = now.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
    except ValueError:
        return False
    return bool(ic.get("enabled")) and abs((now - t).total_seconds()) <= 10 * 60


def _maybe_index_check(now, refresh=None, force=False) -> bool:
    """발행 실행 전 노출 점검 1회(마지막 점검 후 min_interval_min 이상일 때만). 어떤 예외도 삼킨다."""
    try:
        cfg = config.load_schedule()
        ic = cfg.get("index_check") or {}
        if not ic.get("enabled"):
            return False
        chk = circuit.parse_ts(circuit.load().get("checked_at"))
        if chk and not force and (now - chk).total_seconds() < int(ic.get("min_interval_min", 300)) * 60:
            return False
        out = (refresh or index_check.refresh)(cfg)
        print("index_check:", (out.get("summary") or [""])[0], "mode=", out.get("mode"), flush=True)
        return True
    except Exception as e:
        print("index_check 건너뜀:", type(e).__name__, flush=True)
        return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="blog_auto 실행 (기본 드라이런)")
    ap.add_argument("--slot", choices=list(slots.SLOTS))
    ap.add_argument("--due", action="store_true", help="지금 시각 ±window 안의 슬롯을 스스로 찾는다")
    ap.add_argument("--date")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--again", action="store_true")
    ap.add_argument("--preflight", action="store_true")
    ap.add_argument("--approve", action="store_true", help="#399: 이미 만든 초안(manuscript.md)을 그대로 발행(컨펌 후)")
    ap.add_argument("--review-model", help="검수 모델 강제 지정(BLOG_REVIEW_MODEL·schedule.review_model 보다 우선)")
    a = ap.parse_args(argv)
    if a.review_model:
        local_review.OVERRIDE = a.review_model
    now = config.now_kst()
    publish = a.publish and not a.dry_run
    if publish and a.due and config.load_schedule().get("autopublish") is False:
        # #399: 스케줄 자동 발행을 꺼 둔다 — 초안·미리보기만 만들고 사람 컨펌(--approve) 뒤에 발행.
        print("autopublish=false → 초안만 만든다(발행하려면 --slot <슬롯> --approve)", flush=True)
        publish = False
    if a.due:
        todo = slots.due_slots(now, config.load_schedule())
        if not todo:
            if publish and _is_check_time(now):          # 22:00 트리거(같은 작업)는 발행 대신 노출 점검만 한다
                _maybe_index_check(now, force=True)
                return 0
            print("지금 시각에 해당하는 슬롯 없음")
            return 0
    elif a.slot:
        todo = [a.slot]
    else:
        ap.error("--slot 또는 --due 필요")
    if a.approve:
        code = 0
        for s in todo:
            e = approve_slot(s, a.date or now.strftime("%Y-%m-%d"), now)
            if e["state"] not in ("published", "already_published"):
                code = 1
        return code
    code = 0
    if publish:
        _maybe_index_check(now)
    for s in todo:
        e = run_slot(s, now, publish=publish, force=a.force, again=a.again, preflight=a.preflight, date_str=a.date)
        if a.preflight:
            ok = e.get("preflight") == "ok"
            set_blogger_enabled(ok)
            if not ok:
                alert.raise_error("blogger_needs_setup", s, now.strftime("%Y-%m-%d"), e.get("error", ""), now_s=now.strftime("%Y-%m-%d %H:%M"))
            print("preflight", "OK" if ok else "FAIL", e.get("error_code"))
        else:
            notify_result(e, s, a.date or now.strftime("%Y-%m-%d"))
        if e["state"] in ("failed", "review_failed"):
            code = 1
    return code


if __name__ == "__main__":
    sys.exit(main())
