"""Astryx v3 1단계: Bareos WebUI 1920x1080 풀페이지 캡처 + 실제 DOM boundingBox 좌표 JSON.
- 경고 배너는 캡처 직전 DOM 에서만 숨김(서버 무변경). 비밀번호는 저장·출력 안 함.
- pins: 화면에 실제 존재(visible, 크기>0)하는 요소만 번호 부여 → 유령 번호 0건."""
import json, sys
from common import *
from playwright.sync_api import sync_playwright
from PIL import Image
OUT = Path(r"D:\shorts_preview\astryx_bareos_rear_v3"); SH = OUT / "assets"; SH.mkdir(parents=True, exist_ok=True)
SRV = VMS["srv"]["ip"]; pw = ssh(SRV, "sudo cat /root/webui_admin.txt").stdout.strip()
HIDE = """()=>{document.querySelectorAll('.q-footer').forEach(e=>e.style.display='none');const all=[...document.querySelectorAll('div,span,a,footer,aside')].filter(e=>e.children.length<=3&&/Unsupported build|insecure HTTP/i.test(e.textContent||'')&&(e.textContent||'').length<200);
 all.forEach(e=>{let n=e;while(n.parentElement&&n.parentElement.getBoundingClientRect().width<1700&&n.parentElement!==document.body)n=n.parentElement;
   if(/Unsupported build \u00b7/.test(e.textContent)){e.style.visibility='hidden';return;}
   const bn=e.closest('.q-banner'); (bn||n).style.display='none';});}"""
