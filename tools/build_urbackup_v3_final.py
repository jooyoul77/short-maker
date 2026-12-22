"""UrBackup Astryx v3 완결판 빌더 (Bareos+ReaR v3 완결판 틀 복제).
사용: python tools/build_urbackup_v3_final.py
입력: tools/urbackup_v3_data (pages.json=v2 항목 158개, ocr.json=캡처 OCR 박스)
      D:/shorts_preview/astryx_urbackup_v2/assets (캡처 PNG)
출력: D:/shorts_preview/astryx_urbackup_v3_final
VM 은 기동하지 않는다(기존 캡처·OCR 만 사용).
"""
import json, re, shutil, html, math, difflib, itertools
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "urbackup_v3_data"
ASSETS = Path(r"D:\shorts_preview\astryx_urbackup_v2\assets")
OUT = Path(r"D:\shorts_preview\astryx_urbackup_v3_final")
E = html.escape

PAGES = json.loads((DATA / "pages.json").read_text(encoding="utf-8"))
OCR = json.loads((DATA / "ocr.json").read_text(encoding="utf-8"))

# ---------------- Part A 화면 목록 ----------------
# (그룹ID, 그룹명, [(page키, 이미지, 제목, 용도 한 줄)])
ORDER = [
    ("A1", "Status · Add new client", [
        ("status", "01_status.png", "Status", "접속 직후 보이는 첫 화면. 경고 배너와 클라이언트 상태 표."),
        ("status-add", "11_add_new_client.png", "Add new client", "다른 대역·외부 PC를 수동 등록하는 화면. 같은 망의 PC는 설치만으로 자동 발견."),
    ]),
    ("A2", "Activities · Backups · Statistics · Logs", [
        ("activities", "02_activities.png", "Activities", "진행 중 작업과 최근 종료 작업의 시간순 목록."),
        ("backups#0", "03_backups.png", "Backups", "클라이언트 목록. 행 클릭 시 백업 이력 화면으로 이동."),
        ("backups#1", "s3_07_image_backups.png", "Backups · Client 상세", "클라이언트별 파일·이미지 백업 이력과 Archived·Delete 조작."),
        ("statistics", "05_statistics.png", "Statistics", "저장소 사용량 추이와 클라이언트별 통계. 증설 시점 판단용."),
        ("logs", "04_logs.png", "Logs", "백업 실패 원인 확인. 필터, 로그 표, Live Log, Reports."),
    ]),
    ("A3", "Settings · General (Server · Mail · LDAP/AD · Users)", [
        ("general-server", "06_settings_general_server.png", "Settings · General · Server", "서버 전체 기본값. 저장 경로는 첫 백업 이전에 확정."),
        ("mail", "07_settings_mail.png", "Settings · Mail", "알림·보고 메일을 보내는 SMTP 설정."),
        ("ldap", "08_settings_ldap.png", "Settings · LDAP/AD", "LDAP/AD 로그인 연동. 화면 상단에 개발·시험 단계 표시."),
        ("users", "09_settings_users.png", "Settings · Users", "웹 로그인 계정 관리. 계정이 없으면 로그인 없이 열림."),
    ]),
    ("A4", "Settings · Client settings (7탭)", [
        ("cs-file", "10_client_01_file_backups.png", "Client settings · File Backups", "파일 백업 주기·보관 개수·대상 폴더. 이미지 전용 구성이라 두 주기 Disable."),
        ("cs-image", "10_client_02_image_backups.png", "Client settings · Image Backups", "디스크 통째 이미지 백업 정책. OS 복구용 핵심 탭."),
        ("cs-perm", "10_client_03_permissions.png", "Client settings · Permissions", "클라이언트 트레이 아이콘에서 사용자가 할 수 있는 조작 제한."),
        ("cs-client", "10_client_04_client.png", "Client settings · Client", "시작 지연·백업 시간대·클라이언트 이름·쿼터."),
        ("cs-archive", "10_client_05_archive.png", "Client settings · Archive", "특정 백업을 보관본으로 승격하는 규칙."),
        ("cs-alerts", "10_client_06_alerts.png", "Client settings · Alerts", "백업 상태가 Not ok 로 바뀌는 기준과 알림 메일."),
        ("cs-adv", "10_client_09_advanced.png", "Client settings · Advanced", "전송 방식·스냅샷·병렬 처리 등 세부 옵션 27개."),
    ]),
    ("A5", "OS 이미지 복구 · About", [
        ("restore", "s4_13_after_review.png", "Restore Stick · Review restore", "복구 전 마지막 확인 화면. 대상 디스크 덮어쓰기 경고 표시."),
        ("trouble", "12_about.png", "About", "서버 버전·라이선스 정보. 서버 2.5.39."),
    ]),
]


def items_for(pkey, img):
    page = PAGES[pkey.split("#")[0]]
    for b in page["blocks"]:
        if b["t"] == "shot" and b["src"].endswith("/" + img):
            return b["items"]
    raise KeyError((pkey, img))


# ---------------- 핀 좌표(OCR 박스 기반) ----------------
def norm(s):
    return re.sub(r"[^0-9a-z가-힣]", "", s.lower())


# 자동 매칭이 안 되는 항목의 수동 지정. (이미지, 항목번호) -> ("L", OCR문구, 발생순서) | (x, y)
MANUAL = {
    # Status
    ("01_status.png", 0): ("L", "(dos_names_created)", 0),
    ("01_status.png", 1): ("L", "No admin user", 0),
    ("01_status.png", 2): ("L", "On-access virus", 0),
    ("01_status.png", 3): ("L", "Search:", 0),
    ("01_status.png", 4): ("L", "Computer name", 0),
    ("01_status.png", 5): ("L", "Show/hide columns", 0),
    ("01_status.png", 6): (136, 794),
    ("01_status.png", 7): ("L", "Show all clients", 0),
    # Add new client
    ("11_add_new_client.png", 0): ("L", "UrBackup automatically discovers", 0),
    ("11_add_new_client.png", 1): ("L", "Add new Internet/active client", 0),
    ("11_add_new_client.png", 2): ("L", "Name of new Internet", 0),
    ("11_add_new_client.png", 3): ("L", "Server URL clients connect", 0),
    ("11_add_new_client.png", 4): ("L", "Discover newlocal", 0),
    ("11_add_new_client.png", 5): ("L", "IP/hostname of client", 0),
    ("11_add_new_client.png", 6): ("L", "Cancel", 0),
    # Activities
    ("02_activities.png", 0): (50, 91),
    ("02_activities.png", 1): ("L", "Last activities", 0),
    ("02_activities.png", 2): ("L", "Image restore", 0),
    ("02_activities.png", 3): ("L", "Deleting full image backup", 0),
    ("02_activities.png", 4): (259, 592),
    # Backups
    ("03_backups.png", 0): ("L", "Computer name", 0),
    ("s3_07_image_backups.png", 0): ("L", "Clients >Client", 0),
    ("s3_07_image_backups.png", 1): ("L", "File backups", 0),
    ("s3_07_image_backups.png", 2): ("L", "Image backups", 0),
    ("s3_07_image_backups.png", 3): (872, 246),
    ("s3_07_image_backups.png", 4): ("L", "Delete", 0),
    # Statistics
    ("05_statistics.png", 0): ("L", "Overvlew", 0),
    ("05_statistics.png", 1): ("L", "Storage usage", 0),
    ("05_statistics.png", 2): ("L", "day | month", 0),
    ("05_statistics.png", 3): ("L", "Backup Statistics", 0),
    # Logs
    ("04_logs.png", 0): ("L", "Filter:", 0),
    ("04_logs.png", 1): (52, 148),
    ("04_logs.png", 2): ("L", "Live Log", 0),
    ("04_logs.png", 3): ("L", "Reports", 0),
    # Users
    ("09_settings_users.png", 0): ("L", "Username", 0),
    ("09_settings_users.png", 1): ("L", "Rights", 0),
    ("09_settings_users.png", 2): ("L", "Actions", 0),
    ("09_settings_users.png", 3): ("L", "Create user", 0),
    # Archive (표 머리글은 OCR 누락 -> 열 위치로 지정)
    ("10_client_05_archive.png", 0): (78, 346),
    ("10_client_05_archive.png", 1): (296, 346),
    ("10_client_05_archive.png", 2): (518, 343),
    ("10_client_05_archive.png", 3): (680, 346),
    ("10_client_05_archive.png", 4): (852, 346),
    ("10_client_05_archive.png", 5): (1013, 339),
    ("10_client_05_archive.png", 6): (1128, 389),
    # Restore Stick
    ("s4_13_after_review.png", 0): ("L", "Pleasereview", 0),
    ("s4_13_after_review.png", 1): ("L", "Image to restore", 0),
    ("s4_13_after_review.png", 2): ("L", "Restore to disk", 0),
    ("s4_13_after_review.png", 3): ("L", "Back", 0),
    # About
    ("12_about.png", 0): ("L", "About UrBackup", 0),
}
# 라벨이 줄바꿈되거나 OCR 이 흔들리는 항목: 라벨 첫 줄 문구 지정
LABEL = {
    ("10_client_03_permissions.png", 0): "Allow client-side changing of the directories",
    ("10_client_03_permissions.png", 12): "Allow clients to restore/download",
    ("10_client_06_alerts.png", 1): "Number of times the file backup",
    ("10_client_06_alerts.png", 2): "Number of times the image backup",
    ("10_client_06_alerts.png", 3): "E-Mail addresses",
    ("10_client_06_alerts.png", 4): "Add [lmportant] tag to alert mails",
    ("10_client_06_alerts.png", 5): "Send ok mail",
    ("10_client_06_alerts.png", 6): "alert_nag_interval",
    ("10_client_09_advanced.png", 10): "Debugging: End-to-end",
    ("10_client_09_advanced.png", 11): "Debugging: Verify file backups",
    ("10_client_09_advanced.png", 12): "Periodically readd",
    ("10_client_09_advanced.png", 13): "Run backups with background",
    ("10_client_09_advanced.png", 14): "Create symbolically linked",
    ("10_client_09_advanced.png", 15): "Maximum number of simultaneous jobs per client",
    ("10_client_09_advanced.png", 16): "List of volumes for which change block",
    ("10_client_09_advanced.png", 17): "List of volumes for which the change block",
    ("10_client_09_advanced.png", 18): "Do not fail backups",
    ("10_client_09_advanced.png", 19): "Volumes to snapshot in groups during image",
    ("10_client_09_advanced.png", 20): "Volumes to snapshot in groups during file",
    ("10_client_09_advanced.png", 21): "Windows components backup",
    ("10_client_09_advanced.png", 22): "Require tray icon",
    ("10_client_09_advanced.png", 23): "Detect if this client",
    ("10_client_09_advanced.png", 24): "Maximum number of simultaneous jobs per client",
    ("10_client_09_advanced.png", 25): "Beta: Number of parallel",
    ("10_client_09_advanced.png", 26): "Beta: Number of threads",
    ("07_settings_mail.png", 2): "Mail server username",
    ("07_settings_mail.png", 7): "Use SSL encrypted SMTP",
    ("07_settings_mail.png", 9): "Send test mail",
}
YMIN = 110  # 상단 메뉴 영역 제외


