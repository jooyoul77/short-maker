"""#264 B — livingpick_health 계획·판정. 네트워크·브라우저·LLM 0."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import livingpick_health as lh  # noqa: E402
import littly_sync  # noqa: E402

PAGE = ROOT / "tests" / "fixtures" / "littly_page_min.json"
STOCK = {"09": {"availability": "on_sale", "price": 9900, "name": "테스트 상품 아홉"},
         "07": {"availability": "sold_out", "evidence": "일시품절"}}


def args(*extra):
    return lh.build_parser().parse_args(["--offline", "--fixture", str(PAGE), "--no-llm", "--delay", "0", *extra])


@pytest.fixture
def stock_file(tmp_path):
    p = tmp_path / "stock.json"
    p.write_text(json.dumps(STOCK, ensure_ascii=False), encoding="utf-8")
    return str(p)


def test_start_limit_selection():
    blocks = json.loads(PAGE.read_text(encoding="utf-8"))["data"]["blocks"]
    assert [littly_sync.block_number(b) for b in lh.select_blocks(blocks, None, None)] == [9, 7]
    assert [littly_sync.block_number(b) for b in lh.select_blocks(blocks, 8, None)] == [9]
    assert [littly_sync.block_number(b) for b in lh.select_blocks(blocks, None, 1)] == [9]


def test_status_table():
    f = lh.classify
    assert f({"availability": "sold_out"}, 1) == "일시품절"
    assert f({"availability": "ended", "evidence": "삭제된 상품"}, 1) == "삭제"
    assert f({"availability": "ended", "evidence": "판매종료"}, 1) == "판매종료"
    assert f({"availability": "unknown"}, 1) == "차단·확인불가"
    assert f({"availability": "on_sale"}, 9900) == "가격확인불가"
    assert f({"availability": "on_sale", "price": 9900}, 9900) == "정상"
    assert f({"availability": "on_sale", "price": 9800}, 9900) == "가격차이"


@pytest.mark.parametrize("lp,delta,expect", [(9900, 400, False), (9900, 1100, True), (9900, 900, False),
                                             (30000, 1200, False), (30000, 1600, True), (30000, -1600, True)])
def test_price_threshold(lp, delta, expect):
    assert lh.should_reprice("on_sale", lp, lp + delta) is expect


def test_no_reprice_when_not_on_sale():
    assert not lh.should_reprice("sold_out", 9900, 20000)


def test_subid_cases():
    assert lh.plan_subid("https://link.coupang.com/a/test07", 7) == "https://link.coupang.com/a/test07?subId=lp07"
    assert lh.plan_subid("https://link.coupang.com/a/x?subId=abc", 7) is None
    assert lh.plan_subid("https://example.com/a", 7) is None


def test_dry_run_apply_makes_zero_api_calls_and_no_files(monkeypatch, stock_file, tmp_path, capsys):
    calls = []
    monkeypatch.setattr(littly_sync, "api_request", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(littly_sync, "get_token", lambda *a, **k: calls.append("token"))
    oj, om = tmp_path / "h.json", tmp_path / "h.md"
    rc = lh.run(args("--apply", "--dry-run", "--stock-fixture", stock_file), out_json=oj, out_md=om)
    assert rc == 0 and calls == [] and not oj.exists() and not om.exists()
    assert len(capsys.readouterr().out.strip().splitlines()) >= 5


def test_outputs_schema_and_md_five_lines(stock_file, tmp_path):
    oj, om = tmp_path / "h.json", tmp_path / "h.md"
    a = args("--stock-fixture", stock_file)
    a.offline = False   # 쓰기 산출 경로를 타게 하되 네트워크는 쓰지 않는다
    page = json.loads(PAGE.read_text(encoding="utf-8"))
    import unittest.mock as m
    with m.patch.object(littly_sync, "get_token", return_value="t"), m.patch.object(littly_sync, "api_request", return_value=page):
        assert lh.run(a, out_json=oj, out_md=om) == 0
    rep = json.loads(oj.read_text(encoding="utf-8"))
    assert rep["schema"] == "livingpick_health_v1" and rep["checked"] == 2
    assert {"at", "page_id", "mode", "dry_run", "counts", "items", "llm", "summary"} <= set(rep)
    assert set(rep["items"][0]) >= {"number", "title", "url", "resolved", "littly_price", "page_price", "delta_won",
                                    "delta_pct", "status", "availability", "evidence", "sub_id", "planned", "applied",
                                    "verify", "candidates", "error"}
    assert rep["counts"]["정상"] == 1 and rep["counts"]["일시품절"] == 1
    assert len(om.read_text(encoding="utf-8").strip().splitlines()) == 5


def test_plan_changes_only_allowed_keys_and_input_untouched():
    blocks = json.loads(PAGE.read_text(encoding="utf-8"))["data"]["blocks"]
    before = json.dumps(blocks)
    items = [{"number": 9, "url": blocks[1]["url"], "page_price": 11000, "planned": ["subid", "price"]}]
    out = lh.plan_changes(blocks, items)
    assert json.dumps(blocks) == before
    b = out[1]
    assert b["url"].endswith("?subId=lp09") and b["price"] == 11000 and b["title"] == blocks[1]["title"]


def test_llm_budget_zero_returns_none():
    assert lh.llm_json("summary", {}, lh.Budget(0)) is None
    assert lh.llm_json("summary", {}, None) is None


def test_llm_budget_cap_and_fallback_chain():
    b = lh.Budget(1)
    chain = [("a", lambda p: (_ for _ in ()).throw(RuntimeError("x"))), ("b", lambda p: '{"summary": ["1","2","3","4","5"]}')]
    assert lh.llm_json("summary", {"x": 1}, b, callers=chain)["summary"][0] == "1"
    assert b.provider == "b" and lh.llm_json("summary", {}, b, callers=chain) is None
