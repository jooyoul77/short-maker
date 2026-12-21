"""UrBackup · Bareos+ReaR 오프라인 매뉴얼 생성 — 본문은 무료 모델(NVIDIA NIM 우선)이 쓰고, 이 스크립트는 HTML 틀만 담당한다."""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from studio import gemini_text as g  # noqa: E402

OUT = ROOT / "docs/manuals/urbackup_bareos_rear_manual.html"
CACHE = ROOT / "docs/manuals/.parts"
SPEC = (ROOT / "docs/specs/VM_BACKUP_AUTOMATION_SCENARIO.md").read_text(encoding="utf-8")

CHAPTERS = [
    ("overview", "개요·준비물·포트", "두 솔루션의 역할 비교, 준비물, 전체 포트 표(방향·프로토콜·용도), 폐쇄망 반입 파일 목록과 SHA256 확인법"),
    ("ub-install", "UrBackup 설치", "Windows 서버·클라이언트 오프라인 설치, 방화벽 명령, 관리자 계정, 백업 저장 경로"),
    ("ub-ops", "UrBackup 백업·복구", "파일·이미지 백업, 파일 복원, 복구 USB 로 이미지 베어메탈 복구 절차, 검증"),
    ("bareos-install", "Bareos 설치·설정", "오프라인 RPM 저장소(Rocky/AlmaLinux 9), PostgreSQL, Director/SD/FD, bareos-webui, 클라이언트·FileSet·Job 등록"),
    ("bareos-backup", "Bareos 백업·파일 복원", "bconsole 로 Full/Incremental 실행, 상태 확인, restore 절차"),
    ("rear", "ReaR 베어메탈 복구 5단계", "/etc/rear/local.conf 예시, 1) rear mkrescue 2) 백업 확인 3) 복구 ISO 부팅 4) rear recover 5) 재부팅·검증. 반드시 5단계를 번호 제목으로"),
    ("trouble", "트러블슈팅", "증상·원인·확인 명령·해결 표. 두 솔루션과 ReaR 부팅 실패 포함"),
    ("checklist", "체크리스트", "설치 전, 설치 후, 일일 백업 점검, 분기 복구 훈련 체크리스트. 각 항목은 '- [ ] ' 로 시작"),
]

RULES = """너는 사내 보안망(인터넷 차단) 관리자용 매뉴얼을 쓰는 한국어 기술 문서 작성자다.
규칙: 평어체 '~합니다'. 번역투 금지. 마크다운만 출력(머리말·인사 금지). 소제목은 ### , 명령·설정은 ``` 코드블록, 표는 | 마크다운 표.
확실하지 않은 옵션·패키지명·변수명은 지어내지 말고 '(설치 버전 문서로 확인)' 을 붙인다. 파괴적 명령 앞에는 '주의:' 를 쓴다.
아래 설계서는 실제로 실행해 본 결과가 아닌 계획서다. 참고만 하라."""


def ask(title: str, scope: str) -> tuple[str, str]:
    prompt = f"{RULES}\n\n[설계서]\n{SPEC}\n\n[작성할 장] {title}\n[다룰 내용] {scope}\n이 장만 작성한다."
    cfg = {"maxOutputTokens": 16000, "temperature": 0.2}
    g.NVIDIA_TIMEOUT = 300   # 긴 장은 기본 90초로 부족하다
    key = g.fallback_key("NVIDIA_API_KEY")
    errs = []
    for _ in range(3):
        if key:
            for model in g.fallback_models(g.NVIDIA_MODELS, "NVIDIA_MODELS"):
                text, err = g._openai_chat(g.NVIDIA_API, key, "/no_think\n" + prompt, model, cfg, None)
                print(f"  nvidia {model}: {len(text or '')}자 {err or ''}", flush=True)
                if text and not err:
                    return text, model
        r = g._generate_chain(prompt, config=cfg)
        print(f"  chain {r.get('provider')}: {len(r.get('text') or '')}자 {r.get('error') or ''}", flush=True)
        if r.get("text") and not r.get("error"):
            return r["text"], f"{r.get('provider')}:{r.get('model')}"
        errs.append(r.get("error"))
    raise SystemExit(f"{title}: 생성 실패 {errs}")


def inline(s: str) -> str:
    s = html.escape(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)


def md(text: str) -> str:
    out, lines, i, lst = [], text.replace("\r", "").split("\n"), 0, None

    def close():
        nonlocal lst
        if lst:
            out.append(f"</{lst}>")
            lst = None

    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("```"):
            close()
            code, i = [], i + 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            pad = min((len(c) - len(c.lstrip()) for c in code if c.strip()), default=0)
            body = html.escape("\n".join(c[pad:] for c in code))
            out.append(f'<div class="cmd"><button type="button">복사</button><pre><code>{body}</code></pre></div>')
        elif s.startswith("|"):
            close()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            i -= 1
            tr = "".join("<tr>" + "".join(f"<{'th' if n == 0 else 'td'}>{inline(c)}</{'th' if n == 0 else 'td'}>" for c in row) + "</tr>"
                         for n, row in enumerate(rows))
            out.append(f'<div class="tbl"><table>{tr}</table></div>')
        elif m := re.match(r"(#{1,6})\s+(.*)", s):
            close()
            level = 3 if len(m[1]) <= 3 else 4
            out.append(f"<h{level}>{inline(m[2])}</h{level}>")
        elif m := re.match(r"(?:([-*])|(\d+)\.)\s+(.*)", s):
            tag = "ul" if m[1] else "ol"
            if lst != tag:
                close()
                out.append(f"<{tag}>" if tag == "ul" else f'<ol start="{m[2]}">')
                lst = tag
            box = re.match(r"\[[ xX]\]\s*(.*)", m[3])
            out.append(f'<li class="chk"><label><input type="checkbox"> {inline(box[1])}</label></li>' if box else f"<li>{inline(m[3])}</li>")
        elif s and s != "---":
            close()
            out.append(f"<p>{inline(s)}</p>")
        else:
            close()
        i += 1
    close()
    return "\n".join(out)