def find_box(img, key, occ=0, ymin=0):
    k = norm(key)
    hits = [b for b in OCR[img] if b[0][1] >= ymin and k in norm(b[1])]
    hits.sort(key=lambda b: (b[0][1], b[0][0]))
    return hits[occ] if len(hits) > occ else None


def anchor(img, idx, ui):
    """항목 -> (x, y) 이미지 px. 라벨 왼쪽 바깥(메뉴·글씨를 가리지 않는 위치)."""
    m = MANUAL.get((img, idx))
    if m and len(m) == 2:
        return m, "수동좌표"
    if m:
        b = find_box(img, m[1], m[2], ymin=0 if img in ("04_logs.png", "09_settings_users.png") else 0)
        # 상단 메뉴와 같은 글씨(Activities 등)를 피하기 위해 y>=YMIN 우선
        hits = [h for h in OCR[img] if norm(m[1]) in norm(h[1]) and h[0][1] >= 45]
        hits.sort(key=lambda b: (b[0][1], b[0][0]))
        b = hits[m[2]] if len(hits) > m[2] else None
        if not b:
            raise SystemExit(f"앵커 없음 {img} #{idx} {m}")
        return ((b[0][0] - 15, (b[0][1] + b[0][3]) / 2), "OCR:" + b[1].strip())
    key = LABEL.get((img, idx)) or ui
    k = norm(key)
    scored = []
    for h in OCR[img]:
        if h[0][1] < YMIN:
            continue
        t = norm(h[1])
        if len(t) < 6:
            continue
        pre = len(__import__("os").path.commonprefix([k, t]))
        scored.append((pre, h))
    best = max(sc for sc, _ in scored)
    if best < 8:
        raise SystemExit(f"앵커 없음 {img} #{idx} {ui}")
    hits = sorted([h for sc, h in scored if sc == best], key=lambda b: (b[0][1], b[0][0]))
    occ = 1 if (img, idx) == ("10_client_09_advanced.png", 24) else 0
    b = hits[occ] if len(hits) > occ else hits[0]
    return ((b[0][0] - 15, (b[0][1] + b[0][3]) / 2), "OCR:" + b[1].strip())


# ---------------- 핀 배치(충돌 회피) ----------------
DISP_W = 1340.0
MIN_DIST = 22.0


def place_pins(raw, w):
    sc = DISP_W / w
    placed = []
    for (x0, y0) in raw:
        x, y = x0 * sc, y0 * sc
        cands = [(0, 0)]
        for r in (MIN_DIST + 2, 2 * MIN_DIST + 4, 3 * MIN_DIST + 6):
            cands += [(0, -r), (0, r), (-r, 0), (r, 0), (-r * .71, -r * .71), (-r * .71, r * .71), (r * .71, -r * .71), (r * .71, r * .71)]
        for dx, dy in cands:
            nx, ny = x + dx, y + dy
            if nx < 11:
                continue
            if all(math.hypot(nx - q[0], ny - q[1]) >= MIN_DIST for q in placed):
                x, y = nx, ny
                break
        placed.append((x, y))
    return placed, sc


PINLOG = []      # (key, n, px, py)
PINCHECK = []    # (key, n, title, row_title)
ANCHORLOG = []


def clean(s):
    s = re.sub(r"</?a[^>]*>", "", s)
    return s


def img_size(img):
    from PIL import Image
    with Image.open(ASSETS / img) as im:
        return im.size


def screen_html(idx, pkey, img, title, purpose):
    items = items_for(pkey, img)
    W, Hfull = img_size(img)
    raw = []
    for i, it in enumerate(items):
        (x, y), why = anchor(img, i, it["ui"])
        raw.append((x, y))
        ANCHORLOG.append((img, i, it["ui"], round(x), round(y), why))
    ymax = max(y for _, y in raw)
    H = min(Hfull, max(int(ymax + 110), 0)) if Hfull > 1100 else Hfull
    pos, sc = place_pins(raw, W)
    key = img[:-4]
    pins, rows = [], []
    for i, (it, (px, py)) in enumerate(zip(items, pos), 1):
        left = px / sc / W * 100
        top = py / sc / H * 100
        PINLOG.append((key, i, px, py))
        PINCHECK.append((key, i, it["ui"], it["ui"]))
        pins.append(f'<i class="pin" id="p-{key}-{i}" data-g="{key}" data-n="{i}" style="left:{left:.2f}%;top:{top:.2f}%" title="{E(it["ui"])}">{i}</i>')
        rows.append(f'<tr id="r-{key}-{i}" data-g="{key}" data-n="{i}"><td><b class="nb">{i}</b></td><td>{E(it["ui"])}</td><td>{clean(it["mean"])}</td><td>{E(it["def"])}</td></tr>')
    return f'''<section class="screen" id="{key}"><h3><span class="fig">{idx:02d}</span>{E(title)}</h3><p class="use">{E(purpose)}</p>
<div class="shot" style="aspect-ratio:{W}/{H}"><img src="assets/{img}" alt="{E(title)} 화면">{''.join(pins)}</div>
<table><thead><tr><th style="width:56px">번호</th><th style="width:260px">위치</th><th>기능</th><th style="width:230px">기본값</th></tr></thead><tbody>{''.join(rows)}</tbody></table></section>'''


