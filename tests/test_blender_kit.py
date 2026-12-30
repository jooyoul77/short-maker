import json, sys
import pytest
from pathlib import Path
from studio.blender_kit import schema, guard, judge, nodekit, log_event

def test_schema_lookup():
    t = next(iter(schema.load()["trees"]))
    n = next(iter(schema.load()["trees"][t]))
    assert schema.has_node(t, n) and schema.sockets(t, n) is not None
    assert not schema.has_node(t, "NoSuchNode") and schema.sockets(t, "NoSuchNode") is None

def test_guard_restores_acceptance(tmp_path):
    f = tmp_path / "acceptance.yaml"; f.write_text(guard.ACCEPTANCE_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    g = guard.Guard([f], tmp_path / "store")
    f.write_text("visual_defects: {}", encoding="utf-8")
    assert g.tampered() == [f]
    r = guard.check_scene({"levitation_mm": 0, "shadow_angle_deg": 1, "overexposed_ratio": 0.0, "camera_clearance_m": 1}, g, f)
    assert not r["pass"] and r["restored"] and not g.tampered()

def test_evaluate():
    acc = guard.load()
    assert guard.evaluate(acc, {"levitation_mm": 0, "shadow_angle_deg": 1, "overexposed_ratio": 0.0, "camera_clearance_m": 1}) == []
    assert any("미측정" in x for x in guard.evaluate(acc, {}))
    assert guard.evaluate(acc, {"levitation_mm": 5, "shadow_angle_deg": 1, "overexposed_ratio": 0.5, "camera_clearance_m": 1})

def test_judge_hook(tmp_path):
    from PIL import Image
    img = tmp_path / "w.png"; Image.new("RGB", (32, 32), (255, 255, 255)).save(img)
    assert judge.overexposed_ratio(img) == 1.0
    ok = judge.judge_image(img, tmp_path / "r.json", ask_fn=lambda m, i: ('{"verdict":"FAIL","defects":[]}', 0.1))
    assert ok["verdict"] == "FAIL" and ok["judge_model"] == judge.MODELS[0]
    def boom(m, i): raise OSError("down")
    assert judge.judge_image(img, ask_fn=boom)["verdict"] == "ERROR"

def test_nodekit_path_and_event(tmp_path):
    assert (nodekit.use() / "library" / "shapes.py").exists() and str(nodekit.SKILL_DIR) in sys.path
    assert "def grass_tuft" in (nodekit.SKILL_DIR / "library" / "shapes.py").read_text(encoding="utf-8")
    ev = log_event("selftest", "pass", log=tmp_path / "e.jsonl")
    assert json.loads((tmp_path / "e.jsonl").read_text(encoding="utf-8"))["domain"] == "blender" and ev["status"] == "ok"


def test_qa_gate_numeric_and_still(tmp_path):
    from PIL import Image
    from studio.blender_kit import qa_gate
    good = {"levitation": [{"name": "Chair", "gap_mm": 0.0}], "no_support": [], "rigs": [], "characters_without_rig": [],
            "camera": "HeroCamera", "camera_blocked": []}
    assert qa_gate.check_numeric(good) == []
    bad = dict(good, levitation=[{"name": "Chair", "gap_mm": 80.0}], camera_blocked=[{"subject": "Chair", "blocker": "Wall", "at_m": 1.0}],
               rigs=[{"armature": "Rig", "leg_bones": 0, "meshes": [], "leg_weights": False}])
    assert {c for c, _ in qa_gate.check_numeric(bad)} == {"levitation", "camera_blocked", "missing_bones"}
    ok = lambda m, i, prompt=None: ('{"verdict":"PASS","defect":"none","note":""}', 0.0)
    gray = tmp_path / "g.png"; Image.new("RGB", (32, 32), (120, 110, 100)).save(gray)
    white = tmp_path / "w.png"; Image.new("RGB", (32, 32), (255, 255, 255)).save(white)
    assert qa_gate.check_still(gray, ask_fn=ok) == []
    assert qa_gate.check_still(white, ask_fn=ok)[0][0] == "overexposed"
    def down(m, i, prompt=None): raise OSError("down")
    assert qa_gate.check_still(gray, ask_fn=down)[0][0] == "vision_unavailable"


def test_qa_gate_logs_fail_and_stops(tmp_path):
    from PIL import Image
    from studio.blender_kit import qa_gate
    img = tmp_path / "s.png"; Image.new("RGB", (32, 32), (120, 110, 100)).save(img)
    calls = []
    def ask(m, i, prompt=None): calls.append(m); return ('{"verdict":"PASS"}', 0)
    m = {"levitation": [{"name": "Chair", "gap_mm": 50.0}], "no_support": [], "rigs": [], "characters_without_rig": [], "camera": "C", "camera_blocked": []}
    log = tmp_path / "e.jsonl"
    r = qa_gate.run_gate("x.blend", img, task_id="t1", measured=m, ask_fn=ask, log=log)
    ev = json.loads(log.read_text(encoding="utf-8"))
    assert not r["pass"] and calls == [] and ev["domain"] == "blender" and ev["reason_code"] == "levitation" and ev["still"] and ev["cause"]


def test_extension_registry():
    from studio.blender_kit import extensions as ext
    assert {e["id"] for e in ext.list_ext()} == {"proggen_maps", "maptocity", "mpfb2", "realworn", "livepbr", "grit", "open_painter"}
    assert [e["id"] for e in ext.list_ext("character")] == ["mpfb2"]
    assert ext.get("maptocity")["attribution"].startswith("© OpenStreetMap")
    missing = ext.verify()
    if missing and ext.ROOT.name != "shorts-maker":   # shortcut: 폴더 이름으로 Prod 판별, SM_ENV 가 3계에 일관되게 설정되면 교체
        # 확장 원본(OSS 체크아웃)은 Prod 에만 있고 git 에는 없다 → 깨끗한 Test/QA 에서는 환경 점검을 건너뛴다.
        pytest.skip(f"OSS 체크아웃 없음(Prod 전용): {len(missing)}건")
    assert missing == []


def test_qa_gate_no_substitution_and_ref(tmp_path):
    from PIL import Image
    from studio.blender_kit import qa_gate
    m = {"levitation": [], "no_support": [], "rigs": [], "characters_without_rig": [], "camera": "C", "camera_blocked": [],
         "addons": ["bl_ext.user_default.open_painter"], "pil_post": False}
    assert qa_gate.check_addons(m, ["open_painter"], True) == []
    assert qa_gate.check_addons(dict(m, addons=[]), ["open_painter"])[0][0] == "shortcut_substitution"
    assert qa_gate.check_addons(dict(m, pil_post=True), (), True)[0][0] == "shortcut_substitution"
    assert qa_gate.check_addons({}, ["open_painter"])[0][0] == "shortcut_substitution"   # 확인 불가 = 통과 아님
    ref = tmp_path / "r.png"; Image.new("RGB", (40, 30), (20, 160, 40)).save(ref)
    img = tmp_path / "s.png"; Image.new("RGB", (32, 32), (120, 110, 100)).save(img)
    ok = lambda mo, i, prompt=None: ('{"verdict":"PASS","defect":"none","note":""}', 0.0)
    bad = lambda mo, i, prompt=None: (('{"verdict":"FAIL","defect":"ref_mismatch","note":"sphere stand-in"}' if "REFERENCE" in (prompt or "")
                                       else '{"verdict":"PASS","defect":"none","note":""}'), 0.0)
    r = qa_gate.run_gate("x.blend", img, measured=m, ask_fn=ok, log=tmp_path / "e.jsonl", ref=ref, require_addons=["open_painter"])
    assert r["pass"] and Path(r["compare"]).exists()
    r = qa_gate.run_gate("x.blend", img, measured=m, ask_fn=bad, log=tmp_path / "e2.jsonl", ref=ref)
    assert not r["pass"] and "ref_mismatch" in r["codes"]
    r = qa_gate.run_gate("x.blend", img, measured=dict(m, addons=[]), ask_fn=ok, log=tmp_path / "e3.jsonl", require_addons=["open_painter"])
    assert not r["pass"] and r["codes"] == ["shortcut_substitution"]
