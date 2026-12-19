"""블로그 상위 10위 벤치마킹 → 시안·초안 → SEO 게이트 → 아티팩트 레일 (네트워크·발행 없음)."""
import json

import pytest

from sm.analyzers import blog_structure
from sm.artifacts import pipeline as p
from sm.cli import main as cli
from sm.collectors import blog_ranker as br
from sm.engines import blog_brief

SEED = json.loads((p.SAMPLES / "blog_bench_seed.json").read_text(encoding="utf-8"))


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("SM_RAW_ROOT", str(tmp_path / "raw"))
    monkeypatch.setenv("SM_ARTIFACT_ROOT", str(tmp_path / "art"))
    monkeypatch.setenv("SM_ENV", "test")
    return tmp_path


def test_analyze_post_metrics():
    a = br.analyze_post(SEED["posts"][2])
    assert a["checklist"] == 3 and a["tables"] == 1 and a["question_heads"]
    assert "question" in a["title_patterns"]


def test_ingest_path_top10_and_no_body(env):
    seed = {**SEED, "posts": SEED["posts"] * 2}
    f = br.ingest("b1", "무선청소기", seed)
    assert f == env / "raw" / "blog_bench_b1.json"
    d = br.load(f)
    assert len(d["posts"]) == 10 and "markdown" not in d["posts"][0]


def test_ingest_rejects_few_posts_and_no_cons(env):
    with pytest.raises(ValueError):
        br.ingest("b2", "k", {**SEED, "posts": SEED["posts"][:2]})
    with pytest.raises(ValueError):
        br.ingest("b3", "k", {**SEED, "facts": {**SEED["facts"], "cons": []}})


def test_structure_common(env):
    d = br.load(br.ingest("b1", "무선청소기", SEED))
    s = blog_structure.analyze(d)
    assert s["n"] == 7 and "spec" in s["common_heads"] and "con" in s["common_heads"]


def test_copy_guard(env):
    d = br.load(br.ingest("b1", "무선청소기", SEED))
    assert blog_brief.copy_hits("무선청소기 고르는 법, 왜 흡입력만 보면 안 될까 라고 쓴다", d)
    s = blog_structure.analyze(d)
    assert blog_brief.copy_hits(blog_brief.build(d, s)["draft_md"], d) == []


def test_full_rail_dry_run(env):
    d = p.build_blog_brief("b1")
    assert d["state"] == "TEST_BUILT" and d["kind"] == "blog_brief"
    mp = pytest.MonkeyPatch()
    mp.setenv("SM_ENV", "qa")
    assert p.qa("b1")["state"] == "QA_PASSED"
    with pytest.raises(PermissionError):
        mp.setenv("SM_ENV", "prod")
        p.publish("b1", dry_run=True)
    mp.setenv("SM_ENV", "qa")
    p.approve("b1")
    mp.setenv("SM_ENV", "prod")
    assert p.publish("b1", dry_run=True)["state"] == "PROD_READY"
    with pytest.raises(PermissionError):
        p.publish("b1", dry_run=False)
    mp.undo()


def test_qa_catches_banned_and_copy(env, monkeypatch):
    p.build_blog_brief("b1")
    f = env / "art" / "b1" / "draft.md"
    f.write_text(f.read_text(encoding="utf-8") + "\n결론적으로 무선청소기 추천 TOP5 비교\n", encoding="utf-8")
    monkeypatch.setenv("SM_ENV", "qa")
    with pytest.raises(RuntimeError):
        p.qa("b1")


def test_cli_blog_prep(env, capsys, monkeypatch):
    assert cli.main(["blog-prep", "c1"]) == 0
    assert "QA_PASSED" in capsys.readouterr().out
