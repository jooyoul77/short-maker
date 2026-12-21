"""CNN 경제 쇼츠 표준 게이트: 전환 8프레임 이상 · S1~S6 6컷."""
import copy
import json
from pathlib import Path

from sm.engines import gate

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "docs" / "reports"


def _load(rel):
    return json.loads((REPORTS / rel).read_text(encoding="utf-8"))


def test_cnn_props_gate():
    good = _load("sian_ant_ndx_20261221/props.json")
    assert gate.check_cnn_standard(good) == []
    bad = copy.deepcopy(good); bad["format"]["transition_frames"] = 1
    assert any("transition_frames" in e for e in gate.check_cnn_standard(bad))
    bad = copy.deepcopy(good); del bad["format"]["transition_frames"]
    assert any("transition_frames" in e for e in gate.check_cnn_standard(bad))
    bad = copy.deepcopy(good); bad["shots"] = bad["shots"] + bad["shots"][:5]  # 11컷 분할
    r = gate.check_cnn_standard(bad)
    assert any("S1~S6" in e for e in r) and all(e.startswith("QA_FAILED") for e in r)
    other = copy.deepcopy(bad); other["renderer"]["skin"] = "dark"
    assert gate.check_cnn_standard(other) == []  # CNN 스킨이 아니면 대상 아님


def test_cnn_contract_gate():
    good = _load("sian_contract.json")
    for c in good["cuts"]:
        c["real_media"]["source"] = "x.mp4"
    assert gate.check_sian_contract(good) == []
    bad = copy.deepcopy(good); bad["format"]["transition_frames"] = 1
    assert any("transition_frames" in e for e in gate.check_sian_contract(bad))
    bad = copy.deepcopy(good); bad["cuts"].append(dict(bad["cuts"][-1], id="S7"))
    assert any("S1~S6" in e for e in gate.check_sian_contract(bad))
