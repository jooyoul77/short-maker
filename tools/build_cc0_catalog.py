"""CC0 카탈로그 인덱서: Poly Haven·ambientCG(API) + ShareTextures·3DTextures.me·CGBookcase·FreePBR(공개 sitemap, robots 준수)
메타데이터·썸네일 URL 만 수집(맵 다운로드 없음). 외부 참조 링크 카드(BlenderKit·Sketchfab·Fab·Textures.one·OpenGameArt)는 LINKS.
license: CC0 / CC-BY(표기 필요) / TERMS(계정·약관 확인). 보드 기본 필터는 CC0 만.
출력 docs/catalog/cc0_catalog.json, 스와치 보드 D:/shorts_preview/cc0_swatch_board/index.html
사용: python tools/build_cc0_catalog.py [--no-board]
"""
from __future__ import annotations
import argparse, json, re, sys, time, urllib.request, urllib.robotparser
from urllib.parse import urlparse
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

DELAY = 1.0  # 비API 사이트 요청 간격(초)
_ROBOTS = {}

def allowed(url):
    """robots.txt 허용 여부(캐시). 읽기 실패 시 허용으로 보지 않고 False."""
    u = urlparse(url); base = f"{u.scheme}://{u.netloc}"
    if base not in _ROBOTS:
        rp = urllib.robotparser.RobotFileParser()
        try:
            rp.parse(text(base + "/robots.txt").splitlines())
        except Exception:
            rp = None
        _ROBOTS[base] = rp
    rp = _ROBOTS[base]
    return bool(rp and rp.can_fetch(UA["User-Agent"], url))

