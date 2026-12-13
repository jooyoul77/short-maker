"""#268 검수 게이트 STT 벤치: faster-whisper small vs Cohere Transcribe 2 nano (studio\\.venv 에서 실행).

사용: studio\\.venv\\Scripts\\python.exe scripts\\bench_stt_gate_268.py
입력: work/268_bench/{S1,S2,S3}.wav + scripts.json (읽기 대본). 출력: rendered/cohere_gate_268/bench_268.json
순서: whisper(1차) → nano(.venv-cohere 서브프로세스) → whisper(2차). 각 엔진 첫 실행은 워밍으로 중앙값에서 뺀다.
"""
from __future__ import annotations

import difflib
import json
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from ai_gateway import cohere_stt as cs  # noqa: E402
from ai_gateway import kinetic_subs as ks  # noqa: E402
from ai_gateway import quality_gate as qg  # noqa: E402
from cohere_stt_ts_probe import Poller, nv_used  # noqa: E402  (torch 없이 import 가능한 부분만 사용)

BENCH = ROOT / "work" / "268_bench"
OUT = ROOT / "rendered" / "cohere_gate_268"
SAMPLES = ["S1", "S2", "S3"]
RUNS = 4          # 1 워밍 + 3 측정
NANO = cs.MODEL_NANO


def audio_sec(p: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True).stdout.strip())


def whisper_pass(scripts: dict) -> dict:
    base = nv_used()
    t0 = time.perf_counter()
    ks.load_whisper("small")
    load_sec = round(time.perf_counter() - t0, 2)
    after = nv_used()
    res = {"load_sec": load_sec, "nv_after_load_mb": (after - base) if base is not None and after is not None else None,
           "items": {}}
    for s in SAMPLES:
        wav = BENCH / f"{s}.wav"
        runs, words = [], None
        for _ in range(RUNS):
            with Poller() as pl:
                t1 = time.perf_counter()
                words = ks.transcribe_words(wav, model_size="small")      # script=None: 프롬프트 없음
                dt = time.perf_counter() - t1
            runs.append({"infer_sec": round(dt, 3), "peak_nvsmi_mb": pl.delta})
        res["items"][s] = {"runs": runs, "words": words, "text": " ".join(w["word"] for w in words)}
    return res


def nano_pass() -> dict:
    req = BENCH / "nano_req.json"
    req.write_text(json.dumps({"model": NANO, "language": "ko", "runs": RUNS,
                               "items": [{"id": s, "wav": str(BENCH / f"{s}.wav")} for s in SAMPLES]}), encoding="utf-8")
    out = OUT / "nano_raw.json"
    out.unlink(missing_ok=True)
    p = subprocess.run([str(cs.venv_python()), str(ROOT / "tools" / "cohere_stt_ts_probe.py"), "--in", str(req),
                        "--out", str(out)], capture_output=True, timeout=1800, cwd=str(ROOT))
    if not out.is_file():
        raise SystemExit("nano 프로브 실패: " + (p.stderr or b"").decode("utf-8", "replace")[-600:])
    return json.loads(out.read_text(encoding="utf-8"))


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(st.median(xs), 3) if xs else None


def judge(script: str, text: str, wav_text_ratio_only: bool = False) -> dict:
    v = cs.verify_cut(script, text)
    exp_c, got_c = qg._canon(v["expected"]), qg._canon(v["heard"])
    cer = 1 - difflib.SequenceMatcher(None, exp_c, got_c).ratio() if got_c else 1.0
    return {"ratio": v["ratio"], "numbers_ok": v["numbers_ok"], "missing_numbers": v["missing_numbers"],
            "cer": round(cer, 3), "text200": text[:200]}


def word_starts(words: list[dict]):
    """[(canon_char, 어절 첫 글자 여부, start)] — 숫자 조각은 audit 와 같은 방식으로 합친다."""
    out = []
    for w in qg._merge_split_numbers([dict(x) for x in words]):
        c = qg._canon(w["word"])
        for i, ch in enumerate(c):
            out.append((ch, i == 0, w.get("start")))
    return out


