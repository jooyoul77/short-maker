"""리빙픽 리틀리 건강검진 (#264 B).

쿠팡 재고·가격을 실측해 리틀리 번호 블록과 비교한다. --apply 는 subId 채우기·가격 재반영 2종만 자동.
품절 대체·삭제·숨김·제목 변경은 하지 않는다(리포트에 후보만 남긴다).
종료코드: 0 점검 완료 · 1 실행 오류 · 2 로그인 필요 · 3 계획 오류
"""
from __future__ import annotations

import argparse
import copy
import json
import random
import re
import sys
import time
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import littly_sync  # noqa: E402
from littly_sync import NeedsLogin, PlanError, PAGE_ID, block_number, label, plan_edit  # noqa: E402
from studio.tools import coupang_fetch as cf  # noqa: E402

SCHEMA = "livingpick_health_v1"
PRICE_DIFF_PCT_MIN = 5.0     # 리틀리 가격 대비 %
PRICE_DIFF_ABS_MIN = 1000    # 원 — 둘 중 큰 값 이상일 때만 자동 반영
SIM_MIN = 0.45
OUT_JSON = ROOT / "rendered" / "livingpick_health.json"
OUT_MD = ROOT / "rendered" / "livingpick_health.md"
SPEC_PATH = ROOT / "specs" / "livingpick_health.md"
STATUS_KEYS = ["정상", "가격차이", "일시품절", "판매종료", "삭제", "차단·확인불가", "가격확인불가"]


# ── 순수 판정 ──
def plan_subid(url: str | None, n: int) -> str | None:
    """link.coupang.com 링크에 subId 가 없으면 채운 URL, 아니면 None."""
    from urllib.parse import urlparse
    u = str(url or "")
    try:
        p = urlparse(u)
    except Exception:
        return None
    if (p.hostname or "").lower() != "link.coupang.com" or re.search(r"[?&]subId=", u):
        return None
    return f"{u}{'&' if '?' in u else '?'}subId=lp{n:02d}"


def price_threshold(littly_price: int) -> float:
    return max(littly_price * PRICE_DIFF_PCT_MIN / 100.0, PRICE_DIFF_ABS_MIN)


def price_delta(littly_price, page_price):
    """(delta_won, delta_pct) — 둘 중 하나라도 없으면 (None, None)."""
    if not littly_price or not page_price:
        return None, None
    d = int(page_price) - int(littly_price)
    return d, round(d / littly_price * 100, 1)


def should_reprice(availability: str, littly_price, page_price) -> bool:
    if availability != "on_sale" or not littly_price or not page_price:
        return False
    return abs(int(page_price) - int(littly_price)) >= price_threshold(int(littly_price))


def classify(stock: dict, littly_price) -> str:
    av = stock.get("availability")
    if av == "sold_out":
        return "일시품절"
    if av == "ended":
        return "삭제" if "삭제된 상품" in str(stock.get("evidence") or "") else "판매종료"
    if av == "on_sale":
        if not stock.get("price"):
            return "가격확인불가"
        d, _ = price_delta(littly_price, stock.get("price"))
        return "가격차이" if d else "정상"
    return "차단·확인불가"


def status_label(item: dict) -> str:
    if item["status"] == "가격차이" and item.get("delta_pct") is not None:
        return f"가격차이 {item['delta_pct']:+.1f}%"
    return item["status"]


def similarity(a: str, b: str) -> float:
    a = re.sub(r"^\[\d+\]\s*|\s+", "", a or "")
    b = re.sub(r"\s+", "", b or "")
    return SequenceMatcher(None, a, b).ratio() if a and b else 0.0


# ── LLM (3개 태스크만, 호출 수 상한) ──
class Budget:
    def __init__(self, calls: int):
        self.left, self.used, self.provider, self.tasks = calls, 0, None, []


def _task_prompt(task: str, payload: dict) -> str | None:
    try:
        text = SPEC_PATH.read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(rf"## task:{task}\n(.*?)(?=\n## task:|\Z)", text, re.S)
    if not m:
        return None
    return m.group(1).replace("{payload}", json.dumps(payload, ensure_ascii=False))


