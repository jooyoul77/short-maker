# 로컬 관제탑 설계서 (DASHBOARD_SPEC.md)

- 작성일: 2026-12-13 · 상태: **설계 전용(코드 없음)** · 기반 문서: `SYSTEM_INVENTORY.md`
- 스택: Python 3 + Streamlit + SQLite (`control_tower.db`), 로컬 실행(127.0.0.1)만 허용
- 원칙: ① 기존 파이프라인 수정 최소(읽기 위주) ② 값은 "측정된 것"과 "추정/미확인"을 분리해 저장 ③ 비밀키 값은 DB·화면·로그에 남기지 않음(키 이름만) ④ 수집 실패가 화면에서 **회색(데이터 없음)** 으로 보이게 하고, 정상(초록)과 섞지 않음

---

## 0. 범위와 채널 정의

| channel_id | 이름 | 플랫폼 | 제작 진입점 | 발행 진입점 |
|---|---|---|---|---|
| `econ_long` | 숫자로 읽는 세상 · 롱폼(16:9) | YouTube | `stats_longform/*`, `studio/direct_run.py` | `youtube_uploader.py` |
| `econ_short` | 숫자로 읽는 세상 · 이슈쇼츠(9:16) | YouTube | `stats_longform/shorts_issue_json.py` | `youtube_uploader.py` |
| `living_short` | 리빙픽 제품 쇼츠 | YouTube + 네이버 클립 + 리틀리 링크 | `studio/pipeline/focus_short.py` | `youtube_uploader.py`, `studio/uploaders/naver_clip_uploader.py`, `scripts/littly_sync.py` |
| `lofi` | Cozy Block Lofi | YouTube | `cozy_lofi/*` | `cozy_lofi/auto_upload.py` |
| `naver_blog` | 네이버 블로그 | 네이버 | `blog_auto/run.py` | `naver_blog_poster.py` |
| `naver_clip` | 네이버 클립/쇼핑 커넥트 | 네이버 | (living_short 파생) | `naver_clip_uploader` |
| `google_blog` | 구글 블로거(글로벌 경제·시장) | Blogger | `blog_auto/run.py` | `blog_auto/publish_blogger.py` |
| `adsense` | 구글 애드센스(수익 전용 계정) | AdSense | - | - |
| `ops` | 운영(워커·큐·레이더·포인트봇) | 로컬 | `studio/worker.py` 등 | - |

> 유튜브 채널 ID는 설정 파일(`control_tower/config.toml`)에 채널별로 적는다. 현재 브라우저 자동화가 사용하는 채널 선택은 `youtube_uploader.py`의 `CHANNELS` 값을 따른다(수집기는 이 값을 **읽기만** 한다).

---

## 1. 디렉터리·실행 구조

```
D:\shorts-maker\control_tower\
  config.toml            # 경로, 임계값, 채널 맵, 스케줄 기대표 (비밀 값 없음)
  control_tower.db       # SQLite (WAL)
  collector.py           # 수집기 (스케줄러가 5분마다 1회 실행, 종료형)
  events\events.jsonl    # 이벤트 규약 파일 (§2-2, 각 프로세스가 한 줄씩 추가)
  imports\               # 수동 CSV 투입 폴더 (§5-3)
  app.py                 # Streamlit 진입점
  pages\                 # 4단 화면 (§4)
  secrets\               # OAuth 토큰(.gitignore, 화면에 값 노출 금지)
```
- 수집기와 화면은 분리: 수집기는 DB에 쓰고, 화면은 읽기 전용 연결로 DB를 연다(WAL, `PRAGMA query_only`).
- 작업 스케줄러 항목 `ct-collector`(5분 주기, 숨김) 1개만 신규 등록. 기존 항목은 변경하지 않는다.
- 화면 실행: `streamlit run control_tower/app.py --server.address 127.0.0.1`.

---

## 2. SQLite 스키마 (`control_tower.db`)

시간은 모두 **KST ISO 문자열(`YYYY-MM-DD HH:MM:SS`)**, 불리언은 0/1, 가변 상세는 `*_json`(TEXT).

### 2-1. 기준 테이블

```sql
CREATE TABLE channels (
  channel_id   TEXT PRIMARY KEY,      -- econ_long, econ_short, living_short, lofi, naver_blog, naver_clip, google_blog, adsense, ops
  name         TEXT NOT NULL,
  platform     TEXT NOT NULL,         -- youtube | naver | blogger | adsense | local
  platform_ref TEXT,                  -- YouTube channel ID / 블로그 URL 등 (비밀 아님)
  active       INTEGER DEFAULT 1,
  note         TEXT
);

CREATE TABLE schedule_expectations (        -- "있어야 할 실행"의 기준표 (누락 감지용)
  exp_id        TEXT PRIMARY KEY,           -- 예: blog.naver_1030, point.live_1105, radar.daily
  channel_id    TEXT NOT NULL REFERENCES channels(channel_id),
  process       TEXT NOT NULL,              -- blog_auto | point_bot | radar | youtube_upload | worker ...
  slot          TEXT,                       -- naver_1030 / morning / live ...
  cron_like     TEXT NOT NULL,              -- 'daily 10:30' | 'weekday=5 11:00' | 'every 10m'
  grace_min     INTEGER NOT NULL DEFAULT 10,-- 기대 시각 + grace 안에 STARTED 없으면 MISSED
  max_run_min   INTEGER NOT NULL DEFAULT 60,-- STARTED 후 이 시간 안에 종료 없으면 HUNG
  active_from   TEXT,                       -- blog_auto_schedule.json 의 active_from 반영 (이전엔 검사 안 함)
  enabled       INTEGER DEFAULT 1,
  source        TEXT                        -- 'blog_auto_schedule.json' | 'manual' | 'point-bot config'
);
```

