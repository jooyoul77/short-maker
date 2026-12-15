"""Phase 23: Gemini TTS vs edge-tts 비교 음성 생성.

  python tools/ab_tts.py [--out output/_ab/tts] [--models a,b] [--text "..."]

각 문장마다 edge-tts(기존 기본) / Gemini 모델별 wav 를 만들고, 문장들을 이어 붙인 비교용 mp3 와 results.json 을 남긴다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio.pipeline import ffmpeg as ff  # noqa: E402
from studio.pipeline import gemini_tts, tts  # noqa: E402

LINES = [
    "양파 다지다 눈물 쏙 빠지죠?",
    "손잡이 잡고 당기기만 하면 3초 만에 다져져요.",
    "가격은 단돈 5,500원!",
    "제품 정보는 설명란과 고정댓글에 있어요.",
]


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="output/_ab/tts")
    ap.add_argument("--models", default=",".join(gemini_tts.MODELS))
    ap.add_argument("--voice", default=gemini_tts.DEFAULT_VOICE)
    ap.add_argument("--edge-voice", default="ko-KR-SunHiNeural")
    ap.add_argument("--text", action="append")
    a = ap.parse_args()
    out = (ROOT / a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    lines = a.text or LINES
    res: dict = {"lines": lines, "engines": {}}

    engines = [("edge", None)] + [(m, m) for m in a.models.split(",") if m]
    for name, model in engines:
        r = {"ok": 0, "fail": 0, "seconds": 0.0, "audio_seconds": 0.0, "errors": []}
        pre = None
        if model is not None:
            os.environ["GEMINI_TTS_MODEL"] = model
            raws = [out / f"{name}_{k:02d}.raw.wav" for k in range(1, len(lines) + 1)]
            pre = gemini_tts.synth_many(lines, raws, voice=a.voice)["results"]
        wavs = []
        for i, t in enumerate(lines, 1):
            wav48 = out / f"{name}_{i:02d}.wav"
            t0 = time.time()
            try:
                if model is None:
                    mp3 = out / f"{name}_{i:02d}.mp3"
                    tts.synth_with_retry(t, a.edge_voice, "+15%", mp3)
                    tts.mp3_to_wav(mp3, wav48)
                else:
                    raw = out / f"{name}_{i:02d}.raw.wav"
                    import os
                    os.environ["GEMINI_TTS_MODEL"] = model
                    used = gemini_tts.synth(t, raw, voice=a.voice)
                    tts.mp3_to_wav(raw, wav48)   # 이름과 달리 아무 오디오나 48k 스테레오 wav 로 변환
                    raw.unlink(missing_ok=True)
                    r["model_used"] = used
                r["ok"] += 1
                r["audio_seconds"] += tts.wav_seconds(wav48)
                wavs.append(wav48)
            except Exception as e:
                r["fail"] += 1
                r["errors"].append(str(e)[:300])
            r["seconds"] += time.time() - t0
            print(f"[{name}] {i}: {'OK' if wav48.exists() else 'FAIL'}  {t}")
        if wavs:
            cat = out / f"compare_{name}.wav"
            tts.concat_wavs(wavs, cat, gap_ms=500)
            ff.run_ffmpeg(["-i", cat.name, "-c:a", "libmp3lame", "-b:a", "160k", cat.with_suffix(".mp3").name], cwd=out)
            r["compare"] = cat.with_suffix(".mp3").name
        r["seconds"] = round(r["seconds"], 2)
        r["audio_seconds"] = round(r["audio_seconds"], 2)
        res["engines"][name] = r
    (out / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: {x: v[x] for x in ("ok", "fail", "seconds", "audio_seconds")} | {"err": v["errors"][:1]}
                      for k, v in res["engines"].items()}, ensure_ascii=False, indent=1))
    return 0 if any(v["ok"] and k != "edge" for k, v in res["engines"].items()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
