"""#296 phonetic_normalizer — 네트워크·GPU·ffmpeg 0회."""
import json

import pytest

from studio import phonetic_normalizer as pn
from studio.tools import voice_plan as vp

OFF_GOLDEN = {            # mode=off 는 오늘의 rule_spoken 과 같다(2026-12-14 실측)
    "161엔": "백육십일엔", "12월 11일": "십이 월 십일 일", "S&P 500": "에스 앤 피 오백", "빚으로": "빚으로",
    "원·달러": "원·달러", "3.5%": "삼점 오 퍼센트", "2시": "두 시", "29만 7,000원": "이십구만 칠천 원",
}
FULL_TARGET = {
    "161엔": "백육십일 엔", "12월 11일": "시비월 시바일", "S&P 500": "에스 앤 피 오백", "빚으로": "비즈로",
    "원·달러": "원 달러", "3.5%": "삼점 오 퍼센트", "2시": "두 시", "29만 7,000원": "이십구만 칠천 원",
}


@pytest.fixture
def pdict(tmp_path):
    p = tmp_path / "d.json"
    p.write_text(json.dumps({"_comment": "x", "replace": {"AI": "에이아이", "S&P 500": "에스 앤 피 오백"}, "stt_equiv": {},
                             "spoken_fix": {"빚으로": "비즈로", "원·달러": "원 달러"},
                             "g2p_allow": ["색연필"]}, ensure_ascii=False), encoding="utf-8")
    return p


@pytest.mark.parametrize("src,want", OFF_GOLDEN.items())
def test_off_golden(src, want, pdict):
    assert pn.to_spoken(src, mode="off", dict_path=pdict) == want


@pytest.mark.parametrize("src,want", FULL_TARGET.items())
def test_full_target(src, want, pdict):
    assert pn.to_spoken(src, mode="full", dict_path=pdict) == want


@pytest.mark.parametrize("src", FULL_TARGET)
def test_verify_ok_and_idempotent(src, pdict):
    sp = pn.to_spoken(src, mode="full", dict_path=pdict)
    assert pn.verify(src, sp)["ok"] is True
    assert pn.to_spoken(sp, mode="full", dict_path=pdict) == sp


def test_to_gate_keeps_display():
    assert pn.to_gate("빚으로") == "빚으로" and pn.to_gate("3.5%") == "3.5%"


def test_off_equals_old_rule_spoken_20_sentences(pdict):
    from studio.pipeline.number_ko import apply_pronunciation, normalize_tts_text
    from studio.tools import script_pronounce_guard as g
    from studio.tools.pronunciation_probe import apply_registry
    sents = ["지난달 소비자 물가는 3.2% 올랐어요.", "기준금리는 2.5%로 동결됐습니다.", "2시에 모여요.", "12월 11일에 발표해요.",
             "23,800원이 이만 삼천팔백 원이에요.", "CPI와 AI 이야기.", "S&P 500은 2.88% 올랐죠.", "3개월 동안 10월부터 6월까지.",
             "원·달러 환율 1,350원.", "빚으로 산 집.", "한국에서 같이 살아요.", "1개 2번 3개월.", "100% 확실해요.",
             "삼 점 이 퍼센트.", "2026-12-14 발표.", "5G와 USB.", "금리 인하 기대.", "연준이 동결했어요.", "20대와 3대 은행.", ""]
    assert len(sents) == 20
    for s in sents:
        old = g.normalize_for_tts(normalize_tts_text(g.read_dates_and_decimals(apply_pronunciation(apply_registry(s)))))
        assert pn.to_spoken(s, mode="off") == old
        assert vp.rule_spoken(s) == pn.to_spoken(s)


def test_pipeline_order_pinned():
    assert pn.PIPELINE == ("registry", "replace", "date", "read_dates", "number_ko", "guard", "unit_space",
                           "middle_dot", "spoken_fix", "g2p")


def test_month_table_and_aliases():
    assert pn.DATE_MONTH[11] == pn.DATE_MONTH[12] == "시비월" and pn.DATE_MONTH[6] == "유월" and pn.DATE_MONTH[10] == "시월"
    assert pn.verify("11월 3일", "시비월 삼일")["ok"] and pn.verify("12월 3일", "시비월 삼일")["ok"]
    assert pn.to_spoken("3개월", mode="full") == "삼 개월"          # 개월 의 월 은 건드리지 않는다


def test_missing_or_broken_dict_no_exception(tmp_path):
    assert pn.to_spoken("빚으로 3.5%", mode="full", dict_path=tmp_path / "none.json").endswith("퍼센트")
    bad = tmp_path / "b.json"
    bad.write_text("{not json", encoding="utf-8")
    assert pn.to_spoken("3.5%", mode="full", dict_path=bad) == "삼점 오 퍼센트"


def test_comment_key_does_not_break_load(pdict):
    assert pn._load_dict(pdict)["spoken_fix"]["빚으로"] == "비즈로"


