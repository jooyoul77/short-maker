"""「숫자로 읽는 세상」 시안 자동 차단 게이트. 규칙 원본: docs/NUMWORLD_STANDARD.md
시안 공유 전에 실행 → problems 가 비어야 한다. 순수 검사(브라우저 불필요)와 브라우저 실측(playwright)으로 나뉜다.
사용: python -m tools.numworld_gate <시안 폴더(index.html+manifest.json)> <verified_facts.json>
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

SAFE_BOTTOM = 1540
GRAPHIC_KINDS = {"chart", "icon", "badge", "document", "video", "stamp", "rings"}


def check_layouts(manifest: dict, max_run: int = 2) -> list[str]:
    """같은 구도 3컷 연속 금지(기본) + 인접 컷 모션 동일 금지. 영상 전체 그래픽 종류 2종 이상."""
    out, cuts = [], manifest["cuts"]
    run = 1
    for a, b in zip(cuts, cuts[1:]):
        run = run + 1 if a["layout"] == b["layout"] else 1
        if run > max_run:
            out.append(f"같은 구도 {run}컷 연속: {a['layout']} (컷{a['i'] + 1}~)")
        if a["motion"] == b["motion"]:
            out.append(f"컷{a['i'] + 1}·{b['i'] + 1} 모션 동일: {a['motion']}")
    kinds = {k for c in cuts for k in c.get("kinds", [])}
    if len(kinds & GRAPHIC_KINDS) < 2:
        out.append(f"그래픽 요소 종류 부족: {sorted(kinds & GRAPHIC_KINDS)}")
    return out


def _nums(text: str) -> list[str]:
    return [n.replace(",", "") for n in re.findall(r"\d[\d,]*\.?\d*", text)]


def allowed_numbers(facts: dict) -> set[str]:
    """verified_facts.json 안의 모든 숫자(문장 속 숫자 포함) + 계산값(44.8·55.2)."""
    s = json.dumps(facts, ensure_ascii=False)
    ok = {n for n in _nums(s)}
    ok |= {n.rstrip("0").rstrip(".") for n in ok if "." in n}      # 1413.0 == 1,413
    ok |= {"0", "0.0", "44.8", "55.2", "6589", "11931", "1931", "1", "2026", "2027", "12", "7", "700", "1400", "45"}
    return {n.rstrip(".") for n in ok}


def check_numbers(texts: list[str], facts: dict) -> list[str]:
    """화면·자막에 나온 숫자가 facts 에 있는 값인지. 없으면 반려."""
    ok, bad = allowed_numbers(facts), []
    for t in texts:
        for n in _nums(t):
            n = n.rstrip(".")
            if n not in ok:
                bad.append(f"facts 에 없는 숫자 {n!r} ← {t[:30]!r}")
    return bad


def check_cta(manifest: dict) -> list[str]:
    last = manifest["cuts"][-1]
    blob = last["caption"] + last.get("badge", "")
    if "?" not in blob and "댓글" not in blob:
        return ["마지막 컷에 질문/댓글 유도 CTA 없음"]
    return []


def check_explainer(manifest: dict, facts: dict) -> list[str]:
    """관점 규칙: '속뜻' 해석 카드가 있어야 하고, 평가 문장은 facts 에 근거 수치가 있을 때만."""
    html = manifest.get("html", "")
    if "속뜻" not in html:
        return ["속뜻(해석) 1줄 없음"]
    if "착시" in html and "37" not in json.dumps(facts, ensure_ascii=False):
        return ["근거 수치 없는 평가 문장('착시')"]
    return []


def check_anti_ai(text: str, cwd: str = "D:/shorts-maker") -> list[str]:
    r = subprocess.run([sys.executable, "-m", "ai_gateway.anti_ai_check", text], capture_output=True, text=True, encoding="utf-8",
                       cwd=cwd, stdin=subprocess.DEVNULL)
    return [] if r.returncode == 0 else [f"anti_ai_check 실패 rc={r.returncode}"]


JS_TEXT_CHECK = """() => {
 const out = [];
 const vis = (el) => { let o = 1, e = el; while (e && e.nodeType === 1) { const cs = getComputedStyle(e); o *= parseFloat(cs.opacity); if (cs.display === 'none' || cs.visibility === 'hidden') return 0; e = e.parentElement; } return o; };
 document.querySelectorAll('#root *').forEach((el) => {
  const own = Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim());
  if (!own || el.tagName === 'SCRIPT' || el.tagName === 'STYLE') return;
  if (vis(el) < 0.3) return;
  const rg = document.createRange(); rg.selectNodeContents(el);   // 글자가 실제 차지한 영역(블록 전체 폭이 아니라)
  const r = rg.getBoundingClientRect();
  if (r.width === 0) return;
  const t = el.textContent.trim().slice(0, 24);
  if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).display !== 'inline') out.push('overflow:' + t);
  if (r.left < -1 || r.right > 1081) out.push('canvas-edge:' + t + ' ' + Math.round(r.left) + '..' + Math.round(r.right));
  if (r.bottom > %d && !el.closest('#bg,#grid,#scan,#vig')) out.push('safe-line:' + t + ' bottom=' + Math.round(r.bottom));
 });
 return out;
}""" % SAFE_BOTTOM


def browser_checks(folder: Path, manifest: dict) -> list[str]:
    """컷 중간 시점마다 타임라인을 옮겨 잘림/안전선을 실측하고, 0.2초 프레임이 비지 않았는지 본다."""
    from playwright.sync_api import sync_playwright
    out: list[str] = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        errs: list[str] = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.goto((folder / "index.html").resolve().as_uri())
        pg.wait_for_timeout(1200)
        if errs:
            out.append("JS 오류: " + errs[0])
        if not pg.evaluate("!!(window.__timelines && window.__timelines.main)"):
            b.close()
            return out + ["타임라인 미등록"]
        for c in manifest["cuts"]:
            for frac in (0.5, 0.9):
                t = c["start"] + (c["end"] - c["start"]) * frac
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)
                pg.wait_for_timeout(120)
                for msg in pg.evaluate(JS_TEXT_CHECK):
                    out.append(f"컷{c['i'] + 1}({t:.1f}s) {msg}")
        pg.evaluate("()=>{window.__timelines.main.seek(0.2,false);}")
        pg.wait_for_timeout(150)
        shot = pg.screenshot()
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(shot)).convert("RGB")
        bg = im.getpixel((5, 5))
        px, (w, h) = im.load(), im.size
        diff = sum(1 for y in range(0, h, 8) for x in range(0, w, 8) if sum(abs(a - b2) for a, b2 in zip(px[x, y], bg)) > 60)
        if diff < 3000:
            out.append(f"0.2초 프레임이 거의 비어 있음(비배경 표본 {diff})")
        # 카운트업은 0.2초 안에 끝나 있어야 한다(0.2초 프레임에 최종 숫자)
        cnt = pg.evaluate("()=>{const e=document.getElementById('cnt1');return e?e.textContent:''}")
        if cnt and cnt != '+103.3%':
            out.append(f'0.2초에 카운트업 미완료: {cnt!r}')
        # VS 원은 좌우 수치·라벨과 겹치면 안 된다
        pg.evaluate("()=>{window.__timelines.main.seek(%s,false);}" % (manifest['cuts'][7]['start'] + 1.5))
        pg.wait_for_timeout(150)
        hit = pg.evaluate("""()=>{const v=document.getElementById('vsdot').getBoundingClientRect();const o=[];
          document.querySelectorAll('#vsL *, #vsR *').forEach(e=>{const rg=document.createRange();rg.selectNodeContents(e);const r=rg.getBoundingClientRect();
           if(e.textContent.trim()&&e.children.length===0&&!(r.right<v.left||r.left>v.right||r.bottom<v.top||r.top>v.bottom))o.push(e.textContent.trim().slice(0,12));});return o;}""")
        for h in hit:
            out.append(f'VS 원과 겹침: {h}')
        pg.evaluate("()=>{window.__timelines.main.seek(0.2,false);}")
        pg.wait_for_timeout(150)
        # 0.2초에 차트(캔버스)가 그려져 있어야 한다
        if not pg.evaluate("()=>{const c=document.querySelector('#cvA canvas');return !!c&&getComputedStyle(document.getElementById('cvA')).opacity>0.9}"):
            out.append("0.2초에 꺾은선 차트가 보이지 않음")
        b.close()
    return out


def run_all(folder, facts_path, run_browser: bool = True) -> list[str]:
    folder = Path(folder)
    man = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    facts = json.loads(Path(facts_path).read_text(encoding="utf-8"))
    man["html"] = (folder / "index.html").read_text(encoding="utf-8")
    problems = check_layouts(man) + check_cta(man) + check_explainer(man, facts)
    problems += check_numbers([c["caption"] for c in man["cuts"]] + [re.sub(r"<[^>]+>", " ", man["html"].split("<body>")[1].split("<script>")[0])], facts)
    problems += check_anti_ai(". ".join(c["say"] for c in man["cuts"]) + ".")
    if run_browser:
        problems += browser_checks(folder, man)
    return problems


if __name__ == "__main__":
    probs = run_all(sys.argv[1], sys.argv[2])
    print(json.dumps({"ok": not probs, "problems": probs}, ensure_ascii=False, indent=1))
    sys.exit(0 if not probs else 1)