# ---------------- 개요 허브 (Astryx 5색 직각 SVG) ----------------
def hub_svg():
    def box(x, y, w, h, n, t, s, gid="hub"):
        return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#FFFFFF" stroke="#1F3450" stroke-width="2"/>'
                f'<g class="pg" id="p-{gid}-{n}" data-g="{gid}" data-n="{n}"><circle cx="{x}" cy="{y}" r="18" fill="#1F3450" stroke="#fff" stroke-width="2"/><text x="{x}" y="{y+6}" class="n" text-anchor="middle">{n}</text></g>'
                f'<text x="{x+w/2}" y="{y+h/2-2}" class="t" text-anchor="middle">{t}</text><text x="{x+w/2}" y="{y+h/2+22}" class="s" text-anchor="middle">{s}</text>')

    def pill(cx, cy, txt, w):
        return (f'<rect x="{cx-w/2}" y="{cy-15}" width="{w}" height="30" rx="15" fill="#3F7C7E"/>'
                f'<text x="{cx}" y="{cy+5}" class="p" text-anchor="middle">{txt}</text>')
    L = lambda d: f'<path d="{d}" fill="none" stroke="#1F3450" stroke-width="3"/>'
    svg = ('<svg viewBox="0 0 1400 420" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="UrBackup 구성도">'
           "<style>.n{font:700 17px 'Malgun Gothic',sans-serif;fill:#fff}.t{font:700 20px 'Malgun Gothic',sans-serif;fill:#1F3450}"
           ".s{font:14px 'Malgun Gothic',sans-serif;fill:#3F7C7E}.p{font:700 14px 'Malgun Gothic',sans-serif;fill:#fff}</style>"
           '<rect width="1400" height="420" fill="#E9F0EF"/>'
           + L("M260 90 H380") + L("M640 90 H800")
           + L("M450 140 V270") + L("M570 140 V200 H930 V270")
           + box(60, 60, 200, 60, 1, "브라우저", "관리 PC")
           + box(380, 60, 260, 80, 2, "UrBackup Server", "웹UI · 백업 총괄 2.5.39")
           + box(800, 60, 260, 80, 3, "백업 저장소", "C:\\urbackup_store")
           + box(320, 270, 260, 80, 4, "Client", "Windows · 백업 대상")
           + box(800, 270, 260, 80, 5, "Restore Stick", "복구 ISO 2.6.0")
           + pill(320, 90, "TCP 55414", 96) + pill(720, 90, "경로 지정", 90)
           + pill(450, 205, "TCP 35621", 96) + pill(450, 245, "UDP 35622·35623", 150)
           + pill(750, 200, "TCP 55415", 96)
           + '</svg>')
    return svg


HUB_ROWS = [
    (1, "브라우저", "관리 PC에서 웹UI 접속", "TCP 55414"),
    (2, "UrBackup Server", "백업 총괄. 웹UI(55414), FastCGI(55413, 서버 내부), 클라이언트·복구 환경 접속(55415) 처리", "TCP 55413 / 55414 / 55415"),
    (3, "백업 저장소", "이미지(.vhdz)·파일 백업 보관. C:\\urbackup_store, NAS, 로컬 디스크 중 선택", "경로 지정 (포트 없음)"),
    (4, "Client", "백업 대상 Windows PC. 서버 탐색 응답, 파일·이미지 전송", "TCP 35621 / UDP 35622·35623"),
    (5, "Restore Stick", "복구 ISO 부팅 환경. 서버에서 이미지를 받아 디스크에 기록", "TCP 55415"),
]
PORT_ROWS = [
    ("55413", "TCP", "서버", "웹 서버 → 서버 내부(FastCGI)", "외부 개방 불필요"),
    ("55414", "TCP", "서버", "관리 PC → 서버", "웹UI 접속"),
    ("55415", "TCP", "서버", "클라이언트·복구 환경 → 서버", "인터넷 클라이언트·Restore Stick 접속"),
    ("35621", "TCP", "클라이언트", "서버 → 클라이언트", "파일·이미지 전송"),
    ("35622", "UDP", "클라이언트", "클라이언트 ↔ 서버", "탐색 응답"),
    ("35623", "UDP", "클라이언트", "서버 → 클라이언트", "LAN 자동 탐색(브로드캐스트)"),
]
hub_rows = ''.join(
    f'<tr id="r-hub-{n}" data-g="hub" data-n="{n}"><td><b class="nb">{n}</b></td><td>{E(a)}</td><td>{E(b)}</td><td><span class="pl">{E(c)}</span></td></tr>'
    for n, a, b, c in HUB_ROWS)
port_rows = ''.join(f'<tr><td><span class="pl">{a}</span></td><td>{b}</td><td>{c}</td><td>{d}</td><td>{e}</td></tr>' for a, b, c, d, e in PORT_ROWS)
HUB = f'''<section class="screen" id="hub"><h3><span class="fig">00</span>개요 · 구성도</h3><p class="use">UrBackup 구성요소 5개와 통신 포트. 번호 클릭 시 표의 같은 번호로 이동하며 양방향 동작.</p>
<div class="svgwrap">{hub_svg()}</div>
<table><thead><tr><th style="width:56px">번호</th><th style="width:180px">구성요소</th><th>역할</th><th style="width:260px">포트</th></tr></thead><tbody>{hub_rows}</tbody></table>
<h4>포트 표 · 서버 55413~55415 / 클라이언트 35621~35623</h4>
<table class="plain"><thead><tr><th style="width:110px">포트</th><th style="width:90px">프로토콜</th><th style="width:130px">개방 위치</th><th>방향</th><th>용도</th></tr></thead><tbody>{port_rows}</tbody></table></section>'''

# ---------------- Part B ----------------
MISSING = []
_fig = itertools.count(1)
USED = set()


def fig(asset, cap):
    USED.add(asset)
    return (f'<figure class="bf"><img src="assets/{asset}" alt="{E(cap)}" data-full="assets/{asset}"><figcaption><b>스샷 {next(_fig)}</b> {E(cap)}</figcaption></figure>')


def step(n, what, how, asset, cap):
    return (f'<div class="stp"><div class="sh"><span class="sn">{n}</span><div><p><b>무엇을</b> {what}</p><p><b>어떻게</b> {how}</p></div></div>'
            + fig(asset, cap) + '</div>')


def miss(step, what):
    MISSING.append((step, what))
    return f'<div class="bmiss"><b>캡처 없음</b> {E(what)} (누락 목록 {len(MISSING)}번)</div>'


def code(s):
    return f'<pre>{E(s.strip(chr(10)))}</pre>'


def row4(goal, where, cli, web, shots, cli_tag="폴더 · CLI"):
    return (f'<div class="four"><div class="c g"><span class="k">① 목표</span>{goal}</div>'
            f'<div class="c w"><span class="k">② 실행 위치 · 명령어</span>{where}</div>'
            f'<div class="c v"><span class="k">③ 확인 (웹 + 폴더 / CLI)</span><div class="cw"><div><span class="tag t2">웹UI</span>{web}</div><div><span class="tag">{cli_tag}</span>{cli}</div></div></div>'
            + (f'<div class="c s"><span class="k">④ 실제 스샷</span><div class="shots">{shots}</div></div>' if shots else '') + '</div>')


def tbl(head, rows):
    h = ''.join(f'<th>{E(x)}</th>' for x in head)
    b = ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in r) + '</tr>' for r in rows)
    return f'<table class="plain"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>'


def flow_svg():
    labels = [("1", "서버 설치", "저장소 · 웹UI 로그인"), ("2", "웹UI 계정", "생성 · 새 계정 로그인"), ("3", "클라이언트 연동", "설치 · 등록 · Online"),
              ("4", "정책 · Full 백업", "주기 · 이미지 저장 확인"), ("5", "Full 복구 검증", "Restore Stick · 파일 소멸")]
    fills = ["#1F3450", "#3F7C7E", "#2D6BB4", "#1F3450", "#3F7C7E"]
    parts = ['<svg viewBox="0 0 1400 240" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="구성 시나리오 전체 흐름">'
             "<style>.a{font:700 20px 'Malgun Gothic',sans-serif;fill:#fff}.b{font:15px 'Malgun Gothic',sans-serif;fill:#fff}.m{font:700 17px 'Malgun Gothic',sans-serif;fill:#1F3450}</style>"
             '<rect width="1400" height="240" fill="#F6F3EE"/><rect x="0" y="0" width="1400" height="240" fill="none" stroke="#E9F0EF" stroke-width="4"/>']
    x0, w, gap = 30, 216, 50
    for i, (n, t, s) in enumerate(labels):
        x = x0 + i * (w + gap)
        parts.append(f'<rect x="{x}" y="60" width="{w}" height="120" fill="{fills[i]}"/>'
                     f'<rect x="{x}" y="60" width="44" height="34" fill="#E9F0EF"/><text x="{x+22}" y="84" class="m" text-anchor="middle">{n}</text>'
                     f'<text x="{x+w/2}" y="132" class="a" text-anchor="middle">{t}</text><text x="{x+w/2}" y="158" class="b" text-anchor="middle">{s}</text>')
        if i < 4:
            parts.append(f'<path d="M{x+w} 120 H{x+w+gap-10}" stroke="#1F3450" stroke-width="4" fill="none"/>'
                         f'<path d="M{x+w+gap-10} 108 V132 H{x+w+gap} V108 Z" fill="#1F3450" stroke="none"/>')
    parts.append('<text x="30" y="36" class="m">단계마다 목표 → 실행/명령어 → 확인(웹 + 폴더/CLI) → 실제 스샷 순서</text>')
    parts.append('</svg>')
    return ''.join(parts)


