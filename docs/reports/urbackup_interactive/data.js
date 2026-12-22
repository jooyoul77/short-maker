/* UrBackup 2.5.39 운영 가이드 — 콘텐츠 데이터 (오프라인 단일 폴더) */
const IMG = 'assets/';
const F = (ui, y, mean, def, rec, warn, x) => ({ ui, y, mean, def, rec, warn, x });
const S = (src, h, cap, mx, f, w) => ({ t: 'shot', src: IMG + src, w: w || 1280, h, cap, mx, f: f || [] });

const NAV = [
  { id: 'home', t: 'Overview', ic: 'home' },
  { g: 'Status', ic: 'pulse', items: ['status', 'status-add'] },
  { id: 'activities', ic: 'list' },
  { id: 'backups', ic: 'box' },
  { id: 'statistics', ic: 'chart' },
  { id: 'logs', ic: 'doc' },
  { g: 'Settings', ic: 'gear', items: ['settings', 'general-server', 'mail', 'ldap', 'users', 'cs-file', 'cs-image', 'cs-perm', 'cs-client', 'cs-archive', 'cs-alerts', 'cs-net', 'cs-adv'] },
  { id: 'restore', ic: 'disk' },
  { id: 'trouble', ic: 'wrench' }
];

const PAGES = {};
const P = (id, o) => { PAGES[id] = Object.assign({ id }, o); };

/* ───────── HOME ───────── */
P('home', {
  title: 'UrBackup 웹 운영 가이드', nav: 'Overview', group: '', ic: 'home',
  lead: 'Server 2.5.39 기준. 웹 화면 전 메뉴를 화면 캡처와 함께 항목 단위로 정리했습니다. 설정값은 모두 의미 · 기본값 · 권장값 · 주의점 순서로 적었습니다.',
  hub: true
});

/* ───────── STATUS ───────── */
P('status', {
  title: 'Status', nav: 'Status', group: 'Status', ic: 'pulse',
  lead: '접속하면 처음 보이는 화면입니다. 서버가 아는 모든 클라이언트의 현재 상태와, 서버가 스스로 발견한 문제(경고 배너)가 한곳에 모입니다. 매일 점검의 출발점입니다.',
  blocks: [
    { t: 'dl', rows: [['주소', '<code>http://서버IP:55414/</code> → 상단 메뉴 첫 번째 Status'], ['용도', '클라이언트 온라인 여부, 마지막 파일·이미지 백업 시각, 백업 상태 판정, 서버 경고 확인'], ['권한', '로그인 사용자에게 <code>status</code> 권한이 있어야 보입니다'], ['관련', '<a href="#/status-add">Add new client</a> · <a href="#/cs-alerts">Alerts 기준</a> · <a href="#/activities">Activities</a>']] },
    { t: 'h2', x: '화면 읽는 법' },
    S('01_status.png', 1048, 'Status — 경고 배너 3종과 클라이언트 표', 1240, [
      F('경고 배너: dos_names_created', 240, '백업 저장소 볼륨에서 8.3 짧은 이름 생성이 켜져 있다는 경고입니다. 파일마다 짧은 이름이 추가로 만들어져 속도가 떨어지고 일부 경로에서 문제를 일으킵니다. 배너 안의 명령을 관리자 권한 프롬프트에서 실행합니다.', '표시됨(Windows 서버 기본)', '<code>fsutil 8dot3name set C: 1</code> 실행 후 배너 소멸 확인', '<b>Stop showing this error</b> 링크는 경고만 숨깁니다. 원인 해결이 아닙니다. 저장소가 C: 가 아니면 드라이브 글자를 바꿔 실행합니다.'),
      F('경고 배너: No admin user created yet', 428, '웹 관리자 계정이 없어 누구나 설정을 바꿀 수 있는 상태라는 경고입니다. <b>Go to user settings</b> 로 바로 Users 탭에 갑니다.', '관리자 계정 없음 → 경고', '설치 직후 가장 먼저 관리자 1명 생성', '계정을 만들기 전까지는 같은 망의 누구든 백업 삭제·설정 변경이 가능합니다. 실운영 전 반드시 해소.'),
      F('경고 배너: 실시간 바이러스 검사', 570, '서버 임시 경로(<code>\\\\?\\C:\\urbackup_store\\urbackup_tmp_files</code>)에서 백신 실시간 검사가 감지됐다는 경고입니다. 받는 중인 백업 파일을 백신이 열면서 백업이 실패하거나 느려집니다.', '백신이 켜져 있으면 표시', '백신 예외에 저장소 전체와 위 임시 경로 추가', '백신을 통째로 끄지 말고 <b>경로 제외</b>로 처리합니다. 예외를 넣기 전까지 이미지 백업이 간헐 실패할 수 있습니다.'),
      F('Search · Show entries', 671, '표 검색 상자와 한 번에 보여줄 행 수(10/25/50/100).', '25', '클라이언트가 많으면 100', '검색은 표에 로드된 행 안에서만 동작합니다.', 1240),
      F('표 헤더(컬럼)', 755, '<b>Computer name</b> 클라이언트 이름 · <b>Online</b> 현재 연결 여부 · <b>Last seen</b> 마지막 통신 · <b>Last file backup</b> / <b>Last image backup</b> 마지막 성공 시각 · <b>File backup status</b> / <b>Image backup status</b> 판정(Ok · Disabled · Not ok 등).', '—', '헤더 클릭 정렬로 상태 나쁜 행을 위로 올려 확인', '이 랩 화면은 Ok · Disabled 가 녹색입니다. 녹색이 아닌 행(주황·빨강)만 골라서 보면 됩니다. 파일 백업 Disabled 는 의도한 설정(이미지만 운영)일 수 있습니다.', 1240),
      F('Show/hide columns · Copy · CSV · Print', 709, '표 컬럼 표시 토글과 내보내기(클립보드 복사, CSV 저장, 인쇄).', '전체 표시', '월간 보고서는 CSV 로 저장해 보관', 'CSV 는 현재 필터·정렬이 적용된 행만 내보냅니다. <b>Show all clients</b> 를 먼저 눌러 전체를 띄웁니다.', 1240),
      F('클라이언트 행 · 행 메뉴', 793, '체크박스로 선택하고, 왼쪽 ▾ 메뉴에서 해당 클라이언트의 백업 시작(Full/Incremental, File/Image)·설정·삭제 같은 개별 작업을 합니다.', 'Online: 클라이언트 서비스 연결 시 Yes', '수동 백업은 업무 시간 외에 시작', '이 랩 스크린샷 시점은 Online = No(클라이언트 전원 꺼짐 상태)입니다. Offline 이면 Last seen 부터 확인합니다.', 40),
      F('하단 버튼 줄', 900, '<b>Show all clients</b> 숨김 포함 전체 표시 · <b>Select all / none</b> · <b>Remove selected</b> 클라이언트 제거 · <b>With Selected</b> 선택 항목 일괄 작업 · <b>Download client for Windows / Linux</b> 설치 파일 받기 · <b>Add new client</b> 등록 화면.', '—', '설치 파일은 여기서 받은 것을 사용(서버 버전과 일치)', '<b>Remove selected</b> 는 클라이언트와 그 백업 전체를 지웁니다. 되돌릴 수 없으니 선택 상태를 한 번 더 확인합니다.', 1060)
    ]),
    { t: 'h2', x: '상태 값 판정 기준' },
    { t: 'tbl', head: ['값', '의미', '조치'], rows: [
      ['Ok', '마지막 성공 백업이 <a href="#/cs-alerts">Alerts</a> 의 허용 주기(주기 × 3) 안에 있음', '없음'],
      ['Not ok', '허용 주기를 넘김. 클라이언트 꺼짐, 백업 창 밖, 용량 부족, 실패 반복 중 하나', 'Last seen → Logs 의 Error 순서로 확인'],
      ['Disabled', '해당 백업 종류가 이 클라이언트에서 꺼져 있음(주기 Disable 체크)', '의도한 것인지 <a href="#/cs-file">File Backups</a> 탭에서 확인'],
      ['Online = No', '서버가 클라이언트 서비스에 닿지 못함', 'PC 전원 → <code>UrBackupClientBackend</code> 서비스 → 방화벽 35621/TCP']
    ] },
    { t: 'note', k: 'w', x: '<b>운영 팁</b> 아침 점검은 표 전체를 읽지 않고 <b>Image backup status</b> 헤더를 눌러 Ok 가 아닌 행이 위로 오게 정렬하면 10초면 끝납니다.' }
  ]
});

P('status-add', {
  title: 'Add new client', nav: 'Add new client', group: 'Status', ic: 'plus',
  lead: 'Status 하단 <b>Add new client</b> 버튼으로 들어오는 등록 화면입니다. 같은 망의 PC 는 설치만 하면 자동 발견되므로 이 화면이 필요 없고, 다른 대역·외부 PC 를 붙일 때 씁니다.',
  blocks: [
    S('11_add_new_client.png', 900, 'Add client — 두 가지 등록 방식', 1240, [
      F('안내 상자 · 서버 식별자', 190, '서버 고유 식별자(identity)와 <code>fingerprint</code> 한 줄을 보여줍니다. 클라이언트가 여러 백업 서버를 쓸 때 어느 서버를 신뢰할지 정하는 값입니다.', '서버마다 고유값', '클라이언트의 <code>server_idents.txt</code> 에 표시된 줄을 추가(여러 서버 사용 시)', '식별자·지문은 서버를 구분하는 값입니다. 문서·메신저에 올릴 때는 가려서 공유합니다.'),
      F('Add new Internet/active client', 334, '클라이언트가 서버로 접속하는 방식(인터넷/액티브)으로 새 클라이언트를 등록하는 선택지입니다.', '선택됨', '사무실 밖 PC·다른 대역 PC 에 사용', '이 방식은 클라이언트 쪽에서 서버 주소와 인증 키를 입력해야 연결됩니다.'),
      F('Name of new Internet/active client', 388, '새 클라이언트 이름. 설치 후 클라이언트가 이 이름으로 접속합니다.', '빈칸', '호스트명과 같게(예: <code>ACC-PC-01</code>)', '이름은 중복 불가입니다. 나중에 이름을 바꾸면 새 클라이언트로 인식되어 백업이 이어지지 않습니다.'),
      F('Server URL clients connect to', 490, '클라이언트가 접속할 서버 주소. 웹소켓 형식입니다.', '<code>ws://서버IP:55414/socket</code> (회색 안내값)', '외부 접속은 도메인 + TLS 종단 뒤 주소로 교체', '평문 <code>ws://</code> 를 인터넷에 직접 열지 않습니다. 역방향 프록시에서 TLS 를 종단합니다.'),
      F('Discover new local/passive client across networks', 552, '서버가 다른 대역의 PC 를 <b>직접 찾아가는</b> 방식(로컬/패시브). 브로드캐스트가 막힌 망에서 사용합니다.', '선택 안 됨', 'VLAN 이 나뉜 사무실에서 사용', '서버에서 클라이언트 35621/TCP 로 나갈 수 있어야 합니다.'),
      F('IP/hostname of client to be discovered', 614, '찾아갈 클라이언트의 IP 또는 호스트명.', '빈칸', '고정 IP 또는 DNS 이름', 'DHCP 로 바뀌는 IP 를 넣으면 이후 연결이 끊깁니다.'),
      F('Cancel · Add client', 683, '입력을 취소하거나 등록을 확정합니다.', '—', '등록 후 클라이언트 설치 → 1~2분 내 Status 에 Online 확인', '등록만으로는 백업되지 않습니다. 대상 PC 에 클라이언트를 설치해야 합니다.', 330)
    ]),
    { t: 'h2', x: '클라이언트 설치 순서' },
    { t: 'steps', items: [
      ['Status 하단 <b>Download client for Windows</b> 로 설치 파일 받기', '서버 버전(2.5.x)과 같은 계열을 씁니다.'],
      ['대상 PC 에서 관리자 권한으로 실행', '볼륨 섀도 복사(VSS) 서비스가 켜져 있어야 이미지 백업이 됩니다.'],
      ['같은 망이면 1~2분 기다리기, 다른 망이면 이 화면에서 등록', '자동 발견은 UDP 브로드캐스트(35622/35623)를 씁니다.'],
      ['Status 에서 Online 확인 후 <a href="#/cs-image">Image Backups</a> 탭 점검', '이미지 대상 볼륨 글자가 올바른지 확인합니다.']
    ] }
  ]
});

