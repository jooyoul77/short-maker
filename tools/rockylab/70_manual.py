"""Playwright 로 WebUI 캡처 + 로그를 단일 오프라인 HTML 로. 비밀번호는 출력/저장하지 않는다."""
import base64, html, json
from common import *
from playwright.sync_api import sync_playwright
OUT = Path(__file__).resolve().parents[2] / "docs" / "reports" / "bareos_rear_manual"; OUT.mkdir(parents=True, exist_ok=True)
SRV = VMS["srv"]["ip"]
pw = ssh(SRV, "sudo cat /root/webui_admin.txt").stdout.strip()
shots = []
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 850})
    pg.goto(f"http://{SRV}/bareos/"); pg.wait_for_timeout(2500)
    pg.screenshot(path=str(OUT / "01_login.png")); shots.append(("01_login.png", "WebUI 로그인 화면 (admin)"))
    pg.fill("input[type=password]", pw); pg.click("button[type=submit]"); pg.wait_for_timeout(4000)
    pg.screenshot(path=str(OUT / "02_dashboard.png")); shots.append(("02_dashboard.png", "대시보드 — 최근 작업 요약"))
    for path, fn, cap in [("jobs", "03_jobs.png", "Jobs — backup-cli(Full, 성공 1·초기 실패 1)와 RestoreFiles"),
                          ("clients", "04_clients.png", "Clients — cli(FD) 등록 상태"),
                          ("storages", "05_storages.png", "Storages — File 저장소(SD)"),
                          ("restore", "06_restore.png", "Restore — 복구 화면")]:
        pg.goto(f"http://{SRV}/bareos/#/{path}"); pg.wait_for_timeout(3000)
        pg.screenshot(path=str(OUT / fn)); shots.append((fn, cap))
    b.close()
def img(n): return "data:image/png;base64," + base64.b64encode((OUT / n).read_bytes()).decode()
LOG = LAB / "logs"
def rd(n, lim=6000):
    f = LOG / n; return html.escape(f.read_text(encoding="utf-8", errors="replace")[-lim:]) if f.exists() else "(없음)"
v = json.loads((LOG / "verify.json").read_text(encoding="utf-8"))
def pre(t): return f"<pre>{t}</pre>"
sections = []
sections.append(("1. 개요·구성", pre("""rocky9-bareos-srv  192.168.96.20  4GB/40G  Bareos Director·SD·WebUI(httpd+webui-proxy)·PostgreSQL·FD·NFS(/srv/rear)
rocky9-bareos-cli  192.168.96.21  2GB/25G  Bareos FD(9102)·ReaR
이미지: Rocky 9 GenericCloud qcow2 → vmdk, cloud-init seed.iso(SSH 키 전용, 고정 IP, open-vm-tools, firewalld)
네트워크: VMnet8 NAT 192.168.96.0/24, 고정 IP 는 DHCP 범위(.128~) 밖. 게이트웨이 .2
Bareos: download.bareos.org/current (26.0 pre-release 빌드, WebUI 는 Vue 신형)""")))
sections.append(("2. 구축 순서(스크립트: tools/rockylab/)", pre("""10_prepare.py   다운로드(SHA256 검증)·qcow2→vmdk·디스크 확장·seed.iso·vmx 생성
vmrun -T ws start <vmx> nogui   VM 부팅 → SSH(키) 대기
50_provision_srv.sh   Bareos·PostgreSQL·WebUI·NFS·방화벽 설치
51_provision_cli.py   FD·ReaR 설치, 'configure add client' 로 Director 에 등록(비밀번호는 Director 자동생성)
60_verify.py    백업→삭제→복구→SHA256, ReaR mkrescue
70_manual.py    이 매뉴얼 생성(Playwright)""")))
shot_html = "".join(f"<figure><img src='{img(n)}'><figcaption>{html.escape(c)}</figcaption></figure>" for n, c in shots)
sections.append(("3. Bareos WebUI 화면", shot_html))
ok = lambda b: "PASS" if b else "FAIL"
sections.append(("4. 검증 결과", pre(html.escape(f"Bareos Full 백업: {ok(v['backup_ok'])}\n삭제 후 복구 + SHA256 일치: {ok(v['restore_sha_match'])}\nReaR mkrescue ISO: {ok(v['rear_ok'])}\n종합: {ok(v['PASS'])}")) +
   "<h4>복구 전 SHA256</h4>" + pre(html.escape(v["sha_before"])) + "<h4>복구 후 SHA256</h4>" + pre(html.escape(v["sha_after"])) + "<h4>ReaR ISO</h4>" + pre(html.escape(v["rear_iso"]))))
