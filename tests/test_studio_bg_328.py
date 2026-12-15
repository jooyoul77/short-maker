import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import studio_bg_328 as S  # noqa: E402
from PIL import Image  # noqa: E402


def test_prompts_no_people_no_text():
    for k in S.CONCEPTS:
        p = S.build_prompt(k)
        assert "no people" in p and "no text" in p


def test_seeds_distinct():
    assert set(S.SEEDS) == {"a", "b", "c"}
    assert len(set(S.SEEDS.values())) == 3


def test_filename():
    assert S.final_name("b", "flux1_schnell", 3282) == "studio328_b_flux1_schnell_3282_1920x1080.png"


def test_cover_fit_sizes():
    for sz in ((600, 600), (4000, 700), (1344, 768)):
        assert S.cover_fit(Image.new("RGB", sz)).size == (1920, 1080)


def test_dry_run_no_generation(monkeypatch, capsys):
    from ai_gateway import registry, router
    monkeypatch.setattr(registry, "detect_installed", lambda: [
        {"id": m, "kind": "image", "installed": True, "license": "apache-2.0", "default_steps": 4} for m in S.MODELS])

    def boom(*a, **k):
        raise AssertionError("generation called")
    monkeypatch.setattr(router, "route_and_run", boom)
    assert S.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert all(f"[{k}]" in out for k in "abc") and "expected generations: 6" in out


def test_needs_regen():
    assert S.needs_regen({"ocr": ["AB"], "lap_var": 50})
    assert S.needs_regen({"ocr": [], "lap_var": 5})
    assert not S.needs_regen({"ocr": [], "lap_var": 50})