/* ───────── ACTIVITIES ───────── */
P('activities', {
  title: 'Activities', nav: 'Activities', group: '', ic: 'list',
  lead: '지금 도는 작업과 최근 끝난 작업을 시간순으로 보여줍니다. 백업을 손으로 시작한 뒤 진행을 보거나, 어젯밤 작업이 실제로 돌았는지 확인할 때 씁니다.',
  blocks: [
    S('02_activities.png', 900, 'Activities — 진행 중 작업 + 최근 작업', 1240, [
      F('Activities (진행 중)', 183, '지금 실행 중인 백업·복구의 목록. 컬럼은 <b>Computer name · Action · Details · Progress · Files in queue</b> 입니다. 진행 중이면 행마다 진행률과 중지(Stop) 버튼이 붙습니다.', '작업 없으면 “No activities”', '수동 백업 직후 이 화면으로 와서 Progress 확인', '<b>Stop</b> 은 해당 백업을 불완전 종료시킵니다. 다음 주기에 처음부터 다시 돕니다. 꼭 필요할 때만 누릅니다.'),
      F('Last activities 표 머리', 332, '최근 완료 작업 표. 컬럼은 <b>ID · Computer name · Action · Details · Starting time · Required time · Used Storage</b>. 최신 순입니다.', '최근 작업 일정 수만 표시', '실패·0바이트 작업이 반복되는지 Used Storage 로 감시', 'ID 는 작업 종류별 번호라 서로 겹칩니다(복구 1·2·3 과 삭제 1·2·3 이 함께 보임). 정렬 기준으로 쓰지 말고 시각을 봅니다.'),
      F('Image restore (볼륨별)', 407, '복구 부팅 환경에서 이미지를 되돌린 기록입니다. 볼륨별로 한 줄씩 남습니다(<code>C:</code> · <code>SYSVOL</code> · <code>ESP</code>).', '복구를 했을 때만 생김', '복구 후 이 기록으로 시작 시각과 소요 시간 남기기', '이 랩의 복구는 C: 2분, 시스템 볼륨 1분, ESP 1분이었습니다. 실제 PC 는 용량에 비례해 늘어납니다.', 1240),
      F('Deleting full image backup', 518, '보관 개수 초과·용량 정리로 오래된 이미지를 지운 기록. Used Storage 가 음수(예: -8.98 GB)로 나옵니다.', '정리 창(Cleanup)에서 자동 실행', '삭제 용량 합계를 월말 통계와 대조', '음수 용량은 오류가 아니라 <b>확보된 용량</b>입니다. 이 목록에서 최신 백업이 지워졌다면 보관 설정이 너무 작은 것입니다.', 1240),
      F('Full image backup', 592, '성공한 전체 이미지 백업. Details 에 볼륨(<code>C:</code>), Required time 에 소요 시간, Used Storage 에 실제 증가 용량이 찍힙니다.', '주기(기본 14일)마다 1회', '소요 시간이 갑자기 길어지면 디스크·네트워크 병목 의심', '이 랩 값: 4.79 GB, 2분. 용량은 압축 VHD 기준 실사용만큼입니다.', 1240)
    ]),
    { t: 'h2', x: '수동 백업 실행 흐름 (실측 화면)' },
    { t: 'gallery', items: [['s3_01_running_start.png', '① 백업 시작 직후: 진행 표시가 뜸'], ['s3_02_running.png', '② 진행 중: Progress 와 남은 파일 수'], ['s3_06_done.png', '③ 완료 후 Last activities 에 기록'], ['s3_08_status_after.png', '④ Status 로 돌아와 Last image backup 갱신']] },
    { t: 'note', k: 'i', x: '<b>읽는 순서</b> Activities 에서 “시작했는가” → Logs 에서 “왜 실패했는가” → Statistics 에서 “얼마나 쌓이는가” 순으로 봅니다.' }
  ]
});

/* ───────── BACKUPS ───────── */
P('backups', {
  title: 'Backups', nav: 'Backups', group: '', ic: 'box',
  lead: '클라이언트별 백업 이력에 들어가서 파일을 내려받거나, 이미지를 지우는 화면입니다. 파일 단위 복구는 이 메뉴에서 끝납니다.',
  blocks: [
    { t: 'h2', x: '1단계 — 클라이언트 선택' },
    S('03_backups.png', 900, 'Backups — 클라이언트 목록', 1240, [
      F('Clients 표', 183, '백업이 있는 클라이언트 목록. <b>Computer name</b> 과 <b>Last file backup</b> 이 보입니다. 이름을 누르면 그 클라이언트의 백업 이력으로 들어갑니다.', '클라이언트당 1행', '복구 요청이 오면 이름부터 클릭', '이미지만 쓰는 구성이면 Last file backup 은 오래된 값이 정상입니다.')
    ]),
    { t: 'h2', x: '2단계 — 파일·이미지 백업 이력' },
    S('s3_07_image_backups.png', 900, 'Backups → Client (ID: 1) — File backups / Image backups', 1100, [
      F('브레드크럼 Clients > Client', 91, '상위 목록으로 돌아가는 경로. 클라이언트 번호(ID)가 함께 표시됩니다.', '—', '—', 'ID 는 서버 내부 번호이며 클라이언트 이름이 바뀌면 달라질 수 있습니다.', 330),
      F('File backups 표', 245, '파일 백업 이력. <b>Backup time · Backup ID · Incremental · Size · Archived · Actions</b>. 행을 누르면 폴더 트리에서 파일 단위로 내려받거나 되돌릴 수 있습니다.', '파일 백업을 끈 구성에서도 Full 1건(21 바이트)이 남을 수 있음', '파일 복구는 “원 위치 복구” 대신 다른 경로로 내려받아 비교 후 반영', '원 위치 복구는 현재 파일을 덮어씁니다.', 1160),
      F('Image backups 표', 383, '이미지 백업 이력. <b>Backup time · Volume · Incremental · Size · Archived · Actions</b>. 한 번의 이미지 백업이 <code>C:</code> · <code>ESP</code> · <code>SYSVOL</code> 세 줄로 나뉩니다.', '볼륨 3줄이 같은 시각', '복구 대상 시각이 세 볼륨에 모두 있는지 확인', '한 볼륨이라도 실패하면 완전 복구가 안 됩니다. 시각이 같은 세 줄이 모두 있어야 합니다.', 1160),
      F('Archived 체크', 245, '체크하면 자동 삭제 대상에서 제외(보관 지정)됩니다. 이름 옆 <b>?</b> 로 설명이 열립니다.', '해제', '변경 전·감사 직전 시점에만 체크', '체크한 백업은 용량을 계속 차지합니다. <a href="#/cs-archive">Archive</a> 규칙과 별개로 수동 보관됩니다.', 900),
      F('Delete (Actions)', 383, '해당 이미지를 삭제 예정으로 표시합니다. 한 번 더 확인 후 지웁니다. 용량이 급하면 <b>Delete now</b> 로 즉시 삭제.', '—', '용량 확보 목적이 아니면 누르지 않음', '삭제는 되돌릴 수 없습니다. 최신 이미지는 지우지 않습니다.', 1130)
    ]),
    { t: 'h2', x: '활용 시나리오' },
    { t: 'tbl', head: ['상황', '경로', '유의'], rows: [
      ['실수로 지운 파일 1~2개', 'Backups → 클라이언트 → File backups → 시점 선택 → 파일 다운로드', '폴더는 ZIP 으로 받을 수 있습니다'],
      ['PC 전체 복구', '<a href="#/restore">OS 이미지 복구</a> (복구 부팅 환경)', '웹에서는 이미지를 VHD 로 받을 수도 있으나, 통째 복구는 복구 환경이 정석'],
      ['저장소 용량 확보', '오래된 이미지 Delete → Delete now', '삭제 후 <a href="#/statistics">Statistics</a> 반영은 하루 뒤']
    ] }
  ]
});

/* ───────── STATISTICS ───────── */
P('statistics', {
  title: 'Statistics', nav: 'Statistics', group: '', ic: 'chart',
  lead: '저장소가 얼마나 쌓이는지 보는 화면입니다. 장애 대응이 아니라 <b>증설 시점을 정하는 용도</b>입니다.',
  blocks: [
    S('05_statistics.png', 2334, 'Statistics — 사용량 그래프와 클라이언트별 표', 1100, [
      F('Overview · Clients 버튼', 86, '위쪽 두 컨트롤. <b>Overview</b> 는 서버 전체 합산, <b>Clients</b> 드롭다운은 클라이언트 하나만 골라 그 사용량을 봅니다.', 'Overview', '용량이 늘어난 원인을 찾을 때 Clients 로 좁힘', '그래프는 하루 1회 갱신됩니다. 방금 한 백업은 바로 안 보입니다.', 250),
      F('Storage usage 그래프', 400, '저장소 사용량의 시간별 추이(선 그래프). 이 랩은 5.2 GB 부근에서 완만히 증가합니다.', '기본 보기: day', '월말 캡처로 증가 속도 기록', '세로축 눈금이 같은 값으로 반복 표시될 수 있습니다(소규모일 때). 값은 표를 기준으로 읽습니다.', 600),
      F('day | month | year', 665, '그래프 집계 단위 전환 링크.', 'day', '추세는 month, 장기 계획은 year', '처음 며칠은 데이터가 적어 month/year 가 비어 보입니다.', 1060),
      F('Backup Statistics 표', 890, '클라이언트별 <b>Images · Files · All</b> 용량. 이 랩: Images 5.22 GB, Files 21 바이트. Search · Show · Copy/CSV/Print 는 Status 와 같습니다.', '—', 'CSV 로 월간 보관 후 증감 비교', 'Files 가 작고 Images 가 큰 것은 <b>이미지 전용 운영</b>일 때의 정상 패턴입니다.', 1200)
    ]),
    { t: 'note', k: 'g', x: '<b>증설 판단 공식</b> 월간 증가량 × 앞으로 6개월 &gt; 남은 여유 공간 이면 증설 또는 보관 개수 축소를 검토합니다. 전역 소프트 쿼터(<a href="#/general-server">95%</a>)에 닿기 전에 움직입니다.' }
  ]
});

