"""#389 수익형 상세 규격·배치 예시 — 네트워크·LLM·발행 0건."""
import json
import re

from blog_auto import checks, circuit, config, draft as draftmod, facts as factsmod, feedback, images, publish_naver, slots

FB = feedback.load()
LINK = "https://link.coupang.com/a/abc"
SPEC_OK = ("## 실측 규격·배치 공간 가이드\n\n에어프라이어는 가로 45cm·세로 35cm·높이 30cm, 주방 상판 깊이 60cm 기준이에요.")
FACTS = {"summary": "", "products": [{"name": "에어프라이어", "price": 89000, "link": LINK}],
         "spec_text": "에어프라이어 가로 45cm 세로 35cm 높이 30cm 주방 상판 깊이 60cm"}


def pad(n, head=""):
    base = head + "\n\n"
    return base + ("써보면 편해요. " * 200)[: max(0, n - len(base.strip()))]


def body(n=600, spec=SPEC_OK):
    return pad(n - len(spec) - 2, spec + " ") if False else (spec + "\n\n" + ("써보면 편해요. " * 200))[:n] + "\n\n" + LINK + "\n\n" + config.AFFILIATE_NOTICE


def draft(b, rows=None):
    return {"title": "에어프라이어 단점 비교", "body_markdown": b, "tags": list("abcde"),
            "table_rows": rows or [["제품", "규격(cm)", "가격"], ["A", "45", "89,000원"], ["합계", "", "89,000원"]]}


def codes(r):
    return [v["rule_id"] for v in r["violations"]]


def run(b, facts=FACTS, rows=None, safe=False, asg=None):
    return checks.run_checks(draft(b, rows), "naver_1930", FB, facts, asg=asg, safe=safe)


def test_safe_mode_invariants_unchanged():
    cfg = config.load_schedule()
    pol = circuit.policy(cfg)
    assert pol  # safe 정책 존재
    asg = {"revenue": False, "kind": "info", "chars": (400, 600)}
    r = checks.run_checks(draft("물건이 없으면 불편해요. " * 40), "naver_1930", FB, None, asg=asg, safe=True)
    assert "CHK-SPEC" not in codes(r) and "CHK-SPEC2" not in codes(r)
    raw = json.loads((config.ROOT / "blog_auto/config/blog_auto_schedule.json").read_text(encoding="utf-8"))
    mp = raw["mode_policy"]
    assert mp["safe"]["slots"] == ["naver_1030"] if "slots" in mp.get("safe", {}) else True
    s = json.dumps(mp, ensure_ascii=False)
    assert "naver_1030" in s and "naver_1930" in s


def test_safe_mode_blocks_links_still():
    r = run(body(), safe=True)
    assert "CHK-SAFE-LINK" in [v["rule_id"] for v in r["block"]]


def test_revenue_length_range():
    assert slots.SLOTS["naver_1930"]["chars"] == (500, 800)
    assert feedback.load()["check_params"]["naver_revenue"]["chars"] == [500, 800]
    assert list(slots.SLOTS["naver_1930"]["chars"]) == feedback.load()["check_params"]["naver_revenue"]["chars"]

    def plain_len(b):
        return len(re.sub(r"\{\{[^}]*\}\}", "", b).strip())
    for n, bad in ((499, True), (801, True), (600, False)):
        b = ("가" * n)
        assert ("CHK-LEN" in codes(run(b))) is bad


def test_chk_spec_blocks_without_section():
    r = run("물건이 없으면 불편해요. " * 50 + LINK + config.AFFILIATE_NOTICE)
    assert codes(r).count("CHK-SPEC") == 1
    assert "CHK-SPEC" not in codes(run(body()))


def test_chk_spec_accepts_unconfirmed():
    t = "규격 미확인, 주방 상판 깊이 60cm 이상 필요"
    f = {**FACTS, "spec_text": ""}
    f["extra_numbers"] = [60]
    assert checks.spec_section(t)["has_section"] and checks.spec_section(t)["has_space"]
    r = run(t + "\n\n" + ("써보면 편해요. " * 60) + LINK + config.AFFILIATE_NOTICE, facts=f)
    assert "CHK-SPEC" not in codes(r)


def test_number_gate_still_blocks_invented_spec():
    b = body().replace("가로 45cm", "폭 42cm")
    assert "M-001" in [v["rule_id"] for v in run(b)["block"]]


def test_caption_confirmed_and_unconfirmed():
    d = draft(body())
    a = images.build(config.ROOT / "tmp_389_a", d, {"day": "2026-12-17"}, 5, [], comfy=lambda *a, **k: None, collage_fn=lambda *a, **k: None,
                     gif_fn=lambda *a, **k: None, real_photos=[], revenue=True, spec_confirmed=True, spec_line="45x35x30cm")
    b = images.build(config.ROOT / "tmp_389_b", d, {"day": "2026-12-17"}, 5, [], comfy=lambda *a, **k: None, collage_fn=lambda *a, **k: None,
                     gif_fn=lambda *a, **k: None, real_photos=[], revenue=True, spec_confirmed=False)
    assert "실제 규격을 반영한 배치 예시 이미지" in a["captions"]["place"]
    assert "배치 예시 이미지(규격 미확인)" in b["captions"]["place"]
    import shutil
    shutil.rmtree(config.ROOT / "tmp_389_a", ignore_errors=True)
    shutil.rmtree(config.ROOT / "tmp_389_b", ignore_errors=True)


