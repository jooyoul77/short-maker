from blog_auto import checks, config, feedback

FB = feedback.load()
BODY_OK = ("청소할 때마다 허리가 아프다면 이 이야기가 도움이 돼요. " * 45).strip()   # #399: 정보글 1,000~1,500자


def draft(**kw):
    d = {"title": "로봇청소기 단점 비교", "body_markdown": BODY_OK, "table_rows": [["항목", "A"], ["가격", "10,000원"]],
         "tags": ["a", "b", "c", "d", "e"]}
    d.update(kw)
    return d


def codes(res):
    return {v["rule_id"] for v in res["violations"]}


def test_ok_info():
    res = checks.run_checks(draft(), "naver_1030", FB)
    assert not res["block"], res["block"]


def test_banned_and_zero_width():
    r = checks.run_checks(draft(body_markdown=BODY_OK + " 결론적으로 ​좋아요"), "naver_1030", FB)
    assert {"CHK-BAN", "CHK-ZW"} <= codes(r)


def test_length_limits():
    assert "CHK-LEN" in codes(checks.run_checks(draft(body_markdown="짧아요"), "naver_1030", FB))
    assert "CHK-LEN" in codes(checks.run_checks(draft(body_markdown="가" * 700), "naver_1030", FB))


def test_affiliate_rules():
    link = " https://link.coupang.com/a/abc "
    assert "CHK-NOAFF" in codes(checks.run_checks(draft(body_markdown=BODY_OK + link), "naver_1030", FB))
    assert "CHK-NOAFF2" in codes(checks.run_checks(draft(body_markdown=BODY_OK + config.AFFILIATE_NOTICE), "naver_1030", FB))
    short = "물건이 없으면 불편해요. " * 10
    r = checks.run_checks(draft(body_markdown=short), "naver_1930", FB)
    assert {"CHK-AFF", "CHK-AFF2"} <= codes(r)
    ok = checks.run_checks(draft(body_markdown=short + link + config.AFFILIATE_NOTICE), "naver_1930", FB)
    assert not ({"CHK-AFF", "CHK-AFF2"} & codes(ok))


def test_degraded_revenue_is_info():
    asg = {"revenue": False, "degraded": True, "chars": (1000, 1500), "kind": "info"}   # #399 강등도 정보글 기준
    r = checks.run_checks(draft(), "naver_1930", FB, asg=asg)
    assert not ({"CHK-AFF", "CHK-AFF2", "CHK-LEN"} & codes(r))


def test_tags_title_table():
    r = checks.run_checks(draft(tags=["a"], title="가" * 101, table_rows=[]), "naver_1030", FB)
    assert {"CHK-TAG", "CHK-TITLE", "CHK-TABLE"} <= codes(r)


def test_number_grounding():
    facts = {"summary": "가격은 23,800원, 정가 31,000원", "products": []}
    assert checks.unverified_numbers("이 제품은 23,800원이에요", facts) == []
    assert checks.unverified_numbers("2만 3,800원이에요", facts) == []
    assert checks.unverified_numbers("99,999원이에요", facts) == ["99,999원"]
    assert checks.unverified_numbers("두 개 합치면 54,800원", facts) == []             # 파생 합계
    r = checks.run_checks(draft(body_markdown=BODY_OK + " 87,654원"), "naver_1030", FB, facts)
    assert "M-001" in codes(r) and r["unverified_numbers"]   # #270: CHK-NUM → M-001


def test_item_count_mismatch():
    body = BODY_OK + "\n3가지를 비교해요\n- 하나\n- 둘\n"
    r = checks.run_checks(draft(body_markdown=body), "naver_1030", FB)
    assert "CHK-ITEMS" in codes(r)