CSS = """body{margin:0;font:16px/1.65 'Malgun Gothic',system-ui,sans-serif;color:#1d232b;background:#fff}
nav{position:fixed;top:0;bottom:0;left:0;width:250px;overflow:auto;background:#f3f5f8;padding:16px;box-sizing:border-box}
nav a{display:block;padding:5px 0;color:#1d4f91;text-decoration:none}#q{width:100%;box-sizing:border-box;padding:8px}
main{margin-left:250px;padding:24px 32px;max-width:900px}h2{border-bottom:2px solid #1d4f91;margin-top:40px}
.cmd{position:relative}.cmd button{position:absolute;right:6px;top:6px}pre{background:#111821;color:#e6edf3;padding:36px 14px 14px;overflow:auto;border-radius:6px}
.tbl{overflow:auto}table{border-collapse:collapse}td,th{border:1px solid #c7ced8;padding:6px 10px;text-align:left}th{background:#eef2f7}
.chk{list-style:none}.warn{background:#fff4d6;border:1px solid #e0b64a;padding:12px;border-radius:6px}.meta{color:#667;font-size:13px}.hide{display:none}
@media(max-width:800px){nav{position:static;width:auto}main{margin:0;padding:16px}}
@media print{nav,button{display:none}main{margin:0;max-width:none;padding:0}pre{background:#fff;color:#000;border:1px solid #999;padding:10px;white-space:pre-wrap;word-break:break-all}h2{break-after:avoid}table,tr{break-inside:avoid}.hide{display:block}}"""

JS = """document.querySelectorAll('.cmd button').forEach(b=>b.onclick=()=>{const t=b.parentNode.querySelector('code').textContent;
const done=()=>{b.textContent='복사됨';setTimeout(()=>b.textContent='복사',1200)};
const old=()=>{const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();const ok=document.execCommand('copy');a.remove();ok?done():b.textContent='복사 실패'};
navigator.clipboard?navigator.clipboard.writeText(t).then(done,old):old()});
document.getElementById('q').oninput=e=>{const q=e.target.value.trim().toLowerCase();let n=0;
document.querySelectorAll('section').forEach(s=>{const hit=!q||s.textContent.toLowerCase().includes(q);s.classList.toggle('hide',!hit);
document.querySelector('nav a[href="#'+s.id+'"]').classList.toggle('hide',!hit);if(hit)n++});
document.getElementById('none').classList.toggle('hide',n>0)};"""


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    nav, body, used = [], [], []
    for cid, title, scope in CHAPTERS:
        part = CACHE / f"{cid}.md"
        print(title, flush=True)
        if part.exists():
            model, text = part.read_text(encoding="utf-8").split("\n", 1)
        else:
            text, model = ask(title, scope)
            part.write_text(f"{model}\n{text}", encoding="utf-8")
        used.append(model)
        nav.append(f'<a href="#{cid}">{title}</a>')
        body.append(f'<section id="{cid}"><h2>{title}</h2><p class="meta">작성 모델: {html.escape(model)}</p>{md(text)}</section>')
    page = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>UrBackup · Bareos+ReaR 설치·복구 매뉴얼</title><style>{CSS}</style></head><body>
<nav><input id="q" type="search" placeholder="검색" aria-label="검색">{''.join(nav)}<p><button type="button" onclick="print()">인쇄</button></p></nav>
<main><h1>UrBackup · Bareos+ReaR 설치·복구 매뉴얼</h1>
<p class="warn"><strong>미검증 초안입니다.</strong> 무료 AI 모델이 설계서를 바탕으로 작성했고, 실제 VM 설치·복구로 확인하지 않았습니다. 운영 장비에 적용하기 전에 설치한 버전의 공식 문서와 대조하고 시험 장비에서 먼저 실행하십시오.</p>
<p id="none" class="hide">검색 결과가 없습니다.</p>
{''.join(body)}</main><script>{JS}</script></body></html>"""
    OUT.write_text(page, encoding="utf-8")
    ext = re.findall(r'(?:src|href)\s*=\s*"(?:https?:)?//|@import|url\((?:https?:)?//', page)
    print(f"저장 {OUT} {len(page.encode())}B / 외부 자원 {len(ext)}건 / 코드블록 {page.count('<div class=\"cmd\">')} / 모델 {sorted(set(used))}")


if __name__ == "__main__":
    main()
