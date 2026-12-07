"""숫자를 한글 읽기로 받아쓰게 유도(중립 프롬프트)해 의심 문장 wav 의 실제 발음을 확인. 사용: model wav..."""
import os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
_C = ROOT / "tts_venv/Lib/site-packages/torch/lib"
os.add_dll_directory(str(_C)); os.environ["PATH"] = str(_C) + os.pathsep + os.environ["PATH"]
sys.path.insert(0, str(ROOT))
from ai_gateway import kinetic_subs as ks
PROMPT = "숫자는 아라비아 숫자 없이 모두 한글로 받아 적는다. 예: 삼천오백만 원, 일억 사천이백만 원, 구십칠 퍼센트."
model, dev, _ = ks.load_whisper(sys.argv[1])
for w in sys.argv[2:]:
    segs, _m = model.transcribe(ks._load_16k(w), language="ko", beam_size=5, initial_prompt=PROMPT)
    print(Path(w).name, "→", " ".join(s.text.strip() for s in segs))
