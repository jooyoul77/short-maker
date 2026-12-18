"""Phase 72 (작업 지시서 #66): 제품 쇼츠 실사진 포커스 이동 파이프라인 — 네트워크·GPU 불필요."""
from __future__ import annotations

import json

from studio import guards
from studio.core.paths import ROOT
from studio.pipeline import audio_kit
from studio.pipeline import ffmpeg as ff
from studio.pipeline import focus_short as fs
from studio.pipeline import real_photo as rp

ORDER = ROOT / "docs" / "orders" / "wrap_cutter_v1_real.json"


def test_product_default_real_photo_mode():
    o = guards.apply_order_guards({"kit": "x", "template": "product_short", "narration": "랩 3초 만에 엉켰죠?"})
    assert o["real_photo_mode"] is True
    o = guards.apply_order_guards({"kit": "x", "template": "product_short", "real_photo_mode": False})
    assert o["real_photo_mode"] is False
    o = guards.apply_order_guards({"kit": "x", "narration": "안녕하세요"})
    assert "real_photo_mode" not in o


def test_worker_routes_product_to_focus_short():
    from studio.worker import use_focus_short
    assert use_focus_short({"template": "product_short", "real_photo_mode": True})
    assert not use_focus_short({"template": "product_short", "real_photo_mode": True, "pipeline": "classic"})
    assert not use_focus_short({"template": "product_short", "real_photo_mode": False})


def test_wrap_cutter_order_passes_gate_and_has_no_hands():
    from ai_gateway.quality_gate import check_shorts_order
    o = json.loads(ORDER.read_text(encoding="utf-8"))
    r = check_shorts_order(o)
    assert r["passes"], r["reasons"]
    bad = {**o, "stills": [{"id": "a", "prompt": "hands holding the box"}]}
    assert any("[손]" in x for x in check_shorts_order(bad)["reasons"])


def test_plan_cuts_rhythm():
    rh = rp.load_rhythm()
    cuts = fs.plan_cuts(26.0, [3.1, 5.0, 8.2, 12.0], rh)
    assert abs(sum(cuts) - 26.0) < 1 / 30 + 1e-6
    assert 0.9 <= cuts[0] <= 1.2
    assert 1.2 <= sum(cuts[1:]) / (len(cuts) - 1) <= 1.6
    assert max(cuts) <= 1.6 + 0.3


def test_assign_shots_follows_plan_and_avoids_repeats(tmp_path):
    rh = rp.load_rhythm()
    vis = {k: {"id": k, "path": tmp_path / f"{k}.png", "source": "flux_still", "focus": [[0.4, 0.5]]}
           for k in ("a", "b", "c")}
    order = {"shot_plan": [{"match": "첫", "visuals": ["a", "b"]}, {"match": "둘", "visuals": ["c"]}]}
    cuts = fs.plan_cuts(8.0, [], rh)
    spans = [(0.0, 4.0, "첫 문장"), (4.0, 8.0, "둘째 문장")]
    shots = fs.assign_shots(cuts, spans, order, vis, rh)
    assert shots[0]["visual"] in ("a", "b") and shots[0]["move"] == "zoom_in"
    assert all(x["visual"] != y["visual"] for x, y in zip(shots, shots[1:]))
    assert any(s["move"] == "focus_detail" and "fx" in s["kb"] for s in shots)


def test_focus_detail_kb_filter():
    clip = {"id": "c001", "kind": "still", "src": "x.png", "in": 0.0, "out": 1.4,
            "kb": {"move": "focus_detail", "z0": 1.35, "z1": 1.45, "fx": 0.4, "fy": 0.47}}
    args, _ = ff.segment_args(clip, "o.mp4", 1080, 1920, 30)
    fc = args[args.index("-filter_complex") + 1]
    assert "iw*0.4-iw/zoom/2" in fc and "ih*0.47-ih/zoom/2" in fc


def test_kitchen_snap_and_events():
    x = audio_kit.sfx_kitchen_snap()
    assert x.shape[1] == 2 and abs(x.shape[0] / audio_kit.SR - 0.18) < 0.01
    shots = [{"start": round(i * 1.3, 3)} for i in range(12)]
    t = fs.sfx_events(shots, "kitchen_snap", 2, 15.6)
    assert t and all(b - a >= 1.2 for a, b in zip(t, t[1:]))


def test_default_stills_strip_hands():
    st = fs.default_stills({"product_en": "first-person close-up of hands using a sleek white wrap cutter, kitchen"})
    assert st and all("hand" not in s["prompt"].lower() for s in st)


