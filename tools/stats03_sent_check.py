"""문장 단위 wav 를 큰 모델로 받아쓰기해 숫자 문장을 교차 확인. 사용: stats03_sent_check.py <jobs.json 경로들> -- <패턴>"""
import json, os, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
_C = ROOT / "tts_venv/Lib/site-packages/torch/lib"
if _C.is_dir():
    os.add_dll_directory(str(_C)); os.environ["PATH"] = str(_C) + os.pathsep + os.environ["PATH"]
sys.path.insert(0, str(ROOT))
from ai_gateway import kinetic_subs as ks  # noqa: E402
from ai_gateway import quality_gate as qg  # noqa: E402
from studio.pipeline.number_ko import normalize_tts_text  # noqa: E402
model = sys.argv[1]
res = []
for jf in sys.argv[2:]:
    d = json.load(open(jf, encoding="utf-8"))
    jobs = d["items"] if isinstance(d, dict) and "items" in d else         [j for v in d.values() if isinstance(v, list) for j in v]
    for j in jobs:
        exp = normalize_tts_text(j["text"])
        want = qg.number_values(exp)
        if not want:
            continue
        w = ks.transcribe_words(j["out"], model_size=model)
        heard = re.sub(r"\s+([,.%])(?=\d|\s|$)", r"\g<1>", " ".join(x["word"] for x in w))
        have = set(qg.number_values(heard)) | set(qg.number_values(normalize_tts_text(heard)))
        miss = [v for v in want if v not in have]
        res.append({"wav": Path(j["out"]).name, "text": j["text"], "heard": heard, "want": want, "missing": miss})
        if miss:
            print("MISS", Path(j["out"]).name, miss, "\n   대본:", j["text"], "\n   들림:", heard, flush=True)
Path(ROOT / "work/stats_03_auto_ev" / f"sent_check_{model}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print("문장", len(res), "누락문장", sum(1 for r in res if r["missing"]))