sections.append(("5. 핵심 명령", pre("""# 백업 실행/상태
echo 'run job=backup-cli level=Full yes' | sudo bconsole
echo 'list jobs' | sudo bconsole ;  echo 'list joblog jobid=N' | sudo bconsole
echo 'status client=cli' | sudo bconsole
# 복구 (원위치 / 로 복원)
echo 'restore client=cli fileset=TestSet where=/ select all done yes' | sudo bconsole
# ReaR (cli) — /etc/rear/local.conf: OUTPUT=ISO, NETFS(nfs://srv/srv/rear), BOOTLOADER=GRUB2
sudo rear -v mkrescue
# 구성 리로드 / 서비스
echo reload | sudo bconsole ; systemctl status bareos-dir bareos-sd bareos-fd bareos-webui-proxy httpd""")))
sections.append(("6. 로그 발췌", "<h4>list jobs (복구 후)</h4>" + pre(rd("bareos_list_jobs2.txt", 2500)) + "<h4>restore</h4>" + pre(rd("bareos_restore.txt", 2500)) + "<h4>rear mkrescue</h4>" + pre(rd("rear_mkrescue.txt", 3000))))
sections.append(("7. 트러블슈팅(실제 겪은 것)", pre("""1) VM 부팅 실패 'No PCIe slot available for SCSI0' → vmx 에 pciBridge0/4~7 추가, 디스크 컨트롤러 lsilogic.
2) cloud-init 'Address default is not a valid ip' → network-config routes 는 'to: 0.0.0.0/0' 사용 (이 버전은 'default' 미지원). 부팅 후 nmcli 로 고정 IP 적용.
3) 'firewalld.service does not exist' → GenericCloud 에는 firewalld 가 없다. dnf install firewalld 후 enable.
4) WebUI 패키지가 php-fpm 이 아닌 httpd + bareos-webui-proxy(포트 9104) 구성 → 두 서비스를 enable.
5) 첫 백업 실패 'Failed to connect to Storage daemon: rocky9-bareos-srv...' → cli 가 srv 호스트명을 못 푼다. 양쪽 /etc/hosts 에 서로 등록.
6) ReaR 'Unknown bootloader (GRUB2-BLS)' → local.conf 에 BOOTLOADER=GRUB2 지정 (BIOS 부팅 ISO 생성은 정상).
7) 복구 파일은 where=/ 로 원위치. 테스트 후 삭제한 디렉터리도 복원됨을 SHA256 으로 확인.
8) 실제 베어메탈 부팅 복구(ReaR recover)는 이번 범위 밖(ISO 생성·저장까지 검증).""")))
body = "".join(f"<h2>{html.escape(t)}</h2>{c}" for t, c in sections)
(OUT / "index.html").write_text(f"""<!doctype html><meta charset=utf-8><title>Rocky9 Bareos + ReaR 랩 매뉴얼</title>
<style>body{{font:15px/1.6 'Malgun Gothic',sans-serif;max-width:1100px;margin:2em auto;padding:0 1em;color:#222}}pre{{background:#111;color:#ddd;padding:12px;overflow:auto;border-radius:6px;font-size:12.5px}}img{{max-width:100%;border:1px solid #ccc}}h2{{border-bottom:2px solid #0072bc;padding-bottom:4px;margin-top:2em}}figcaption{{color:#555;margin-bottom:1em}}</style>
<h1>Rocky Linux 9 + Bareos + ReaR 무인 랩 매뉴얼</h1><p>2026-12-22 · 단일 오프라인 HTML(이미지 인라인)</p>{body}""", encoding="utf-8")
for n, _ in shots: (OUT / n).unlink()
print("OK", (OUT / "index.html").stat().st_size, [n for n, _ in shots])
