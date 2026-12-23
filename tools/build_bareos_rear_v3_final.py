"""Bareos+ReaR v3 완결판 빌더 (시안 승인 디자인 -> 36화면 + Part B).
사용: python tools/build_bareos_rear_v3_final.py
입력: D:/shorts_preview/astryx_bareos_rear_v3 (coords.json, assets), astryx_bareos_rear_v3_preview(index.html 허브 SVG)
출력: D:/shorts_preview/astryx_bareos_rear_v3_final
"""
import json, re, shutil, html
from pathlib import Path

SRC = Path(r"D:\shorts_preview\astryx_bareos_rear_v3")
PRE = Path(r"D:\shorts_preview\astryx_bareos_rear_v3_preview")
OUT = Path(r"D:\shorts_preview\astryx_bareos_rear_v3_final")
E = html.escape

coords = json.loads((SRC / "coords.json").read_text(encoding="utf-8"))
SHOTS = {s["key"]: s for s in coords["shots"]}

TABS = ["Dashboard", "Jobs", "Restore", "Clients", "Schedules", "Storages", "Director", "Analytics"]
TAB_FN = {
    1: ("24시간 작업 집계와 최근 작업 상태 화면", "로그인 직후 기본 진입 화면"),
    2: ("작업 목록, 실행, 재실행, 타임라인 화면", "최신 ID 순 정렬"),
    3: ("복구 마법사. Client → 시점 → 파일 → 복구 위치 순서", "6단계 진행"),
    4: ("백업 대상 서버(File Daemon) 목록과 상세", "등록 2대"),
    5: ("백업 실행 시각 규칙 목록과 상태", "규칙 2개 Enabled"),
    6: ("디바이스, 풀, 볼륨, 오토체인저 확인", "File 디바이스 1개"),
    7: ("서버 상태, 메시지, 카탈로그 관리, 구독 정보", "하위 탭 Status 기본"),
    8: ("작업 이력 통계 화면", "기간 기본값 사용"),
}
CUR = {"01": 1, "02": 2, "03": 3, "06": 3, "07": 2}
def cur_tab(key):
    if key.startswith("04_"):
        for kw, n in (("clients", 4), ("schedules", 5), ("storages", 6), ("director", 7), ("analytics", 8)):
            if key.startswith("04_" + kw):
                return n
        return 0
    return CUR.get(key[:2], 0)

# (key) -> (그룹, 제목, 용도 한 줄)
ORDER = [
    ("A0", "로그인·Dashboard", [
        ("00_login", "로그인", "Director 콘솔 사용자로 WebUI에 인증하는 첫 화면. 계정은 admin, 비밀번호는 문서에 마스킹 표기."),
        ("01_dashboard", "Dashboard", "최근 24시간 작업 결과를 요약하는 기본 진입 화면."),
    ]),
    ("A1", "Jobs (6)", [
        ("02_jobs", "Jobs 목록", "백업·복구 작업 이력 조회. 행 오른쪽 버튼으로 상세·재실행·복구 진입."),
        ("02_jobs_actions", "Jobs · Actions", "선택한 작업의 일괄 처리(취소·삭제) 화면."),
        ("02_jobs_run", "Jobs · Run", "등록된 Job을 즉시 수동 실행하는 화면."),
        ("02_jobs_rerun", "Jobs · Rerun", "이전 작업을 같은 설정으로 재실행하는 화면."),
        ("02_jobs_timeline", "Jobs · Timeline", "작업 실행 시간을 시간축으로 표시해 겹침 확인."),
        ("02_jobs_detail", "Job 상세", "작업 1건의 요약과 실행 로그."),
    ]),
    ("A2", "Clients (3 + 상세 1)", [
        ("04_clients", "Clients", "백업 대상 서버 목록."),
        ("04_clients_show", "Clients · Show", "클라이언트 등록 설정 표시."),
        ("04_clients_timeline", "Clients · Timeline", "클라이언트별 작업 시간축."),
        ("04_clients_detail", "Client 상세", "클라이언트 1대의 정보."),
    ]),
    ("A3", "Schedules (3)", [
        ("04_schedules", "Schedules", "백업 실행 규칙 목록."),
        ("04_schedules_status", "Schedules · Status", "다음 실행 예정 작업 표시."),
        ("04_schedules_show", "Schedules · Show", "스케줄 이름·상태·Run 지시 표시. WeeklyCycle: Full 1st Sat 21:00 / Differential 2nd-5th Sat 21:00 / Incremental Mon-Fri 21:00. WeeklyCycleAfterBackup: Full Mon-Fri 21:10."),
    ]),
    ("A4", "Storages (5)", [
        ("04_storages", "Storages", "저장소 하위 탭 진입 화면."),
        ("04_storages_devices", "Storages · Devices", "Storage Daemon 디바이스 목록. File 디바이스 1개 Enabled."),
        ("04_storages_pools", "Storages · Pools", "볼륨 묶음(풀) 목록."),
        ("04_storages_volumes", "Storages · Volumes", "실제 백업 볼륨 파일 목록."),
        ("04_storages_autochangers", "Storages · Autochangers", "테이프 오토체인저 목록. 파일 저장소 환경에서는 비어 있음."),
    ]),
    ("A5", "Director (5)", [
        ("04_director", "Director", "Director 하위 탭 진입 화면."),
        ("04_director_status", "Director · Status", "Director 이름·버전·실행 중 작업 표시."),
        ("04_director_messages", "Director · Messages", "Director가 남긴 최근 메시지 표시."),
        ("04_director_catalog_maintenance", "Director · Catalog Maintenance", "카탈로그 DB 정리 작업 화면."),
        ("04_director_subscription", "Director · Subscription", "구독 상태 안내 화면."),
    ]),
    ("A6", "Analytics · User Settings · ACLs", [
        ("04_analytics", "Analytics", "작업 이력 통계."),
        ("04_settings", "User Settings", "사용자별 화면 설정."),
        ("04_acls", "ACLs", "로그인 사용자에게 허용된 Job·Client·Command 권한 목록."),
    ]),
    ("A7", "Restore (1~6 + 복구 완료 로그)", [
        ("03_restore_blank", "Restore 0 · 시작 화면", "복구 마법사 진입 화면. 모든 항목 미선택 상태."),
        ("06_restore_client", "Restore 1 · Client 선택", "복구할 백업 Client 선택."),
        ("06_restore_jobmenu", "Restore 2 · Job/시점 목록", "복구 시점이 될 Job 선택."),
        ("06_restore_tree", "Restore 3 · 파일 트리(루트)", "백업 파일 트리 루트 표시."),
        ("06_restore_files", "Restore 4 · 하위 폴더의 파일", "폴더 진입 후 파일 목록 표시."),
        ("06_restore_checked", "Restore 5 · 파일 체크", "복구할 파일 체크. 체크 후 RESTORE 버튼 활성."),
        ("06_restore_dest", "Restore 6 · 복구 위치", "복구 대상 Client·경로·덮어쓰기 정책 지정 후 실행."),
        ("07_restore_done", "복구 완료 · Job 상세/로그", "RestoreFiles Job의 완료 요약과 로그."),
    ]),
]

