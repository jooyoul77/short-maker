"""오픈소스 예제 갤러리 메타 생성기: python tools/build_oss_catalog_meta.py [--llm]
저장소 내 실제 예제(이미지·GIF·영상·HTML 데모)를 제품(product_group)별로 스캔해
Test/all_oss_examples/catalog_meta.json + index.html(갤러리) 생성. Prod 무수정, 렌더 0회.
--llm: ollama(qwen3:14b)로 제품별 summary_ko 보강(실패 시 README 첫 줄 사용).
shortcut: 라이선스는 LICENSE 파일 첫 줄 스니핑, 정확한 SPDX 판정은 아님."""
import json, os, re, sys, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "Test", "all_oss_examples")
SKIP = {"node_modules", ".git", "venv", ".venv", "__pycache__", "models", "dl", "hdri"}
IMG = {".png", ".jpg", ".jpeg", ".webp", ".gif"}; VID = {".mp4", ".webm"}; HTM = {".html"}
# (제품 그룹 기준 루트, 하위폴더를 그룹으로 쓸지)
ROOTS = [("Test/design_engines", 1), ("Test/docu_tools", 1), ("Test/depth_pilot", 0),
         ("Test/blender_lab_v2", 0), ("Test/treegen", 0), ("Test/living_layers_v1", 0),
         ("Test/style_atlas_50", 0), ("Test/style_atlas_v1", 0), ("Test/mapcast_out", 0),
         ("Test/broadcast_modules", 0), ("assets/variant_charts_samples", 0), ("assets/studio_kit", 0)]
_DONE = {os.path.basename(r) for r, _ in ROOTS}
for _d in sorted(os.listdir(os.path.join(ROOT, "Test"))):
    if _d not in _DONE and _d != "all_oss_examples" and os.path.isdir(os.path.join(ROOT, "Test", _d)):
        ROOTS.append(("Test/" + _d, 0))   # 전수: 나머지 Test/* 전부
ROOTS += [("tools", 0), ("studio", 0), ("blender_kit", 0)]
SKIP |= {"all_oss_examples", "thumbs", "dist", "build", "site-packages", "queue", "chrome_youtube_profile", "out", "rendered"}
INV = "docs/reports/news_tech_inventory_20261226.md"
COMP = "studio/fusion/remotion/src/components/"
MIN_IMG = 4000  # 아이콘·더미 제외

def sniff(d, names, n=1):
    for f in names:
        for cand in os.listdir(d) if os.path.isdir(d) else []:
            if cand.lower().startswith(f.lower()):
                try:
                    t = open(os.path.join(d, cand), encoding="utf-8", errors="ignore").read(600)
                    return t
                except OSError: pass
    return ""

def group_info(gdir):
    lic = sniff(gdir, ["LICENSE", "LICENCE", "COPYING"])
    l = next((x for x in ("MIT", "Apache", "BSD", "GPL", "ISC", "CC0", "Creative Commons") if x.lower() in lic.lower()), "미확인")
    rd = sniff(gdir, ["README"])
    line = next((s.strip(" #>*-") for s in rd.splitlines() if len(s.strip(" #>*-")) > 8 and not s.startswith(("![", "<", "["))), "")
    return l, line[:120]

def _ollama_up():
    try: urllib.request.urlopen("http://localhost:11434/api/tags", timeout=3); return True
    except Exception: return False

def llm_summary(name, hint, timeout=25):
    """1건 요약. 실패 시 "" (호출측이 폴더/README fallback)."""
    if len(hint) < 12: return ""   # 힌트 없으면 환각 방지로 LLM 생략
    try:
        body = json.dumps({"model": "qwen3:14b", "stream": False, "think": False, "keep_alive": "10m",
            "prompt": f"제품 '{name}' 설명 힌트: {hint}\n한국어 한 문장(40자 이내)으로 무엇을 하는 도구인지만 써라."}).encode()
        r = urllib.request.urlopen(urllib.request.Request("http://localhost:11434/api/generate", body), timeout=timeout)
        lines = [x.strip() for x in json.loads(r.read())["response"].splitlines() if x.strip()]
        return lines[-1][:80] if lines else ""
    except Exception: return ""

