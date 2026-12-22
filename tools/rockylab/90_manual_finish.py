"""Bareos+ReaR HTML 매뉴얼에 §8(실제 베어메탈 복구) 추가 + 양쪽 Word(.docx) 생성."""
import base64, html, io, re
from html.parser import HTMLParser
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt
from PIL import Image
R = Path(__file__).resolve().parents[2] / "docs/reports"
B = R / "bareos_rear_manual"
IMGS = [("r4_01_grub", "ISO 부팅 직후 ReaR 메뉴. 기본값은 '하드디스크 부팅'(19초 뒤 자동)이라 그 전에 위 방향키로 올립니다."),
        ("r4_02_menu_up", "'Recover rocky9-bareos-cli' 항목을 선택한 상태."),
        ("r4_04_shell", "ReaR 복구 시스템 부팅 완료. 로그인 프롬프트(root, 비밀번호 없음)."),
        ("r4_07_recover_running", "rear -v recover 시작: 백업 아카이브(715M) 확인, 디스크 구성 동일 판정, 30초 뒤 자동 진행."),
        ("r4_09_progress", "디스크 파티션·파일시스템 재생성 → 1309 MiB 복원 → GRUB2 설치 → 'Finished recover'.")]
def b64(n):
    return "data:image/png;base64," + base64.b64encode((B / f"{n}.png").read_bytes()).decode()
def add_section():
    p = B / "index.html"; t = p.read_text(encoding="utf-8")
    if "<h2>8. 실제 베어메탈 복구" in t: return
    t = t.replace("8) 실제 베어메탈 부팅 복구(ReaR recover)는 이번 범위 밖(ISO 생성·저장까지 검증).",
        "8) 실제 베어메탈 복구는 §8 에서 완료(표식 소멸 확인).\n9) ReaR ISO 를 CD 로 꽂아도 VMware BIOS 기본 순서는 hdd 우선이라 그냥 켜면 Rocky 가 부팅된다 → vmx 에 bios.bootOrder = \"cdrom,hdd\".\n10) mkrescue 는 ISO 만 만들고 백업 본체가 없다 → 복구하려면 먼저 rear -v mkbackup (backup.tar.gz 를 NFS 에 저장).")
    figs = "".join(f'<figure><img src="{b64(n)}" style="max-width:100%;border:1px solid #ccc"><figcaption>{html.escape(c)}</figcaption></figure>' for n, c in IMGS)
    sec = f"""<h2>8. 실제 베어메탈 복구 (ReaR ISO 부팅 → OS 통째 복구, 2026-12-22)</h2>
<p>대상은 cli VM(<code>rocky9-bareos-cli</code>)뿐입니다. srv VM 은 건드리지 않았습니다.</p>
<h3>8-1. 순서</h3><pre>1) rear -v mkbackup            # cli 에서. NFS(srv:/srv/rear)에 backup.tar.gz(715MB) + ISO(173MB) 저장
2) echo marker &gt; /root/AFTER_REAR_WILL_DISAPPEAR.txt   # 백업 '이후'에 표식 생성
3) ISO 를 호스트로 복사(D:\\rockylab\\cli\\rear.iso), cli VM 종료
4) cli .vmx 백업(.bak) 후 아래 설정 추가, CD 를 rear.iso 로 교체, 시작
5) VNC(파이썬 RFB)로 GRUB/isolinux 에서 Recover 선택 → root 로그인 → rear -v recover
6) 끝나면 VM 종료 → 원래 .vmx 복원(CD 분리) → 하드디스크로 부팅 → 표식 확인</pre>
<h3>8-2. loopback VNC 설정 (cli.vmx)</h3>
<pre>RemoteDisplay.vnc.enabled = "TRUE"
RemoteDisplay.vnc.ip = "127.0.0.1"
RemoteDisplay.vnc.port = "5906"      # 5905 는 UrBackup client VM 이 사용 중
bios.bootOrder = "cdrom,hdd"          # 없으면 하드디스크로 부팅됨
sata0:0.fileName = "rear.iso"</pre>
<p>조작: <code>python tools/rockylab/80_rear_recover.py shot|key|type 이름 ...</code> (RFB 최소 구현 <code>tools/vnc_grub_enter.py</code> 재사용, 포트 5906).</p>
<h3>8-3. 화면별 캡처</h3>{figs}
<h3>8-4. 결과 검증</h3>
<pre>$ hostname ; uptime
rocky9-bareos-cli.lab.local
 12:26:01 up 1 min
$ test -e /root/AFTER_REAR_WILL_DISAPPEAR.txt
MARKER=MISSING      ← 100% 베어메탈 롤백 PASS</pre>
<p>복구 후 첫 부팅은 SELinux 전체 재라벨링(<code>.autorelabel</code>) 때문에 평소보다 오래 걸립니다. 복구 소요: 파티션 생성~복원~GRUB 설치까지 약 2분(715MB 아카이브).</p>
<p class="warn">복구는 대상 디스크를 전부 지우고 다시 만듭니다. 실서버에서는 디스크 구성 확인 화면(30초 타이머)에서 반드시 대상 디스크를 확인하세요.</p>"""
    p.write_text(t + sec, encoding="utf-8")

