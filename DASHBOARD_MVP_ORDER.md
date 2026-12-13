# 시스템 대시보드 MVP 지시서 (Gemini 로컬 도구용)

작성: 2026-12-13 / 설계: Claude / 구현: Gemini 로컬 도구 / 승인·판단: 열스
참고 설계서: `D:\shorts-maker\DASHBOARD_SPEC.md`, `D:\shorts-maker\SYSTEM_INVENTORY.md` (읽기만, 수정 금지)

---

## ★ 이번 작업의 범위: 1단계 "생존 신호등" 까지만 (2026-12-14 열스 결정)
- **만든다:** 워커가 살아 있나, 큐가 막혔나, 작업이 멈췄나, dead_letter가 있나, 수집기 자신이 살아 있나.
  규칙은 **R-01, R-01b, R-02, R-03, R-04, R-05, R-06, R-11** 만. 읽을 원본은 **4-1 ~ 4-8** 만.
- **만들지 않는다 (2단계 이후로 보류):** 블로그 슬롯 감시(4-9, R-07~R-10, 화면의 블로그 표, 합격 기준 A-08·A-09),
  Uptime Kuma, 수익/퍼널 대시보드, 자산 인벤토리 화면. 블로그 파일은 **열지도 않는다.**
- 아래 본문에 4-9, R-07~R-10, A-08, A-09가 남아 있는 것은 2단계 때 쓸 참고용이다. 이번 작업에서는 무시한다.
- 1단계 합격 = **A-01 ~ A-07, A-10 ~ A-13** 이 모두 통과.

---

## 0. 한 줄 목적
"지금 시스템이 정상인가, 돌아야 할 게 안 돌았나"를 **화면 하나**로 보여 주는 최소 버전을 만든다.
이 MVP가 합격하면 본 설계(자산, 수익, 퍼널 화면)로 확장하고, 불합격이면 어디서 막혔는지만 보고한다.