def test_manuscript_puts_caption_after_place_image(tmp_path):
    imgs = []
    for k in ("cover", "place", "table"):
        p = tmp_path / f"{k}.jpg"
        p.write_bytes(b"x")
        imgs.append((k, p))
    d = draft("첫 문단이에요.\n\n둘째 문단이에요.\n\n셋째 문단이에요.\n\n넷째 문단이에요.")
    asg = {"category": "c", "category_no": "12"}
    ms = publish_naver.write_manuscript(tmp_path, d, asg, imgs, "h", captions={"place": config.PLACE_CAPTION})
    lines = [x for x in ms.read_text(encoding="utf-8").split("\n") if x.strip()]
    i = next(n for n, x in enumerate(lines) if x.startswith("![place]"))
    assert lines[i + 1] == config.PLACE_CAPTION
    assert not lines[i + 1].startswith(("!", "#", "*"))


def test_images_build_includes_place(tmp_path):
    kw = dict(comfy=lambda *a, **k: None, collage_fn=lambda *a, **k: None, gif_fn=lambda *a, **k: None, real_photos=[])
    r = images.build(tmp_path / "a", draft(body()), {"day": "2026-12-17"}, 8, [], revenue=True, spec_confirmed=True, **kw)
    assert r["count"] <= 8 and "place" in [k for k, _ in r["files"]]
    assert "place_image_missing" in r["warnings"] and r["captions"]["place"]
    r2 = images.build(tmp_path / "b", draft(body()), {"day": "2026-12-17"}, 8, [], **kw)
    assert "place" not in [k for k, _ in r2["files"]]


def test_spec_text_used_in_prompt():
    assert "가로 45cm" in draftmod.facts_text({"keyword": "k", "spec_text": "가로 45cm 세로 35cm"})


def test_spec_missing_warning(monkeypatch):
    monkeypatch.setattr(config, "write_json", lambda *a, **k: None)
    calls = []

    def grounder(q):
        calls.append(q)
        if len(calls) == 1:
            return {"ok": True, "text": "요약", "urls": []}
        raise RuntimeError("boom")
    prods = [{"name": "에어프라이어", "link": LINK}]
    f = factsmod.collect("naver_1930", "revenue", "에어프라이어", "2026-12-17", grounder=grounder, products=prods,
                         stock=lambda p: (p, 0))
    assert "spec_missing" in f["warnings"] and f["spec_ok"] is False and f["spec_text"] == ""


def test_link_placeholder_kept_and_grounded():
    """{{link:URL}} 는 subId 를 붙여도 자리표시가 깨지지 않고 M-002·M-004 가 통과한다."""
    from blog_auto import inventory
    inv = {"themes": {"주방": [{"name": "에어프라이어", "shortlink": LINK, "price": 89000}]}}
    b = SPEC_OK + "\n\n" + ("써보면 편해요. " * 60) + "\n\n{{link:" + LINK + "}}\n\n" + config.AFFILIATE_NOTICE
    d = draft(b)
    inventory.stamp_subids_in_draft(d, "naver_1930")
    assert re.search(r"\{\{link:https://link\.coupang\.com/a/abc\?subId=nb1930\}\}", d["body_markdown"])
    r = checks.run_checks(d, "naver_1930", FB, FACTS, asg={**slots.SLOTS["naver_1930"]}, inventory=inv)
    assert "M-002" not in codes(r)
    assert checks.cta_count(d["body_markdown"], "naver_revenue")["affiliate_links"] == 1


def test_install_ref_in_facts(monkeypatch):
    """주방·욕실 설치 여유 기준은 facts(install_ref)에 있어야 글에 숫자로 쓸 수 있다."""
    monkeypatch.setattr(config, "write_json", lambda *a, **k: None)
    f = factsmod.collect("naver_1930", "revenue", "에어프라이어", "2026-12-17",
                         grounder=lambda q: {"ok": True, "text": "요약", "urls": []},
                         products=[{"name": "에어프라이어", "link": LINK}], stock=lambda p: (p, 0))
    assert f["install_ref"]["counter_depth_cm"] == 60 and f["install_ref"]["wall_gap_cm"] == 5
    assert "counter_depth_cm" in draftmod.facts_text(f)
    assert not checks.unverified_numbers("상판 깊이 60cm", f, {**checks.DEFAULT_MUSE["number_grounding"], "spec_units": True})


def test_place_image_right_after_spec_paragraph(tmp_path):
    """배치 예시 이미지는 문서 끝이 아니라 규격 문단 바로 뒤에 붙는다."""
    imgs = []
    for k in ("cover", "place", "table"):
        p = tmp_path / f"{k}.jpg"
        p.write_bytes(b"x")
        imgs.append((k, p))
    d = draft("불편해요.\n\n" + SPEC_OK + "\n\n마무리 문단이에요.\n\n끝 문단이에요.")
    ms = publish_naver.write_manuscript(tmp_path, d, {"category": "c", "category_no": "12"}, imgs, "h",
                                        captions={"place": config.PLACE_CAPTION})
    lines = [x for x in ms.read_text(encoding="utf-8").split("\n") if x.strip()]
    i = next(n for n, x in enumerate(lines) if x.startswith("![place]"))
    j = next(n for n, x in enumerate(lines) if x.startswith("## 실측 규격"))
    assert lines[i + 1] == config.PLACE_CAPTION
    assert j < i <= j + 3