def ts_compare(whisper_words: list[dict], nano_chunks: list[dict]) -> dict:
    a = word_starts(whisper_words)
    b = word_starts([{"word": c["text"], "start": c["timestamp"][0]} for c in nano_chunks])
    sm = difflib.SequenceMatcher(None, "".join(x[0] for x in a), "".join(x[0] for x in b), autojunk=False)
    d = []
    for m in sm.get_matching_blocks():
        for k in range(m.size):
            x, y = a[m.a + k], b[m.b + k]
            if x[1] and y[1] and x[2] is not None and y[2] is not None:   # 둘 다 어절 첫 글자인 짝만
                d.append(abs(x[2] - y[2]))
    if not d:
        return {"pairs": 0}
    d.sort()
    return {"pairs": len(d), "whisper_words": len(qg._merge_split_numbers([dict(x) for x in whisper_words])),
            "nano_words": len(nano_chunks), "median_dstart": round(st.median(d), 3),
            "p90_dstart": round(d[min(len(d) - 1, int(len(d) * 0.9))], 3),
            "within_100ms": round(sum(1 for x in d if x <= 0.1) / len(d), 3)}


def gate(script: str, wav: Path, nano_text: str) -> dict:
    keep = ("ok", "ratio", "number_miss_rate", "missing_numbers", "failed_cuts", "min_cut_similarity", "min_cut",
            "error_counts", "heard")
    r_w = qg.audio_stt_audit(str(wav), script, transcribe=None, cohere_rescue=False)
    r_n = qg.audio_stt_audit(str(wav), script, transcribe=lambda v: nano_text, cohere_rescue=False)
    return {"whisper": {k: r_w.get(k) for k in keep}, "nano": {k: r_n.get(k) for k in keep}}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    scripts = json.loads((BENCH / "scripts.json").read_text(encoding="utf-8"))
    dur = {s: audio_sec(BENCH / f"{s}.wav") for s in SAMPLES}
    w1 = whisper_pass(scripts)
    nano = nano_pass()
    w2 = whisper_pass(scripts)
    rows, ts, gates = [], {}, {}
    n_items = {it["id"]: it for it in nano["items"]}
    for s in SAMPLES:
        d = dur[s]
        wr = w1["items"][s]["runs"][1:] + w2["items"][s]["runs"][1:]
        nr = n_items[s]["runs"][1:]
        nano_text = n_items[s]["runs"][-1]["text"]
        whisper_text = w2["items"][s]["text"]
        base_w, base_n = (w1["nv_after_load_mb"] or 0), (nano.get("nv_after_load_mb") or 0)
        rows.append({"sample": s, "audio_sec": round(d, 2),
                     "whisper": {**judge(scripts[s], whisper_text), "infer_med": med([r["infer_sec"] for r in wr]),
                                 "rtf": round(med([r["infer_sec"] for r in wr]) / d, 4), "load_sec": w1["load_sec"],
                                 "peak_vram_mb": base_w + max((r["peak_nvsmi_mb"] or 0) for r in wr),
                                 "text_same_pass1_pass2": w1["items"][s]["text"] == whisper_text},
                     "nano": {**judge(scripts[s], nano_text), "infer_med": med([r["infer_sec"] for r in nr]),
                              "rtf": round(med([r["infer_sec"] for r in nr]) / d, 4), "load_sec": nano["load_sec"],
                              "peak_vram_mb": base_n + max((r["peak_nvsmi_mb"] or 0) for r in n_items[s]["runs"]),
                              "peak_torch_mb": max(r["peak_torch_mb"] for r in nr)}})
        t = n_items[s]["timestamps"]
        if isinstance(t, dict) and t.get("supported"):
            ts[s] = ts_compare(w2["items"][s]["words"], t["raw"]["chunks"])
        else:
            ts[s] = t
        if s == "S3":
            gates[s] = gate(scripts[s], BENCH / f"{s}.wav", nano_text)
    # 전체 타임스탬프 요약(S별 짝을 합치지 않고 가장 나쁜 값 기준으로 판정)
    result = {"model": NANO, "torch": nano.get("torch"), "transformers": nano.get("transformers"),
              "gpu": nano.get("cuda"), "rows": rows, "timestamps": ts, "gate_S3_wav": gates,
              "whisper_pass1_vs_pass2_identical": all(r["whisper"]["text_same_pass1_pass2"] for r in rows)}
    (OUT / "bench_268.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{'S':3}{'engine':8}{'ratio':>7}{'num':>6}{'miss':>8}{'cer':>7}{'inf_s':>7}{'RTF':>8}{'VRAM':>6}{'load':>6}")
    for r in rows:
        for e in ("whisper", "nano"):
            x = r[e]
            print(f"{r['sample']:3}{e:8}{x['ratio']:7.3f}{str(x['numbers_ok']):>6}{str(x['missing_numbers']):>8}"
                  f"{x['cer']:7.3f}{x['infer_med']:7.3f}{x['rtf']:8.4f}{x['peak_vram_mb']:6}{x['load_sec']:6}")
    print("timestamps:", json.dumps(ts, ensure_ascii=False))
    print("gate S3:", json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "heard"} for k, v in gates["S3"].items()},
                                 ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