PB = []

# ----- 0. 큰 그림 -----
PB.append(f'''<section class="screen" id="b0"><h3><span class="fig">0</span>전체 큰 그림 · 구성 시나리오</h3>
<p class="use">서버 1대와 Windows 클라이언트 1대로 Full OS 이미지 백업을 만들고, Restore Stick 으로 되돌려 결과까지 확인하는 5단계.</p>
<div class="svgwrap">{flow_svg()}</div>
{tbl(["항목", "값", "비고"], [
    ["서버", "192.168.96.129 · UrBackup Server 2.5.39", "웹UI http://192.168.96.129:55414/"],
    ["클라이언트", "192.168.96.130 · Windows · 클라이언트 이름 Client", "백업 대상 C: 약 12.2 GB 사용"],
    ["저장소", "C:\\urbackup_store (서버)", "이미지 1회 약 5 GB, 서버 여유 22.2 GB 상태에서 진행"],
    ["복구 도구", "Restore Stick 2.6.0 (ISO)", "VM 호스트 D:\\urbackuptest 에 보관"],
    ["백업 종류", "Full OS 이미지 (C: · ESP · SYSVOL)", "저장 형식 Compressed VHD(.vhdz)"],
])}</section>''')

# ----- 1. 서버 설치 · 저장소 -----
PB.append('<section class="screen" id="b1"><h3><span class="fig">1</span>서버 설치 · 저장소 구성 → 웹UI(:55414) 로그인 확인</h3><p class="use">서버 설치, 저장소 위치 확정, 웹UI 접속 확인까지.</p>')
OS_TABLE = tbl(
    ["OS", "지원 버전", "설치 방식", "필수 패키지 · 구성", "검증 상태"],
    [
        ["Windows Server / Windows 10·11", "Windows Server, Windows 10 · 11", "서버 설치 마법사(.exe) 실행", "관리자 권한, NTFS 저장소 볼륨, 백신 예외, 8.3 이름 생성 해제. 런타임은 설치 파일에 포함", "서버 2.5.39 실측"],
        ["Rocky / RHEL", "8 · 9", "공식 Linux 서버 설치 스크립트 실행", "bash, tar, curl. btrfs 스냅샷 사용 시 btrfs-progs. 나머지 라이브러리는 설치 스크립트가 처리", "공식 문서 기준, 본 실습 미실행"],
        ["Ubuntu", "22.04 · 24.04", "<code>apt install urbackup-server</code> (PPA 또는 공식 .deb)", "urbackup-server 패키지가 의존 패키지 자동 설치", "공식 문서 기준, 본 실습 미실행"],
        ["Debian", "12", "<code>apt install urbackup-server</code>", "urbackup-server 패키지가 의존 패키지 자동 설치", "공식 문서 기준, 본 실습 미실행"],
    ])
PB.append('<p class="use">OS별 지원 버전 · 필수 패키지는 상단 메뉴 <a href="#v-x">Appendix (호환성 리스트)</a> 참조.</p>')
PB.append('<h4>1-2 저장소 위치 3종</h4>' + tbl(
    ["저장소", "Backup storage path 값", "준비 조건", "확인"],
    [
        ["로컬 폴더 (실측)", "<code>C:\\urbackup_store</code>", "서버 C: 여유 공간이 백업 용량 이상", "<code>dir C:\\urbackup_store</code>"],
        ["별도 로컬 디스크", "<code>D:\\urbackup</code>", "NTFS 포맷 볼륨, 서비스 계정 쓰기 권한", "<code>Get-Volume -DriveLetter D</code>"],
        ["NAS", "<code>\\\\NAS\\urbackup</code> (Linux 는 <code>/mnt/nas/urbackup</code>)", "서버 서비스 계정이 접근하는 공유, 이미지 파일 크기 지원 파일시스템", "<code>Test-Path \\\\NAS\\urbackup</code>"],
    ]))
PB.append(row4(
    "UrBackup 서버를 설치하고 저장소 경로를 확정한 뒤, 웹UI 55414 포트가 열리는 상태까지 도달",
    code('''# 서버 192.168.96.129 (Windows) — 관리자 PowerShell
# 1) 설치: 서버 설치 파일 실행 후 마법사 완료 (무인: 설치 파일에 /S 전달)
# 2) 방화벽: 웹UI 와 클라이언트·복구 환경 접속 허용
netsh advfirewall firewall add rule name="UrBackup Web" dir=in action=allow protocol=TCP localport=55414
netsh advfirewall firewall add rule name="UrBackup Client" dir=in action=allow protocol=TCP localport=55415
# 3) 저장소 경로 확정: 웹UI → Settings → General → Server → Backup storage path = C:\\urbackup_store → Save
# 4) 백신 예외·8.3 이름 해제 (Status 경고 배너 해결, 5-3 참조)
fsutil 8dot3name set C: 1'''),
    code('''Get-Service *UrBackup*                                   # Status Running
Get-NetTCPConnection -LocalPort 55414 -State Listen      # 55414 Listen
Test-NetConnection 192.168.96.129 -Port 55414            # TcpTestSucceeded : True
curl.exe -I http://192.168.96.129:55414/                 # HTTP 200
dir C:\\urbackup_store                                    # 백업 시작 후 클라이언트 폴더 생성
# Linux 서버
systemctl status urbackupsrv
ss -ltnp | grep 5541'''),
    '<p>브라우저에서 <code>http://192.168.96.129:55414/</code> 접속 시 Status 화면 표시. 계정이 없으면 로그인 창 없이 바로 열리며 상단에 <code>No admin user created yet</code> 경고 배너 표시(2단계에서 해소). Settings → General → Server 의 Backup storage path 가 <code>C:\\urbackup_store</code> 로 저장된 상태 확인.</p>',
    fig("s1_01_status_before.png", "서버 웹UI :55414 최초 접속 · Status 화면과 경고 배너")
    + fig("s2_01_server_before.png", "Settings → General → Server · 저장 경로 변경 전")
    + fig("s2_02_store_path.png", "Backup storage path 에 C:\\urbackup_store 입력")
    + fig("s2_03_store_saved.png", "Save 후 저장 완료 표시")
    + miss("1단계", "서버 설치 마법사 화면과 설치 직후 Get-Service 출력")
    + miss("1단계", "NAS·별도 디스크를 저장소로 지정한 Backup storage path 화면"),
    ))
PB.append('</section>')

# ----- 2. 웹UI 계정 -----
PB.append('<section class="screen" id="b2"><h3><span class="fig">2</span>웹UI 계정 생성 · 접근 권한 → 새 계정으로 로그인 확인</h3><p class="use">관리자 계정을 만들어 누구나 열리는 상태를 닫음.</p>')
PB.append(row4(
    "관리자 계정 1개와 조회 전용 계정 1개를 만들고 새 계정으로 로그인되는지 확인",
    code('''웹UI → Settings → Users
 1) Create user 클릭
 2) User name = admin01, Password 입력, Rights 항목에서 Administrator(all=all) 선택 → Create
 3) 조회 전용 계정: User name = viewer01, Rights = 클라이언트별 조회 범위만 선택 → Create
 4) 우측 상단 로그아웃 → admin01 로 재로그인

# 비밀번호 분실 시 (서버 콘솔)
urbackupsrv reset-admin'''),
    code('''curl.exe -s -o NUL -w "%{http_code}" http://192.168.96.129:55414/   # 200 (로그인 창 응답)
# 계정 생성 전: 로그인 없이 Status 직접 표시 / 생성 후: 로그인 창 표시'''),
    '<p>Users 표에 생성한 계정 행과 Rights 값 표시. Status 의 <code>No admin user created yet</code> 배너 소멸. 새 계정으로 로그인하면 상단 메뉴가 부여된 권한 범위만큼 표시됨.</p>',
    fig("09_settings_users.png", "Settings → Users · 계정 없음 상태와 Create user 버튼")
    + fig("01_status.png", "Status · No admin user created yet 경고 배너(계정 생성 전)")
    + miss("2단계", "Users 의 Create user 입력 폼과 생성 직후 표")
    + miss("2단계", "새 계정(admin01 · viewer01) 로그인 화면과 로그인 후 상단 메뉴"),
    ))