/* ───────── LOGS ───────── */
P('logs', {
  title: 'Logs', nav: 'Logs', group: '', ic: 'doc',
  lead: '백업이 왜 실패했는지 확인하는 화면입니다. 백업 한 건마다 오류·경고 개수가 요약되고, 행을 누르면 전체 로그가 열립니다.',
  blocks: [
    S('04_logs.png', 900, 'Logs — 필터 · 로그 표 · Live Log · Reports', 1240, [
      F('Filter (레벨 + 클라이언트)', 87, '왼쪽 드롭다운은 표시 레벨(<b>Errors</b> / Warnings / Info 등), 오른쪽은 클라이언트 선택(<b>All clients</b>)입니다.', 'Errors · All clients', '평소엔 Errors 로 두고, 원인 파악 때 Warnings 까지 확장', 'Errors 로 필터되어 있어 비어 있으면 “이상 없음”이 아니라 “오류 기록 없음”입니다. 백업이 안 돈 경우는 Activities 도 같이 봅니다.', 480),
      F('Logs 표', 199, '<b>Computer name · Backup time · Errors · Warnings · Action</b>. 한 줄 = 백업 1건. Action 의 링크로 해당 백업의 상세 로그를 엽니다.', '조건에 맞는 항목 없으면 “No entries for this filter”', '실패 건은 상세 로그의 마지막 Error 줄부터 읽기', '로그는 일정 기간 뒤 자동 정리됩니다. 장애 증빙은 따로 저장합니다.'),
      F('Live Log', 332, '진행 중인 백업의 로그를 실시간으로 봅니다. 클라이언트를 고르면 현재 진행 로그가 흐릅니다.', 'All clients', '느린 백업의 병목(느린 폴더·재시도)을 볼 때', '창을 닫으면 이어서 볼 수 없습니다. 끝난 로그는 위 표에서 봅니다.', 200),
      F('Reports', 332, '로그 요약을 메일로 받을 수신자·조건을 정하는 영역입니다.', '“You need to create a user to be able to send reports” (사용자 없을 때)', '관리자 계정 생성 → <a href="#/mail">Mail</a> 설정 → Reports 수신자 지정', '이 영역은 <b>사용자 계정과 메일 서버가 모두 있어야</b> 활성화됩니다.', 1240)
    ]),
    { t: 'h2', x: '로그 레벨' },
    { t: 'tbl', head: ['레벨', '뜻', '대응'], rows: [
      ['Info', '정상 진행 기록', '없음'],
      ['Warning', '일부 파일 건너뜀, 지연, 재시도 등. 백업은 완료', '반복되면 원인 확인'],
      ['Error', '백업 실패 또는 일부 실패', '당일 안에 원인 해결']
    ] }
  ]
});

/* ───────── SETTINGS HUB ───────── */
P('settings', {
  title: 'Settings', nav: 'Settings 개요', group: 'Settings', ic: 'gear',
  lead: 'Settings 는 두 층입니다. 서버 전체에 적용되는 <b>General · Mail · LDAP/AD · Users</b> 와, 클라이언트(또는 그룹)별 정책인 <b>Client settings</b> 입니다. 아래 지도에서 원하는 탭을 바로 열 수 있습니다.',
  blocks: [
    { t: 'note', k: 'i', x: '<b>구조 주의</b> General 탭 안에도 <b>Server</b> 와 함께 File Backups · Image Backups · Permissions · Client · Archive · Alerts · Local/passive · Internet/Active · Advanced 가 있습니다. 이쪽은 <b>모든 클라이언트의 기본값</b>이고, Client settings 는 같은 탭 구성을 클라이언트(또는 그룹)별로 덮어쓰는 화면입니다. 항목 설명은 두 곳에서 동일합니다.' },
    { t: 'h2', x: '탭 지도' },
    { t: 'cards', items: [
      ['general-server', 'General → Server', '저장 경로, 동시 백업 수, 정리 시간, 쿼터, 자동 업데이트', '15개 항목'],
      ['mail', 'Mail', 'SMTP 서버·계정·TLS, 테스트 메일', '10개 항목'],
      ['ldap', 'LDAP/AD', '디렉터리 계정으로 웹 로그인', '12개 항목'],
      ['users', 'Users', '웹 로그인 계정과 권한', 'Create user'],
      ['cs-file', 'Client settings → File Backups', '파일 백업 주기·보관·포함/제외', '10개 항목'],
      ['cs-image', 'Client settings → Image Backups', '이미지 주기·보관·볼륨·형식', '8개 항목'],
      ['cs-perm', 'Client settings → Permissions', '클라이언트 PC 사용자가 할 수 있는 일', '13개 항목'],
      ['cs-client', 'Client settings → Client', '시작 지연·백업 창·이름·쿼터', '6개 항목'],
      ['cs-archive', 'Client settings → Archive', '장기 보관 규칙', '표 형식'],
      ['cs-alerts', 'Client settings → Alerts', '오래됨 판정·알림 메일', '7개 항목'],
      ['cs-net', 'Client settings → Local / Internet', '로컬·인터넷 클라이언트 전용 옵션', '캡처 없음'],
      ['cs-adv', 'Client settings → Advanced', '전송 방식·스냅샷·스레드 등', '27개 항목']
    ] },
    { t: 'h2', x: '값 상속과 아이콘 (Client settings 공통)' },
    { t: 'p', x: 'Client settings 의 각 줄 오른쪽에는 작은 아이콘 버튼이 붙어 있습니다. 이 값이 어디서 왔는지를 뜻합니다.' },
    { t: 'tbl', head: ['아이콘', '의미', '쓰임'], rows: [
      ['🏠 집', '서버 기본값(또는 그룹 값)을 그대로 사용', '모든 클라이언트에 같은 정책을 줄 때'],
      ['🔒 자물쇠', '이 클라이언트만의 개별 값으로 고정', '특정 PC 만 다르게 할 때'],
      ['도로 표지판 모양', '상위 값과 이 클라이언트 값을 합쳐서 적용(제외 목록 등)', 'Excluded files, Volumes 같은 목록형 항목'],
      ['Reset 🔒', '화면 맨 위. 이 클라이언트의 개별 값을 모두 지우고 기본으로 되돌림', '실험을 취소할 때']
    ] },
    { t: 'note', k: 'w', x: '<b>저장 규칙</b> 각 탭 오른쪽 아래의 <b>Save</b> 를 눌러야 반영됩니다. 탭을 바꾸기 전에 저장하지 않으면 입력이 사라집니다. 저장 후에는 화면 상단에 저장 완료 표시가 뜨는지 확인합니다.' },
    { t: 'h2', x: '권장 최소 구성 (소규모 이미지 중심 운영)' },
    { t: 'tbl', head: ['순서', '탭', '할 일'], rows: [
      ['1', '<a href="#/users">Users</a>', '관리자 1명 생성 → Status 경고 해소'],
      ['2', '<a href="#/general-server">General → Server</a>', '저장 경로·정리 시간·쿼터 확인'],
      ['3', '<a href="#/cs-image">Image Backups</a>', '볼륨·주기·보관 확정, 필요 없으면 파일 백업은 Disable'],
      ['4', '<a href="#/cs-client">Client</a>', '백업 창을 야간으로'],
      ['5', '<a href="#/mail">Mail</a> + <a href="#/cs-alerts">Alerts</a>', '실패 알림 메일 수신 확인']
    ] }
  ]
});

/* ───────── GENERAL / SERVER ───────── */
P('general-server', {
  title: 'General → Server', nav: 'General → Server', group: 'Settings', ic: 'gear',
  lead: '서버 전체에 한 번만 정하는 기본값입니다. 첫 백업 <b>이전</b>에 저장 경로를 확정하는 것이 가장 중요합니다.',
  blocks: [
    S('06_settings_general_server.png', 1020, 'Settings → General → Server', 1040, [
      F('Backup storage path', 185, '백업 데이터가 쌓이는 서버 폴더. 이 랩은 <code>C:\\urbackup_store</code>.', '<code>C:\\urbackup_store</code> (이 랩)', '운영체제와 분리된 대용량 전용 볼륨', '백업이 있는 상태에서 경로를 바꾸면 기존 백업이 따라 옮겨지지 않습니다. 첫 백업 이전에 끝냅니다.'),
      F('Server URL for client file/backup access/browsing', 234, '클라이언트 트레이·알림에서 백업 열람 링크를 만들 때 쓰는 서버 웹 주소.', '빈칸(회색 예시 <code>http://example.com:55414</code>)', '외부에서 열람할 일이 없으면 비움', '내부 IP 를 넣고 외부 PC 가 열람하려 하면 링크가 열리지 않습니다.'),
      F('Do not do image backups', 283, '체크하면 서버 전체에서 이미지 백업을 하지 않습니다.', '해제', '해제 유지', 'OS 통째 복구가 목적인데 이 항목이 켜져 있으면 이미지가 아예 안 만들어집니다.'),
      F('Do not do file backups', 325, '체크하면 서버 전체에서 파일 백업을 하지 않습니다.', '해제', '이미지 전용이면 여기보다 클라이언트별 Disable 로 끔', '전체 스위치입니다. 일부 PC 만 파일 백업이 필요하면 켜지 않습니다.'),
      F('Automatically shut down server', 367, '백업할 것이 없을 때 서버를 자동 종료.', '해제', '상시 서버는 해제', '켜면 다음 백업 때 서버가 꺼져 있어 클라이언트가 Offline 으로 보입니다. 절전형 NAS 용도입니다.'),
      F('Download client from update server', 409, '클라이언트 설치 파일·업데이트를 공식 업데이트 서버에서 내려받음.', '체크', '인터넷이 되면 체크, 폐쇄망은 해제 후 수동 반입', '폐쇄망에서 체크 상태면 다운로드 실패 메시지가 로그에 쌓입니다.'),
      F('Show when a new server version is available', 451, '새 서버 버전이 나오면 웹 화면에 알림.', '체크', '체크 유지', '알림이 뜬다고 바로 올리지 않습니다. 복구 환경(Restore Stick)과 버전이 맞는지 먼저 확인합니다.'),
      F('Autoupdate clients', 493, '서버 버전에 맞춰 클라이언트를 자동으로 갱신.', '체크', '시험 PC 에서 먼저 확인 후 전체 적용', '서버를 올리는 순간 모든 클라이언트가 따라 올라갑니다. 되돌리기 어렵습니다.'),
      F('Max simultaneous backups', 535, '서버가 동시에 처리하는 백업 작업 수의 상한.', '100', '소규모는 2~4, 저장소가 단일 HDD 면 2', '값이 크면 디스크 경합으로 오히려 전체가 느려집니다.'),
      F('Max recently active clients', 584, 'Status 의 “최근 활동” 목록에 올리는 클라이언트 수 상한.', '10000', '기본 유지', '일반 환경에서는 바꿀 이유가 없습니다.'),
      F('Nondefault temporary file directory', 633, '백업 중간 파일을 두는 임시 폴더를 기본 위치가 아닌 곳으로 지정.', '빈칸(저장 경로 아래 <code>urbackup_tmp_files</code>)', '임시 폴더를 빠른 디스크(SSD)로 분리하면 이미지 백업이 빨라짐', '여기도 백신 예외에 포함해야 합니다(<a href="#/status">Status 경고</a> 참고).'),
      F('Cleanup time window', 682, '오래된 백업 삭제·DB 정리를 허용하는 시간대. 형식: <code>요일/시작-끝</code>, 예) <code>1-7/3-4</code> 는 매일 03~04시. 오른쪽 ? 에 설명.', '<code>1-7/3-4</code>', '백업 창과 겹치지 않는 새벽 시간', '창이 너무 좁으면 정리가 덜 돼 저장소가 꽉 찹니다. 1시간 이상 확보.'),
      F('Automatically backup UrBackup database', 731, '서버 내부 DB(백업 목록·설정)를 자동으로 백업.', '체크', '체크 유지', '이 DB 가 깨지면 백업 파일이 있어도 목록을 잃습니다. DB 백업본은 저장소와 다른 디스크에도 복사해 둡니다.'),
      F('Total max backup speed for local network', 773, '로컬(LAN) 전체 백업 속도 상한(MBit/s).', '<code>-</code> (제한 없음)', '업무시간 백업이 필요한 환경에서만 제한', '너무 낮추면 백업이 백업 창을 넘깁니다.'),
      F('Global soft filesystem quota', 822, '저장소 볼륨 사용률이 이 값을 넘으면 정리 시 오래된 백업을 지워 공간 확보. ? 에 설명.', '<code>95%</code>', '80~90%', '소프트 쿼터라서 순간적으로 넘을 수 있습니다. 95% 는 여유가 거의 없으니 낮춥니다.')
    ]),
    { t: 'note', k: 'g', x: '<b>이 랩 적용 예</b> 저장 경로 <code>C:\\urbackup_store</code> 를 첫 백업 전에 지정했고, 정리 시간은 기본 <code>1-7/3-4</code> 를 그대로 썼습니다.' }
  ]
});

