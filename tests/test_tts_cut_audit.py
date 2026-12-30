"""작업 지시서 #110: 컷 단위 숫자·발음·타이밍 검사 + 최대 2회 부분 재합성. 네트워크·GPU 불필요(STT 주입)."""
import json
import sys
import wave
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ai_gateway import quality_gate as qg  # noqa: E402
from studio.pipeline import number_ko as nk  # noqa: E402

SCRIPT = "가습기 물통 닦기 답답했죠? 정가 36,900원이 지금 23,800원이에요. 설명란과 고정댓글에 있어요."
HEARD = ["가습기 물통 닦기 답답했죠?", "정가 36,900원이 지금 23,800원이에요.", "설명란과 고정댓글에 있어요."]
SPANS = [(0.0, 2.0), (2.4, 6.0), (6.4, 8.5)]


def words(lines=HEARD, spans=SPANS):
    out = []
    for line, (a, b) in zip(lines, spans):
        toks = line.split()
        step = (b - a) / max(1, len(toks))
        out += [{"word": t, "start": a + i * step, "end": a + (i + 1) * step} for i, t in enumerate(toks)]
    return out


def subs(lines=HEARD, spans=SPANS):
    return [{"text": t, "start": a, "end": b + 0.2} for t, (a, b) in zip(lines, spans)]


def audit(heard=HEARD, subtitles=None):
    return qg.audio_stt_audit("x", SCRIPT, lambda v: words(heard), subtitles=subtitles)


def kinds(r):
    return {(c["cut"], x["type"]) for c in r["error_cuts"] for x in c["reasons"]}


def test_normal_passes():
    r = audit(subtitles=subs())
    assert r["ok"] and r["error_cuts"] == [] and r["subtitles_checked"]


def test_korean_reading_in_stt_passes():
    heard = [HEARD[0], "정가 삼만 육천구백 원이 지금 이만 삼천팔백 원이에요.", HEARD[2]]
    assert audit(heard)["ok"]


@pytest.mark.parametrize("bad", ["정가 36,900원이 지금 음만삼천팔백원이에요.", "정가 36,900원이 지금이에요."])
def test_number_misread_or_missing(bad):
    r = audit([HEARD[0], bad, HEARD[2]], subs())
    assert not r["ok"] and (2, "number_misread") in kinds(r)
    c = r["error_cuts"][0]
    assert c["start"] == 2.4 and "23,800원" in c["script"] and c["stt"] == bad
    assert "23800" in c["reasons"][0]["numbers"]


def test_one_wrong_number_blocks_even_if_rate_is_low():
    script = " ".join(f"{n}원입니다." for n in range(100, 1100, 100))
    r = qg.audio_stt_audit("x", script, lambda v: script.replace("500원", "505원"))
    assert r["number_miss_rate"] <= qg.NUM_MISS_MAX and not r["ok"]
    assert [c["cut"] for c in r["error_cuts"]] == [5]


def test_currency_unit_misread():
    r = qg.audio_stt_audit("x", "원가는 4,850유로입니다.", lambda v: "원가는 4,850달러입니다.")
    assert not r["ok"] and (1, "unit_misread") in kinds(r)


def test_mangled_syllables():
    r = audit([HEARD[0], HEARD[1], "설명란과 우중때크리 있어요."])
    assert not r["ok"] and (3, "mispronounced") in kinds(r)
    assert any(w["expected"] == "고정댓글에" for c in r["error_cuts"] for x in c["reasons"] for w in x.get("words", []))


def test_subtitle_number_differs_from_script():
    lines = [HEARD[0], "정가 36,900원이 지금 28,300원이에요.", HEARD[2]]
    r = audit(subtitles=subs(lines))
    assert kinds(r) == {(2, "number_subtitle")}
    assert qg.plan_fixes(SCRIPT, r, 1) == []


def test_subtitle_timing_off():
    late = [(0.0, 2.0), (2.4, 3.0), (6.4, 8.5)]
    r = audit(subtitles=subs(spans=late))
    assert kinds(r) == {(2, "timing")}


def test_leading_breath_is_not_voice_start():
    w = words()
    first = next(i for i, x in enumerate(w) if x["word"] == "설명란과")
    w.insert(first, {"word": "하,", "start": 5.0, "end": 5.3})
    assert qg.audio_stt_audit("x", SCRIPT, lambda v: w, subtitles=subs())["ok"]