### 2-2. 프로세스 로그 / 누락 감지

```sql
CREATE TABLE process_runs (
  run_id       TEXT PRIMARY KEY,            -- 이벤트의 run_id 또는 'inferred:<process>:<started_at>:<hash>'
  exp_id       TEXT REFERENCES schedule_expectations(exp_id),   -- 기대 실행과 매칭되면 채움
  channel_id   TEXT NOT NULL REFERENCES channels(channel_id),
  process      TEXT NOT NULL,
  content_id   TEXT REFERENCES contents(content_id),
  state        TEXT NOT NULL,               -- STARTED | SUCCESS | FAILED | HUNG | MISSED | SKIPPED | DRYRUN
  started_at   TEXT,
  finished_at  TEXT,
  duration_s   REAL,
  error_code   TEXT,                        -- 예: blogger_needs_login, qc_failed, published_pin_failed, 429
  error_text   TEXT,                        -- 300자 이내 요약 (원문 전체 저장 금지)
  evidence     TEXT NOT NULL,               -- 'event' (이벤트 규약) | 'log' (로그에서 추론) | 'report' (결과 JSON) | 'schedule' (MISSED 합성)
  source_file  TEXT,                        -- 근거 파일 경로
  detail_json  TEXT
);
CREATE INDEX ix_runs_state ON process_runs(state, started_at);
CREATE INDEX ix_runs_exp   ON process_runs(exp_id, started_at);

CREATE TABLE alerts (                        -- 빨간불/노란불 (§3)
  alert_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  rule_id      TEXT NOT NULL,               -- R-ERR-001 ...
  severity     TEXT NOT NULL,               -- RED | YELLOW | INFO
  channel_id   TEXT,
  content_id   TEXT,
  run_id       TEXT,
  title        TEXT NOT NULL,
  detail_json  TEXT,
  opened_at    TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  resolved_at  TEXT,
  status       TEXT NOT NULL DEFAULT 'OPEN',-- OPEN | ACK | RESOLVED | SNOOZED
  dedup_key    TEXT UNIQUE                  -- rule_id+대상+일자 (같은 문제를 하루 1건으로)
);

CREATE TABLE ingest_state (                   -- 증분 수집용
  source_file  TEXT PRIMARY KEY,
  mtime        REAL, size INTEGER, offset INTEGER, sha1 TEXT,
  last_ok_at   TEXT, last_error TEXT
);
```

### 2-3. 콘텐츠 마스터

```sql
CREATE TABLE contents (
  content_id   TEXT PRIMARY KEY,            -- '<channel_id>:<episode_key>'  예: econ_short:issue_20261213_yen_boj_part2_v4
  channel_id   TEXT NOT NULL REFERENCES channels(channel_id),
  kind         TEXT NOT NULL,               -- long | short | blog_post | clip | lofi_10h | lofi_short
  episode_key  TEXT NOT NULL,               -- upload_report.episode / ledger 키 / 파일명 stem
  title        TEXT,
  topic_tags   TEXT,                        -- 쉼표 구분 (전략 분석용)
  produced_at  TEXT,                        -- 렌더 완료(영상 mp4 mtime 또는 로그)
  qc_ok        INTEGER,                     -- 품질 게이트 통과 여부 (report.qc.ok)
  published_at TEXT,
  platform_id  TEXT,                        -- YouTube videoId / 네이버 logNo / blogger postId
  url          TEXT,
  visibility   TEXT,                        -- public | unlisted | private | pending(SD 처리 대기)
  pinned_comment_ok INTEGER,                -- 고정댓글 성공 여부
  parent_content_id TEXT REFERENCES contents(content_id),  -- 쇼츠→본편 연결, 클립→쇼츠 연결
  status       TEXT NOT NULL,               -- DRAFT | PRODUCED | QC_FAILED | PUBLISHED | PUBLISHED_PARTIAL | DELETED
  source_file  TEXT,
  UNIQUE(channel_id, episode_key)
);
CREATE INDEX ix_contents_pub ON contents(channel_id, published_at);
```

### 2-4. 성과 지표