# 탭 외 핀(n>8 또는 탭 외) 설명: key -> {n: (기능, 기본값)}
D = {
 "00_login": {1: ("Director 콘솔 사용자명 입력", "admin"), 2: ("콘솔 사용자 비밀번호 입력", "●●●●●●●● (마스킹)"), 3: ("LOGIN 버튼. 인증 성공 시 Dashboard 이동", "Director bareos-dir 고정")},
 "01_dashboard": {9: ("현재 연결된 Director 이름", "포트 9101 접속 대상"), 10: ("24시간 요약 수동 갱신 버튼", "자동 갱신 3초 간격")},
 "02_jobs": {9: ("Show 탭. 작업 목록 표시", "기본 탭"), 10: ("Actions 탭. 일괄 취소·삭제", "-"), 11: ("Run 탭. 수동 실행", "-"), 12: ("Rerun 탭. 재실행", "-"), 13: ("Timeline 탭. 시간축 표시", "-"),
            14: ("상세 보기 버튼. Job 상세·로그 화면 이동", "행마다 1개"), 15: ("재실행 버튼. 같은 설정으로 Job 재실행", "행마다 1개"), 16: ("복구 버튼. Restore 마법사로 이동", "행마다 1개")},
 "02_jobs_actions": {9: ("Actions 탭. 선택 작업 취소·삭제", "현재 화면")},
 "02_jobs_run": {9: ("Run 탭. Job·Level 지정 후 즉시 실행", "Level은 Job 기본값 사용")},
 "02_jobs_rerun": {9: ("Rerun 탭. 선택 작업 재실행", "같은 설정 재사용")},
 "02_jobs_timeline": {9: ("Timeline 탭. 작업별 막대 표시", "기간 기본값 사용")},
 "02_jobs_detail": {9: ("Job Summary. Job ID·Client·Level·Status·시작·종료·바이트 표시", "항목 고정"), 10: ("Actions(Rerun). 같은 Job 재실행", "-"), 11: ("Job Log. 실행 로그 전문", "마지막 줄에서 결과 확인"), 12: ("Back to Jobs. 목록 복귀 버튼", "-")},
 "03_restore_blank": {9: ("Backup Client 선택", "미선택"), 10: ("Backup Job 선택", "미선택"), 11: ("Restore to Client. 복구 대상 Client", "원본 Client"), 12: ("Restore Job 선택", "RestoreFiles"),
                      13: ("Restore to (Where). 복구 경로", "빈 값은 원위치"), 14: ("Replace Policy. 덮어쓰기 정책", "Always"), 15: ("RESTORE 실행 버튼", "파일 선택 전 비활성"), 16: ("RESET 버튼. 입력 초기화", "-")},
 "04_clients": {9: ("Show 탭. 클라이언트 설정 표시", "-"), 10: ("Timeline 탭. 클라이언트별 시간축", "-"), 11: ("목록 행. 클릭 시 Client 상세 이동", "등록 2대")},
 "04_clients_show": {9: ("Show 탭. 등록 설정 표시", "현재 화면")},
 "04_clients_timeline": {9: ("Timeline 탭. 작업 시간축", "현재 화면")},
 "04_clients_detail": {},
 "04_schedules": {9: ("Status 탭. 다음 실행 예정", "-"), 10: ("Show 탭. Run 지시 표시", "-"), 11: ("목록 행. 스케줄 1건", "2개 Enabled")},
 "04_schedules_status": {9: ("Status 탭. 예정 작업 목록", "현재 화면")},
 "04_schedules_show": {9: ("Show 탭. Run 지시 문구", "현재 화면")},
 "04_storages": {9: ("Devices 탭. 디바이스 목록", "기본 탭"), 10: ("Pools 탭. 풀 목록", "-"), 11: ("Volumes 탭. 볼륨 목록", "-"), 12: ("Autochangers 탭", "-"), 13: ("목록 행. File 디바이스", "Enabled")},
 "04_storages_devices": {9: ("Devices 탭. Name·Address·Media Type·Autochanger·Status", "현재 화면")},
 "04_storages_pools": {9: ("Pools 탭. 풀 이름·볼륨 수·보관 설정", "현재 화면")},
 "04_storages_volumes": {9: ("Volumes 탭. 볼륨 이름·상태·크기", "현재 화면")},
 "04_storages_autochangers": {9: ("Autochangers 탭", "현재 화면")},
 "04_director": {9: ("Status 탭. 서버 상태", "기본 탭"), 10: ("Messages 탭. Director 메시지", "-"), 11: ("Catalog Maintenance 탭", "-"), 12: ("Subscription 탭", "-"), 13: ("목록 행. Director 항목", "bareos-dir")},
 "04_director_status": {9: ("Status 탭. 이름·버전·시작 시각", "현재 화면")},
 "04_director_messages": {9: ("Messages 탭. 최근 메시지", "현재 화면")},
 "04_director_catalog_maintenance": {9: ("Catalog Maintenance 탭. DB 정리 화면", "현재 화면")},
 "04_director_subscription": {9: ("Subscription 탭. 구독 안내", "현재 화면")},
 "04_analytics": {9: ("목록 행. 통계 항목", "기간 기본값 사용")},
 "04_settings": {}, "04_acls": {},
 "06_restore_client": {9: ("선택한 Client", "복구 원본 Client"), 10: ("Backup Job 목록", "Client 선택 후 표시")},
 "06_restore_jobmenu": {9: ("시점 목록. Job ID·시작 시각 표시", "최신 시점 위쪽"), 10: ("목록 항목. 클릭 시 해당 시점 선택", "Merge all 아님, 단일 Job 선택")},
 "06_restore_tree": {9: ("파일 트리 영역", "루트 / 표시"), 10: ("폴더 이름. 클릭 시 하위 진입", "-"), 11: ("전체 선택 체크", "해제"), 12: ("Backup Job 표시", "선택한 Job")},
 "06_restore_files": {9: ("파일 목록 영역", "하위 폴더 내용"), 10: ("f1.bin 체크", "해제"), 11: ("f2.bin 체크", "해제"), 12: ("f3.bin 체크", "해제")},
 "06_restore_checked": {9: ("체크된 f1.bin", "체크"), 10: ("체크된 f2.bin", "체크"), 11: ("RESTORE 버튼(활성)", "파일 1개 이상 체크 시 활성")},
 "06_restore_dest": {9: ("Restore to Client", "원본 Client"), 10: ("Restore to (Where). 복구 경로", "별도 경로 지정 시 원본 보호"), 11: ("Replace Policy", "Always"), 12: ("RESTORE 실행 버튼", "클릭 시 RestoreFiles Job 생성")},
 "07_restore_done": {9: ("Job Summary. Type R, Status Successful 확인", "항목 고정"), 10: ("Actions(Rerun)", "-"), 11: ("Job Log(완료 로그)", "마지막 줄 Termination: Restore OK"), 12: ("Back to Jobs", "-")},
}
# 탭 이름 외 단독 라벨(상단 메뉴 밖 핀) 처리 - settings/acls/client detail은 탭 핀만 존재

