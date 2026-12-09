"""작업 지시서 #146 — Qwen3 강제정렬 매핑·검증·폴백 (GPU·모델·네트워크 없이)."""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from studio.core import paths
from studio.core import project as proj
from studio.pipeline import align, align_qwen as q


def units(*rows):
    return [{"w": w, "start": s, "end": e} for w, s, e in rows]


SAMPLE_TOKENS = ["오", "막은", "마감", "전에", "끝낼", "일", "세", "가지입니다."]
SAMPLE_UNITS = units(("오", 0.00, 0.21), ("막은", 0.21, 0.62), ("마감", 0.62, 1.05), ("전에", 1.05, 1.36),
                     ("끝낼", 1.36, 1.78), ("일", 1.78, 1.93), ("세", 1.93, 2.08), ("가지", 2.08, 2.32),
                     ("입니다", 2.32, 2.72))


def test_no_heavy_imports():
    tree = ast.parse(Path(q.__file__).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add((node.module or "").split(".")[0])
    assert not names & {"torch", "qwen_asr", "numpy", "whisper", "faster_whisper"}


def test_merge_split_token():
    spans, miss = q.merge_units(SAMPLE_TOKENS, SAMPLE_UNITS)
    assert miss == 0
    assert spans[-1] == (2.08, 2.72)
    assert spans[-2] == (1.93, 2.08)


def test_merge_one_to_one():
    us = units(*[(t.rstrip("."), i * 0.3, i * 0.3 + 0.25) for i, t in enumerate(SAMPLE_TOKENS)])
    spans, miss = q.merge_units(SAMPLE_TOKENS, us)
    assert miss == 0
    assert spans == [(round(u["start"], 3), round(u["end"], 3)) for u in us]


def test_merge_skips_up_to_two():
    tokens = ["하늘", "바다"]
    two = units(("하늘", 0.0, 0.3), ("잡음", 0.3, 0.4), ("소리", 0.4, 0.5), ("바다", 0.5, 0.9))
    spans, miss = q.merge_units(tokens, two)
    assert (spans[1], miss) == ((0.5, 0.9), 2)
    three = units(("하늘", 0.0, 0.3), ("잡음", 0.3, 0.4), ("소리", 0.4, 0.45), ("먼지", 0.45, 0.5), ("바다", 0.5, 0.9))
    spans, miss = q.merge_units(tokens, three)
    assert miss == 1 and spans[1] != (0.5, 0.9)


def test_short_chunk_is_extended():
    token_spans = [(0.0, 0.24), (1.0, 1.8)]
    assert q.spans_from_tokens([(0, 1), (1, 2)], token_spans, 0.0, 3.0)[0] == (0.0, 0.6)
    near = q.spans_from_tokens([(0, 1), (1, 2)], [(0.0, 0.24), (0.4, 1.8)], 0.0, 3.0)
    assert near[0] == (0.0, 0.35) and near[1][0] == 0.4


def test_spans_clamped_and_rounded():
    out = q.spans_from_tokens([(0, 1), (1, 2)], [(0.9, 1.51234), (2.0, 5.0)], 1.0, 3.0)
    assert out[0] == (1.0, 1.512)
    assert out[1] == (2.0, 3.0)


def test_map_chunk_tokens():
    text = "가습기 물통 닦기 답답했죠? 정가 36,900원이 지금 23,800원이에요."
    chunks = align.chunk_text(text)
    ranges = q.map_chunk_tokens(chunks, text)
    tokens = q.spoken_form(text).split()
    assert ranges[0][0] == 0 and ranges[-1][1] == len(tokens)
    assert all(a[1] == b[0] for a, b in zip(ranges, ranges[1:]))
    last = next(r for c, r in zip(chunks, ranges) if "23,800원이에요" in c)
    assert tokens[last[1] - 3:last[1]] == ["이만", "삼천팔백", "원이에요."]
    broken = list(chunks)
    broken[0] = broken[0].replace("가습기", "제습기")
    assert q.map_chunk_tokens(broken, text) is None


def test_spoken_form():
    s = q.spoken_form("정가 36,900원이 지금 23,800원이에요.")
    assert s == "정가 삼만 육천구백 원이 지금 이만 삼천팔백 원이에요."
    assert len(s.split()) == 8
    assert q.spoken_form("30보다") == "삼십보다"
    assert q.spoken_form("3.5리터") == "삼 점 오 리터"
    mixed = "물 3.5리터가 12% 싸진 23,800원, 30보다 2 개 더 3000 원"
    assert q.spoken_form(mixed).split() == [t for w in mixed.split() for t in q.spoken_form(w).split()]


def test_validate():
    ok = {"id": "n01", "wav_sec": 2.81, "tokens": 8, "token_miss": 0, "units": SAMPLE_UNITS}
    assert q.validate([ok]) == []
    assert "끝이 늦음" in q.validate([dict(ok, wav_sec=3.5)])[0]
    back = units(("가", 0.0, 0.5), ("나", 1.5, 1.8), ("다", 1.0, 2.7))
    assert "거꾸로" in q.validate([dict(ok, units=back)])[0]
    assert any("너무 김" in m for m in q.validate([dict(ok, wav_sec=241.0)]))
    assert "불일치" in q.validate([dict(ok, token_miss=2)])[0]


def test_available(tmp_path, monkeypatch):
    monkeypatch.delenv("QWEN_ALIGN_PYTHON", raising=False)
    ok, why = q.available(tmp_path)
    assert not ok and why == ".venv-align 없음"
    for rel in (".venv-align/Scripts/python.exe", ".venv-align/bin/python", "tools/qwen_align_batch.py"):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("", encoding="utf-8")
    assert q.available(tmp_path) == (True, "")


@pytest.fixture
def kit(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "ROOT", tmp_path)
    monkeypatch.setattr(align, "ROOT", tmp_path)
    monkeypatch.delenv("SHORTS_ALIGNER", raising=False)
    kp = paths.KitPaths("t146")
    kp.kit_dir.mkdir(parents=True, exist_ok=True)
    kp.tts.mkdir(parents=True, exist_ok=True)
    kp.out.mkdir(parents=True, exist_ok=True)
    kp.narration_wav.write_bytes(b"x")
    kp.narration_scene_wav("n01").write_bytes(b"x")
    project = {"meta": {"width": 1080, "duration": 3.0},
               "subtitle_styles": {"shorts": {"max_chars_per_line": 10, "max_lines": 2}},
               "narration": [{"id": "n01", "scene_id": "s01", "start": 0.0, "duration": 3.0,
                              "audio": "assets/t146/tts/n01.wav", "text": "오 막은 마감 전에 끝낼 일 세 가지입니다."}],
               "subtitles": []}
    kp.project.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
    return kp


def fake_whisper(*a, **k):
    """대본(오 막은 마감 …)과 맞는 받아쓰기 — 대본 일치 게이트(#148)가 이 결과로 판정한다."""
    ws = [("오", 0.1, 0.4), ("막은", 0.5, 0.8), ("마감", 0.9, 1.2), ("전에", 1.3, 1.5), ("끝낼", 1.6, 1.8),
          ("일", 1.9, 2.0), ("세", 2.1, 2.2), ("가지입니다", 2.3, 2.7)]
    return ws, "cuda/fake/large-v3"


def test_run_falls_back_to_whisper(kit, monkeypatch):
    monkeypatch.setattr(q, "available", lambda root=None: (False, ".venv-align 없음"))
    monkeypatch.setattr(align, "transcribe", fake_whisper)
    r = align.run("t146", report=True, log=lambda *_: None)
    assert r["engine"] == "cuda/fake/large-v3" and not r["fallback"]
    assert "qwen: 건너뜀 — .venv-align 없음" in kit.align_report.read_text(encoding="utf-8")


def test_run_uses_qwen_and_keeps_schema_valid(kit, monkeypatch):
    monkeypatch.setattr(q, "available", lambda root=None: (True, ""))
    monkeypatch.setattr(q, "run", lambda root, items, **k: {
        "ok": True, "errors": [], "items": [{"id": "n01", "wav_sec": 2.81, "units": SAMPLE_UNITS}]})
    monkeypatch.setattr(align, "transcribe", fake_whisper)      # 게이트가 1회 부른다(대본과 맞는 단어)
    r = align.run("t146", report=True, log=lambda *_: None)
    assert r["engine"] == "qwen-align/Qwen3-ForcedAligner-0.6B"
    subs = proj.load("t146")["subtitles"]
    schema = json.loads(proj.SCHEMA_PATH.read_text(encoding="utf-8"))
    allowed = schema["properties"]["subtitles"]["items"]["properties"]["timing_source"]["enum"]
    assert subs and all(s["timing_source"] in allowed for s in subs)
    assert subs[-1]["end"] == 2.72
    assert "검증 통과" in kit.align_report.read_text(encoding="utf-8")


def test_run_rejected_scene_falls_back(kit, monkeypatch):
    monkeypatch.setattr(q, "available", lambda root=None: (True, ""))
    calls = []

    def bad_run(root, items, **k):
        calls.append(items)
        return {"ok": True, "errors": [], "items": [{"id": "n01", "wav_sec": 9.0, "units": SAMPLE_UNITS}]}

    monkeypatch.setattr(q, "run", bad_run)
    monkeypatch.setattr(align, "transcribe", fake_whisper)
    r = align.run("t146", report=True, log=lambda *_: None)
    assert len(calls) == 3 and r["engine"] == "cuda/fake/large-v3"
    assert "끝이 늦음" in kit.align_report.read_text(encoding="utf-8")


# ---------------------------------------------------------------- #147
import math
import struct
import wave


def write_wav(path, parts, rate=48000, ch=2):
    """parts: [(초, 진폭)] — 진폭 0 이면 무음, 아니면 440Hz 사인."""
    frames = bytearray()
    for sec, amp in parts:
        for i in range(int(rate * sec)):
            v = int(amp * math.sin(2 * math.pi * 440 * i / rate)) if amp else 0
            frames += struct.pack("<h", v) * ch
    with wave.open(str(path), "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


def test_speech_window_trims_silence(tmp_path):
    f = tmp_path / "a.wav"
    write_wav(f, [(0.30, 0), (1.00, 12000), (0.50, 0)])
    ss, se, sec = q.speech_window(f)
    assert abs(ss - 0.30) <= 0.05 and abs(se - 1.30) <= 0.05 and abs(sec - 1.80) <= 0.02


def test_speech_window_silent_or_broken(tmp_path):
    f = tmp_path / "s.wav"
    write_wav(f, [(1.0, 0)])
    ss, se, sec = q.speech_window(f)
    assert ss == 0.0 and se == sec and abs(sec - 1.0) <= 0.02
    assert q.speech_window(tmp_path / "없음.wav")[0] == 0.0


N01 = units(("먹다", 0.0, 0.3), ("남은", 0.3, 0.6), ("과자", 0.6, 0.85), ("봉지", 0.85, 1.08))


def test_validate_uses_speech_window():
    ok = {"id": "n01", "wav_sec": 1.46, "tokens": 4, "token_miss": 0, "units": N01}
    assert "끝이 늦음" in q.validate([ok])[0]                      # speech 없이는 0.85×1.46=1.241 에 걸림
    assert q.validate([dict(ok, speech_start=0.0, speech_end=1.10)]) == []
    short = units(("먹다", 0.0, 0.2), ("남은", 0.2, 0.4), ("과자", 0.4, 0.5), ("봉지", 0.5, 0.60))
    assert "끝이 늦음" in q.validate([dict(ok, units=short, speech_start=0.0, speech_end=1.10)])[0]
    far = units(("먹다", 0.0, 0.5), ("남은", 0.5, 1.0), ("과자", 1.0, 1.6), ("봉지", 1.6, 2.4))
    assert "음성 밖" in q.validate([dict(ok, units=far, speech_start=0.0, speech_end=1.10)])[0]


def test_validate_start_relative_to_speech():
    late = units(("이", 2.16, 2.32), ("미니", 2.32, 2.6), ("실링기는", 2.6, 3.4))
    it = {"id": "n03", "wav_sec": 3.55, "tokens": 3, "token_miss": 0, "units": late, "speech_start": 0.01, "speech_end": 3.46}
    assert "시작이 늦음" in q.validate([it])[0]
    early = units(("이", 0.05, 0.3), ("미니", 0.3, 1.6), ("실링기는", 1.6, 3.4))
    assert q.validate([dict(it, units=early)]) == []


def test_validate_clustered():
    cl = units(("가", 0.0, 1.0), ("나", 1.0, 1.0), ("다", 1.0, 1.0), ("라", 1.0, 1.0))
    it = {"id": "n05", "wav_sec": 1.0, "tokens": 4, "token_miss": 0, "units": cl}
    assert "시각 뭉침" in "".join(q.validate([it]))


def test_run_marks_timing_source_qwen(kit, monkeypatch):
    monkeypatch.setattr(q, "available", lambda root=None: (True, ""))
    monkeypatch.setattr(q, "run", lambda root, items, **k: {
        "ok": True, "errors": [], "items": [{"id": "n01", "wav_sec": 2.81, "units": SAMPLE_UNITS}]})
    monkeypatch.setattr(align, "transcribe", fake_whisper)      # 게이트가 1회 부른다(대본과 맞는 단어)
    align.run("t146", report=True, log=lambda *_: None)
    p = proj.load("t146")
    assert p["subtitles"] and all(s["timing_source"] == "qwen" for s in p["subtitles"])
    assert not [e for e in proj.validate(p)[0] if "timing_source" in e or "subtitles" in e]
    rep = kit.align_report.read_text(encoding="utf-8")
    assert "schema 허용값에" not in rep and "== 음성 구간 ==" in rep


def _ladder_run(kit, monkeypatch, fix_units):
    """단계 0 은 어긋난 units, 이후 단계(V1)는 fix_units 를 돌려주는 가짜 정렬기."""
    monkeypatch.setattr(q, "available", lambda root=None: (True, ""))
    bad = units(("오", 5.0, 5.2), ("막은", 5.2, 5.5), ("마감", 5.5, 5.9), ("가지입니다", 5.9, 6.0))
    calls = []

    def fake(root, items, **k):
        calls.append([i["text"] for i in items])
        return {"ok": True, "errors": [], "items": [{"id": "n01", "wav_sec": 2.81,
                                                      "units": bad if len(calls) == 1 else fix_units}]}

    monkeypatch.setattr(q, "run", fake)
    monkeypatch.setattr(align, "transcribe", fake_whisper)
    return calls


def test_ladder_adopts_v1(kit, monkeypatch):
    # 음성 창: 0.00~2.74 (진짜 wav 로)
    write_wav(kit.narration_scene_wav("n01"), [(2.74, 12000), (0.07, 0)])
    calls = _ladder_run(kit, monkeypatch, SAMPLE_UNITS)
    r = align.run("t146", report=True, log=lambda *_: None)
    assert r["engine"] == "qwen-align/Qwen3-ForcedAligner-0.6B" and len(calls) == 2
    assert "n01: V1" in kit.align_report.read_text(encoding="utf-8")
    assert "." not in calls[1][0]                                    # 문장부호 제거형으로 재정렬


def test_ladder_rejects_anchor_miss(kit, monkeypatch):
    write_wav(kit.narration_scene_wav("n01"), [(0.50, 0), (2.30, 12000), (0.05, 0)])   # 음성 0.50~2.80
    calls = _ladder_run(kit, monkeypatch, SAMPLE_UNITS)                                # 첫 unit 0.00 < 0.50-… 이라도 시작은 통과, 끝 2.72 는 통과
    # SAMPLE_UNITS 의 첫 unit(0.00)은 음성 시작(0.50)보다 이르므로 앵커(≤0.65) 통과 → 채택
    align.run("t146", report=True, log=lambda *_: None)
    assert len(calls) == 2
    # 끝이 음성 끝(2.80)-0.15 보다 이른 결과는 채택하지 않고 다음 단계·폴백으로 간다
    calls2 = _ladder_run(kit, monkeypatch, units(*[(w, a, b) for w, a, b in [
        ("오", 0.5, 0.7), ("막은", 0.7, 1.1), ("마감", 1.1, 1.5), ("전에", 1.5, 1.8), ("끝낼", 1.8, 2.0),
        ("일", 2.0, 2.1), ("세", 2.1, 2.2), ("가지입니다", 2.2, 2.55)]]))
    r = align.run("t146", report=True, log=lambda *_: None)
    assert len(calls2) == 3 and r["engine"] == "cuda/fake/large-v3"


# ===================================================================== #148 대본 일치 게이트
BAG_N01 = "먹다 남은 과자봉지,"


def test_overlap_basic():
    assert q.overlap("아직도 집게 찾으세요?", ["아직도", "집게", "찾으세요"]) == 1.0
    assert q.overlap("아직도 집게 찾으세요?", []) == 0.0
    assert q.overlap(BAG_N01, ["밝고", "친절하게"]) == 0.0           # 147: 지시문을 읽은 n01


def test_overlap_ignores_numbers_and_latin():
    assert q.overlap("36,900원", ["삼만", "육천구백", "원"]) is None          # 비교 토큰이 없으면 검사 제외
    assert q.overlap("3초 만에", ["세초만에"]) == 1.0                          # "3초" 는 비교하지 않는다
    assert q.overlap("C타입 충전이라", ["씨", "타입", "충전이라"]) == 1.0
    assert q.cmp_tokens("C타입 3초 만에 KODEX 좋아요") == ["만에", "좋아요"]


def test_shift_hint_points_to_neighbour():
    scenes = [("n02", "아직도 집게 찾으세요", 0.0, 2.0), ("n03", "이 미니 실링기는 쓱 밀기만", 2.0, 3.5)]
    heard = [("아직도", 2.0, 2.3), ("집게", 2.4, 2.7), ("찾으세요", 2.8, 3.3), ("하나", 3.4, 3.6)]
    sid, ratio = q.shift_hint(heard, (1.95, 5.65), scenes)
    assert sid == "n02" and ratio == 1.0
    assert q.shift_hint(heard, (1.95, 5.65), scenes, own_id="n02")[0] is None      # 자기 씬이면 힌트 없음


def make_kit(tmp_path, monkeypatch, texts):
    monkeypatch.setattr(paths, "ROOT", tmp_path)
    monkeypatch.setattr(align, "ROOT", tmp_path)
    monkeypatch.delenv("SHORTS_ALIGNER", raising=False)
    monkeypatch.delenv("SHORTS_TTS_GUARD", raising=False)
    kp = paths.KitPaths("t148")
    for d in (kp.kit_dir, kp.tts, kp.out):
        d.mkdir(parents=True, exist_ok=True)
    kp.narration_wav.write_bytes(b"x")
    nar = []
    for i, t in enumerate(texts):
        nid = f"n{i + 1:02d}"
        kp.narration_scene_wav(nid).write_bytes(b"x")
        nar.append({"id": nid, "scene_id": f"s{i + 1:02d}", "start": 3.0 * i, "duration": 3.0,
                    "audio": f"assets/t148/tts/{nid}.wav", "text": t})
    project = {"meta": {"width": 1080, "duration": 3.0 * len(texts)},
               "subtitle_styles": {"shorts": {"max_chars_per_line": 10, "max_lines": 2}},
               "narration": nar, "subtitles": [{"id": "keep", "start": 0, "end": 1, "text": "그대로"}]}
    kp.project.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
    return kp


def qwen_ok(monkeypatch, texts):
    """대본 그대로 정렬되는 가짜 qwen (씬마다 토큰당 0.4초)."""
    monkeypatch.setattr(q, "available", lambda root=None: (True, ""))

    def fake(root, items, **k):
        out = []
        for it in items:
            toks = it["text"].split()
            us = units(*[(t, 0.1 + 0.8 * j, 0.1 + 0.8 * j + 0.7) for j, t in enumerate(toks)])
            out.append({"id": it["id"], "wav_sec": us[-1]["end"] + 0.1, "units": us})
        return {"ok": True, "errors": [], "items": out}

    monkeypatch.setattr(q, "run", fake)


def heard_for(texts, bad=()):
    """씬 i 구간(3초 간격)에 대본을 읽은 단어를. bad 에 든 씬은 대본과 무관한 말."""
    ws = []
    for i, t in enumerate(texts):
        for j, w in enumerate(["안녕하세요", "반갑습니다", "감사합니다"] if i in bad else t.split()):
            ws.append((w, 3.0 * i + 0.2 + 0.4 * j, 3.0 * i + 0.5 + 0.4 * j))
    return ws, "cuda/fake/large-v3"


T3 = ["하늘 바다 구름", "사과 배 포도", "가방 신발 모자"]


def test_gate_rejects_low_overlap_scene(tmp_path, monkeypatch):
    kp = make_kit(tmp_path, monkeypatch, T3)
    qwen_ok(monkeypatch, T3)
    monkeypatch.setattr(align, "transcribe", lambda *a, **k: heard_for(T3, bad=(1,)))
    with pytest.raises(RuntimeError) as e:
        align.transcribe_qwen(kp, proj.load("t148"), log=lambda *_: None)
    assert "n02: 대본 불일치(ASR 겹침 0.00 < 0.50)" in str(e.value)
    assert not isinstance(e.value, q.TTSScriptMismatch)


def test_gate_single_mismatch_falls_back_to_whisper(tmp_path, monkeypatch):
    make_kit(tmp_path, monkeypatch, T3)
    qwen_ok(monkeypatch, T3)
    calls = []
    monkeypatch.setattr(align, "transcribe", lambda *a, **k: calls.append(1) or heard_for(T3, bad=(1,)))
    r = align.run("t148", report=True, log=lambda *_: None)
    assert r["engine"] == "cuda/fake/large-v3" and len(calls) == 1          # 전사는 1회만(폴백이 재사용)
    rep = proj.load("t148")
    assert rep["subtitles"] and all(s["timing_source"] == "whisper" for s in rep["subtitles"])
    guard = json.loads(paths.KitPaths("t148").report.read_text(encoding="utf-8"))["stages"]["align"]["tts_guard"]
    assert guard["below"] == 1 and guard["mismatch"] is False and guard["asr"] is True
    assert "== TTS 대본 일치" in paths.KitPaths("t148").align_report.read_text(encoding="utf-8")


def test_gate_systemic_mismatch_raises_and_keeps_subtitles(tmp_path, monkeypatch):
    kp = make_kit(tmp_path, monkeypatch, T3)
    qwen_ok(monkeypatch, T3)
    monkeypatch.setattr(align, "transcribe", lambda *a, **k: heard_for(T3, bad=(0, 1)))
    with pytest.raises(q.TTSScriptMismatch) as e:
        align.run("t148", report=True, log=lambda *_: None)
    assert "2/3씬" in str(e.value) and "studio.cli tts t148" in str(e.value)
    assert proj.load("t148")["subtitles"] == [{"id": "keep", "start": 0, "end": 1, "text": "그대로"}]
    guard = json.loads(kp.report.read_text(encoding="utf-8"))["stages"]["align"]["tts_guard"]
    assert guard["mismatch"] is True and guard["below"] == 2


def test_gate_off_switch(tmp_path, monkeypatch):
    make_kit(tmp_path, monkeypatch, T3)
    qwen_ok(monkeypatch, T3)
    monkeypatch.setenv("SHORTS_TTS_GUARD", "off")
    monkeypatch.setattr(align, "transcribe", lambda *a, **k: pytest.fail("게이트가 꺼져 있으면 ASR 을 안 부른다"))
    r = align.run("t148", report=True, log=lambda *_: None)
    assert r["engine"] == "qwen-align/Qwen3-ForcedAligner-0.6B"
    assert json.loads(paths.KitPaths("t148").report.read_text(encoding="utf-8"))["stages"]["align"]["tts_guard"]["off"]


def test_gate_whisper_aligner_records_but_does_not_block(tmp_path, monkeypatch):
    make_kit(tmp_path, monkeypatch, T3)
    monkeypatch.setenv("SHORTS_ALIGNER", "whisper")
    monkeypatch.setattr(align, "transcribe", lambda *a, **k: heard_for(T3, bad=(0, 1)))
    r = align.run("t148", report=True, log=lambda *_: None)
    assert r["engine"] == "cuda/fake/large-v3"
    guard = json.loads(paths.KitPaths("t148").report.read_text(encoding="utf-8"))["stages"]["align"]["tts_guard"]
    assert guard["below"] == 2 and guard["mismatch"] is False