def batch_summaries(gi, items, use_llm, budget=600):
    """그룹별 summary_ko. 캐시(llm_cache.json) → LLM(연속 3회 실패 시 중단, 총 budget초) → README 1줄 → 폴더명+유형 집계."""
    cache_p = os.path.join(OUT, "llm_cache.json")
    try: cache = json.load(open(cache_p, encoding="utf-8"))
    except Exception: cache = {}
    import time; t0, fails, up = time.time(), 0, use_llm and _ollama_up()
    stat = {"llm": 0, "cache": 0, "readme": 0, "folder": 0}
    out = {}
    for g in sorted({i["product_group"] for i in items}):
        hint = gi[g][1]; kc = {}
        for i in items:
            if i["product_group"] == g: kc[i["kind"]] = kc.get(i["kind"], 0) + 1
        kn = {"img": "이미지", "video": "영상", "html": "HTML 데모", "doc": "코드"}
        folder = f"{g.split('/')[-1]} 예제 모음 (" + ", ".join(f"{kn[k]} {v}" for k, v in sorted(kc.items())) + ")"
        key = g + "|" + hint
        if key in cache and cache[key]: out[g] = cache[key]; stat["cache"] += 1; continue
        text = ""
        if up and len(hint) >= 12 and fails < 3 and time.time() - t0 < budget:
            text = llm_summary(g, hint)
            fails = 0 if text else fails + 1
            if text: cache[key] = text; stat["llm"] += 1
        if text: out[g] = text
        elif hint: out[g] = hint; stat["readme"] += 1
        else: out[g] = folder; stat["folder"] += 1
    json.dump(cache, open(cache_p, "w", encoding="utf-8"), ensure_ascii=False)
    print("summary sources:", stat, "(ollama %s)" % ("up" if up else "off/skip"))
    return out, stat

