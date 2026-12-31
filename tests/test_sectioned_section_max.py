"""칸 본문이 상한(smax+60)을 넘으면 그 칸만 줄여 다시 쓰게 한다 — 6칸 합이 상한을 넘어 조립 전체가 실패하던 문제(2026-12-30)."""
import json

from blog_auto import sectioned

META = {"title": "ReaR 복구 어떻게 하나요", "hook": "복구가 안 되면 하루가 날아가요", "tags": ["a", "b", "c", "d", "e"],
        "faq": [{"q": "q1", "a": "a1"}, {"q": "q2", "a": "a2"}], "fact_used": []}
TABLE = {"table_rows": [["항목", "A", "B"], ["가", "1", "2"], ["나", "3", "4"]]}


def _paras(each):
    return {"paragraphs": [("가" * (each // 3) + ". ") * 3] * 3}


def _gen_factory(first_each, retry_each, seen):
    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps(META)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        seen.append("줄여" in prompt)
        return {"text": json.dumps(_paras(retry_each if "줄여" in prompt else first_each))}
    return gen


def test_absurdly_long_section_is_asked_to_shorten_then_assembles():
    seen = []
    d = sectioned.build(_gen_factory(300, 90, seen), "sys", "facts", "키워드")
    assert d is not None and any(seen) and len(d["body_markdown"]) <= 2000


def test_moderately_long_sections_are_trimmed_by_code_not_rejected():
    seen = []
    d = sectioned.build(_gen_factory(135, 135, seen), "sys", "facts", "키워드")   # 칸당 약 400자 × 6 = 2,400자 > 2,000
    assert d is not None and not any(seen) and len(d["body_markdown"]) <= 2000


def test_in_range_section_is_not_retried():
    seen = []
    d = sectioned.build(_gen_factory(90, 90, seen), "sys", "facts", "키워드")
    assert d is not None and not any(seen)


def _short_first_factory(first_each, other_each):
    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps(META)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        each = first_each if "키워드·주제 선정" in prompt else other_each
        return {"text": json.dumps({"paragraphs": ["가" * each] * 3})}
    return gen


def test_one_stubbornly_short_section_is_accepted_if_total_reaches_lower_bound():
    # 첫 칸은 3번 모두 150자(하한 260 의 절반 이상) — 조립 전체를 버리지 않는다
    d = sectioned.build(_short_first_factory(50, 100), "sys", "facts", "키워드")
    assert d is not None and len(d["body_markdown"]) >= 1300


def test_all_short_sections_fail_with_total_reason():
    assert sectioned.build(_short_first_factory(50, 50), "sys", "facts", "키워드") is None
    assert "합계" in sectioned.LAST_FAIL


def test_short_total_triggers_top_up_of_shortest_section():
    calls = {"topup": 0}

    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps(META)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        if "[보강]" in prompt:
            calls["topup"] += 1
            return {"text": json.dumps({"paragraphs": ["가" * 110] * 3})}      # 330자
        # 일반 요청: 첫 칸은 150자(하한 260 의 절반 이상), 나머지는 210자(둘 다 하한 절반 이상) — 합계가 하한의 110% 미만이 되도록
        each = 50 if "키워드·주제 선정" in prompt else 70
        return {"text": json.dumps({"paragraphs": ["가" * each] * 3})}
    d = sectioned.build(gen, "sys", "facts", "키워드")
    assert d is not None and calls["topup"] >= 1


def test_safe_banned_word_in_section_is_fixed_not_retried():
    seen = []

    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps(META)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        seen.append(prompt)
        return {"text": json.dumps({"paragraphs": ["다양한 방법을 " + "가" * 90] * 3})}
    d = sectioned.build(gen, "sys", "facts", "키워드")
    assert d is not None and "다양한" not in d["body_markdown"] and not any("직전 응답 반려" in p for p in seen)


def test_dup_sentences_finds_repeated_sentence_across_sections():
    a = "리눅스 백업 자동화 시스템을 제대로 갖추지 않으면 중요한 서버 데이터를 잃어요."
    b = "리눅스 백업 자동화 시스템을 제대로 갖추지 않으면 중요한 서버 데이터를 한순간에 잃어요."
    out = [("가", [a, "전혀 다른 문장으로 시작하는 둘째 문단이에요 정말로요."]), ("나", [b, "또 다른 새로운 내용을 설명하는 문장이에요 확실히요."])]
    d = sectioned.dup_sentences(out)
    assert list(d) == ["나"] and len(d["나"]) == 1


def test_dedupe_switch_rewrites_only_duplicate_section(monkeypatch):
    monkeypatch.setenv("BLOG_SECTION_DEDUP", "1")
    same = "리눅스 백업 자동화를 안 하면 서버 데이터를 한순간에 모두 잃을 수 있어요"

    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps(META)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        if "[중복]" in prompt:
            return {"text": json.dumps({"paragraphs": [f"{'새로운 사실 설명 ' * 5}문단{i}이에요" for i in range(3)]})}
        return {"text": json.dumps({"paragraphs": [same + ". " + "가" * 80, "나" * 90, "다" * 90]})}
    d = sectioned.build(gen, "sys", "facts", "키워드")
    assert d is not None and sectioned.LAST_STATS["dup_before"] >= 1 and sectioned.LAST_STATS["dup_after"] < sectioned.LAST_STATS["dup_before"]


def test_dedupe_rewrite_that_grows_is_trimmed_to_upper_bound(monkeypatch):
    monkeypatch.setenv("BLOG_SECTION_DEDUP", "1")
    same = "리눅스 백업 자동화를 안 하면 서버 데이터를 한순간에 모두 잃을 수 있어요"

    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps(META)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        if "[중복]" in prompt:     # 재작성 결과가 아주 길다
            return {"text": json.dumps({"paragraphs": [("새로운 설명 문장이에요. " * 12) + f"{i}번째" for i in range(4)]})}
        return {"text": json.dumps({"paragraphs": [same + ". " + "가" * 100, "나" * 100, "다" * 100]})}
    d = sectioned.build(gen, "sys", "facts", "키워드")
    assert d is not None and len(d["body_markdown"]) <= 2000


def test_single_sentence_paragraphs_over_upper_bound_are_trimmed_by_dropping_paragraph():
    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps(META)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        return {"text": json.dumps({"paragraphs": ["가" * 125] * 3})}      # 칸당 375자·문장 1개짜리 문단 × 6 = 2,250+ > 2,000
    d = sectioned.build(gen, "sys", "facts", "키워드")
    assert d is not None and len(d["body_markdown"]) <= 2000


def test_section_prompt_assigns_perspective_only_when_present_in_facts():
    seen = {}

    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps(META)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        for h in ("자료 수집", "장단점"):
            if f"지금 쓸 칸: `## {h}`" in prompt:
                seen[h] = "[관점:" in prompt.split("지금 쓸 칸")[1]
        return {"text": json.dumps({"paragraphs": ["가" * 110, "나" * 110, "다" * 110]})}
    sectioned.build(gen, "sys", "[관점: 설치·설정]\n줄\n\n[관점: 장애·주의]\n줄", "키워드")
    assert seen == {"자료 수집": True, "장단점": True}
    seen.clear()
    sectioned.build(gen, "sys", "그냥 facts", "키워드")
    assert seen == {"자료 수집": False, "장단점": False}


def test_meta_safe_banned_words_are_replaced_not_rejected():
    calls = {"meta": 0}
    bad_meta = dict(META, title="백업을 통해 지키는 서버", hook="자료를 통해 확인해요")

    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            calls["meta"] += 1
            return {"text": json.dumps(bad_meta)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        return {"text": json.dumps({"paragraphs": ["가" * 110, "나" * 110, "다" * 110]})}
    d = sectioned.build(gen, "sys", "facts", "키워드")
    assert d is not None and calls["meta"] == 1 and "통해" not in d["title"] and "통해" not in d["hook"]


def test_sections_are_written_in_parallel_and_keep_heading_order(monkeypatch):
    import threading
    import time
    monkeypatch.setenv("BLOG_SECTION_PAR", "3")
    live, peak, lock = [0], [0], threading.Lock()

    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps(META)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        with lock:
            live[0] += 1
            peak[0] = max(peak[0], live[0])
        time.sleep(0.1)
        with lock:
            live[0] -= 1
        return {"text": json.dumps({"paragraphs": ["가" * 110, "나" * 110, "다" * 110]})}
    d = sectioned.build(gen, "sys", "facts", "키워드")
    assert d is not None and peak[0] >= 2
    heads = [x for x in d["body_markdown"].splitlines() if x.startswith("## ")]
    assert len(heads) == 6 and heads[0].startswith("## 왜 지금")


def test_par_one_is_sequential(monkeypatch):
    monkeypatch.setenv("BLOG_SECTION_PAR", "1")
    seen = []

    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps(META)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        seen.append("앞 칸 요지: (첫 칸)" in prompt)
        return {"text": json.dumps({"paragraphs": ["가" * 110, "나" * 110, "다" * 110]})}
    assert sectioned.build(gen, "sys", "facts", "키워드") is not None
    assert seen[0] is True and seen[1] is False


def test_safe_fixes_correct_common_misspellings():
    assert sectioned.apply_safe_fixes("도움이 되요. 완료됬어요. 몇일 걸려요.") == "도움이 돼요. 완료됐어요. 며칠 걸려요."


def test_last_attempt_accepts_half_size_section_even_when_earlier_attempts_were_broken_json():
    state = {"n": 0}

    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps(META)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        if "지금 쓸 칸: `## 특장점`" in prompt:
            state["n"] += 1
            if state["n"] <= 2:
                return {"text": "죄송합니다 JSON 이 아니에요"}          # 앞선 2번은 JSON 깨짐 → check 가 안 불린다
            return {"text": json.dumps({"paragraphs": ["가" * 70, "나" * 70, "다" * 70]})}      # 마지막 시도: 210자(절반 이상)
        return {"text": json.dumps({"paragraphs": ["가" * 110, "나" * 110, "다" * 110]})}
    assert sectioned.build(gen, "sys", "facts", "키워드") is not None