PINLOG = []
def make_rows(key, shot):
    ct = cur_tab(key)
    rows = []
    for p in shot["pins"]:
        n = p["n"]
        if n <= 8 and p["label"] == "탭 " + TABS[n - 1]:
            fn, df = TAB_FN[n]
            if n == ct:
                rows.append((n, "상단 메뉴 " + TABS[n - 1], "현재 화면. " + fn, "현재 선택된 탭"))
            else:
                rows.append((n, "상단 메뉴 " + TABS[n - 1], fn, "클릭 시 이동"))
        else:
            fn, df = D[key][n]
            rows.append((n, p["label"], fn, df))
    return rows

def crop_h(shot):
    ymax = max(p["y_pct"] * shot["h"] / 100 for p in shot["pins"])
    return min(shot["h"], max(1080, int(ymax + 100)))

DISP_W = 1340.0   # 화면 표시 폭 기준(px). main 최대폭 1440 - 패딩 - 섹션 패딩
MIN_DIST = 22.0   # 핀 중심 간 최소 거리(px)
def place_pins(shot, H):
    """핀 중심(표시 px). 탭 핀은 메뉴 글씨 아래 바깥으로, 나머지는 겹치면 후보 오프셋으로 이동."""
    sc = DISP_W / shot["w"]
    placed = []
    for p in shot["pins"]:
        b = p["box"]
        if p["label"].startswith("탭 ") and p["n"] <= 8:
            x, y = (b["x"] + b["w"] / 2) * sc, (b["y"] + b["h"]) * sc + 7
        else:
            x, y = p["x_pct"] / 100 * shot["w"] * sc, p["y_pct"] / 100 * shot["h"] * sc
        cands = [(0, 0)]
        for r in (MIN_DIST + 2, 2 * MIN_DIST + 4, 3 * MIN_DIST + 6):
            cands += [(r, 0), (-r, 0), (0, r), (0, -r), (r*.71, r*.71), (-r*.71, r*.71), (r*.71, -r*.71), (-r*.71, -r*.71)]
        for dx, dy in cands:
            nx, ny = x + dx, y + dy
            if all(((nx - q[0]) ** 2 + (ny - q[1]) ** 2) ** .5 >= MIN_DIST for q in placed):
                x, y = nx, ny
                break
        placed.append((x, y))
    return placed, sc

def screen_html(idx, key, title, purpose):
    s = SHOTS[key]
    H = crop_h(s)
    W = s["w"]
    pins, rows = [], []
    pos, sc = place_pins(s, H)
    for (n, loc, fn, df), p, (px, py) in zip(make_rows(key, s), s["pins"], pos):
        assert n == p["n"]
        left = px / sc / s["w"] * 100
        top = py / sc / H * 100
        PINLOG.append((key, n, px, py))
        pins.append(f'<i class="pin" id="p-{key}-{n}" data-g="{key}" data-n="{n}" style="left:{left:.2f}%;top:{top:.2f}%" title="{E(p["label"])}">{n}</i>')
        rows.append(f'<tr id="r-{key}-{n}" data-g="{key}" data-n="{n}"><td><b class="nb">{n}</b></td><td>{E(loc)}</td><td>{E(fn)}</td><td>{E(df)}</td></tr>')
    return f'''<section class="screen" id="{key}"><h3><span class="fig">{idx:02d}</span>{E(title)}</h3><p class="use">{E(purpose)}</p>
<div class="shot" style="aspect-ratio:{W}/{H}"><img src="assets/{key}.png" alt="{E(title)} 화면">{''.join(pins)}</div>
<table><thead><tr><th style="width:56px">번호</th><th style="width:200px">위치</th><th>기능</th><th style="width:230px">기본값</th></tr></thead><tbody>{''.join(rows)}</tbody></table></section>'''

# ---------------- 개요 허브(SVG는 승인 시안 그대로, 노드 번호에 클릭 그룹 부여) ----------------
pre = (PRE / "index.html").read_text(encoding="utf-8")
svg = re.search(r"<svg viewBox=\"0 0 1400 400\".*?</svg>", pre, re.S).group(0)
svg = re.sub(r'<circle cx="(\d+)" cy="(\d+)" r="18" fill="#1F3450"/><text ([^>]*?)class="n"([^>]*?)>(\d)</text>',
             lambda m: f'<g class="pg" id="p-hub-{m.group(5)}" data-g="hub" data-n="{m.group(5)}"><circle cx="{m.group(1)}" cy="{m.group(2)}" r="18" fill="#1F3450" stroke="#fff" stroke-width="2"/><text {m.group(3)}class="n"{m.group(4)}>{m.group(5)}</text></g>', svg)
HUB_ROWS = [
    (1, "브라우저", "관리자 PC에서 WebUI 접속", "TCP 80 (443)"),
    (2, "WebUI", "Apache + PHP/프록시. Director 호출 중계", "TCP 9101 (프록시 9104)"),
    (3, "Director", "작업·스케줄·카탈로그 총괄. File Daemon·Storage Daemon에 지시", "TCP 9102 / 9103"),
    (4, "File Daemon", "백업 대상 서버에서 데이터를 Storage Daemon으로 전송", "TCP 9103"),
    (5, "Storage Daemon", "받은 백업 데이터를 저장소에 기록", "NFS 2049"),
    (6, "NFS 저장소", "백업 파일과 ReaR 복구 자료 보관", "NFS 2049 (+111)"),
]
hub_rows = ''.join(f'<tr id="r-hub-{n}" data-g="hub" data-n="{n}"><td><b class="nb">{n}</b></td><td>{a}</td><td>{b}</td><td><span class="pl">{c}</span></td></tr>' for n, a, b, c in HUB_ROWS)
hub = f'''<section class="screen" id="hub"><h3><span class="fig">00</span>개요 · 구성도</h3><p class="use">Bareos 구성요소 6개와 통신 포트. 번호 클릭 시 표의 같은 번호로 이동하며 양방향 동작.</p>
<div class="svgwrap">{svg}</div>
<table><thead><tr><th style="width:56px">번호</th><th style="width:180px">구성요소</th><th>역할</th><th style="width:230px">포트</th></tr></thead><tbody>{hub_rows}</tbody></table></section>'''

# ---------------- ReaR 흐름 SVG ----------------
def box(x, y, w, h, n, t, s):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fff" stroke="#1F3450" stroke-width="2"/>'
            f'<g class="pg" id="p-rear-{n}" data-g="rear" data-n="{n}"><circle cx="{x}" cy="{y}" r="18" fill="#1F3450" stroke="#fff" stroke-width="2"/><text x="{x}" y="{y+6}" class="n" text-anchor="middle">{n}</text></g>'
            f'<text x="{x+w/2}" y="{y+h/2-2}" class="t" text-anchor="middle">{t}</text><text x="{x+w/2}" y="{y+h/2+20}" class="s" text-anchor="middle">{s}</text>')