```sql
CREATE TABLE metrics_daily (                 -- 콘텐츠×일자×출처 (같은 날 수동/API 값이 공존 가능)
  content_id   TEXT NOT NULL REFERENCES contents(content_id),
  date         TEXT NOT NULL,               -- YYYY-MM-DD
  source       TEXT NOT NULL,               -- yt_analytics | yt_studio_csv | gsc | naver_csv | coupang_csv | adsense
  views        INTEGER, impressions INTEGER, ctr REAL,           -- ctr: 0~1
  watch_minutes REAL, avg_view_duration_s REAL,
  avg_view_pct REAL,                                              -- 평균 시청 비율 0~1
  retention_3s REAL, retention_30s REAL,                          -- 가능할 때만 (유지율 곡선에서 산출)
  likes INTEGER, comments INTEGER, shares INTEGER, subs_gained INTEGER,
  clicks INTEGER, search_clicks INTEGER, search_impressions INTEGER, avg_position REAL,   -- GSC·링크 클릭
  visitors INTEGER, bounce_rate REAL,                             -- 블로그 이탈률 (플랫폼이 주는 경우만)
  PRIMARY KEY (content_id, date, source)
);

CREATE TABLE revenue_daily (                 -- 수익은 콘텐츠 귀속이 안 되는 경우가 많아 분리
  date         TEXT NOT NULL,
  channel_id   TEXT NOT NULL REFERENCES channels(channel_id),
  content_id   TEXT NOT NULL DEFAULT '' REFERENCES contents(content_id),  -- 귀속 가능할 때만, 불가하면 '' (SQLite 는 PK 에 NULL/식 사용 불가하므로 빈 문자열로 통일; '' 행은 FK 예외 처리 또는 contents 에 '' 더미 행 1개)
  source       TEXT NOT NULL,               -- yt_ads | adsense | coupang_partners | naver_shopconnect
  amount_krw   REAL NOT NULL,
  currency_orig TEXT, amount_orig REAL,     -- USD 등 원통화 보존
  is_estimated INTEGER DEFAULT 1,           -- 확정 전 추정치 여부
  PRIMARY KEY (date, channel_id, source, content_id)
);

CREATE TABLE channel_metrics_daily (          -- 채널 단위 지표 (구독자, 조회수 합계 등)
  date TEXT, channel_id TEXT, source TEXT,
  subscribers INTEGER, views INTEGER, watch_minutes REAL, visitors INTEGER,
  PRIMARY KEY (date, channel_id, source)
);
```

### 2-5. 전략 백로그

```sql
CREATE TABLE strategy_backlog (
  item_id      INTEGER PRIMARY KEY AUTOINCREMENT,
  channel_id   TEXT REFERENCES channels(channel_id),
  title        TEXT NOT NULL,               -- 예: "econ_short 썸네일 문구 A/B"
  hypothesis   TEXT,                        -- 왜 개선된다고 보는가
  origin       TEXT NOT NULL,               -- alert | manual | radar | review
  origin_alert_id INTEGER REFERENCES alerts(alert_id),
  related_content_id TEXT REFERENCES contents(content_id),
  metric_target TEXT,                       -- ctr | avg_view_pct | revenue | publish_rate
  baseline_value REAL, target_value REAL,
  priority     INTEGER DEFAULT 3,           -- 1(높음)~5
  status       TEXT NOT NULL DEFAULT 'IDEA',-- IDEA | PLANNED | DOING | MEASURING | DONE | DROPPED
  created_at   TEXT NOT NULL, due_at TEXT, done_at TEXT,
  outcome_note TEXT,                        -- 결과 수치와 판단
  task_ref     TEXT                         -- 지시서 번호(claude_task_NNN) 등
);

CREATE TABLE settings_thresholds (            -- §3 임계값 (화면에서 수정 가능)
  key TEXT PRIMARY KEY, value REAL NOT NULL, channel_id TEXT, note TEXT
);
```

---

## 3. 데이터 수집 명세 (`collector.py`)

