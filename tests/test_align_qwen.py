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
    return [("오", 0.1, 0.4), ("가지입니다", 2.0, 2.7)], "cuda/fake/large-v3"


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
    monkeypatch.setattr(align, "transcribe", lambda *a, **k: pytest.fail("whisper 를 부르면 안 됨"))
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
    assert len(calls) == 2 and r["engine"] == "cuda/fake/large-v3"
    assert "끝이 늦음" in kit.align_report.read_text(encoding="utf-8")
