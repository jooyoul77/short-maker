"""#156 LLM 모듈 초안 파이프라인 — 스텁 LLM, 네트워크 불필요."""
import ast
import json
import sys
import time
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


MOD = "def add(a: int, b: int) -> int:\n    return a + b\n"
TST = "from adder import add\n\ndef test_a():\n    assert add(1, 2) == 3\n\ndef test_b():\n    assert add(0, 0) == 0\n"


def _fence(body, tag="python"):
    return f"```{tag}\n{body}```\n"


def _check(raw):
    mod, test = d.split_blocks(raw)
    ast.parse(mod)
    ast.parse(test)
    assert "def add" in mod and "def test_" not in mod
    assert "def test_a" in test and "def test_b" in test and "def add" not in test
    return mod, test


def test_fence_tags_prose_crlf():
    for tag in ("Python", "python3", "py3", "python title=adder.py"):
        raw = ("설명입니다.\r\n# === MODULE ===\r\n" + _fence(MOD, tag).replace("\n", "\r\n")
               + "다음은 테스트입니다.\n# === TEST ===\n" + _fence(TST, tag) + "끝.\n")
        mod, test = _check(raw)
        assert "설명" not in mod and "```" not in mod + test


def test_backticks_inside_code():
    mod_src = '"""예시:\n```\nadd(1, 2)\n```\n    ```python\n    add(0, 0)\n    ```\n"""\n' + MOD
    mod, _ = _check("# === MODULE ===\n" + _fence(mod_src) + "# === TEST ===\n" + _fence(TST))
    assert mod.count("```") == 4


def test_fence_close_picks_parsable_candidate():
    mod_src = MOD + 'DOC = """\n```\n"""\n'
    mod, _ = _check(_fence(mod_src, "python:adder.py") + _fence(TST, "python:test_adder.py"))
    assert mod == mod_src


def test_marker_variants():
    pairs = (("## === MODULE ===", "=== TEST ==="), ("# === MODULE: adder.py ===", "# --- TEST ---"),
             ("### MODULE", "### test (test_adder.py)"))
    for m, t in pairs:
        _check(f"{m}\n{_fence(MOD)}{t}\n{_fence(TST)}")
    _check(f"```python\n# === MODULE ===\n{MOD}# === TEST ===\n{TST}```\n")
    _check(f"```python\n# === MODULE ===\n{MOD}```\n```python\n# === TEST ===\n{TST}```\n")
    blocks, why = d.split_blocks_detail("# === MODULE ===\n" + _fence(MOD))
    assert blocks is None and "TEST 마커 없음" in why


def test_filename_hints_without_markers():
    _check(_fence("# test_adder.py\n" + TST) + _fence("# adder.py\n" + MOD))
    _check("`test_adder.py`:\n" + _fence(TST) + "`adder.py`:\n" + _fence(MOD))


def test_two_fences_without_hints():
    _check(_fence(MOD) + "그리고\n" + _fence(TST))


def test_single_fence_splits_before_tests():
    mod, test = _check(_fence(MOD + "\n\n" + TST))
    assert "from adder" not in mod and test.startswith("from adder import add")


def test_trim_pytest_output():
    noise = "\x1b[31msome noise line\x1b[0m\n" * 400
    raw = (noise + "_______ test_a _______\n\x1b[1m>       assert add(1, 2) == 4\x1b[0m\n"
           "\x1b[31mE       assert 1 == 2\x1b[0m\n" + "E   AssertionError: x\n" * 5 + noise)
    out = d.trim_pytest_output(raw)
    assert len(out) <= 1200 and "assert 1 == 2" in out and "\x1b" not in out and "noise" not in out
    long = d.trim_pytest_output("E   boom\n" * 1000)
    assert len(long) <= 1200 and long.startswith("…생략")


def _slow(sec):
    time.sleep(0.5)
    return {"text": "늦음"}


def test_call_chain_timeout_fallback():
    chain = [{"caller": n, "model": None, "timeout": 0.1, "fn": f}
             for n, f in (("s1", _slow), ("s2", _slow), ("fast", lambda sec: {"text": "ok"}))]
    t0 = time.time()
    got, log, exceeded = d.call_chain(chain)
    assert time.time() - t0 < 1 and got["text"] == "ok" and not exceeded
    assert [x["caller"] for x in log] == ["s1", "s2", "fast"]
    assert all("timeout" in x["error"] for x in log[:2])


def test_chain_order():
    assert [s for s, _ in d.build_chain("auto", None)] == ["gemini", "ollama", "ollama"]
    assert [s for s, _ in d.build_chain("ollama", None)] == ["ollama", "ollama", "gemini"]
    assert d.build_chain("ollama", "gemma4:12b") == [("ollama", "gemma4:12b"), ("gemini", None)]
    assert d.build_chain("gemini", None, fallback=False) == [("gemini", None)]


def test_pytest_feedback_loop(tmp_path, monkeypatch):
    bad = GOOD.replace("== 3", "== 4")
    replies = [bad, GOOD]
    monkeypatch.setattr(d, "generate_text", lambda *a, **k: {"text": replies.pop(0), "error": None, "calls": 1})
    assert d.main(["--spec", str(_spec(tmp_path)), "--workdir", str(tmp_path / "w")]) == 0
    out = tmp_path / "w" / "adder"
    detail = json.loads((out / "report.json").read_text(encoding="utf-8"))["attempts_detail"]
    assert [x["exit"] for x in detail] == [6, 0]
    assert "assert add(1, 2) == 4" not in (out / "feedback_1.txt").read_text(encoding="utf-8")
    assert "assert add(1, 2) == 4" in (out / "feedback_2.txt").read_text(encoding="utf-8")


def test_all_callers_fail(tmp_path, monkeypatch):
    monkeypatch.setattr(d, "generate_text", lambda *a, **k: {"text": None, "error": "HTTP 503", "calls": 1})
    assert d.main(["--spec", str(_spec(tmp_path)), "--workdir", str(tmp_path / "w"), "--attempts", "1"]) == 3
    rep = json.loads((tmp_path / "w" / "adder" / "report.json").read_text(encoding="utf-8"))
    assert [x["caller"] for x in rep["attempts_detail"][0]["callers"]] == ["gemini", "ollama", "ollama"]


def test_budget_exceeded(tmp_path, monkeypatch):
    monkeypatch.setattr(d, "generate_text", lambda *a, **k: _slow(0))
    t0 = time.time()
    assert d.main(["--spec", str(_spec(tmp_path)), "--workdir", str(tmp_path / "w"), "--budget", "0.1"]) == 3
    assert time.time() - t0 < 5     # 병렬(-n 6) 부하에서 흔들리지 않도록 여유(가짜 호출 1회=0.5초). 의도는 아래 calls==1
    rep = json.loads((tmp_path / "w" / "adder" / "report.json").read_text(encoding="utf-8"))
    assert rep["budget_exceeded"]