## 1. 절대 금지 (하나라도 어기면 작업 실패)
1. `D:\shorts-maker\control_tower_mvp\` **폴더 밖의 파일은 만들거나 고치거나 지우지 않는다.**
   (단, 이 폴더 안에서 `.gitignore`를 새로 만드는 것은 허용. 저장소 루트 `.gitignore`는 수정 금지.)
2. 기존 가상환경(`studio\.venv`, `tts_venv`, `.venv-align`, `.venv-cohere`, ComfyUI 등)에 **아무것도 설치하지 않는다.**
   설치는 `control_tower_mvp\.venv` 안에서만 한다.
3. 읽을 원본 파일은 **읽기 전용으로만** 연다. 쓰기, 이동, 이름 변경, 삭제 금지. SQLite 원본이 있으면 `mode=ro`.
4. 프로세스를 죽이거나 재시작하지 않는다. 예약 작업(Task Scheduler)을 만들거나 바꾸지 않는다.
5. 워커 큐 폴더(`G:\내 드라이브\shorts-queue`)에는 **파일을 만들지 않는다.** 목록 조회만 한다.
6. `chrome_youtube_profile` 폴더와 `.env`, `*keys*`, 토큰/비밀번호가 들어 있을 수 있는 파일은 **열지 않는다.**
   화면과 로그에도 그런 값을 출력하지 않는다.
7. git 커밋/푸시/브랜치 변경을 하지 않는다. (워커가 작업 전에 자동 스냅샷 커밋을 하므로, DB 같은 산출물이 올라가지 않게 4번 항목의 `.gitignore`를 반드시 만든다.)
8. 방화벽 규칙을 만들지 않는다. 서버는 `127.0.0.1`에만 바인딩한다. (폰 접속은 MVP 범위 밖)
9. 막히면 추측해서 우회하지 말고 **멈추고 REPORT.md에 기록**한다. (12번 참고)

## 2. 환경 사실 (점검 결과, 2026-12-13)
- Windows, Python 3.14.3 (`py -3`), Node 24는 이 작업과 무관.
- Streamlit은 1.52 이상부터 Python 3.14를 지원한다. **venv에서 `pip install streamlit pandas psutil`** 후 버전을 REPORT에 적는다.
  설치가 실패하면 3.14 호환 문제일 수 있으니 오류 전문을 기록하고 멈춘다. (다른 Python을 깔지 않는다.)
- 포트 8501은 비어 있다. 8100(웹 스튜디오)은 현재 꺼져 있는 것이 **정상**이다. 8100을 오류로 판정하지 않는다.
- PC는 7일째 연속 가동 중이다. RAM 여유는 약 6GB로 적으니 무거운 라이브러리는 쓰지 않는다.
- 모든 시각은 **한국 로컬 시각(KST)** 이다. 파일 안의 시각 문자열은 그대로 KST로 해석하고, 파일 mtime은 Windows 로컬 시간대로 변환한다.
- 한글 로그는 UTF-8이다. 일부 줄이 잘려 깨질 수 있으니 `errors="replace"`로 읽는다.

## 3. 만들 것 (폴더 구조)
```
D:\shorts-maker\control_tower_mvp\
  README.md              실행 방법 (짧게)
  REPORT.md              완료 보고 (12번 양식)
  requirements.txt       streamlit, pandas, psutil (버전 고정)
  config.json            경로와 임계값 (아래 5번 표)
  .gitignore             data/ logs/ .venv/ __pycache__/
  collector.py           원본 읽기 -> SQLite 저장 (한 번 실행 또는 --loop N초)
  app.py                 Streamlit 화면 1개 (127.0.0.1:8501)
  db.py                  SQLite 연결과 테이블 생성 (WAL)
  sources\               원본별 파서 (heartbeat.py, worker_log.py, queue_state.py,
                         dead_letter.py, watchdog_log.py, drive_root.py)
  tests\                 단위 테스트와 fixtures\ (가짜 입력 파일)
    verify_readonly.py   폴더 밖 파일 변경 없음을 확인하는 스크립트
  data\system.db         (자동 생성, git 제외)
  run_collector.bat      venv의 python으로 collector.py --once
  run_app.bat            venv의 streamlit으로 app.py (127.0.0.1:8501)
```
`.bat` 파일은 창이 뜨는 일반 실행용이다. 예약 등록은 MVP 합격 후 열스가 결정한다.

## 4. 읽을 원본과 정확한 형식 (모두 읽기 전용)
경로의 루트: `D:\shorts-maker` (R), 큐 폴더: `G:\내 드라이브\shorts-queue` (Q). 경로는 `config.json`에서 읽는다.

### 4-1. 워커 하트비트 `R\output\worker\heartbeat.json`
```
{"schema":"queue_heartbeat_v1","worker_id":"joo:24704:2026-12-13T22:49:34","pid":24704,
 "started_at":"2026-12-13 22:49:34","last_beat":"2026-12-13 23:49:49",
 "last_success":"2026-12-13 23:45:50","current":null,
 "queue":{"pending":0,"processing":0},"consecutive_failures":0}