rear_svg = ('<svg viewBox="0 0 1400 330" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="ReaR 복구 흐름"><style>.n{font:700 17px \'Malgun Gothic\',sans-serif;fill:#fff}.t{font:700 19px \'Malgun Gothic\',sans-serif;fill:#1F3450}.s{font:14px \'Malgun Gothic\',sans-serif;fill:#3F7C7E}</style>'
            '<rect width="1400" height="330" fill="#E9F0EF"/>'
            '<path d="M260 100 H320 M580 100 H640 M900 100 H960 M1160 100 V180 M1160 180 H1020 M760 180 H640 M380 180 H320" fill="none" stroke="#1F3450" stroke-width="3"/>'
            + box(60, 60, 200, 80, 1, "mkbackup", "ISO + 백업 생성")
            + box(320, 60, 260, 80, 2, "NFS 저장", "/srv/rear")
            + box(640, 60, 260, 80, 3, "장애 발생", "디스크 소실")
            + box(960, 60, 200, 80, 4, "ISO 부팅", "GRUB Recover")
            + box(760, 150, 260, 80, 5, "rear recover", "레이아웃 재생성")
            + box(380, 150, 260, 80, 6, "백업 복원", "NFS에서 읽기")
            + box(60, 150, 260, 80, 7, "재부팅", "서비스 확인")
            + '</svg>')
REAR_ROWS = [
    (1, "mkbackup", "정상 상태에서 복구 ISO와 시스템 백업을 함께 생성", "rear -v mkbackup"),
    (2, "NFS 저장", "ISO·백업을 Bareos 서버 NFS 경로에 저장", "nfs://rocky9-bareos-srv/srv/rear"),
    (3, "장애 발생", "대상 디스크 소실 또는 OS 손상", "-"),
    (4, "ISO 부팅", "빈 디스크 VM을 ReaR ISO로 부팅, GRUB 메뉴에서 Recover 선택", "root 로그인(암호 없음)"),
    (5, "rear recover", "디스크 레이아웃 자동 재생성", "rear -v recover"),
    (6, "백업 복원", "NFS의 백업을 읽어 복원하고 부트로더 재설치", "Finished recovering your system"),
    (7, "재부팅", "ISO 분리 후 재부팅, 서비스 정상 여부 확인", "systemctl status"),
]
rear_rows = ''.join(f'<tr id="r-rear-{n}" data-g="rear" data-n="{n}"><td><b class="nb">{n}</b></td><td>{a}</td><td>{b}</td><td><span class="pl">{c}</span></td></tr>' for n, a, b, c in REAR_ROWS)
rear_fig = f'''<div class="svgwrap">{rear_svg}</div><table><thead><tr><th style="width:56px">번호</th><th style="width:180px">단계</th><th>동작</th><th style="width:300px">명령·값</th></tr></thead><tbody>{rear_rows}</tbody></table>'''

# ---------------- Part B ----------------
def tbl(head, rows, widths=None):
    h = ''.join(f'<th>{E(x)}</th>' for x in head)
    b = ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in r) + '</tr>' for r in rows)
    return f'<table class="plain"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>'
def code(s):
    return f'<pre>{E(s.strip(chr(10)))}</pre>'

# ---------------- Part B (서버 클라이언트 연동 방법) ----------------
import itertools
RSRC = Path(r"D:\shorts_preview\astryx_bareos_rear_v2\assets")
REAR_SHOTS = {"rear_01_grub": "r_01_grub.png", "rear_02_menu": "r_02_menu.png", "rear_03_boot": "r_03_boot.png",
              "rear_04_shell": "r_04_shell.png", "rear_05_login": "r_05_login.png", "rear_06_start": "r_06_start.png",
              "rear_07_running": "r_07_running.png", "rear_08_restoring": "r_08_restoring.png", "rear_09_done": "r_09_done.png"}
MISSING = []
_fig = itertools.count(1)
def fig(asset, cap):
    if asset not in REAR_SHOTS and not (SRC / "assets" / f"{asset}.png").exists():
        n = next(_fig)
        MISSING.append((f"스샷 {n}", cap))
        return f'<figure class="bf"><div class="bmiss"><b>스샷 {n} 캡처 없음</b> {E(cap)} (실제 캡처 미확보 — 추가 캡처 필요 목록 {len(MISSING)}번)</div></figure>'
    return f'<figure class="bf"><img src="assets/{asset}.png" alt="{E(cap)}" data-full="assets/{asset}.png"><figcaption><b>스샷 {next(_fig)}</b> {E(cap)}</figcaption></figure>'
def step(n, what, how, asset, cap):
    return (f'<div class="stp"><div class="sh"><span class="sn">{n}</span><div><p><b>무엇을</b> {what}</p><p><b>어떻게</b> {how}</p></div></div>'
            + fig(asset, cap) + '</div>')
def miss(step, what):
    MISSING.append((step, what))
    return f'<div class="bmiss"><b>캡처 없음</b> {E(what)} (추가 캡처 필요 목록 {len(MISSING)}번)</div>'
def row4(goal, where, cli, web, shots):
    return (f'<div class="four"><div class="c g"><span class="k">① 목표</span>{goal}</div>'
            f'<div class="c w"><span class="k">② 실행 위치 · 명령어</span>{where}</div>'
            f'<div class="c v"><span class="k">③ 실제 확인 방법</span><div class="cw"><div><span class="tag">CLI</span>{cli}</div><div><span class="tag t2">WebUI</span>{web}</div></div></div>'
            + (f'<div class="c s"><span class="k">④ 실제 스샷</span><div class="shots">{shots}</div></div>' if shots else '') + '</div>')

