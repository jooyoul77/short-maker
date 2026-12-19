"""리빙픽 미니어처/뉴스 스튜디오용 CC0 블렌더 소스 수집 (Poly Haven 모델·텍스처, ambientCG).
저장: D:\\shared_assets\\blender_sources\\{models,materials}  (기존 D:\\tools\\3d-studio\\assets 와 중복 제외)
사용: python scripts/blender_sources_fetch.py [--models 60] [--tex 14] [--acg 2]
"""
import argparse, json, os, sys, urllib.request, zipfile, io
from pathlib import Path

ROOT = Path(r"D:\shared_assets\blender_sources")
EXIST = Path(r"D:\tools\3d-studio\assets")
UA = {"User-Agent": "shorts-maker-asset-fetch/1.0"}
MODEL_CATS = {"furniture", "decorative", "seating", "table", "shelves", "lighting", "appliances",
              "dishes", "vases", "books", "bed", "potted plants", "food", "office", "wall decoration", "flowers"}
TEX_CATS = {"wood", "floor", "fabric", "plaster", "wall", "tiles", "brick"}
ACG_Q = ["WoodFloor", "Wood", "Fabric", "Plaster", "Tiles", "Carpet", "Leather", "Bricks"]
MAX_BYTES = 1_500_000_000


def get(url, timeout=60):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def gj(url):
    return json.loads(get(url))


def save(url, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return dest.stat().st_size
    data = get(url, 180)
    dest.write_bytes(data)
    return len(data)


def existing_names():
    s = set()
    if EXIST.exists():
        for p in EXIST.rglob("*"):
            s.add(p.name.lower())
    return s


def models(n, ex, rows, budget):
    d = gj("https://api.polyhaven.com/assets?t=models")
    pick = [(k, v) for k, v in d.items() if MODEL_CATS & set(v["categories"]) and not any(c.startswith("collection") and False for c in v["categories"])]
    pick.sort(key=lambda kv: -kv[1].get("download_count", 0))
    done = 0
    for aid, v in pick:
        if done >= n or budget[0] > MAX_BYTES:
            break
        if any(aid.lower() in e for e in ex):
            continue
        try:
            f = gj(f"https://api.polyhaven.com/files/{aid}")["blend"]["1k"]["blend"]
            base = ROOT / "models" / aid
            size = save(f["url"], base / f"{aid}_1k.blend")
            for rel, inc in f.get("include", {}).items():
                size += save(inc["url"], base / rel)
        except Exception as e:  # noqa
            print("skip", aid, e); continue
        budget[0] += size; done += 1
        cat = [c for c in v["categories"] if c in MODEL_CATS][0]
        rows.append(("model", "Poly Haven", aid, v["name"], cat, "CC0", f"models/{aid}", size))
        print("model", aid, size)


def phtex(n, ex, rows, budget):
    d = gj("https://api.polyhaven.com/assets?t=textures")
    pick = [(k, v) for k, v in d.items() if TEX_CATS & set(v["categories"])]
    pick.sort(key=lambda kv: -kv[1].get("download_count", 0))
    done = 0
    for aid, v in pick:
        if done >= n or budget[0] > MAX_BYTES:
            break
        if any(aid.lower() in e for e in ex):
            continue
        try:
            files = gj(f"https://api.polyhaven.com/files/{aid}")
            size = 0
            for m in ("Diffuse", "nor_gl", "Rough", "arm"):
                if m in files and "1k" in files[m]:
                    u = files[m]["1k"]["jpg"]["url"]
                    size += save(u, ROOT / "materials" / f"ph_{aid}_1K" / Path(u).name)
        except Exception as e:  # noqa
            print("skip", aid, e); continue
        budget[0] += size; done += 1
        rows.append(("texture", "Poly Haven", aid, v["name"], "/".join(sorted(TEX_CATS & set(v["categories"]))), "CC0", f"materials/ph_{aid}_1K", size))
        print("tex", aid, size)


def acg(per, ex, rows, budget):
    for q in ACG_Q:
        try:
            r = gj(f"https://ambientcg.com/api/v2/full_json?type=Material&q={q}&sort=Popular&limit=8&include=downloadData")
        except Exception as e:  # noqa
            print("skip", q, e); continue
        got = 0
        for a in r.get("foundAssets", []):
            aid = a["assetId"]
            if got >= per or budget[0] > MAX_BYTES:
                break
            if any(aid.lower() in e for e in ex) or not aid.lower().startswith(q.lower()[:4]):
                continue
            try:
                dl = a["downloadFolders"]["default"]["downloadFiletypeCategories"]["zip"]["downloads"]
                u = next(x["fullDownloadPath"] for x in dl if x["attribute"] == "1K-JPG")
                data = get(u, 180)
                out = ROOT / "materials" / f"acg_{aid}_1K"
                out.mkdir(parents=True, exist_ok=True)
                zipfile.ZipFile(io.BytesIO(data)).extractall(out)
            except Exception as e:  # noqa
                print("skip", aid, e); continue
            budget[0] += len(data); got += 1
            rows.append(("texture", "ambientCG", aid, a.get("displayName", aid), q, "CC0", f"materials/acg_{aid}_1K", len(data)))
            print("acg", aid, len(data))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", type=int, default=60)
    ap.add_argument("--tex", type=int, default=14)
    ap.add_argument("--acg", type=int, default=2)
    a = ap.parse_args()
    ex = existing_names(); rows = []; budget = [0]
    models(a.models, ex, rows, budget); phtex(a.tex, ex, rows, budget); acg(a.acg, ex, rows, budget)
    (ROOT).mkdir(parents=True, exist_ok=True)
    (ROOT / "manifest.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("total", len(rows), budget[0])


if __name__ == "__main__":
    main()
