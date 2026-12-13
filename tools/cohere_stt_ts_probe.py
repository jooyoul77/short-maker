"""Cohere Transcribe 2 nano 벤치 + 단어 타임스탬프 지원 확인 — `.venv-cohere` 전용 (작업 지시서 #268).

tools/cohere_stt_batch.py 는 건드리지 않는다(구제 경로가 쓴다). 이 파일은 벤치 전용이다.
입력 JSON  {"model","language","runs","items":[{"id","wav"}]}
출력 JSON  {"model","torch","transformers","load_sec","items":[{id,runs:[{infer_sec,peak_nvsmi_mb,peak_torch_mb,text}],
            "timestamps":{...} | {"timestamps":"unsupported","why":...}}]}
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def nv_used() -> int | None:
    try:
        o = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=5).stdout.strip().splitlines()[0]
        return int(o)
    except Exception:
        return None


class Poller:
    """100ms 간격 nvidia-smi 폴링 — 기준선 대비 최대 증가(MB)."""

    def __init__(self):
        self.base = nv_used()
        self.peak = self.base
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._loop, daemon=True)

    def _loop(self):
        while not self._stop.is_set():
            v = nv_used()
            if v is not None and (self.peak is None or v > self.peak):
                self.peak = v
            time.sleep(0.1)

    def __enter__(self):
        self._t.start()
        return self

    def __exit__(self, *a):
        self._stop.set()
        self._t.join(timeout=3)

    @property
    def delta(self):
        return None if self.base is None or self.peak is None else self.peak - self.base


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.environ.setdefault("HF_HOME", str(ROOT / ".venv-cohere" / "hf"))
    req = json.loads(Path(a.inp).read_text(encoding="utf-8"))
    model_id, lang, runs = req["model"], req.get("language", "ko"), int(req.get("runs", 4))
    import numpy as np
    import soundfile as sf
    import torch
    import transformers
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
    sys.path.insert(0, str(ROOT / "tools"))
    from cohere_stt_batch import load_model     # 로드 방식은 브리지와 동일(수정 없이 재사용)

    res = {"model": model_id, "torch": torch.__version__, "transformers": transformers.__version__,
           "cuda": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None, "items": []}
    base_nv = nv_used()
    t0 = time.perf_counter()
    processor = AutoProcessor.from_pretrained(model_id)
    model, mode, tried = load_model(model_id, AutoModelForSpeechSeq2Seq)
    res.update(load_sec=round(time.perf_counter() - t0, 2), load_mode=mode, load_tries=tried,
               nv_after_load_mb=(nv_used() - base_nv) if base_nv is not None and nv_used() is not None else None)

    def load_audio(p):
        x, sr = sf.read(p, dtype="float32")
        assert sr == 16000, sr
        return x if x.ndim == 1 else x.mean(1)

    def run_text(audio):
        inputs = processor.apply_transcription_request(audio, language=lang, transcript_mode="clean")
        inputs = inputs.to(model.device, dtype=model.dtype)
        out = model.generate(**inputs)
        try:
            return processor.decode(out, skip_special_tokens=True, audio_chunk_index=inputs["audio_chunk_index"])[0]
        except TypeError:
            return processor.decode(out, skip_special_tokens=True)[0]

    def run_ts(audio):
        inputs = processor.apply_transcription_request(audio, language=lang, transcript_mode="clean")
        inputs = inputs.to(model.device, dtype=model.dtype)
        out = model.generate(**inputs, return_alignment_logits=True)
        seqs = getattr(out, "sequences", out)
        texts = processor.decode(seqs, skip_special_tokens=True, audio_chunk_index=inputs["audio_chunk_index"])
        am = inputs.get("attention_mask")
        if am is None:
            am = inputs["input_features_mask"] if "input_features_mask" in inputs else None
        timed = processor.align_word_timestamps(texts, out.alignment_logits, am, lang,
                                                audio_chunk_index=inputs["audio_chunk_index"])
        return texts, timed, {"output_type": type(out).__name__, "inputs_keys": list(inputs.keys())}

    for it in req["items"]:
        audio = load_audio(it["wav"])
        row = {"id": it["id"], "audio_sec": round(len(audio) / 16000, 3), "runs": []}
        for k in range(runs):
            torch.cuda.reset_peak_memory_stats()
            with Poller() as pl:
                t1 = time.perf_counter()
                text = run_text(audio)
                torch.cuda.synchronize()
                dt = time.perf_counter() - t1
            row["runs"].append({"infer_sec": round(dt, 3), "peak_nvsmi_mb": pl.delta,
                                "peak_torch_mb": round(torch.cuda.max_memory_allocated() / 1024 ** 2),
                                "text": str(text).strip()})
        try:
            texts, timed, meta = run_ts(audio)
            words = timed[0] if isinstance(timed, list) else timed
            row["timestamps"] = {"supported": True, "meta": meta, "raw_type": type(words).__name__,
                                 "raw": json.loads(json.dumps(words, default=str, ensure_ascii=False))}
        except Exception as e:
            import traceback
            row["timestamps"] = {"timestamps": "unsupported",
                                 "why": f"{type(e).__name__}: {e}"[:500],
                                 "trace": traceback.format_exc()[-800:]}
        res["items"].append(row)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
