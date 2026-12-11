"""#209: anchor_v2 잠금 + 11컷 참조 음성 일관성 랩. TTS·faster-whisper·네트워크 없이 돈다(ffmpeg 만 쓴다)."""
import json
import math
import wave
from array import array
from pathlib import Path

from studio.tools import anchor_v2_lock_lab as lab

REF = "경제 소식입니다. 오전 국내 주요지수는 안정적인 흐름으로 거래를 시작했습니다."


def _tone(path: Path, freq: float = 197.5, sec: float = 1.0, sr: int = 24000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = array("h", (int(6000 * math.sin(2 * math.pi * freq * i / sr)) for i in range(int(sr * sec))))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(frames.tobytes())
    return path


def test_eleven_cuts_and_normalized_spoken():
    assert len(lab.CUTS) == 11
    assert [c["id"] for c in lab.CUTS] == [f"b{i:02d}" for i in range(1, 12)]
    for c in lab.CUTS:
        assert c["orig"] and c["spoken"] and c["label"]
        assert not any(ch in c["spoken"] for ch in lab.SPOKEN_FORBIDDEN), c["id"]   # 숫자·가운뎃점·% 없음
    assert sum(1 for c in lab.CUTS if any(ch.isdigit() for ch in c["orig"])) >= 6    # 숫자 문장이 여럿


def test_locked_anchor_is_candidate_b_of_207():
    assert lab.SELECTED_NAME == "candidate_4_seed202_pause"
    assert lab.SELECTED_SEED == 202
    assert lab.SELECTED_SHA256 == "ebe21090fd5b6980"                  # #207 실측(16자 접두)
    assert lab.REF_TEXT == REF
    assert lab.LOCK_REL == "studio/assets/voices/anchor_v2_seed202_pause.wav"
    assert "professional news anchor" in lab.SELECTED_PROMPT          # #207 후보 B 프롬프트 그대로
    assert not any(w in lab.SELECTED_PROMPT.lower() for w in ("서연", "seoyeon", "조수빈", "김주하", "한민용"))


def test_model_is_base_with_clone_not_voicedesign():
    assert lab.MODEL_ID == "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
    assert lab.MODEL_LICENSE == "apache-2.0"
    assert lab.X_VECTOR_ONLY is False                                 # ICL 모드(참조 대본 사용)
    assert lab.SAMPLING["temperature"] == 0.9 and lab.MAX_RETRY == 2


def test_jobs_carry_ref_audio_and_retry_seed(tmp_path):
    items = lab.cut_items(tmp_path, attempt=2, only={"b01", "b03"})
    jobs = json.loads(lab.write_jobs(tmp_path, items).read_text(encoding="utf-8"))
    assert jobs["ref_audio"].endswith(lab.LOCK_NAME) and jobs["ref_text"] == REF
    assert jobs["x_vector_only_mode"] is False and jobs["sampling"] == lab.SAMPLING
    assert len(jobs["items"]) == 2 and "id" not in jobs["items"][0]
    seeds = {Path(i["out"]).name: i["seed"] for i in jobs["items"]}
    assert seeds["anchor_v2_b01_try2.wav"] == lab.SELECTED_SEED + lab.SEED_STEP


def test_gate_passes_every_cut_and_catches_wrong_number():
    for c in lab.CUTS:
        assert lab.vd.judge(c, c["spoken"])["pass"] is True
        assert lab.vd.judge(c, c["orig"])["pass"] is True             # canon 이 숫자 표기를 통일
    bad = lab.vd.judge(lab.CUTS[2], lab.CUTS[2]["spoken"].replace("구십오", "오십오"))
    assert bad["pass"] is False and bad["number_violations"]
    assert lab.vd.judge(lab.CUTS[0], "")["pass"] is False


def test_f0_consistency_flags_outlier_and_reports_delta():
    tight = [{"id": f"b{i:02d}", "f0_median": 200.0 + (i % 3)} for i in range(1, 12)]
    ok = lab.f0_consistency(tight, 197.5)
    assert ok["ok"] is True and ok["median"] == 201.0 and ok["delta_vs_anchor"]["b01"] == 3.5
    wide = [{"id": f"b{i:02d}", "f0_median": 200.0 + (0 if i < 11 else 60.0)} for i in range(1, 12)]
    bad = lab.f0_consistency(wide, 197.5)
    assert bad["ok"] is False and [f["id"] for f in bad["flagged"]] == ["b11"]
    assert lab.f0_consistency([{"id": "b01", "f0_median": 200.0}], 197.5)["ok"] is False   # 2개 미만


def test_lock_refuses_other_file_and_keeps_existing(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "LOCK_DIR", tmp_path / "voices")
    monkeypatch.setattr(lab, "CONFIG_PATH", tmp_path / "cfg.json")
    monkeypatch.setattr(lab, "MANIFEST_PATH", tmp_path / "man.json")
    src = _tone(tmp_path / "src.wav")
    sha = lab.sha256_of(src)
    monkeypatch.setattr(lab, "find_selected", lambda: {"ok": True, "path": str(src), "source": "sim", "sha256": sha})
    monkeypatch.setattr(lab, "ensure_model", lambda download=True: {"ok": True, "gb": 4.21})
    bad = lab.lock()                                                  # sha 가 #207 기록과 다르면 잠그지 않는다
    assert bad["ok"] is False and "불일치" in bad["error"]
    monkeypatch.setattr(lab, "SELECTED_SHA256", sha)
    rep = lab.lock()
    assert rep["ok"] is True and rep["sha256"] == sha
    cfg = json.loads((tmp_path / "cfg.json").read_text(encoding="utf-8"))
    assert cfg["locked"] is True and cfg["selected_candidate"] == lab.SELECTED_NAME
    assert cfg["ref_audio_path"] == lab.LOCK_REL and cfg["ref_text"] == REF
    assert cfg["anchor_v2"]["sha256"] == sha
    other = _tone(tmp_path / "other.wav", freq=230.0)
    monkeypatch.setattr(lab, "find_selected", lambda: {"ok": True, "path": str(other), "source": "sim",
                                                       "sha256": lab.sha256_of(other)})
    monkeypatch.setattr(lab, "SELECTED_SHA256", lab.sha256_of(other))
    again = lab.lock()                                                # 이미 잠근 다른 파일은 덮어쓰지 않는다
    assert again["ok"] is False and "이미 다른 파일" in again["error"]


def test_synth_retries_only_failed_cuts(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "LOCK_DIR", tmp_path / "voices")
    monkeypatch.setattr(lab, "MANIFEST_PATH", tmp_path / "man.json")
    monkeypatch.setattr(lab, "REPORT_PATH", tmp_path / "rep.md")
    _tone(lab.LOCK_DIR / lab.LOCK_NAME)
    monkeypatch.setattr(lab, "ensure_model", lambda download=True: {"ok": True, "gb": 4.21})
    monkeypatch.setattr(lab, "anchor_record", lambda: {"measured": {"f0": {"median": 197.5}}})
    calls = []

    def fake_synth(jobs_path, force=False):
        items = json.loads(Path(jobs_path).read_text(encoding="utf-8"))["items"]
        calls.append([Path(i["out"]).name for i in items])
        for i in items:
            _tone(Path(i["out"]))
        return True, "sim"

    def fake_stt(wav):
        name = Path(wav).name
        cut = next(c for c in lab.CUTS if c["id"] in name)
        return {"ok": True, "engine": "sim", "text": "그런데 이미" if "b05_try1" in name else cut["orig"]}

    monkeypatch.setattr(lab, "synth", fake_synth)
    monkeypatch.setattr(lab, "transcribe", fake_stt)
    monkeypatch.setattr(lab, "measure", lambda w, s: {"seconds": 3.0, "f0": {"median": 197.5},
                                                      "pace": {"syllables_per_min": 300.0},
                                                      "sentence_end_pause_ms": 800.0})
    rep = lab.synth_and_verify(work=tmp_path / "work", max_retry=2)
    assert rep["ok"] is True and rep["summary"]["passed"] == 11
    assert [len(c) for c in calls] == [11, 1]                          # 실패 컷만 1개 재합성
    row = next(r for r in rep["rows"] if r["id"] == "b05")
    assert row["attempt"] == 2 and row["seed"] == lab.SELECTED_SEED + lab.SEED_STEP and row["locked"] is True
    man = json.loads((tmp_path / "man.json").read_text(encoding="utf-8"))
    assert man["schema"] == lab.MANIFEST_SCHEMA and man["locked"] is True
    assert sum(1 for c in man["cuts"] if c["locked"]) == 11 and man["anchor"]["ref_text"] == REF


def test_failed_cut_stays_unlocked_after_two_retries(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "LOCK_DIR", tmp_path / "voices")
    monkeypatch.setattr(lab, "MANIFEST_PATH", tmp_path / "man.json")
    monkeypatch.setattr(lab, "REPORT_PATH", tmp_path / "rep.md")
    _tone(lab.LOCK_DIR / lab.LOCK_NAME)
    monkeypatch.setattr(lab, "ensure_model", lambda download=True: {"ok": True})
    monkeypatch.setattr(lab, "synth", lambda j, force=False: (True, "sim"))
    monkeypatch.setattr(lab, "transcribe", lambda w: {"ok": True, "engine": "sim", "text": "사 퍼센트"})
    monkeypatch.setattr(lab, "measure", lambda w, s: {"seconds": 3.0, "f0": {"median": 197.5}})
    rep = lab.synth_and_verify(work=tmp_path / "w2", max_retry=2)
    assert rep["ok"] is False and rep["summary"]["passed"] == 0
    assert max(r["attempt"] for r in rep["rows"]) == 3                 # 첫 시도 + 2회 재합성
    man = json.loads((tmp_path / "man.json").read_text(encoding="utf-8"))
    assert man["locked"] is False and all(c["locked"] is False for c in man["cuts"])


def test_assemble_concats_locked_cuts_at_minus_20_lufs(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "MANIFEST_PATH", tmp_path / "man.json")
    cuts = []
    for c in lab.CUTS[:3]:
        w = _tone(tmp_path / "cuts" / f"{c['id']}.wav", sec=1.0)
        cuts.append({"id": c["id"], "spoken": c["spoken"], "wav": str(w), "locked": True})
    cuts.append({"id": "b04", "spoken": "x", "wav": None, "locked": False})
    (tmp_path / "man.json").write_text(json.dumps({"cuts": cuts}), encoding="utf-8")
    asm = lab.assemble(work=tmp_path / "work")
    assert asm["ok"] is True, asm.get("error") or asm.get("mp3_error")
    assert asm["cuts"] == 3 and asm["mp3_seconds"] > 2.0
    assert asm["lufs"] is not None and abs(asm["lufs"] - lab.LUFS_TARGET) < 3.0
    assert Path(asm["mp3"]).is_file()


def test_report_sections_and_manifest_guard(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "REPORT_PATH", tmp_path / "rep.md")
    md = lab.report_md({})
    for head in ("## 1) 결론", "## 4) 11컷 대본", "## 5) 컷별 결과", "## 6) 음색 일관성", "## 9) 파일"):
        assert head in md
    assert lab.report_md({}).startswith("# anchor_v2 잠금")
    rep = {"generated_at": "2026-12-12 01:30", "summary": {"cuts": 11, "passed": 11, "mean_cer": 0.004},
           "f0": {"median": 198.0, "min": 190.0, "max": 205.0, "mean": 197.0, "stdev": 3.0, "spread": 15.0,
                  "anchor_hz": 197.5, "ok": True, "flagged": [], "delta_vs_anchor": {"b01": 1.5}},
           "anchor": {"measured": {"f0": {"median": 197.5}, "seconds": 7.12}}, "rows": [],
           "cuts": [dict(c) for c in lab.CUTS]}
    text = lab.report_md(rep, assembled={"ok": True, "cuts": 11, "mp3_seconds": 45.0, "lufs": -20.1,
                                        "peak_dbfs": -1.6})
    assert "11/11컷 통과" in text and "-20.1 LUFS" in text and "일관" in text


def test_prompt_mode_is_read_from_worker_log():
    log = ("PROGRESS 1/1\nRESULT {\"out\": \"a.wav\", \"ok\": true}\n"
           "RESULT {\"ok\": true, \"prompt_mode\": \"cached\", \"prompt_sec\": 4.2, \"load_sec\": 31.0}")
    got = lab.prompt_mode(log)
    assert got["mode"] == "cached" and got["prompt_sec"] == 4.2 and got["load_sec"] == 31.0
    assert lab.prompt_mode("RESULT {\"ok\": false}")["mode"] == "unknown"
    assert lab.prompt_mode("")["mode"] == "unknown"
