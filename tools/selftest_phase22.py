"""Phase 22: product_short 이미지 프롬프트에 액션 구도 규칙이 들어갔는지 확인."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
d = json.loads((ROOT / "studio/templates/product_short.json").read_text(encoding="utf-8"))
beats = {b["id"]: b for b in d.get("beats", d.get("scenes", []))}
bad = 0
for bid in ("solution", "trust"):
    im = beats[bid]["image"]
    ok = "hand" in im and ("lid" in im or "handle" in im) and "no text, no letters" in im and "{product}" in im
    print("PASS" if ok else "FAIL", bid, "액션 구도(손+뚜껑/손잡이)")
    bad += not ok
for bid in ("hook", "kit", "price", "cta"):
    ok = "hand" not in beats[bid]["image"]
    print("PASS" if ok else "FAIL", bid, "다른 비트는 변경 없음")
    bad += not ok
sys.exit(1 if bad else 0)