def flow_svg():
    labels = [("1", "서버 설치", "패키지·방화벽·저장소"), ("2", "웹UI 계정", "계정 생성·로그인"), ("3", "클라이언트 연동", "설치·등록·status"),
              ("4", "정책·백업 확인", "Job·Schedule·모니터링"), ("5", "파일·OS 복구", "Restore · ReaR")]
    fills = ["#1F3450", "#3F7C7E", "#2D6BB4", "#1F3450", "#3F7C7E"]
    parts = ['<svg viewBox="0 0 1400 240" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="구성 시나리오 전체 흐름">'
             '<style>.a{font:700 20px \'Malgun Gothic\',sans-serif;fill:#fff}.b{font:15px \'Malgun Gothic\',sans-serif;fill:#fff}.m{font:700 17px \'Malgun Gothic\',sans-serif;fill:#1F3450}</style>'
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
    parts.append('<text x="30" y="36" class="m">단계마다 목표 → 실행 위치·명령어 → 확인(CLI + WebUI) → 실제 스샷 순서</text>')
    parts.append('</svg>')
    return ''.join(parts)

PW = "<비밀번호>"
_s1 = row4(
 "Bareos 서버 패키지와 WebUI를 설치하고 방화벽·저장소를 준비한 뒤 WebUI 로그인 화면이 열리는 상태까지 도달",
 code("""# 서버 192.168.96.20 (Rocky Linux 9) 에서 실행
sudo dnf -y install epel-release
sudo dnf -y install bareos bareos-database-postgresql postgresql-server
sudo dnf -y install bareos-webui-vue bareos-webui-proxy httpd nfs-utils
sudo systemctl enable --now bareos-dir bareos-sd bareos-fd httpd bareos-webui-proxy
sudo firewall-cmd --permanent --add-service=http
sudo firewall-cmd --permanent --add-port=9101-9103/tcp
sudo firewall-cmd --reload"""),
 code("""systemctl is-active bareos-dir bareos-sd bareos-fd httpd
echo 'status director' | sudo bconsole
ss -tlnp | grep -E ':(80|9101|9102|9103) '"""),
 '<p>브라우저에서 <code>http://192.168.96.20/bareos-webui/</code> 접속. 로그인 입력창 2개와 Login 버튼이 보이면 설치 성공임.</p>',
 fig("00_login", "WebUI 로그인 화면 (Part A 00번과 동일)"))
_s1b = tbl(["저장소","구성","설정 위치"],[
 ["로컬 디스크","Storage Daemon 서버의 /var/lib/bareos/storage 사용. 이 랩 기본값(File 디바이스)","bareos-sd.d/device/FileStorage.conf 의 Archive Device"],
 ["NAS (NFS)","NAS 공유를 서버에 마운트한 뒤 Archive Device 를 마운트 경로로 변경","/etc/fstab 마운트 + bareos 사용자 쓰기 권한"],
 ["스토리지(별도 서버)","bareos-storage 패키지를 별도 서버에 설치하고 Director에 Storage 리소스 추가","TCP 9103 인바운드 허용, bareos-dir.d/storage/"],
])
_s1c = row4(
 "저장소 3종 중 하나를 골라 Storage Daemon의 Archive Device 지정",
 code("""# NAS(NFS) 사용 시
sudo mkdir -p /mnt/nas-bareos
echo 'nas.example:/export/bareos /mnt/nas-bareos nfs defaults,_netdev 0 0' | sudo tee -a /etc/fstab
sudo mount -a && sudo chown bareos:bareos /mnt/nas-bareos
# FileStorage.conf: Archive Device = /mnt/nas-bareos
sudo systemctl restart bareos-sd
echo reload | sudo bconsole"""),
 code("echo 'status storage=File' | sudo bconsole\ndf -h /mnt/nas-bareos"),
 '<p>Storages 화면의 Devices·Pools·Volumes 목록에서 File 디바이스와 볼륨 표시 확인.</p>',
 fig("04_storages_devices", "Storages · Devices : File 디바이스") + fig("04_storages_volumes", "Storages · Volumes : 백업 볼륨 파일"))

_s2 = row4(
 "WebUI 로그인용 콘솔 계정을 만들고 해당 계정으로 실제 로그인되는지 확인",
 code(f"""# 방법 1) 명령 한 줄 (서버에서 실행)
echo 'configure add console name=operator01 password={PW} profile=webui-admin tlsenable=no' | sudo bconsole

# 방법 2) .conf 직접 작성 : /etc/bareos/bareos-dir.d/console/operator01.conf
Console {{
  Name = "operator01"
  Password = "{PW}"
  Profile = "webui-admin"
  TLS Enable = no
}}

# 서비스 리로드
echo reload | sudo bconsole"""),
 code("""echo 'show consoles' | sudo bconsole | grep -A4 operator01
ls /etc/bareos/bareos-dir.d/profile/webui-admin.conf"""),
 '<p>로그인 화면에서 계정 <code>operator01</code> + 위에서 정한 비밀번호 입력 후 Login. 상단 메뉴 8개(Dashboard~Analytics)가 나오면 성공. 우측 상단 사용자 메뉴의 <b>User Settings</b>와 <b>ACLs</b>에서 계정 권한 확인. profile 파일이 없으면 configure add console 이 오류를 냄.</p>',
 fig("04_settings", "User Settings 화면 (admin 로그인 상태)") + fig("04_acls", "ACLs 화면 (admin 로그인 상태, 전체 권한 목록)") +
 fig("op01_settings", "operator01 로그인 후 User Settings") + fig("op01_acls", "operator01 로그인 후 ACLs(User Command ACL)"))

_s3 = row4(
 "클라이언트 서버(192.168.96.21)에 File Daemon을 설치하고 Director에 등록해 연결 상태 확인",
 code(f"""# [클라이언트 192.168.96.21] 설치·방화벽·기동
sudo dnf -y install bareos-filedaemon
sudo firewall-cmd --permanent --add-port=9102/tcp && sudo firewall-cmd --reload
sudo systemctl enable --now bareos-fd

# [서버 192.168.96.20] 클라이언트 등록 후 리로드
echo 'configure add client name=cli address=rocky9-bareos-cli password={PW}' | sudo bconsole
echo reload | sudo bconsole

# [클라이언트] /etc/bareos/bareos-fd.d/director/ 의 Password 가 서버와 동일한지 대조
# Windows 는 winbareos .exe 설치 중 Director 이름·비밀번호 입력"""),
 code("""# [서버] bconsole 에서 확인
echo 'status director' | sudo bconsole
echo 'status client=cli' | sudo bconsole
# 연결 실패 시 양쪽 /etc/hosts 또는 DNS 호스트명 해석 점검"""),
 '<p>Clients 메뉴에서 목록에 <code>cli</code> 행이 보이고, 행의 상세 보기에서 Version·OS 정보가 채워지면 연동 성공. CLI 결과와 같은 시각에 WebUI를 열어 나란히 대조.</p>',
 fig("04_clients", "Clients 목록 : 등록된 클라이언트") + fig("04_clients_detail", "Client 상세 : 버전·OS 정보") +
 fig("con_status_director", "bconsole : status director 출력") + fig("con_status_client", "bconsole : status client=cli 출력"))

_s4 = row4(
 "FileSet·Pool·Job·Schedule을 구성하고 백업을 실행한 뒤 진행·결과를 CLI와 WebUI로 확인",
 code("""# /etc/bareos/bareos-dir.d/ 아래 리소스 예시 (cli 클라이언트의 /etc 백업)
fileset/EtcSet.conf   : FileSet { Name = "EtcSet"; Include { Options { Signature = XXH128 } File = /etc } }
pool/Incremental.conf : Pool  { Name = "Incremental"; Pool Type = Backup; Volume Retention = 30 days; Label Format = "Incr-" }
job/BackupCli.conf    : Job   { Name = "BackupCli"; JobDefs = "DefaultJob"; Client = "cli"; FileSet = "EtcSet"; Schedule = "WeeklyCycle" }

echo reload | sudo bconsole
echo 'run job=BackupCli level=Full yes' | sudo bconsole"""),
 code("""echo 'status director' | sudo bconsole      # Running Jobs / Scheduled Jobs
echo 'list jobs' | sudo bconsole
echo 'list joblog jobid=<번호>' | sudo bconsole
echo 'messages' | sudo bconsole"""),
 '<p><b>Dashboard</b> 최근 24시간 집계, <b>Jobs</b> 목록의 Status(Running → Successful), <b>Timeline</b>의 실행 구간, 행의 상세 보기에서 로그 마지막 줄 <code>Termination: Backup OK</code> 확인.</p>',
 fig("01_dashboard", "Dashboard : 24시간 작업 집계") + fig("02_jobs", "Jobs 목록 : 상태 컬럼") + fig("02_jobs_timeline", "Jobs · Timeline : 실행 시간축") + fig("02_jobs_detail", "Job 상세 : 요약과 로그") +
 fig("con_list_jobs", "bconsole : list jobs 출력") + fig("con_joblog", "bconsole : list joblog 출력 (Termination: Backup OK)"))
_s4b = row4(
 "기본 스케줄과 Crontab식 5종으로 실행 시각 규칙 지정",
 tbl(["스케줄","Run 지시","의미"],[
  ["WeeklyCycle","Full 1st Sat at 21:00","매월 첫째 토요일 21:00 전체 백업"],
  ["WeeklyCycle","Differential 2nd-5th Sat at 21:00","둘째~다섯째 토요일 21:00 차등 백업"],
  ["WeeklyCycle","Incremental Mon-Fri at 21:00","평일 21:00 증분 백업"],
  ["WeeklyCycleAfterBackup","Full Mon-Fri at 21:10","평일 21:10 전체 백업(카탈로그 백업 용도)"],
 ]) + code("# 스케줄 파일 위치와 반영\n/etc/bareos/bareos-dir.d/schedule/\necho reload | sudo bconsole"),
 code("echo 'show schedule=WeeklyCycle' | sudo bconsole\necho 'status director' | sudo bconsole   # Scheduled Jobs 항목"),
 '<p>Schedules 메뉴 목록에서 2개 규칙이 Enabled 로 표시. Status 하위 탭의 다음 실행 예정 시각 확인.</p>',
 fig("04_schedules", "Schedules 목록") + fig("04_schedules_status", "Schedules · Status : 다음 실행 예정"))
_cron = tbl(["#","의미","Bareos Run 지시","crontab 표기"],[
 ["1","매일 21:00 증분","Run = Level=Incremental daily at 21:00","<code>0 21 * * *</code>"],
 ["2","매주 일요일 22:00 전체","Run = Level=Full sun at 22:00","<code>0 22 * * 0</code>"],
 ["3","평일 23:30 증분","Run = Level=Incremental mon-fri at 23:30","<code>30 23 * * 1-5</code>"],
 ["4","매월 첫째 일요일 01:00 전체","Run = Level=Full 1st sun at 01:00","<code>0 1 * * 0 [ $(date +\\%d) -le 7 ]</code>"],
 ["5","매주 수요일 12:00 차등","Run = Level=Differential wed at 12:00","<code>0 12 * * 3</code>"],
])

_s5a = row4(
 "WebUI Restore 마법사로 삭제된 파일 1개를 복구하고 결과 확인",
 '<p>Restore 탭 → ① Client 선택 → ② 시점(Job) 선택 → ③ 파일 트리에서 폴더 진입 → ④ 복구할 파일 체크 → ⑤ Restore to Client·Where·Replace Policy 지정 → RESTORE 실행. Where 를 /tmp/bareos-restore 처럼 별도 경로로 두면 원본 보존, Where=/ 는 원위치 덮어쓰기.</p>',
 code("""echo 'list jobs' | sudo bconsole                 # Type R 행 확인
echo 'list joblog jobid=<번호>' | sudo bconsole   # 마지막 줄 Termination: Restore OK
sha256sum /tmp/bareos-restore/<경로>/<파일>      # 원본 해시와 대조"""),
 '<p>Jobs 목록에 Type R, Status Successful 행 생성. Job 상세 로그 마지막 줄 <code>Termination: Restore OK</code>.</p>',
 "")
_s5a_steps = ''.join(step(i, w, h, a, c) for i, (w, h, a, c) in enumerate([
 ("복구할 Client 고르기", "Restore 탭을 열고 Client 드롭다운에서 백업 대상 서버(cli)를 선택", "06_restore_client", "Restore 1 · Client 선택"),
 ("복구 시점 고르기", "시점 목록에서 삭제 전에 끝난 Job 행을 선택", "06_restore_jobmenu", "Restore 2 · 시점 선택"),
 ("파일 트리 열기", "트리 최상위에서 대상 폴더를 눌러 하위로 진입", "06_restore_tree", "Restore 3 · 파일 트리"),
 ("파일 확인", "하위 폴더 목록에서 삭제된 파일 이름을 찾음", "06_restore_files", "Restore 4 · 하위 폴더 파일"),
 ("복구 대상 체크", "파일 왼쪽 체크박스를 눌러 선택 목록에 추가", "06_restore_checked", "Restore 5 · 파일 체크"),
 ("복구 위치·정책 지정", "Restore to Client, Where(/tmp/bareos-restore), Replace Policy 입력 후 RESTORE 클릭", "06_restore_dest", "Restore 6 · 복구 위치·정책"),
 ("결과 확인", "Jobs 상세 로그 마지막 줄 Termination: Restore OK 확인", "07_restore_done", "복구 완료 · Job 상세/로그"),
], 1))
_s5b = row4(
 "OS 전체 소실 상황을 ReaR ISO 부팅으로 복구하고 서비스가 올라오는지 확인",
 code("""# [정상 시점, 클라이언트] /etc/rear/local.conf
OUTPUT=ISO
BACKUP=NETFS
BACKUP_URL=nfs://192.168.96.20/srv/rear
BOOTLOADER=GRUB2

sudo rear -v mkbackup      # ISO + 백업 생성 (mkrescue 는 ISO 만)

# [장애 시점] 빈 디스크 VM 을 ReaR ISO 로 부팅 → GRUB 메뉴 Recover 선택 → root 로그인(암호 없음)
rear -v recover
# 완료 후 ISO 분리, 재부팅"""),
 code("""# 복구 로그 끝부분 문구
Finished recovering your system
# 재부팅 후
systemctl status bareos-fd
echo 'status client=cli' | sudo bconsole   # 서버에서 재연결 확인"""),
 '<p>복구 후 서버 WebUI의 Clients 화면에서 해당 클라이언트가 다시 조회되고 Jobs 에서 증분 백업이 재개되면 정상. 대상 디스크 전체가 초기화되며 용량은 원본 이상이어야 함.</p>',
 "")
_s5b_steps = ''.join(step(i, w, h, a, c) for i, (w, h, a, c) in enumerate([
 ("ReaR 메뉴에서 복구 항목 고르기", "빈 디스크 VM을 ReaR ISO로 부팅하고 방향키로 Recover 항목을 선택한 뒤 Enter", "rear_02_menu", "ReaR GRUB 메뉴 : Recover 선택"),
 ("부팅 완료 확인", "커널 로그가 끝나고 로그인 프롬프트가 뜰 때까지 대기", "rear_03_boot", "ReaR 부팅 직후 로그인 프롬프트"),
 ("root 로그인", "root 입력(암호 없음) 후 rear recover 안내 문구 확인", "rear_05_login", "root 로그인과 rear recover 안내"),
 ("복구 시작", "rear -v recover 실행. 저장된 디스크 레이아웃과 현재 디스크를 비교", "rear_06_start", "rear -v recover 시작 : 디스크 비교"),
 ("디스크 레이아웃 재생성", "파티션·파일시스템 생성 로그가 끝날 때까지 대기", "rear_07_running", "디스크 레이아웃 재생성"),
 ("백업 복원·부트로더 설치", "NFS 의 백업 아카이브가 풀리고 GRUB2 가 설치되는 진행률 확인", "rear_08_restoring", "백업 복원·부트로더 설치"),
 ("복구 완료 확인", "Finished recovering your system 문구 확인 후 ISO 분리, 재부팅", "rear_09_done", "복구 완료 : 프롬프트 복귀"),
], 1)) + fig("rear_10_mkbackup", "rear -v mkbackup 실행·완료 화면") + fig("rear_11_services", "재부팅 후 systemctl status bareos-fd : active (running)") + fig("rear_12_webui_clients", "재부팅 후 WebUI Clients 재조회 : cli Enabled")

PARTB = f'''
<section class="screen" id="b0"><h3><span class="fig">0</span>전체 큰 그림 (구성 시나리오)</h3><p class="use">서버 설치 → 웹UI 계정·로그인 → 클라이언트 연동 → 정책·백업 확인(CLI/WebUI) → 파일·OS 복구.</p>
<div class="svgwrap">{flow_svg()}</div>
{tbl(["단계","목표","확인 지점"],[
 ["1","서버 설치·저장소 구성","WebUI 로그인 화면 표시"],
 ["2","웹UI 계정 생성","새 계정으로 로그인, User Settings·ACLs"],
 ["3","클라이언트 설치·등록","CLI status client + WebUI Clients"],
 ["4","정책·스케줄·백업 실행","CLI status director + WebUI Jobs·Timeline·Dashboard"],
 ["5","파일 복구, ReaR OS 복구","Restore OK 로그, Finished recovering your system"],
])}
<p>랩 구성: 서버 rocky9-bareos-srv 192.168.96.20, 클라이언트 rocky9-bareos-cli 192.168.96.21, Bareos 26.0 (WebUI Vue). 구성도와 포트는 위 개요 참조.</p></section>

<section class="screen" id="b1"><h3><span class="fig">1</span>서버 설치·저장소 구성 → 웹UI 로그인 확인</h3><p class="use">패키지, 방화벽, 저장소 3종을 갖춘 뒤 접속 주소로 로그인 화면 확인.</p>
{_s1}
<p class="use">OS별 지원 버전·필수 패키지는 상단 메뉴 <a href="#v-x">Appendix (호환성 리스트)</a> 참조.</p>
<h4>저장소 3종</h4>{_s1b}
{_s1c}</section>

<section class="screen" id="b2"><h3><span class="fig">2</span>웹UI 계정 만들기 → 새 계정으로 로그인 확인</h3><p class="use">콘솔 사용자는 Director 설정이며 WebUI 로그인 계정으로 그대로 사용. 비밀번호는 &lt;비밀번호&gt; 로 마스킹.</p>
{_s2}</section>

<section class="screen" id="b3"><h3><span class="fig">3</span>클라이언트 설치 → 서버 등록·연동 확인</h3><p class="use">Director와 File Daemon이 같은 비밀번호를 공유하며 포트는 클라이언트 TCP 9102 인바운드, 서버 TCP 9103 인바운드. CLI 확인과 WebUI 확인을 나란히 수행.</p>
{_s3}</section>

<section class="screen" id="b4"><h3><span class="fig">4</span>정책·스케줄 구성 → 백업 실행 및 모니터링</h3><p class="use">FileSet/Pool/Job/Schedule 예시, 기본 스케줄, Crontab식 5종, 실행 후 CLI·WebUI 모니터링.</p>
{_s4}
<h4>스케줄 구성</h4>{_s4b}
<h4>Crontab식 예시 5종</h4>{_cron}</section>

'''

RECOV = f'''
<section class="screen" id="b5"><h3><span class="fig">5</span>복구 (파일 복구 + ReaR OS 베어메탈 복구)</h3><p class="use">파일 단위는 WebUI Restore 마법사, OS 통째 복구는 ReaR.</p>
<h4>5-1 파일 복구</h4>{_s5a}{_s5a_steps}
<h4>5-2 ReaR OS 베어메탈 복구</h4>{_s5b}{_s5b_steps}
{rear_fig}</section>

'''
APPX = f'''<section class="screen" id="appx"><h3><span class="fig">A</span>호환성 리스트 · OS별 지원 버전 · 패키지</h3><p class="use">지원 버전은 Bareos·ReaR 공식 문서 기준. 마지막 열에 이번 실습(Rocky Linux 9, Bareos 26.0)에서 직접 확인했는지 표기.</p>
<h4>A-1 서버 (Director · Storage Daemon · WebUI)</h4>
{tbl(["OS","지원 버전","필수 패키지(서버)","저장소 · 비고","실습 검증"],[
 ["Rocky / RHEL","8, 9","bareos, bareos-database-postgresql, postgresql-server, bareos-webui-vue, bareos-webui-proxy, httpd, nfs-utils","dnf, EPEL 필요. 방화벽 firewalld","<span class=\"ok\">Rocky 9 검증</span>"],
 ["Ubuntu","22.04 LTS, 24.04 LTS","bareos, bareos-database-postgresql, postgresql, bareos-webui, apache2, nfs-common","apt, Bareos 공식 저장소 등록 후 설치. 방화벽 ufw","공식 문서 기준, 미실행"],
 ["Debian","12 (bookworm)","bareos, bareos-database-postgresql, postgresql, bareos-webui, apache2, nfs-common","apt, Bareos 공식 저장소 등록 후 설치","공식 문서 기준, 미실행"],
])}
<p>마이너 버전별 추가 의존성은 패키지 관리자(dnf·apt)가 자동 설치함.</p>
<h4>A-2 클라이언트 (File Daemon)</h4>
{tbl(["OS","지원 버전","패키지 · 설치 방식","포트","실습 검증"],[
 ["Rocky / RHEL","8, 9","bareos-filedaemon (dnf)","TCP 9102 인바운드","<span class=\"ok\">Rocky 9 검증</span>"],
 ["Ubuntu / Debian","Ubuntu 22.04·24.04, Debian 12","bareos-filedaemon (apt, Bareos 공식 저장소)","TCP 9102 인바운드","공식 문서 기준, 미실행"],
 ["Windows","Windows 10·11, Windows Server","winbareos 설치 파일(.exe). 설치 중 Director 이름·비밀번호 입력","TCP 9102 인바운드","공식 문서 기준, 미실행"],
])}
<h4>A-3 ReaR (OS 베어메탈 복구)</h4>
{tbl(["OS","설정 값","필수 패키지","비고","실습 검증"],[
 ["Rocky / RHEL 8, 9","OUTPUT=ISO, BACKUP=NETFS, BOOTLOADER=GRUB2","rear, genisoimage, syslinux, nfs-utils","백업 저장소는 서버 NFS 공유(/srv/rear)","<span class=\"ok\">Rocky 9 검증</span>"],
 ["Ubuntu / Debian","동일 설정 항목","rear, genisoimage, syslinux, nfs-common","패키지 이름과 부트로더 도구가 배포판마다 다름","공식 문서 기준, 미실행"],
])}
<p>복구 대상 디스크 용량은 원본 이상이어야 하며 대상 디스크는 전체 초기화됨.</p></section>'''

EXTRA_CSS = """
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
#lb{display:none;position:fixed;inset:0;z-index:50;background:rgba(20,35,58,.92);overflow:auto;cursor:zoom-out;text-align:center}#lb img{max-width:none;width:auto;margin:24px auto;display:block;border:2px solid #fff}#lb.on{display:block}
.bf figcaption{padding:6px 10px;font-size:13px;background:var(--mint)}
.bmiss{width:100%;border:2px dashed var(--blue);background:#F6F3EE;padding:14px;font-size:14px}
.four pre{margin:0 0 8px}.four table{margin-top:0}
"""

# ---------------- 조립 ----------------
parts, nav_links, toc = [], [], []
idx = 0
for gid, gname, items in ORDER:
    toc.append(f'<li><b>{E(gname)}</b> ' + ' · '.join(f'<a href="#{k}">{E(t)}</a>' for k, t, _ in items) + '</li>')
    parts.append(f'<h2 class="grp" id="{gid}">{E(gname)}</h2>')
    for k, t, pu in items:
        idx += 1
        parts.append(screen_html(idx, k, t, pu))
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
.ok{background:var(--sage);color:#fff;padding:2px 10px;font-weight:700}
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
'''+EXTRA_CSS+'''
@media print{
 *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
 body{background:#fff;font-size:10pt}nav,.pbtn{display:none}main{max-width:none;padding:0}
 .view{display:block!important}#lb{display:none!important}section.screen{border:0;padding:0;margin:0 0 8mm}.bf{break-inside:avoid}.part{break-before:page;margin-top:0}
 h2.grp{break-after:avoid}h3{break-after:avoid}tr{break-inside:avoid}table{font-size:9pt}th,td{padding:4px 8px}
 pre{white-space:pre-wrap;background:#f1f3f6;color:#111;border:1px solid #ccd}.toc{border:0;padding:0}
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
var lb=document.getElementById('lb'),lbi=lb.querySelector('img');
document.querySelectorAll('.bf img').forEach(function(i){i.addEventListener('click',function(){lbi.src=i.dataset.full||i.src;lb.classList.add('on')})});
lb.addEventListener('click',function(){lb.classList.remove('on')});
document.addEventListener('keydown',function(e){if(e.key==='Escape')lb.classList.remove('on')});
document.querySelectorAll('.pin,.pg').forEach(function(e){e.addEventListener('click',function(){jump(e.dataset.g,e.dataset.n,'pin')})});
document.querySelectorAll('tr[data-n]').forEach(function(e){e.addEventListener('click',function(){jump(e.dataset.g,e.dataset.n,'row')})});
'''
doc = f'''<!doctype html><html lang="ko"><meta charset="utf-8"><title>Bareos · ReaR 운영 매뉴얼 v3 완결판</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>{CSS}</style>
<nav><a href="#v-overview">개요</a><a href="#v-a">Part A</a><a href="#v-b">Part B (서버 클라이언트 연동 방법)</a><a href="#v-r">복구 테스트</a><a href="#v-x">Appendix (호환성 리스트)</a></nav>
<main>
<button class="pbtn" onclick="window.print()">PDF 인쇄 (A4)</button>
<h1>Bareos 백업 서버 · ReaR 복구 매뉴얼</h1><p class="lead">v3 완결판 · Bareos 26.0 · Rocky Linux 9 · 2026-12-23</p>
<div class="view" id="v-overview"><div class="toc"><b>구성</b><ul><li><b>개요</b> <a href="#hub">구성도·포트</a></li><li><b>Part A 웹UI 전체 레퍼런스</b> 화면 {total_screens}장</li>{''.join(toc)}<li><b>서버 클라이언트 연동 방법</b> <a href="#b0">0 큰 그림</a> · <a href="#b1">1 서버 설치</a> · <a href="#b2">2 웹UI 계정</a> · <a href="#b3">3 클라이언트</a> · <a href="#b4">4 정책·백업</a> · <a href="#v-r">복구 테스트</a></li><li><b>Appendix</b> <a href="#v-x">호환성 리스트</a></li></ul></div>
{hub}</div>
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
for s in coords["shots"]:
    shutil.copy2(SRC / s["file"], OUT / s["file"])
(OUT / "index.html").write_text(doc, encoding="utf-8")
for _k, _f in REAR_SHOTS.items():
    shutil.copy2(RSRC / _f, OUT / "assets" / (_k + ".png"))
for _k in ("rear_10_mkbackup", "rear_11_services", "rear_12_webui_clients", "con_status_director", "con_status_client", "con_list_jobs", "con_joblog", "op01_settings", "op01_acls"):
    if (SRC / "assets" / f"{_k}.png").exists():
        shutil.copy2(SRC / "assets" / f"{_k}.png", OUT / "assets" / f"{_k}.png")
(OUT / "missing_captures.txt").write_text("\n".join(f"{i}. [{a}] {b}" for i, (a, b) in enumerate(MISSING, 1)), encoding="utf-8")
(OUT / "preview_open.bat").write_text('@echo off\r\nstart "" "%~dp0index.html"\r\n', encoding="ascii")
pins_total = sum(len(SHOTS[k]["pins"]) for _, _, it in ORDER for k, _, _ in it) + len(HUB_ROWS) + len(REAR_ROWS)
import math
_close = sum(1 for i, a in enumerate(PINLOG) for b in PINLOG[i+1:] if a[0] == b[0] and math.hypot(a[2]-b[2], a[3]-b[3]) < MIN_DIST - 0.01)
print("pin overlaps(<%dpx):" % MIN_DIST, _close)
print("screens", total_screens, "hub 1, rear 1; pins(incl. hub+rear)", pins_total,
      "shot pins", sum(len(s["pins"]) for s in coords["shots"]))
BAN = ["니다", "세요", "주의", "권장", "조언", "VNC", "vmrun", "AI", "인공지능"]
_text_only = re.sub(r"<[^>]+>", " ", doc)
_ban_hits = {w: _text_only.count(w) for w in BAN if w in _text_only}
print("금칙어:", _ban_hits or "0건", "| 누락 캡처", len(MISSING))
