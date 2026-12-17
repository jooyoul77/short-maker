# 전체 시스템 현황 인벤토리 (2026-12-13 기준)

**조사 범위:** `D:\shorts-maker` 의 git 추적 파일 999개 중 소스 415개(py·bat·ps1·sh·vbs·js, 테스트 110개 제외)와 설정·로그 파일, 그리고 `C:\point-bot` 구조.
**방법:** 각 파일의 상단 docstring/주석, import, 외부 호스트, 설치 스크립트의 스케줄 정의를 읽음. 코드는 수정하지 않음.
**한계:** gitignored 폴더(`work\`, `output\`, `rendered\`, 모델 폴더 등)는 소스 스캔에서 제외하고 로그의 수정 시각만 확인함. Windows 작업 스케줄러는 직접 조회할 수 없어서 "실제 등록 여부"는 로그의 최근 갱신 시각으로 추정함. 가동 판정은 아래 기준:
- **정상** = 오늘/어제 기록 있음 · **대기** = 설정은 있으나 시작일 전 · **미연동** = 코드는 있으나 어디서도 호출 안 됨 · **중단추정** = 기록 없음/오래됨 · **미확인** = 증거 없음

---

## 1. 전체 파이프라인 아키텍처

공통 뼈대: **주문/작업 파일 → 큐(GitHub 단일 큐 + 구글 드라이브 브리지) → 워커(`studio/worker.py`) → 직행 파이프라인(`direct_run`, 클로드 없이 파이썬만) 또는 `claude -p` 작업 → 품질 게이트 → 업로드**

| 채널 | 입력 → 가공 → 제작 → 배포 |
|---|---|
| **숫자로 읽는 세상** (경제 롱폼 16:9 + 이슈 쇼츠 9:16) | 수집: `scripts/collect_raw_and_brief`, `youtube_raw`, `market_signal_scanner`(yfinance), 에피소드별 FRED·연준 수치(`stats_longform/episodes_*`) → 대본: Gemini 무료 API(`generate_issue_script`, `script_builder`) + 사실 잠금(`fact_check`)·AI티 검수(`anti_ai_check`)·윤문 보존검사(`humanize_preserve`) → 음성: Qwen3-TTS 앵커 음성(`tools/qwen3_tts_*`, edge-tts 폴백, `econ_voice` 성우 잠금), 숫자 한글 읽기(`number_ko`,`tts_numbers`) → 정렬: Qwen3 강제정렬 → faster-whisper 폴백 → 렌더: `longform_render`/`shorts_issue_json` + `chart_animator`(matplotlib)/`graph_cut`(Manim) + 버튜버·앵커 오버레이 → 게이트: `quality_gate`(4프레임+STT), `voice_precheck`, `video_precheck`, Cohere STT(참고용) → 업로드: `youtube_uploader`(Playwright)+고정댓글, `finalize_auto_*` |
| **리빙픽 제품 쇼츠** | 수집: `coupang_fetch`(Playwright), 쿠팡 리듬 분석 → 제작: `real_photo`→`focus_short`(실사진 포커스+음성+자막), `product_hooks`·`product_meta` → 배포: `youtube_uploader` + 네이버 클립(`naver_clip_uploader`) + 리틀리 링크 블록(`littly_sync`) → 점검: `livingpick_health` |
| **Cozy Block Lofi** (10시간 로파이) | 장면: 마인크래프트(PaperMC 서버+봇 JS) / 2D 복셀(`voxel_attic`) / ComfyUI Wan2.2 I2V → BGM: `make_lofi_bgm`(numpy+ffmpeg) → 합성: `pack_video` 1080p60 → 배포: `auto_upload`(10시간 본편 + 유입 쇼츠, 영어 메타 `metadata_en`) |
| **네이버 블로그 / 구글 블로거** | `blog_auto/run`: 키워드(네이버 검색광고 API `sa_keywords`) → 사실(Gemini 검색 그라운딩, 실패 시 Google News RSS) → 초안(Gemini)→ Ollama 교차검수 → 결정론 검사(`checks`) → 이미지(ComfyUI→Gemini→PIL 순 폴백) → 발행(`publish_naver`=`naver_blog_poster` Playwright / `publish_blogger`) → `ledger.jsonl`·`status.json`·알림 |
| **포인트 적립** (`C:\point-bot`) | 스케줄 → Playwright 크롬 프로필 → 네이버페이(개드립 글 링크)·알라딘·G마켓 출석/적립 → `state.json`·로그 |
| **관제·운영** | 큐 `studio/queue/*`(heartbeat·watchdog·status·텔레그램 알림) / 워커 감시 `scripts/worker_watchdog.py` / 레이더 `studio/radar*`(떡상 수집, 매일 03:30) |

---

## 2. 스크립트 & 기능 인벤토리 (핵심 위주, 유사 파일은 묶음)

### 수집
| 파일 | 핵심 기능 | 외부 API/도구 | 가동 |
|---|---|---|---|
| `studio/radar.py`, `radar_batch.py`, `radar_db.py` | 유튜브 쇼츠 떡상 수집·경쟁 채널 분석·Gemini 요약, SQLite 저장·백업 | YouTube Data API v3, Gemini, yt-dlp | 정상(DB 12-13 03:32 갱신) |
| `studio/longform_radar.py` (#414) | 해외경제 롱폼(8~30분) 전용 수집 — `videoDuration=medium+long` 2회 검색·190일·길이 필터, 별도 DB `data/longform_radar.db`·리포트 `out/longform_latest.md`, 쿼터는 쇼츠와 공유 | YouTube Data API v3 | 스케줄 등록 대기(`install_longform_radar_task.ps1`, 매일 04:10) |
| `scripts/collect_raw_and_brief.py`, `youtube_raw.py` | 원본 수치 적재 + 로컬 qwen3 1차 요약(0토큰) | Gemini, 야후 | 미확인 |
| `studio/tools/market_signal_scanner.py` | 0원 섹터·지표 스캐너 | yfinance | 미확인 |
| `scripts/sa_keywords.py` | 네이버 검색광고 키워드 수집 | 네이버 SA API | 블로그 자동화 경유 |
| `scripts/extract_sub.py`, `channel_to_notebooklm.py` | 유튜브 자막 추출 / 채널→NotebookLM용 목록 | yt-dlp | 정상(오늘 사용) |
| `tools/analyze_short.py`, `analyze_real_short.py`, `studio/tools/video_motion_analyzer.py`, `video-analyzer/video_analyzer.py` | 참고 영상 컷·구도·움직임 실측, URL→1페이지 요약 | yt-dlp, mediapipe, scenedetect | 도구(수동) |

### 제작
| 파일 | 핵심 기능 | 외부 | 가동 |
|---|---|---|---|
| `studio/cli.py`, `pipeline/*`(scenes·tts·align·render·ffmpeg·interp·upscale·sfx·overlay…) | 대본→씬→이미지→I2V→보간→자막→3패스 렌더 | ComfyUI(FLUX·Wan2.2), RIFE, ffmpeg, edge-tts, Gemini TTS | 정상(제품 파이프라인 기반) |
| `studio/pipeline/focus_short.py` | 제품 쇼츠 실사진 포커스 렌더러 | PIL, ffmpeg | 정상 |
| `stats_longform/*`(longform_render, shorts_*, thumb_*, episodes_*) | 통계 롱폼 조립·파생 쇼츠·썸네일 3원칙, 에피소드별 고정 수치 | matplotlib, PIL | 정상(5호기까지) |
| `studio/direct_run.py`, `scripts/generate_issue_script.py`, `stats_longform/shorts_issue_json.py` | 주문 JSON 하나로 1분 이슈쇼츠(클로드 없이) | Gemini 무료 API | 정상 |
| `ai_gateway/adapters/tts.py`, `tools/qwen3_tts_*_worker.py`, `studio/tools/anchor_voice*.py` | Qwen3-TTS(커스텀·복제·보이스디자인), 앵커 음성 잠금 | qwen_tts, torch | 정상 |
| `ai_gateway/audio_mastering.py`, `kinetic_subs.py`, `postprocess.py` | 방송 음질 EQ, 단어 타임스탬프 동적 자막, 35mm 필름 후보정 | ffmpeg, faster-whisper, cv2 | 사용 여부 미확인 |
| `studio/anchor_tuner/*` | 앵커 얼굴·눈·입·고개 슬라이더(UI 8781), MuseTalk 립싱크, 단계별 게이트(stage1~7) | MediaPipe, MuseTalk, LivePortrait | 개발 중(#252~#259) |
| `econ_cartoon/render.py`, `make_shorts.py` | 1분 경제학 카툰 / 초기 제품 쇼츠 | PIL, edge-tts, whisper | 초기 세대(최근 사용 미확인) |
| `cozy_lofi/*` | 마인크래프트 봇·2D 복셀·I2V·BGM·크리스마스 오두막·살아있는 모션 | PaperMC, Fabric+Iris, ComfyUI | 정상(12-12 크리스마스편 흔적) |
| `studio/tools/graph_cut.py`, `stats_longform/graph_cut_insert.py` | 3초 그래프 컷 | Manim | 정상(#241·#243) |

### 편집·검수(게이트)
| 파일 | 핵심 기능 | 가동 |
|---|---|---|
| `ai_gateway/quality_gate.py`(1,493줄) | 제작 전 1차 필터 + 업로드 전 4프레임+STT 게이트 | 정상 |
| `studio/tools/voice_precheck.py`, `voice_metrics.py`, `voice_plan.py`, `video_precheck.py` | 컷별 STT 선검증, 자모 CER, 표기↔음성 매핑, 렌더 후 5대 검증+컷 잠금 | 정상 |
| `ai_gateway/anti_ai_check.py`, `fact_check.py`, `humanize_preserve.py`, `tts_numbers.py`, `studio/tools/script_pronounce_guard.py` | AI티 감지, 출처 숫자 화이트리스트, 윤문 보존, 숫자 오독 방지, 동음 오독 방지 | 정상 |
| `ai_gateway/cohere_stt.py`, `scripts/probe_cohere_stt.py`, `bench_stt_gate_268.py` | Cohere Transcribe 2 교차검증(**판정에 연결 안 함, 기록 전용**) | 참고용(의도적 미연결) |

### 배포
| 파일 | 핵심 기능 | 외부 | 가동 |
|---|---|---|---|
| `youtube_uploader.py`(1,629줄) | 유튜브 Studio Playwright 업로드, 고정댓글, 품질 게이트, 10시간 전송 대기 | Studio(별도 크롬 프로필) | 정상(오늘 3건 업로드) |
| `naver_blog_poster.py`, `blog_auto/publish_naver.py` | 네이버 스마트에디터 발행·예약·검증 | Playwright | 정상(오늘 발행 흔적) |
| `blog_auto/publish_blogger.py`, `tools/publish_blogger_once.py` | 구글 블로거 발행(로그인 자동입력 금지) | Playwright | **주의: 12-13 14:47 `blogger_fail.png` 존재** |
| `studio/uploaders/naver_clip_uploader.py`, `tools/naver_clip_uploader.py` | 네이버 클립+쇼핑 커넥트 업로드 | clipcreators.naver.com | 정상(12-13 보고서) — **파일 2벌 중복** |
| `scripts/littly_sync.py`, `livingpick_health.py` | 리틀리 상품 링크 블록 자동 등록·건강검진 | Playwright, litt.ly | 미확인 |
| `cozy_lofi/auto_upload.py` | 10시간 본편 + 쇼츠 자동 공개 | youtube_uploader | 정상 |
| `tools/yt_comment_cleanup.py` | 중복 고정댓글 정리 | Studio | 수동 도구 |

### 기타(운영)
| 파일 | 핵심 기능 | 가동 |
|---|---|---|
| `studio/worker.py`(1,655줄), `studio/queue/*` | 큐 감시·실행, GitHub 단일 큐·lease·heartbeat | 정상(heartbeat 23:14, pending 0) |
| `scripts/worker_watchdog.py`, `studio/queue/watchdog.py`, `watchdog.py` | 워커 정지 감시(10분/60초), 텔레그램 알림 | 10분 감시 정상 / 60초 감시 등록 여부 미확인 |
| `ai_gateway/server.py`, `registry.py`, `router.py`, `bench.py`, `vram_guard.py`, `local_llm_guard.py` | 로컬 AI 표준 게이트웨이·모델 등록부·역할별 라우팅·동일조건 벤치·VRAM 비우기·LLM 샌드박스 | 일부 사용(라우터·VRAM 가드 중심) |
| `point-bot/run_point_bot.py` | 포인트 적립(모드: morning·live·all·check) | 정상(12-13 로그, 한도 초기화 후 클릭 적립 보류 중) |

---

## 3. 잊고 있었을 수 있는 기능

1. **웹 스튜디오**: `python -m studio.app` → http://127.0.0.1:8100 — 타임라인 편집기(undo/redo, 씬 패널, 미리보기 엔진, FastAPI). 별도 `radar.js` 뷰로 떡상 검색까지 포함.
2. **원클릭 리메이크**(`studio/remake.py`): 벤치마크 쇼츠 분석 → 대본(Gemini) → 킷 초기화 → 이미지 큐잉.
3. **떡상 레이더 DB**(`data/viral_radar.db`): 키워드·경쟁 채널을 매일 03:30에 수집·백업 중.
4. **텔레그램 알림 3종**(`studio/queue/notify.py`): 워커 정지·실패 알림. `--test` 옵션 있음. **토큰 설정 위치는 이번 조사에서 확인 못 함**(`.env`에는 키 이름이 안 보임).
5. **로컬 LLM 샌드박스 + 모듈 초안 파이프라인**(`local_llm_guard`, `scripts/draft_module_llm.py`): 원본 읽기만 하고 `patch.diff`만 생성. `studio/pipeline/loudness_peaks.py`는 이 방식으로 만든 **미연결 모듈**(강조 구간 찾기).
6. **AI 게이트웨이 서버**(`ai_gateway/server.py`): 표준 http.server로 모델 호출을 한 곳에 모으는 구조(Ollama, ComfyUI, Qwen4 DashScope 어댑터 포함).
7. **참고 영상 분석 도구 3종**: `video_motion_analyzer`(컷·눈·입·고개·옷 움직임), `video_analyzer`(URL→1페이지 리포트), `studio_v2/rhythm_extractor`(컷 리듬만 추출).
8. **친절한 재승씨 강의 → 초등 1포인트 쇼츠 커리큘럼**(`tools/kindhan_curriculum.py`).
9. **블로그 피드백 룰**(`blog_auto/feedback.py`, `config/blog_feedback_rules.json`): 사람이 남긴 피드백을 검사 규칙(warn/free_text)으로 승격.
10. **수익형 인벤토리**(`blog_auto/inventory.py`): 테마 4종×상품 3개를 쿠팡 파트너스 링크로 소비(주 1회 수동 갱신, `00_inventory_refresh.bat`).
11. **블로그 대문 배너·글 검수**(`tools/naver_blog_banner.py`, `naver_blog_verify.py`), **카테고리 보정**(`pickle_invite_fix.py`).
12. **킬스위치**: `00_blog_auto_stop.bat`(kill_switch=true), `00_blog_auto_dryrun.bat`.
13. **외부 도구 사전 점검표**(`ai_gateway/external_audit.py`, `audio_anima_audit.py`): 오픈소스 스튜디오·TTS·작곡 설치 전 점검.
14. **초기 세대 도구**: `make_shorts.py`, `econ_cartoon/`, `1_run_pipeline.bat` 등 — 지금 파이프라인 이전 버전.
15. **테스트 110개**(`tests/`)와 `tools/selftest_*` 20여 개: 단위 검증 자산.

---

## 4. 자동 실행(스케줄러/워커) 현황

| 항목 | 정의 위치 | 주기 | 상태 |
|---|---|---|---|
| 워커 `shorts-queue-worker` | `install_worker_task.ps1` | 로그온 시 숨김 시작 | **정상** — 22:49 재시작, heartbeat 정상, pending 0 |
| 큐 방식 | `studio/queue/*` | 60초마다 확인 | **GitHub 단일 큐 가동**(cutover 12-11). 드라이브 브리지는 병행 사용 |
| 워커 감시 `ShortsWorkerWatchdog` | `register_watchdog.bat`(직접 schtasks로 등록) | 10분, 알림만 | **정상**(오늘 22:39 "정상") |
| 독립 워치독 `shorts-queue-watchdog` | `install_watchdog_task.ps1`, `studio/queue/watchdog.py` | 1분 | **미확인**(등록 증거 없음) |
| 레이더 `shorts-radar-daily` | `install_radar_task.ps1` | 매일 03:30 | **정상**(DB 12-13 03:32 갱신) |
| 블로그 `blog-auto` | `install_blog_auto_task.ps1`, `blog_auto_schedule.json` | 매일 08:00·10:30·15:00·19:30, 토 11:00 | **대기** — 슬롯별 시작일: 네이버 3개 12-14 10:30, 블로거 12-15 08:00, 매거진 12-19 11:00 |
| 포인트봇 | `register_scheduler.bat` | 아침 09:00, 라이브 10·11·12·18~22시 :05 | 정상(로그 12-13) / 한도 초기화 후 클릭 적립은 사용자 지시 대기 |
| 클로드 작업 처리 | worker `claude -p` | 큐 파일 도착 시 | 정상(오늘 #299 등 처리) |

---

## 5. 시스템 공백 & 개선 포인트 (관제탑 연동 사전 진단)

**추적이 안 되거나 흩어진 기록**
1. 성공/실패 기록이 채널마다 다른 위치·형식: 유튜브 `rendered\*_upload_report.json`, 블로그 `blog_auto\ledger.jsonl`+`status.json`, 네이버 `output\naver_blog_poster`, 클립 `rendered\naver_clip_upload_report.json`, 포인트봇 `logs\날짜.log`. **통합 인덱스 없음**.
2. `studio/queue/status.py`가 heartbeat+큐+워치독+알림을 합친 `status.json`을 만들지만, **업로드·발행 결과는 포함하지 않음** → 관제탑의 최소 백엔드로 확장하기 좋은 지점.
3. 블로거 발행 실패 스크린샷(`blogger_fail.png`, 12-13)이 있는데 알림으로 연결됐는지 미확인(`blog_auto/alert.py`는 하루 1회·성공은 조용히).
4. 텔레그램 토큰 위치 미확인 → 알림이 실제로 켜져 있는지 보장 불가.
5. 큐의 `dead_letter`에 6건 — 원인과 처리 이력이 별도 요약되지 않음.
6. 유튜브 변환(SD 처리) 완료·공개 전환은 리포트에 안 남음(Studio 화면에서만 확인).

**중복·정리 후보**
7. 네이버 클립 업로더 2벌(`tools/` vs `studio/uploaders/`).
8. 워치독 3종(`scripts/worker_watchdog.py` 10분, `studio/queue/watchdog.py` 60초, 루트 `watchdog.py` 4줄) 역할 겹침.
9. 에피소드 파일 복제 구조: `shorts_02/03/auto_ev/fomc/tax`, `thumb_*`, `finalize_auto_*` — 회차마다 파일을 복사하는 방식(`shorts_issue_json` 직행 방식이 대체 가능).
10. 루트에 `.bat` 99개(`NN_push_phaseN`, `diag_*` 등 일회성 다수) — 어떤 게 현재 쓰이는지 분간 어려움.
11. 큐 폴더 루트의 옛 `claude_task.txt`, `v4`, `v5`.
12. 같은 기능의 구세대/신세대 병존: `make_shorts.py`·`econ_cartoon` ↔ `studio/pipeline`·`direct_run`.

**끊겨 있는 연결**
13. `loudness_peaks`(미연결, 의도적) / Cohere STT(기록 전용, 의도적) — 판정에 쓰려면 별도 지시 필요.
14. 블로그 자동화는 12-14부터 실제 발행 — 첫 실행 날 점검 필요(블로거 로그인 만료 시 `blogger_needs_login`으로 멈춤).
15. 포인트봇: 스케줄 실행(헤드리스)에서 개드립 403 → 적립 링크 탐지 실패 가능, 라이브 적립 판정 오탐(+8원 미반영).
16. 정지 상태 점검 대상: `short_09_order.json` 같은 장기 processing 주문은 해결됐는지 확인 필요(이번 조사에서 `processing` 비어 있음).
