"""#283: 쿠팡 subId 슬롯 기준 자동 부여. 네트워크·LLM·발행 0."""
import copy
import json
from datetime import datetime

from blog_auto import checks, config, feedback, inventory, run

L = "https://link.coupang.com/a/abc"


def test_subid_for():
    assert inventory.subid_for("naver_1930") == "nb1930"
    assert inventory.subid_for("blogger_0800") == "nbbl"
    assert inventory.subid_for("new_슬롯-xyz12345") == "nbnewxyz12" or inventory.subid_for("new_슬롯-xyz12345").startswith("nbnewxyz1")
    assert inventory.subid_for("a_b") == inventory.subid_for("a_b") == "nbab"
    assert inventory.subid_for("한글") == "nb"


def test_with_subid():
    assert inventory.with_subid(L, "nb1") == L + "?subId=nb1"
    assert inventory.with_subid(L + "?a=1", "nb1") == L + "?a=1&subId=nb1"
    assert inventory.with_subid(L + "?subId=zz", "nb1") == L + "?subId=zz"
    assert inventory.with_subid(L + "#f", "nb1") == L + "?subId=nb1#f"
    assert inventory.with_subid("https://coupa.ng/x", "nb1") == "https://coupa.ng/x?subId=nb1"
    assert inventory.with_subid("https://example.com/a", "nb1") == "https://example.com/a"
    assert inventory.with_subid("", "nb1") == ""


def test_apply_subid_pure():
    items = [{"name": "a", "shortlink": L}]
    snap = copy.deepcopy(items)
    out = inventory.apply_subid(items, "naver_1930")
    assert items == snap and out[0]["shortlink"] == L + "?subId=nb1930"


def test_stamp_idempotent_and_counts():
    d = {"body_markdown": f"가 {L} 나 {L}\n", "table_rows": [["x", L], ["y", "z"]]}
    assert inventory.stamp_subids_in_draft(d, "naver_1930") == 3
    assert d["body_markdown"].count("subId=nb1930") == 2 and "subId=nb1930subId" not in d["body_markdown"]
    assert inventory.stamp_subids_in_draft(d, "naver_1930") == 0


def test_checks_integration():
    fb = feedback.load()
    prods = [{"name": "A", "shortlink": L, "price": 10000}]
    body = ("물건이 없으면 불편해요. " * 10) + f" {L}?subId=nb1930 " + config.AFFILIATE_NOTICE
    d = {"title": "로봇청소기 단점 비교", "body_markdown": body, "table_rows": [["항목", "A"]], "tags": list("abcde")}
    r = checks.run_checks(d, "naver_1930", fb, {"products": prods}, asg={"kind": "revenue", "revenue": True}, inventory=None)
    assert not [v for v in r["violations"] if v["rule_id"] in ("M-002", "M-004")]
    assert r["links"] == 1


def test_dry_run_adds_subid(tmp_path, monkeypatch):
    for n in ("REPORTS", "DRAFTS", "FACTS"):
        monkeypatch.setattr(config, n, tmp_path / n)
    monkeypatch.setattr("blog_auto.alert.SENT", tmp_path / "sent.json")
    monkeypatch.setattr("blog_auto.alert.OPEN", tmp_path / "open.json")
    monkeypatch.setattr("blog_auto.alert.config.DRIVE_REPORTS", tmp_path / "nodrive" / "a" / "b")
    monkeypatch.setattr("blog_auto.ledger.LEDGER", tmp_path / "ledger.jsonl")
    now = datetime(2026, 12, 14, 19, 31)
    items = [{"name": f"p{i}", "productId": str(i), "price": 10000 + i, "rating": 4.5, "reviews": 100, "image": "",
              "shortlink": f"https://link.coupang.com/a/k{i}", "checked_at": "2026-12-14", "theme": t}
             for i in range(3) for t in inventory.THEMES]
    inv = inventory.empty()
    inv["updated_at"] = "2026-12-14T09:00:00"
    for it in items:
        inv["themes"][it["theme"]].append(it)
    (tmp_path / "inv.json").write_text(json.dumps(inv), encoding="utf-8")
    # #389 수익형은 본문 500~800자·규격 문단이 필수다 — 여기서는 링크 삽입만 보므로 형식만 갖춘 본문을 쓴다.
    body = ("물건이 없으면 불편해요. " * 14
            + "\n\n## 실측 규격·배치 공간 가이드\n로봇청소기는 규격 미확인이라 주방 상판 60cm, 벽면 여유 5cm, 욕실 선반 25cm 기준으로 놓을 자리를 봐야 해요. 상부장 깊이 35cm 아래에는 세워 두기 어려워요. "
            + "\n\n## 활용도와 솔직한 단점\n바닥에 두면 걸리적거리고 좁은 방에서는 충전 자리가 애매해요. 먼지통을 매번 비워야 해서 손이 가고, 물걸레 모드는 바닥 재질을 가려요. 그래도 좁은 집에서는 둘 자리부터 정하는 게 순서예요. "
            + "https://link.coupang.com/a/k0\n" + config.AFFILIATE_NOTICE)
    gen = lambda p, config=None: {"text": json.dumps({"title": "로봇청소기 단점 비교", "body_markdown": body, "table_rows": [["항목", "A"], ["가격", "10,000원"]],
                                                       "tags": list("abcde")}, ensure_ascii=False), "error": None}
    deps = dict(circuit_state={"mode": "normal"}, fb=feedback.load(), cfg=config.load_schedule(), rows=[], lock_path=tmp_path / "lock", status_path=tmp_path / "status.json",
                gen=gen, review=lambda *a, **k: None, kw_fetch=lambda s: [], stock=lambda items: (items, 0),
                grounder=lambda q: {"ok": True, "text": "로봇청소기 10,000원", "urls": ["https://x"]},
                comfy=None, commit=lambda m: True, sender=lambda k, t: None, log=lambda m: None, inv_path=tmp_path / "inv.json")
    e = run.run_slot("naver_1930", now, deps=deps)
    assert e["state"] == "dry_run", e
    assert e["subid_added"] >= 1 and e["subid"] == "nb1930"
    ms = list((tmp_path / "DRAFTS").rglob("manuscript.md"))
    assert ms and "subId=nb1930" in ms[0].read_text(encoding="utf-8")