/* ───────── MAIL ───────── */
P('mail', {
  title: 'Mail', nav: 'Mail', group: 'Settings', ic: 'mail',
  lead: '서버가 알림·로그 보고 메일을 보낼 때 쓰는 SMTP 설정입니다. 메일이 안 가면 백업이 실패해도 아무도 모릅니다.',
  blocks: [
    S('07_settings_mail.png', 900, 'Settings → Mail', 950, [
      F('Mail server name', 165, 'SMTP 서버 주소.', '빈칸', '사내 릴레이 또는 메일 제공사 SMTP 주소', '빈칸이면 메일 기능 전체가 꺼진 상태입니다.'),
      F('Mail server port', 214, 'SMTP 포트.', '<code>25</code>', 'STARTTLS <code>587</code> · SMTPS <code>465</code>', '25 는 많은 회선·제공사에서 막혀 있습니다.'),
      F('Mail server username (empty for none)', 263, 'SMTP 인증 계정. 인증 없는 릴레이면 비움.', '빈칸', '전용 발송 계정', '개인 계정을 쓰지 않습니다. 비밀번호 변경 시 알림이 끊깁니다.'),
      F('Mail server password', 325, 'SMTP 인증 비밀번호.', '빈칸', '앱 비밀번호 사용', '서버에 저장됩니다. 화면·문서에는 마스킹해 공유합니다.'),
      F('Sender E-Mail Address', 373, '보낸 사람 주소(From).', '빈칸', '<code>urbackup@회사도메인</code> 처럼 식별 가능한 값', '도메인 SPF 가 맞지 않으면 스팸함으로 갑니다.'),
      F('Send mails only with SSL/TLS', 423, '암호화 연결이 안 되면 발송 거부.', '해제', '체크', '체크했는데 서버가 TLS 를 지원하지 않으면 전송 실패합니다.'),
      F('Check SSL/TLS certificate', 465, '메일 서버 인증서 유효성 검사.', '해제', '공인 인증서면 체크', '사설 인증서에서 체크하면 연결이 거부됩니다.'),
      F('Use SSL encrypted SMTP (SMTPS) instead of SMTP with STARTTLS', 507, '연결 시작부터 TLS 를 쓰는 방식(포트 465)으로 전환.', '해제', '포트 465 를 쓸 때만 체크', '포트와 방식이 맞지 않으면 연결이 멈춥니다.'),
      F('Server admin mail address', 569, '서버 관리자가 받을 주소(시스템 경고용).', '빈칸', '그룹 메일 주소', '개인 한 명 주소로 두면 휴가 중 경고를 놓칩니다.'),
      F('Send test mail to this email address after saving…', 618, '저장 직후 이 주소로 테스트 메일을 보냄. 비우면 안 보냄.', '빈칸', '처음 설정 때 반드시 입력', '테스트 메일이 오기 전까지는 설정이 끝난 것이 아닙니다.')
    ]),
    { t: 'steps', items: [['SMTP 서버·포트·계정 입력', ''], ['마지막 칸에 내 주소 입력', ''], ['Save → 테스트 메일 수신 확인', '스팸함도 확인'], ['<a href="#/cs-alerts">Alerts</a> 탭에서 수신 주소 지정', '']] }
  ]
});

/* ───────── LDAP ───────── */
P('ldap', {
  title: 'LDAP/AD', nav: 'LDAP/AD', group: 'Settings', ic: 'key',
  lead: '회사 디렉터리(Active Directory/LDAP) 계정으로 웹에 로그인하게 하는 연동입니다. 화면 상단 경고 문구대로 <b>개발·시험 단계 기능</b>이라 운영 핵심 경로로 쓰지 않는 편이 안전합니다.',
  blocks: [
    { t: 'note', k: 'r', x: '<b>화면 경고</b> “LDAP/AD login is currently undergoing development and testing. Please do not expect it to work.” 로컬 관리자 계정은 반드시 별도로 남겨 둡니다.' },
    S('08_settings_ldap.png', 927, 'Settings → LDAP/AD', 950, [
      F('Enable logins via LDAP/AD', 231, '디렉터리 로그인을 켭니다.', '해제', '시험 후에만 체크', '설정이 틀린 채 켜면 외부 로그인이 막힙니다. 로컬 관리자는 계속 쓸 수 있어야 합니다.'),
      F('LDAP/AD server name', 279, '도메인 컨트롤러 주소.', '<code>example.com</code> (예시값)', '실제 DC 이름 또는 도메인', '예시값 그대로 두고 켜면 항상 실패합니다.'),
      F('LDAP/AD server port', 328, '디렉터리 포트.', '<code>3268</code> (글로벌 카탈로그)', '단일 도메인 <code>389</code>, 암호화 <code>636</code> · <code>3269</code>', '방화벽에서 서버 → DC 방향 허용 필요.'),
      F('LDAP/AD user name prefix', 377, '사용자가 입력한 이름 앞에 붙일 문자열(예: 도메인\\).', '<code>example\\</code>', '<code>회사도메인\\</code>', '앞뒤 중 한쪽만 씁니다. 로그인 형식(NetBIOS/UPN)에 맞춥니다.'),
      F('LDAP/AD user name suffix', 426, '이름 뒤에 붙일 문자열(UPN 형식 <code>@회사.com</code>).', '빈칸', 'UPN 로그인이면 사용', 'prefix 와 동시에 쓰면 이름이 이중으로 붙습니다.'),
      F('LDAP/AD group and class query', 475, '로그인 후 사용자의 그룹·클래스를 조회하는 LDAP 질의문.', 'DC=example,DC=com?memberOf,objectClass?sub?(sAMAccountName={USERNAME})', '회사 DN 으로 교체', 'Base DN 이 틀리면 로그인은 되는데 권한이 비어 보입니다.'),
      F('LDAP/AD group key name in query', 524, '질의 결과에서 그룹을 담은 속성 이름.', '<code>memberOf</code>', '기본 유지', 'AD 기준 값입니다. 다른 디렉터리는 속성명이 다릅니다.'),
      F('LDAP/AD class key name in query', 573, '질의 결과에서 객체 종류를 담은 속성 이름.', '<code>objectClass</code>', '기본 유지', '—'),
      F('LDAP/AD group rights map', 622, '그룹 → 권한 매핑. 형식 <code>그룹DN==&gt;권한=범위</code>.', '<code>CN=Domain Admins,*==&gt;all=all</code>', '“백업 관리자” 그룹에만 <code>all=all</code>', 'Domain Admins 전원이 UrBackup 관리자가 됩니다. 범위를 좁힙니다.'),
      F('LDAP/AD class rights map', 671, '객체 클래스 → 권한 매핑. 일반 사용자에게 읽기 전용 권한을 줄 때.', '<code>user==&gt;lastacts={AUTOCLIENTS},progress=…,status=…</code>', '읽기 전용(status·lastacts)만 부여', '<code>{AUTOCLIENTS}</code> 는 본인에게 연결된 클라이언트만을 뜻합니다.'),
      F('Test login with this user', 720, '저장 시 이 계정으로 로그인 시험.', '빈칸', '시험 계정 입력', '시험 계정이 통과해야 운영 반영.'),
      F('Password for test user', 769, '시험 계정 비밀번호.', '빈칸', '시험 후 즉시 지우기', '화면에 남지 않도록 시험 후 비웁니다.')
    ])
  ]
});

/* ───────── USERS ───────── */
P('users', {
  title: 'Users', nav: 'Users', group: 'Settings', ic: 'users',
  lead: '웹에 로그인하는 계정을 만드는 곳입니다. 계정이 하나도 없으면 로그인 없이 누구나 열립니다. 설치 후 가장 먼저 하는 설정입니다.',
  blocks: [
    S('09_settings_users.png', 900, 'Settings → Users (계정 없음)', 190, [
      F('Username', 145, '로그인 이름 열.', '계정 없음 → “No Users”', '<code>admin</code> 외에 개인별 계정', '공용 계정은 누가 지웠는지 추적할 수 없습니다.', 113),
      F('Rights', 145, '계정이 가진 권한 요약 열.', '—', '관리자: 전체 권한(<code>all</code>)', '권한은 메뉴(status·logs·settings 등)와 클라이언트 범위의 조합입니다.', 553),
      F('Actions', 145, '비밀번호 변경·권한 수정·삭제.', '—', '퇴사자 계정은 즉시 삭제', '마지막 관리자 계정은 삭제하지 않습니다.', 878),
      F('Create user', 259, '계정 생성 대화상자를 엽니다. 이름·비밀번호·권한(전체 관리자 또는 항목별)을 지정합니다.', '—', '첫 계정은 전체 관리자. 점검 전용 계정은 <code>status</code> · <code>lastacts</code> · <code>logs</code> 만', '권한 범위를 모르는 채 <code>all</code> 을 나눠주지 않습니다.', 215)
    ]),
    { t: 'h2', x: '권한 설계 예' },
    { t: 'tbl', head: ['계정', '권한', '용도'], rows: [
      ['admin', '전체', '설정 변경, 복구, 삭제 담당 1명'],
      ['점검 전용', 'status · lastacts · progress · logs', '매일 아침 확인만 하는 담당'],
      ['복구 담당', '위 + browse_backups(해당 클라이언트)', '사용자 파일 복구 요청 처리']
    ] },
    { t: 'note', k: 'w', x: '<b>비밀번호 분실</b> 관리자 비밀번호를 잃으면 서버에서 <code>urbackupsrv reset-admin</code> 으로 재설정합니다. 비밀번호는 문서·메신저에 평문으로 남기지 않고 별도 보관합니다.' }
  ]
});

