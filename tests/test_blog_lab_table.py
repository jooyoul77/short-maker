from tools import blog_lab


def test_table_marks_ok_and_failed_rows():
    rows = [{"variant": "base", "keyword": "k", "ok": True, "chars": 1900, "dup": 2, "actions": 5, "grounded": 0.8, "sec": 120, "polish": ""},
            {"variant": "polish", "keyword": "k", "ok": False, "why": "facts_empty", "sec": 3}]
    t = blog_lab.table(rows)
    assert "| base | k | O | 1900 | 2 | 5 | 80 | 120 |" in t and "| polish | k | X |" in t and "facts_empty" in t


def test_variants_only_differ_by_known_switches():
    assert set().union(*[set(v) for v in blog_lab.VARIANTS.values()]) == set(blog_lab.OFF)
