"""#238 쇼츠 대본 자동 게이트 — 숫자·인용 보존, 예외 없음, 로그."""
import json

from ai_gateway.anti_ai_check import SAMPLES, gate_script
from ai_gateway.humanize_preserve import safe_rewrite

NUM_CASES = [
    ("대출 3억에 금리 1%p.", "대출 4억에 금리 1%p."),
    ("한 달 25만 원이 더 나가요.", "한 달 52만 원이 더 나가요."),
    ("지난달 12.4%, 이번 달 9.8%.", "지난달 12.4%, 이번 달 8.9%."),
]


def test_number_changed_uses_original():
    for before, after in NUM_CASES:
        r = safe_rewrite(before, after, kind="econ_cartoon")
        assert r["used"] == "original" and r["text"] == before, (before, after)


def test_quote_changed_uses_original():
    before = '한국은행은 "기준금리를 0.25%p 내린다"고 밝혔다.'
    after = '한국은행은 "기준금리를 0.5%p 올린다"고 밝혔다.'
    assert safe_rewrite(before, after)["used"] == "original"


def test_clean_rewrite_and_empty():
    before = "대출 3억에 금리 1%p예요. 한 달 25만 원이 더 나가요."
    after = "대출 3억에 금리 1%p예요. 매달 25만 원이 더 나가요."
    assert safe_rewrite(before, after)["used"] == "rewritten"
    assert safe_rewrite(before, None)["used"] == "original"
    assert safe_rewrite(before, "")["report"]["skipped"]


def test_gate_logs_and_never_raises(tmp_path):
    ai = next(s["text"] for s in SAMPLES if s["id"] == "ai_econ")
    r = gate_script(ai, job="t", channel="econ_short", log_dir=tmp_path)
    assert r["checked"] and r["verdict"] == "ai_tone"
    f = next(tmp_path.glob("script_gate_*.jsonl"))
    gate_script(ai, job="t", channel="econ_short", log_dir=tmp_path)
    rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2
    assert set(rows[0]) == {"ts", "job", "channel", "verdict", "score", "errors", "warnings", "rules", "used", "chars"}


def test_gate_empty():
    r = gate_script("")
    assert r["checked"] is False and r["note"]
    assert gate_script(None)["checked"] is False  # type: ignore[arg-type]
