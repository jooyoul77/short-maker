"""Poly Haven CC0 3D 모델(.gltf+bin+텍스처)을 assets/cc0_models/<id>/ 에 받는다 (로그인·키 불필요, 100% CC0).
사용: python tools/fetch_ph_models.py Sofa_01 ArmChair_01 ... [--res 2k]
산출: assets/cc0_models/<id>/<id>_2k.gltf (+ bin, textures) 와 assets/cc0_models/SOURCES.json (출처·라이선스 기록)
"""
from __future__ import annotations
import json, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "assets" / "cc0_models"
UA = {"User-Agent": "asset-fetch/1.0"}


def _open(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180)


def fetch(aid: str, res: str = "2k") -> Path:
    files = json.load(_open(f"https://api.polyhaven.com/files/{aid}"))
    node = files["gltf"][res]["gltf"]
    d = DEST / aid
    d.mkdir(parents=True, exist_ok=True)
    todo = [(node["url"], d / Path(node["url"]).name)]
    for rel, inc in node.get("include", {}).items():
        todo.append((inc["url"], d / rel))
    for url, p in todo:
        if p.exists() and p.stat().st_size > 0:
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        with _open(url) as r:
            p.write_bytes(r.read())
    info = json.load(_open(f"https://api.polyhaven.com/info/{aid}"))
    src = DEST / "SOURCES.json"
    db = json.loads(src.read_text(encoding="utf-8")) if src.exists() else {}
    db[aid] = {"name": info.get("name"), "license": "CC0", "source": f"https://polyhaven.com/a/{aid}",
               "authors": list(info.get("authors", {}).keys()), "res": res}
    src.write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding="utf-8")
    g = d / Path(node["url"]).name
    print("ok", aid, g.relative_to(ROOT))
    return g


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    res = sys.argv[sys.argv.index("--res") + 1] if "--res" in sys.argv else "2k"
    a = [x for x in a if x != res]
    for i in a:
        fetch(i, res)
