"""Phase 70: 제작 전 1차 필터(quality_gate) — 네트워크·GPU 불필요."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from ai_gateway.quality_gate import check_shorts_order  # noqa: E402
import quality_gate_report as qr  # noqa: E402

BASE = qr.CASES[0]["order"]


def test_pass_case():
    r = check_shorts_order(BASE)
    assert r["passes"], r["reasons"]
    assert r["reasons"] == []


@pytest.mark.parametrize("case", qr.CASES[1:], ids=lambda c: c["name"])
def test_block_cases(case):
    r = check_shorts_order(case["order"])
    assert not r["passes"]
    assert any(x.startswith(case["rule"]) for x in r["reasons"]), r["reasons"]


def test_first_cut_too_long():
    r = check_shorts_order({**BASE, "cut_durations": [1.8, 1.0, 1.0, 1.0]})
    assert not r["passes"] and any("첫 컷" in x for x in r["reasons"])


def test_rhythm_estimated_from_narration():
    o = {k: v for k, v in BASE.items() if k != "cut_durations"}
    o.update(scenes=3, narration="가" * 70)     # 10초 / 3컷 ≈ 3.3초
    r = check_shorts_order(o)
    assert any(x.startswith("[리듬]") for x in r["reasons"])


def test_hands_allowed_in_real_photo_mode_and_negatives():
    o = {**BASE, "product_en": "close-up of hands holding the cutter"}
    assert not check_shorts_order(o)["passes"]
    assert check_shorts_order({**o, "real_photo_mode": True, "reference_images": ["a.jpg"]})["passes"]
    # 'no hands' / negative_prompt / handle 은 손 생성 요청이 아니다
    o2 = {**BASE, "product_en": "cutter with a red handle, no visible hands", "negative_prompt": "hands, fingers"}
    assert check_shorts_order(o2)["passes"]


def test_korean_hand_words():
    r = check_shorts_order({**BASE, "scene_prompts": ["손가락으로 누르는 손 클로즈업"]})
    assert any(x.startswith("[손]") for x in r["reasons"])


def test_missing_hook():
    o = {**BASE, "hook_text": "", "script": ["이건 주방에서 쓰는 랩 커터기예요.", "쓱 밀면 잘려요."]}
    r = check_shorts_order(o)
    assert any(x.startswith("[훅]") for x in r["reasons"])
    # 장면 훅(hook_scene)이면 통과
    assert check_shorts_order({**o, "hook_scene": "엉킨 랩 → 깔끔한 컷"})["passes"]


def test_late_question_is_not_a_3s_hook():
    o = {**BASE, "hook_text": "",
         "script": ["주방에서 매일 쓰는 랩을 뜯다가 끝이 둘둘 말려서 짜증 났던 적 있으시죠?"]}
    assert any(x.startswith("[훅]") for x in check_shorts_order(o)["reasons"])


def test_worker_gate_writes_rejection(tmp_path, monkeypatch):
    from studio import worker
    from studio.queue import model
    monkeypatch.setattr(model, "ROOT", tmp_path)   # 실제 queue/alerts 오염 방지(qc_failed 태그 격리)
    for d in ("orders", "processing", "rendered", "failed"):
        (tmp_path / d).mkdir()
    proc = tmp_path / "processing" / "bad.json"
    order = qr.CASES[2]["order"] | {"output_name": "bad_demo"}
    proc.write_text(json.dumps(order, ensure_ascii=False), encoding="utf-8")
    log = open(tmp_path / "w.log", "w", encoding="utf-8")
    try:
        assert worker.quality_gate_ok(tmp_path, "bad", order, log, None, proc) is False
        assert worker.quality_gate_ok(tmp_path, "good", BASE, log) is True
    finally:
        log.close()
    rep = json.loads((tmp_path / "rendered" / "gate_rejected_bad_demo.json").read_text(encoding="utf-8"))
    assert rep["passes"] is False and rep["reasons"]
    assert (tmp_path / "failed" / "bad.json").exists() and not proc.exists()


def test_report_all_as_expected():
    assert qr.run_cases()["all_as_expected"]


def test_audio_defect_gate_uses_srt_bounds_and_catches_abrupt_cut(tmp_path, monkeypatch):
    """audio_defects → quality_gate 연결 회귀: srt 컷 경계가 전달되고, 딱 끊김이 qc 불합격이 된다."""
    import numpy as np
    from ai_gateway import audio_defects as AD
    from ai_gateway import quality_gate as QG
    v = tmp_path / "x.mp4"
    v.write_bytes(b"")
    (tmp_path / "x.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\na\n\n2\n00:00:01,400 --> 00:00:02,000\nb\n", encoding="utf-8")
    assert QG.srt_cut_bounds(v) == [0.0, 1.0, 1.4, 2.0]
    seen = {}

    def fake(video, ff, bounds=None):
        seen["bounds"] = bounds
        t = np.arange(48000) / 48000
        x = np.concatenate([0.2 * np.sin(2 * np.pi * 220 * t), np.zeros(19200), 0.2 * np.sin(2 * np.pi * 220 * t)])
        import wave
        with wave.open(str(tmp_path / "a.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
            w.writeframes((x * 32767).astype("<i2").tobytes())
        return AD.audit_wav(tmp_path / "a.wav", bounds, check_true_peak=True)
    monkeypatch.setattr(AD, "audit_video", fake)
    r = QG.audio_defect_gate(v)
    assert seen["bounds"] == [0.0, 1.0, 1.4, 2.0]
    assert r["ok"] is False and r["abrupt_cuts"]
