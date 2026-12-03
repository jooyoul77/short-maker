"""Phase 17 자체 테스트: 장르 프리셋 3종, validate_order 가드(chain/링크), 기존 주문 호환, scenes 톤, 웹 API 가드."""
import json, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
fails = []
def check(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: fails.append(m)

from studio import guards, worker
V = worker.validate_order

# 1) 프리셋 파일
ids = [g["id"] for g in guards.list_genres()]
check({"product_fast", "product_hq", "story_scenic"} <= set(ids), f"장르 프리셋 3종 존재: {ids}")
pf, hq, ss = (guards.load_genre(x) for x in ("product_fast", "product_hq", "story_scenic"))
check(pf["order"]["preset_export"] == "viral_30fps" and pf["order"]["rife"] is True and pf["order"]["chain_last_frame"] is False and pf["order"]["upscale"] is False, "product_fast: viral_30fps+rife, chain/upscale off")
check("kitchen" in pf["tone"] and "bright" in pf["tone"], "product_fast: 밝은 일상/주방 톤")
check(hq["order"]["upscale"] is True and hq["order"]["chain_last_frame"] is False and hq["order"]["preset_export"] == "viral_30fps" and hq["tone"] == pf["tone"], "product_hq = product_fast + upscale")
check(ss["order"]["chain_last_frame"] is True and ss["order"]["rife"] is True, "story_scenic: chain+rife 허용")
for gid in ids:  # 참조하는 export/subtitle 프리셋이 실제 존재
    from studio import presets
    g = guards.load_genre(gid)
    for kind, k in (("export", "preset_export"), ("subtitle", "preset_subtitle")):
        if g["order"].get(k):
            try: presets.load(kind, g["order"][k]); ok = True
            except Exception: ok = False
            check(ok, f"{gid}: {k}={g['order'][k]} 존재")

# 2) validate_order 가드
base = {"kit": "t1", "title": "테스트", "narration": "안녕하세요"}
o = V({**base, "template": "product_short", "chain_last_frame": True})
check(o["chain_last_frame"] is False and any("chain_last_frame" in w for w in o["_warnings"]), "product_short + chain=true -> false + 경고")
o = V({**base, "template": "product_short", "chain_last_frame": True, "force_chain": True})
check(o["chain_last_frame"] is True and o["_warnings"], "force_chain=true 면 허용(경고만)")
o = V({**base, "genre": "product_hq", "chain_last_frame": True, "force_chain": True})
check(o["chain_last_frame"] is False and o["upscale"] is True and o["template"] == "product_short", "product_hq: force_chain 이어도 chain=false, upscale=true")
o = V({**base, "genre": "product_fast"})
check(o["upscale"] is False and o["chain_last_frame"] is False and o["rife"] is True and o["fps"] == 30 and o["preset_export"] == "viral_30fps" and o["tone"], "product_fast 기본값 적용")
o = V({**base, "genre": "product_fast", "upscale": True, "fps": 60})
check(o["upscale"] is True and o["fps"] == 60, "주문에 직접 적은 값이 장르 기본값보다 우선")
o = V({**base, "genre": "story_scenic"})
check(o["chain_last_frame"] is True and o["rife"] is True and "template" not in o and not o["_warnings"], "story_scenic: chain 허용·경고 없음")
o = V({**base, "chain_last_frame": True})
check(o["chain_last_frame"] is True and not o["_warnings"], "템플릿/장르 없는 주문의 chain 은 그대로(기존 호환)")
o = V({**base, "narration": "프로필 링크 클릭"})
check(any("고정댓글" in w for w in o["_warnings"]), "'링크' -> 고정댓글 안내 경고")
check(not V({**base, "narration": "고정댓글에서 확인하세요"})["_warnings"], "'고정댓글' 대본은 경고 없음")
try: V({**base, "genre": "nope"}); ok = False
except ValueError: ok = True
check(ok, "없는 장르 -> ValueError")
try: V({**base, "genre": "../x"}); ok = False
except ValueError: ok = True
check(ok, "장르 이름 경로 조작 차단")

# 3) 기존 주문 스키마 호환 (3호기/4호기·speedpot 형식)
legacy = [
 {"kit": "mop", "output_name": "mop_v3", "v4": False, "fps": 30},
 {"kit": "mop", "output_name": "mop_v4", "v4": True, "fps": 30, "cover_title": "9,300원", "hook_text": "9,300원!"},
 {"kit": "speedpot", "title": "쿠쿠 스피드팟", "narration": "레시피는 고정댓글에서 확인하세요.", "template": "product_short",
  "product_en": "multi-cooker", "scenes": 7, "image": "all", "gpu": True, "rife": True, "fps": 30, "preset_export": "viral_30fps",
  "preset_subtitle": "viral", "v4": True, "output_name": "speedpot_v2", "force_init": True, "upscale": True,
  "upscale_engine": "auto", "chain_last_frame": True},
]
for lo in legacy:
    r = V(lo)
    same = all(r[k] == v for k, v in lo.items() if k != "chain_last_frame")
    check(same and r["output_name"] == lo["output_name"], f"기존 주문 호환: {lo['output_name']}")
check(V(legacy[2])["chain_last_frame"] is False, "speedpot 형식(product_short+chain) 은 이제 자동 차단")
check(V(legacy[0])["chain_last_frame"] is False and V(legacy[0])["upscale"] is False, "mop 주문 기본값 불변")

# 4) scenes 톤 (env)
from studio.pipeline import scenes
tpl = json.loads((ROOT / "studio/templates/product_short.json").read_text(encoding="utf-8"))
os.environ.pop("SHORTS_TONE", None)
a, _ = scenes.draft_prompts("t", "x", 1, tpl["beats"][0], "kettle")
os.environ["SHORTS_TONE"] = pf["tone"]
b, v = scenes.draft_prompts("t", "x", 1, tpl["beats"][0], "kettle")
check(pf["tone"] not in a and pf["tone"] in b and pf["tone"] in v, "SHORTS_TONE 이 image/i2v 에 반영")
TAIL = "no text, no letters, no words, no signage"
check(b.endswith(TAIL) and v.endswith(TAIL), "톤 추가 후에도 no-text 꼬리 유지")
os.environ.pop("SHORTS_TONE", None)
class FH:
    def write(self, *_): pass
    def flush(self): pass
r = worker.Runner(V({**base, "genre": "product_fast"}), FH())
check(r.env.get("SHORTS_TONE") == pf["tone"], "Runner 환경변수로 톤 전달")

# 5) 웹 API
try:
    from fastapi.testclient import TestClient
    from studio.server.api import create_app
    c = TestClient(create_app())
    g = c.get("/api/genres").json()
    check({x["id"] for x in g} >= {"product_fast", "product_hq", "story_scenic"}, "GET /api/genres")
    r = c.post("/api/guards/check", json={"template": "product_short", "chain_last_frame": True}).json()
    check(r["chain_last_frame"] is False and r["warnings"], "API 가드: product_short chain 차단")
    r = c.post("/api/guards/check", json={"genre": "story_scenic", "chain_last_frame": True}).json()
    check(r["chain_last_frame"] is True and not r["warnings"], "API 가드: story chain 허용")
    r = c.post("/api/guards/check", json={"texts": ["프로필 링크 확인"]}).json()
    check(any("고정댓글" in w for w in r["warnings"]), "API 가드: '링크' 경고")
    check(c.post("/api/guards/check", json={"genre": "zzz"}).status_code == 400, "API 가드: 없는 장르 400")
except ImportError as e:
    print("SKIP 웹 API 테스트 (fastapi/httpx 없음):", e)

print("\nALL PASS" if not fails else f"\nFAILED {len(fails)}: {fails[:6]}")
sys.exit(1 if fails else 0)