/* ───────── CLIENT SETTINGS: FILE ───────── */
P('cs-file', {
  title: 'Client settings → File Backups', nav: 'File Backups', group: 'Settings', ic: 'file',
  lead: '파일 단위 백업의 주기·보관 개수·대상 폴더입니다. 이 랩은 이미지 전용이라 두 주기를 모두 <b>Disable</b> 로 꺼 둔 상태입니다(입력칸이 회색인 이유).',
  blocks: [
    S('10_client_01_file_backups.png', 932, 'Settings → Client settings → [Client] → File Backups', 1190, [
      F('Interval for incremental file backups', 291, '증분 파일 백업 주기(시간). 옆 <b>Disable</b> 체크 시 증분 백업을 하지 않습니다.', '<code>1</code> 시간', '업무 PC 는 1~4시간, 서버는 상황별', '체크하면 입력칸이 회색이 되며 값이 무시됩니다. 이 랩은 Disable 체크.'),
      F('Interval for full file backups', 340, '전체 파일 백업 주기(일).', '<code>7</code> 일', '주 1회 → 용량 부담이 크면 14~30일', '전체 백업은 시간·용량이 큽니다. 낮 시간에 겹치면 PC 가 느려집니다.'),
      F('Maximal number of incremental file backups', 389, '증분 백업을 최대 몇 개까지 보관할지.', '<code>30</code>', '주기와 곱해 보관 일수를 계산(예: 1시간 × 30 = 약 30시간)', '값이 작으면 오래된 시점이 빨리 사라집니다.'),
      F('Minimal number of incremental file backups', 438, '용량이 부족해도 최소한 남길 증분 개수.', '<code>40</code>', '최대 값과 같거나 작게 정리', '화면 기본값은 최대(30)보다 최소(40)가 큽니다. 이 경우 최소 값 기준으로 보관됩니다.'),
      F('Maximal number of full file backups', 487, '전체 백업 최대 보관 개수.', '<code>4</code>', '월 1회면 12', '개수 × 전체 용량이 곧 저장소 사용량입니다.'),
      F('Minimal number of full file backups', 536, '용량 부족 시에도 남길 최소 전체 개수.', '<code>2</code>', '2 이상 유지', '1 로 내리면 정리 중 유일한 시점이 사라질 위험이 있습니다.'),
      F('Excluded files (with wildcards)', 585, '백업에서 뺄 경로·패턴. 세미콜론으로 구분, <code>*</code> 사용. 예) <code>C:\\Windows\\system32\\Log*</code>.', '시스템 임시·로그 경로가 미리 채워짐', '캐시·임시·가상머신 이미지 추가', '표지판 모양 아이콘(병합)이라 서버/그룹 값에 이 값이 더해집니다. 입력 오타가 그대로 누락이 됩니다.'),
      F('Included files (with wildcards)', 634, '이 패턴에 맞는 파일만 백업(비우면 전체).', '빈칸', '특정 확장자만 백업할 때', '비어 있지 않으면 목록 밖 파일이 전부 누락됩니다. 의도 없이 채우지 않습니다.'),
      F('Default directories to backup', 683, '기본 백업 대상 폴더 목록. ? 에 형식 설명.', '빈칸', '문서·DB 덤프 경로만 최소 지정', '경로가 틀려도 백업은 “성공”으로 끝날 수 있습니다. 아래 optional 체크와 같이 봅니다.'),
      F('Directories to backup are optional by default', 732, '대상 폴더가 없어도 오류로 보지 않음.', '해제', '이동식 폴더·선택적 경로만 체크', '체크하면 경로 오타가 알림 없이 지나갑니다.')
    ]),
    { t: 'note', k: 'i', x: '<b>보관 일수 계산</b> 증분 주기 × 최대 개수 = 증분 이력 길이, 전체 주기 × 최대 개수 = 전체 이력 길이입니다. 복구 요구(예: “30일 전 파일”)에서 거꾸로 맞춥니다.' }
  ]
});

/* ───────── CLIENT SETTINGS: IMAGE ───────── */
P('cs-image', {
  title: 'Client settings → Image Backups', nav: 'Image Backups', group: 'Settings', ic: 'disk',
  lead: '디스크를 통째로 저장하는 이미지 백업 정책입니다. PC 한 대를 그대로 되살리는 것이 목적이라면 이 탭이 핵심입니다.',
  blocks: [
    S('10_client_02_image_backups.png', 900, 'Settings → Client settings → [Client] → Image Backups', 1190, [
      F('Interval for incremental image backups', 291, '증분 이미지 주기(일). 바뀐 블록만 저장합니다. 옆 Disable 로 끔.', '<code>1</code> 일', '매일(야간)', '증분은 이전 이미지에 의존합니다. 기반 이미지가 지워지면 복구가 불가능해지므로 보관 개수와 함께 설계합니다.'),
      F('Interval for full image backups', 340, '전체 이미지 주기(일).', '<code>14</code> 일', '14~30일', '전체 이미지는 디스크 사용량만큼 시간·용량이 듭니다.'),
      F('Maximal number of incremental image backups', 389, '증분 이미지 최대 보관 개수.', '<code>7</code>', '7~14', '값 × 증분 주기가 증분 보관 기간입니다.'),
      F('Minimal number of incremental image backups', 438, '용량이 모자라도 남길 증분 최소 개수.', '<code>4</code>', '4 이상', '최대보다 크게 두지 않습니다.'),
      F('Maximal number of full image backups', 487, '전체 이미지 최대 보관 개수.', '<code>2</code>', '최소 2, 저장소가 넉넉하면 3~4', '1 개만 두면 그 한 장이 손상될 때 복구 수단이 사라집니다.'),
      F('Minimal number of full image backups', 536, '정리 시에도 반드시 남기는 전체 이미지 최소 개수.', '<code>2</code>', '2', '1 로 낮추지 않습니다.'),
      F('Volumes to backup', 585, '이미지로 저장할 볼륨 글자 목록(콤마 구분). <code>ALL</code> 또는 <code>C</code>. ? 에 설명.', '<code>C</code> (이 랩)', '시스템 볼륨 + 필요 시 데이터 볼륨', '시스템 예약 파티션(ESP·SYSVOL)은 C 를 고르면 함께 저장됩니다. <b>복구 시 세 볼륨이 모두 있어야</b> 부팅됩니다.'),
      F('Image backup file format', 634, '이미지 저장 형식. 이 랩은 <b>Compressed VHD</b>(압축 비표준 가상 디스크).', 'Compressed VHD', '용량 절감이 필요하면 압축형, 다른 도구와 호환이 필요하면 VHD/VHDX', '압축형은 UrBackup 전용에 가깝습니다. 다른 도구로 바로 마운트하려면 비압축 형식을 고릅니다.')
    ]),
    { t: 'h2', x: '용량 산정 예' },
    { t: 'tbl', head: ['항목', '이 랩 실측', '산식'], rows: [
      ['클라이언트 C: 사용량', '12.2 GB', '—'],
      ['전체 이미지 1회', '약 4.8~5.4 GB', '압축 후 실사용'],
      ['전체 2개 + 증분 7개 상한', '약 12~15 GB', '전체 × 2 + 일 변화량 × 7']
    ] },
    { t: 'note', k: 'w', x: '<b>삭제된 최신 이미지 주의</b> 저장소가 부족하면 정리 창에서 오래된 이미지부터 지워지지만 최소 개수는 지켜집니다. 최소 개수를 채울 공간이 없으면 백업이 실패합니다. Statistics 로 미리 확인합니다.' }
  ]
});

/* ───────── CLIENT SETTINGS: PERMISSIONS ───────── */
P('cs-perm', {
  title: 'Client settings → Permissions', nav: 'Permissions', group: 'Settings', ic: 'shield',
  lead: '클라이언트 PC 의 트레이 아이콘에서 사용자가 직접 할 수 있는 일을 제한합니다. 웹 계정 권한(Users)과는 별개입니다.',
  blocks: [
    S('10_client_03_permissions.png', 1131, 'Settings → Client settings → [Client] → Permissions', 1135, [
      F('Allow client-side changing of the directories to backup', 291, '사용자가 백업 대상 폴더를 바꿀 수 있음.', '체크', '직원 PC 는 해제', '허용하면 사용자가 백업 대상을 줄여 중요 폴더가 빠집니다.'),
      F('Allow client-side starting of full file backups', 353, '트레이에서 전체 파일 백업을 직접 시작.', '체크', '해제(서버 일정만)', '낮 시간 전체 백업으로 PC 가 느려질 수 있습니다.'),
      F('Allow client-side starting of incremental file backups', 402, '증분 파일 백업 수동 시작.', '체크', '체크(가벼움)', '—'),
      F('Allow client-side starting of full image backups', 464, '전체 이미지 백업 수동 시작.', '체크', '해제', '디스크 통째 읽기라 PC 와 네트워크에 부담이 큽니다.'),
      F('Allow client-side starting of incremental image backups', 513, '증분 이미지 수동 시작.', '체크', '필요 시 체크', '—'),
      F('Allow client-side viewing of backup logs', 575, '트레이에서 백업 로그 열람.', '체크', '체크', '로그에 경로명이 보입니다. 민감한 환경은 해제.'),
      F('Allow client-side pausing of backups', 624, '사용자가 백업을 일시정지.', '체크', '해제 또는 사용 안내', '자주 정지하면 “오래됨” 경고가 쌓입니다.'),
      F('Allow client-side changing of settings', 673, '트레이에서 설정 변경.', '체크', '해제(관리자 암호 보호)', '켜 두면 서버 정책이 PC 마다 달라집니다. Advanced 의 “tray icon password” 와 함께 씁니다.'),
      F('Allow clients to quit the tray icon', 722, '트레이 아이콘 종료 허용.', '체크', '해제', '트레이를 끄면 사용자 알림이 사라집니다(백업 자체는 서비스로 계속 동작).'),
      F('Allow clients to start file restores', 771, '트레이에서 파일 복구 시작.', '체크', '체크', '복구는 원 위치를 덮어쓸 수 있습니다. 교육 안내 필요.'),
      F('Allow clients to configure components to backup', 820, '윈도 구성요소(Exchange 등) 백업 항목 설정.', '체크', '일반 PC 는 해제', '대부분 필요하지 않습니다.'),
      F('Allow clients to start component restores', 869, '구성요소 복구 시작.', '체크', '해제', '—'),
      F('Allow clients to restore/download backups of all clients given user credentials', 918, '사용자 인증을 하면 다른 클라이언트의 백업도 열람·복구할 수 있게 함.', '해제', '해제 유지', '켜면 다른 사람의 백업을 볼 수 있는 경로가 열립니다.')
    ]),
    { t: 'note', k: 'g', x: '<b>권장 세트</b> 일반 직원 PC: 증분 파일 시작 · 로그 열람 · 파일 복구만 허용하고 나머지는 해제.' }
  ]
});

