from blog_auto import selftest


def test_no_claude_in_execution_path():
    assert selftest.scan() == []


def test_scan_detects(tmp_path):
    f = tmp_path / "x.py"
    f.write_text("import subprocess\nsubprocess.run(['cl" + "aude'])\n# cl" + "aude 주석은 무시\n", encoding="utf-8")
    hits = selftest.scan([tmp_path])
    assert len(hits) == 1 and ":2:" in hits[0]
