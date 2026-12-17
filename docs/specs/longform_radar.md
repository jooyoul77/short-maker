# 해외경제 롱폼(8~30분) 전용 수집 레이더 — 설계·운영 가이드

작성 2026-12-18 · 리포 `jooyoul77/short-maker`(`main`) · 근거 `downloads/overseas_econ_longform_report.md` 6장

## 1. 왜 별도 레이더인가

쇼츠 레이더(`studio/radar.py` → `studio/radar_batch.py`)는 `search.list` 호출에
`videoDuration="short"`(4분 미만)를 하드코딩하고 `options.published_days = 30` 으로 30일만 본다.
그래서 `config/radar_targets.json` 에 롱폼 키워드를 넣어도 **8분 이상 영상은 검색 단계에서 전부 잘린다**(보고서 6.1).

이 작업은 쇼츠 경로를 **한 줄도 바꾸지 않고**(회귀 58 + 22 테스트 green) 롱폼만 보는 별도 CLI 를 추가한다.

| | 쇼츠 레이더(기존) | 롱폼 레이더(신규) |
|---|---|---|
| CLI | `python -m studio.radar_batch` | `python -m studio.longform_radar` |
| 검색 길이 | `videoDuration="short"` 1회 | `medium` + `long` **2회** |
| 기간 | 30일 | **190일**(6개월) |
| 길이 필터 | 0 < 초 ≤ 60 | **480~1800초(8~30분)** |
| DB | `data/viral_radar.db` | `data/longform_radar.db` (분리) |
| 리포트 | `out/ref_summary_latest.md` | `out/longform_latest.md` + `data/longform/latest.json` |
| 쿼터 | `studio/state/radar_quota.json` | **같은 파일을 공유**(하루 10,000 units 안전선) |
| 스케줄 | 매일 03:30 `shorts-radar-daily` | 매일 **04:10** `shorts-longform-radar` |

## 2. 키워드 (18개 · 4로케일)

`config/radar_targets.json` 의 `longform.keywords` 가 정본이고,
`config/ref_categories.json` 의 `categories.econ.longform_keywords` 가 **글자 그대로 같아야** 한다(테스트가 검사).

| 로케일 | 키워드 |
|---|---|
| KR/ko (9) | 일본 경제 위기 · 중국 경제 붕괴 · 미국 부채 이자 · 엔저 환율 전망 · 유럽 독일 경제 · 글로벌 경제 위기 · 엔화 폭락 · 일본 잃어버린 30년 · 해외 경제 다큐 |
| US/en (3) | economy crisis documentary · china economy collapse · us debt crisis |
| GB/en (3) | japan yen crisis · global debt crisis · europe economy crisis |
| JP/ja (3) | 日本経済 危機 · 円安 解説 · 中国経済 崩壊 |

- `엔화 폭락`·`일본 잃어버린 30년`·`해외 경제 다큐` 는 12-18 수집 표본(`downloads/overseas_econ_harvest.json`)에서 실제로 상위권을 만든 질의라 추가했다(상위 15편 중 5편).
- 로케일을 나눈 이유: `regionCode`/`relevanceLanguage` 가 같으면 유튜브가 같은 결과를 주므로, **미국·영국·일본 현지 검색 결과**를 각각 받아야 현지 다큐 채널이 잡힌다.
- `economy crisis documentary` 처럼 documentary 를 붙인 질의는 다큐 포맷(8~30분)을 노린 것이다.

### 해외 다큐 채널 최신 업로드 (키워드와 별개)

`longform.channels` 6개 채널의 업로드 목록을 직접 훑는다(핸들 확인 1 unit + 목록 1 + 영상 1).
`@dwnews` · `@TheEconomist` · `@EconomicsExplained` · `@cnbc` · `@FinancialTimes` · `@NHKWORLDJAPAN`
존재하지 않는 핸들은 로그만 남기고 건너뛴다(검색 폴백 없음 = 100 units 낭비 방지). `--no-channels` 로 끌 수 있다.

## 3. 쿼터 계산 (무료 10,000 units/일, 안전선 9,000)

| 항목 | 계산 | units |
|---|---|---|
| 롱폼 검색 | 18키워드 × 2회(medium+long) × 100 | 3,600 |
| videos.list | 키워드당 ≤2회 | ~30 |
| channels.list | 구독자 조회 | ~15 |
| 다큐 채널 | 6 × 3 | ~18 |
| **롱폼 합계** | | **~3,660** |
| 쇼츠 레이더(03:30) | 15키워드 × 100 | 1,500 |
| ref_batch(04:30) | 영상 조회 위주 | ~50 |
| **하루 합계** | | **~5,200 / 9,000** |

- 같은 `studio/state/radar_quota.json` 을 쓰므로 롱폼이 먼저 돌아도 쇼츠가 남은 양을 보고 스스로 멈춘다.
- `min_interval_hours = 20` 이라 실수로 두 번 돌아도 한 번만 수집한다(`--force` 로 무시).
- 실행 중에도 키워드마다 `+205 units` 를 넘길 것 같으면 남은 키워드를 건너뛴다(`status=quota`).

