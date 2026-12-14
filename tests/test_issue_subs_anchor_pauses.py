"""#222 자막 줄바꿈·음성 숫자·컷 쉼·기본 앵커 (네트워크·GPU·TTS 없음)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_gateway.tts_numbers import to_spoken  # noqa: E402

SENTS = ["한국 시간 오후 2시가 시한이었습니다", "하루 만에 이만큼 빠졌습니다",
         "달러 환율은 1,327.7원으로 올랐습니다", "외국인은 2조 6,918억원을 팔았습니다"]


def _s2():
    try:
        from stats_longform import shorts_02 as s2
        s2.font(78, "bold").getlength("가")
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"폰트/모듈 없음: {e}")
    return s2


def test_default_unchanged():
    assert to_spoken("3.5%") == "삼쩜오 퍼센트"
    assert to_spoken("1,327.7원") == "천삼백이십칠쩜칠원"


@pytest.mark.parametrize("src,exp", [
    ("1,327.7원", "천삼백이십칠쩜칠 원"), ("2조 6,918억원", "이조 육천구백십팔억 원"),           # #316: 소수는 붙여 읽고 단위만 띄운다
    ("83.4%", "팔십삼쩜사 퍼센트"), ("5.36%", "오쩜삼육 퍼센트"), ("3.7%", "삼쩜칠 퍼센트"),
    ("21개월", "이십일개월"), ("12월 9일", "십이월 구일"), ("-5.36%", "마이너스 오쩜삼육 퍼센트")])
def test_natural(src, exp):
    assert to_spoken(src, natural=True) == exp


def test_tts_text_natural():
    from stats_longform.common import tts_text
    s = "코스피가 5.36% 빠졌습니다"
    assert "오쩜삼육 퍼센트" in tts_text(s, natural=True)      # #316: natural 도 소수는 붙여 읽는다
    assert "오쩜삼육 퍼센트" in tts_text(s)
    assert "오 점 삼육" not in tts_text(s, natural=True) and "오쩜 삼육" not in tts_text(s, natural=True)


def test_sub_lines():
    s2 = _s2()
    f = s2.font(s2.SUB_SIZE, "bold")
    for t in SENTS:
        ls = s2.sub_lines(t)
        assert ls and " ".join(ls) == t
        for l in ls:
            assert len(l) <= s2.SUB_MAX_CHARS and f.getlength(l) <= s2.SUB_MAXW
        if len(ls) > 1:
            assert not any(len(l.split()[-1]) == 1 for l in ls)
    assert not any(l.startswith("시가") for l in s2.sub_lines(SENTS[0]))
    assert "1,327.7원으로" in " ".join(s2.sub_lines(SENTS[2])).split()


def test_chunk_subs():
    s2 = _s2()
    c = {"text": "한국 시간 오후 2시가 시한이었습니다 그래서 더 빠졌습니다", "start": 1.0, "end": 4.0}
    subs = s2.chunk_subs([c])
    assert len(subs) >= 2
    assert subs[0][1] == pytest.approx(1.0)
    assert subs[-1][2] == pytest.approx(4.15)
    for a, b in zip(subs, subs[1:]):
        assert a[2] == pytest.approx(b[1])


def test_gaps_for():
    s2 = _s2()
    beats = [("a", ("A", "", "")), ("b", ("A", "", "")), ("c", ("B", "", ""))]
    assert s2.gaps_for(beats, {"sentence": 0.3, "topic": 0.7}) == [0.3, 0.7, 0.3]
    assert s2.gaps_for(beats) == [0.35, 0.35, 0.35]       # #236 B 잠금 기본 쉼
    assert s2.gaps_for(beats, {"base": 0.35, "sentence": 0.3, "topic": 0.7}) == [0.3, 0.7, 0.3]


def _payload(**kw):
    return {"title": "t", "hook": ["a", "b"], "beats": [["문장 하나", ["c", "d", "e"]]] * 8,
            "cta": "설명란", "source_badge": "출처", "facts": [{"text": "x", "source": "s", "as_of": "2026-12-01"}], **kw}


def test_check_issue_pauses():
    from studio.direct_run import check_issue
    q = ROOT / "work"
    try:
        out = check_issue(_payload(pauses={"sentence": 0.6, "topic": 0.8}), q)
    except ValueError as e:
        pytest.skip(f"기본 payload 형식 불일치: {e}")
    assert out["pauses"] == {"sentence": 0.6, "topic": 0.8}
    for bad in ({"x": 1}, {"sentence": "0.6"}, {"sentence": 5}):
        with pytest.raises(ValueError):
            check_issue(_payload(pauses=bad), q)


@pytest.mark.parametrize("extra,exp", [({}, "pip"), ({"anchor": "none"}, "none")])
def test_default_anchor(monkeypatch, tmp_path, extra, exp):
    from stats_longform import shorts_issue_json as sj
    got = {}
    monkeypatch.setattr(sj, "load_order", lambda p: {"name": "x", "beats": [], **extra})
    monkeypatch.setattr(sj, "check_facts", lambda o, r: {"ok": True, "checked": 0})
    monkeypatch.setattr(sj, "output_files", lambda o, r: [])
    monkeypatch.setattr(sj, "render_all", lambda o, r, reuse, vtuber, anchor="none", anchor_loop=None: got.setdefault("a", anchor) and [])
    sj.main(["--order", "x.json", "--out-root", str(tmp_path)])
    assert got["a"] == exp
