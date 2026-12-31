import json

import pytest

from tools import eval_package as ep

DRAFT = {"title": "t", "keyword": "k", "body_markdown": "## 가\n\n`rsync -av a b` 를 써요. 3개예요.", "table_rows": [["항목", "A"], ["x", "1"]],
         "faq": [{"q": "q1", "a": "a1"}]}
FACTS = {"slot": "blogger_0800", "day": "2026-12-31", "summary": "요약", "sources": ["https://docs.example.org/a"]}


def test_render_has_all_sections_and_answer_format():
    t = ep.render(DRAFT, FACTS, {"chars": 10, "dup": 0}, 2)
    for s in ("# 평가 요청: t (v2)", "## 1. 본문", "## 2. 비교표", "## 4. 근거 출처", "https://docs.example.org/a", "## 7. 평가 기준", '"verdict":"publish|revise|cancel"'):
        assert s in t


def test_render_refuses_secret_like_text():
    bad = {**DRAFT, "body_markdown": "api_key: AIzaSyA1234567890123456789012345"}
    with pytest.raises(ValueError):
        ep.render(bad, FACTS, {})


def test_build_reads_draft_dir_and_writes_named_file(tmp_path):
    src = tmp_path / "20261231_blogger_0800"
    src.mkdir()
    (src / "draft.json").write_text(json.dumps({"draft": DRAFT}, ensure_ascii=False), encoding="utf-8")
    (src / "facts.json").write_text(json.dumps(FACTS, ensure_ascii=False), encoding="utf-8")
    p = ep.build(src, tmp_path / "out")
    assert p.name == "eval_20261231_blogger_0800_v1.md" and "rsync" in p.read_text(encoding="utf-8")