/* ───────── CLIENT SETTINGS: CLIENT ───────── */
P('cs-client', {
  title: 'Client settings → Client', nav: 'Client', group: 'Settings', ic: 'monitor',
  lead: '이 클라이언트의 시작 지연·백업 시간대·이름·쿼터를 정합니다. 백업 창이 이 탭에 있어 “안 돈다” 문의의 절반이 여기서 풀립니다.',
  blocks: [
    S('10_client_04_client.png', 900, 'Settings → Client settings → [Client] → Client', 1120, [
      F('Delay after system startup', 291, 'PC 부팅 후 백업을 시작하기까지 기다리는 시간(분).', '<code>0</code> 분', '노트북은 5~10분', '부팅 직후 바로 백업하면 사용자 작업과 겹쳐 느려집니다.'),
      F('Backup window', 340, '백업을 허용하는 요일/시간. 형식 <code>요일/시-시</code>, 요일 1=월 … 7=일. <b>Show details ?</b> 로 예시.', '<code>1-7/0-24</code> (항상 허용)', '업무용 PC: <code>1-7/22-6</code> 같은 야간', '창 밖이면 아무리 주기가 지나도 백업이 시작되지 않고 상태가 “오래됨”이 됩니다.'),
      F('Client name', 389, '서버에서 이 클라이언트를 부르는 이름(비우면 PC 이름).', '빈칸', '비움', '이름을 바꾸면 새 클라이언트로 잡힐 수 있습니다.'),
      F('Perform autoupdates silently', 438, '클라이언트 자동 업데이트 때 사용자 팝업 없이 진행.', '체크', '체크', '업데이트 순간 서비스가 짧게 재시작됩니다.'),
      F('Soft client quota', 487, '클라이언트 한 대가 쓸 수 있는 저장 용량 상한(소프트).', '빈칸(제한 없음)', '중요도·크기에 맞춰 지정', '한 PC 가 저장소를 독식하지 않게 해줍니다. 초과 시 그 클라이언트의 오래된 백업이 정리됩니다.'),
      F('Additional virtual sub client names', 536, '한 PC 를 여러 논리 클라이언트(예: 사용자별)로 나눠 저장할 때 이름 추가.', '빈칸', '비움', '특수 용도입니다. 잘못 쓰면 백업 이력이 분산됩니다.')
    ])
  ]
});

/* ───────── CLIENT SETTINGS: ARCHIVE ───────── */
P('cs-archive', {
  title: 'Client settings → Archive', nav: 'Archive', group: 'Settings', ic: 'archive',
  lead: '주기적으로 특정 백업을 “보관본”으로 승격시켜, 일반 정리 규칙에서 빼고 길게 보관하는 기능입니다. 규정 보존·분기 기준점 같은 용도에 씁니다.',
  blocks: [
    S('10_client_05_archive.png', 900, 'Settings → Client settings → [Client] → Archive', 1180, [
      F('Archive every', 435, '보관본을 만드는 주기와 단위(days/weeks/months).', '빈칸', '예) 1 month', '비어 있으면 규칙이 추가되지 않습니다.', 195),
      F('Archive for', 435, '보관본을 유지하는 기간.', '빈칸', '예) 12 months', '보관 기간 × 주기만큼 용량이 늘어납니다.', 420),
      F('Archive window ?', 435, '보관본을 만들 수 있는 요일·시간 패턴.', '<code>*;*;*;*</code> (언제든)', '월말 야간 등으로 제한', '창과 주기가 맞지 않으면 보관본이 만들어지지 않습니다.', 610),
      F('Backup type', 435, '보관 대상 종류 선택(File backup / Image backup 등).', 'File backup', '이미지 전용이면 <b>Image backup</b> 으로 변경', '기본이 파일 백업이라, 이미지만 쓰는 환경에서는 바꾸지 않으면 아무것도 보관되지 않습니다.', 775),
      F('Volume letters', 435, '이미지 보관 시 대상 볼륨.', '<code>ALL</code>', '시스템 볼륨만 지정 가능', '이미지가 아닐 때는 비활성(회색)입니다.', 940),
      F('Next archival', 435, '다음 보관본이 만들어질 예정 시각(읽기 전용).', '—', '추가 후 값이 채워지는지 확인', '값이 안 보이면 규칙이 저장되지 않은 것입니다.', 1060),
      F('Add', 435, '위 입력으로 규칙을 목록에 추가.', '—', '추가 후 반드시 오른쪽 아래 Save', 'Add 만 누르고 Save 를 빼먹는 실수가 잦습니다.', 1165)
    ]),
    { t: 'note', k: 'w', x: '<b>용량 경고</b> 보관본은 자동 삭제에서 빠집니다. 매월 전체 이미지(5 GB)를 12개월 보관하면 60 GB 가 추가로 고정됩니다. 도입 전에 저장소 여유를 계산합니다.' }
  ]
});

/* ───────── CLIENT SETTINGS: ALERTS ───────── */
P('cs-alerts', {
  title: 'Client settings → Alerts', nav: 'Alerts', group: 'Settings', ic: 'bell',
  lead: '“백업 상태가 Ok 에서 Not ok 로 바뀌는 시점”과 그때 보낼 메일을 정합니다.',
  blocks: [
    S('10_client_06_alerts.png', 900, 'Settings → Client settings → [Client] → Alerts', 1100, [
      F('Alert script', 291, '경고 메일을 만들 때 쓰는 스크립트 선택. 오른쪽 <b>Edit scripts</b> 로 직접 편집.', 'Default', 'Default', '사용자 정의 스크립트는 오류가 나면 알림이 아예 안 갑니다. 먼저 테스트.'),
      F('Number of times the file backup interval after which the file backup status is set to not ok', 340, '파일 백업이 주기의 몇 배 지나면 상태를 Not ok 로 바꿀지.', '<code>3</code>', '서버 2~3, 노트북 5~7', '값이 작으면 휴가·출장 때마다 경고가 뜹니다. 너무 크면 장애를 늦게 압니다.'),
      F('Number of times the image backup interval after which the image backup status is set to not ok', 402, '이미지 백업의 Not ok 기준(주기의 배수).', '<code>3</code>', '3 (증분 주기 1일이면 3일 무백업 시 경고)', '증분 주기와 전체 주기 중 어느 쪽 기준으로 계산되는지 시험 한 번으로 확인한 뒤 값을 정합니다. 너무 작으면 상시 경고가 떠서 무뎌집니다.'),
      F('E-Mail addresses (separated by \';\') to notify once the image/file backup status is not ok', 484, '상태가 나빠지면 알릴 주소(세미콜론 구분).', '빈칸', '관리자 그룹 메일', '빈칸이면 화면에서만 보입니다. 메일 서버(<a href="#/mail">Mail</a>)가 먼저 되어 있어야 합니다.'),
      F('Add [Important] tag to alert mails', 549, '제목에 [Important] 를 붙여 메일 규칙 분류를 쉽게.', '해제', '메일함 규칙이 있으면 체크', '—'),
      F('Send ok mail after backup status goes from not ok to ok', 612, '복구되어 Ok 로 돌아오면 정상화 메일 발송.', '체크', '체크', '짧은 간격으로 반복되면 메일이 많아집니다.'),
      F('alert_nag_interval', 672, '문제가 계속될 때 알림을 다시 보내는 간격(시간 단위).', '<code>0</code> hours', '24 시간', '0 이면 반복하지 않고 최초 1회만 알립니다. 놓치기 쉬우니 반복 간격을 둡니다.')
    ])
  ]
});

/* ───────── CLIENT SETTINGS: LOCAL / INTERNET ───────── */
P('cs-net', {
  title: 'Client settings → Local / Internet', nav: 'Local · Internet', group: 'Settings', ic: 'network',
  lead: '두 탭 모두 클라이언트가 <b>어떤 경로로 서버에 붙느냐</b>에 따라 달라지는 값을 모은 곳입니다. 이 랩은 같은 망(로컬) 구성이라 두 탭을 건드리지 않아 캡처가 없습니다.',
  blocks: [
    { t: 'tbl', head: ['탭', '붙는 방식', '다루는 값(버전에 따라 구성이 다름)'], rows: [
      ['Local/passive client', '서버가 같은 망의 클라이언트를 찾아가서 연결 (UDP 탐색 + 35621/TCP)', '로컬 백업 속도 제한, 로컬에서의 파일·이미지 전송 방식'],
      ['Internet/Active client', '클라이언트가 서버의 55414(웹소켓)/55415 로 접속', '인터넷 구간 속도 제한, 인터넷 경유 백업 허용 종류, 전송 압축·암호화']
    ] },
    { t: 'note', k: 'i', x: '<b>선택 기준</b> 사무실 내부 PC → Local. 출장·재택 노트북, 다른 지사 → Internet. 한 클라이언트가 두 방식 모두 가능하며 서버가 가능한 쪽을 자동으로 고릅니다.' },
    { t: 'h2', x: '외부 PC 를 붙일 때의 체크' },
    { t: 'steps', items: [['서버 앞단에서 TLS 종단 + 외부 도메인 준비', '평문 접속을 인터넷에 직접 열지 않습니다.'], ['<a href="#/status-add">Add new client</a> 에서 Internet/active 로 등록', '서버 URL 은 외부 도메인 주소로 교체.'], ['클라이언트 설치 시 서버 주소와 인증 키 입력', '인증 키는 유출 금지.'], ['<a href="#/cs-adv">Advanced</a> 의 인터넷 전송 모드 확인', '기본: 전체 Raw, 증분 Block differences - hashed.']] }
  ]
});