class P(HTMLParser):
    def __init__(s, base): super().__init__(); s.base = base; s.blocks = []; s.buf = ""; s.mode = "p"; s.skip = 0; s.li = None; s.cap = ""
    def flush(s, kind=None):
        t = s.buf if kind == "pre" else s.buf.strip()
        if t.strip(): s.blocks.append((kind or s.mode, t))
        s.buf = ""
    def handle_starttag(s, tag, a):
        a = dict(a)
        if tag in ("style", "title"): s.skip += 1
        elif tag in ("h1", "h2", "h3"): s.flush(); s.mode = tag
        elif tag == "p": s.flush(); s.mode = "warn" if "warn" in a.get("class", "") else "p"
        elif tag == "li": s.flush(); s.mode = "li_o" if s.li == "ol" else "li"
        elif tag in ("ul", "ol"): s.li = tag
        elif tag == "pre": s.flush(); s.mode = "pre"
        elif tag == "br": s.buf += "\n"
        elif tag == "img":
            src = a.get("src", ""); s.flush(); s.blocks.append(("img", src))
    def handle_endtag(s, tag):
        if tag in ("style", "title"): s.skip -= 1
        elif tag in ("h1", "h2", "h3", "p", "li"): s.flush(); s.mode = "p"
        elif tag == "pre": s.flush("pre"); s.mode = "p"
        elif tag == "figcaption": s.flush("cap"); s.mode = "p"
        elif tag in ("ul", "ol"): s.li = None
    def handle_data(s, d):
        if s.skip: return
        s.buf += d
    def handle_startendtag(s, tag, a): s.handle_starttag(tag, a)

def img_stream(src, base):
    if src.startswith("data:"): return io.BytesIO(base64.b64decode(src.split(",", 1)[1]))
    return io.BytesIO((base / src).read_bytes())
def build_docx(folder, out, title):
    base = R / folder; p = P(base); p.feed((base / "index.html").read_text(encoding="utf-8")); p.flush()
    d = Document(); d.styles["Normal"].font.name = "Malgun Gothic"; d.styles["Normal"].font.size = Pt(10.5)
    d.add_heading(title, 0); step = 0; inol = False
    for k, t in p.blocks:
        if k == "h1": continue
        if k == "h2": d.add_heading(t, 1); step = 0
        elif k == "h3": d.add_heading(t, 2)
        elif k == "p": d.add_paragraph(t)
        elif k == "warn": d.add_paragraph("⚠ " + t)
        elif k == "li": d.add_paragraph(t, style="List Bullet")
        elif k == "li_o": step += 1; d.add_paragraph(f"{step}. {t}")
        elif k == "cap": q = d.add_paragraph("▲ " + t); q.runs[0].italic = True
        elif k == "img":
            im = Image.open(img_stream(t, base)); buf = io.BytesIO(); im.convert("RGB").save(buf, "JPEG", quality=80); buf.seek(0)
            d.add_picture(buf, width=Inches(6.0))
        elif k == "pre":
            tb = d.add_table(rows=1, cols=1); tb.style = "Table Grid"; c = tb.rows[0].cells[0]; c.text = t.strip("\n")
            for r in c.paragraphs[0].runs: r.font.name = "Consolas"; r.font.size = Pt(9)
    d.save(base / out); print(base / out, (base / out).stat().st_size)
if __name__ == "__main__":
    add_section()
    build_docx("urbackup_manual", "UrBackup_DR_Manual.docx", "UrBackup Windows OS 이미지 백업·복구 매뉴얼")
    build_docx("bareos_rear_manual", "Bareos_ReaR_DR_Manual.docx", "Rocky 9 + Bareos + ReaR 백업·베어메탈 복구 매뉴얼")
