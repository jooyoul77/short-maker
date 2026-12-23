from pathlib import Path
import json
import subprocess

PRIMARY = "gemini_kore"
CLONE = "qwen3_tts_clone"
GEMINI_VOICE = "Kore"
CLONE_VOICE_ID = "econ_kshape_b"
SEEDS = (101, 202, 303)

ROOT = Path(__file__).resolve().parents[1]
REF_WAV = ROOT / "assets/voice_ref/econ_kshape_b_ref.wav"
REF_TXT = REF_WAV.with_suffix(".txt")


def gemini_batch(items, log):
    from studio.pipeline import gemini_tts as G
    for it in items:
        G.synth(it["text"], Path(it["out"]), voice=GEMINI_VOICE)


def clone_batch(items, log):
    if not REF_WAV.is_file() or not REF_TXT.is_file():
        raise RuntimeError("Reference wav or txt not found")
    ref_text = REF_TXT.read_text(encoding="utf-8-sig").strip()
    jobs = {
        "language": "Korean",
        "ref_audio": str(REF_WAV),
        "ref_text": ref_text,
        "items": [
            {"text": it["text"], "out": it["out"], "seed": SEEDS[i % len(SEEDS)]}
            for i, it in enumerate(items)
        ],
    }
    first_out = Path(items[0]["out"])
    job_path = first_out.parent / "econ_clone_jobs.json"
    job_path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    subprocess.run(
        [
            str(ROOT / "tts_venv" / "Scripts" / "python.exe"),
            str(ROOT / "tools" / "qwen3_tts_clone_worker.py"),
            "--jobs",
            str(job_path),
            "--force",
        ],
        check=True,
    )
    missing = [it["out"] for it in items if not Path(it["out"]).is_file()]
    if missing:
        raise RuntimeError(f"Clone synthesis missing outputs: {missing}")


def _finalize_outputs(items, log):
    """공용 말미 후처리(150ms 페이드아웃 + 0.2s 무음 패딩 + 끝 노이즈 제거). wav 만, 실패해도 합성 결과는 유지."""
    from ai_gateway import audio_defects as AD
    for it in items:
        p = Path(it["out"])
        if p.suffix.lower() == ".wav" and p.is_file():
            try:
                AD.finalize_wav(p)
            except Exception as e:  # noqa: BLE001
                log(f"말미 후처리 실패 {p.name}: {e}")


def speak_batch(
    items,
    order=None,
    log=print,
    gemini_fn=None,
    clone_fn=None,
):
    gemini_fn = gemini_fn or gemini_batch
    clone_fn = clone_fn or clone_batch
    try:
        gemini_fn(items, log)
        _finalize_outputs(items, log)
        return {"engine": PRIMARY, "voice_id": GEMINI_VOICE, "count": len(items)}
    except Exception as e:
        log(f"Gemini synthesis failed: {e}")
        try:
            clone_fn(items, log)
            _finalize_outputs(items, log)
            return {
                "engine": CLONE,
                "voice_id": CLONE_VOICE_ID,
                "count": len(items),
                "fallback_reason": str(e)[:200],
            }
        except Exception as e2:
            from ai_gateway.voice_guard import alert, VoiceFallbackError

            msg = f"Both Gemini and Clone synthesis failed: {e2}"
            alert(msg)
            raise VoiceFallbackError(msg)