def llm_json(task: str, payload: dict, budget: Budget | None, callers=None) -> dict | None:
    """gemini → qwen3:14b → gemma4:12b. 실패·한도 소진이면 None(코드 폴백)."""
    if budget is None or budget.left <= 0:
        return None
    prompt = _task_prompt(task, payload)
    if not prompt:
        return None
    budget.left -= 1
    budget.used += 1
    chain = callers or [
        ("gemini", lambda p: _gemini(p)),
        ("qwen3:14b", lambda p: cf.call_ollama(p, model="qwen3:14b")),
        ("gemma4:12b", lambda p: cf.call_ollama(p, model="gemma4:12b")),
    ]
    for name, fn in chain:
        try:
            data = _parse_json(fn(prompt))
        except Exception:
            continue
        if isinstance(data, dict):
            budget.provider = name
            budget.tasks.append(task)
            return data
    return None


def _gemini(prompt: str) -> str:
    from studio import gemini_text
    r = gemini_text.generate(prompt, config={"temperature": 0.1, "maxOutputTokens": 1024})
    if r.get("error") or not r.get("text"):
        raise RuntimeError(r.get("error") or "empty")
    return r["text"]


def _parse_json(text) -> dict | None:
    if isinstance(text, dict):
        return text
    m = re.search(r"\{.*\}", str(text or ""), re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


# ── 요약 ──
def code_summary(items: list[dict], counts: dict) -> list[str]:
    n = len(items)
    price = [f"{label(i['number'])} {i['delta_won']:+,}원" for i in items if i["status"] == "가격차이"]
    bad = [f"{label(i['number'])} {i['status']}" for i in items if i["status"] in ("일시품절", "판매종료", "삭제", "차단·확인불가")]
    done = [f"{label(i['number'])} {'+'.join(i['planned'])}" for i in items if i["applied"]]
    planned = [f"{label(i['number'])} {'+'.join(i['planned'])}" for i in items if i["planned"] and not i["applied"]]
    todo = [f"{label(i['number'])} 대체 상품 결정" for i in items if i["status"] in ("일시품절", "판매종료", "삭제")][:3]
    if not todo and any(i["status"] == "차단·확인불가" for i in items):
        todo = ["차단·확인불가 상품은 잠시 뒤 다시 점검"]
    return [
        f"{n}건 점검, 정상 {counts['정상']}건",
        "가격 변동: " + (", ".join(price) if price else "없음"),
        "손봐야 할 상품: " + (", ".join(bad) if bad else "없음"),
        "자동 반영: " + (", ".join(done) if done else ("예정 " + ", ".join(planned) if planned else "없음")),
        "사람이 결정: " + ("; ".join(todo) if todo else "없음"),
    ]


def make_summary(items, counts, budget) -> list[str]:
    base = code_summary(items, counts)
    r = llm_json("summary", {"lines": base, "counts": counts}, budget)
    s = (r or {}).get("summary")
    if isinstance(s, list) and len(s) == 5 and all(isinstance(x, str) and x.strip() for x in s):
        return [x.strip() for x in s]
    return base


# ── 점검·계획 ──
def select_blocks(blocks: list, start: int | None, limit: int | None) -> list:
    nb = [b for b in blocks if block_number(b) is not None]
    if start is not None:
        nb = [b for b in nb if block_number(b) >= start]
    return nb[:limit] if limit else nb


def inspect(blocks, stock_fn, *, delay=0.0, jitter=0.0, sleep=time.sleep, budget=None, log=print) -> list[dict]:
    items = []
    for idx, b in enumerate(blocks):
        n = block_number(b)
        if idx and delay > 0:
            sleep(max(0.0, delay + random.uniform(-jitter, jitter)))
        url = b.get("url")
        try:
            st = stock_fn(url, n) or {}
        except Exception as e:  # 한 건 실패가 전체를 멈추지 않는다
            st = {"availability": "unknown", "error": str(e)[:200]}
        lp = b.get("price")
        d, pct = price_delta(lp, st.get("price"))
        item = {"number": n, "title": b.get("title"), "url": url, "resolved": st.get("resolved"),
                "littly_price": lp, "page_price": st.get("price"), "delta_won": d, "delta_pct": pct,
                "status": classify(st, lp), "availability": st.get("availability"), "evidence": st.get("evidence"),
                "sub_id": plan_subid(url, n) is None and "subId=" in str(url or ""), "planned": [],
                "applied": False, "verify": "skipped", "candidates": [], "error": st.get("error")}
        if plan_subid(url, n):
            item["planned"].append("subid")
        if should_reprice(item["availability"], lp, item["page_price"]):
            item["planned"].append("price")
        if st.get("name") and similarity(b.get("title"), st["name"]) < SIM_MIN:
            r = llm_json("same_product", {"littly_title": b.get("title"), "page_name": st["name"]}, budget)
            if r:
                item["same_product"] = r.get("same_product")
                item["same_product_reason"] = r.get("reason")
        if item["status"] in ("일시품절", "판매종료", "삭제"):
            r = llm_json("candidates", {"title": b.get("title"), "price": lp}, budget)
            cs = (r or {}).get("candidates")
            if isinstance(cs, list):
                item["candidates"] = [{"name": c.get("name"), "search_keyword": c.get("search_keyword"),
                                       "why": c.get("why"), "note": "확인 필요 — 자동 적용 안 함"} for c in cs[:3] if isinstance(c, dict)]
        log(f"  {label(n)} {status_label(item)}" + (f"  → {'+'.join(item['planned'])}" if item["planned"] else ""))
        items.append(item)
    return items


def plan_changes(page_blocks: list, items: list[dict]) -> list:
    """허용 2종(url=subId, price)만 메모리에서 순차 적용한 최종 blocks. 입력은 안 바꾼다."""
    blocks = copy.deepcopy(page_blocks)
    for it in items:
        ch = {}
        if "subid" in it["planned"]:
            ch["url"] = plan_subid(it["url"], it["number"])
        if "price" in it["planned"]:
            ch["price"] = it["page_price"]
        if ch:
            blocks, _ = plan_edit(blocks, it["number"], ch)
    return blocks


def _by_key(blocks):
    return {b.get("key"): b for b in blocks}


def verify_changes(token, expected: list, items) -> bool:
    got = _by_key(littly_sync.extract_page(littly_sync.api_request("GET", token))["blocks"])
    for it in items:
        if not it["planned"]:
            continue
        exp = next(b for b in expected if block_number(b) == it["number"])
        g = got.get(exp.get("key")) or {}
        if g.get("url") != exp.get("url") or g.get("price") != exp.get("price"):
            return False
    return True


def apply_changes(token, page: dict, new_blocks: list, items, sleep=time.sleep) -> str:
    """백업 → PATCH 1회 → 9초 → 재조회. 불일치면 5초 뒤 1회 재확인, 그래도 다르면 백업으로 복원."""
    littly_sync.backup_page(page)
    littly_sync.api_request("PATCH", token, {"data": {**page, "blocks": new_blocks}})
    sleep(9)
    if verify_changes(token, new_blocks, items):
        return "ok"
    sleep(5)
    if verify_changes(token, new_blocks, items):
        return "ok"
    littly_sync.api_request("PATCH", token, {"data": page})   # page 는 원본(백업과 동일)
    return "restored"


# ── 산출 ──
def build_report(items, *, mode, dry_run, llm, summary) -> dict:
    counts = {k: 0 for k in STATUS_KEYS}
    for i in items:
        counts[i["status"]] += 1
    return {"schema": SCHEMA, "at": datetime.now().isoformat(timespec="seconds"), "page_id": PAGE_ID,
            "mode": mode, "dry_run": dry_run, "checked": len(items), "counts": counts,
            "thresholds": {"price_diff_pct_min": PRICE_DIFF_PCT_MIN, "price_diff_abs_min": PRICE_DIFF_ABS_MIN},
            "items": items, "llm": llm, "summary": summary}


def write_outputs(report: dict, json_path: Path = OUT_JSON, md_path: Path = OUT_MD) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text("\n".join(f"{i}. {s}" for i, s in enumerate(report["summary"], 1)) + "\n", encoding="utf-8")


def _load_stock_fn(args, browser: bool):
    if args.stock_fixture:
        data = json.loads(Path(args.stock_fixture).read_text(encoding="utf-8"))
        return lambda url, n: data.get(f"{n:02d}") or data.get(str(n)) or {"availability": "unknown", "error": "fixture 없음"}
    return lambda url, n: cf.check_stock(url, browser=browser, blocked_wait=900)


def run(args, *, stock_fn=None, sleep=time.sleep, out_json=OUT_JSON, out_md=OUT_MD) -> int:
    mode = "apply" if args.apply else "check"
    dry = bool(args.dry_run or args.offline)
    token = None
    try:
        if args.offline:
            if not args.fixture:
                print("--offline 은 --fixture 가 필요합니다."); return 3
            payload = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
        else:
            token = littly_sync.get_token()
            payload = littly_sync.api_request("GET", token)
        page = littly_sync.extract_page(payload)
    except NeedsLogin:
        if not dry:
            write_outputs({**build_report([], mode=mode, dry_run=dry, llm={}, summary=["로그인 필요"] * 5), "status": "needs_login"}, out_json, out_md)
        print("needs_login"); return 2
    except Exception as e:
        print(f"실행 오류: {str(e)[:200]}"); return 1
    blocks = select_blocks(page.get("blocks") or [], args.start, args.limit)
    budget = Budget(0 if args.no_llm else args.llm_calls)
    stock_fn = stock_fn or _load_stock_fn(args, args.browser)
    items = inspect(blocks, stock_fn, delay=0 if args.stock_fixture else args.delay, jitter=args.jitter,
                    sleep=sleep, budget=budget)
    if args.apply:
        try:
            new_blocks = plan_changes(page["blocks"], items)
        except PlanError as e:
            print(f"계획 오류: {e}"); return 3
        if any(i["planned"] for i in items) and not dry:
            try:
                res = apply_changes(token, page, new_blocks, items, sleep=sleep)
            except NeedsLogin:
                print("needs_login"); return 2
            except Exception as e:
                print(f"쓰기 오류: {str(e)[:200]}"); return 1
            for i in items:
                if i["planned"]:
                    i["applied"] = res == "ok"
                    i["verify"] = res
        elif dry:
            for i in items:
                if i["planned"]:
                    i["verify"] = "skipped"
    summary = make_summary(items, build_report(items, mode=mode, dry_run=dry, llm={}, summary=[])["counts"], budget)
    report = build_report(items, mode=mode, dry_run=dry, summary=summary,
                          llm={"calls": budget.used, "provider": budget.provider, "tasks": budget.tasks})
    print("\n".join(f"{i}. {s}" for i, s in enumerate(summary, 1)))
    if not dry:
        write_outputs(report, out_json, out_md)
    return 0


def self_test() -> int:
    ok = True
    def check(name, cond):
        nonlocal ok
        ok &= bool(cond)
        print(("PASS " if cond else "FAIL ") + name)
    check("subId 없음→채움", plan_subid("https://link.coupang.com/a/x", 7) == "https://link.coupang.com/a/x?subId=lp07")
    check("subId ?있음→&", plan_subid("https://link.coupang.com/a/x?a=1", 7).endswith("&subId=lp07"))
    check("subId 이미 있음→불변", plan_subid("https://link.coupang.com/a/x?subId=z", 7) is None)
    check("다른 호스트→불변", plan_subid("https://example.com/a", 7) is None)
    check("임계 9,900: 400 무조치", not should_reprice("on_sale", 9900, 10300))
    check("임계 9,900: 1,100 조치", should_reprice("on_sale", 9900, 11000))
    check("임계 30,000: 1,200 무조치", not should_reprice("on_sale", 30000, 31200))
    check("임계 30,000: 1,600 조치", should_reprice("on_sale", 30000, 31600))
    check("품절은 가격 조치 없음", not should_reprice("sold_out", 9900, 20000))
    check("판정표", [classify(s, 9900) for s in (
        {"availability": "sold_out"}, {"availability": "ended", "evidence": "삭제된 상품"}, {"availability": "ended"},
        {"availability": "unknown"}, {"availability": "on_sale"}, {"availability": "on_sale", "price": 9900},
        {"availability": "on_sale", "price": 9800})] == ["일시품절", "삭제", "판매종료", "차단·확인불가", "가격확인불가", "정상", "가격차이"])
    items = inspect([{"title": "[09] x", "url": "https://link.coupang.com/a/t", "price": 9900}],
                    lambda u, n: {"availability": "on_sale", "price": 9900}, log=lambda *_: None)
    rep = build_report(items, mode="check", dry_run=True, llm={}, summary=code_summary(items, build_report(items, mode="check", dry_run=True, llm={}, summary=[])["counts"]))
    check("MD 5줄", len(rep["summary"]) == 5)
    check("JSON 키", {"schema", "at", "page_id", "mode", "dry_run", "checked", "counts", "items", "llm", "summary"} <= set(rep))
    print("self-test " + ("통과" if ok else "실패"))
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--apply", action="store_true", help="subId·가격 재반영 2종만 자동 적용")
    p.add_argument("--dry-run", action="store_true", help="계획만(리틀리 쓰기·산출 파일 0)")
    p.add_argument("--start", type=int, default=None)
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--delay", type=float, default=60.0)
    p.add_argument("--jitter", type=float, default=30.0)
    p.add_argument("--no-llm", action="store_true")
    p.add_argument("--llm-calls", type=int, default=2)
    p.add_argument("--browser", action="store_true")
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--fixture", default=None)
    p.add_argument("--stock-fixture", default=None)
    return p


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    if a.self_test:
        return self_test()
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