## 4. 사용법

```bat
cd /d D:\shorts-maker
studio\.venv\Scripts\python.exe -m studio.longform_radar --list        :: 계획·예상 units
studio\.venv\Scripts\python.exe -m studio.longform_radar --dry-run     :: API 0회
studio\.venv\Scripts\python.exe -m studio.longform_radar               :: 수집 + 리포트
studio\.venv\Scripts\python.exe -m studio.longform_radar --only "엔저 환율 전망" --force   :: 1키워드 스모크
studio\.venv\Scripts\python.exe -m studio.longform_radar --report      :: DB 만으로 리포트 재생성(네트워크 0)
studio\.venv\Scripts\python.exe -m studio.longform_radar --selftest    :: 네트워크 0 자체 테스트
```

주요 인자: `--max-keywords N` · `--per-keyword N` · `--days N` · `--top N` · `--no-channels` · `--no-report` · `--db PATH` · `--out PATH`

산출물

| 경로 | 내용 |
|---|---|
| `data/longform_radar.db` | `longform_videos`(영상·배수·길이버킷·키워드·로케일) · `longform_runs`(실행 이력) |
| `out/longform_latest.md` | 상위 15편 · 키워드별 성적 · 언어권별 상위 5 · 제목 문법 실측 · 다음 단계 제안 |
| `data/longform/latest.json` | 같은 내용의 기계 판독용(제목·조회수·배수·길이·키워드) |
| `output/longform/radar_task.log` | 실행 로그(2MB 회전) |
| `studio/state/longform_daily.json` | 마지막 실행·상태(간격 가드) |

## 5. 스케줄 등록 (Windows 작업 스케줄러)

```bat
:: 1) 최초 1회 — 숨김 실행용 vbs + bat 확인
93_longform_radar_smoke.bat        :: --list / --dry-run 만 실행(네트워크 0), 창에서 결과 확인

:: 2) 작업 등록(관리자 권한 불필요, 04:10 매일)
powershell -ExecutionPolicy Bypass -File install_longform_radar_task.ps1
::   -> 작업 이름 shorts-longform-radar, 로그 install_longform_radar_task.log
::   -> 등록 직후 수집은 시작하지 않는다(다음 04:10 부터)

:: 3) 수동 1회 실행(등록 후 확인용)
92_longform_radar.bat
schtasks /Query /TN shorts-longform-radar /V /FO LIST
```

해제: `schtasks /Delete /TN shorts-longform-radar /F`

## 6. 안전 규칙

1. **쇼츠 경로 불변**: `studio/radar.py` · `studio/radar_batch.py` · `config/radar_targets.json` 의 `keywords`/`options` 는 손대지 않는다(롱폼은 `longform` 블록만 읽는다).
2. **API 키 없이도 안전**: 키가 없으면 `RadarError` 로 그 키워드만 실패하고 다음 키워드로 넘어간다(전체 실패 아님, rc 1).
3. **DB 분리**: 쇼츠 `data/viral_radar.db` 를 건드리지 않는다. `LONG_RADAR_DB` 환경변수로 경로를 바꿀 수 있다.
4. **리포트는 항상 다시 쓴다**: 0건·일부 실패에도 리포트를 남겨 "오늘 아무것도 없음"이 보이게 한다.
5. **인코딩**: bat/vbs 는 ASCII·CRLF, ps1 은 ASCII(PS 5.1 이 UTF-8 BOM 없는 한글을 깨뜨린다).

## 7. 검증 (2026-12-18)

| 게이트 | 결과 |
|---|---|
| `pytest tests/test_longform_radar.py` | **27 passed** (네트워크 0) |
| `pytest tests/test_ref_batch_384.py` + 374/375/analyzer_373 | **80 passed** (기존 계약 유지) |
| `python -m studio.longform_radar --selftest` | **ALL PASS** (16항목) |
| `python -m studio.longform_radar --dry-run` | rc 0, `키워드 18개 · 채널 6개 · 예상 3654 units` |
| 실 API 수집 | **이 환경에서는 미실행**(`studio/.env` 의 `YOUTUBE_API_KEY` 없음) → 집 PC에서 `--only "엔저 환율 전망" --force` 로 1키워드 스모크 후 전체 실행 권장 |

## 8. 남은 일 (다음 작업 후보)

- 실 수집 1회 뒤 `min_views`·`per_keyword` 를 실측으로 조정(일본 소재는 조회수가 낮아 10,000 하한이 걸릴 수 있음).
- 롱폼 후보를 `ref_batch` 3축 분석(자막·컷·화법)으로 넘기는 다리: `longform_videos` → `ref_db` 레코드. 현재는 리포트까지만.
- `숫자로 읽는 세상` 롱폼 주문서 생성기에 "이번 주 후보 3편" 자동 첨부.
