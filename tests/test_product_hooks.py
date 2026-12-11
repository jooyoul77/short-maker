"""작업 지시서 #193 A — 도입부 훅 변주. 네트워크·GPU·ffmpeg 없음."""
import json

from ai_gateway.quality_gate import check_hook
from studio.pipeline import focus_short
from studio.pipeline import product_hooks as ph
from studio.tools import voice_plan as vp

FIELDS = {"pain": "식칼로 채썰기", "benefit": "다이얼 한 번", "price": 13900, "loss": "손목", "thing": "채칼"}
SCRIPT = ["양배추 채, 아직도 식칼로 썰고 계신가요?", "두께는 들쭉날쭉하고, 시간만 십 분 다 가요.",
          "그런데 이 채칼은 다이얼 한 번만 돌리면 끝나요."]


def _order(**kw):
    o = {"output_name": "a", "hook_text": "원래 훅 괜찮죠?", "hook_fields": dict(FIELDS),
         "script": list(SCRIPT), "narration": " ".join(SCRIPT)}
    o.update(kw)
    return o


def _e(style, name="x"):
    return {"name": name, "style": style, "hook_text": style}


def test_auto_rotation_never_repeats_last_style(tmp_path):
    hist, styles = tmp_path / "h.json", []
    for i in range(12):
        _, info = ph.apply_order(_order(output_name=f"n{i}"), history_path=hist)
        styles.append(info["style"])
    assert all(a != b for a, b in zip(styles, styles[1:]))
    assert set(styles) == set(ph.STYLES)


def test_lru_picks_least_recently_used_style():
    entries = [_e("pain"), _e("question"), _e("warning"), _e("contrast")]
    assert ph.choose_style(_order(), entries) == "pain"
    assert ph.choose_style(_order(), [_e("question")]) == "pain"
    assert ph.choose_style(_order(), []) == "question"


def test_explicit_style_wins_and_is_recorded(tmp_path):
    hist = tmp_path / "h.json"
    ph.append_history(_e("warning"), hist)
    new, info = ph.apply_order(_order(hook_style="warning"), history_path=hist)
    assert info["style"] == new["hook_style"] == "warning" and info["source"] == "generated"
    assert ph.load_history(hist)[-1]["style"] == "warning" and ph.load_history(hist)[-1]["name"] == "a"


def test_all_four_styles_pass_first_3s_gate():
    for style in ph.STYLES:
        new, info = ph.apply_order(_order(hook_style=style), commit=False, history_path="없는파일.json")
        assert info["style"] == style and info["source"] == "generated"
        assert check_hook({"hook_text": new["hook_text"]})[0] == []


def test_generated_hook_uses_at_most_two_lines_of_9():
    for style in ph.STYLES:
        for text in ph.render(style, ph._fields(_order())):
            assert focus_short._wrap_hook(text) == "\\N".join(ph.hook_lines(text)[:2])
        new, _ = ph.apply_order(_order(hook_style=style), commit=False, history_path="없는파일.json")
        lines = focus_short._wrap_hook(new["hook_text"]).split("\\N")
        assert " ".join(lines).split() == new["hook_text"].split()
        assert all(len(x.replace(" ", "")) <= 9 for x in lines)


def test_warning_without_price_falls_back_to_compliant_style(tmp_path):
    order = _order(hook_style="warning", hook_fields={"pain": "식칼로 채썰기"}, product_name="대한명도채칼세트")
    new, info = ph.apply_order(order, history_path=tmp_path / "h.json")
    assert info == {**info, "style": "question", "source": "fallback", "fallback": True}
    assert new["hook_text"] == "아직도 식칼로 채썰기?"


def test_missing_hook_fields_keeps_authored_hook_text(tmp_path):
    hist = tmp_path / "h.json"
    order = {"output_name": "old", "hook_text": "랩 3초 만에 엉켰죠?", "narration": "랩 뜯다 말렸죠?"}
    new, info = ph.apply_order(order, history_path=hist)
    assert new["hook_text"] == order["hook_text"] and new["narration"] == order["narration"]
    assert info["style"] == "custom" and info["source"] == "order" and not hist.exists()


def test_rewrite_opening_replaces_only_first_sentence(tmp_path):
    new, _ = ph.apply_order(_order(hook_rewrite_opening=True, shot_plan=[{"match": "양배추 채", "visuals": ["a"]}]),
                            history_path=tmp_path / "h.json")
    assert new["script"][0].rstrip(".") == new["hook_text"]
    assert new["script"][1:] == SCRIPT[1:]
    assert new["narration"] == " ".join(new["script"])
    assert new["shot_plan"][0]["match"] == new["script"][0]
    only, _ = ph.apply_order({k: v for k, v in _order(hook_rewrite_opening=True).items() if k != "script"},
                             history_path=tmp_path / "h2.json")
    assert only["narration"].endswith(" " + " ".join(SCRIPT[1:]))
    assert only["narration"].startswith(only["hook_text"])


def test_rewrite_opening_keeps_184_voice_plan_cuts(tmp_path):
    for style in ph.STYLES:
        new, _ = ph.apply_order(_order(hook_rewrite_opening=True, hook_style=style), commit=False,
                                history_path=tmp_path / "h.json")
        before = vp.build_plan(" ".join(SCRIPT), llm=False)["cuts"]
        after = vp.build_plan(new["narration"], llm=False)["cuts"]
        assert len(after) == len(before)
        assert after[0]["gate"] == vp.gate_form(new["script"][0])
        assert [c["gate"] for c in after[1:]] == [c["gate"] for c in before[1:]]


def test_history_atomic_write_and_corrupt_file_resets(tmp_path):
    hist = tmp_path / "h.json"
    hist.write_text("{깨짐", encoding="utf-8")
    assert ph.load_history(hist) == []
    for i in range(45):
        ph.append_history(_e("pain", f"n{i}"), hist)
    data = json.loads(hist.read_text(encoding="utf-8"))
    assert data["schema"] == "focus_hook_history_v1" and len(data["entries"]) == 40
    assert list(tmp_path.iterdir()) == [hist]


def test_same_order_rerender_does_not_advance_rotation(tmp_path):
    hist = tmp_path / "h.json"
    first, _ = ph.apply_order(_order(), history_path=hist)
    again, _ = ph.apply_order(_order(), history_path=hist)
    ph.apply_order(_order(output_name="b"), history_path=hist)
    third, _ = ph.apply_order(_order(), history_path=hist)
    assert first["hook_text"] == again["hook_text"] == third["hook_text"]
    assert [e["name"] for e in ph.load_history(hist)] == ["a", "b"]
