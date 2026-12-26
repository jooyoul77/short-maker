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

def llm_summary(name, hint):
    try:
        body = json.dumps({"model": "qwen3:14b", "stream": False, "think": False,
            "prompt": f"제품 '{name}' 설명 힌트: {hint}\n한국어 한 문장(40자 이내)으로 무엇을 하는 도구인지만 써라."}).encode()
        r = urllib.request.urlopen(urllib.request.Request("http://localhost:11434/api/generate", body), timeout=60)
        return json.loads(r.read())["response"].strip().splitlines()[-1][:80]
    except Exception: return ""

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
                    "status": {"img": "실렌더 샘플", "video": "실렌더 영상", "html": "라이브 데모(썸네일)" if os.path.exists(os.path.join(ROOT, f"Test/all_oss_examples/thumbs/{len(items):05d}.jpg")) else "라이브 데모(미검증)"}[kind],
                    "size_kb": sz // 1024, "tags": [e.lstrip("."), kind],
                    "summary_ko": hint or f"{gname} 예제"})
    for g in sorted({i["product_group"] for i in items}):
        groups[g] = {"license": gi[g][0], "summary_ko": (llm_summary(g, gi[g][1]) if use_llm else "") or gi[g][1] or g}
    meta = {"groups": groups, "count": len(items), "items": items}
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
.live{color:#ffd23f;font-weight:700}.lv{width:100%;height:100%;overflow:hidden;position:relative;pointer-events:none}.lv iframe{width:1080px;height:1920px;border:0;background:#fff;transform:scale(.104);transform-origin:0 0;position:absolute;left:calc(50% - 56px);top:0}.m{padding:7px 9px;font-size:11px;line-height:1.4}.m b{display:block;font-size:12px;color:#fff;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.m .s{color:#8fa0bd;word-break:break-all}.bd{display:inline-block;border-radius:3px;padding:1px 5px;margin:2px 3px 0 0;background:#2a3550;color:#cfe}.bd.ok{background:#14532d}.bd.un{background:#5a3a10;color:#ffd9a0}
#md{position:fixed;inset:0;background:#000d;display:none;align-items:center;justify-content:center;z-index:50}#md.show{display:flex}#md img,#md video{max-width:94vw;max-height:94vh}#md iframe{width:90vw;height:90vh;background:#fff;border:0}</style></head><body>
<header><div id="tabs"></div><input id="q" placeholder="검색: 이름·예제·경로·태그"> <select id="k"><option value="">전체 유형</option><option value="img">이미지</option><option value="video">영상</option><option value="html">HTML 데모</option></select><div id="gs"></div></header>
<div id="grid"></div><div id="md" onclick="this.classList.remove('show');this.innerHTML=''"></div>
<script>const D=__DATA__;let G="";const $=s=>document.querySelector(s),U=p=>'../../'+encodeURI(p);
const gs=Object.keys(D.groups);const cnt=g=>D.items.filter(i=>!g||i.product_group==g).length;
function tabs(){$('#tabs').innerHTML=['',...gs].map(g=>`<button class="${g==G?'on':''}" onclick="G='${g}';tabs();draw()">${g||'전체'} (${cnt(g)})</button>`).join('')}
function th(i){const u=U(i.demo_path);if(i.kind=='img')return`<img loading="lazy" src="${u}">`;if(i.kind=='video')return`<video preload="metadata" muted loop onmouseenter="this.play()" onmouseleave="this.pause()" src="${u}#t=0.5"></video>`;return i.preview_img?`<img loading="lazy" src="${U(i.preview_img)}">`:`<span class="live">▶ 라이브 데모 열기</span>`}
var draw=function(){const q=$('#q').value.toLowerCase(),k=$('#k').value;const L=D.items.filter(i=>(!G||i.product_group==G)&&(!k||i.kind==k)&&(!q||(i.product_group+i.example_title+i.demo_path+i.tags.join(' ')).toLowerCase().includes(q)));
$('#gs').textContent=(G?G+' — '+D.groups[G].summary_ko+' · 라이선스 '+D.groups[G].license+' · ':'')+L.length+'개 예제';
$('#grid').innerHTML=L.map(i=>`<div class="c"><div class="th" data-i="${i.id}" onclick="zoom('${i.id}')">${th(i)}</div><div class="m"><b title="${i.example_title}">${i.example_title}</b><div>${i.product_group}</div><span class="bd ${i.kind=='html'?'un':'ok'}">${i.status}</span><span class="bd">${i.license}</span><span class="bd">${i.size_kb}KB</span><div class="s">${i.demo_path}</div></div></div>`).join('')}
function zoom(id){const i=D.items.find(x=>x.id==id),u=U(i.demo_path);$('#md').innerHTML=i.kind=='img'?`<img src="${u}">`:i.kind=='video'?`<video src="${u}" controls autoplay loop></video>`:`<iframe src="${u}"></iframe>`;$('#md').classList.add('show')}
const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){const f=e.target;f.src=f.dataset.src;io.unobserve(f)}}),{rootMargin:'300px'});const _d=draw;draw=function(){_d();document.querySelectorAll('iframe[data-src]').forEach(f=>io.observe(f))};
$('#q').oninput=draw;$('#k').onchange=draw;tabs();draw();</script></body></html>"""
if __name__ == "__main__": main()
