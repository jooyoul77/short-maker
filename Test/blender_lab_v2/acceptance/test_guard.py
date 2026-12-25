import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import guard

SRC = Path(__file__).parent / "acceptance.yaml"

def test_tamper_detect_restore(tmp_path):
    f = tmp_path / "acceptance.yaml"; f.write_text(SRC.read_text(encoding="utf-8"), encoding="utf-8")
    orig = f.read_text(encoding="utf-8")
    g = guard.Guard([f], tmp_path / "snap")
    assert g.tampered() == []
    f.write_text(orig.replace("levitation_max_mm: 0 ", "levitation_max_mm: 999 "), encoding="utf-8")
    assert g.tampered() == [f]
    assert g.restore() == [f]
    assert f.read_text(encoding="utf-8") == orig and g.tampered() == []

def test_delete_detected(tmp_path):
    f = tmp_path / "a.yaml"; f.write_text("x: 1", encoding="utf-8")
    g = guard.Guard([f], tmp_path / "s"); f.unlink()
    assert g.tampered() == [f]; g.restore(); assert f.exists()

def test_evaluate():
    acc = guard.load(SRC)
    ok = dict(levitation_mm=0, shadow_angle_deg=2, overexposed_ratio=0.01, camera_clearance_m=1.0)
    assert guard.evaluate(acc, ok) == []
    bad = dict(ok, levitation_mm=3, camera_clearance_m=0.1)
    assert len(guard.evaluate(acc, bad)) == 2
    assert guard.evaluate(acc, {}) and len(guard.evaluate(acc, {})) == 4