def text(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read().decode("utf-8", "replace")

def polite(url):
    """robots 준수 + 요청 간격. 막히면 PermissionError."""
    if not allowed(url):
        raise PermissionError(f"robots.txt 차단/확인불가: {url}")
    time.sleep(DELAY)
    return text(url)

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

def _base(it):
    it.setdefault("lic", "CC0"); it.setdefault("url", ""); return it

def _mk(src, aid, name, url, thumb, lic="CC0", kind="texture"):
    txt = f"{name} {url}"
    return {"id": f"{src}:{aid}", "src": src, "asset_id": aid, "kind": kind, "name": name, "cats": classify(txt, False),
            "feel": feels(txt), "tags": [], "thumb": thumb, "lic": lic, "url": url}

def _sitemap_items(xml):
    for m in re.finditer(r"<url>(.*?)</url>", xml, re.S):
        loc = re.search(r"<loc>([^<]+)</loc>", m.group(1))
        img = re.findall(r"<image:loc>([^<]+)</image:loc>", m.group(1))
        if loc:
            yield loc.group(1).strip(), img

def sharetextures():
    items = []
    for url, imgs in _sitemap_items(polite("https://www.sharetextures.com/sitemap_assets.xml")):
        mm = re.match(r"https://www\.sharetextures\.com/textures/([^/]+)/([^/]+)$", url)
        if not mm or not imgs:
            continue
        cat, slug = mm.groups()
        it = _mk("sharetextures", slug, slug.replace("-", " ").title(), url, imgs[0])
        it["tags"] = [cat]; it["cats"] = classify(f"{cat} {slug}".replace("-", " "), False)
        items.append(it)
    return items

def threedtextures():
    items = []
    idx = polite("https://3dtextures.me/wp-sitemap.xml")
    for sm in re.findall(r"<loc>(https://3dtextures\.me/post-sitemap\d+\.xml)</loc>", idx):
        for url, imgs in _sitemap_items(polite(sm)):
            mm = re.match(r"https://3dtextures\.me/\d{4}/\d{2}/\d{2}/([^/]+)/$", url)
            if mm and imgs:
                slug = mm.group(1)
                items.append(_mk("3dtextures", slug, slug.replace("-", " ").title(), url, imgs[0]))
    return items

def cgbookcase():
    html = polite("https://cgbookcase.com/textures/")
    items, seen = [], set()
    for slug, nm in re.findall(r'<a href="/textures/([a-z0-9-]+)">([^<]+)</a>', html):
        if slug in seen:
            continue
        seen.add(slug)
        pas = "".join(w.capitalize() for w in slug.split("-"))
        th = f"https://cgbookcase.b-cdn.net/textures/thumbnails/{pas}_1K/{pas}_1K_BaseColor.png"
        items.append(_mk("cgbookcase", slug, nm, f"https://cgbookcase.com/textures/{slug}", th))
    return items

def freepbr():
    items = []  # 라이선스가 CC0 가 아님(무료·상업 이용 가능, 약관 확인) -> TERMS
    for url, imgs in _sitemap_items(polite("https://freepbr.com/product-sitemap.xml")):
        mm = re.match(r"https://freepbr\.com/product/([^/]+)/$", url)
        if mm and imgs:
            items.append(_mk("freepbr", mm.group(1), mm.group(1).replace("-", " ").title(), url, imgs[0], lic="TERMS"))
    return items

# 외부 참조 링크 카드(수집 없음). {q} = 검색어. lic 배지로 구분, 기본 숨김(CC0 아님).
LINKS = [
    {"src": "blenderkit", "name": "BlenderKit", "lic": "TERMS", "note": "무료 필터, 애드온/계정 필요",
     "url": "https://www.blenderkit.com/asset-gallery?query=category_subtree:material+is_free:true+{q}"},
    {"src": "sketchfab", "name": "Sketchfab (CC0)", "lic": "CC0", "note": "CC0 필터 검색, 개별 모델 라이선스 재확인",
     "url": "https://sketchfab.com/search?features=downloadable&licenses=7c23a1ba438d4306920229c12db8ae4b&q={q}&type=models"},
    {"src": "sketchfab", "name": "Sketchfab (CC-BY)", "lic": "CC-BY", "note": "저작자 표기 필수",
     "url": "https://sketchfab.com/search?features=downloadable&licenses=322a749bcfa841b29dff1e8a1bb74b0b&q={q}&type=models"},
    {"src": "fab", "name": "Fab / Quixel Megascans", "lic": "TERMS", "note": "무료 계정·Fab 라이선스 약관 확인 필요",
     "url": "https://www.fab.com/search?q={q}&is_free=1&listing_types=3d-model%2Ctexture"},
    {"src": "textures.one", "name": "3Dassets.one (Textures.one)", "lic": "TERMS", "note": "검색엔진, 항목별 라이선스 확인",
     "url": "https://3dassets.one/?q={q}"},
    {"src": "opengameart", "name": "OpenGameArt (CC0)", "lic": "CC0", "note": "robots Crawl-delay 10s 이므로 링크 카드만",
     "url": "https://opengameart.org/art-search-advanced?keys={q}&field_art_type_tid%5B%5D=10&field_art_licenses_tid%5B%5D=4"},
]

SOURCES = [("polyhaven", polyhaven), ("ambientcg", ambientcg), ("sharetextures", sharetextures),
           ("3dtextures", threedtextures), ("cgbookcase", cgbookcase), ("freepbr", freepbr)]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--no-board", action="store_true")
    ap.add_argument("--only", help="쉼표로 구분한 소스만 갱신(나머지는 기존 카탈로그 유지)")
    a = ap.parse_args()
    only = set(a.only.split(",")) if a.only else None
    old = json.loads(OUT.read_text(encoding="utf-8")).get("items", []) if OUT.exists() else []
    report, items = [], []
    for name, fn in SOURCES:
        if only and name not in only:
            keep = [x for x in old if x["src"] == name]; items += keep; report.append((name, len(keep), "기존 유지")); continue
        try:
            got = [_base(x) for x in fn()]; items += got; report.append((name, len(got), "OK"))
        except Exception as e:  # 막히면 우회하지 않고 기존 데이터 유지 + 링크 카드 대체
            keep = [x for x in old if x["src"] == name]; items += keep
            report.append((name, len(keep), f"실패→{'기존 유지' if keep else '링크카드 대체'}: {type(e).__name__} {e}"))
    cats = {k: v[0] for k, v in CATS.items()}; cats["other"] = "기타"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"categories": cats, "count": len(items), "items": items, "links": LINKS}, ensure_ascii=False), encoding="utf-8")
    print(f"catalog {len(items)} -> {OUT}")
    for n, c, st in report:
        print(f"  {n:14s} {c:5d}  {st}")
    if not a.no_board and BOARD_TPL.exists():
        BOARD_OUT.parent.mkdir(parents=True, exist_ok=True)
        data = OUT.read_text(encoding="utf-8").replace("</", "<\\/")
        BOARD_OUT.write_text(BOARD_TPL.read_text(encoding="utf-8").replace("/*__CATALOG__*/null", data), encoding="utf-8")
        print(f"board -> {BOARD_OUT}")

if __name__ == "__main__":
    sys.exit(main())
