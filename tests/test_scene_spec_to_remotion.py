import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import scene_spec_to_remotion as m  # noqa: E402


def test_sample_validates_and_converts():
    spec = m.load(ROOT / "Test" / "scene_spec_sample_us10y.json")
    schema = json.loads((ROOT / "docs/specs/scene_spec.schema.json").read_text(encoding="utf-8"))
    enum = schema["$defs"]["scene"]["properties"]["visual_component"]["enum"]
    comps = {p.stem for p in (ROOT / "studio/fusion/remotion/src/components").glob("*.tsx")}
    assert len(spec["scenes"]) == 6
    assert all(s["visual_component"] in enum and s["visual_component"] in comps for s in spec["scenes"])
    p = m.scene_to_props(spec, "c4")
    assert p["format"]["frames"] == 240
    assert p["shots"][0]["stats"][0]["value"] == "삼성전자 +3.1%"