def test_kinetic_lines_do_not_overlap():
    """Phase 75: 다음 줄 첫 이벤트(0.05초 앞당김)와 이전 줄 마지막 이벤트가 겹치지 않는다."""
    from ai_gateway import kinetic_subs as ks
    words = [{"word": w, "start": i * 0.3, "end": i * 0.3 + 0.25}
             for i, w in enumerate("남자 겨울 선물, 3만 원대로 실패 안 하는 법 아세요?".split())]
    ev = ks.build_events(words, None, 10)
    for a, b in zip(ev, ev[1:]):
        assert a["end"] <= b["start"] + 1e-6


def test_guard_product_short_defaults_no_i2v():
    from studio.guards import apply_order_guards
    o = apply_order_guards({"template": "product_short"})
    assert o["real_photo_mode"] is True and o["no_i2v"] is True
    assert "no_i2v" not in apply_order_guards({"template": "product_short", "real_photo_mode": False})


def test_compare_ids_and_badges(tmp_path):
    from studio.pipeline import focus_short as fs
    vis = {"before": {"source": "real_photo"}, "after": {"source": "real_photo"}}
    assert fs.compare_ids({}, vis) == ("before", "after")
    assert fs.compare_ids({"compare": False}, vis) is None
    shots = [{"start": 0.0, "dur": 1.0, "visual": "before"}, {"start": 1.0, "dur": 1.0, "visual": "before"},
             {"start": 2.0, "dur": 1.0, "visual": "after"}]
    ov = fs.badge_overlays(shots, vis, {"badges": {"spec": "C타입"}}, 3.0, tmp_path)
    kinds = [(o["kind"], o["start"], o["end"]) for o in ov]
    assert ("before", 0.0, 2.0) in kinds and ("after", 2.0, 3.0) in kinds and any(k[0] == "spec" for k in kinds)


def test_make_compare_badges_do_not_overlap(tmp_path):
    from PIL import Image
    from studio.pipeline import focus_short as fs
    for n in ("b", "a"):
        Image.new("RGB", (fs.W, fs.H), (80, 80, 80)).save(tmp_path / f"{n}.png")
    order = {"badges": {"before": "물통 분리 전", "after": "통째로 분리 통세척", "spec": "3.5L · 23,800원"}}
    out = fs.make_compare(tmp_path / "b.png", tmp_path / "a.png", order, tmp_path / "img" / "compare.png")
    assert out.exists()
    ab = Image.open(tmp_path / "img" / "badges" / "cmp_after.png")
    sb = Image.open(tmp_path / "img" / "badges" / "cmp_spec.png")
    assert fs.BADGE_XY[0] + ab.width + 24 > fs.W - fs.BADGE_XY[0] - sb.width  # 같은 줄이면 겹칠 조합 → 아래 줄로


def test_reference_scenes_pin(tmp_path):
    from PIL import Image
    from studio.pipeline import focus_short as fs
    Image.new("RGB", (900, 900), (200, 0, 0)).save(tmp_path / "p1.jpg")
    Image.new("RGB", (900, 1100), (0, 200, 0)).save(tmp_path / "p2.jpg")
    o = {"reference_images": [{"path": str(tmp_path / "p2.jpg"), "scenes": ["after", "tank"]},
                              {"path": str(tmp_path / "p1.jpg"), "scenes": ["after"]}], "stills": []}
    vis, _ = fs.collect_visuals(o, tmp_path / "w", [tmp_path])
    assert set(vis) == {"after", "tank"} and vis["after"]["origin"].endswith("p2.jpg")


def test_cta_text_has_number_and_single_line():
    assert fs.cta_text({"product_number": "12"}) == "프로필 → litt.ly [12번]"
    assert fs.cta_text({"littly_no": "08"}) == "프로필 → litt.ly [08번]"
    assert fs.cta_text({}) == "프로필 → litt.ly"
    for o in ({"product_number": "12"}, {"littly_no": "08"}, {}):
        assert "\n" not in fs.cta_text(o)


