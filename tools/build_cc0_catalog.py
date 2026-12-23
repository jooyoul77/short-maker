"""CC0 카탈로그 인덱서: Poly Haven + ambientCG 메타데이터·썸네일 URL 만 수집(맵 다운로드 없음).
출력 docs/catalog/cc0_catalog.json, 스와치 보드 D:/shorts_preview/cc0_swatch_board/index.html
사용: python tools/build_cc0_catalog.py [--no-board]
"""
from __future__ import annotations
import argparse, json, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "catalog" / "cc0_catalog.json"
BOARD_TPL = ROOT / "tools" / "cc0_swatch_board.html"
BOARD_OUT = Path(r"D:\shorts_preview\cc0_swatch_board\index.html")
UA = {"User-Agent": "cc0-catalog-indexer/1.0"}

CATS = {
    "interior": ("실내", "kitchen tile wood plank parquet floor carpet fabric wallpaper plaster bathroom bedroom ceramic marble laminate furniture cabinet counter"),
    "nature": ("자연", "forest rock stone moss grass ground soil mud sand bark leaf rocks cliff dirt snow gravel pebble terrain"),
    "darkfantasy": ("다크판타지", "iron rust leather medieval dungeon castle brick cobblestone chainmail gothic rusty bone worn dark cracked"),
    "urban": ("도시/SF", "asphalt concrete metal glass facade road pavement scifi sci-fi panel plate steel office skyscraper urban tarmac corrugated"),
    "sky": ("하늘/HDRI", "sky cloud sunset sunrise night dusk dawn clear overcast hdri skies"),
}
FEELS = {
    "새것": "new clean modern fresh smooth polished",
    "낡음": "old worn rusty rust weathered dirty damaged aged cracked grunge",
    "거침": "rough coarse rugged bumpy gritty",
    "유광": "glossy shiny polished glass wet reflective",
    "매트": "matte matt dull dry flat",
}

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.loads(r.read())

def classify(text: str, is_hdri: bool):
    words = set(text.lower().replace("&", " ").replace("/", " ").replace("_", " ").replace("-", " ").split())
    if is_hdri:
        return ["sky"]
    out = [k for k, (_, kw) in CATS.items() if k != "sky" and words & set(kw.split())]
    return out or ["other"]

def feels(text: str):
    words = set(text.lower().split())
    return [k for k, kw in FEELS.items() if words & set(kw.split())]

def polyhaven():
    items = []
    for t, kind in (("textures", "texture"), ("hdris", "hdri")):
        for aid, m in get(f"https://api.polyhaven.com/assets?t={t}").items():
            txt = " ".join(m.get("categories", []) + m.get("tags", []) + [m.get("name", "")] + [str(v) for v in (m.get("attributes") or {}).values()])
            cats = classify(txt, kind == "hdri")
            items.append({"id": f"ph:{aid}", "src": "polyhaven", "asset_id": aid, "kind": kind, "name": m.get("name", aid),
                          "cats": cats, "feel": feels(txt), "tags": m.get("tags", [])[:8],
                          "thumb": f"https://cdn.polyhaven.com/asset_img/thumbs/{aid}.png?width=256&height=256"})
    return items

def ambientcg():
    items, off = [], 0
    while True:
        d = get(f"https://ambientcg.com/api/v2/full_json?type=Material,HDRI&limit=200&offset={off}&include=tagData,previewData")
        for a in d.get("foundAssets", []):
            aid = a["assetId"]; kind = "hdri" if a.get("dataType") == "HDRI" else "texture"
            tags = a.get("tags", [])
            txt = " ".join(tags + [a.get("displayCategory") or "", aid])
            pv = a.get("previewImage", {})
            th = pv.get("256-JPG-242424") or pv.get("256-PNG") or next(iter(pv.values()), "")
            items.append({"id": f"acg:{aid}", "src": "ambientcg", "asset_id": aid, "kind": kind, "name": aid,
                          "cats": classify(txt, kind == "hdri"), "feel": feels(txt), "tags": tags[:8], "thumb": th})
        off += 200
        if off >= d.get("numberOfResults", 0) or not d.get("foundAssets"):
            break
    return items

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--no-board", action="store_true")
    a = ap.parse_args()
    items = polyhaven() + ambientcg()
    cats = {k: v[0] for k, v in CATS.items()}; cats["other"] = "기타"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"categories": cats, "count": len(items), "items": items}, ensure_ascii=False), encoding="utf-8")
    print(f"catalog {len(items)} -> {OUT}")
    if not a.no_board and BOARD_TPL.exists():
        BOARD_OUT.parent.mkdir(parents=True, exist_ok=True)
        data = OUT.read_text(encoding="utf-8").replace("</", "<\\/")
        BOARD_OUT.write_text(BOARD_TPL.read_text(encoding="utf-8").replace("/*__CATALOG__*/null", data), encoding="utf-8")
        print(f"board -> {BOARD_OUT}")

if __name__ == "__main__":
    sys.exit(main())