```
쓰는 필드: `last_beat`, `last_success`, `current`, `queue.pending`, `queue.processing`, `consecutive_failures`, `started_at`.
`schema`가 `queue_heartbeat_v1`이 아니면 형식 불일치로 기록하고 이 소스는 건너뛴다.

### 4-2. 진행 상태 `R\output\worker\progress.json`
`{"task":"...","percent":100,"stage":"완료 (68초)","status":"done","started_at":"...","updated_at":"..."}`
`status`가 `done`이면 유휴, 그 외(예: running)면 실행 중으로 본다.

### 4-3. 워커 로그 `R\output\worker\worker.log` (증분 읽기)
알려진 줄 형식:
- `[2026-12-13 23:44:39] === 클로드 task 시작: <이름> ===`
- `[2026-12-13 23:45:47] === 클로드 task 완료: <이름> (68s) -> done\<파일>_result.log ===`
- `[2026-12-13 23:44:28] [queue] 드라이브에서 가져옴: <파일>`
- `[2026-12-13 22:49:34] 워커 시작. 큐: ...`  (워커 재시작 표시)
**실패 줄의 정확한 문구는 아직 모른다.** 이름에 "실패", "failed", "Traceback", "오류"가 들어간 줄은 `status=failed_candidate`로 저장하고,
화면에는 줄 원문을 그대로 보여 준다. 문구를 추측해서 분류하지 않는다. 발견한 실제 실패 문구는 REPORT에 적는다.
읽은 위치(offset)는 `ingest_state`에 저장하고, 파일이 줄어들면(로테이션) 처음부터 다시 읽는다.

### 4-4. 큐 상태 `R\queue\state.json`
`schema=queue_state_v1`, `items`(dict, 각 항목에 `name`, `kind`, `state`, `attempts` 등), `counters{consecutive_failures,last_success_at}`, `archive`(목록).
`items[*].state` 값별 개수를 센다. 처음 보는 state 값은 그대로 보여 준다. (값 목록을 추측하지 않는다.)

### 4-5. dead_letter `R\queue\dead_letter\`
`*.json`과 `*.json.error.json` 쌍. 현재 **6개 파일(원본 3건 + 오류 3건)**.
건수는 `*.error.json`이 아닌 `*.json` 기준으로 센다. 파일 이름, mtime, `.error.json`의 첫 200자(비밀값 없을 때만)를 표시한다.
**처음 본 시점에 "확인 필요"로 등록**하고, 사용자가 화면에서 "확인함"을 누르면 닫는다. 이미 있던 3건을 "신규"로 취급하지 않는다.

### 4-6. 알림 이력 `R\output\worker\alerts.jsonl`
한 줄이 JSON: `{"at":"2026-12-12 14:45:39","kind":"dead_letter","text":"...","cause":"..."}` (cause는 없을 수 있음).
최근 20건을 화면에 표시한다. `kind` 종류(dead_letter, queue_stall 등)를 그대로 쓴다.

### 4-7. 워치독 로그 `R\output\worker\watchdog.log`
줄 형식: `[2026-12-13 23:49:01] ok: 정상` 또는 `[...] stall: 대기 작업이 안 집혀 갑니다: <파일>(<N>분), ... — ...`
(10분 간격. 줄 끝이 깨져 있을 수 있음.) 마지막 줄의 종류와 최근 24시간의 stall 줄 수를 쓴다.

### 4-8. 큐 폴더 루트 대기 후보 `Q\claude_task_*.txt` (목록 조회만)
**주의(실제로 있는 문제):** 이미 실행이 끝난 작업의 복사본이 루트에 남아 있다.
예) `claude_task_258_gif_blink_musetalk.txt`, `claude_task_299_extract_sub_sunCx-MmhNk.txt`는 `Q\done\`에 `20261213-091517_claude_task_258_gif_blink_musetalk.txt`
처럼 **앞에 `YYYYMMDD-HHMMSS_`가 붙은 이름**으로 이미 있다. 워치독은 이것을 "대기 작업 정체"로 오판하고 있다.
판정 규칙: 루트 파일 `X`는 `Q\done\*_X`, `Q\processing\X`, `Q\failed\*_X` 중 하나라도 있으면 **"처리됨(루트 잔여 복사본)"**, 어디에도 없을 때만 **"진짜 대기"** 로 센다.

### 4-9. 블로그 자동 발행 — **2단계 보류. 이번 작업에서는 읽지 않는다.**
- 스케줄: `R\blog_auto\config\blog_auto_schedule.json`
  `enabled`, `kill_switch`, `slots{<슬롯명>:{at:"10:30", window_min:10, active_from:"2026-12-14T10:30", ...}}`
  현재 슬롯: `naver_1030`, `naver_1500`, `naver_1930`, `blogger_0800`, `magazine_sat` 등 (실제 키를 읽어서 쓴다).
  `magazine_sat`처럼 요일 제한이 있으면 설정 키에서 읽고, 키가 없으면 "요일 규칙 불명"으로 표시한다.
- 실행 로그: `R\output\blog_auto\logs\YYYYMMDD_HHMM_<슬롯>.log`
  첫 줄 `HH:MM:SS 시작 slot=<슬롯> day=<YYYY-MM-DD> mode=<dry|live> rules_hash=...`
  끝 줄 `HH:MM:SS 끝 state=<failed|...> code=<코드> <초>s report=<경로>`
  실제 예: `끝 state=failed code=llm_unavailable 2.0s` (오늘 dry-run 결과)
- 리포트: `R\rendered\blog_auto\YYYYMMDD_<슬롯>_report.json` (존재 여부와 mtime만 사용. 내용은 열지 않아도 된다.)
- 알림 기록: `R\blog_auto\state\alert_sent.json` (`"2026-12-13:blogger_needs_setup":"2026-12-13 14:39"` 형태)
- 실패 스크린샷: `R\output\blog_auto\blogger_fail.png` (mtime만 본다. 이미지를 열지 않는다.)
- `R\blog_auto\state\`에는 `ledger.jsonl`, `status.json`이 **없다.** 있다고 가정하지 않는다.

## 5. 신호등 규칙 (임계값은 config.json, 값은 초기 제안)
색: 초록 / 노랑 / 빨강 / 회색(해당 없음). 화면 맨 위 배너는 **가장 나쁜 색**을 따른다.
**1단계 범위: R-01, R-01b, R-02, R-03, R-04, R-05, R-06, R-11 만 구현한다. R-07~R-10(블로그)은 2단계로 보류하며 이번에는 만들지도, 화면에 표시하지도 않는다.**

| ID | 대상 | 조건 | 색 |
|---|---|---|---|
| R-01 | 워커 하트비트 | `last_beat`가 300초 이상 오래됨 | 빨강 |
| R-01b | 워커 하트비트 | 120초 이상 오래됨 | 노랑 |
| R-02 | 연속 실패 | `consecutive_failures` 3 이상 / 2 | 빨강 / 노랑 |
| R-03 | 실행 중 작업 | `progress.status`가 running이고 `updated_at`이 20분 이상 갱신 없음 | 노랑 ("멈춤 의심") |
| R-04 | 진짜 대기 | 4-8 규칙의 진짜 대기 파일이 30분 이상 | 빨강 |
| R-05 | dead_letter | "확인 필요" 상태 건수가 1 이상 | 노랑 (신규 발생 시 빨강) |
| R-06 | 워치독 로그 | 마지막 줄이 stall이고 R-04가 해당 없음 | 노랑 ("워치독 오탐 가능" 문구 표시) |
| R-07 | 블로그 슬롯 누락 | 슬롯이 `active_from` 이후이고, 오늘 `at + window_min`이 지났는데 `시작 slot=<슬롯> day=<오늘>` 로그가 없음 | 빨강 |
| R-08 | 블로그 실행 실패 | 오늘 실행의 `state`가 failed (코드 그대로 표시) | mode=live면 빨강, mode=dry면 노랑 |
| R-09 | 블로거 실패 스크린샷 | `blogger_fail.png` mtime이 마지막 성공 실행보다 최근 | 빨강 (성공 기록이 없으면 mtime만 표시하고 노랑) |
| R-10 | 킬스위치 | `kill_switch=true` 또는 `enabled=false` | 노랑 ("자동 발행 꺼짐") |
| R-11 | 수집기 자신 | 마지막 수집이 15분 이상 전 | 빨강 (화면 상단에 "수집이 멈췄습니다") |

`active_from`이 미래인 슬롯은 **회색 "대기(시작 전)"** 이며 누락으로 세지 않는다.
(블로그 라이브 시작: 2026-12-14 10:30. 그 전에 나온 로그는 모두 dry-run이다.)

## 6. DB (SQLite, WAL, `data\system.db`)
최소 테이블만 만든다.
- `snapshots(ts TEXT, key TEXT, color TEXT, value TEXT, detail TEXT)` : 규칙 판정 결과 이력 (key=R-xx 또는 소스명)
- `events(id INTEGER PRIMARY KEY, ts TEXT, source TEXT, name TEXT, status TEXT, detail TEXT, UNIQUE(source, ts, name, status))` : 작업 시작/완료/실패 이벤트(중복 삽입 방지)
- `alerts(key TEXT PRIMARY KEY, first_seen TEXT, last_seen TEXT, level TEXT, text TEXT, acked_at TEXT)` : 확인함 처리 가능한 알림
- `ingest_state(source TEXT PRIMARY KEY, offset INTEGER, mtime REAL, size INTEGER)`
쓰기는 collector와 화면의 "확인함" 버튼만 한다. 원본 파일에는 절대 쓰지 않는다.

## 7. 화면 (app.py, 한 페이지)
1. **상단 배너**: 전체 색 + 한 줄 요약 (예: "🟡 주의 2건 / 🔴 0건"), "마지막 수집: HH:MM:SS".
2. **카드 4개**: 워커(마지막 신호 몇 초 전, 현재 작업) / 큐(진짜 대기, 처리 중) / 오늘 작업(완료 n, 실패 후보 n) / dead_letter(확인 필요 n).
3. (2단계 보류) 블로그 슬롯 표는 이번에 만들지 않는다.
4. **규칙 판정 표**: R-xx / 설명 / 색 / 상세. 빨강·노랑이 위로.
5. **최근 알림 20건** (`alerts.jsonl`)과 **최근 worker.log 20줄**.
6. dead_letter 항목마다 **"확인함" 버튼** (DB에만 기록).
30초마다 자동 갱신(`st.fragment(run_every=30)` 등 설치된 버전에서 되는 방법). 기본 서버 옵션: `--server.address 127.0.0.1 --server.port 8501 --server.headless true`.
이모지 대신 색 이름 글자도 같이 표기한다(색 구분이 어려운 환경 대비).

## 8. 실행 방식
- `python collector.py --once` : 1회 수집 후 종료. 목표 10초 이내, 종료 코드 0.
- `python collector.py --loop 300` : 300초마다 반복(예약 등록 전 수동 시험용).
- 수집기는 각 소스를 `try/except`로 감싸서 **한 소스가 실패해도 나머지를 계속** 수집하고, 실패한 소스는 해당 규칙을 회색 + "수집 실패: <사유 한 줄>"로 표시한다.

## 9. 합격 기준 (모두 실제로 실행해서 결과를 REPORT에 붙인다)
| ID | 확인 내용 | 합격 |
|---|---|---|
| A-01 | `run_collector.bat` 실행 | 10초 이내, 종료 코드 0, `data\system.db` 생성 |
| A-02 | `run_app.bat` 실행 후 `http://127.0.0.1:8501` | 오류 없이 표시, 예외 화면 없음 |
| A-03 | fixtures: 하트비트 `last_beat`를 10분 전으로 만든 가짜 파일 | R-01 빨강 (단위 테스트로 증명) |
| A-04 | fixtures: `consecutive_failures=3` | R-02 빨강 |
| A-05 | 실제 현재 상태 | dead_letter가 **3건**(`*.json` 기준)으로 "확인 필요" 표시, "신규" 아님 |
| A-06 | 실제 현재 상태 | 루트의 `claude_task_258_...`, `claude_task_299_...`가 "처리됨(루트 잔여 복사본)"으로 분류되고 R-04가 빨강이 아님 |
| A-07 | 실제 현재 상태 | 워치독 마지막 줄이 stall이어도 R-06은 노랑이고 "오탐 가능" 문구가 보임 |
| A-08 | **(2단계 보류, 이번 범위 아님)** 실제 현재 상태(12-13 기준) | 블로그 슬롯이 전부 "대기(시작 전)" 또는 dry-run으로 표시. `naver_1030`은 "오늘 2회 실행: 15:02 성공(dry_run) → 15:13 실패(`llm_unavailable`)"로 **둘 다** 보임 |
| A-09 | **(2단계 보류, 이번 범위 아님)** fixtures: `active_from`이 과거이고 오늘 시간이 지났는데 로그가 없는 슬롯 | R-07 빨강 |
| A-10 | `tests\verify_readonly.py` | 실행 전후 `control_tower_mvp` 밖의 `git status --porcelain` 출력이 동일 |
| A-11 | 수집기와 앱의 메모리 | collector 최대 150MB 이하, app 유휴 300MB 이하 (psutil로 측정, 숫자를 적는다. 초과해도 숨기지 말고 보고) |
| A-12 | 로그/화면/DB에서 `token`, `key`, `password`, `secret` 문자열 검색 | 값(실제 비밀)이 한 건도 없음 |
| A-13 | 파서가 모르는 형식을 만났을 때 | 예외로 죽지 않고 해당 소스만 회색 + 사유 표시 |

