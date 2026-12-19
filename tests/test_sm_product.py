"""sm 제품 쇼츠 어댑터 계약: 네트워크·GPU·Remotion 불필요."""
from pathlib import Path

import pytest

from sm.collectors import product_short as col
from sm.engines import product as eng
from sm.publishers import adapters

ORDER = Path(__file__).resolve().parents[1] / "sm" / "samples" / "product_order.json"


def test_order_loads_and_gate_runs():
    o = col.load_product_order(ORDER)
    assert o["title"]
    assert "passes" in col.script_gate(o)
    assert col.script_lines(o)


def test_tts_plan_normalizes_and_keys():
    p = eng.tts_plan(["23800원 특가"])
    assert p[0]["tts_text"] != p[0]["text"] and len(p[0]["key"]) > 8
    assert p[0]["key"] == eng.tts_plan(["23800원 특가"])[0]["key"]


def test_publish_blocked_in_test_env(monkeypatch):
    monkeypatch.delenv("SM_ENV", raising=False)
    with pytest.raises(PermissionError):
        adapters.publish("youtube", Path("x.mp4"))
    with pytest.raises(PermissionError):
        adapters.publish("youtube", Path("x.mp4"), confirmed=True)
