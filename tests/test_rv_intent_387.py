"""rv_sian_html (#387) 컷별 연출 의도 계약 테스트. 실제 Ollama·cv2 호출 없음(stub)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import rv_sian_html as rv  # noqa: E402

M = {
    "source": {"source": "https://youtube.com/shorts/TEST0001", "id": "TEST0001",
               "title": "테스트 쇼츠", "channel": "테스트 채널", "view_count": 1234, "like_count": 7},
    "format": {"width": 1080, "height": 1920, "fps": 30.0, "duration": 12.0, "vcodec": "av1"},
    "shots": {"count": 3, "cuts": 2, "cuts_per_min": 10.0, "mean": 4.0, "median": 4.0,
              "p10": 1.0, "p90": 6.0, "min": 2.0, "max": 6.0, "over_4s_pct": 33.3,
              "first_cut_at": 6.0, "cuts_in_first_5s": 0},
    "shot_list": [
        {"n": 1, "start": 0.0, "end": 6.0, "dur": 6.0, "cut_in": "start", "camera": "locked",
         "face_pct": 12, "ground": "#101010", "text": ["text"]},
        {"n": 2, "start": 6.0, "end": 8.0, "dur": 2.0, "cut_in": "new", "camera": "locked",
         "face_pct": 0, "ground": "#FEFEFE", "text": ["caption"]},
        {"n": 3, "start": 8.0, "end": 12.0, "dur": 4.0, "cut_in": "new", "camera": "snap zoom",
         "face_pct": 90, "ground": "#000000", "text": []},
    ],
    "text_events": [
        {"start": 0.5, "end": 2.0, "text": "현관문 가림막 3만원", "caption": True, "kind": "caption"},
        {"start": 2.0, "end": 3.0, "text": "OE|三", "caption": False, "kind": "text"},           # 한자 오인식
        {"start": 2.0, "end": 3.0, "text": "support@example.com", "caption": False, "kind": "text"},
        {"start": 6.0, "end": 7.0, "text": "너무 작음", "caption": False, "kind": "text"},
    ],
    "sfx": {"count": 2, "per_min": 10.0, "events": [
        {"t": 0.5, "kind": "hit/pop"}, {"t": 6.1, "kind": "click/tick"}]},
    "listen": {"music": {"present_pct": 80.0, "genres": [{"label": "Pop music", "score": 0.4}]},
               "sfx": [{"t": 0.5, "measured_kind": "hit/pop", "call": "a punch impact", "sure": True,
                        "clap": [{"label": "a punch impact", "p": 0.9}]},
                       {"t": 6.1, "measured_kind": "click/tick", "call": "part of the music", "sure": True,
                        "clap": [{"label": "a bass note", "p": 0.5}]}]},
    "text": {"frames_with_text_pct": 50.0, "events": 4, "kinds": {"text": 3, "caption": 1},
             "captions": {"count": 1, "per_min": 5.0, "on_screen_pct": 10.0, "words_per_caption_median": 3.0,
                          "words_per_caption_max": 3, "hold_median_s": 1.5, "y_centre_pct": 44.0,
                          "text_height_pct_of_frame": 3.0, "letter_height_px_at_1080w": 32,
                          "colours": [{"hex": "#FFFFFF", "share": 1.0}]}},
    "colour": {"palette": [{"hex": "#FFFFFF", "share": 0.5, "role": "neutral"},
                           {"hex": "#000000", "share": 0.5, "role": "neutral"}],
               "luma_mean": 0.5, "saturation": 0.4, "warmth": 0.1, "dark_frames_pct": 50.0},
    "faces": {"on_screen_pct": 30.0},
    "camera": {"time_share_pct": {"locked": 80.0, "snap zoom": 20.0}},
    "loudness": {"lufs": -14.0, "lra": 2.0, "true_peak": -1.0},
    "audio": {"tempo": {"bpm": 120.0, "confidence": 0.5, "cuts_on_beat_pct": 50.0},
              "bed": {"coverage_pct": 70.0, "verdict": "music bed"}},
    "errors": ["many frames repeat the one before"],
}

def _wd(tmp_path, transcript="[0:00.4] 현관문 가림막 후기\n[0:07.0] 두번째 컷 대사"):
    wd = tmp_path / "rv_TEST0001"; wd.mkdir()
    (wd / "measures.json").write_text(json.dumps(M, ensure_ascii=False), encoding="utf-8")
    (wd / "transcript.txt").write_text(transcript, encoding="utf-8")
    return wd

KO = "문 앞에서 먼저 확인하려는 심리를 자극한다."
NOFRAME = lambda *a, **k: None


def test_clean_intent_strips_prefix_and_quotes():
    assert rv.clean_intent('연출 의도: "문 앞에서 먼저 확인하려는 심리를 자극한다."') == KO
    assert rv.clean_intent("1. 시청자 불안을 먼저 건드린다.") == "시청자 불안을 먼저 건드린다."
    assert rv.clean_intent("  두 줄\n짜리   문장 ") == "두 줄 짜리 문장"


def test_clean_intent_rejects_non_korean():
    assert rv.clean_intent("The camera pushes in to reveal the door.") == ""
    assert rv.clean_intent("") == "" and rv.clean_intent(None) == ""


def test_clean_intent_truncates():
    s = rv.clean_intent("가" * 200)
    assert len(s) == rv.INTENT_MAX_CHARS and s.endswith("…")


def test_intent_payload_think_off():
    p = rv.intent_payload("qwen3-vl:8b", "프롬프트", "QUJD")
    assert p["model"] == "qwen3-vl:8b" and p["stream"] is False and p["think"] is False
    assert p["keep_alive"] == "10m"
    assert 256 <= p["options"]["num_predict"] <= 400
    assert p["options"]["num_ctx"] >= 4096
    assert p["messages"][0]["images"] == ["QUJD"]
    assert rv.intent_payload("m", "p", "QUJD", num_predict=400)["options"]["num_predict"] == 400
    assert rv.intent_payload("m", "p", None)["messages"][0].get("images", []) == []


def test_build_intent_prompt_parts(tmp_path):
    wd = _wd(tmp_path); segs = rv.parse_transcript(wd / "transcript.txt"); shots = rv.shots_of(M)
    sp = rv.shot_speech_list(segs, shots)
    p0 = rv.build_intent_prompt(rv.intent_context(M, shots, segs, 0, sp))
    assert "현관문 가림막 후기" in p0 and "#1" in p0 and "효과음" in p0 and "1~2문장" in p0 and "첫 컷" in p0
    assert "영상 전체 대사 흐름" in p0
    p1 = rv.build_intent_prompt(rv.intent_context(M, shots, segs, 1, sp))
    assert "앞 컷" in p1 and "다음 컷" in p1 and "현관문 가림막 후기" in p1


def test_parse_intent_response():
    assert rv.parse_intent_response({"message": {"content": " 좋다 ", "thinking": "x"}}) == ("좋다", "")
    assert rv.parse_intent_response({"message": {"content": "", "thinking": "음…"}}) == ("", "think_only")
    assert rv.parse_intent_response({"message": {}}) == ("", "empty_content")
    assert rv.parse_intent_response({}) == ("", "empty_content")


def test_cache_key_stable():
    sh = {"n": 1, "start": 0.0, "end": 6.0}
    a = rv.cache_key("TEST0001", sh, "대사 하나")
    assert a == rv.cache_key("TEST0001", sh, "대사 하나") and len(a) == 16
    assert a != rv.cache_key("TEST0001", sh, "다른 대사")


def test_load_intents_missing_and_broken(tmp_path):
    assert rv.load_intents(tmp_path / "none.json") == {}
    bad = tmp_path / "bad.json"; bad.write_text("{not json", encoding="utf-8")
    assert rv.load_intents(bad) == {}


def test_intent_context_fields(tmp_path):
    wd = _wd(tmp_path); segs = rv.parse_transcript(wd / "transcript.txt"); shots = rv.shots_of(M)
    sp = rv.shot_speech_list(segs, shots)
    c = rv.intent_context(M, shots, segs, 0, sp)
    assert c["n"] == 1 and c["dur"] == 6.0 and c["total"] == 3 and c["prev"] is None
    assert c["next"]["n"] == 2 and c["speech"] == "현관문 가림막 후기"
    assert any("hit/pop" in s for s in c["sfx"])
    c2 = rv.intent_context(M, shots, segs, 2, sp)
    assert c2["speech"] == "" and "두번째 컷 대사" in c2["overlap"] and c2["next"] is None
    p2 = rv.build_intent_prompt(c2)
    assert "두번째 컷 대사" in p2 and "마지막 컷" in p2


def test_analyze_fills_and_caches(tmp_path):
    wd = _wd(tmp_path); calls = []
    def chat(host, payload, timeout=0):
        calls.append(payload); return {"message": {"content": KO}}
    d = rv.analyze_intents(M, wd, chat_fn=chat, frame_fn=lambda *a, **k: "AAA")
    assert d["meta"]["shots"] == 3 and d["meta"]["filled"] == 3 and d["meta"]["asked"] == 3
    assert len(calls) == 3 and calls[0]["think"] is False and calls[0]["messages"][0]["images"] == ["AAA"]
    assert (wd / "intent_analysis.json").is_file()
    d2 = rv.analyze_intents(M, wd, chat_fn=chat, frame_fn=lambda *a, **k: "AAA")
    assert d2["meta"]["asked"] == 0 and d2["meta"]["cached"] == 3 and len(calls) == 3


def test_analyze_stops_when_ollama_down(tmp_path):
    wd = _wd(tmp_path)
    def chat(host, payload, timeout=0): raise RuntimeError("unreachable: [Errno 111] Connection refused")
    d = rv.analyze_intents(M, wd, chat_fn=chat, frame_fn=NOFRAME)
    assert d["host_state"] == "unreachable" and d["meta"]["asked"] == 1
    assert d["meta"]["filled"] == 0 and d["meta"]["failed"] == 3
    assert all(not s["ok"] for s in d["shots"].values())


def test_analyze_retries_once_with_longer_budget(tmp_path):
    wd = _wd(tmp_path); calls = []
    def chat(host, payload, timeout=0):
        calls.append(payload); return {"message": {"content": "", "thinking": "음…"}}
    d = rv.analyze_intents(M, wd, chat_fn=chat, frame_fn=NOFRAME, limit=1)
    assert len(calls) == 3 and calls[1]["options"]["num_predict"] == 700 and calls[1]["think"] is False
    assert d["shots"]["1"]["ok"] is False and d["shots"]["1"]["error"] == "think_only"


def test_analyze_force_reruns(tmp_path):
    wd = _wd(tmp_path); n = []
    def chat(host, payload, timeout=0):
        n.append(1); return {"message": {"content": KO}}
    rv.analyze_intents(M, wd, chat_fn=chat, frame_fn=NOFRAME, limit=1)
    rv.analyze_intents(M, wd, chat_fn=chat, frame_fn=NOFRAME, limit=1, force=True)
    assert len(n) == 2


def test_html_renders_intent(tmp_path):
    wd = _wd(tmp_path)
    doc = rv.build_html(M, wd, intents={"shots": {"1": {"intent": KO}}})
    assert "연출 의도" in doc and KO in doc and doc.count('class="intent"') == 1
    assert doc.count('class="card"') == 3


def test_html_without_intent_has_none(tmp_path):
    wd = _wd(tmp_path)
    doc = rv.build_html(M, wd)
    assert 'class="intent"' not in doc and "http://" not in doc.replace("https://youtube.com/shorts/TEST0001", "")


def test_html_auto_loads_intent_file(tmp_path):
    wd = _wd(tmp_path)
    (wd / "intent_analysis.json").write_text(json.dumps(
        {"schema": "rv_intent_v1", "shots": {"1": {"intent": KO}, "2": {"intent": "다른 의도 한 줄"}}},
        ensure_ascii=False), encoding="utf-8")
    doc = rv.build_html(M, wd)
    assert doc.count('class="intent"') == 2 and KO in doc and "다른 의도 한 줄" in doc


def test_main_intent_flag_and_offline_analyze(tmp_path, monkeypatch):
    wd = _wd(tmp_path); out = tmp_path / "s.html"
    ip = tmp_path / "i.json"
    ip.write_text(json.dumps({"shots": {"1": {"intent": KO}}}, ensure_ascii=False), encoding="utf-8")
    assert rv.main(["--workdir", str(wd), "--out", str(out), "--intent", str(ip)]) == 0
    assert KO in out.read_text(encoding="utf-8")
    def boom(*a, **k): raise RuntimeError("unreachable: x")
    monkeypatch.setattr(rv, "ollama_chat", boom)
    out2 = tmp_path / "s2.html"
    assert rv.main(["--workdir", str(wd), "--out", str(out2), "--analyze-intent"]) == 0
    doc = json.loads((wd / "intent_analysis.json").read_text(encoding="utf-8"))
    assert doc["meta"]["filled"] == 0 and out2.is_file()


def test_main_no_intent_flag(tmp_path):
    wd = _wd(tmp_path); out = tmp_path / "s.html"
    (wd / "intent_analysis.json").write_text(json.dumps({"shots": {"1": {"intent": KO}}}, ensure_ascii=False), encoding="utf-8")
    assert rv.main(["--workdir", str(wd), "--out", str(out), "--no-intent"]) == 0
    assert 'class="intent"' not in out.read_text(encoding="utf-8")


def test_speech_not_duplicated_with_intent(tmp_path):
    wd = _wd(tmp_path, transcript="[0:00.4] 긴 문장 하나가 다음 컷까지 이어진다\n[0:07.0] 두번째 컷 대사")
    doc = rv.build_html(M, wd)
    assert doc.count("긴 문장 하나가 다음 컷까지 이어진다") == 1
    segs = rv.parse_transcript(wd / "transcript.txt")
    sp = rv.shot_speech_list(segs, rv.shots_of(M))
    assert sp[0] == "긴 문장 하나가 다음 컷까지 이어진다" and sp[1] == "두번째 컷 대사"


# ---------------------------------------------------------------- #387b 재시도 사다리
GOOD = "구멍을 들여다보는 불편함을 보여 줘 기존 제품의 한계를 드러낸다"


def _resp(content="", thinking=""):
    return {"message": {"content": content, "thinking": thinking}}


def test_ask_ladder_uses_longer_budget_then_no_think():
    calls = []
    seq = [_resp(thinking="생각 중"), _resp(thinking="생각 중"), _resp(GOOD)]

    def chat(host, payload):
        calls.append(payload)
        return seq[len(calls) - 1]

    r = rv._ask_one("질문", None, "m", "h", chat)
    assert calls[0]["options"]["num_predict"] == 480
    assert calls[0]["messages"][0]["content"].startswith("/no_think")
    assert calls[1]["options"]["num_predict"] == 700
    assert calls[1]["messages"][0]["content"].startswith("/no_think")
    assert calls[2]["options"]["num_predict"] == rv.INTENT_RETRY_PREDICT
    assert not calls[2]["messages"][0]["content"].startswith("/no_think")
    assert r["intent"] == GOOD and r["source"] == "content" and r["attempts"] == 3 and r["ok"] is True


def test_looks_complete_and_trim():
    assert rv.looks_complete("이 화면은 제품을 보여줍니다.")
    assert rv.looks_complete("구매를 이끕니다")
    assert not rv.looks_complete("이 화면은 제품을 보여주며, 새로운")
    assert rv.trim_to_last_sentence("이 화면은 A를 보여줍니다. 그리고 B") == "이 화면은 A를 보여줍니다."
    assert rv.trim_to_last_sentence("짧은") == ""


def test_ask_starts_with_no_think_and_480():
    calls = []

    def chat(host, payload):
        calls.append(payload)
        return _resp(GOOD)

    r = rv._ask_one("질문", None, "m", "h", chat)
    assert calls[0]["messages"][0]["content"].startswith("/no_think")
    assert calls[0]["options"]["num_predict"] == rv.INTENT_NO_THINK_PREDICT == 480
    assert r["attempts"] == 1 and r["trimmed"] is False


def test_ask_second_step_uses_700():
    calls = []
    seq = [_resp(""), _resp(GOOD)]

    def chat(host, payload):
        calls.append(payload)
        return seq[len(calls) - 1]

    r = rv._ask_one("질문", None, "m", "h", chat)
    assert calls[1]["options"]["num_predict"] == rv.INTENT_NO_THINK_LONG_PREDICT == 700
    assert calls[1]["messages"][0]["content"].startswith("/no_think")
    assert r["attempts"] == 2 and r["ok"] is True


def test_ask_trims_tail_and_marks():
    def chat(host, payload):
        return _resp("이 화면은 A를 보여줍니다. 그리고 B")

    r = rv._ask_one("질문", None, "m", "h", chat)
    assert r["intent"] == "이 화면은 A를 보여줍니다." and r["trimmed"] is True and r["ok"] is True


def test_prompt_version_p3():
    assert rv.INTENT_PROMPT_VERSION == "p3"


def test_ask_last_resort_reads_thinking():
    think = "음 이건 생각입니다. 구멍을 들여다보는 불편함을 보여 주며 기존 제품의 한계를 드러냅니다. 정말 그렇습니다."

    def chat(host, payload):
        return _resp(thinking=think)

    r = rv._ask_one("질문", None, "m", "h", chat)
    assert r["ok"] is True and r["source"] == "thinking"
    assert "정말 그렇습니다" in r["intent"] and len(r["intent"]) >= rv.INTENT_MIN_CHARS


def test_ask_flags_too_short():
    def chat(host, payload):
        return _resp("이 화면")

    r = rv._ask_one("질문", None, "m", "h", chat)
    assert r["ok"] is False and r["error"] == "too_short" and r["intent"] == ""


def test_ask_think_only_error_when_nothing_usable():
    def chat(host, payload):
        return _resp(thinking="english only thinking without hangul")

    r = rv._ask_one("질문", None, "m", "h", chat)
    assert r["ok"] is False and r["error"] == "think_only"


def test_clean_intent_normalises_cta():
    assert rv.clean_intent("구매 유도(CAT)를 이끕니다") == "구매 유도(CTA)를 이끕니다"
    assert rv.clean_intent("CATALOG 를 보여 줍니다") == "CATALOG 를 보여 줍니다"


def test_prompt_version_is_p3():
    assert rv.INTENT_PROMPT_VERSION == "p3" and rv.INTENT_MIN_CHARS == 15
    assert rv.INTENT_RETRY_LONG_PREDICT == 600 and rv.INTENT_NO_THINK_PREFIX == "/no_think\n"


def test_thinking_fallback_skips_english_meta():
    think = 'The example says: "문 열기 전 확인 방법을 시각화해 불편함을 해결하는 실용성을 강조합니다." Let me check the length again.'

    def chat(host, payload):
        return _resp(thinking=think)

    r = rv._ask_one("질문", None, "m", "h", chat)
    assert r["ok"] is True and r["source"] == "thinking" and r["intent"].startswith("문 열기 전")
    assert "example" not in r["intent"]
