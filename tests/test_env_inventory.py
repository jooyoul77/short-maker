"""env_inventory 계약 테스트 (네트워크·시스템 접근 없음)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import env_inventory as ei  # noqa: E402


def test_parse_pip_list_ok_and_bad():
    txt = json.dumps([{"name": "Torch", "version": "2.5.0"}, {"name": "pytest", "version": "9.2.0"}])
    assert ei.parse_pip_list(txt) == {"torch": "2.5.0", "pytest": "9.2.0"}
    assert ei.parse_pip_list("not json") == {}


def test_key_packages_filters():
    got = ei.key_packages({"torch": "2.5", "requests": "2.0"}, keys=("torch", "voxcpm"))
    assert got == {"torch": "2.5"}


def test_fmt_gb():
    assert ei.fmt_gb(0) == "0.0"
    assert ei.fmt_gb(int(12.34 * 2**30)) == "12.3"


def test_render_markdown_has_tables_and_unknown_and_no_secret():
    data = {
        "generated": "2026-12-30 12:00",
        "runtimes": [{"name": "python", "value": "3.12.10", "status": "직접확인"}],
        "venvs": [{"name": "studio/.venv", "count": 120, "key": {"torch": "2.5"}, "gb": "3.2", "status": "직접확인"}],
        "models": [{"name": "qwen3:14b", "gb": "9.3", "status": "직접확인"}],
        "cache_vars": [{"name": "HF_HOME", "value": "D:\\ai-cache\\hf", "exists": True, "status": "직접확인"}],
        "disk": {"C": {"used": "182", "free": "118"}, "D": {"used": "412", "free": "221"}},
        "unknown": ["ollama: 연결 실패"],
    }
    md = ei.render_markdown(data)
    assert "studio/.venv" in md and "qwen3:14b" in md and "HF_HOME" in md
    assert "미확인" in md and "ollama: 연결 실패" in md
    assert md.count("|---") >= 4
    assert "API_KEY" not in md and "TOKEN" not in md


def _mk_remotion(base, declared, installed):
    base.mkdir(parents=True, exist_ok=True)
    (base / "package.json").write_text(json.dumps({"dependencies": {"remotion": declared}}), encoding="utf-8")
    if installed:
        nm = base / "node_modules" / "remotion"
        nm.mkdir(parents=True)
        (nm / "package.json").write_text(json.dumps({"version": installed}), encoding="utf-8")


def test_remotion_rows_match_mismatch_missing(tmp_path):
    _mk_remotion(tmp_path / "a", "4.0.550", "4.0.550")
    _mk_remotion(tmp_path / "b", "^4.0.550", "4.0.250")
    _mk_remotion(tmp_path / "c", "4.0.550", None)
    rows = ei.remotion_rows([("a", str(tmp_path / "a")), ("b", str(tmp_path / "b")), ("c", str(tmp_path / "c")), ("d", str(tmp_path / "none"))])
    st = {r["name"]: r["status"] for r in rows}
    assert st["remotion(a)"] == "직접확인"
    assert "불일치" in st["remotion(b)"]
    assert st["remotion(c)"].startswith("미확인")
    assert st["remotion(d)"].startswith("미확인")


def test_playwright_rows(tmp_path):
    assert ei.playwright_rows(str(tmp_path / "x"))[0]["status"].startswith("미확인")
    (tmp_path / "chromium-1255").mkdir()
    (tmp_path / "chromium-1228").mkdir()
    r = ei.playwright_rows(str(tmp_path))[0]
    assert r["value"] == "chromium-1228, chromium-1255" and r["status"] == "직접확인"
