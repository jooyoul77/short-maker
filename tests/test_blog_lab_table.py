from tools import blog_lab


def test_table_marks_ok_and_failed_rows():
    rows = [{"variant": "base", "keyword": "k", "ok": True, "chars": 1900, "dup": 2, "actions": 5, "grounded": 0.8, "hook": 1, "sec": 120, "polish": ""},
            {"variant": "polish", "keyword": "k", "ok": False, "why": "facts_empty", "sec": 3}]
    t = blog_lab.table(rows)
    assert "| base | k | O | 1900 | 2 | 5 | 80 | 1 | 120 |" in t and "| polish | k | X |" in t and "facts_empty" in t


def test_variants_only_differ_by_known_switches():
    assert set().union(*[set(v) for v in blog_lab.VARIANTS.values()]) == set(blog_lab.OFF)


def test_claude_gen_uses_runner_and_handles_failure():
    class P:
        returncode, stdout, stderr = 0, '{"body_markdown":"x"}', ""
    assert blog_lab.claude_gen("p", runner=lambda *a, **k: P())["text"] == '{"body_markdown":"x"}'

    def boom(*a, **k):
        raise FileNotFoundError("c")
    assert blog_lab.claude_gen("p", runner=boom)["text"] == ""