shots = []
def run():
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1920, "height": 1080})
        def pins_for(spec):
            pins = []
            for label, sel in spec:
                loc = pg.locator(sel)
                n = loc.count(); bb = None
                for i in range(min(n, 8)):
                    try:
                        if loc.nth(i).is_visible():
                            bb = loc.nth(i).bounding_box(); 
                            if bb and bb["width"] > 2 and bb["height"] > 2: break
                            bb = None
                    except Exception: pass
                if bb: pins.append((label, sel, bb))
            return pins
        def shot(key, title, spec=(), where=None):
            pg.wait_for_timeout(1800); pg.evaluate(HIDE); pg.wait_for_timeout(300)
            pg.evaluate("window.scrollTo(0,0)")
            path = SH / f"{key}.png"; pg.screenshot(path=str(path), full_page=True)
            W, H = Image.open(path).size
            sy = pg.evaluate("window.scrollY") or 0
            pins = []
            for k, (label, sel, bb) in enumerate(pins_for(spec), 1):
                pins.append(dict(n=k, label=label, selector=sel, box=dict(x=round(bb["x"]), y=round(bb["y"] + sy), w=round(bb["width"]), h=round(bb["height"])),
                    x_pct=round(bb["x"] / W * 100, 2), y_pct=round((bb["y"] + sy + min(bb["height"] / 2, 20)) / H * 100, 2)))
            shots.append(dict(key=key, title=title, file=f"assets/{key}.png", w=W, h=H, url=pg.url.split("#")[-1], where=where, pins=pins))
            print(key, W, H, len(pins), "pins")
        TAB = lambda t: (f"탭 {t}", f".q-tab:has-text('{t}')")
        pg.goto(f"http://{SRV}/bareos/"); pg.wait_for_timeout(2500)
        shot("00_login", "로그인", [("사용자명 입력", "input[type=text]"), ("비밀번호 입력", "input[type=password]"), ("LOGIN 버튼", "button[type=submit]")])
        pg.fill("input[type=password]", pw); pg.click("button[type=submit]"); pg.wait_for_timeout(3500)
        top = [TAB(t) for t in ["Dashboard", "Jobs", "Restore", "Clients", "Schedules", "Storages", "Director", "Analytics"]]
        def goto(m): pg.goto(f"http://{SRV}/bareos/#/{m}"); pg.wait_for_timeout(2200)
        goto("dashboard"); shot("01_dashboard", "Dashboard", top + [("상단 연결 서버 표시", "text=bareos-dir"), ("요약 새로고침", "main button:has-text('refresh')")])
        goto("jobs"); shot("02_jobs", "Jobs 목록", top + [TAB("Show"), TAB("Actions"), TAB("Run"), TAB("Rerun"), TAB("Timeline"), ("상세 보기 버튼", "main button:has-text('info')"), ("재실행 버튼", "main button:has-text('restart_alt')"), ("복구 버튼", "main button:has-text('restore')")])
        for t in ["Actions", "Run", "Rerun", "Timeline"]:
            try: pg.locator(f".q-tab:has-text('{t}')").first.click(); shot(f"02_jobs_{t.lower()}", f"Jobs · {t}", top + [TAB(t)], where=f"jobs>{t}")
            except Exception as e: print("skip jobs", t, str(e)[:60])
        goto("jobs")
        try: pg.locator("main table tbody tr:has-text('backup-cli') td a, main table tbody tr:has-text('backup-cli') a").first.click(); shot("02_jobs_detail", "Job 상세", top + [("Job Summary", "main :text-is('Job Summary')"), ("Actions(Rerun)", "main :text-is('Actions')"), ("Job Log", "main :text-is('Job Log')"), ("Back to Jobs", "main :text('Back to Jobs')")], where="jobs>id")
        except Exception as e: print("skip jobdetail", str(e)[:60])
        goto("restore"); shot("03_restore_blank", "Restore 시작 화면", top + [("Backup Client 선택", ".q-field:has-text('Backup Client')"), ("Backup Job 선택", ".q-field:has-text('Backup Job')"), ("Restore to Client", ".q-field:has-text('Restore to Client')"), ("Restore Job", ".q-field:has-text('Restore Job')"), ("Restore to (Where)", ".q-field:has-text('Restore to (Where)')"), ("Replace Policy", ".q-field:has-text('Replace Policy')"), ("RESTORE 버튼", "button:has-text('RESTORE')"), ("RESET 버튼", "button:has-text('RESET')")])
        for m, t in [("clients", "Clients"), ("schedules", "Schedules"), ("storages", "Storages"), ("director", "Director"), ("analytics", "Analytics"), ("settings", "User Settings"), ("acls", "ACLs")]:
            goto(m); sub = {"clients": ["Show", "Timeline"], "schedules": ["Status", "Show"], "storages": ["Devices", "Pools", "Volumes", "Autochangers"], "director": ["Status", "Messages", "Catalog Maintenance", "Subscription"]}.get(m, [])
            shot(f"04_{m}", t, top + [TAB(s) for s in sub] + ([("목록 행", "main table tbody tr")] if m in ("clients", "schedules", "storages", "director", "analytics") else []))
            for s in sub:
                try: goto(m); pg.locator(f".q-tab:has-text('{s}')").first.click(); shot(f"04_{m}_{s.lower().replace(' ', '_')}", f"{t} · {s}", top + [TAB(s)], where=f"{m}>{s}")
                except Exception as e: print("skip", m, s, str(e)[:60])
        goto("clients")
        try: pg.locator("main button:has-text('info')").first.click(); shot("04_clients_detail", "Client 상세", top + [("Client Details", "main :text-is('Client Details')"), ("Recent Jobs", "main :text-is('Recent Jobs')")], where="clients>info")
        except Exception as e: print("skip client detail", str(e)[:60])
        # 사용자 메뉴
        try: pg.locator("header >> text=admin @ bareos-dir").first.click(timeout=4000); shot("05_usermenu", "사용자 메뉴", top + [("사용자 메뉴", ".q-menu")], where="user")
        except Exception as e: print("skip usermenu", str(e)[:60])
        # Restore 흐름(실행 버튼은 누르지 않음: 클라이언트 VM 미기동)
        goto("restore")
        def pick(label, text):
            pg.locator(f".q-field:has-text('{label}')").first.click(); pg.wait_for_timeout(700)
            pg.locator(".q-menu .q-item", has_text=text).first.click(); pg.wait_for_timeout(1500)
        try:
            pick("Backup Client", "cli"); shot("06_restore_client", "Restore 1 · Client 선택", top + [("선택한 Client", ".q-field:has-text('Backup Client')"), ("Backup Job", ".q-field:has-text('Backup Job')")], where="restore")
            pg.locator(".q-field:has-text('Backup Job')").first.click(); pg.wait_for_timeout(800)
            shot("06_restore_jobmenu", "Restore 2 · Job/시점 목록", top + [("시점 목록", ".q-menu"), ("목록 항목", ".q-menu .q-item")], where="restore")
            pg.locator(".q-menu .q-item").first.click(); pg.wait_for_timeout(3000)
            CLK = "main table tbody td span.cursor-pointer"
            shot("06_restore_tree", "Restore 3 · 파일 트리(루트)", top + [("파일 트리", "main table"), ("폴더 이름(클릭해 하위로)", CLK), ("전체 선택 체크", "main table thead .q-checkbox"), ("Backup Job", ".q-field:has-text('Backup Job')")], where="restore")
            for nm in ["/", "data/", "bareos_test/"]:
                pg.locator(CLK, has_text=nm).first.click(timeout=8000); pg.wait_for_timeout(1500)
            shot("06_restore_files", "Restore 4 · 하위 폴더의 파일", top + [("파일 목록", "main table"), ("f1.bin 체크", "main table tbody tr:has-text('f1.bin') .q-checkbox"), ("f2.bin 체크", "main table tbody tr:has-text('f2.bin') .q-checkbox"), ("f3.bin 체크", "main table tbody tr:has-text('f3.bin') .q-checkbox")], where="restore")
            for f in ["f1.bin", "f2.bin"]:
                pg.locator(f"main table tbody tr:has-text('{f}') .q-checkbox").first.click(); pg.wait_for_timeout(500)
            shot("06_restore_checked", "Restore 5 · 파일 체크", top + [("체크한 f1.bin", "main table tbody tr:has-text('f1.bin') .q-checkbox"), ("체크한 f2.bin", "main table tbody tr:has-text('f2.bin') .q-checkbox"), ("RESTORE 버튼(활성)", "button:has-text('RESTORE')")], where="restore")
            pick("Restore to Client", "cli")
            pg.locator(".q-field:has-text('Restore to (Where)') input").first.fill("/tmp/bareos-restores")
            shot("06_restore_dest", "Restore 6 · 복구 위치", top + [("Restore to Client", ".q-field:has-text('Restore to Client')"), ("Restore to (Where)", ".q-field:has-text('Restore to (Where)')"), ("Replace Policy", ".q-field:has-text('Replace Policy')"), ("RESTORE 실행 버튼", "button:has-text('RESTORE')")], where="restore")
        except Exception as e: print("restore flow err", str(e)[:200])
        # 완료 로그: 기존 복구 잡 #3
        goto("jobs")
        try:
            pg.locator("main table tbody tr:has-text('RestoreFiles') a").first.click(); shot("07_restore_done", "복구 완료 · Job 상세/로그", top + [("Job Summary", "main :text-is('Job Summary')"), ("Actions(Rerun)", "main :text-is('Actions')"), ("Job Log(완료 로그)", "main :text-is('Job Log')"), ("Back to Jobs", "main :text('Back to Jobs')")], where="jobs>RestoreFiles")
        except Exception as e: print("skip restore done", str(e)[:80])
        b.close()
run()
(OUT / "coords.json").write_text(json.dumps(dict(viewport=[1920, 1080], source=f"http://{SRV}/bareos/", shots=shots), ensure_ascii=False, indent=1), encoding="utf-8")
print("shots", len(shots), "pins", sum(len(s["pins"]) for s in shots))