PB.append('</section>')

# ----- 3. 클라이언트 -----
PB.append('<section class="screen" id="b3"><h3><span class="fig">3</span>클라이언트 설치 → 서버 등록 · 연동 확인</h3><p class="use">Windows 클라이언트 설치, 서버 등록, Online 확인.</p>')
PB.append(row4(
    "클라이언트에 UrBackup Client 를 설치하고 서버 Status 에서 Online 으로 보이게 연동",
    code('''# 설치 파일 받기: 서버 Status 하단 "Download client for Windows"
# 대화형: 설치 파일 실행 → 마법사 완료
# 무인 설치 (관리자 PowerShell)
msiexec /i "UrBackupClient.msi" /qn /l*v C:\\ub_client_install.log
# exe 설치 파일을 받은 경우
.\\UrBackupClient.exe /S

# 같은 망(192.168.96.0/24): 1~2분 안에 서버가 자동 발견
# 다른 대역 · 외부: 서버 Status → Add new client → Internet/active client 로 이름 등록 후
#   클라이언트 설치 시 서버 URL ws://192.168.96.129:55414/socket 입력'''),
    code('''Get-Service UrBackupClientBackend                         # Running
Get-NetTCPConnection -LocalPort 35621 -State Listen       # 35621 Listen
Test-NetConnection 192.168.96.129 -Port 55414             # 서버 도달
Get-Content C:\\ub_client_install.log -Tail 3              # Return value 1 = 설치 성공
# 서버 방화벽·클라이언트 방화벽: 35621/TCP, 35622/UDP 허용'''),
    '<p>서버 Status 표에 클라이언트 행(Computer name <code>Client</code>) 생성, Online 열 <code>Yes</code>. Backups 메뉴에 <code>Client</code> 행 표시. 목록에 안 나오면 Add new client 로 수동 등록.</p>',
    fig("11_add_new_client.png", "Add new client · 수동 등록 두 가지 방식과 서버 식별자")
    + fig("s1_02_backups_before.png", "Backups → Client (ID: 1) · 서버에 등록된 클라이언트의 백업 이력")
    + fig("s1_01_status_before.png", "Status 클라이언트 표 · Client Online=Yes, 마지막 접속 12/22/26 17:09")
    + miss("3단계", "클라이언트 설치 마법사와 .msi /qn 무인 설치 실행·종료 코드 화면")
    + miss("3단계", "클라이언트 PC 에서 Get-Service UrBackupClientBackend 출력과 서비스 화면"),
    ))
PB.append('</section>')

# ----- 4. 정책 · Full 백업 -----
PB.append('<section class="screen" id="b4"><h3><span class="fig">4</span>정책 · 백업 주기 설정 → Full OS 이미지 백업 실행 · 저장 확인</h3><p class="use">이미지 전용 정책을 저장하고 Full 이미지를 수동 실행해 결과 확인.</p>')
PB.append(tbl(["Settings 탭", "설정값", "의미"], [
    ["Client settings → File Backups", "Interval 두 칸 모두 Disable 체크", "파일 백업 끔(이미지 전용)"],
    ["Client settings → Image Backups", "Volumes to backup = C, Interval for full image backups = 14 days, incremental = 1 day", "C: 통째 이미지, 전체 14일·증분 1일 주기"],
    ["Client settings → Image Backups", "Image backup file format = Compressed VHD", "저장 형식 .vhdz"],
]))
PB.append(row4(
    "이미지 전용 정책을 저장한 뒤 Full 이미지 백업을 즉시 실행하고 저장 폴더·주기를 확인",
    code('''웹UI → Settings → Client settings → Client → File Backups
   Interval for incremental/full file backups 의 Disable 체크 → Save
웹UI → Settings → Client settings → Client → Image Backups
   Volumes to backup = C / Interval for full image backups = 14 / incremental = 1 → Save
웹UI → Status → Client 행 메뉴 → "Full image backup" 실행
웹UI → Activities 에서 진행률 확인 (완료까지 약 2분, 4.79 GB)'''),
    code('''# 서버에서 저장 폴더 확인
dir C:\\urbackup_store
dir C:\\urbackup_store\\Client /s | findstr /i "vhdz"      # Image_C_*.vhdz
Get-ChildItem C:\\urbackup_store -Recurse -Filter *.vhdz | Measure-Object Length -Sum
# VM 호스트에서 Restore Stick ISO 보관 폴더 확인
dir D:\\urbackuptest'''),
    '<p>Activities 에 <code>Full image backup · Volume: C:</code> 진행률 표시 후 Last activities 에 완료 행(4.79 GB, 2 min). Backups → Client 의 Image backups 표에 C: 4.79 GB · ESP 12.18 MB · SYSVOL 420.58 MB 행 생성. Settings → Image Backups 에 저장한 주기값 유지.</p>',
    fig("s2_04_file_backup_off.png", "File Backups · 두 주기 Disable")
    + fig("s2_05_image_policy.png", "Image Backups · 볼륨 C, Full 14일, 형식 Compressed VHD")
    + fig("s2_06_saved.png", "Save 후 정책 저장 완료")
    + fig("s3_01_running_start.png", "Activities · Full image backup 시작 (Volume: C:)")
    + fig("s3_02_running.png", "Activities · 진행 중 6.06 / 10.34 GB, 676.73 Mbit/s")
    + fig("s3_06_done.png", "Last activities · Full image backup 완료 12/22/26 17:12")
    + fig("s3_07_image_backups.png", "Backups → Client · Image backups C: 4.79 GB / ESP / SYSVOL")
    + fig("s3_08_status_after.png", "백업 후 Status 화면")
    + miss("4단계", "C:\\urbackup_store 의 Client 폴더와 .vhdz 파일을 보여주는 dir 출력 또는 탐색기 화면")
    + miss("4단계", "D:\\urbackuptest 폴더(Restore Stick ISO) 확인 화면"),
    ))
PB.append('</section>')

