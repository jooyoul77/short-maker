"""Phase 15: CTA·키워드 때문에 영어 문구('call to action', 'tap the link', 'sale' 등)가 FLUX 프롬프트에 섞이지 않는지 점검 (GPU 없음).
  python tools/selftest_cta.py"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from studio.pipeline import scenes  # noqa: E402

BANNED = ("call to action", "tap the link", "sale", "review", "link below")
NEED = ("no text", "no letters", "no words")
res = []


def check(name, ok, info=""):
    res.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f" — {info}" if info else ""))


tpl = json.loads((ROOT / "studio" / "templates" / "product_short.json").read_text(encoding="utf-8"))
raw = json.dumps(tpl, ensure_ascii=False).lower()
check("템플릿에 call to action/tap the link/sale mood 없음", not any(b in raw for b in ("call to action", "tap the link", "sale mood")))
check("KEYWORDS 에 링크 항목 없음", not any(ko == "링크" for ko, _ in scenes.KEYWORDS) and not any("call to action" in en for _, en in scenes.KEYWORDS))
TEXT = "특가 끝나기 전에 고정댓글 링크에서 확인해 보세요 세일 리뷰 레시피는 고정댓글에서 확인하세요."
bad = []
for b in tpl["beats"]:
    img, i2v = scenes.draft_prompts("테스트", TEXT, 1, b, "white electric pressure multi-cooker")
    for kind, x in (("image", img), ("i2v", i2v)):
        if not all(n in x for n in NEED) or any(w in x.lower() for w in BANNED):
            bad.append((b["id"], kind, x))
check("7개 비트 image/i2v: no text·letters·words 유지, 금지 문구 없음", not bad, str(bad[:1]))
img, i2v = scenes.draft_prompts("테스트", TEXT, 1, None, "white cooker")
check("템플릿 없는 기본 프롬프트도 동일", all(n in img and n in i2v for n in NEED) and not any(w in (img + i2v).lower() for w in BANNED))
print("ALL PASS" if all(res) else "FAIL")
sys.exit(0 if all(res) else 1)
