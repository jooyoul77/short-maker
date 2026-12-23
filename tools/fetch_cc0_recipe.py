"""recipe.json 에 적힌 asset_id 만 2K PBR / HDRI 로 다운로드 -> assets/cc0_selected/ (로컬 전용, gitignore).
사용: python tools/fetch_cc0_recipe.py recipe.json [--dry-run]
"""
from __future__ import annotations
import argparse, json, sys, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "assets" / "cc0_selected"
UA = {"User-Agent": "cc0-fetch/1.0"}
PH_MAPS = ["Diffuse", "nor_gl", "Rough", "AO", "Displacement", "arm"]

def _get(url): return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120)
def _save(url, p: Path):
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists(): return
    with _get(url) as r: p.write_bytes(r.read())
    print("  ok", p.relative_to(ROOT))

def ph(aid, kind, dry):
    files = json.load(_get(f"https://api.polyhaven.com/files/{aid}"))
    d = DEST / "polyhaven" / aid
    if kind == "hdri":
        node = files["hdri"]["2k"]; f = node.get("hdr") or node.get("exr"); urls = [f["url"]]
    else:
        urls = []
        for m in PH_MAPS:
            n = files.get(m, {}).get("2k")
            if n:
                f = n.get("jpg") or n.get("png"); urls.append(f["url"])
    for u in urls:
        print(" ", u) if dry else _save(u, d / u.rsplit("/", 1)[1])

def acg(aid, kind, dry):
    u = f"https://ambientcg.com/get?file={aid}_" + ("2K-HDR.exr" if kind == "hdri" else "2K-JPG.zip")
    d = DEST / "ambientcg" / aid
    if dry: print(" ", u); return
    d.mkdir(parents=True, exist_ok=True)
    z = d / (aid + ".zip")
    with _get(u) as r: z.write_bytes(r.read())
    if zipfile.is_zipfile(z):
        with zipfile.ZipFile(z) as zf: zf.extractall(d)
        z.unlink()
    print("  ok", d.relative_to(ROOT))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("recipe"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    rec = json.loads(Path(a.recipe).read_text(encoding="utf-8"))
    seen = set()
    for slot, s in rec.get("slots", {}).items():
        for k in ("a", "b"):
            e = s.get(k)
            if not e or (e["source"], e["asset_id"]) in seen: continue
            seen.add((e["source"], e["asset_id"])); print(slot, k, e["source"], e["asset_id"])
            if e["source"] in ("polyhaven", "ambientcg"):
                (ph if e["source"] == "polyhaven" else acg)(e["asset_id"], e.get("kind", "texture"), a.dry_run)
            else:  # 사이트 API 없음 -> 자동 다운로드 대신 출처 페이지 안내(예의·약관 준수)
                print("  수동 다운로드 페이지:", e.get("url") or "(카탈로그 url 참조)", "| 라이선스:", e.get("lic", "확인필요"))
    print(f"{len(seen)}개 처리")

if __name__ == "__main__":
    sys.exit(main())