# ----- 5. Full 복구 검증 -----
S4 = [
    ("s4_01_restore_grub.png", "GRUB 메뉴 · Start UrBackup Restore (amd64) 항목 선택"),
    ("s4_01b_before_enter.png", "GRUB · Enter 입력 직전 상태"),
    ("s4_02_restore_menu.png", "복구 인터페이스 선택 메뉴 · Graphical / Text"),
    ("s4_03_ui_select.png", "Graphical(modern interface) 선택"),
    ("s4_04_restore_next.png", "Select keyboard layout · United States (us)"),
    ("s4_05_timezone.png", "Select time zone · Server timezone"),
    ("s4_06_configure_restore.png", "Configure restore · client·image·disk 3개 드롭다운 미선택"),
    ("s4_07_client_list.png", "Select client · 서버에서 찾은 Client 목록"),
    ("s4_08_client_selected.png", "Client 선택됨"),
    ("s4_09_image_list.png", "Select image · C: 2026-12-22 00:12 이미지 목록"),
    ("s4_10_image_selected.png", "이미지 선택됨"),
    ("s4_11_disk_list.png", "대상 디스크 목록 · VMware Virtual NVMe 40G (/dev/nvme0n1)"),
    ("s4_12_disk_selected.png", "대상 디스크 선택됨"),
    ("s4_13_after_review.png", "Review restore · 덮어쓰기 경고와 Start restore"),
    ("s4_14_restoring.png", "복구 시작 · C: 871 MB / 11.2 GB, 851 Mbit/s"),
    ("s4_15_progress.png", "복구 진행 · 7.49 GB / 11.2 GB, 903 Mbit/s"),
    ("s4_16_done.png", "sysvol 복구 · Restoring image finished 표시"),
    ("s4_17_finished.png", "복구 100% 완료 · Restart machine / Restore another image"),
    ("s4_18_windows_boot.png", "ISO 분리 후 재부팅 · Windows 잠금화면 표시"),
]
SPLIT = len(PB)
PB.append('<section class="screen" id="b5"><h3><span class="fig">5</span>Full OS 이미지 복구 검증 (Restore Stick)</h3><p class="use">C: 4.79 GB Full 이미지 → Restore Stick 2.6.0 → 100% 복구 → AFTER_BACKUP_WILL_DISAPPEAR.txt EXISTS=False. 모든 장표는 클릭하면 원본 크기로 확대.</p>')
PB.append('<h4>5-1 복구 준비 · 실행</h4>' + row4(
    "백업 이후에 만든 표식 파일이 복구 뒤 사라지는지로 Full 복구 성공을 판정",
    code('''# [백업 이후, 클라이언트] 표식 파일 생성 — 복구되면 사라져야 함
New-Item C:\\AFTER_BACKUP_WILL_DISAPPEAR.txt -ItemType File

# [VM 호스트] Restore Stick ISO 를 D:\\urbackuptest 에 두고 클라이언트 VM CD/DVD 에 연결
#   VM 설정 → CD/DVD → Use ISO image file → D:\\urbackuptest\\<Restore Stick 2.6.0>.iso, Connected 체크
#   부팅 순서 CD 우선

# [클라이언트 VM 부팅 후]
GRUB: Start UrBackup Restore → Graphical → 키보드 us → 시간대 Server timezone
서버 자동 발견(192.168.96.129) → Configure restore:
   Select client = Client / Select image = C: / Select disk = VMware Virtual NVMe 40G
Review → Start restore → 100% → Restart machine

# 재시작 전 ISO 분리, 부팅 순서 하드디스크 우선 (분리하지 않으면 복구 화면 재진입)'''),
    code('''# 복구 후 부팅된 Windows 에서
Test-Path C:\\AFTER_BACKUP_WILL_DISAPPEAR.txt              # False 이면 롤백 성공
# 실측 기록
EXISTS=False  BOOT=2026-12-22T02:42:59  NOW=2026-12-22T02:45:14'''),
    '<p>서버 Activities 에 <code>Image restore · Volume: ESP / SYSVOL / C:</code> 행 3개 기록(각 1~2 min). Restore Stick 화면에서 복구 진행률 100%, 속도 749~903 Mbit/s 표시. 복구 이미지 표기 시각은 Restore Stick 00:12, 서버 웹UI 17:12 로 다르며 시간대 표기 차이로 보임. 복구 대상 C: 이미지는 1개뿐이라 선택 오류 없음.</p>',
    miss("5단계", "복구 후 Windows 에서 Test-Path 결과(EXISTS=False)를 직접 찍은 화면. 수치는 실측 기록 텍스트만 보유")
    ))
HOW4 = {
    "s4_01_restore_grub.png": ("Restore Stick ISO로 부팅한 GRUB 메뉴에서 복구 항목 고르기", "방향키로 Start UrBackup Restore (amd64) 를 강조"),
    "s4_01b_before_enter.png": ("선택 항목 확정 직전 상태 확인", "강조된 항목이 맞는지 보고 Enter 입력"),
    "s4_02_restore_menu.png": ("복구 인터페이스 종류 고르기", "Graphical 과 Text 두 항목 중 하나를 방향키로 선택"),
    "s4_03_ui_select.png": ("Graphical(modern interface) 선택", "해당 항목을 강조하고 Enter 입력"),
    "s4_04_restore_next.png": ("키보드 레이아웃 지정", "United States (us) 선택 후 Next 클릭"),
    "s4_05_timezone.png": ("시간대 지정", "Server timezone 선택 후 Next 클릭"),
    "s4_06_configure_restore.png": ("Configure restore 화면 열기", "client · image · disk 드롭다운 3개가 미선택 상태인지 확인하고 위에서 아래로 차례 지정"),
    "s4_07_client_list.png": ("복구에 쓸 Client 찾기", "Select client 드롭다운을 열어 서버에서 발견한 Client 목록 확인"),
    "s4_08_client_selected.png": ("Client 확정", "목록에서 Client 행을 눌러 선택 상태 확인"),
    "s4_09_image_list.png": ("복구 이미지 찾기", "Select image 드롭다운을 열어 C: 2026-12-22 00:12 이미지 확인"),
    "s4_10_image_selected.png": ("이미지 확정", "C: 이미지 행을 눌러 선택 상태 확인"),
    "s4_11_disk_list.png": ("기록할 대상 디스크 찾기", "Select disk 드롭다운에서 VMware Virtual NVMe 40G (/dev/nvme0n1) 확인"),
    "s4_12_disk_selected.png": ("대상 디스크 확정", "해당 디스크를 선택하고 Next 클릭"),
    "s4_13_after_review.png": ("마지막 확인", "덮어쓰기 경고, 이미지, 대상 디스크를 읽고 Start restore 클릭"),
    "s4_14_restoring.png": ("복구 시작 확인", "C: 871 MB / 11.2 GB, 851 Mbit/s 로 기록이 시작되는지 확인"),
    "s4_15_progress.png": ("진행률 확인", "7.49 GB / 11.2 GB, 903 Mbit/s 로 늘어나는지 확인"),
    "s4_16_done.png": ("마지막 파티션 복구 확인", "sysvol 복구 뒤 Restoring image finished 표시 확인"),
    "s4_17_finished.png": ("복구 100% 확인", "완료 표시를 확인하고 VM 에서 ISO 분리 후 Restart machine 클릭"),
    "s4_18_windows_boot.png": ("복구된 Windows 부팅 확인", "재부팅 뒤 Windows 잠금화면이 뜨면 복구 성공"),
}
PB.append('<h4>5-2 실제 복구 장표 s4_01 ~ s4_18 (한 장씩 · 클릭 확대)</h4>' + ''.join(step(i, HOW4[a][0], HOW4[a][1], a, c) for i, (a, c) in enumerate(S4, 1)))
PB.append('<h4>5-3 서버 · 웹UI 에러 해결</h4>' + tbl(
    ["증상 (화면 표시)", "원인", "해결 명령 · 조작", "확인"],
    [
        ["Status 배너 <code>dos_names_created</code>", "저장소 볼륨의 8.3 짧은 이름 생성이 켜져 있음", "<code>fsutil 8dot3name set C: 1</code> (관리자 프롬프트, 저장소가 C: 가 아니면 글자 변경)", "Status 새로고침 후 배너 소멸"],
        ["Status 배너 <code>No admin user created yet</code>", "웹 관리자 계정 없음", "Settings → Users → Create user (2단계)", "배너 소멸, 로그인 창 표시"],
        ["Status 배너 <code>On-access virus scanner active</code>", "백신이 임시 경로를 실시간 검사", "백신 예외에 <code>C:\\urbackup_store</code> 와 <code>C:\\urbackup_store\\urbackup_tmp_files</code> 추가. Defender: <code>Add-MpPreference -ExclusionPath \"C:\\urbackup_store\"</code>", "이미지 백업이 중단 없이 완료"],
        ["Client Online=No, 목록 미표시", "클라이언트 서비스 중지, 방화벽, 다른 대역", "<code>Restart-Service UrBackupClientBackend</code>, 35621/TCP·35622/UDP 허용, Add new client 수동 등록", "Status Online=Yes"],
        ["웹UI 접속 불가", "서버 서비스 중지, 55414 차단", "서비스 시작, 방화벽 55414/TCP 허용, 서버에서 <code>http://localhost:55414</code> 확인", "Status 표시"],
        ["관리자 비밀번호 분실", "-", "서버 콘솔 <code>urbackupsrv reset-admin</code>", "Users 에서 재설정"],
        ["이미지 백업 실패 · 저장소 부족", "서버 C: 여유 부족, 임시 공간 소진", "Backups → Client → 옛 이미지 Delete 후 재실행. Activities 에 <code>Deleting full image backup</code> 기록", "Last activities 완료 행, Used Storage 음수 값은 삭제분"],
        ["복구 PC 가 서버를 못 찾음", "복구 환경 네트워크, 버전 차이(서버 2.5.39, Restore Stick 2.6.0)", "서버 IP 직접 입력, 55415/TCP 확인. 이번 실측은 자동 발견 성공", "Select client 목록에 Client 표시"],
        ["복구 후 다시 복구 화면 진입", "ISO 연결 유지, CD 우선 부팅", "ISO 분리, 부팅 순서 하드디스크 우선", "Windows 로그인 화면 표시"],
    ]))
