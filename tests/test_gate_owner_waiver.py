import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_gateway import quality_gate as qg  # noqa: E402


def _cuts():
    return [{"cut": 2, "reasons": [{"type": "mispronounced", "detail": "x"}]},
            {"cut": 5, "reasons": [{"type": "mispronounced", "detail": "y"}]},
            {"cut": 8, "reasons": [{"type": "mispronounced"}, {"type": "number_subtitle"}]}]


def _w(tmp_path, **kw):
    v = tmp_path / "a.mp4"
    v.write_bytes(b"")
    (tmp_path / "a.owner_listen.json").write_text(json.dumps(
        {"owner": "주열님", "confirmed_at": "2026-12-31", "cuts": [2, 8], **kw}), encoding="utf-8")
    return v


def test_waives_only_mispronounced_on_listed_cuts(tmp_path):
    kept, waived = qg._apply_owner_listen_waiver(_cuts(), _w(tmp_path))
    assert [c["cut"] for c in kept] == [5, 8]                    # 컷2 면제, 컷5(목록 밖) 유지
    assert [r["type"] for r in kept[1]["reasons"]] == ["number_subtitle"]   # 숫자 사유는 면제 안 함
    assert {w["cut"] for w in waived} == {2, 8}


def test_no_file_or_incomplete_file_waives_nothing(tmp_path):
    v = tmp_path / "b.mp4"
    v.write_bytes(b"")
    assert qg._apply_owner_listen_waiver(_cuts(), v) == (_cuts(), [])
    v2 = _w(tmp_path, owner="")
    assert qg._apply_owner_listen_waiver(_cuts(), v2)[1] == []