def test_transcribe_words_does_not_prompt_with_script(monkeypatch):
    """short_23: 대본을 initial_prompt 로 넣으면 whisper 단어 시각이 밀렸다(v1 1.4초·v3 24초).
    전사는 프롬프트 없이 하고 글자만 대본에 맞춘다 — 명시적 prompt 만 initial_prompt 로 간다."""
    from types import SimpleNamespace
    from ai_gateway import kinetic_subs as ks
    seen = {}

    class _Model:
        def transcribe(self, *a, **kw):
            seen.update(kw)
            seg = SimpleNamespace(words=[
                SimpleNamespace(word="사람이", start=29.6, end=30.0, probability=0.91),
                SimpleNamespace(word="지나가면", start=30.0, end=30.8, probability=0.93)])
            return [seg], None

    monkeypatch.setattr(ks, "load_whisper", lambda *a, **k: (_Model(), "cpu", "int8"))
    monkeypatch.setattr(ks, "_load_16k", lambda *a, **k: None)
    words = ks.transcribe_words("dummy.wav", script="사람이 지나가면")
    assert seen.get("initial_prompt") is None
    assert [w["word"] for w in words] == ["사람이", "지나가면"]      # 글자는 대본으로 정렬
    assert abs(words[0]["start"] - 29.6) < 1e-6

    ks.transcribe_words("dummy.wav", prompt="경제 뉴스 아나운서")
    assert seen.get("initial_prompt") == "경제 뉴스 아나운서"            # 발음 선검증 힌트는 유지
    assert [w["word"] for w in ks.transcribe_words("dummy.wav")] == ["사람이", "지나가면"]


def test_clamp_word_starts_late_to_onset_and_cap(monkeypatch):
    """short_23 v5: whisper 가 앞 무음/앞 말 꼬리를 단어 start 에 붙인 경우 실제 말 시작 쪽으로 늦춘다(최대 0.9초)."""
    import numpy as np
    from ai_gateway import kinetic_subs as ks
    sr = 16000
    x = np.zeros(sr * 2, dtype=np.float32)
    x[int(0.5 * sr):int(0.9 * sr)] = 0.3
    x[int(1.5 * sr):] = 0.3
    monkeypatch.setattr(ks, "_load_16k", lambda *a, **k: x)
    words = [{"word": "가", "start": 0.2, "end": 0.9},     # 무음에서 시작 → 0.5(onset)
             {"word": "나", "start": 0.5, "end": 0.9},     # 이미 말소리 중 → 그대로
             {"word": "다", "start": 0.4, "end": 0.9}]     # 침묵 0.1초(15프레임 미만) → 그대로
    out = ks.clamp_word_starts(words, "dummy.wav")
    assert out[0]["start"] == 0.5
    assert out[1]["start"] == 0.5
    assert out[2]["start"] == 0.4
    # 늦추는 폭은 0.9초로 제한 — 게이트 허용 오차(±1.0초) 안에 머문다
    y = np.zeros(sr * 2, dtype=np.float32)
    y[int(1.5 * sr):] = 0.3
    monkeypatch.setattr(ks, "_load_16k", lambda *a, **k: y)
    cap = ks.clamp_word_starts([{"word": "라", "start": 0.1, "end": 1.9}], "dummy.wav")
    assert cap[0]["start"] == 1.0
    # 15프레임(0.15초) 미만 잡음 블립이 침묵 카운터를 끊지 않는다 — 단어가 무음 위에 놓인 경우 끝+0.8초까지 탐색
    z = np.zeros(sr * 2, dtype=np.float32)
    z[:int(0.25 * sr)] = 0.3      # 앞 단어 꼬리
    z[int(1.25 * sr):int(1.35 * sr)] = 0.05   # 짧은 블립(0.1초)
    z[int(1.5 * sr):] = 0.3       # 진짜 말 시작 1.5초
    monkeypatch.setattr(ks, "_load_16k", lambda *a, **k: z)
    blip = ks.clamp_word_starts([{"word": "마", "start": 0.0, "end": 1.3}], "dummy.wav")
    assert blip[0]["start"] == 0.9   # onset 1.5 → cap 0.9


def test_cta_overlay_72px_y1360_default_4sec(tmp_path, monkeypatch):
    from PIL import Image
    seen = {}

    def fake_make_badge(text, kind, out, size=54):
        seen.update(text=text, kind=kind, size=size)
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGBA", (752, 117), (0, 0, 0, 0)).save(out)
        return out

    monkeypatch.setattr(fs, "make_badge", fake_make_badge)
    ov = fs.cta_overlay({"product_number": "12"}, 26.0, tmp_path)
    assert seen["size"] == fs.CTA_FONT_SIZE == 72 and seen["kind"] == "cta"
    assert seen["text"] == "프로필 → litt.ly [12번]"
    assert ov["y"] == 1360 and ov["end"] == 26.0 and abs(ov["start"] - 22.0) < 1e-6
    assert ov["x"] == (fs.W - 752) // 2
    ov3 = fs.cta_overlay({"product_number": "12", "cta_sec": 3.0}, 26.0, tmp_path)
    assert abs(ov3["start"] - 23.0) < 1e-6          # 주문서 값이 있으면 그 값을 우선