PB.append('<div class="shots">'
          + fig("01_status.png", "Status · 경고 배너 3종(dos_names_created · No admin user · 실시간 바이러스 검사)")
          + fig("02_activities.png", "Activities · Deleting full image backup / Image restore 기록")
          + fig("s3_07_image_backups.png", "Backups → Client · 이미지 Delete 버튼 위치")
          + miss("에러 해결", "8.3 이름 해제·백신 예외 적용 뒤 경고 배너가 사라진 Status 화면. 보유 캡처(s3_08)는 dos_names_created 배너가 남은 상태")
          + '</div>')
PB.append('</section>')
PARTB = '\n'.join(PB[:SPLIT])
RECOV = '\n'.join(PB[SPLIT:])

APPX = ('''<section class="screen" id="appx"><h3><span class="fig">A</span>호환성 리스트 · OS별 지원 버전 · 패키지</h3><p class="use">지원 버전은 UrBackup 공식 문서 기준. 마지막 열에 이번 실습(서버 2.5.39 · Windows 클라이언트 · Restore Stick 2.6.0)에서 직접 확인했는지 표기.</p>
<h4>A-1 서버</h4>''' + OS_TABLE + '''<h4>A-2 클라이언트</h4>''' + tbl(
    ["OS", "지원 버전", "설치 방식", "필수 구성", "검증 상태"],
    [
        ["Windows", "Windows 10 · 11, Windows Server", "클라이언트 설치 파일(.exe) 실행", "서버 접속 허용 방화벽(TCP 35621 · UDP 35622), 이미지 백업 시 VSS 사용", "클라이언트 실측 (Full 이미지 백업·복구)"],
        ["Linux", "Rocky / RHEL 8 · 9, Ubuntu 22.04 · 24.04, Debian 12", "공식 Linux 클라이언트 설치 스크립트 실행", "파일 백업 위주. 이미지 백업은 LVM 스냅샷 또는 dattobd 필요", "공식 문서 기준, 본 실습 미실행"],
    ]) + '''<h4>A-3 복구 도구 (Restore Stick)</h4>''' + tbl(
    ["항목", "내용", "비고", "검증 상태"],
    [
        ["Restore Stick", "2.6.0 (amd64 ISO)", "서버 2.5.39 와 버전이 달라도 서버 자동 발견 성공", "실측"],
        ["복구 대상", "Windows 이미지 백업 (ESP · SYSVOL · C:)", "대상 디스크는 전체 덮어쓰기. 용량은 원본 이상", "실측"],
        ["복구 대상", "Linux 이미지 백업", "같은 Restore Stick 사용", "공식 문서 기준, 본 실습 미실행"],
    ]) + '''<p class="use">마이너 버전별 추가 의존성은 설치 스크립트 · 패키지 관리자가 자동 설치함.</p></section>''')

EXTRA_CSS = '''
table.plain{margin-top:10px}table.plain td{vertical-align:top}
.four{display:grid;grid-template-columns:1fr 1.4fr;gap:0;border:1px solid #cfd8d5;margin:14px 0}
.four .c{padding:12px 14px;border:1px solid #e1e8e5;min-width:0}.four .s{grid-column:1/-1}.four .v{grid-column:1/-1}
.k{display:block;background:var(--navy);color:#fff;font-weight:700;font-size:13px;padding:2px 10px;margin:-12px -14px 10px;}
.four .g .k{background:var(--sage)}.four .v .k{background:var(--blue)}
.cw{display:grid;grid-template-columns:1fr 1fr;gap:12px}.cw>div{min-width:0}
.tag{display:inline-block;background:var(--navy);color:#fff;font-weight:700;font-size:12px;padding:1px 10px;margin-bottom:6px}.tag.t2{background:var(--sage)}
.shots{display:flex;flex-direction:column;gap:16px}.bf{margin:0;width:100%;border:1px solid #cfd8d5;background:#fff}.bf img{display:block;width:100%;height:auto;cursor:zoom-in}
.stp{margin:22px 0;padding-top:4px;break-inside:avoid}.stp .sh{display:flex;gap:14px;align-items:flex-start;margin-bottom:10px}.stp .sh p{margin:0 0 2px;font-size:16px}.stp .sh b{color:var(--sage);margin-right:8px}
.sn{flex:none;width:38px;height:38px;border-radius:50%;background:var(--blue);color:#fff;text-align:center;line-height:38px;font-weight:700;font-size:17px}
.view{display:none}.view.on{display:block}nav a.cur{background:var(--sage)}
.bf figcaption{padding:6px 10px;font-size:13px;background:var(--mint)}
.bmiss{width:100%;border:2px dashed var(--blue);background:#F6F3EE;padding:14px;font-size:14px}
.four pre{margin:0 0 8px}.four table{margin-top:0}
#lb{display:none;position:fixed;inset:0;z-index:50;background:rgba(20,35,58,.92);overflow:auto;cursor:zoom-out;text-align:center}
#lb img{max-width:none;width:auto;max-height:none;margin:24px auto;display:block;border:2px solid #fff}
#lb.on{display:block}
'''


# ---------------- 조립 ----------------
parts, toc = [], []
idx = 0
for gid, gname, items in ORDER:
    toc.append(f'<li><b>{E(gname)}</b> ' + ' · '.join(f'<a href="#{img[:-4]}">{E(t)}</a>' for _, img, t, _ in items) + '</li>')
    parts.append(f'<h2 class="grp" id="{gid}">{E(gname)}</h2>')
    for pk, img, t, pu in items:
        idx += 1
        parts.append(screen_html(idx, pk, img, t, pu))
total_screens = idx

