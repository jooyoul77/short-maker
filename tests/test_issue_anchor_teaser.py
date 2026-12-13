"""#198 B·C: 다음 편 예고 슬롯·앵커 루프 선택. 렌더·TTS 없이."""
import pytest
from PIL import Image

from stats_longform import shorts_issue_json as ij
from stats_longform import shorts_render as sr
from studio import direct_run as dr


def payload(**kw):
    return {"title": "t", "hook": ["a", "b"], "beats": [["하나", ["a", "b", "c"]], ["둘", ["a", "b", "c"]]],
            "facts": [{"text": "x", "source": "y", "as_of": "z"}], **kw}


def test_direct_run_accepts_next_teaser_and_anchor(tmp_path):
    out = dr.check_issue(payload(next_teaser="다음 편은 셧다운 시한", anchor="pip"), tmp_path)
    assert out["next_teaser"] == "다음 편은 셧다운 시한" and out["anchor"] == "pip"
    plain = dr.check_issue(payload(), tmp_path)
    assert not {"next_teaser", "anchor", "anchor_loop"} & set(plain)
    with pytest.raises(ValueError):
        dr.check_issue(payload(next_teaser="가\n나"), tmp_path)


def test_direct_run_rejects_bad_anchor(tmp_path):
    with pytest.raises(ValueError, match="anchor"):
        dr.check_issue(payload(anchor="full"), tmp_path)


def test_anchor_loop_path_must_exist_and_be_allowed(tmp_path):
    queue = tmp_path / "q"
    queue.mkdir()
    (queue / "loop.mp4").write_bytes(b"x")
    (tmp_path / "out.mp4").write_bytes(b"x")
    assert dr.check_issue(payload(anchor_loop="loop.mp4"), queue)["anchor_loop"].endswith("loop.mp4")
    for bad in ("none.mp4", str(tmp_path / "out.mp4")):
        with pytest.raises(ValueError, match="anchor_loop"):
            dr.check_issue(payload(anchor_loop=bad), queue)


def test_anchor_plan_none_keeps_vtuber():
    p = ij.anchor_plan({}, 40.0)
    assert p["mode"] == "none" and p["skip_vtuber"] is False
    p = ij.anchor_plan({"anchor": "pip"}, 40.0)
    assert p["skip_vtuber"] is True and p["loop"].endswith("anchor_real_desk_loop_5s.mp4")


def test_anchor_plan_opening_over_59s_falls_back():
    p = ij.anchor_plan({"anchor": "opening"}, 56.0)
    assert p["mode"] == "none" and p["skip_vtuber"] is False and "59초" in p["reason"]
    assert ij.anchor_plan({"anchor": "opening"}, 50.0)["mode"] == "opening"


def test_teaser_layer_draws_above_cta():
    box = sr.teaser_layer("다음 편은 미국 셧다운 시한", 1.0).getbbox()
    assert box[1] >= 1604 and box[3] <= 1668 and box[3] < sr.CTA_Y - 52
    wide = sr.teaser_layer("가" * 60, 1.0).getbbox()
    assert wide[0] >= 40 and wide[2] <= sr.SW - 40


def test_teaser_validate_blocks_english_and_long():
    ep = {"allowed_numbers": [], "charts": {}, "stats": {}, "backgrounds": []}

    def errs(t):
        return sr.validate({"beats": [], "hook": [], "cta_text": "구독", "charts": {}, "next_teaser": t}, ep)

    assert errs(None) == [] and errs("다음 편은 셧다운") == []
    assert any("영어" in e for e in errs("다음 편 FOMC"))
    assert any("초과" in e for e in errs("가" * 35))
    assert any("링크" in e for e in errs("링크 확인"))
    assert any("숫자" in e for e in errs("다음 편은 77퍼센트"))


def test_teaser_skipped_over_59_seconds():
    assert sr.teaser_for("예고", 59.5) is None and sr.teaser_for("예고", 40.0) == "예고"


@pytest.mark.parametrize("teaser,expected", [(None, 0), ("다음 편 예고", 1)])
def test_teaser_layer_only_called_with_next_teaser(monkeypatch, teaser, expected):
    ep = {"charts": {}, "stats": {}}
    spec = {"cta_text": "구독", "next_teaser": teaser, "bg": "b01"}
    monkeypatch.setattr(sr.lr, "time_chunks", lambda text, *a: [(text, 0.0, 1.0)],
                        raising=False)   # 현재 longform_render 에 없는 함수(기존 결함)
    pl = sr.plan(spec, ep, [{"text": "하나", "visual": "bg:b01", "audio_sec": 5.0, "sentences": []}])
    assert pl["teaser_sec"] == (sr.TEASER_SEC if teaser else 0)
    blank = Image.new("RGBA", (sr.SW, sr.SH))
    calls = []
    monkeypatch.setattr(sr, "vbg", lambda p: blank.convert("RGB"))
    for name in ("top_layer", "sub_layer", "cta_layer"):
        monkeypatch.setattr(sr, name, lambda *a: blank)
    monkeypatch.setattr(sr, "teaser_layer", lambda *a: calls.append(a) or blank)
    sr.Frames(pl, spec, {"b01": "x.png"}).at(pl["cta_start"] + 1.0)
    assert len(calls) == expected


def test_shorts_02_teaser_defaults_off():
    from stats_longform import shorts_02 as s2
    assert s2.TEASER is None


def test_tts_engine_key(tmp_path):
    assert dr.check_issue(payload(tts_engine="edge_sunhi"), tmp_path)["tts_engine"] == "edge_sunhi"
    assert "tts_engine" not in dr.check_issue(payload(), tmp_path)
    with pytest.raises(ValueError, match="tts_engine"):
        dr.check_issue(payload(tts_engine="sohee"), tmp_path)
