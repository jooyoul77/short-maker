"""다크 판타지 CC0 2K PBR 팩 수집기. 파일은 로컬 전용, manifest.json 만 git 기록.
사용: python tools/fetch_dark_fantasy_pbr.py
"""
import hashlib, json, sys, urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "assets" / "cc0_dark_fantasy_pbr"
PH = "https://api.polyhaven.com/files/"
# 슬롯 -> (출처, 에셋ID)
SLOTS = {
    "rusted_iron": ("polyhaven", "metal_grate_rusty"),
    "cracked_stone": ("polyhaven", "rock_boulder_cracked"),
    "worn_leather": ("polyhaven", "brown_leather"),
    "dark_ground": ("polyhaven", "burned_ground_01"),
    "charred_wood": ("polyhaven", "dark_wood"),
}
MAPS = {"Diffuse": "albedo", "nor_gl": "normal_gl", "Rough": "roughness", "arm": "arm"}
UA = {"User-Agent": "dark-fantasy-pack/1.0"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {"license": "CC0-1.0", "resolution": "2k", "assets": {}}
    for slot, (src, aid) in SLOTS.items():
        files = json.loads(get(PH + aid))
        entry = {"source": src, "id": aid, "page": f"https://polyhaven.com/a/{aid}", "files": {}}
        (OUT / slot).mkdir(exist_ok=True)
        for key, name in MAPS.items():
            try:
                u = files[key]["2k"]["jpg"]["url"]
            except KeyError:
                continue
            data = get(u)
            dst = OUT / slot / f"{name}_2k.jpg"
            dst.write_bytes(data)
            entry["files"][name] = {"path": f"{slot}/{dst.name}", "url": u,
                                    "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
            print(slot, name, len(data))
        manifest["assets"][slot] = entry
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