CSS = '''
:root{--bg:#F6F3EE;--card:#FFFFFF;--navy:#1F3450;--sage:#3F7C7E;--mint:#E9F0EF;--blue:#2D6BB4}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:var(--bg);color:var(--navy);font:15px/1.65 'Malgun Gothic',sans-serif}
nav{position:sticky;top:0;z-index:20;background:var(--navy);display:flex;flex-wrap:wrap;gap:0 4px;padding:0 24px}
nav a{color:#fff;text-decoration:none;padding:13px 16px;font-weight:700;font-size:14px}nav a:hover{background:var(--sage)}
main{max-width:1440px;margin:0 auto;padding:32px 24px}
h1{margin:0 0 4px;font-size:30px}.lead{color:var(--sage);margin:0 0 20px;font-weight:700}
.part{font-size:26px;margin:48px 0 8px;padding:14px 18px;background:var(--navy);color:#fff}
h2.grp{font-size:22px;margin:36px 0 12px;border-left:6px solid var(--blue);padding-left:12px}
section.screen{background:var(--card);border:1px solid #d9dfdc;padding:22px 24px;margin-bottom:26px;scroll-margin-top:60px}
h3{margin:0 0 6px;font-size:19px}.fig{display:inline-block;min-width:38px;margin-right:10px;padding:1px 8px;background:var(--sage);color:#fff;font-size:14px;text-align:center}
h4{margin:20px 0 8px;font-size:16px;color:var(--sage)}.use{margin:0 0 14px;color:#4a5f78}
svg{width:100%;height:auto;display:block}.svgwrap{border:1px solid #cfd8d5}
table{width:100%;border-collapse:collapse;margin-top:16px;font-size:14px}th{background:var(--navy);color:#fff;text-align:left;padding:8px 12px}td{padding:8px 12px;border-bottom:1px solid var(--mint);vertical-align:top}
tbody tr:nth-child(even){background:var(--mint)}
.nb{display:inline-block;width:28px;height:28px;border-radius:50%;background:var(--navy);color:#fff;text-align:center;line-height:28px;font-size:14px}
.pl{background:var(--sage);color:#fff;border-radius:14px;padding:3px 12px;font-weight:700;font-size:13px;white-space:nowrap}
.shot{position:relative;border:1px solid #cfd8d5;overflow:hidden;background:#fff}.shot img{display:block;width:100%;height:auto}
.pin{position:absolute;transform:translate(-50%,-50%);width:19px;height:19px;border-radius:50%;background:var(--navy);color:#fff;border:1.5px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.45);font:700 10.5px/16px sans-serif;text-align:center;font-style:normal;cursor:pointer;transition:transform .15s}
.pin:hover{transform:translate(-50%,-50%) scale(1.25);z-index:5}
.pin.hl{background:var(--blue);box-shadow:0 0 0 6px rgba(45,107,180,.35),0 2px 6px rgba(0,0,0,.45)}
.pg{cursor:pointer}.pg.hl circle{fill:#2D6BB4;stroke-width:4}
tr[data-n]{cursor:pointer}tr.hl{background:#cfe0f3!important;outline:2px solid var(--blue);outline-offset:-2px}
pre{background:#14233a;color:#e6edf5;padding:14px 16px;overflow:auto;font:13px/1.55 Consolas,monospace;white-space:pre}code{background:var(--mint);padding:1px 6px;font:13px Consolas,monospace}
.toc{background:var(--card);border:1px solid #d9dfdc;padding:18px 24px}.toc ul{margin:0;padding-left:18px}.toc li{margin:6px 0}.toc a{color:var(--blue);margin-right:2px}
.pbtn{float:right;background:var(--blue);color:#fff;border:0;padding:8px 16px;font:700 14px 'Malgun Gothic';cursor:pointer}
@page{size:A4;margin:12mm}
''' + EXTRA_CSS + '''
@media print{
 *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
 body{background:#fff;font-size:10pt}nav,.pbtn,#lb{display:none!important}main{max-width:none;padding:0}
 section.screen{border:0;padding:0;margin:0 0 8mm}.screen .shot,.bf,.four .c,.svgwrap{break-inside:avoid}.part{break-before:page;margin-top:0}
 h2.grp{break-after:avoid}h3{break-after:avoid}h4{break-after:avoid}tr{break-inside:avoid}table{font-size:9pt}th,td{padding:4px 8px}
 pre{white-space:pre-wrap;background:#f1f3f6;color:#111;border:1px solid #ccd}.toc{border:0;padding:0}
 .view{display:block!important}.bf{width:100%}
}
'''
JS = '''
var timers={};
function hl(el){if(!el)return;el.classList.add('hl');clearTimeout(timers[el.id]);timers[el.id]=setTimeout(function(){el.classList.remove('hl')},2000)}
function jump(g,n,from){var pin=document.getElementById('p-'+g+'-'+n),row=document.getElementById('r-'+g+'-'+n);
 var t=from==='pin'?row:pin;if(t)t.scrollIntoView({behavior:'smooth',block:'center'});hl(pin);hl(row)}
var views=[].slice.call(document.querySelectorAll('.view')),navs=[].slice.call(document.querySelectorAll('nav a'));
function route(){var h=decodeURIComponent(location.hash.slice(1))||'v-overview',t=document.getElementById(h)||views[0];
 var v=t.classList.contains('view')?t:t.closest('.view');views.forEach(function(x){x.classList.toggle('on',x===v)});
 navs.forEach(function(a){a.classList.toggle('cur',a.getAttribute('href')==='#'+v.id)});
 if(t===v)window.scrollTo(0,0);else t.scrollIntoView();}
window.addEventListener('hashchange',route);route();
document.querySelectorAll('.pin,.pg').forEach(function(e){e.addEventListener('click',function(){jump(e.dataset.g,e.dataset.n,'pin')})});
document.querySelectorAll('tr[data-n]').forEach(function(e){e.addEventListener('click',function(){jump(e.dataset.g,e.dataset.n,'row')})});
var lb=document.getElementById('lb'),lbi=lb.querySelector('img');
document.querySelectorAll('.bf img').forEach(function(i){i.addEventListener('click',function(){lbi.src=i.dataset.full||i.src;lb.classList.add('on')})});
lb.addEventListener('click',function(){lb.classList.remove('on')});
document.addEventListener('keydown',function(e){if(e.key==='Escape')lb.classList.remove('on')});
'''
doc = f'''<!doctype html><html lang="ko"><meta charset="utf-8"><title>UrBackup 운영 매뉴얼 v3 완결판</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>{CSS}</style>
<nav><a href="#v-overview">개요</a><a href="#v-a">Part A</a><a href="#v-b">Part B (서버 클라이언트 연동 방법)</a><a href="#v-r">복구 테스트</a><a href="#v-x">Appendix (호환성 리스트)</a></nav>
<main>
<button class="pbtn" onclick="window.print()">PDF 인쇄 (A4)</button>
<h1>UrBackup 백업 서버 · Full OS 이미지 복구 매뉴얼</h1><p class="lead">v3 완결판 · UrBackup Server 2.5.39 · Windows 서버·클라이언트 · 2026-12-23</p>
<div class="view" id="v-overview"><div class="toc"><b>구성</b><ul><li><b>개요</b> <a href="#hub">구성도 · 포트 55413~55415 / 35621~35623</a></li><li><b>Part A 웹UI 전체 레퍼런스</b> 화면 {total_screens}장 · 설정 항목 {len(PINCHECK)}개</li>{''.join(toc)}<li><b>Part B 서버 클라이언트 연동 방법</b> <a href="#b0">0 큰 그림</a> · <a href="#b1">1 서버 설치·저장소</a> · <a href="#b2">2 웹UI 계정</a> · <a href="#b3">3 클라이언트 연동</a> · <a href="#b4">4 정책·Full 백업</a> · <a href="#v-r">복구 테스트 (Full 복구 검증·에러 해결)</a></li><li><b>Appendix</b> <a href="#v-x">호환성 리스트</a></li></ul></div>
{HUB}</div>
<div class="view" id="v-a"><h1 class="part" id="partA">Part A · 웹UI 전체 레퍼런스</h1>
{''.join(parts)}</div>
<div class="view" id="v-b"><h1 class="part" id="partB">Part B · 서버 클라이언트 연동 방법</h1>
{PARTB}</div>
<div class="view" id="v-r"><h1 class="part">복구 테스트 · Full 백업 · 복구 검증</h1>
{RECOV}</div>
<div class="view" id="v-x"><h1 class="part">Appendix · 호환성 리스트</h1>
{APPX}</div>
</main><div id="lb"><img alt="확대"></div><noscript><style>.view{{display:block}}</style></noscript><script>{JS}</script></html>'''

if OUT.exists():
    shutil.rmtree(OUT)
(OUT / "assets").mkdir(parents=True)
need = {img for _, _, its in ORDER for _, img, _, _ in its} | USED
for f in sorted(need):
    shutil.copy2(ASSETS / f, OUT / "assets" / f)
(OUT / "index.html").write_text(doc, encoding="utf-8")
(OUT / "missing_captures.txt").write_text("\n".join(f"{i}. [{a}] {b}" for i, (a, b) in enumerate(MISSING, 1)) + "\n", encoding="utf-8")
(OUT / "preview_open.bat").write_text('@echo off\r\nstart "" "%~dp0index.html"\r\n', encoding="ascii")

# ---------------- 검증 ----------------
close = sum(1 for i, a in enumerate(PINLOG) for b in PINLOG[i + 1:] if a[0] == b[0] and math.hypot(a[2] - b[2], a[3] - b[3]) < MIN_DIST - 0.01)
# 핀 ↔ 표 1:1 (HTML 재파싱)
pin_map = {(g, n): t for g, n, t in re.findall(r'<i class="pin" id="p-[^"]+" data-g="([^"]+)" data-n="(\d+)"[^>]*title="([^"]*)"', doc)}
row_map = {(g, n): t for g, n, t in re.findall(r'<tr id="r-[^"]+" data-g="([^"]+)" data-n="(\d+)"><td><b class="nb">\d+</b></td><td>(.*?)</td>', doc) if g != "hub"}
mismatch = [k for k in set(pin_map) | set(row_map) if k not in pin_map or k not in row_map or html.unescape(pin_map[k]) != html.unescape(row_map[k])]
BAN = ["니다", "세요", "주의", "권장", "조언", "VNC", "vmrun", "AI", "인공지능"]
text_only = re.sub(r"<[^>]+>", " ", doc)
ban_hits = {w: text_only.count(w) for w in BAN if w in text_only}
print("화면", total_screens, "핀(항목)", len(pin_map), "표 행", len(row_map))
print("핀 겹침(<%dpx):" % MIN_DIST, close, "| 핀↔표 불일치:", len(mismatch), mismatch[:5])
print("금칙어:", ban_hits or "0건", "| 누락 캡처", len(MISSING))
print("미사용 캡처:", sorted(set(p.name for p in ASSETS.glob("*.png")) - need))
