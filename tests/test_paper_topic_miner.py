"""#360 paper_topic_miner 테스트 계약 — 네트워크·LLM·키 없이 동작."""
import json
import subprocess
import sys
import urllib.error
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from studio.tools import paper_topic_miner as m

ROOT = Path(__file__).resolve().parents[1]
LONG = "Resistance training raised muscle strength by 12% in adults over 8 weeks. " * 4


def _xml(ids, abstract_text=LONG, short=()):
    arts = ""
    for i in ids:
        abstract_text = "short." if i in short else LONG
        arts += (
            f"<PubmedArticle><MedlineCitation><PMID>{i}</PMID><Article>"
            f"<Journal><JournalIssue><PubDate><Year>2023</Year></PubDate></JournalIssue>"
            f"<ISOAbbreviation>Sports Med</ISOAbbreviation></Journal>"
            f"<ArticleTitle>Title <i>{i}</i> effect</ArticleTitle>"
            f"<Abstract><AbstractText Label=\"BACKGROUND\">{abstract_text[:150]}</AbstractText>"
            f"<AbstractText Label=\"RESULTS\">{abstract_text}</AbstractText></Abstract>"
            f"<PublicationTypeList><PublicationType>Meta-Analysis</PublicationType>"
            f"</PublicationTypeList></Article></MedlineCitation>"
            f"<PubmedData><ArticleIdList><ArticleId IdType=\"doi\">10.1/main{i}</ArticleId>"
            f"</ArticleIdList><ReferenceList><Reference><ArticleIdList>"
            f"<ArticleId IdType=\"doi\">10.9/ref{i}</ArticleId></ArticleIdList></Reference>"
            f"</ReferenceList></PubmedData></PubmedArticle>"
        )
    return f"<PubmedArticleSet>{arts}</PubmedArticleSet>"


class FakeNet:
    """esearch 호출 순서대로 분야별 id 를 돌려주고 efetch 는 요청 id 로 XML 을 만든다."""

    def __init__(self, per_cat_ids, short_ids=()):
        self.per_cat_ids = per_cat_ids
        self.short_ids = set(short_ids)
        self.urls = []
        self.n_search = 0

    def __call__(self, url):
        self.urls.append(url)
        q = parse_qs(urlparse(url).query)
        if "esearch" in url:
            ids = self.per_cat_ids[self.n_search] if self.n_search < len(self.per_cat_ids) else []
            self.n_search += 1
            return json.dumps({"esearchresult": {"idlist": ids}})
        ids = q["id"][0].split(",")
        return _xml(ids, short=self.short_ids)


def _nosleep(_s):
    pass


def _fixture(n=7):
    cats, papers = [], {}
    k = 1000
    for slug, label, _t in m.CATEGORIES:
        lst = []
        for _ in range(n):
            k += 1
            lst.append({"pmid": str(k), "title": f"T{k}", "journal": "J Test", "year": 2022,
                        "doi": f"10.1/{k}", "pubtypes": ["Meta-Analysis"],
                        "abstract": ["RESULTS: strength rose 12% over 8 weeks in trained adults " * 3]})
        papers[slug] = lst
        cats.append({"slug": slug, "label": label, "papers": n})
    return {"categories": cats, "papers": papers, "skipped": 0, "notes": []}


def _fake_gen(count=6):
    import re

    def gen(prompt, config=None):
        pm = re.findall(r"PMID: (\d+)", prompt)
        items = [{"no": i + 1, "hook_title": f"출근길 {i}번 습관", "protocol": "주 3회 8주",
                  "baseline": "12% 증가", "pmid": pm[i]} for i in range(count)]
        return {"text": "```json\n" + json.dumps(items, ensure_ascii=False) + "\n```",
                "error": None, "model": "fake", "provider": "fake"}
    return gen


def test_01_esearch_url():
    net = FakeNet([["11", "22"]])
    ids = m.esearch('x[tiab]', 10, opener=net, sleep=_nosleep)
    assert ids == ["11", "22"]
    q = parse_qs(urlparse(net.urls[0]).query)
    assert q["db"] == ["pubmed"] and q["term"] == ["x[tiab]"] and q["retmax"] == ["10"]
    assert q["retmode"] == ["json"] and q["tool"] == ["shortmaker"]


def test_02_efetch_parse():
    papers = m.efetch(["5"], opener=lambda u: _xml(["5"]), sleep=_nosleep)
    p = papers[0]
    assert p["pmid"] == "5" and p["year"] in (2023, "2023") and p["journal"] == "Sports Med"
    assert len(p["abstract"]) == 2 and "Meta-Analysis" in p["pubtypes"]
    assert p["doi"] == "10.1/main5"
    assert "5" in p["title"] and "<" not in p["title"]


def test_03_short_abstract_skipped(tmp_path):
    net = FakeNet([["1", "2"]], short_ids=["2"])
    out = m.collect(opener=net, sleep=_nosleep, cache=tmp_path / "c.json")
    assert [p["pmid"] for p in out["papers"]["strength"]] == ["1"]
    assert out["skipped"] == 1


def test_04_dedupe_first_category_wins(tmp_path):
    net = FakeNet([["1", "2"], ["2", "3"]])
    out = m.collect(opener=net, sleep=_nosleep, cache=tmp_path / "c.json")
    assert [p["pmid"] for p in out["papers"]["strength"]] == ["1", "2"]
    assert [p["pmid"] for p in out["papers"]["endurance"]] == ["3"]