**1단계 합격 판정 대상은 A-01~A-07, A-10~A-13 이다.** **하나라도 실패하면 "불합격"으로 보고한다.** 통과한 척하거나 기준을 낮추지 않는다.

## 10. 알려진 현재 상태 (1단계에서는 워커·큐 항목만 해당. 블로그 항목은 2단계 참고용)
- 오늘(12-13) 블로그 실행은 모두 **dry-run**이다. 같은 날 `naver_1030`은 15:02에 성공(`dry_run`, 48.7초)했고,
  15:13 재실행이 2초 만에 `state=failed code=llm_unavailable`로 끝났다. 리포트 파일은 날짜+슬롯 이름 하나라서 **나중 실행이 앞의 성공을 덮어쓴다.**
  (스케줄 설정의 `review_model`이 빈 값이어도 로컬 검수는 자동으로 `qwen3:14b`로 대체되어 동작한다. 이것은 원인이 아니다.)
  실패 원인 문구는 리포트의 `error` 필드가 비어 있어 알 수 없다. 이것은 MVP가 고치는 대상이 아니라 **보여 줄 대상**이다.
  리포트가 덮어써지므로, 수집기는 슬롯별로 **그날의 모든 실행 로그(`YYYYMMDD_HHMM_<슬롯>.log`)** 를 보고 "최초 시작 / 마지막 결과 / 실행 횟수"를 함께 보여 준다.