/* ───────── CLIENT SETTINGS: ADVANCED ───────── */
P('cs-adv', {
  title: 'Client settings → Advanced', nav: 'Advanced', group: 'Settings', ic: 'sliders',
  lead: '전송 방식, 스냅샷, 병렬 처리 같은 세부 옵션 27개. <b>기본값이 대부분 적정</b>이며 이유 없이 바꾸지 않습니다. 모든 줄이 자물쇠(개별 고정 가능) 아이콘을 가집니다.',
  blocks: [
    { t: 'note', k: 'w', x: '<b>원칙</b> 성능·호환 문제가 확인된 항목만 한 번에 하나씩 바꾸고, 바꾼 값과 날짜를 기록합니다. 바꾼 뒤 이미지 백업을 1회 시험 실행합니다.' },
    S('10_client_09_advanced.png', 1988, 'Settings → Client settings → [Client] → Advanced (긴 화면 — 원본으로 확대하면 전체가 보입니다)', 1110, [
      F('Local/passive full file backup transfer mode', 291, '로컬 연결의 전체 파일 백업 전송 방식.', 'Hashed', '기본', 'Raw 는 해시 없이 그대로 전송(빠르지만 검증 약함). Hashed 는 변경 없는 블록을 건너뜁니다.'),
      F('Internet/active full file backup transfer mode', 340, '인터넷 연결의 전체 파일 백업 전송 방식.', 'Raw', '기본', '회선이 느리면 Hashed 가 유리할 수 있습니다.'),
      F('Local/passive incremental file backup transfer mode', 389, '로컬 증분 파일 백업 전송.', 'Hashed', '기본', '—'),
      F('Internet/active incremental file backup transfer mode', 451, '인터넷 증분 파일 전송.', 'Block differences - hashed', '기본', '큰 파일이 조금씩 바뀔 때 변경 블록만 보내 회선을 아낍니다.'),
      F('Local/passive image backup transfer mode', 513, '로컬 이미지 전송.', 'Hashed', '기본', '—'),
      F('Internet/active image backup transfer mode', 562, '인터넷 이미지 전송.', 'Raw', '기본', '—'),
      F('Local/passive incremental image style', 611, '증분 이미지가 무엇을 기준으로 변경분을 뜨는지.', 'Based on last full image backup', '기본', '“마지막 전체 기준”은 복구 체인이 짧아 안전하지만 용량이 더 늘 수 있습니다.'),
      F('Internet/active incremental image style', 660, '인터넷 구간 증분 이미지 기준.', 'Based on last image backup', '기본', '“직전 백업 기준”은 용량이 작지만 체인이 길어집니다.'),
      F('Local/passive full image style', 709, '로컬 전체 이미지 방식.', 'Full image backup #1', '기본', '—'),
      F('Internet/active full image style', 758, '인터넷 전체 이미지 방식.', 'Synthetic full image backup', '기본', '합성(synthetic)은 기존 이미지와 변경분을 합쳐 전체를 만들어 회선을 줄입니다.'),
      F('Debugging: End-to-end verification of all file backups', 807, '전체 파일 백업을 끝에서 끝까지 검증(느려짐).', '해제', '문제 추적 때만', '켜 두면 백업 시간이 크게 늘어납니다.'),
      F('Debugging: Verify file backups using client side hashes', 869, '클라이언트 해시로 파일 백업 검증.', '해제', '문제 추적 때만', '같은 이유로 평소엔 해제.'),
      F('Periodically readd file entries of internet clients to database', 931, '인터넷 클라이언트의 파일 목록을 주기적으로 DB 에 다시 넣음.', '체크', '전체 파일 백업을 안 하면 해제 가능', '전체 백업을 하지 않는 인터넷 클라이언트는 해제 안내가 있습니다.'),
      F('Run backups with background priority on the clients', 993, '클라이언트에서 백업을 낮은 우선순위로 실행.', '해제', '업무 PC 는 체크', '체크하면 사용자 체감 지연은 줄지만 백업이 오래 걸립니다.'),
      F('Create symbolically linked views for each user on the clients after file backups', 1055, '파일 백업 후 사용자별 심볼릭 링크 보기를 생성.', '해제', '필요 없으면 해제', '권한·경로에 따라 오류 로그가 늘 수 있습니다.'),
      F('Maximum number of simultaneous jobs per client', 1117, '클라이언트 한 대에서 동시에 도는 작업 수.', '<code>1</code>', '1', '2 이상이면 한 PC 의 디스크 경합이 커집니다.'),
      F('List of volumes for which change block tracking should be used (if available)', 1171, '변경 블록 추적(CBT)을 쓸 볼륨. 증분 이미지가 빨라집니다.', '<code>ALL</code>', '기본', '드라이버 설치가 필요해 환경에 따라 비활성입니다.'),
      F('List of volumes for which the change block tracking should be crash persistent', 1233, 'CBT 정보를 비정상 종료 후에도 유지할 볼륨.', '<code>-</code> (없음)', '기본', '켜면 안정성은 오르나 성능 비용이 있습니다.'),
      F('Do not fail backups in case of hash mismatches or read errors', 1295, '해시 불일치·읽기 오류가 나도 백업을 실패로 보지 않음.', '해제', '해제 유지', '켜면 손상된 이미지가 “성공”으로 기록됩니다.'),
      F('Volumes to snapshot in groups during image backups', 1357, '이미지 백업 때 같은 시점으로 묶어 스냅샷할 볼륨 목록.', '빈칸', 'DB 가 여러 볼륨에 걸치면 지정', '단일 시스템 볼륨이면 비워 둡니다.'),
      F('Volumes to snapshot in groups during file backups', 1419, '파일 백업 때 묶음 스냅샷할 볼륨.', '빈칸', '같음', '—'),
      F('Windows components backup configuration', 1473, 'Exchange·SQL 등 윈도 구성요소 백업 설정.', '<code>default=1</code>', '기본', '구성요소 전용 환경이 아니면 건드리지 않습니다.'),
      F('Require tray icon users to enter following text before being able to change settings', 1527, '트레이에서 설정을 바꾸려면 입력해야 할 문구(암호 역할).', '빈칸', '관리자만 아는 문구 설정', '평문으로 저장되는 간이 보호입니다. 보안 경계로 믿지 않습니다.'),
      F('Detect if this client has been renamed and try to not create a second client', 1589, '이름이 바뀐 PC 를 새 클라이언트로 오인하지 않도록 감지.', '체크', '체크', '복제한 VM 은 같은 PC 로 오인될 수 있으니 복제 후 식별 정보를 바꿉니다.'),
      F('Maximum number of simultaneous jobs per client group', 1651, '그룹 단위 동시 작업 수.', '<code>1000</code>', '기본', '사실상 제한 없음 값입니다.'),
      F('Beta: Number of parallel file download threads per file backup', 1713, '파일 백업 병렬 다운로드 스레드 수(베타).', '<code>1</code>', '기본', '베타 기능. 운영에서는 올리지 않습니다.'),
      F('Beta: Number of threads to use for VHDZ compression (0: auto)', 1775, '압축 VHD 압축 스레드 수. 0 은 자동.', '<code>0</code>', '기본', 'CPU 가 부족한 PC 에서 압축이 느리면 값을 낮춰 우선순위를 확보합니다.')
    ])
  ]
});

/* ───────── RESTORE ───────── */
P('restore', {
  title: 'OS 이미지 복구', nav: 'OS 이미지 복구', group: '', ic: 'disk',
  lead: 'PC 를 이미지 백업 시점으로 통째로 되돌리는 절차입니다. 복구용 ISO(또는 USB)로 부팅해 서버를 찾고, 이미지와 대상 디스크를 고른 뒤 덮어씁니다. 아래는 실제 랩에서 끝까지 수행한 화면입니다.',
  blocks: [
    { t: 'note', k: 'r', x: '<b>덮어쓰기 경고</b> Restore 는 대상 디스크의 내용을 <b>전부</b> 지우고 이미지로 덮습니다. 디스크를 잘못 고르면 되돌릴 수 없습니다. 대상 디스크 용량은 원본 이상이어야 합니다.' },
    { t: 'h2', x: '사전 준비' },
    { t: 'tbl', head: ['항목', '내용', '확인'], rows: [
      ['복구 이미지', '서버 버전과 맞는 Restore Stick(ISO/USB). 이 랩은 2.6.0 ISO 로 2.5.39 서버에 접속해 성공', '서버에 접속되는지 사전 시험 필수'],
      ['서버 접속', '복구 PC 에서 서버로 LAN 접속 가능(자동 탐색 또는 서버 주소 직접 입력)', '55415/TCP, 55414/TCP 도달'],
      ['이미지 세 볼륨', 'C: · SYSVOL · ESP 가 같은 시각으로 존재', '<a href="#/backups">Backups</a> 에서 확인'],
      ['복구 표식', '백업 이후 만든 파일을 하나 두고, 복구 후 사라졌는지로 성공 판정', '예: 바탕화면 텍스트 파일']
    ] },
    { t: 'h2', x: '단계별 화면' },
    { t: 'steps', items: [
      ['복구 ISO 로 부팅', 'PC 부팅 메뉴에서 CD/DVD(또는 USB)를 고르면 GRUB 메뉴가 뜹니다.'],
      ['복구 화면 방식 선택 — <kbd>g</kbd> Graphical 권장', '텍스트 방식(t)도 가능합니다. Return 한 번으로 진행.'],
      ['키보드 · 네트워크 · 시간대', '네트워크는 DHCP 로 자동 통과. 시간대는 기본 Server timezone.'],
      ['서버 검색 → 연결 → 로그인', '같은 망이면 서버를 자동 발견해 넘어갑니다. 못 찾으면 서버 주소를 직접 입력.'],
      ['Configure restore — 클라이언트 · 이미지 · 대상 디스크 선택', '드롭다운 세 개를 차례로 채우고 Review.'],
      ['Review → Start restore', '이미지 시각과 대상 디스크를 한 번 더 읽고 확정.'],
      ['진행 → 100% → Restart machine', '진행률·속도가 표시됩니다.'],
      ['ISO 분리 후 재부팅 → Windows 잠금 화면 확인', 'ISO 를 그대로 두면 다시 복구 환경으로 부팅합니다.']
    ] },
    { t: 'gallery', big: true, items: [
      ['s4_01_restore_grub.png', '① GRUB 부팅 메뉴'],
      ['s4_03_ui_select.png', '② 복구 화면 방식 선택 (Graphical)'],
      ['s4_04_restore_next.png', '③ 키보드 선택'],
      ['s4_05_timezone.png', '④ 시간대 (네트워크는 자동 통과)'],
      ['s4_06_configure_restore.png', '⑤ Configure restore — 드롭다운 3개'],
      ['s4_07_client_list.png', '⑥ 서버에서 찾은 클라이언트 목록'],
      ['s4_08_client_selected.png', '⑦ 클라이언트 선택됨'],
      ['s4_09_image_list.png', '⑧ 이미지 목록 (볼륨 · 시각)'],
      ['s4_10_image_selected.png', '⑨ 이미지 선택됨'],
      ['s4_11_disk_list.png', '⑩ 대상 디스크 목록'],
      ['s4_12_disk_selected.png', '⑪ 대상 디스크 선택됨'],
      ['s4_13_after_review.png', '⑫ Review — 덮어쓰기 경고 · Start restore'],
      ['s4_14_restoring.png', '⑬ 복구 시작'],
      ['s4_15_progress.png', '⑭ 진행 중 (속도 표시)'],
      ['s4_16_done.png', '⑮ 시스템 파티션 복구 중'],
      ['s4_17_finished.png', '⑯ 100% 완료 · Restart machine'],
      ['s4_18_windows_boot.png', '⑰ ISO 분리 후 Windows 부팅']
    ] },
    { t: 'h2', x: 'Review 화면 읽는 법' },
    S('s4_13_after_review.png', 800, 'Review restore — 복구 전 마지막 확인', 700, [
      F('경고 상자', 113, '“Data on the destination disk will be overwritten!” — 대상 디스크의 데이터가 전부 덮어써진다는 마지막 경고.', '항상 표시', '디스크 이름·용량을 눈으로 대조', '여기서부터는 되돌릴 수 없습니다.', 1240),
      F('Image to restore', 189, '복구할 이미지: 클라이언트 이름 · 볼륨(<code>C:</code>) · 백업 시각(이 랩: 2026-12-22 00:12).', '직전에 고른 값', '시각이 의도한 시점인지 확인', '시각이 틀리면 Back 으로 돌아가 다시 선택.', 700),
      F('Restore to disk', 255, '덮어쓸 대상 디스크(이 랩: VMware Virtual NVMe Disk 40G).', '직전에 고른 값', '모델명·용량으로 구분', '디스크가 여러 개면 용량만 보고 고르지 말고 모델명도 확인.', 800),
      F('Back · Start restore', 304, 'Back 은 이전 단계로, <b>Start restore</b>(붉은 버튼)는 즉시 복구 시작.', '—', '확신이 들 때만 Start', 'Start 이후에는 중지해도 디스크가 반쯤 덮인 상태가 됩니다.', 480)
    ], 1280),
    { t: 'h2', x: '복구 성공 판정' },
    { t: 'dl', rows: [['표식 방법', '백업 이후(예: 00:12 이후)에 만든 파일을 복구 전에 하나 만들어 둠'], ['성공 기준', '복구 후 부팅한 Windows 에서 그 파일이 <b>없어짐</b> → 백업 시점으로 롤백된 것'], ['이 랩 결과', '표식 파일 소멸 + Windows 정상 부팅 → <span class="badge g">PASS</span>'], ['부팅 순서', '복구 후엔 하드디스크 우선으로 바꾸고 ISO 를 분리해야 다시 복구 화면으로 들어가지 않음']] },
    { t: 'note', k: 'g', x: '<b>분기별 리허설</b> 복구는 “해 본 적이 있는가”가 전부입니다. 분기마다 시험 PC 로 위 절차를 처음부터 끝까지 돌리고 소요 시간을 기록합니다.' }
  ].filter(Boolean)
});

