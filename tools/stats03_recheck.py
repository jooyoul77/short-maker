"""3호기(#109) 숫자·발음 재검수: 값 기준 게이트로 전체 오디오 재검수 + 누락 숫자 구간(문장·시각) 리스트업."""
import json, os, re, sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
_CUDA = ROOT / "tts_venv/Lib/site-packages/torch/lib"   # studio venv 에 cuBLAS 가 없어 tts_venv 의 DLL 을 빌려 쓴다
if _CUDA.is_dir():
    os.add_dll_directory(str(_CUDA)); os.environ["PATH"] = str(_CUDA) + os.pathsep + os.environ["PATH"]
sys.path.insert(0, str(ROOT))
from ai_gateway import quality_gate as qg, kinetic_subs as ks  # noqa: E402
from stats_longform import finalize_auto_ev as fin  # noqa: E402
from studio.pipeline.number_ko import normalize_tts_text  # noqa: E402

def run(name, video, script, model="small"):
    words = ks.transcribe_words(str(video), model_size=model)
    heard = re.sub(r"\s+([,.%])(?=\d|\s|$)", r"\g<1>", " ".join(w["word"] for w in words))
    r = qg.audio_stt_audit(video, script, transcribe=lambda v: heard, cohere_rescue=False)
    # 문장별 숫자 대조
    sents = [s for s in re.split(r"(?<=[.?!])\s+", normalize_tts_text(script)) if qg.number_values(s)]
    return {"name": name, "model": model, "ok": r["ok"], "ratio": r["ratio"], "number_miss_rate": r["number_miss_rate"],
            "number_total": r["number_spans"], "missing_numbers": r["missing_numbers"], "words": words, "heard": heard,
            "number_sentences": sents}

if __name__ == "__main__":
    model = sys.argv[1] if len(sys.argv) > 1 else "small"
    out = {}
    out["longform"] = run("longform", ROOT/"rendered/stats_longform_03_auto_ev.mp4", fin.read_script_long(), model)
    out["short"] = run("short", ROOT/"rendered/stats_short_03_auto_ev.mp4", fin.read_script_short(), model)
    Path(ROOT/f"work/stats_03_auto_ev/recheck_{model}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in out.items():
        print(k, v["ok"], v["ratio"], v["number_miss_rate"], v["number_total"], v["missing_numbers"])