def test_srt_roundtrip(tmp_path):
    p = tmp_path / "v.srt"
    p.write_text("1\n00:00:02,400 --> 00:00:06,200\n정가 36,900원이\n지금\n", encoding="utf-8")
    assert qg.parse_srt(p) == [{"start": 2.4, "end": 6.2, "text": "정가 36,900원이 지금"}]
    assert qg.find_srt(tmp_path / "v_final.mp4") == p


def test_pronunciation_dict(monkeypatch, tmp_path):
    p = tmp_path / "d.json"
    p.write_text(json.dumps({"replace": {"SNE": "에스엔이"}}), encoding="utf-8")
    monkeypatch.setattr(nk, "PRON_PATH", p)
    assert nk.apply_pronunciation("SNE 리서치") == "에스엔이 리서치"
    assert qg.audio_stt_audit("x", "SNE 리서치 자료입니다.", lambda v: "SNE 리서치 자료입니다.")["ok"]


def test_spell_numbers():
    assert nk.spell_numbers("4.5배, 336만 원, 1개") == "사 점 오 배, 삼백삼십육 만 원, 1개"


def gate(monkeypatch, tmp_path, heard_by_round):
    monkeypatch.setattr(qg, "frame_audit", lambda *a, **k: {"ok": True, "problems": []})
    # run_upload_gate 에 나중에 붙은 검사(오디오 결함·떨림·음성)는 실제 mp4 를 연다 — 이 테스트의 대상이 아니므로 막는다
    monkeypatch.setattr(qg, "audio_defect_gate", lambda *a, **k: {"ok": True})
    monkeypatch.setattr("ai_gateway.jitter_check.check_jitter", lambda *a, **k: ([], {}))
    monkeypatch.setattr("ai_gateway.voice_guard.voice_gate", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(qg, "CANDIDATES_PATH", tmp_path / "cand.json")
    calls = []
    g = qg.run_upload_gate(tmp_path / "v.mp4", SCRIPT, lambda t, f: calls.append(f),
                           lambda v: words(heard_by_round[min(len(calls), len(heard_by_round) - 1)]),
                           out_dir=tmp_path)
    return g, calls


BAD = [HEARD[0], "정가 36,900원이 지금 음만삼천팔백원이에요.", HEARD[2]]


def test_gate_fixes_only_bad_cut_then_passes(monkeypatch, tmp_path):
    g, calls = gate(monkeypatch, tmp_path, [BAD, BAD, HEARD])
    assert g["ok"] and len(calls) == 2 and all([f["index"] for f in c] == [1] for c in calls)
    assert "삼천 팔백 원" in calls[0][0]["tts"]
    assert not (tmp_path / "v_error_cuts.json").exists()
    assert json.loads((tmp_path / "cand.json").read_text(encoding="utf-8"))


def test_gate_stops_after_two_retries(monkeypatch, tmp_path):
    g, calls = gate(monkeypatch, tmp_path, [BAD])
    assert g["status"] == "qc_failed" and len(calls) == 2
    d = json.loads((tmp_path / "v_error_cuts.json").read_text(encoding="utf-8"))
    assert d["retries"] == 2 and [c["cut"] for c in d["error_cuts"]] == [2]


def test_splice_replaces_only_one_sentence(monkeypatch, tmp_path):
    from studio.pipeline import focus_short as fs
    import shutil
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg 없음")

    def write(p, value, sec, rate=24000):
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(value.to_bytes(2, "little") * int(rate * sec))

    raw = tmp_path / "voice_raw.wav"
    write(raw, 100, 3.0)
    monkeypatch.setattr(fs, "_speak_order", lambda t, out, o: (write(out, 900, 0.5), {"ok": True})[1])
    w = [{"start": 0.0, "end": 0.9}, {"start": 1.1, "end": 1.9}, {"start": 2.1, "end": 3.0}]
    assert fs.splice_sentences(raw, "하나. 둘. 셋.", [{"index": 1, "tts": "두울."}], {}, tmp_path, words=w)
    with wave.open(str(raw)) as r:
        data = r.readframes(r.getnframes())
        assert r.getnframes() == int(24000 * (1.0 + 0.5 + 0.24 + 1.0))
    assert data[:2] == data[-2:] == (100).to_bytes(2, "little")
    assert not fs.splice_sentences(raw, "하나. 둘.", [{"index": 5, "tts": "x"}], {}, tmp_path, words=w)