/* ───────── TROUBLESHOOT ───────── */
P('trouble', {
  title: '트러블슈팅 · 점검표', nav: '트러블슈팅', group: '', ic: 'wrench',
  lead: '증상 → 확인할 곳 → 조치 순서로 정리했습니다. 위쪽 체크리스트는 클릭하면 완료 표시가 되어 일일 점검에 그대로 씁니다.',
  blocks: [
    { t: 'h2', x: '일일 점검표 (클릭하여 체크)' },
    { t: 'check', items: ['Status — 모든 클라이언트 Online, 이미지 상태 Ok', 'Activities — 멈춘 작업 없음, 지난밤 Full/Incremental 기록 확인', 'Logs — Errors 필터에서 최근 24시간 항목 0건', 'Statistics — 월 1회 증가량 기록, 쿼터 여유 확인', 'Users — 퇴사자 계정 정리, 비밀번호 별도 보관 확인', 'Mail — 월 1회 테스트 메일 수신 확인'] },
    { t: 'h2', x: '증상별 표' },
    { t: 'tbl', head: ['증상', '확인', '조치'], rows: [
      ['클라이언트 Offline', 'PC 전원, 클라이언트 서비스(<code>UrBackupClientBackend</code>), 방화벽 35621/TCP · 35622/UDP', '서비스 재시작 → 방화벽 허용 → Status 새로고침'],
      ['목록에 클라이언트가 안 보임', 'UDP 브로드캐스트가 다른 대역에서 차단', '<a href="#/status-add">Add new client</a> 로 수동 등록(로컬 탐색 또는 Internet/active)'],
      ['이미지 백업 실패', 'VSS 서비스 중지, 서버 여유 공간, 백신 실시간 검사', 'VSS 시작 · 저장소 확보 · 임시 폴더 백신 예외 후 재실행, <a href="#/logs">Logs</a> Error 확인'],
      ['백업이 계속 “오래됨”', '<a href="#/cs-client">Backup window</a> 불일치, <a href="#/cs-alerts">Alerts</a> 배수, 주기 설정', '창 안에 시작 가능한지, 주기×배수가 현실적인지 점검'],
      ['저장소 용량 부족', '<a href="#/statistics">Statistics</a> 증가 추세, Archive 규칙', '보관 개수 축소, 불필요 보관본 정리, 디스크 증설'],
      ['웹 접속 불가', '서버 서비스 상태, 55414 차단', '서비스 시작, 방화벽 허용, 서버에서 <code>http://localhost:55414</code> 확인'],
      ['관리자 비밀번호 분실', '—', '서버에서 <code>urbackupsrv reset-admin</code>'],
      ['복구 PC 가 서버를 못 찾음', '복구 환경 네트워크, 서버 주소, 버전 불일치', '서버 IP 직접 입력, 55415/TCP 확인, 복구 ISO 와 서버 버전 계열 맞추기'],
      ['복구 후 다시 복구 화면이 뜸', 'ISO 연결, 부팅 순서', 'ISO 분리, 부팅 순서 하드디스크 우선으로 변경']
    ] },
    { t: 'h2', x: 'FAQ' },
    { t: 'faq', items: [
      ['파일 백업과 이미지 백업 중 무엇을 켜야 하나요?', 'OS 통째 복구가 목적이면 이미지, 문서 보호가 목적이면 파일 백업입니다. 둘 다 켜면 용량이 두 배 이상 듭니다.'],
      ['백업 중 PC 를 꺼도 되나요?', '해당 백업은 불완전 종료되고 다음 주기에 다시 실행됩니다. 데이터가 깨지지는 않지만 상태가 “오래됨”으로 갈 수 있습니다.'],
      ['보관 개수만 줄이면 용량이 바로 줄어드나요?', '아니요. 다음 정리(Cleanup) 시간 창에서 삭제됩니다. 급하면 Backups 에서 Delete now.'],
      ['다른 PC 의 백업을 볼 수 있나요?', 'Users 권한에서 클라이언트별 범위를 받은 계정만 볼 수 있습니다.'],
      ['서버를 업그레이드해도 되나요?', '서버 → 시험 클라이언트 → 복구 ISO 접속 시험 순서로 확인한 뒤 전체 적용합니다. Autoupdate clients 가 켜져 있으면 서버 업그레이드 순간 전체가 갱신됩니다.']
    ] },
    { t: 'h2', x: '버전 확인 (About)' },
    S('12_about.png', 1359, 'About — 버전 · 라이선스 정보', 1100, [
      F('About 화면', 120, '웹 하단 <b>About</b> 링크의 화면. 서버 버전(2.5.39)과 라이선스 문구 확인.', '—', '장애 문의 때 버전 기재', '버전은 복구 ISO 와의 호환 판단 기준입니다.', 1100)
    ]),
    { t: 'h2', x: '서버 · 클라이언트 포트 요약' },
    { t: 'tbl', head: ['포트', '프로토콜', '방향', '용도'], rows: [
      ['55414', 'TCP', '관리 PC → 서버', '웹 UI'],
      ['55413', 'TCP', '웹 서버 → 서버(내부)', 'FastCGI, 외부 개방 불필요'],
      ['55415', 'TCP', '클라이언트·복구 환경 → 서버', '인터넷 클라이언트·복구 접속'],
      ['35623', 'UDP', '서버 → 클라이언트', 'LAN 자동 탐색(브로드캐스트)'],
      ['35622', 'UDP', '클라이언트 ↔ 서버', '탐색 응답'],
      ['35621', 'TCP', '서버 → 클라이언트', '파일·이미지 전송'],
      ['25 / 465 / 587', 'TCP', '서버 → 메일 서버', '알림 메일']
    ] }
  ]
});

/* ───────── Overview map data ───────── */
const ARCH = {
  admin: { t: '관리자 PC 브라우저', d: '웹 UI 에 접속하는 PC. 상단 메뉴 6개(Status · Activities · Backups · Logs · Statistics · Settings)를 씁니다.', go: 'status', port: '55414/TCP' },
  server: { t: 'UrBackup Server 2.5.39', d: '백업 수집·정책·웹 UI 를 담당하는 서버(192.168.96.129). 웹은 55414, 내부 FastCGI 는 55413 을 씁니다.', go: 'general-server', port: '55414 · 55413' },
  client: { t: '클라이언트 PC', d: '백업 대상 Windows. 클라이언트 서비스가 35621/TCP 로 서버의 요청을 받고, 탐색은 UDP 35622/35623 을 씁니다.', go: 'cs-client', port: '35621/TCP · 35622-3/UDP' },
  store: { t: '백업 저장소', d: '서버의 백업 보관 폴더(이 랩 <code>C:\\urbackup_store</code>). 쿼터·정리 시간이 여기에 적용됩니다.', go: 'general-server', port: '디스크' },
  restore: { t: '복구 ISO / USB', d: '빈 디스크 PC 를 부팅해 서버에서 이미지를 받아 덮어씁니다. 서버에 55415/TCP 로 접속합니다.', go: 'restore', port: '55415/TCP' },
  mail: { t: '메일 서버', d: '실패·경고 알림을 받는 SMTP. 서버가 25 · 465 · 587 로 나갑니다.', go: 'mail', port: '25 · 465 · 587' }
};
const PORTS = [
  ['55414', 'TCP', '웹 UI. 관리자 PC → 서버.', 'admin'], ['55413', 'TCP', 'FastCGI 내부 통신. 외부 개방 불필요.', 'server'], ['55415', 'TCP', '인터넷 클라이언트·복구 환경 접속.', 'restore'],
  ['35621', 'TCP', '서버 → 클라이언트 전송.', 'client'], ['35622', 'UDP', '탐색 응답.', 'client'], ['35623', 'UDP', 'LAN 자동 탐색 브로드캐스트.', 'client'], ['25/465/587', 'TCP', '알림 메일 SMTP.', 'mail']
];
const MENU_CARDS = [
  ['status', 'pulse', 'Status', '클라이언트 상태와 서버 경고. 하루의 시작점', ['경고 3종', '상태 판정', 'Add client']],
  ['activities', 'list', 'Activities', '진행 중 작업과 최근 이력', ['수동 백업', '삭제 기록']],
  ['backups', 'box', 'Backups', '파일·이미지 이력, 파일 복구', ['Archived', 'Delete']],
  ['statistics', 'chart', 'Statistics', '저장소 증가 추세와 증설 판단', ['day/month/year']],
  ['logs', 'doc', 'Logs', '실패 원인과 Live Log', ['Errors 필터', 'Reports']],
  ['settings', 'gear', 'Settings', '전 탭 13개 · 항목 약 120개를 드릴다운', ['General', 'Mail', 'LDAP', 'Users', 'Client ×9']],
  ['restore', 'disk', 'OS 이미지 복구', '복구 ISO 로 PC 통째 되돌리기 실측 17장', ['Review', '성공 판정']],
  ['trouble', 'wrench', '트러블슈팅', '증상별 표 · 일일 점검표 · FAQ', ['체크리스트', 'FAQ']]
];