def test_05_sleep_per_request():
    net = FakeNet([["1"]])
    calls = []
    m.esearch("t", 10, opener=net, sleep=calls.append)
    m.efetch(["1"], opener=net, sleep=calls.append)
    assert len(net.urls) == 2 and len(calls) == 2
    assert all(c == m.SLEEP_SEC for c in calls)


def _http429():
    return urllib.error.HTTPError("u", 429, "Too Many", {}, None)


def test_06_retry_then_rc3(tmp_path):
    state = {"n": 0}
    sleeps = []

    def once(url):
        state["n"] += 1
        if state["n"] == 1:
            raise _http429()
        return json.dumps({"esearchresult": {"idlist": ["9"]}})

    assert m.esearch("t", 10, opener=once, sleep=sleeps.append) == ["9"]
    assert state["n"] == 2 and 3 in sleeps

    def always(url):
        raise _http429()

    with pytest.raises(RuntimeError):
        m.esearch("t", 10, opener=always, sleep=_nosleep)
    rc = m.main(["--collect-only", "--cache", str(tmp_path / "x.json")], opener=always, sleep=_nosleep)
    assert rc == 3


def test_07_parse_and_retry():
    items = [{"no": i, "hook_title": "h", "protocol": "p", "baseline": "b", "pmid": "1"} for i in range(6)]
    noisy = "설명입니다\n```json\n" + json.dumps(items, ensure_ascii=False) + "\n```\n끝"
    assert len(m.parse_topics(noisy)) == 6
    assert m.parse_topics("{깨진 [json") == []
    calls = []
    good = json.dumps([{"no": i, "hook_title": "h", "protocol": "p", "baseline": "12%", "pmid": "7"}
                       for i in range(6)])

    def gen(prompt, config=None):
        calls.append(prompt)
        text = "[깨짐" if len(calls) == 1 else good
        return {"text": text, "error": None, "model": "f", "provider": "f"}

    papers = [{"pmid": "7", "title": "t", "journal": "j", "year": 2020, "doi": "", "pubtypes": [],
               "abstract": ["x 12% y " * 30]}]
    out = m.summarize("라벨", papers, generate=gen)
    assert len(calls) == 2 and len(out) == 6


def test_08_numbers_grounded():
    papers = [{"pmid": "1", "abstract": ["strength rose 12% in 8 weeks"]}]
    ok = {"protocol": "성인 대상", "baseline": "12% 증가"}
    assert m.numbers_grounded(ok, papers) is True
    bad = {"protocol": "성인 대상", "baseline": "40% 증가"}
    assert m.numbers_grounded(bad, papers) is False
    assert bad["baseline"].startswith("메타분석 경향:")


def test_09_build_db():
    db = m.build_db(generate=_fake_gen(), collected=_fixture())
    assert len(db["topics"]) == 30
    assert [t["no"] for t in db["topics"]] == list(range(1, 31))
    assert all(t["caveat"] == m.CAVEAT for t in db["topics"])
    assert db["total_papers"] == 35 and db["schema"] == "paper_topics_v1"
    assert [t["slug"] for t in db["topics"][:6]] == ["strength"] * 6


def test_10_five_topics_rc5(tmp_path):
    with pytest.raises(m.DBError) as ei:
        m.build_db(generate=_fake_gen(5), collected=_fixture())
    assert ei.value.exit_code == 5
    fx = tmp_path / "fx.json"
    fx.write_text(json.dumps(_fixture()), encoding="utf-8")
    rc = m.main(["--offline", str(fx), "--build", "--out-dir", str(tmp_path / "o")], generate=_fake_gen(5))
    assert rc == 5


def test_11_render_md():
    db = m.build_db(generate=_fake_gen(), collected=_fixture())
    md = m.render_md(db)
    assert sum(1 for l in md.splitlines() if l.startswith("## ")) == 5
    assert md.count("PMID") >= 30
    tail = [l for l in md.strip().splitlines() if l.strip()][-3:]
    assert tail == ["> 출처는 PubMed 원문(초록) 기준입니다.",
                    "> 수치는 논문 초록에 적힌 값만 옮겼고, 초록에 없으면 '메타분석 경향'으로 적었습니다.",
                    "> 개인 차 있음 — 논문 조건·대상과 다르면 결과도 달라집니다."]


def test_12_unknown_pmid_dropped():
    papers = _fixture()["papers"]["strength"]
    good = [{"no": i, "hook_title": "h", "protocol": "p", "baseline": "12% 증가", "pmid": papers[i]["pmid"]}
            for i in range(5)]
    good.append({"no": 6, "hook_title": "h", "protocol": "p", "baseline": "b", "pmid": "999999"})
    gen = lambda prompt, config=None: {"text": json.dumps(good), "error": None, "model": "f", "provider": "f"}
    stats = {"dropped": 0}
    out = m.summarize("근력", papers, generate=gen, stats=stats)
    assert len(out) == 5 and stats["dropped"] == 1


def test_13_selftest():
    assert m.main(["--selftest"]) == 0


def test_14_regression():
    py = sys.executable
    r = subprocess.run([py, "-m", "pytest", "tests/test_trend_keywords_356.py",
                        "tests/test_contrast_visual_355.py", "-q"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stdout[-800:]