### 3-1. 실행 모델
- 5분마다 1회 실행·종료. 한 번에: ① 기대 스케줄 로드 ② 소스 파일 증분 수집 ③ 상태 판정(MISSED/HUNG/FAILED) ④ 규칙 평가(§4) → alerts 갱신.
- **멱등**: 같은 파일을 다시 읽어도 `run_id`/`content_id` 기준으로 UPSERT. 파일 단위 `ingest_state`(mtime·size·offset·sha1)로 변경분만 처리.
- **격리**: 소스 하나가 깨져도(파싱 오류·잠김) 다른 소스는 계속 처리하고, 실패는 `ingest_state.last_error` + INFO 알림.
- Drive 경로(`G:\내 드라이브\...`)는 동기화 지연이 있으므로 **로컬 `D:\` 경로를 우선**하고 Drive는 보조로만 읽는다.

### 3-2. STARTED 기록 · 무응답 실패 감지 (핵심)

문제: 종료 기록만 보면 "시작도 못 한 것", "시작 후 멈춘 것"을 구분할 수 없다. 해결은 **시작 시점 기록 + 기대표 대조**.

**(A) 이벤트 규약** — `control_tower/events/events.jsonl` 에 한 줄 JSON:
```json
{"run_id":"<uuid>","process":"blog_auto","channel":"naver_blog","slot":"naver_1030",
 "state":"STARTED","ts":"2026-12-14 10:30:04","pid":1234,"mode":"live"}
{"run_id":"<같은 uuid>","state":"SUCCESS|FAILED","ts":"...","error_code":null,"content":"naver_blog:20261214_naver_1030","url":"..."}
```
- 각 진입점은 **시작 직후 STARTED 1줄, 종료 시 finally 에서 SUCCESS/FAILED 1줄**만 추가한다(표준 라이브러리, 파일 append 1회, 실패해도 본 작업에 영향 없도록 try/except 무시).
- 적용 대상 우선순위: `blog_auto/run.py` → `youtube_uploader.py` → `naver_blog_poster.py`/`naver_clip_uploader` → `point-bot/run_point_bot.py` → `studio/radar_batch.py` → 워커 작업(`studio/worker.py`가 이미 task 시작/완료 로그를 남기므로 3-3으로 대체 가능).
- 이 규약 도입 전까지는 **(B) 로그 추론**으로 같은 상태를 만든다. `evidence` 컬럼으로 구분(`event` > `report` > `log`).

**(B) 로그 추론 (기존 파일에서 STARTED 재구성)**

| 대상 | 시작 신호 | 종료 신호 |
|---|---|---|
| `blog_auto` | `output\blog_auto\logs\YYYYMMDD_HHMM_<slot>.log` 첫 줄 `시작 slot=… mode=dry|live` (파일명이 slot·시각) | 같은 로그 마지막 줄 + `blog_auto\state\ledger.jsonl` 신규 레코드 + `status.json` |
| `point-bot` | `C:\point-bot\logs\YYYY-MM-DD.log` 의 `########## point-bot 시작 (mode=…)` | 같은 파일의 다음 `시작` 줄 또는 완료/요약 줄 (**종료 문구는 구현 확인 필요**) |
| 워커 작업 | `output\worker\worker.log` 의 `=== 클로드 task 시작: <name> ===` / `=== 주문 시작: <order> ===` | `=== 클로드 task 완료: <name> (<N>s) ===` / 주문 완료 줄 (**실패 줄 형식은 구현 확인 필요**) |
| 워커 실시간 | `output\worker\progress.json` (`task, percent, stage, status, started_at, updated_at`) | `status: done|failed` |
| 유튜브 업로드 | `output\youtube_uploader\` 의 `*_run.log`/스크린샷 시각(보조) | `rendered\<episode>_upload_report.json` (`finished_at, ok, status`) |
| 큐 | `queue\state.json` 항목 `state`, `queue\dead_letter\*` | 항목 상태 변화 |

> "구현 확인 필요"로 표시한 종료/실패 문구는 collector 구현 첫 단계에서 실제 로그를 샘플링해 정규식을 확정한다. 추측으로 패턴을 고정하지 않는다.

**(C) 상태 판정 규칙 (모든 `schedule_expectations` 행에 대해 매 실행마다)**

1. **MISSED(스케줄 누락)**: `now > 기대시각 + grace_min` 이고 해당 시간창에 `STARTED`(또는 DRYRUN)가 없음 → `process_runs`에 `state='MISSED', evidence='schedule'` 합성 행 추가. 단 `active_from` 이전이거나 `enabled=0` 이거나 킬스위치(`blog_auto_schedule.json: kill_switch=true`)면 검사 제외(`SKIPPED`).
2. **HUNG(무응답 실패)**: `STARTED` 이후 `max_run_min` 안에 SUCCESS/FAILED 없음 → `HUNG`. 워커 작업은 `progress.json.updated_at` 이 `max_run_min` 이상 정지했는지도 확인(유튜브 10시간 업로드는 `max_run_min` 을 별도로 크게 설정).
3. **FAILED**: 종료 이벤트가 FAILED, 또는 결과 JSON 의 `ok=false` 이면서 `status` 가 `published*` 가 아닌 경우. `published_pin_failed` 는 **PUBLISHED_PARTIAL**(영상은 공개, 고정댓글만 실패)로 분류.
4. **DRYRUN**: 로그의 `mode=dry` — 성공/실패 통계에서 제외하고 "시험 실행"으로만 표시(오늘 블로그 3건이 이에 해당).
5. 기대 실행 중복(같은 슬롯 2회)은 INFO.

### 3-3. 소스별 파서 명세 (실제 경로 기준)

| 소스 | 경로 | 읽는 필드 | 채우는 테이블 |
|---|---|---|---|
| 유튜브 업로드 결과 | `D:\shorts-maker\rendered\*_upload_report.json` | `episode, finished_at, ok, status, channel, url, pinned_comment, visibility, error, qc.{ok,status,failed_cuts,cohere_2b_rescued}` | contents, process_runs |
| 워커 로그 | `output\worker\worker.log` (증분 offset) | 작업/주문 시작·완료·소요초 | process_runs(ops) |
| 워커 진행 | `output\worker\progress.json`, `heartbeat.json` | `percent, stage, status, last_beat, queue.pending, consecutive_failures` | process_runs, ops 상태 카드 |
| 큐 | `queue\state.json`, `queue\dead_letter\`, `queue\orders\` | 항목 상태·시도 횟수·lease | alerts(dead_letter 증가) |
| 워커 감시 | `output\worker\watchdog.log` (10분 주기 `ok: 정상`) | 최근 줄 시각 | ops 상태 카드(최근 정상 시각) |
| 블로그 자동화 | `blog_auto\state\ledger.jsonl`, `status.json`, `published.md`, `output\blog_auto\logs\*.log`, `blogger_fail.png`(존재·mtime) | 슬롯·모드·발행 결과·경고 | contents, process_runs |
| 블로그 일정 | `blog_auto\config\blog_auto_schedule.json` | `slots.*.at, weekday, active_from, enabled`, `kill_switch` | schedule_expectations (자동 동기화) |
| 네이버 발행 | `output\naver_blog_poster\*_published.png`, 발행 보고(있을 때), `output\anti_ai\blog_warn_*.jsonl` | 발행 시각·경고 | contents(naver_blog) |
| 네이버 클립 | `rendered\naver_clip_upload_report.json` | `finished_at, mode, status, published, url, payload.warnings, missing_elements, selector_map, cleanup` | contents(naver_clip), process_runs |
| 리틀리 건강검진 | `scripts\livingpick_health.py` 결과(출력 위치 구현 확인 필요) | 링크 정상 여부 | alerts |
| 포인트봇 | `C:\point-bot\logs\YYYY-MM-DD.log`, `state.json`(`clicked`) | 모드별 시작·적립 성공/로그인 만료 문구 | process_runs(ops) |
| 레이더 | `data\viral_radar.db` mtime / 내부 최신 수집 시각 | 수집 신선도 | ops 상태 카드 |
| 에피소드 고정 수치 | `stats_longform\episodes_*.py` (읽기만, 실행 금지) | 회차·기준일 | contents 메타 보강(제목·기준일) |
| 오류 스크린샷 | `output\youtube_uploader\*pin_fail*`, `*_error.png` 등 | 파일명 패턴·mtime | alerts 증거 링크 |

콘텐츠 연결(`parent_content_id`)은 같은 `episode` 접두어(예: `issue_20261213_*_part2`)와 `finalize_auto_*` 가 남기는 롱폼 URL → 쇼츠 메타 규칙으로 추정하되, 추정이면 `detail_json.linked_by='inferred'` 로 표기한다.

### 3-4. 수집 한계와 처리 (정직한 표기)
- 유튜브 **공개 전환(SD 처리 완료)** 은 업로드 리포트에 없다 → `visibility='pending'` 으로 저장하고, 2시간 이내 갱신이 없으면 YELLOW (§4). Analytics API 연동 후에는 `videos.list(status)`(Data API)로 확정.
- 블로그 이탈률·네이버 클립 지표는 API가 없을 수 있어 **수동 CSV**(§5-3)에 의존한다.
- Windows 작업 스케줄러 실제 등록 여부는 파일로 알 수 없다 → collector 가 `schtasks /Query /FO CSV` 결과를 읽는 **옵션 모듈**을 두되, 권한 문제로 실패하면 "미확인"으로 표시하고 로그 기반 판정만 사용한다.

---

## 4. 빨간불 자동 판별 기준 & 알림 규칙

모든 임계값은 `settings_thresholds` 에서 조정(채널별 override 가능). **표본이 부족하면 판정하지 않고 "표본 부족(회색)"** 으로 표시한다.

### 4-1. 운영/오류 (RED 위주)

| rule_id | 조건 | 심각도 |
|---|---|---|
| R-ERR-001 | 최근 24h 내 `process_runs.state='FAILED'` (DRYRUN 제외) | RED |
| R-ERR-002 | `HUNG`: STARTED 후 `max_run_min` 초과 무종료 | RED |
| R-ERR-003 | `published_pin_failed`(PUBLISHED_PARTIAL) — 공개는 됐으나 고정댓글 실패 | YELLOW (24h 지속 시 RED) |
| R-ERR-004 | `qc_failed`/`failed_cuts` 존재하는 콘텐츠가 발행 대기 상태로 24h 이상 | YELLOW |
| R-ERR-005 | `blogger_needs_login`, 로그인 만료 문구(알라딘/네이버) | RED |
| R-ERR-006 | `queue\dead_letter` 개수 증가 | RED |
| R-ERR-007 | 워커 `heartbeat.last_beat` 가 10분 이상 갱신 없음 / `consecutive_failures ≥ 3` | RED |
| R-ERR-008 | `watchdog.log` 마지막 정상 기록이 30분 이상 없음 | YELLOW |
| R-ERR-009 | 외부 API/CSV 연동 소스가 연속 3회 수집 실패 또는 토큰 만료 임박(7일 이내) | YELLOW |

### 4-2. 스케줄 누락

| rule_id | 조건 | 심각도 |
|---|---|---|
| R-SCH-001 | `MISSED` (기대 시각 + grace 경과, STARTED 없음) | RED |
| R-SCH-002 | 채널별 발행 공백: 마지막 `published_at` 으로부터 `기대 주기 × 1.5` 초과 (econ_long 주 1회 기준 등은 config) | YELLOW → 2배 초과 RED |
| R-SCH-003 | 레이더 DB 수집 신선도 36시간 초과 | YELLOW |
| R-SCH-004 | `active_from` 이 도래한 슬롯이 첫 실행에서 DRYRUN/미실행 | YELLOW (최초 실발행 확인용 1회성) |

### 4-3. 성과 부진 (게시 후 N일 평가, 콘텐츠 단위)

기본값은 시작점일 뿐이며, **채널 자체 기준선(최근 N개 중앙값)** 이 쌓이면 그 대비로 전환한다 (예: 중앙값의 50% 미만).

| rule_id | 대상 | 평가 시점 | 초기 임계값 | 심각도 |
|---|---|---|---|---|
| R-PERF-001 | YouTube 클릭률(ctr) | 게시 후 7일, 노출 ≥ 1,000 | ctr < 2% (롱폼), < 3% (쇼츠 피드는 해당 지표 신뢰 낮아 조회 기준으로 대체) | YELLOW, 중앙값 50% 미만이면 RED |
| R-PERF-002 | 평균 시청 비율(이탈 대리지표 = 1 − avg_view_pct) | 게시 후 7일 | 롱폼 avg_view_pct < 30%, 쇼츠 < 70% | YELLOW |
| R-PERF-003 | 조회수 | 게시 후 3일(쇼츠)/7일(롱폼) | 해당 채널 최근 10개 중앙값의 40% 미만 | YELLOW |
| R-PERF-004 | 블로그 검색 클릭률(GSC ctr) | 게시 후 14일, 노출 ≥ 500 | ctr < 1% | YELLOW |
| R-PERF-005 | 블로그 이탈률 | 수동 CSV 값이 있을 때만 | bounce_rate > 85% | YELLOW |
| R-PERF-006 | 수익 | 주간 | 채널 주간 수익이 직전 4주 평균의 50% 미만 | YELLOW |
| R-PERF-007 | 제휴 클릭 | 게시 후 7일 (living_short) | 쿠팡/리틀리 클릭 0 | YELLOW |

> **이탈률 정의**: 유튜브는 직접 지표가 없으므로 `이탈률 ≈ 1 − 평균 시청 비율`을 대리지표로 쓰고 화면에 "대리지표"라고 표기한다. 블로그 이탈률은 플랫폼이 제공하는 값(수동 CSV)만 사용한다.

### 4-4. 신호등 표현
- 🟥 RED: OPEN 상태 RED 알림 ≥ 1 · 🟨 YELLOW: RED 없고 YELLOW ≥ 1 · 🟩 GREEN: 24h 내 정상 실행 기록 있고 열린 알림 없음 · ⬜ GRAY: 데이터 없음/표본 부족(**정상으로 취급하지 않음**).
- 알림은 `dedup_key` 로 하루 1건. 해결 조건 충족 시 자동 `RESOLVED`. 사용자 `ACK`/`SNOOZED(기간)` 가능.
- 선택: 기존 `studio/queue/notify.py`(텔레그램)로 RED 만 푸시. 토큰 위치는 현재 미확인이므로 **알림 푸시는 2단계 기능**으로 둔다.

---

## 5. Streamlit 화면: 4단 구성

상단 고정바: 마지막 수집 시각(5분 초과 시 경고), 전체 신호등, 열린 RED/YELLOW 개수, 기간 선택(7/28/90일), 채널 필터.

### 1단 — 오늘의 상황판 (Status)
- 채널 × 최근 24h 카드 그리드: 제작(최근 PRODUCED) · 발행(PUBLISHED) · 신호등.
- **오늘 예정표 vs 실제**: `schedule_expectations` 전체에 대해 기대 시각 · 실제 STARTED · 결과(✅/⏳/❌/⬜MISSED/🔸DRYRUN) 타임라인.
- 운영 카드: 워커(heartbeat·pending·현재 작업·진행률), 워치독 최근 정상 시각, 큐(dead_letter 수), 레이더 신선도, 포인트봇 마지막 실행.
- 열린 알림 상위 10개(클릭 시 해당 콘텐츠/로그 증거 열기).

### 2단 — 파이프라인 추적 (Tracker)
- 콘텐츠 마스터 표: 채널·종류·제목·제작→검수→발행→(변환 대기)→고정댓글의 **단계 진행 바**, 단계별 소요시간.
- 쇼츠↔본편, 클립↔쇼츠 연결 트리.
- 필터: 상태(QC_FAILED / PUBLISHED_PARTIAL / pending), 기간, 채널.
- 행 상세: 원본 리포트 JSON 요약, 오류 스크린샷 썸네일, 관련 `process_runs`.

### 3단 — 성과 분석 (Performance)
- 채널별 지표: 조회수·노출·클릭률·평균 시청 비율·구독자 증가·검색 클릭·수익(일/주/월), 기준선(중앙값) 점선.
- 게시 후 경과일(D+1~D+28) 곡선: 같은 채널의 콘텐츠를 겹쳐 비교.
- 수익 탭: 출처별(유튜브 광고·애드센스·쿠팡·네이버) 적층, `is_estimated` 값은 점선/"추정" 배지.
- 각 지표에 **출처 배지**(API / 수동 CSV / 추정)와 마지막 갱신 시각 표시. 데이터 없는 칸은 ⬜ 로 표시.

### 4단 — 진단·전략 (Diagnosis & Backlog)
- 자동 진단 목록: 규칙 ID, 대상 콘텐츠, 측정값 vs 임계값, **권장 점검 항목**(규칙별 고정 문구: 예 R-PERF-001 → "썸네일·제목 후보 3개 비교", R-PERF-002 → "첫 10초 훅·컷 길이 점검").
- 전략 백로그 칸반(IDEA→PLANNED→DOING→MEASURING→DONE): 알림에서 "백로그로 보내기" 1클릭, `baseline_value → target_value` 측정 후 `outcome_note` 기록.
- 주간 요약 자동 생성(텍스트): 지난 7일 발행 수, 누락 수, 성과 상·하위 3개, 열린 알림. 이 요약 생성에 LLM은 쓰지 않는다(규칙 기반 문장).

---

## 6. 외부 데이터 연동 구조

공통: 수집기가 직접 인증 흐름을 갖지 않는다. **최초 1회 `auth_setup.py`(별도 대화형)** 로 OAuth 동의 → `control_tower/secrets/` 에 토큰 저장(.gitignore). 수집기는 토큰 갱신만 수행. 키/토큰 값은 로그·DB·화면에 출력 금지.

### 6-1. YouTube Analytics API (v2)
- 인증: OAuth 2.0, 스코프 `yt-analytics.readonly`(+ 수익은 `yt-analytics-monetary.readonly`, 채널이 수익 창출 중일 때만). 채널 소유 계정으로 동의하며, **유튜브 채널이 2개 이상(숫자로 읽는 세상 / 리빙픽 / Cozy)이면 채널별 토큰을 분리**.
- 호출: `reports.query` — `ids=channel==<채널ID>`, `dimensions=video,day`, `metrics=views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained[,estimatedRevenue]`, 기간은 최근 28일 롤링(증분), 하루 1회 + 신규 게시 후 3·7일 시점 강제 갱신.
- 영상 상태: YouTube Data API `videos.list(part=status,snippet,statistics)` 로 공개 전환·제목 확인(키 `YOUTUBE_API_KEY` 는 `studio\.env` 에 이미 있음 → 이름만 참조).
- **노출수·클릭률(ctr)·이탈**: 이번 설계 작성 중 공식 문서에서 API 제공 여부를 확인하지 못했다. 따라서 **기본값은 Studio CSV 수동 내보내기(§6-3)** 로 두고, 구현 단계 첫 작업으로 "reports.query 로 `impressions`/클릭률 계열 지표 허용 여부 실험 1회"를 넣는다. 가능하면 API로 전환, 불가하면 CSV 유지.
- 쿼터: 일 1회 배치 + 증분이라 문제 없음. 실패 시 지수 백오프, 연속 3회 실패 → YELLOW(`R-ERR-009`).

### 6-2. Google Search Console API (웹 검색 성과)
- 대상: **구글 블로거 블로그**(`*.blogspot.com` — 코드상 `infra-tech-kr.blogspot.com` 이 설정에 등장, 실제 운영 주소는 확인 필요)를 속성으로 등록·소유 확인한 경우만.
- 인증 스코프 `webmasters.readonly`, 호출 `searchanalytics.query(dimensions=[date,page,query], rowLimit)`, 기간 최근 3일 중복 수집(지연 보정), 일 1회.
- 저장: `metrics_daily(source='gsc')` 의 `search_impressions, search_clicks, ctr, avg_position`. `page` URL 을 `contents.url` 로 매칭.
- **네이버 블로그는 서치콘솔 속성으로 소유 확인이 어려워 제외** → §6-3 수동 CSV.

### 6-3. 수동 CSV 연동 (쿠팡·네이버·유튜브 Studio)
`control_tower\imports\<source>\` 폴더에 파일을 넣으면 다음 수집 때 자동 처리(처리 후 `imports\_done\` 이동, 원본 보존).

| source | 넣을 파일 | 매핑 | 비고 |
|---|---|---|---|
| `yt_studio_csv` | Studio 분석 → 콘텐츠 탭 내보내기(영상별 노출수·클릭률·평균 시청 비율) | 영상 제목/ID → `contents.platform_id` → `metrics_daily` | 노출수·클릭률용 기본 경로 |
| `coupang_csv` | 쿠팡 파트너스 리포트(클릭·주문·수익) | 일자·상품·서브ID → `revenue_daily(source='coupang_partners')`, `metrics_daily.clicks` | 서브ID에 `content_id` 를 심으면 귀속 가능 (발행기 수정은 2단계, 현재는 날짜·상품명 기준 추정 귀속) |
| `naver_csv` | 네이버 블로그 통계(조회·방문·유입), 클립/쇼핑 커넥트 통계 | 게시글 URL/제목 → `contents` 매칭 → `metrics_daily(source='naver_csv')` | 이탈률은 제공 시에만 |
| `adsense_csv` | (API 미사용 시) 애드센스 일별 수익 | `revenue_daily(source='adsense')` | |

- **컬럼 매핑은 `imports\mappings\<source>.toml`** 로 분리(헤더명이 바뀌어도 코드 수정 없이 대응). 헤더가 매핑과 다르면 처리하지 않고 "헤더 불일치" INFO 알림 + 화면에서 파일 단위 오류 표시.
- 한국어 헤더·CP949/UTF-8-SIG 인코딩 자동 시도, 숫자의 천 단위 쉼표·`%` 제거, 통화 기호 처리.
- 중복 투입 방지: 파일 sha1 을 `ingest_state` 에 기록.

### 6-4. 구글 애드센스
- 1순위: **AdSense Management API**(읽기 전용 스코프 `adsense.readonly`)로 일별 추정 수익·페이지뷰·클릭 조회 → `revenue_daily(source='adsense', is_estimated=1)`. 확정 수익은 월 마감 후 값으로 덮어쓴다.
- 2순위: 위 `adsense_csv`.
- 애드센스는 사이트/URL 채널별 보고가 가능하면 `google_blog` 로 귀속, 아니면 계정 합계로 `channel_id='adsense'` 에 저장.
- 유튜브 광고 수익은 애드센스가 아니라 Analytics API(`estimatedRevenue`, 수익 스코프) 또는 Studio CSV 로 별도 취득.

### 6-5. 연동 상태 화면(설정 페이지)
- 소스별: 마지막 성공 시각, 최근 오류 요약, 토큰 만료 임박(만료 7일 전 YELLOW), 수동 CSV 대기 파일 수. 값(키·토큰)은 표시 안 함.

---

## 7. 단계별 구축 순서 (설계상 권장)

| 단계 | 내용 | 완료 기준 |
|---|---|---|
| P1 | DB 스키마 + collector(로그 추론·업로드 리포트·블로그 ledger) + 1단·2단 화면 | 오늘의 예정표 vs 실제가 현재 로그와 일치, MISSED/HUNG 규칙이 모의 데이터로 동작 |
| P2 | 이벤트 규약(STARTED/종료) 적용: blog_auto → youtube_uploader → point-bot | 신규 실행 100%가 `evidence='event'` 로 기록 |
| P3 | 수동 CSV(유튜브 Studio, 쿠팡, 네이버) + 3단 성과 화면 | 최근 콘텐츠 20개의 조회·ctr·시청비율 표시 |
| P4 | YouTube Analytics/Data API, GSC, AdSense API 연동 | CSV 의존 항목 중 API 가능한 것 전환 |
| P5 | 4단 진단·백로그, 알림 푸시(텔레그램) | 규칙 R-ERR/R-SCH/R-PERF 전부 작동, 주간 요약 자동 생성 |

## 8. 테스트·운영 기준
- 수집기 테스트는 `tests\` 관례를 따라 `tests\test_control_tower_*.py`; 모든 파서는 **과거 실제 로그 샘플 고정 파일**(비밀 제거)로 검증.
- 검증 시나리오: ① 정상 ② 시작 없이 시간 경과(MISSED) ③ 시작 후 멈춤(HUNG) ④ 결과 JSON 의 `published_pin_failed` ⑤ DRYRUN ⑥ 소스 파일 손상(다른 소스는 계속) ⑦ 같은 파일 재수집(멱등).
- DB 백업: 하루 1회 `control_tower.db` 복사(최근 14개 보관). 스키마 변경은 `schema_version` 테이블과 순차 마이그레이션.
- 보안: Streamlit 은 127.0.0.1 바인딩 고정, `secrets\` 는 `.gitignore`, 화면·로그에 키/토큰/쿠키 값 금지(이름만).

## 9. 미확정 사항 (구현 착수 전 확인)
1. 포인트봇·워커의 **실패/종료 로그 문구** (패턴 확정 필요).
2. 텔레그램 토큰의 실제 저장 위치와 알림 활성 여부.
3. YouTube Analytics API의 노출수·클릭률 제공 여부(실험 1회로 확정).
4. 구글 블로거 실제 운영 주소와 서치콘솔 소유 확인 상태, 애드센스 계정 연결 대상.
5. 유튜브 채널 3개(숫자로 읽는 세상 / 리빙픽 / Cozy)의 채널 ID와 소유 계정(OAuth 동의 계정).
6. 쿠팡 파트너스에서 **서브ID(추적 코드)** 를 링크에 넣을 수 있는지(콘텐츠별 클릭·수익 귀속 정확도 결정).
7. 로파이 `auto_upload` 와 리틀리 건강검진의 결과 파일 위치·형식.
