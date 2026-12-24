"""스모크: 기본 캐릭터 JSON → Qwen Image Edit 용 프롬프트 + W×H."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from h3_character_sheet.compiler import DEFAULT_STATE_JSON, compile_state

def main():
    r = compile_state(DEFAULT_STATE_JSON)
    print({k: (v if k != "prompt" else f"<{len(v)} chars>") for k, v in r.items() if k != "layout"})
    p = r.get("prompt", "")
    assert p and r.get("width") and r.get("height"), r.keys()
    print(f"SIZE {r['width']}x{r['height']}\n{p[:400]}")

if __name__ == "__main__":
    main()