# --- G2P 규칙 (규칙당 2개)
def test_liaison():
    assert pn.rule_liaison("먹어요") == "머거요" and pn.rule_liaison("좋아요") == "조아요"


def test_liaison_double_final():
    assert pn.rule_liaison("앉아서") == "안자서" and pn.rule_liaison("않아") == "아나"


def test_double_final_simplify():
    assert pn.rule_double_final("닭") == "닥" and pn.rule_double_final("앉다") == "안다"


def test_double_final_exceptions():
    assert pn.rule_double_final("읽고") == "일고" and pn.rule_double_final("밟다") == "밥다"


def test_h_contraction():
    assert pn.rule_h("좋다") == "조타" and pn.rule_h("놓고") == "노코"


def test_h_after_stop():
    assert pn.rule_h("축하") == "추카" and pn.rule_h("입학") == "이팍"


def test_palatalize():
    assert pn.rule_palatalize("굳이") == "구지" and pn.rule_palatalize("같이") == "가치"


def test_lateral():
    assert pn.rule_lateral("신라") == "실라" and pn.rule_lateral("칼날") == "칼랄"


def test_lateral_sino_suffix_nn():
    assert pn.rule_lateral("생산량") == "생산냥"


def test_n_insertion():
    assert pn.rule_n_insertion("색연필") == "생년필" and pn.rule_n_insertion("한여름") == "한녀름"


def test_n_insertion_only_listed_words():
    assert pn.rule_n_insertion("먹여") == "먹여"


def test_g2p_skips_single_syllable_numbers_latin():
    assert pn.apply_standard_pronunciation("값 백육십일 ABC 3개") == "값 백육십일 ABC 3개"
    assert pn.apply_standard_pronunciation("먹어요, 좋아요.") == "머거요, 조아요."


# --- mode 차이
def test_mode_differences(pdict):
    src = "색연필 좋아요 빚으로"
    off = pn.to_spoken(src, mode="off", dict_path=pdict)
    safe = pn.to_spoken(src, mode="safe", dict_path=pdict)
    full = pn.to_spoken(src, mode="full", dict_path=pdict)
    assert off == src
    assert safe == "생년필 좋아요 비즈로"        # safe: spoken_fix + g2p_allow 만
    assert full == "생년필 조아요 비즈로"


def test_mode_env_default(monkeypatch):
    monkeypatch.setenv("SHORTS_PHONETIC_MODE", "off")
    assert pn.default_mode() == "off"
    monkeypatch.setenv("SHORTS_PHONETIC_MODE", "bogus")
    assert pn.default_mode() == pn.DEFAULT_MODE


def test_finish_spoken_for_stats_tts_text(pdict):
    assert pn.finish_spoken("원·달러", "원·달러", mode="full", dict_path=pdict) == "원 달러"
    assert pn.finish_spoken("원·달러", "원·달러", mode="off", dict_path=pdict) == "원·달러"


# --- 토큰
@pytest.mark.parametrize("src", list(FULL_TARGET) + ["2025년에는 색연필 좋아요, 먹어요.", "한국에서 같이 입학 3.5% 올랐고 12월 11일에 161엔"])
def test_token_offsets_exact(src, pdict):
    r = pn.to_spoken_with_map(src, mode="full", dict_path=pdict)
    assert r["schema"] == "phonetic_v1" and r["display"] == src and r["warnings"] == []
    toks = r["tokens"]
    assert toks[0]["src"][0] == 0 and toks[0]["out"][0] == 0
    assert toks[-1]["src"][1] == len(src) and toks[-1]["out"][1] == len(r["spoken"])
    for a, b in zip(toks, toks[1:]):
        assert a["src"][1] == b["src"][0] and a["out"][1] == b["out"][0]
    assert "".join(r["spoken"][t["out"][0]:t["out"][1]] for t in toks) == r["spoken"]
    assert "".join(src[t["src"][0]:t["src"][1]] for t in toks) == src
    for t in toks:
        assert t["kind"] in ("num", "date", "abbr", "word", "punct")


def test_spoken_offset_maps_chunk_boundaries(pdict):
    r = pn.to_spoken_with_map("161엔 올랐고", mode="full", dict_path=pdict)
    pos = len("161엔 ")
    assert r["spoken"][pn.spoken_offset(r["tokens"], pos):].startswith("올랐고")


def test_number_geon_to_kkeon_spoken_only():
    from studio.phonetic_normalizer import to_spoken
    s = to_spoken("신고 3건, 사건 조건 이 건은 그대로")
    assert "껀" in s and "사건 조건 이 건은" in s
    assert "건" in "신고 3건"          # 화면 표기는 호출자가 display 로 유지


def test_tts_numbers_geon_kkeon():
    from ai_gateway.tts_numbers import to_spoken_tts
    s = to_spoken_tts("18.1만 건, 사건")
    assert "만 껀" in s and "사건" in s