- 블로거: 오늘 `blogger_needs_setup` 알림이 14:39에 발송됐고 `blogger_fail.png`가 있다.
- `blog_auto\state\inventory.json`의 `themes`가 전부 빈 목록이다. (후보 재고 없음. 표시만 한다: "재고 0")
- 워커는 12-13 22:49에 재시작했다(`워커 시작` 줄). 재시작 횟수를 오늘 기준으로 표시한다.

## 11. 하지 않는 것 (MVP 범위 밖)
**블로그 슬롯 감시(4-9, R-07~R-10, A-08, A-09: 2단계), Uptime Kuma(보류), 수익 대시보드(보류),** 수익/퍼널 화면, 자산 인벤토리 화면, 전략 백로그, 외부 API(YouTube, 쿠팡, 애드센스), 텔레그램 알림, 예약 등록, 폰 접속,
기존 스크립트에 `STARTED` 기록 추가, Uptime Kuma 연동. (합격 후 단계에서 다룬다)

## 12. 완료 보고 (`control_tower_mvp\REPORT.md`)
1. 만든 파일 목록과 실행 방법 3줄
2. 설치된 패키지와 버전(`pip freeze` 중 streamlit/pandas/psutil)
3. 합격 기준 A-01 ~ A-13 표: 통과/실패, **실제 실행 출력 일부**(명령어와 결과 요약)
4. 형식이 달랐던 원본과 "알 수 없어서 건너뛴 것" 목록 (추측으로 채우지 않았다는 확인 포함)
5. 발견한 실제 실패 로그 문구(4-3)와 처음 본 `queue/state.json`의 `items[*].state` 값 목록
6. 수집기 1회 실행 시간과 메모리 수치
7. 막힌 지점이 있으면 오류 전문과 그 시점에 한 일
못 한 항목은 "못 함"이라고 쓴다. 보고서에 없는 합격은 인정하지 않는다.
