"""#295 1차 필터 차단 -> qc_failed 기록."""
import json

from studio import worker
from studio.queue import model


def test_gate_block_records_qc_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "ROOT", tmp_path)
    monkeypatch.setattr("ai_gateway.quality_gate.check_shorts_order",
                        lambda o: {"passes": False, "reasons": ["첫 컷 너무 김"], "metrics": {}})
    q = tmp_path / "q"
    (q / "failed").mkdir(parents=True)
    assert worker.quality_gate_ok(q, "x", {"output_name": "x"}, None) is False
    d = json.loads((tmp_path / "queue/alerts/latest.json").read_text(encoding="utf-8"))
    assert d["kind"] == "qc_failed" and d["subject"] == "x" and d["report_path"] == "rendered/gate_rejected_x.json"
