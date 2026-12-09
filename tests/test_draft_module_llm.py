"""#156 LLM 모듈 초안 파이프라인 — 스텁 LLM, 네트워크 불필요."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import draft_module_llm as d  # noqa: E402

SPEC = """module: x/add.py
allowed_imports: math, typing
max_lines: 30
min_tests: 2

- `def add(a: int, b: int) -> int`
"""
GOOD = """# === MODULE ===
```python
def add(a: int, b: int) -> int:
    return a + b
```
# === TEST ===
```python
from adder import add

def test_a():
    assert add(1, 2) == 3

def test_b():
    assert add(0, 0) == 0
```
"""
BAD = GOOD.replace("def add", "import numpy\n\ndef add", 1)


def _spec(tmp_path):
    p = tmp_path / "adder.md"
    p.write_text(SPEC, encoding="utf-8")
    return p


def test_dry_run_no_llm(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(d, "generate_text", lambda *a, **k: (_ for _ in ()).throw(AssertionError("LLM 호출 금지")))
    assert d.main(["--spec", str(_spec(tmp_path)), "--dry-run", "--workdir", str(tmp_path / "w")]) == 0
    assert (tmp_path / "w" / "adder" / "prompt.txt").is_file()


def test_contract_rejects_bad_import(tmp_path, monkeypatch):
    monkeypatch.setattr(d, "generate_text", lambda *a, **k: {"text": BAD, "error": None, "calls": 1})
    assert d.main(["--spec", str(_spec(tmp_path)), "--workdir", str(tmp_path / "w"), "--attempts", "2"]) == 5
    spec = d.parse_spec(SPEC)
    mod, test = d.split_blocks(BAD)
    assert any("numpy" in x for x in d.check_contract(spec, mod, test))


def test_split_blocks():
    mod, test = d.split_blocks(GOOD)
    assert mod.startswith("def add") and "test_a" in test
    assert d.split_blocks("그냥 말") is None


def test_mini_pytest_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(d, "generate_text", lambda *a, **k: {"text": GOOD, "error": None, "calls": 1})
    rc = d.main(["--spec", str(_spec(tmp_path)), "--workdir", str(tmp_path / "w"),
                 "--report", str(tmp_path / "r.json")])
    assert rc == 0, (tmp_path / "w" / "adder" / "report.json").read_text(encoding="utf-8")
