import copy
import json
import shutil
from pathlib import Path

import pytest

from sm.engines import gate, remotion_still

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "docs" / "reports" / "sian_contract.json"


def _good():
    d = json.loads(CONTRACT.read_text(encoding="utf-8"))
    for c in d["cuts"]:
        c["real_media"]["source"] = "x.mp4"
    return d


@pytest.mark.parametrize("env", ["test", "qa"])
def test_gate_pass_and_fail(env, monkeypatch):
    monkeypatch.setenv("SM_ENV", env)
    good = _good()
    assert gate.check_sian_contract(good) == []
    bad = copy.deepcopy(good); bad["renderer"] = "Other"
    assert any("renderer" in e for e in gate.check_sian_contract(bad))
    bad = copy.deepcopy(good); bad["character_allowed"] = True
    assert any("character_allowed" in e for e in gate.check_sian_contract(bad))
    bad = copy.deepcopy(good); bad["cuts"][0]["chart"] = None
    assert any("S1: 차트" in e for e in gate.check_sian_contract(bad))
    bad = copy.deepcopy(good); bad["cuts"][1]["real_media"]["source"] = None
    r = gate.check_sian_contract(bad)
    assert r and all(e.startswith("QA_FAILED") for e in r)


def test_draft_contract_fails_until_real_media_filled():
    assert gate.check_sian_contract(CONTRACT)  # 초안은 실사 source 가 비어 FAIL


def test_still_rejects_prod(tmp_path):
    with pytest.raises(PermissionError):
        remotion_still.still(tmp_path / "a.png", env="prod")


def test_test_qa_same_config():
    assert remotion_still.ALLOWED_ENV == ("test", "qa")
    a = json.loads((ROOT / "sm/engines/remotion/package.json").read_text(encoding="utf-8"))["dependencies"]
    b = json.loads((ROOT / "studio/fusion/remotion/package.json").read_text(encoding="utf-8"))["dependencies"]
    assert a == b and "echarts" in a and "three" in a and "@remotion/fonts" in a


@pytest.mark.skipif(not shutil.which("npx") or not (remotion_still.PROJECT / "node_modules").is_dir(), reason="node 없음")
@pytest.mark.parametrize("env", ["test", "qa"])
def test_real_still(env, tmp_path):
    out = remotion_still.still(tmp_path / f"{env}.png", frame=30, env=env)
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_story_rules_gate():
    good = _good()
    assert gate.check_sian_contract(good) == []
    bad = copy.deepcopy(good); bad["story_rules"]["prev_hook_style"] = "number"
    assert any("직전 편" in e for e in gate.check_sian_contract(bad))
    bad = copy.deepcopy(good); bad["cuts"][0]["hook_style"] = "x"
    assert any("hook_style" in e for e in gate.check_sian_contract(bad))
    bad = copy.deepcopy(good); bad["cuts"][4]["tts_text"] += " 그리고"
    assert any("그리고" in e for e in gate.check_sian_contract(bad))
    bad = copy.deepcopy(good); bad["cuts"][3]["flow_marker"] = None
    assert any("그래서" in e for e in gate.check_sian_contract(bad))
    bad = copy.deepcopy(good); bad["cuts"][1]["setup"]["cost"] = False
    assert any("cost" in e for e in gate.check_sian_contract(bad))
    bad = copy.deepcopy(good); bad["cuts"][2]["screen_ref"] = None
    assert any("screen_ref" in e for e in gate.check_sian_contract(bad))
    bad = copy.deepcopy(good); bad["script_pipeline"]["final_by"] = "x"
    assert any("script_pipeline" in e for e in gate.check_sian_contract(bad))


def test_writing_pipeline_4step():
    import copy
    c = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert not any("writing_pipeline" in e for e in gate.check_sian_contract(c))
    bad = copy.deepcopy(c)
    bad["writing_pipeline"]["first_reader"]["new_session"] = False
    assert any("새 세션" in e for e in gate.check_sian_contract(bad))
    bad = copy.deepcopy(c)
    bad["writing_pipeline"]["chosen_structure"] = "x"
    assert any("chosen_structure" in e for e in gate.check_sian_contract(bad))