def main():
    use_llm = "--llm" in sys.argv
    items, groups, gi = [], {}, {}
    for root, split in ROOTS:
        rabs = os.path.join(ROOT, root)
        if not os.path.isdir(rabs): continue
        for dp, dn, fn in os.walk(rabs):
            dn[:] = sorted(d for d in dn if d not in SKIP)
            rel = os.path.relpath(dp, ROOT).replace("\\", "/")
            parts = os.path.relpath(dp, rabs).replace("\\", "/").split("/")
            sub = parts[0] if split and parts[0] != "." else ""
            gname = (os.path.basename(root) + ("/" + sub if sub else "")) if sub or not split else os.path.basename(root)
            gdir = os.path.join(rabs, sub) if sub else rabs
            for f in sorted(fn):
                e = os.path.splitext(f)[1].lower(); p = os.path.join(dp, f)
                if e in IMG: kind = "img"
                elif e in VID: kind = "video"
                elif e in HTM: kind = "html"
                else: continue
                sz = os.path.getsize(p)
                if kind == "img" and sz < MIN_IMG: continue
                if gname not in gi: gi[gname] = group_info(gdir)
                lic, hint = gi[gname]
                stem = os.path.splitext(f)[0]
                if stem.lower() in ("index", "main", "demo", "preview"): stem = os.path.basename(dp) + " " + stem
                items.append({"id": f"{len(items):05d}", "product_group": gname,
                    "tool_name": gname.split("/")[-1], "category": os.path.basename(root),
                    "example_title": re.sub(r"[_\-]+", " ", stem), "license": lic,
                    "source_path": rel, "demo_path": rel + "/" + f, "kind": kind,
                    "preview_img": (rel + "/" + f) if kind == "img" else (th if os.path.exists(os.path.join(ROOT, th := f"Test/all_oss_examples/thumbs/{len(items):05d}.jpg")) else ""),
                    "status": {"img": "실렌더 샘플", "video": "실렌더 영상", "html": "라이브 데모(썸네일)" if os.path.exists(os.path.join(ROOT, f"Test/all_oss_examples/thumbs/{len(items):05d}.jpg")) else "라이브 데모(빈 화면·단독 렌더 불가)"}[kind],
                    "size_kb": sz // 1024, "tags": [e.lstrip("."), kind],
                    "summary_ko": hint or f"{gname} 예제"})
    skipped = []   # [미포함·사유]
    sec = ""
    for ln in open(os.path.join(ROOT, INV), encoding="utf-8"):
        if ln.startswith("## "): sec = ln[3:].strip()
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        if not ln.startswith("|") or len(c) < 5 or c[0] == "분류" or set(c[0]) <= set("-"): continue
        paths = []
        for q in re.findall(r"`([^`]+)`", c[2]):
            q = q.strip()
            if q.startswith("..."): q = COMP + q.lstrip(".").lstrip("/")
            paths.append(q)
        ex = [q for q in paths if os.path.exists(os.path.join(ROOT, q.split("(")[0].strip()))]
        name = c[1].replace("**", "")[:80]; st = c[4].replace("**", "")
        if "미구현" in st or not ex:
            skipped.append({"name": name, "section": sec, "reason": "미구현·파일 없음(설계서만)" if "미구현" in st else "경로 일부 확인 불가: " + c[2][:80]})
        items.append({"id": f"{len(items):05d}", "product_group": "인벤토리68/" + sec.strip(),
            "tool_name": name, "category": "news_tech_inventory", "example_title": name, "license": "자체 코드(저장소 내)",
            "source_path": ex[0] if ex else (paths[0] if paths else ""), "demo_path": ex[0] if ex else "",
            "kind": "doc", "preview_img": "", "status": "코드 존재 · " + st[:24] + " (렌더 재검증 안 함)", "size_kb": 0,
            "tags": ["inventory", c[0]], "summary_ko": c[3][:100] + " | 파일: " + ", ".join(paths)[:200]})
    for i in [i for i in items if i["kind"] == "html" and not i["preview_img"]]:
        skipped.append({"name": i["demo_path"], "section": i["product_group"], "reason": "HTML 썸네일 미촬영(라이브 열기만 가능)"})
    for g in sorted({i["product_group"] for i in items}):
        gi.setdefault(g, ("자체 코드" if g.startswith("인벤토리") else "미확인", ""))
    sums, stat = batch_summaries(gi, items, use_llm)
    for g in sorted({i["product_group"] for i in items}):
        groups[g] = {"license": gi[g][0], "summary_ko": sums[g]}
    meta = {"summary_stat": stat, "groups": groups, "count": len(items), "items": items, "skipped": skipped, "skipped_rules": "아이콘·더미(4KB 미만 이미지), node_modules/.venv/models/dl/hdri/out/rendered 등 빌드·모델 폴더, png·jpg·gif·mp4·webm·html 이외 형식(.blend·.glb·.wav·.py 등 코드 자체)은 개별 카드로 넣지 않음"}
    json.dump(meta, open(os.path.join(OUT, "catalog_meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
    open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(
        VIEWER.replace("__DATA__", json.dumps(meta, ensure_ascii=False)))
    print(f"groups={len(groups)} items={len(items)} -> {OUT}")

VIEWER = r"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>오픈소스 예제 갤러리</title>
<style>*{box-sizing:border-box;margin:0;padding:0}body{background:#0b0f17;color:#e8eaf0;font:13px 'Malgun Gothic',sans-serif}
header{position:sticky;top:0;z-index:20;background:#0b0f17f2;padding:10px 14px;border-bottom:1px solid #2a3040}
#tabs{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px}button,input,select{background:#1d2433;color:#e8eaf0;border:1px solid #38425a;border-radius:6px;padding:5px 9px;font:inherit}
button{cursor:pointer}button.on{background:#cc0000;border-color:#cc0000}input{width:260px}#gs{color:#9aa4b8;margin:6px 0 0}
#grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px;padding:14px}
.c{background:#141a26;border:1px solid #262e40;border-radius:8px;overflow:hidden;display:flex;flex-direction:column}
.th{height:200px;background:#05070b;display:flex;align-items:center;justify-content:center;cursor:zoom-in;position:relative}
.th img,.th video,.th iframe{max-width:100%;max-height:100%;border:0}.th iframe{width:100%;height:100%}
#ov{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:10px;padding:14px 14px 0}.oc{background:#141a26;border:1px solid #262e40;border-radius:8px;display:flex;gap:8px;padding:8px;cursor:pointer}.oc:hover{border-color:#cc0000}.oc img{width:64px;height:90px;object-fit:cover;background:#05070b;border-radius:4px}.oc .ph{width:64px;height:90px;background:#05070b;color:#667;font-size:10px;display:flex;align-items:center;text-align:center;border-radius:4px}.oc b{font-size:12px;color:#fff;word-break:break-all}.oc div{font-size:11px;line-height:1.4;color:#9aa4b8}.live{color:#ffd23f;font-weight:700}.lv{width:100%;height:100%;overflow:hidden;position:relative;pointer-events:none}.lv iframe{width:1080px;height:1920px;border:0;background:#fff;transform:scale(.104);transform-origin:0 0;position:absolute;left:calc(50% - 56px);top:0}.m{padding:7px 9px;font-size:11px;line-height:1.4}.m b{display:block;font-size:12px;color:#fff;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.m .s{color:#8fa0bd;word-break:break-all}.bd{display:inline-block;border-radius:3px;padding:1px 5px;margin:2px 3px 0 0;background:#2a3550;color:#cfe}.bd.ok{background:#14532d}.bd.un{background:#5a3a10;color:#ffd9a0}
#md{position:fixed;inset:0;background:#000d;display:none;align-items:center;justify-content:center;z-index:50}#md.show{display:flex}#md img,#md video{max-width:94vw;max-height:94vh}#md iframe{width:90vw;height:90vh;background:#fff;border:0}</style></head><body>
<header><div id="tabs"></div><input id="q" placeholder="검색: 이름·예제·경로·태그"> <label style="color:#9aa4b8"><input type="checkbox" id="nb" style="width:auto"> 미리보기 있는 것만</label> <select id="k"><option value="">전체 유형</option><option value="img">이미지</option><option value="video">영상</option><option value="html">HTML 데모</option><option value="doc">코드/부품</option></select><div id="gs"></div></header>
<div id="ov"></div><div id="grid"></div><details open style="margin:14px;background:#141a26;padding:10px;border-radius:8px"><summary><b>[미포함·사유] <span id="sn"></span></b></summary><p id="sr" style="color:#9aa4b8;margin:6px 0"></p><div id="sk" style="max-height:300px;overflow:auto;font-size:11px"></div></details><div id="md" onclick="this.classList.remove('show');this.innerHTML=''"></div>
<script>const D=__DATA__;let G="";const $=s=>document.querySelector(s),U=p=>'../../'+encodeURI(p);
const gs=Object.keys(D.groups);const cnt=g=>D.items.filter(i=>!g||i.product_group==g).length;
function tabs(){$('#tabs').innerHTML=['',...gs].map(g=>`<button class="${g==G?'on':''}" onclick="G='${g}';tabs();draw()">${g||'전체'} (${cnt(g)})</button>`).join('')}
function th(i){const u=U(i.demo_path);if(i.kind=='doc')return`<div style="padding:10px;color:#9fb;font-size:11px">📦 코드/부품 항목<br>${i.summary_ko}</div>`;if(i.kind=='img')return`<img loading="lazy" src="${u}">`;if(i.kind=='video')return`<video preload="metadata" muted loop onmouseenter="this.play()" onmouseleave="this.pause()" src="${u}#t=0.5"></video>`;return i.preview_img?`<img loading="lazy" src="${U(i.preview_img)}">`:`<span class="live">▶ 라이브 데모 열기</span>`}
function ov(){const KN={img:'이미지',video:'영상',html:'HTML',doc:'코드'};$('#ov').style.display=G?'none':'grid';$('#ov').innerHTML=gs.map(g=>{const L=D.items.filter(i=>i.product_group==g);const c={};L.forEach(i=>c[i.kind]=(c[i.kind]||0)+1);const r=L.filter(i=>i.preview_img&&(i.kind=='img'||i.kind=='html'||i.kind=='video')).sort((a,b)=>(a.kind!='img')-(b.kind!='img')||b.size_kb-a.size_kb)[0];const nb=L.filter(i=>i.kind=='html'&&!i.preview_img).length;return`<div class="oc" onclick="G='${g}';tabs();draw()">${r?`<img loading="lazy" src="${U(r.preview_img)}">`:'<div class="ph">미리보기 없음(원본 없음)</div>'}<div><b>${g}</b><br>예제 ${L.length}개 · ${Object.keys(c).map(k=>KN[k]+' '+c[k]).join(' · ')}${nb?` · 빈 화면 ${nb}`:''}<br>${D.groups[g].summary_ko}</div></div>`}).join('')}
var draw=function(){ov();const q=$('#q').value.toLowerCase(),k=$('#k').value;const L=D.items.filter(i=>(!G||i.product_group==G)&&(!k||i.kind==k)&&(!$('#nb').checked||i.preview_img||i.kind=='img'||i.kind=='video')&&(!q||(i.product_group+i.example_title+i.demo_path+i.tags.join(' ')).toLowerCase().includes(q)));
$('#gs').textContent=(G?G+' — '+D.groups[G].summary_ko+' · 라이선스 '+D.groups[G].license+' · ':'')+L.length+'개 예제';
$('#grid').innerHTML=L.map(i=>`<div class="c"><div class="th" data-i="${i.id}" onclick="zoom('${i.id}')">${th(i)}</div><div class="m"><b title="${i.example_title}">${i.example_title}</b><div>${i.product_group}</div><span class="bd ${i.kind=='html'?'un':'ok'}">${i.status}</span><span class="bd">${i.license}</span><span class="bd">${i.size_kb}KB</span><div class="s">${i.demo_path}</div></div></div>`).join('')}
function zoom(id){const i=D.items.find(x=>x.id==id),u=U(i.demo_path);$('#md').innerHTML=i.kind=='img'?`<img src="${u}">`:i.kind=='video'?`<video src="${u}" controls autoplay loop></video>`:`<iframe src="${u}"></iframe>`;$('#md').classList.add('show')}
const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){const f=e.target;f.src=f.dataset.src;io.unobserve(f)}}),{rootMargin:'300px'});const _d=draw;draw=function(){_d();document.querySelectorAll('iframe[data-src]').forEach(f=>io.observe(f))};
$('#q').oninput=draw;$('#k').onchange=draw;$('#nb').onchange=draw;tabs();draw();$('#sn').textContent=D.skipped.length+'건';$('#sr').textContent='제외 규칙: '+D.skipped_rules;$('#sk').innerHTML=D.skipped.map(x=>`<div>• ${x.name} <i>(${x.section})</i> — ${x.reason}</div>`).join('');</script></body></html>"""
if __name__ == "__main__": main()
