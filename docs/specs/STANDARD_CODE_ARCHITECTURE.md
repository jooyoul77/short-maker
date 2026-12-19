# 표준 코드 체계·아키텍처 설계서 (STANDARD_CODE_ARCHITECTURE)

- 작성: 2026-12-19 · 채팅방 댓글 #7859003596 접수 · **설계 문서만, 코드 수정 없음**
- 위치 관계: `UNIFIED_FRAMEWORK_PLAN.md`(이하 **UFP**)가 "무엇을 어떤 규격으로 묶나"(스키마·버스·레인·정책)라면, 이 문서는 **"그것을 어떤 폴더·파일·크기로 코드에 앉히나"** 다. 규격 본문은 UFP 절 번호로 참조만 하고 되풀이하지 않는다.
- 조사 기준: 2026-12-19 시점 `D:\shorts-maker` 실제 파일(`ls`·`wc -l`·`grep` 실측). 작업 스케줄러 등록 현황과 구글 드라이브는 조회하지 못했다 → "확인 필요"로 표시.
- 기능 보존 원칙: **어떤 기능도 삭제 대상이 아니다.** 분류는 `유지 / 통합 / archive 이동` 3종뿐이고, `archive/` 이동도 `git mv` 1커밋 = 롤백 가능.

---

## 0. 먼저 바로잡는 사실 (실측으로 UFP·의뢰서 서술을 보정)

| 항목 | 흔히 알려진 내용 | 실측 | 설계에 주는 영향 |
|---|---|---|---|
| 네이버 클립 "2벌" | 같은 업로더가 2벌 | `studio/uploaders/naver_clip_uploader.py` **1,207줄 = 정본**, `tools/naver_clip_uploader.py` **27줄 = 이미 deprecated 얇은 래퍼** | 진짜 중복 아님. 래퍼는 호출처 0 확인 후 archive |
| 워치독 3종 | 3개가 같은 일 | `studio/queue/watchdog.py` 275줄(정본), `scripts/worker_watchdog.py` 250줄(실제 별개 구현), 루트 `watchdog.py` **4줄(정본을 import하는 래퍼)** | 실제 중복은 **정본 vs `worker_watchdog.py` 2벌**. 루트 것은 예약 작업이 경로를 쓸 수 있어 래퍼로 유지 |
| `publish_*` 8개 | 8개 | `studio/publish_{all,channels,channels_blog,due,mini,run,schedule,status,times}.py` **9개**(합 약 770줄) + `scripts/publish_bundle.py`(868줄) | 총 10개 파일이 "발행"을 말함 → 4절의 `publishers/`로 수렴 |
| DB 5개 | 5개 | `data/` 에 `viral_radar`·`longform_radar`·`ref_pipeline`·`trends_archive`·`none_ref374`·`none_ref375` **`.db` 6개**(앞 4개 정식, `none_ref*` 2개는 번호가 박힌 실험본 추정) + `state/*.json`·`blog_auto/ledger.jsonl` | 6절에서 `collectors/` 1저장소 + 읽기 호환 뷰로 |
| 루트 `.bat` | 90여 개 | **110개**(`ls *.bat`), 그 외 `.vbs`/`.ps1` 19개, `msg*.txt`·`phase*.log`·`push*.log` 등 로그·메모 100개 안팎이 루트에 흩어짐 | 7절 `.bat` 전수 분류 → archive 후 **최종 0개** + 루트 청소 |
| `stats_longform` 복제 | 에피소드별 복제 | `shorts_{02,03,auto_ev,auto_fomc,auto_tax}`, `thumb_{02,03,auto_ev,auto_fomc,auto_jp_rates,auto_tax}`, `finalize_auto_{ev,fomc,tax}`, `episodes_{01,02,03,auto_*}` 등 약 **20개** 파일. 대체 가능한 `shorts_issue_json.py`·`thumb_template.py`가 이미 존재 | 8절 |
| `tools/` | 실험 파일 | **79개** 중 `selftest_phase*` 13개, `voice_*`·`stats03_*`·`*_test`·`*_ab` 다수, 정식 부품(`git_push_locked.py`, `qwen3_tts_*_worker.py`, `overlay/`) 혼재 | 9절 |

---

## 1. 설계 원칙 7가지

1. **새 척추를 짓지 않는다.** 척추 = `queue/`(상태=폴더·lease·dead_letter) + `direct_run` fail-closed 화이트리스트 + `publish_bundle`의 dry-run/`--approve`/종료코드 + `quality_gate`의 `{passes,reasons,metrics}`. (UFP 2-1)
2. **한 개념 = 한 곳.** 같은 일을 하는 코드는 정본 1개, 나머지는 ≤30줄 래퍼 → 호출처 0 확인 후 `archive/`.
3. **의존 방향은 한쪽으로만.** `cli → publishers/engines/collectors → core`. `core`는 아무것도 import 하지 않는다. `plugins`는 `core`의 인터페이스만 구현한다. 역방향 import 금지(테스트로 강제, 5-6절).
4. **입출력은 스키마, 내부는 자유.** 모듈 경계를 넘는 모든 값은 JSON 또는 Pydantic 모델. 모르는 키는 거부(fail-closed).
5. **계약 우선.** `tests/test_*.py` 가 먼저 있고 구현이 뒤따른다. 클로드는 스펙+테스트만(CLAUDE.md 역할 분담), 구현은 `fallback_coder` 무료 체인.
6. **끌 수 있다.** 모든 새 경로는 환경 플래그(`SHORTS_*`)로 꺼서 옛 경로로 돌아갈 수 있다. (UFP 4장 공통 안전장치)
7. **불가침 경로는 코드가 열지 않는다.** `studio/.env`·`queue/`(워커 전용)·`chrome_*_profile/`·`models_*`·`tts_venv/`·`external_studios/`·`kits/`·토큰 파일. 새 패키지는 이 경로 문자열을 상수 1곳(`core/paths.py`)에만 둔다.

---

## 2. 표준 패키지/폴더 아키텍처

### 2-1. 패키지 이름 결정

UFP 가 이미 `studio/` 를 확장하는 구조(`studio/cli.py`, `studio/daemon.py` …)로 쓰였고, 기존 `studio/core/` 와 새 `core/` 이름이 겹친다. 그래서 **새 코드는 최상위 패키지 `sm/`(shorts-maker) 아래**에 두고, `studio/` 는 어댑터가 호출하는 "기존 부품 저장소"로 남긴다. 이름은 결정사항 D-1(11절).

```
D:\shorts-maker\
├─ sm\                          ← 표준 패키지 (신규, 모든 새 코드는 여기)
│  ├─ cli.py                    ← 단일 진입점 (python -m sm <sub>)
│  ├─ core\                     ← 척추: 의존 0
│  │  ├─ schema\                ← order_v1·result_v1·gate_v1·publish_v1·event_v1·collect_item_v1 (Pydantic)
│  │  ├─ queue\                 ← 큐 입출력(상태=폴더)·lease·재시도 → 기존 studio/queue/* 를 감쌈
│  │  ├─ daemon\                ← 단일 감독자 + 서비스 N + heartbeat (UFP 2-15)
│  │  ├─ lanes\                 ← gpu_slot()·cpu 세마포어 (UFP 2-7)
│  │  ├─ gates\                 ← gate_v1 래퍼 + 레지스트리 (pre/post)
│  │  ├─ events\                ← events.jsonl emit/read, error_class (UFP 2-5·2-6)
│  │  ├─ health\                ← credential_v1·storage_policy (UFP 2-11·2-12)
│  │  └─ paths.py               ← 불가침 경로 상수 단일 출처
│  ├─ collectors\               ← 통합 수집기 (의존: core)
│  │  ├─ base.py                ← Collector 프로토콜: run()->list[CollectItem]
│  │  ├─ sources\               ← radar·longform_radar·ref·coupang·sa_keywords·kostat·issue·paper
│  │  ├─ history.py             ← data/content_history.jsonl 읽기/쓰기 (append-only)
│  │  └─ dedupe.py              ← is_duplicate()·가중치(weights.json)
│  ├─ engines\                  ← 만드는 쪽 (의존: core, plugins 인터페이스)
│  │  ├─ video\                 ← Remotion 렌더 어댑터·focus_short·stats·econ·lofi 프리셋
│  │  ├─ voice\                 ← TTS 해시캐시·number_ko·정렬·발음사전 단일 출처
│  │  ├─ three_d\               ← 블렌더 큐 어댑터(lane:"3d")·catalog:// 해석기
│  │  ├─ image\                 ← 업스케일·image_gate·텍스처 입출력
│  │  └─ script\                ← 대본 생성·anti_ai_check·fact_check·humanize 호출
│  ├─ publishers\               ← 내보내는 쪽 (의존: core)
│  │  ├─ base.py                ← Publisher 프로토콜: plan()/dry_run()/approve()->publish_v1
│  │  ├─ youtube.py  clip.py  blog.py  littly.py
│  │  ├─ bundle.py              ← publish_bundle 단계 오케스트레이션(현 scripts/publish_bundle.py 승격)
│  │  └─ schedule.py            ← 예약·마감·상태 (현 studio/publish_{schedule,times,due,status}.py)
│  ├─ plugins\                  ← 레지스트리·로더·manifest 검증 코드만 (UFP 2-10)
│  └─ llm\                      ← 모델 호출 공통 래퍼(타임아웃·응답 게이트·서킷) ← ai_gateway 얇게 감쌈
├─ plugins\                     ← 옵시디언식 이식/삭제 단위 (데이터 폴더, 코드 import 대상 아님)
│  └─ <name>\ manifest.json + adapter.py(≤150줄) + README.md + selftest.py
├─ studio\  ai_gateway\  blog_auto\  stats_longform\  cozy_lofi\  econ_cartoon\  ← 기존 부품(그대로, 점진 흡수)
├─ archive\                     ← 이동만(`bat/` 은 안정 확인 후 최종 삭제) (bat/·tools/·stats_longform/·scripts/·logs/)
├─ queue\  state\  data\  rendered\  config\  docs\  tests\            ← 기존 유지
└─ (루트 .bat 0개)                                                      ← 시작·중지는 `python -m sm daemon …` + 작업 스케줄러/서비스
```

### 2-2. 각 패키지의 책임과 "받는 것/내는 것"

| 패키지 | 책임 한 줄 | 받는 것 | 내는 것 | 흡수하는 현행 부품 |
|---|---|---|---|---|
| `core/queue` | 주문 1건의 상태 전이 | `order_v1` JSON | 상태 폴더 이동 + `result_v1` | `studio/queue/{model,store,runner}.py`, `studio/worker.py` |
| `core/daemon` | 모든 백그라운드를 1감독자로 | `daemon_services.json` | `*.heartbeat.json`, 재시작 | 워치독 2종, `worker_loop.bat`, 예약 작업 7종 |
| `core/lanes` | GPU 1건·CPU 병렬 | 단계의 `exec_lane` | 락 획득/해제 | `ai_gateway/vram_guard.py`, `local_llm_guard.py` |
| `core/gates` | 통과/차단 판정 통일 | 대상 경로·JSON | `gate_v1{passes,reasons,metrics}` | `quality_gate.py`(1,570줄), `anti_ai_check`, `audio_mastering`, `video_precheck`, `preflight_audio_timing`, `image_gate`, `loudness_peaks` |
| `core/events` | 모든 사건 1줄 | 사건 dict | `queue/ledger/events.jsonl` | `studio/alerts.py`, `notify.py`, `blog_auto/{alert,ledger}` |
| `collectors` | 후보 주제·상품 수집 | 소스별 설정 | `collect_item_v1` → `content_history.jsonl` | `radar*`, `longform_radar`, `ref_*`, `scripts/{coupang_fetch,sa_keywords,kostat_topics,issue_kostat_mapper}` |
| `engines/video` | 주문→mp4 | `order_v1(lane=video)` | mp4 + `scene` 리포트 | `studio/pipeline/*`, `studio/fusion/*`(Remotion), `stats_longform`, `econ_cartoon`, `cozy_lofi` |
| `engines/voice` | 대본→wav(+정렬) | tts 텍스트·화자 | wav, `voice_info.json`, **해시캐시** | `studio/pipeline/{tts,number_ko,align*}`, `tools/qwen3_tts_*`, `ai_gateway/{econ_voice,tts_numbers}` |
| `engines/three_d` | 3D 명령 | `order_v1(lane=3d)` | blend/렌더 PNG + result | `D:\tools\3d-studio\live_macro_bridge`, `scripts/three3d_*` |
| `publishers` | 게시 | `publish_v1` 요청 | `publish_v1` 결과(영상 1편=1레코드) | `youtube_uploader.py`, `uploaders/naver_clip_uploader`, `blog_auto/publish_*`, `naver_blog_poster.py`, `littly_sync` |
| `plugins` | 외부 오픈소스·도구 | `plugin_manifest_v1` | 어댑터가 core 인터페이스로 변환 | `voice_studio`(첫 사례), `ComfyUI`, `RIFE`, `yt-dlp`, `Cohere STT` 등 |
| `cli.py` | 사람·스케줄러의 단일 입구 | 서브커맨드 | 종료코드(0~5, `publish_bundle` 규약 승계) | 루트 `.bat` 110개의 기능 |

### 2-3. 의존 규칙 (테스트로 강제)

```
cli ──► publishers ─┐
cli ──► engines ────┼──► core  (core 는 sm.* 어느 것도 import 금지)
cli ──► collectors ─┘
engines/publishers/collectors ──► plugins(인터페이스만)  ※ 서로 횡단 import 금지
```
- 횡단 필요 시 `core/schema` 의 JSON 값으로 주고받는다(예: collectors 가 engines 를 직접 부르지 않고 `order_v1` 을 큐에 넣는다).
- 예외 1: `engines/video` → `engines/voice` 는 **함수 호출 금지, `voice_request` 파일 계약**(UFP 2-3 `scene_v1`)으로만.

### 2-4. 단일 데몬·큐·에러 제어 (`core/`) — 어디에 무엇이 들어가나

| UFP 항목 | 표준 위치 | 비고 |
|---|---|---|
| 큐·lease·dead_letter (2-2) | `core/queue/` | 폴더 구조·`state.json` 형식 **불변**, 래퍼만 추가 |
| 단일 데몬 (2-15) | `core/daemon/` | 서비스: worker·chat_worker·blog_auto·radar·kostat·livingpick·ref_batch·cozy 서버 |
| GPU/CPU 레인 (2-7) | `core/lanes/` | `gpu_slot()` 컨텍스트 매니저, `SHORTS_LANE_SPLIT` 플래그 |
| 게이트 (2-3③) | `core/gates/` | `register("name", fn)` 레지스트리, 주문의 `gates.pre/post` 이름으로 호출 |
| `events.jsonl` (2-5) | `core/events/` | `emit(kind, **fields)`는 **예외를 삼킨다**(본 흐름 무영향) |
| 오류·응답·지연 (2-6) | `core/events/errors.py`, `sm/llm/call.py` | `error_class`: transient/fatal/needs_login/quota |
| 재기동 (2-14) | `core/daemon/restart.py` | 종료코드 75 규약 |

---

## 3. 현행 → 표준 1:1 매핑 (기능 전수)

표기: **유지**(그대로, 위치만 인정) · **통합**(표준 위치로 흡수, 원본은 얇은 래퍼 → 호출처 0 확인 후 archive) · **archive**(`archive/` 로 `git mv`, 삭제 없음) · **확인**(주열님 확인 후 결정).

### 3-1. 수익 채널 (영상 종류)

| 현행 | 표준 위치 | 처리 |
|---|---|---|
| 제품 쇼츠 `studio/pipeline/focus_short.py` 외 | `engines/video/product_short` (프리셋·씬 정의) + 기존 `studio/pipeline` 호출 | 유지(어댑터로 감쌈) |
| 통계 롱폼·쇼츠 `stats_longform/` | `engines/video/stats` | 8절 정리 |
| 경제 카툰 `econ_cartoon/` | `engines/video/econ_cartoon` | 유지 — 신/구 세대 병존은 `make_shorts.py`와 함께 **확인**(D-6) |
| 로파이 `cozy_lofi/` | `engines/video/lofi` | 유지(자체 README 독립 운영 보존). 에피소드 파일(`forest_ep`·`rain_attic_ep`·`indoor_episode`·`short_ep` 등)은 주문서 `job` 값으로 수렴, 이동은 Phase 3 이후 |
| 블로그 `blog_auto/` | `publishers/blog` + `collectors`(keywords) + `engines/script`(draft) | **유지**(독립 완결 모듈, kill switch·circuit 보존) → 어댑터만 추가 |
| 리틀리 `littly_sync`·`livingpick_health` | `publishers/littly` | 통합(어댑터) |
| `make_shorts.py`, `vtuber_overlay.py`(루트) | `archive/legacy_root/` 후보 | **확인**(호출처 grep 전수 후) |

### 3-2. 수집

| 현행 | 표준 위치 | 처리 |
|---|---|---|
| `studio/radar.py`·`radar_batch.py`·`radar_db.py` | `collectors/sources/radar.py` | 통합 (DB는 6절) |
| `studio/longform_radar.py` | `collectors/sources/longform.py` | 통합 |
| `studio/ref_{analyze,batch,db,trends,vision}.py` | `collectors/sources/ref.py` + `engines/video` 분석부(`ref_vision`) | 통합 — 5개 중 분석·비전은 수집이 아니라 **분석** 이므로 `engines/script/analysis` 로 분리 |
| `scripts/{coupang_fetch,sa_keywords,kostat_topics,issue_kostat_mapper,paper_topic_miner(run_*.bat)}` | `collectors/sources/*` | 통합 |
| `scripts/{youtube_raw,collect_raw_and_brief,channel_to_notebooklm,news_bridge_to_html,extract_sub}` | `collectors/sources/` 또는 `engines/script` | 통합(후보) / 호출처 확인 |
| `video-analyzer/`, `reverse-video` 스킬 | `plugins/video_analyzer` | 플러그인화(이식 가능) |

### 3-3. 제작 엔진

| 현행 | 표준 위치 | 처리 |
|---|---|---|
| `studio/fusion/*`, `tools/overlay/`(node), `ai_gateway/kinetic_subs.py` | `engines/video/remotion/` | 통합 — **Remotion 실제 위치는 D-4 확인 후 확정**(UFP 5장 4번 미해결) |
| TTS: `studio/pipeline/{tts,gemini_tts,align,align_qwen}.py`, `tools/qwen3_tts_*_worker.py`(4), `ai_gateway/{econ_voice,tts_numbers,audio_mastering}.py` | `engines/voice/` | 통합. **해시캐시**(5-5)로 CLAUDE 메모리의 "배치 wav 재사용 함정" 해소 |
| 발음: `pronunciation_dict.json`·`critical_terms.json`·`phonetic_normalizer.py`·`number_ko.py`·`stats_longform/common.py` 내 사본 | `engines/voice/lexicon/` 단일 출처 | 통합 (사본 → 읽기 위임) |
| 3D: `D:\tools\3d-studio` + `scripts/three3d_*.py` 약 27개 | `engines/three_d/` (어댑터) + 설치·일회성 스크립트는 `archive/three3d_oneoff/` | 큐 어댑터 **통합**, 일회성 설치 **archive** (10절) |
| 에셋 카탈로그 2종: 3d-studio `catalog.json`, `assets/studio_kit`+`studio/asset_kit` | `engines/three_d/catalog.py` 가 `catalog://` 로 **둘 다 읽기** | 통합(읽기 뷰) — 바이블 문구 불가침 유지 |
| 이미지: `studio/pipeline/{image,image_gate,upscale,proxy}.py` | `engines/image/` | 통합 |
| 대본: `ai_gateway/{anti_ai_check,fact_check,humanize_preserve}.py`, `studio/script_naturalness.py`, `scripts/{generate_issue_script,draft_module_llm}.py` | `engines/script/` | 통합 |
| `studio/remake.py`, `D:\storygen-studio` | `plugins/storygen`(외부 앱, 파일 계약) | 확인(D-4) |

### 3-4. 발행

| 현행 | 표준 위치 | 처리 |
|---|---|---|
| `youtube_uploader.py`(루트, 1,600줄+) | `publishers/youtube.py` 가 호출 → 내부 정리는 Phase 3 | 유지(루트 파일은 래퍼로 격하 시 예약 작업 경로 주의) |
| `studio/uploaders/naver_clip_uploader.py`(1,207줄) | `publishers/clip.py` | **유지(정본)** |
| `tools/naver_clip_uploader.py`(27줄) | — | **archive**(호출처 0 확인 후) |
| `naver_blog_poster.py`(루트), `tools/naver_blog_{banner,verify,publish_1212_verify}.py` | `publishers/blog.py` 가 호출 | 정본 유지, `tools/` 3개 **archive** |
| `scripts/publish_bundle.py`(868줄) | `publishers/bundle.py` | **유지(최우선 정본)** — 종료코드 0~5·dry-run·`--approve` 승계 |
| `studio/publish_*` 9개 | `publishers/schedule.py`(+`status`) | **통합**(상세 4절) |
| `cozy_lofi/auto_upload.py` | `publishers/youtube.py` 호출부 | 유지 |
| `tools/yt_comment_cleanup.py`, `scripts/pin_retry.py` | `cli publish pin-retry / comments-cleanup` | 통합(서브커맨드) |

### 3-5. 감시·품질·협업

| 현행 | 표준 위치 | 처리 |
|---|---|---|
| `studio/queue/watchdog.py` | `core/daemon/watchdog.py` | **유지(정본)** |
| `scripts/worker_watchdog.py`(250줄) | — | **통합**: 고유 기능이 있으면 정본에 합침 → archive (5절) |
| 루트 `watchdog.py`(4줄), `register_watchdog.bat`·`unregister_watchdog.bat`·`80/81_*_watchdog_task.bat` | `cli daemon install|uninstall` | 래퍼 유지 → 후속 통합 |
| `studio/alerts.py`·`queue/notify.py`·`blog_auto/alert.py` | `core/events/` (kind 레지스트리 단일) | 통합(경보기 4→1) |
| `studio/queue/{heartbeat,status}.py` | `core/daemon/` | 유지 |
| `control_tower_mvp/` | 읽기 전용 소스로 `events.jsonl` 추가 | 유지 |
| `scripts/github_chat_worker.py`, `chat/` | `sm/intake/chat.py`(입구 어댑터) | 유지(UFP 2-2: 창구는 입구일 뿐) |
| `ai_gateway/*` | `sm/llm/` 가 감쌈 | 유지(라우터 본체), `studio/{gemini_text,fallback_coder}.py` 와 **라우팅 단일화**는 Phase 3 |
| `studio/worker.py.bak_multi`, `worker.py.bak_websearch` | `archive/bak/` | **archive** |
| `studio/mini_assistant*.py`, `82/83_mini_assistant*.bat` | `plugins/mini_assistant` | 확인(사용 여부) |

---

## 4. 중복 정리 상세 — 5대 대상

### 4-1. 워치독 (3 → 1)

| 파일 | 줄 | 실체 | 처리 |
|---|---|---|---|
| `studio/queue/watchdog.py` | 275 | 정본(1분 주기, `studio.queue.watchdog.main`) | **유지 → `core/daemon/watchdog.py`** |
| `scripts/worker_watchdog.py` | 250 | 10분 주기 별개 구현 | 정본과 **기능 diff** 후 고유 로직(예: 재시작 방식)만 정본에 이식 → `archive/watchdog/` |
| 루트 `watchdog.py` | 4 | 정본 래퍼 | **유지**(예약 작업 경로 호환), 본문 변경 없음 |
- 전제: 작업 스케줄러에 둘 다 등록돼 있는지 **주열님 PC에서 `Get-ScheduledTask` 확인**(UFP 5-5, 이 설계서는 확인 불가).
- 최종형: 감시자는 `core/daemon` 의 **단일 감독자** 1개, 위 3종은 "서비스"가 아니라 감독자 내부 함수가 된다.

### 4-2. 네이버 클립 (정본 1 + 래퍼 1)

- 실제로는 이미 정리됨(0절). `tools/naver_clip_uploader.py` 의 호출처를 `grep`(`*.bat`·`*.ps1`·`*.py`·`docs/`) 전수 확인 → 0건이면 `archive/tools/`, 있으면 호출처를 `python -m studio.uploaders.naver_clip_uploader` 로 바꾼 뒤 이동.
- `publishers/clip.py` 는 정본을 호출하고 `publish_v1` 로 결과를 감싼다. **CLAUDE.md 규칙 유지**: 로그인 풀림·2단계 인증은 재시도 없이 `needs_login`(클립은 `clip_upload_blocked`, 종료 2).

### 4-3. DB·기록장 (6 `.db` + JSONL/JSON → 1 원장 + 읽기 호환)

| 현행 | 내용 | 표준 | 처리 |
|---|---|---|---|
| `data/viral_radar.db` | 떡상 레이더 | `collectors` 소스 `radar` 의 **원본 보관**(스키마 불변) | 유지(소스별 DB는 "원재료") |
| `data/longform_radar.db` | 롱폼 레이더 | 소스 `longform` 원본 | 유지 |
| `data/ref_pipeline.db` | 참고영상 | 소스 `ref` 원본 | 유지 |
| `data/trends_archive.db` | 트렌드 아카이브 | 소스 `trends` 원본 | 유지 |
| `data/none_ref374.db`, `none_ref375.db` | 번호 박힌 실험본 추정 | — | **확인 후 `archive/data/`**(내용·참조 grep) |
| `state/publish_*.json`, `blog_auto/ledger.jsonl`, `rendered/*_upload_report.json` | 발행 결과 | **`publish_v1`** 집계(영상 1편=1레코드) | 읽기 집계기가 합쳐 `queue/publish/<video_id>.json` — 원본 쓰기 경로는 Phase 2 동안 불변 |
| (신규) `data/content_history.jsonl` | **시안·성과 통합 원장**(UFP 2-9) | 모든 수집 후보·제작·발행·성과 1줄=1사건 | 신규 추가, append-only |

핵심: **DB를 합치지 않는다.** 소스별 원본 DB는 "원재료"로 두고, 그 위에 JSONL 원장 1개와 `collect_item_v1` 공통 형식만 얹는다(위험 최소·기능 보존). 합치는 것은 "찾는 곳"이지 "저장소"가 아니다.

### 4-4. `publish_*` 9 + `publish_bundle` (10 → `publishers/` 4모듈)

| 현행 | 줄 | 하는 일(파일명·머리말 기준) | 표준 |
|---|---|---|---|
| `scripts/publish_bundle.py` | 868 | encode→유튜브→리틀리→클립→Studio 재확인, dry-run, 종료코드 | `publishers/bundle.py` **정본** |
| `studio/publish_run.py` | 254 | 실행 | `bundle.py` 가 흡수 후보 — **호출 관계 확인 선행** |
| `studio/publish_channels.py` | 188 | 채널 정의·분배 | `publishers/schedule.py` |
| `studio/publish_channels_blog.py` | 86 | 블로그 채널 | `publishers/blog.py` |
| `studio/publish_times.py` | 71 | 시각 계산 | `schedule.py` |
| `studio/publish_due.py` | 68 | 마감 판정 | `schedule.py` |
| `studio/publish_all.py` | 62 | 전체 실행 | `cli publish --all` |
| `studio/publish_status.py` | 56 | 상태 조회 | `cli publish status` (+ `publish_v1` 읽기) |
| `studio/publish_schedule.py` | 40 | 스케줄 로드 | `schedule.py` |
| `studio/publish_mini.py` | 33 | 소형 | `cli publish --mini` |
- 합계 약 770줄(studio 9개) → `schedule.py` 1개(≤150줄)로 수렴하려면 분할 필요: `schedule/{calendar,due,status}.py` 3개 × ≤150줄.
- **"호출 관계가 불명확"은 UFP 6장이 이미 인정한 미확인 항목**이다. 통합 전 `graphify query "who calls publish_run"` + `grep -rn "publish_run\|publish_all" --include=*.py --include=*.bat --include=*.ps1` 결과를 지시서에 첨부(코드 레인 첫 단계).
- 약속: `publish_bundle` 의 **종료코드 0~5 규약과 기본 dry-run, `--approve`만 실발행**은 어떤 통합에서도 바꾸지 않는다.

### 4-5. 업로드 게이트 위치

현재 `publish_allowed` 가 업로더 내부에 박혀 있음(UFP 1-1) → `core/gates` 의 `gate_v1("upload")` 로 **빼서** `publishers/base.py::approve()` 가 먼저 호출하게 한다. 업로더는 "게이트 PASS 증빙(`gate_id`)이 있을 때만 동작".

---

## 5. 모듈·코드 규격

### 5-1. 크기·구조 규칙

| 규칙 | 값 | 검사 방법 |
|---|---|---|
| 모듈(파일) 길이 | **≤150줄**(공백·주석 포함) | `tests/test_arch_rules.py` 가 `sm/**/*.py` 줄 수 검사. 예외는 `ARCH_EXEMPT.json` 에 이유와 함께 등록(기존 대형 파일 감싸기 전용) |
| 함수 길이 | ≤40줄 | 같은 테스트(AST) |
| 한 파일 한 책임 | 공개 함수 ≤7개 | AST |
| import 방향 | 2-3절 | AST import 그래프 |
| 설정·경로 | `core/paths.py`·`config/*.json` 에서만 | 문자열 `studio/.env` 등 `grep` 금지 패턴 |
| 인코딩 | UTF-8(BOM 없음) | CLAUDE.md 규칙 |
| 외부 프로세스 | `PYTHONUTF8=1`, 타임아웃 필수 | `sm/llm`·`plugins` 공통 래퍼 |

> 기존 대형 파일(`quality_gate.py` 1,570줄, `youtube_uploader.py` 1,600줄+, `naver_clip_uploader.py` 1,207줄)은 **쪼개지 않는다**. `sm/` 아래 150줄 이내 어댑터가 감싸고, 내부 분해는 Phase 3 이후 별도 지시서.

### 5-2. 입출력 스키마 (Pydantic v2, `core/schema/`)

공통 머리글(UFP 2-3)을 `Envelope` 베이스로 둔다. 모든 모델은 `model_config = ConfigDict(extra="forbid")`(fail-closed).

```python
# core/schema/base.py  (설계 예시 — 구현은 fallback_coder)
class Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_: Literal[...] = Field(alias="schema")
    id: str = Field(pattern=r"^qk_[0-9a-f]{16}$")
    created_at: AwareDatetime
    author: Author            # role, model, via
    trace: Trace              # parent_id, chat_comment_id, commit
```

| 모델 | 파일 | 핵심 필드(UFP 근거) | 기존 호환 |
|---|---|---|---|
| `OrderV1` | `order.py` | `lane`, `job`, `payload`(레인별 화이트리스트), `options`, `gates`, `approval` (2-3①) | `direct_run_v1` 을 `lane=video` 별칭으로 통과 |
| `ResultV1` | `result.py` | `status`, `outputs[]`, `gate_ids[]`, `metrics`, `error_class` | `queue/done/*.result.json` 에 필드 **추가만** |
| `GateV1` | `gate.py` | `name`, `passes`, `reasons[]`, `metrics{}`, `severity` | `check_shorts_order` 반환형 승계 |
| `PublishV1` | `publish.py` | `video_id`, `channel`, `state`(planned/dry_run/approved/published/blocked), `url`, `report_path` | 기존 `*_upload_report.json` 읽기 집계 |
| `EventV1` | `event.py` | `ts`, `kind`, `lane`, `error_class`, `dur_ms`, `refs{}` | `alerts` kind 목록 승계 |
| `CollectItemV1` | `collect.py` | `source`, `topic`, `keywords[]`, `score`, `url`, `fingerprint` (2-8) | 소스 DB 불변 |
| `PluginManifestV1` | `plugin.py` | `name`, `version`, `capabilities[]`, `entry`, `requires`, `fallback` (2-10) | — |

- JSON Schema 파일은 `docs/schemas/*.json` 에 **Pydantic 에서 자동 생성**(`cli schema export`) → 문서와 코드가 어긋나지 않음. (UFP 1-2 산출물)
- 모든 모듈 경계 함수 시그니처는 `def fn(req: XxxV1) -> YyyV1`. dict 를 그대로 받는 공개 함수 금지.

### 5-3. 테스트 계약 우선 (`tests/test_*.py`)

1. **스펙(`docs/specs/NNN_*.md`) → 테스트 → 구현** 순서. 테스트가 없으면 구현 지시서를 만들지 않는다.
2. 테스트는 **네트워크·GPU·실브라우저 불필요**(CLAUDE.md). 외부 접점은 가짜(fake) 어댑터로 대체.
3. 파일명 규칙: `tests/test_sm_<패키지>_<모듈>.py`. 한 모듈당 테스트 파일 1개.
4. 모든 신규 모듈 최소 계약 5항: ① 정상 입출력 ② 모르는 키 거부 ③ 예외가 본 흐름을 막지 않음(해당 시) ④ 플래그 OFF 시 옛 경로 ⑤ 불가침 경로 미접근.
5. 공통 아키텍처 테스트 `tests/test_arch_rules.py`: 줄 수·import 방향·`core` 의존 0·루트 `.bat` 0개(마이그레이션 중엔 `archive/` 미이동 분만 허용, 신규 `.bat` 금지)·`archive/` 이동 파일이 `bat list` 대응표에 존재.
6. 실행: 평소엔 관련 1~2개 파일만(`studio\.venv\Scripts\python.exe -m pytest tests\<파일> -q`), 공통 뼈대를 고칠 때만 전체.

### 5-4. 무료/로컬 LLM(`fallback_coder`)이 바로 구현할 수 있는 단위 분해

`draft-module-llm-limits` 메모의 한도(gemini 출력 4096토큰·ollama 8192 ctx·백틱 잘림)에 맞춘다.

| 규칙 | 값 |
|---|---|
| 지시서 1건 = 모듈 1개(≤150줄) + 테스트 1개 | 출력 토큰 한도 이내 |
| 입력 컨텍스트 | 스펙 발췌(≤120줄) + 테스트 전문 + 의존 모듈의 **시그니처만**(본문 금지) |
| 지시서 첫 줄 | `# lane: code` |
| 금지 | 기존 대형 파일 통째 수정, 파일 2개 이상 동시 신규, 커밋·push(워커가 대신) |
| 실패 처리 | 무료 체인 2회 실패 → 클로드가 **최소 패치만**(CLAUDE.md 예외 규정), 그래도 안 되면 스펙을 더 쪼갠다 |

**지시서 템플릿** (`docs/specs/NNN_coder_tasks/NN_<모듈>.md`):
```
# lane: code
목표: sm/core/events/emit.py 구현 (≤150줄)
계약: tests/test_sm_core_events_emit.py 를 모두 통과
입력 스키마: sm/core/schema/event.py::EventV1 (시그니처 아래)
금지: 기존 파일 수정, 외부 import(표준 라이브러리+pydantic 만), 경로 문자열 하드코딩
완료 기준: pytest tests/test_sm_core_events_emit.py -q 초록, 줄 수 ≤150
```
- 분해 순서 원칙: **스키마(순수 데이터) → 순수 함수 → 파일 I/O → 외부 호출 → 어댑터** 순. 앞 단계일수록 작고 테스트가 쉬워 무료 LLM 성공률이 높다.

### 5-5. 음성 해시 캐시 규격 (`engines/voice/cache.py`)

- 키 = `sha256(정규화 tts_text + 화자 + 모델 버전 + 속도·톤 파라미터)`. 값 = wav 경로 + `voice_info.json`.
- 대본이 바뀌면 키가 바뀌므로 **"voice 폴더를 비우지 않으면 옛 wav 재사용"** 함정(메모 `qwen-tts-batch-skips-existing-wav`)이 구조적으로 사라진다.
- 캐시 위치는 로컬 `D:\`(대용량, UFP 2-11 정책에 따라 TTL 정리). 캐시 적중·미스는 `events.jsonl` 에 기록.
- 테스트 계약: 같은 입력 → 같은 키 / 대본 1글자 변경 → 다른 키 / 손상된 캐시 파일 → 재생성 / 적중 시 모델 호출 0회.

### 5-6. 플러그인 규격 요약 (상세는 UFP 2-10)

- `plugins/<name>/manifest.json`(`plugin_manifest_v1`) + `adapter.py ≤150줄` + `selftest.py`. 폴더를 지우면 레지스트리가 `fallback` 으로 우회, 코어 코드 수정 0.
- 어댑터는 `core` 인터페이스(`Engine`/`Collector`/`Publisher` 프로토콜)만 구현하고 외부 도구는 **서브프로세스·파일 계약**으로만 호출(의존 충돌 격리, `tts_venv` 방식 승계).
- 첫 사례 `voice_studio`, 이후 `comfyui`·`rife`·`yt_dlp`·`cohere_stt`·`video_analyzer`·`storygen`.

---

## 6. `cli.py` — 단일 진입점

`python -m sm <sub>` (기존 `studio/cli.py` 는 `sm.cli` 로 위임하는 래퍼로 유지, UFP 2-13 승계).

| 서브커맨드 | 대체하는 `.bat`·스크립트 | 비고 |
|---|---|---|
| `daemon start|stop|restart|status|install|uninstall` | `0_start_studio`, `24/27/54~56/59`, `26`, `80/81`, `worker_loop`, `register/unregister_watchdog` | `.bat` 없이 직접 호출·작업 스케줄러/서비스 등록 |
| `queue pending|retry <id>|dead` | `check_progress`, `50~53_diag_worker*` | |
| `render <order.json>` | `1_run_pipeline`, `11_render_v2`, `9_final`, `8_redo_clips` | 제품 쇼츠 `focus_short` |
| `render --job stats|econ|lofi …` | `84_cozy_forest_ep`, `94_cozy_rain_attic_a` | |
| `collect run <source>|all` | `40_radar_batch`, `41_radar_daily`, `85_ref_batch`, `92_longform_radar`, `run_kostat_topics`, `run_issue_kostat_mapper`, `78_coupang_fetch`, `run_paper_topic_miner` | 예약 작업 대상 |
| `publish plan|dry-run|approve <video_id>` | `90/91_publish_bundle_*` | 종료코드 0~5 승계 |
| `publish status|schedule|pin-retry` | `studio/publish_*`, `scripts/pin_retry.py` | |
| `blog run|stop|dryrun|index-check` | `run_blog_auto`, `00_blog_auto_*`, `run_blog_index_check`, `run_blogger_indexing` | kill switch 보존 |
| `health` / `janitor --dry-run` | `75_power_check`, `00_inventory_refresh`, `76/77_monitor_*` | UFP 2-11·2-12 |
| `gate <name> <path>` | `tools/quality_gate_report.py` | |
| `status` / `diagnose [--last N] [--json]` | `check_progress`, `50~53_diag_worker*` | 15절 단일 진단 뷰(읽기 전용) |
| `plugin list|enable|disable|check` | — | |
| `schema export` | — | `docs/schemas/` 생성 |
| `bat list` | — | 옛 `.bat` → 서브커맨드 대응표 출력 |
| 알 수 없는 서브커맨드 | — | 종료코드 2 |

---

## 7. 루트 `.bat` 110개 전수 분류

**근거**: 파일명 전수(`ls *.bat`) + 예약 작업 설치 스크립트(`install_*.ps1`·`*_hidden.vbs`)가 참조하는 이름 grep. 예약 참조가 확인된 것은 `41_radar_daily`, `85_ref_batch`, `92_longform_radar`, `run_blog_auto`, `run_kostat_topics`, `run_livingpick_health`, `worker_loop` 7개. 단, **실제 작업 스케줄러 등록 목록은 직접 못 봤다** → 아래 "유지(예약)" 외에도 등록된 것이 있을 수 있어 이동 전 `Get-ScheduledTask` 대조가 필수.

| 분류 | 파일 | 처리 |
|---|---|---|
| **A. 시작·중지·상태(`.bat` 0개로 대체)** | `0_start_studio`, `check_progress`, `24_restart_worker`, `27_stop_worker` | `python -m sm daemon start|stop|restart|status` + 작업 스케줄러/서비스로만 처리. 새 `.bat` 을 만들지 않는다. 원본은 `archive/bat/` → 최종 삭제 |
| **B. 예약 작업 참조(임시 얇은 래퍼 → 예약 대상 교체 후 삭제)** | `41_radar_daily`, `85_ref_batch`, `92_longform_radar`, `run_blog_auto`, `run_kostat_topics`, `run_livingpick_health`, `worker_loop` | ① 임시로 본문을 `python -m sm <sub>` 1줄로 교체(경로 유지) → ② `cli daemon install` 이 작업 스케줄러 항목을 `python -m sm <sub>` 직접 호출로 재등록 → ③ 재등록 확인 후 `archive/bat/` → 최종 삭제 |
| **C. 통합(서브커맨드로 흡수 후 archive)** — 일상 기능 | `1_run_pipeline`, `7_rebuild`, `8_redo_clips`, `9_final`, `11_render_v2`, `14_all_i2v`, `15_batch_dry_run`, `16_batch_run`, `40_radar_batch`, `44_radar_smoke`, `78_coupang_fetch`, `79_channel_subs`, `84_cozy_forest_ep`, `94_cozy_rain_attic_a`, `90_publish_bundle_plan`, `91_publish_bundle_approve`, `93_longform_radar_smoke`, `00_blog_auto_dryrun`, `00_blog_auto_stop`, `00_inventory_refresh`, `run_blog_index_check`, `run_blogger_indexing`, `run_issue_kostat_mapper`, `run_paper_topic_miner`, `run_speed361_probe`, `82_mini_assistant`, `83_mini_assistant_build_exe` | `cli` 대응 서브커맨드가 생긴 뒤 이동 |
| **D. 통합(설치·등록 계열)** | `3_install_comfyui`, `4_download_models`, `5_start_comfyui`, `6_generate_assets`, `26_install_worker_task`, `42_install_radar_task`, `80_install_watchdog_task`, `81_uninstall_watchdog_task`, `86_install_ref_batch_task`, `register_watchdog`, `unregister_watchdog`, `setup`, `37_pip_ytdlp_and_test`, `18_watch_drive`, `22_watch_drive_bridge` | `cli daemon install`/`plugin enable` 로 흡수, 설치 1회성은 `archive/bat/setup/` |
| **E. archive — 단계별 push 일회성** | `2_push_git`, `10_push_video`, `12_push_code`, `13_push_phase2`, `17_push_phase3`, `18_push_retry`, `21_push_phase4`, `23_push_phase5`, `25_push_phase6`, `28_push_phase7`, `34_push_phase9`, `36_push_phase10`, `39_push_phase11`, `45_push_phase13_14`, `57_push17b`, `60_push18b`, `62_push19`, `66_push20`, `68_push21`, `70_push22`, `71_push25`, `72_push26_cleanup` | 대체: `tools/git_push_locked.py`(공통 push 락, CLAUDE.md). **이동만** |
| **F. archive — 단계별 테스트·실험 일회성** | `19_test_rife`, `20_rife_debug`, `32_phase8`, `33_phase9_test`, `35_phase10_test`, `38_phase11_test`, `41_phase12`, `43_phase13_14`, `46_phase15`, `47_phase16`, `48_phase16b`, `49_phase17`, `58_phase18`, `61_phase19_ab`, `65_phase20`, `67_phase21`, `69_phase22`, `run_test` | 대체: `tests/`·`tools/selftest_phase*`. 이동만 |
| **G. archive — 진단·긴급 조치 일회성** | `29_diag_claude`, `30_diag_claude_task`, `31_diag_cred`, `50_diag_worker`, `51_diag_worker2`, `52_diag_worker3`, `53_diag_worker4`, `diag_run`, `54_kill_old_worker`, `55_restart_via_task`, `56_admin_restart_worker`, `59_admin_restart_worker2`, `73_proc_list`, `74_kill16r`, `75_power_check`, `76_monitor_never`, `77_monitor_restore5` | `cli health`/`daemon restart` 가 대체. 이동만 |

- **합계 검증 규칙**: `tests/test_arch_rules.py` 가 위 7개 분류에 **110개 전부가 정확히 1번씩** 들어있는지(누락·중복 0) 대조한다. (작성 시 스크립트로 실측 대조해 110개 = 110개, 누락·중복 0 확인함. 이후 변동은 이 테스트가 잡는다.)
- **최종 목표(주열님 지시, 2026-12-19): 루트 `.bat` 0개.** 핵심 `start/stop` 도 남기지 않는다. 시작·중지·재기동은 전부 Python CLI(`python -m sm daemon …`) + Windows 작업 스케줄러/서비스로만 처리한다. 신규 `.bat` 생성 금지.
- **이동·삭제 절차**(UFP 3-6 승계, 2단계): ① `cli bat list` 대응표 생성 → ② 주열님 승인 → ③ `Get-ScheduledTask` 참조 전수 대조 → ④ 묶음당 `git mv` 1커밋으로 `archive/bat/` 이동(이 단계는 삭제 금지) → ⑤ 예약 참조는 작업 스케줄러 항목을 `python -m sm <sub>` 직접 호출로 재등록한 뒤 이동 → ⑥ 이동 후 대응 서브커맨드·재등록이 안정 확인되면(주열님 승인) `archive/bat/` 을 **최종 삭제**.
- 루트 기타 정리(같은 방식, 이동만): `msg*.txt`, `phase*.log`, `push*.log`, `*_task.log`, `kill16.log`, `proc_list.log`, `rife_*.log`, `diag_*.log|txt`, `p3.tar` → `archive/root_logs/`. 이미 `.gitignore` 대상인지 먼저 확인(커밋 이력에 없으면 이동 불필요, 로컬 정리만). `install_*_task.ps1`·`*_hidden.vbs` 는 예약이 참조하므로 **유지**.

---

## 8. `stats_longform` 에피소드 복제 정리

| 현행 파일군 | 상태 | 표준 |
|---|---|---|
| `longform_render.py`, `chart_animator.py`, `graph_cut_insert.py`, `layouts.py`, `script_builder.py`, `common.py`, `part_briefs.py`, `shorts_render.py` | 공용 엔진 | **유지** → `engines/video/stats/` 가 호출 |
| `shorts_issue_json.py`, `thumb_template.py` | **범용 대체재(이미 존재)** | **유지**(표준 진입) |
| `shorts_02/03.py`, `shorts_auto_{ev,fomc,tax}.py`, `shorts_issue_fomc_pre.py` | 에피소드 복제 | **통합**: 각 에피소드를 `shorts_issue_json` 주문서(`docs/examples/orders/stats_*.json`)로 치환 → **렌더 결과 동일성(프레임 해시·길이·자막)** 확인 후 `archive/stats_longform/` |
| `thumb_{02,03}.py`, `thumb_auto_{ev,fomc,jp_rates,tax}.py` | 복제 | 동일 방식(`thumb_template` + 주문서) |
| `finalize_auto_{ev,fomc,tax}.py` | 복제 | 공용 `finalize` 1개 + 에피소드 설정 JSON |
| `episodes_{01,02,03}.py`, `episodes_auto_{ev,fomc,jp_rates,tax}.py`, `curated_script_01.py`, `episodes/stats_01_wealth_gap/`, `facts/` | 에피소드 **데이터** | **유지**(콘텐츠 자산). `.py` 안의 데이터는 장기적으로 `episodes/<id>/episode.json` 으로 |
| `selftest.py`, `README.md`, `__init__.py` | 보조 | 유지 |
- 순서: 에피소드 1개씩, "치환 → 결과 비교 → 통과 시에만 archive". 한 번에 모두 이동 금지. 비교 불가(렌더 비결정)이면 **원본 유지**하고 신규 에피소드만 주문서 방식 적용.

---

## 9. `tools/`(79개)·`scripts/`(64개) 분류

| 분류 | 파일 | 처리 |
|---|---|---|
| **유지(정식 도구)** | `git_push_locked.py`(CLAUDE.md 공통 푸시 락), `qwen3_tts_{worker,batch_worker,clone_worker,voice_design_worker}.py`, `qwen3_tts_batch_worker.py`, `qwen_align_batch.py`, `overlay/`(node), `quality_gate_report.py`, `comfy_i2v.py`, `comfy_rife.py`, `cohere_stt_batch.py`, `yt_comment_cleanup.py`, `diag_claude_auth.py` | `engines/voice`·`plugins` 어댑터가 호출. 위치는 유지(경로 참조 많음) |
| **통합(정식 모듈로 흡수)** | `naver_blog_{banner,verify}.py`, `publish_blogger_once.py`, `coupang_rhythm.py`, `radar_smoke.py`, `selftest_{uploader,cta,naver_blog,upscale_chain,upscale_mock_comfy,polish}.py` | 해당 `sm` 패키지의 `selftest`/`cli` 로 |
| **archive — 단계 셀프테스트** | `selftest_phase{16,17,18,19,20,22,23,24,25,37,64}.py` | `tests/` 에 동등 계약이 있는지 확인 후 이동 |
| **archive — 음성 실험(번호·날짜 박힘)** | `voice_anchor_266`, `voice_compare_340`, `voice_compare_341b`, `voice_fix_341d`, `voice_sample_316`, `voice_tone_samples`, `ab_tts`, `announcer_audio_test`, `audio_anima_bench`, `stats03_{ko_digits,recheck,sent_check}` | 결과가 `docs/` 에 반영됐는지 확인 후 이동 |
| **archive — 영상·비주얼 실험** | `ab_i2v`, `realism_ab_test`, `visual_sample_319`, `preview_319_layouts_30s`, `studio_bg_328`, `broadcast_331_demo`, `wan22_{test,385_smoke}`, `vtuber_{analyst_ab,make_sprites,make_sprites_v2,pip_test}`, `gen_action_images`, `analyze_{short,real_short}`, `composite_overlay_test`(scripts) | 이동. 단 `vtuber_*` 는 `vtuber_overlay.py`(루트) 사용 여부 확인 |
| **archive — 일회성·오버라이드** | `override_cfg_20261203_1110.json`, `override_compress_20261203_1117.json`, `pickle_invite_fix.py`, `kindhan_curriculum.py`, `check_js_timeline.py`, `naver_probe{,_img}.py`, `naver_blog_publish_1212_verify.py`, `test_radar_live.py`, `test_remake_live.py`, `diag_cred.py` | 이동(비밀 포함 여부 점검 — 값 출력 금지) |
| **유지(API 템플릿)** | `flux_schnell_t2i_api.json`, `ltxv_i2v_api.json`, `rife_api.json` | ComfyUI 워크플로 — `plugins/comfyui/workflows/` 로 이관 후보 |
| **scripts/ — 유지/통합** | `github_chat_worker.py`, `publish_bundle.py`, `littly_sync.py`, `livingpick_health.py`, `pin_retry.py`, `asset_kit.py`, `draft_module_llm.py`, `generate_issue_script.py`, `*_sian_html.py`, `sian_to_video.py` | 정식. `cli` 서브커맨드가 호출 |
| **scripts/ — `three3d_*` 약 27개** | `three3d_live_macro{,_install}`(유지), `three3d_studio_install`, `three3d_*_fetch.py`(에셋 취득), `three3d_yeouido_*_install`(여의도 씬 설치), `three3d_smoke*`, `three3d_parc1_*`, `three3d_osm_*`, `three3d_diorama_{qc,rate}`, `yeouido_*` | **유지**: `live_macro`·`diorama_qc/rate`(검수). **통합**: `*_fetch.py` → `engines/three_d/fetch`. **archive**: 날짜·버전이 박힌 `*_install`·`*_v2`·`smoke` (`D:\tools\3d-studio` 에 이미 설치 완료된 것만, `3D_BUILDING_SPEC.md` 수치는 이동과 무관) |
| **scripts/ — 다운로드·설치 보조** | `*.bat`/`*.ps1`(`download_models`, `setup_*`, `hf_audio_anima_fetch.py`) | `plugin enable` 이 호출하는 설치 정의로 이관 |

---

## 10. 기능 보존 점검표 (하나도 버리지 않았는지)

| 기능군 | 표준 위치 | 보존 방식 |
|---|---|---|
| 수익 채널: 제품/통계/경제/로파이/블로그/리틀리/클립 | `engines/video/*`, `publishers/*` | 정본 파일 그대로 호출, 에피소드는 주문서화 |
| 수집: 레이더·롱폼·참고·쿠팡·검색광고·통계청·논문 | `collectors/sources/*` | 소스 DB 불변, 공통 `collect_item_v1` 추가 |
| 제작: Remotion·ffmpeg·오버레이·자막·효과음 | `engines/video` | 기존 `pipeline/` 호출 |
| 음성: Qwen3/edge/Gemini TTS, 정렬, 발음, LUFS | `engines/voice` | 해시캐시 추가, 발음 사전 단일 출처 |
| 3D: Blender 큐·BLOCK·카탈로그·디오라마 검수 | `engines/three_d` | `3d-studio` 별도 트랙 보존, 큐는 어댑터 |
| 업로드·발행: 유튜브·클립·블로그·리틀리·번들 | `publishers/*` | 종료코드·dry-run·`needs_login` 규약 보존 |
| 감시: 워치독·하트비트·알림·관제탑·블로그 차단기 | `core/daemon`, `core/events` | 정본 1개, 나머지 통합(고유 기능 이식 후) |
| AI 협업: 채팅방·코드 레인·`fallback_coder`·로컬 LLM·라우터 | `sm/intake`, `sm/llm` | 창구는 입구 어댑터, 규약은 UFP 3장 |
| 품질 게이트: 제작 전/후 | `core/gates` | 반환형 `gate_v1` 로 통일, 임계값은 코드에서 `config/gates.json` 로 이관(Phase 3) |

---

## 11. UFP Phase 1~3 연결 — 실행 순서표

각 줄 = 코드 레인 지시서 1건(`# lane: code`, 모듈 ≤150줄 + 테스트 1개). **번호 순서가 의존 순서**다. "UFP" 열은 UFP 4장의 해당 항목.

### Phase 1 — 관측·문서만 (기존 코드 수정 0, 위험 거의 0)

| 순서 | 만들 파일(껍데기) | 씌우는 대상(기존, 수정 안 함) | UFP | 테스트 계약 |
|---|---|---|---|---|
| S1-1 | `sm/__init__.py`, `sm/core/paths.py` | 불가침 경로 상수 | 1-1 | 경로 상수가 실제 폴더명과 일치, `.env` 값 미접근 |
| S1-2 | `sm/core/schema/{base,event}.py` | 알림 kind 목록 | 1-2 | 모르는 키 거부 |
| S1-3 | `sm/core/schema/{order,result,gate,publish,collect,plugin}.py` | `direct_run_v1`, `quality_gate` 반환형 | 1-2 | 기존 샘플 주문서가 모델에 통과 |
| S1-4 | `sm/cli.py`(`--help`, `schema export`, `bat list`) | `studio/cli.py`(위임 래퍼만) | 2-13 | 모든 `--help` 종료코드 0, 알 수 없는 서브커맨드 2 |
| S1-5 | `sm/core/events/emit.py` | `studio/alerts.py` 옆에 호출 3곳(집음·완료·dead_letter) | 1-3 | emit 예외가 본 흐름을 막지 않음 |
| S1-6 | `tests/test_arch_rules.py` | `sm/**` 전체 | — | 줄 수·import 방향·`.bat` 분류 완전성 |
| S1-7 | `control_tower_mvp/sources/events.py` | `events.jsonl` 읽기 | 1-4 | 파일 없을 때 빈 결과 |
| S1-8 | `sm/collectors/base.py`, `history.py` | `radar`·`ref_batch`·`longform_radar` 끝 한 줄 | 1-8 | 소스 DB 스키마 불변 |
| S1-9 | `sm/core/health/{disk,credentials}.py`(읽기) | `output/`, 드라이브 용량, 세션 | 1-9 | 값 미출력, 유효성만 |
| S1-11 | `sm/core/events/stage.py`, `sm/core/diag/{status,diagnose}.py` | `events.jsonl`(읽기)·`ps`·`state.json` | 15 | 15-6 테스트 계약 |
| S1-10 | 문서 정정: `CLAUDE.md`·`AGENTS.md` "정답=`queue/orders`" | — | 1-1 | 문서 diff |

완료 기준(UFP와 동일): 새 작업 1건이 `events.jsonl` 에 시작→완료로 찍히고 기존 결과·알림은 그대로.

### Phase 2 — 껍데기 씌우기·부분 통합 (어댑터, 플래그로 끌 수 있음)

| 순서 | 만들 파일 | 씌우는/합치는 대상 | UFP | 비고 |
|---|---|---|---|---|
| S2-1 | `sm/core/gates/{base,registry}.py` + `adapters.py` | `check_shorts_order`·`anti_ai_check`·`audio_mastering`·`video_precheck` → `gate_v1` | 2-1 | 호출 시그니처 유지 |
| S2-2 | `sm/publishers/{base,aggregate}.py` | `rendered/*_upload_report.json`·`ledger.jsonl`·`naver_clip_upload_report.json` **읽기 집계** | 2-2 | 역방향 쓰기 없음 |
| S2-3 | `sm/publishers/clip.py`, `blog.py`, `youtube.py`(어댑터) | 정본 업로더 3종 | 2-2 | 종료코드·`needs_login` 보존 |
| S2-4 | `sm/publishers/bundle.py` | `scripts/publish_bundle.py` 래핑 | 2-2 | 종료코드 0~5 불변 |
| S2-5 | `sm/core/queue/envelope.py` | `order_v1` 수용(별칭), `lane` 필드 | 2-3 | **워커 검증부 수정 → 테스트 선행** |
| S2-6 | `sm/core/events/errors.py`, `sm/llm/call.py` | 모델 호출 래퍼·서킷·`error_class` | 2-7(UFP) | 플래그로 끔 |
| S2-7 | `sm/core/lanes/{gpu,cpu}.py` | `vram_guard` 흡수 | 2-8 | `SHORTS_LANE_SPLIT` |
| S2-8 | `sm/collectors/{dedupe,sources/*}.py`, 21시 성과 | 레이더·ref·쿠팡·KOSTAT | 2-9 | 21시 성과 수집 위치 미확인(D-6) |
| S2-9 | `sm/engines/voice/{cache,lexicon}.py` | TTS 호출부·발음 사전 | — | 해시캐시, 사본 → 단일 출처 |
| S2-10 | `sm/plugins/{registry,loader}.py` + `plugins/voice_studio/` | `voice_studio`(첫 플러그인) | 2-10 | 끄면 원복 |
| S2-11 | `sm/engines/three_d/{queue_adapter,catalog}.py` | `live_macro_bridge/inbox`·두 카탈로그 읽기 | 2-4 | 읽기부터 |
| S2-12 | `sm/core/daemon/{supervisor,service}.py` | 워커·채팅·블로그·레이더 | 2-15 | 처음엔 `observe`(섀도) |
| S2-13 | `sm/core/daemon/restart.py` | 워커 `draining`/종료코드 75 | 2-14 | `SHORTS_SELF_RESTART=0` 기본 |
| S2-14 | `sm/cli.py` 서브커맨드 확장 | `bat list` 가 가리키는 기능들 | 2-13 | 신규 `.bat` 금지, 기존 `.bat` 0개로 |
| S2-15 | `sm/core/health/janitor.py` | 용량·세션 정책 | 2-11·2-12 | 드라이런 2회 후 실삭제 |

완료 기준: 영상 1편이 order→gate→publish 를 `video_id` 하나로 조회, 관제탑 한 화면.

### Phase 3 — 정리·단일화 (Phase 2 가 2주 이상 안정일 때만)

| 순서 | 작업 | 근거·전제 | UFP |
|---|---|---|---|
| S3-1 | `tools/naver_clip_uploader.py` 호출처 0 확인 → `archive/tools/` | 이미 27줄 래퍼 | 3-2 |
| S3-2 | `scripts/worker_watchdog.py` 고유 기능 이식 → `archive/watchdog/` | 스케줄러 대조 + 주열님 승인 | 3-3 |
| S3-3 | `studio/publish_*` 9개 → `publishers/schedule/*` 3모듈, 원본은 래퍼 → archive | 호출 관계 grep 첨부, 종료코드 보존 | 3-5 |
| S3-4 | `stats_longform` 에피소드 복제 → 주문서 치환(에피소드 1개씩) | 렌더 동일성 비교 | 3-4 |
| S3-5 | 루트 `.bat` 7분류 → `archive/bat/` 이동 후 최종 삭제(루트 0개, 대체 `start/stop` 도 만들지 않음) | 대응표 승인, 예약 참조 대조 | 3-6 |
| S3-6 | `tools/`·`scripts/three3d_*` 9절 분류대로 archive | 결과가 `docs/` 에 반영됐는지 확인 | — |
| S3-7 | `data/none_ref37*.db`·`worker.py.bak_*`·`make_shorts.py` 확인 후 archive | D-5·D-6 | — |
| S3-8 | 창구 단일화(드라이브 직접 실행 제거), `docs/orders` → `docs/examples/orders` | 드라이브 경유 직접 실행 0건 확인 | 3-1 |
| S3-9 | 셀프 리스타트 기본 ON, 게이트 임계값 `config/gates.json` 이관, 라우팅(`ai_gateway` vs `gemini_text`) 단일화 | 2주 안정 | 3-7 |

**롤백**: Phase 1·2 는 추가뿐 → 어댑터 호출 한 줄 삭제(또는 플래그 OFF)로 원복. Phase 3 는 커밋 1개=변경 1개 → `git revert`.

---

## 12. 주열님께 확인받을 결정 (구현 착수 전)

| ID | 질문 | 이 설계서의 기본값 |
|---|---|---|
| D-1 | 새 패키지 최상위 이름을 `sm/` 로 해도 되나요? (기존 `studio/core/` 와 이름 충돌 회피) | `sm/` |
| D-2 | `archive/` 를 git 에 포함할까요? (용량 큰 로그는 제외) | 코드·스크립트는 포함, 로그·tar 는 로컬만 |
| D-3 | 작업 스케줄러 등록 목록(`Get-ScheduledTask`) 출력을 받을 수 있나요? 7절 `.bat` 이동의 전제입니다. | 받기 전엔 이동 0건 |
| D-4 | Remotion 실제 위치는 `studio/fusion/remotion` 인가요 `tools/overlay` 인가요? `D:\storygen-studio` 연결 방식은? | 둘 다 `engines/video/remotion` 어댑터 후보로 표기 |
| D-5 | `data/none_ref374.db`·`375.db`, 루트 `make_shorts.py`·`vtuber_overlay.py` 사용 중인가요? | 사용 확인 전엔 이동 안 함 |
| D-6 | 21시 성과 수집은 지금 어디서 하나요? 상품 수집기가 따로 있나요? (UFP 5-6 미해결) | 신규 `content_metrics_2100` 로 가정 |
| D-7 | `econ_cartoon` 신/구 세대 중 어느 쪽이 정본인가요? | 병존 유지 |

## 13. 한계 (정직하게)

- 줄 수·파일 목록은 2026-12-19 `wc -l`/`ls` 실측. `studio/publish_*` 의 **실제 호출 순서**, `scripts/worker_watchdog.py` 와 정본의 **기능 차이**, `tools/` 각 파일의 **현재 사용 여부**는 코드를 읽지 않아 판정하지 못했다 → 모두 "호출처 grep 후 이동" 전제 조건으로 걸었다.
- 7절 `.bat` 표는 `ls` 와 스크립트로 대조해 110개 전부 1회씩임을 확인했다(9절 `tools/`·`scripts/` 표는 대조 안 함). 이후 변동은 `tests/test_arch_rules.py` 의 완전성 검사(110개 전부 1회씩)가 구현 단계에서 잡도록 계약에 넣었다.
- 작업 스케줄러·구글 드라이브(`G:\내 드라이브\shorts-queue`)·`D:\tools\3d-studio` 내부는 이번에 조회하지 않았다.
- 이 문서는 설계만이며 코드·파일 이동은 하나도 하지 않았다.

## 14. `C:` → `D:` 전체 이관 규칙 (단일 루트 `D:\`)

> 2026-12-19 `ls`·`git grep` 실측. 크기(`du`)는 시간 초과로 재지 못했다. 실제 이동 전에 반드시 측정·백업한다. 이 절은 설계만이며 파일은 하나도 옮기지 않았다.

### 14-1. 목표
- 코드·데이터·모델·캐시·프로필·가상환경이 **`D:\` 아래 한 루트(`D:\shorts-maker`와 형제 폴더)** 에만 있다.
- 코드에는 절대경로(`C:\…`·`D:\…`)를 쓰지 않는다. 경로는 **설정 1곳**에서만 읽는다(14-3).
- `C:`에는 OS·프로그램(설치형 exe)만 남긴다.

### 14-2. C: 전수 조사 → D: 매핑표
| # | 현재 C: 위치 (실측) | 종류 | D: 표준 위치 | 이전 방법·주의 |
|---|---|---|---|---|
| 1 | `C:\point-bot` (44개 항목: `config.json*`, `run_point_bot.py*`, `*.bat`, `logs`) | 포인트봇 코드·설정 | `D:\point-bot` | 복사 → 검증 → 원본은 `_old_C` 로 개명 후 7일 보관. `config.json.bak_*`·`run_point_bot.py.bak_*` 는 `D:\archive\point-bot\bak\` 로 |
| 2 | `C:\point-bot\chrome_profile`, `chrome_profile_old`, `chrome_profile_test2`, `chrome_profile_copy_failed` | 네이버 로그인 크롬 프로필 | `D:\profiles\naver\` (정본 1개). `_old/_test2/_copy_failed` 는 `D:\archive\profiles\` | **로그인 쿠키 포함 — 출력·커밋 금지.** 크롬 완전 종료 후 복사. 복사본은 새 위치에서 로그인 유지 확인 뒤에만 원본 삭제 |
| 3 | `C:\shorts-maker` (구버전: `venv`, `kits`, `bgm`, `make_shorts.py`, `output` …) | 옛 작업본 | `D:\shorts-maker`와 diff 후 **없는 파일만** `D:\archive\c_shorts-maker\` | `D:\shorts-maker` 가 정본. C: 쪽 `venv`는 옮기지 않고 폐기(재생성) |
| 4 | `C:\tools\rea-venv`, `rea-*.log` | rea-video 가상환경 | `D:\tools\rea-venv` | venv 는 복사하면 깨진다 → `D:\tools\rea-venv` 에서 **재생성**(`python -m venv` + requirements) |
| 5 | `C:\tmp\v2t`, `C:\Temp` | 임시 | `D:\tmp\` | `TEMP`·`TMP` 환경변수를 `D:\tmp` 로 지정(14-4) |
| 6 | `C:\Python314` | 파이썬 설치 | **이전 안 함**(설치형). 대신 `D:\shorts-maker\studio\.venv` 의 `home` 을 확인 | venv 가 C: 파이썬을 가리키면 `toolchain.json` 의 `python` 항목에 기록 |
| 7 | `C:\Users\ohjoo\.cache\{huggingface,torch,modelscope,gdown,hyperframes,rea-video,claude}` | 모델·캐시 | `D:\ai-cache\{hf,torch,modelscope,gdown,hyperframes,rea-video}` | `HF_HOME=D:\ai-cache\hf` 는 **이미 설정됨**. 나머지는 `TORCH_HOME`·`MODELSCOPE_CACHE` 지정. `.cache\claude` 는 Claude CLI 가 쓰므로 이전 제외 |
| 8 | `C:\Users\ohjoo\.ollama` (`ml_models`, `logs`) | Ollama 모델 | `D:\ai\ollama\models` | `OLLAMA_MODELS=D:\ai\ollama\models` 설정 후 Ollama 재시작, 기존 모델 폴더 이동 |
| 9 | `C:\Users\ohjoo\AppData\Local\{ms-playwright,pip,uv,npm-cache}` | 브라우저·패키지 캐시 | `D:\ai-cache\{playwright,pip,uv,npm}` | `PLAYWRIGHT_BROWSERS_PATH`·`PIP_CACHE_DIR`·`UV_CACHE_DIR`·`npm_config_cache` |
| 10 | `C:\Users\ohjoo\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_…` | ffmpeg 실행파일 | `D:\tools\ffmpeg\bin` | 코드의 절대경로 대신 `toolchain.json` 의 `ffmpeg` 항목 사용 |
| 11 | `C:\guacamole`, `C:\inetpub`, `C:\botty-memread_lk-main.zip` | 기타 도구·압축본 | 사용 여부 확인(D-8) 전엔 **이동 안 함**. 쓰면 `D:\tools\<이름>` | 이미 `D:\botty-memread_lk_org` 가 있어 zip 은 중복 가능성 |
| 12 | `C:\Program Files`, `C:\Windows`, `C:\ProgramData` | OS·설치형 | **이전 안 함** | 설치 경로만 `toolchain.json` 에 기록 |

D: 쪽 기존 폴더(`D:\ai`, `D:\ai-cache`, `D:\ComfyUI`, `D:\hypit-lab`, `D:\shorts-bridge`, `D:\storygen-studio`, `D:\tools`)는 그대로 쓴다. 새 폴더는 `D:\point-bot`, `D:\profiles`, `D:\tmp`, `D:\archive` 4개만 추가한다.

### 14-3. 하드코딩 경로 제거 규칙
1. 코드에 `C:\`·`D:\` 문자열을 쓰지 않는다. 경로는 `sm.core.paths`(현 `studio/core/paths.py`)의 함수로만 얻는다. 예: `paths.root()`, `paths.tool("ffmpeg")`, `paths.profile("naver")`.
2. 상대경로 기준은 **`D:\` 루트(`SM_ROOT`)** 또는 프로젝트 루트 하나뿐이다. 현재 작업 폴더(cwd) 기준 경로는 금지.
3. 문서·주석의 예시 경로(`예: C:\shorts-maker`)도 `<프로젝트 루트>` 로 바꾼다.
4. `.bat`·`.ps1` 은 `%~dp0` 로 자기 위치를 기준 삼고, 도구 경로는 `toolchain.json` 에서 읽는 한 줄 헬퍼를 호출한다.

**현재 발견된 하드코딩(실측, 우선 교체 대상)**
| 파일 | 내용 | 교체 |
|---|---|---|
| `naver_blog_poster.py:40` | `POINT_BOT_DIR` 기본값 `C:\point-bot` | `paths.profile("naver")` / `toolchain.json`의 `point_bot` |
| `scripts/publish_bundle.py:68` | 안내문에 `C:\point-bot` 문구 | 문구에서 경로 제거("네이버 프로필") |
| `scripts/product_engine_jitter.py:2` | WinGet ffmpeg 절대경로 | `paths.tool("ffmpeg")` |
| `tools/diag_claude_auth.py:66` | `C:/Users` 순회 | `Path.home().parent` |
| `make_shorts.py:6`, `studio/core/paths.py:4` | 주석 속 예시 경로 | `<프로젝트 루트>` 로 수정 |
| `tests/test_anchor_tuner.py`, `test_brief_gemini.py`, `test_three3d_394.py` | `C:` 경로 문자열 | 테스트는 `tmp_path`·`paths` 사용 |

`git grep` 은 `*.py *.json *.bat *.ps1` 만 훑었다. `.md`·`.yml`·`.txt`·작업 스케줄러 항목·바로가기(.lnk)는 아직 조사 전이다(D-9).

### 14-4. `toolchain.json` + 환경변수 표준
위치: `D:\shorts-maker\config\toolchain.json` (비밀 없음, git 포함). 지금은 이 파일이 **없다**(실측) — 신규 생성.
```json
{
  "root": "D:/",
  "paths": {
    "project":  "shorts-maker",
    "point_bot": "point-bot",
    "profiles": "profiles",
    "tmp":      "tmp",
    "ai_cache": "ai-cache",
    "ollama_models": "ai/ollama/models",
    "archive":  "archive"
  },
  "tools": {
    "ffmpeg":  "tools/ffmpeg/bin/ffmpeg.exe",
    "python":  "shorts-maker/studio/.venv/Scripts/python.exe",
    "rea_venv": "tools/rea-venv"
  },
  "env": {
    "HF_HOME": "ai-cache/hf",
    "TORCH_HOME": "ai-cache/torch",
    "MODELSCOPE_CACHE": "ai-cache/modelscope",
    "PIP_CACHE_DIR": "ai-cache/pip",
    "UV_CACHE_DIR": "ai-cache/uv",
    "npm_config_cache": "ai-cache/npm",
    "PLAYWRIGHT_BROWSERS_PATH": "ai-cache/playwright",
    "OLLAMA_MODELS": "ai/ollama/models",
    "TEMP": "tmp",
    "TMP": "tmp"
  }
}
```
- 모든 값은 `root` 기준 **상대경로**. 드라이브 문자는 `root` 한 곳에만 있다.
- 해석 순서: ① 환경변수 `SM_ROOT`(있으면 `root` 덮어씀) → ② `toolchain.json` → ③ 없으면 `paths.py` 가 프로젝트 루트의 부모를 `root` 로 추정.
- `paths.py` 는 시작 시 `env` 블록을 `os.environ.setdefault` 로 적용한다(이미 설정된 값은 존중). 사용자 환경변수는 `setx` 로 한 번 영구 등록하는 스크립트 `scripts/apply_toolchain_env.ps1` 로 제공(실행은 주열님 승인 후).
- 기존 `POINT_BOT_DIR` 같은 환경변수는 1회 호환 읽기만 하고, 쓰면 경고를 낸다.

### 14-5. 이관 순서 (되돌릴 수 있게)
1. **조사 확정**: `du` 로 14-2 의 크기 측정, 스케줄러·바로가기·`.md` 등 남은 하드코딩 조사 → D-8·D-9 답 받기.
2. **코드 먼저**: `paths.py` 확장 + `toolchain.json` + 14-3 표의 6곳 교체 + 테스트. 이때 폴더는 아직 안 옮긴다(기본값은 현 위치와 같게).
3. **복사(이동 아님)**: 14-2 의 1·2·4·7·8·9·10 을 `robocopy /E /COPY:DAT` 로 D: 에 복사하고 크기·파일 수 대조.
4. **전환**: `toolchain.json` 값을 D: 로 바꾸고 환경변수 적용 → 크롬(네이버 로그인)·ffmpeg·Ollama·HF 모델 각각 동작 확인(셀프테스트).
5. **보관**: C: 원본은 `_old_C` 로 개명 후 7일 관찰. 문제없으면 삭제(삭제는 주열님 확인 후).
- 각 단계의 실패 시 되돌리기: 2단계까지는 코드만 되돌리면 되고, 3~4단계는 `toolchain.json` 값만 원래대로 하면 즉시 복귀한다(원본이 살아 있으므로).

### 14-6. 테스트 계약 (`tests/test_arch_rules.py` 에 추가)
- `test_no_hardcoded_drive_paths`: 추적 대상 `*.py *.bat *.ps1 *.json` 에서 `[A-Za-z]:[\\/]` 패턴 0건(허용목록: `toolchain.json` 의 `root`, 테스트 픽스처).
- `test_toolchain_json_relative`: `toolchain.json` 의 `paths/tools/env` 값이 모두 상대경로이고 `..` 없음.
- `test_paths_resolve_under_root`: `paths.*()` 결과가 모두 `root` 하위.
- `test_sm_root_override`: `SM_ROOT` 를 임시 폴더로 주면 모든 경로가 그 아래로 바뀐다.
- 구현은 `fallback_coder` 가 생성한다(클로드는 계약만).

### 14-7. 주열님께 추가 확인할 결정
| # | 질문 | 기본 가정 |
|---|---|---|
| D-8 | `C:\guacamole`, `C:\inetpub`, `C:\botty-memread_lk-main.zip` 쓰나요? | 확인 전 이동 0건 |
| D-9 | 작업 스케줄러·바로가기가 `C:\point-bot` 등을 직접 가리키나요? (`Get-ScheduledTask` 출력 필요, D-3 과 같이) | 가리킨다고 보고 전환 전 재등록 계획에 포함 |
| D-10 | 네이버 프로필은 `chrome_profile` 하나만 정본으로 두고 나머지 3개는 보관해도 되나요? | 그렇다 |
| D-11 | `C:\Python314` 파이썬을 D: 에 새로 설치(포터블)할까요, 지금처럼 C: 설치 유지할까요? | C: 유지(설치형은 이전 제외) |

---

## 15. 관측·병목 진단 — 단계 타이밍 계측 + `status`/`diagnose`

> 목표: "지금 어디서 돌고, 뭐가 왜 터졌고, 어느 데몬을 다시 켜야 하고, 어디가 제일 느린지"를 **명령 1번**으로 안다. 기존 코드는 수정하지 않고 `emit()` 호출만 단계 경계에 추가한다(2-4 원칙: emit 은 예외를 삼킨다).

### 15-1. 표준 단계 6개 (고정 이름)
`collect → script → tts → render → qa_gate → publish` (이 6개 외 이름은 `stage` 에 쓸 수 없다. 세부는 `sub` 필드).
| stage | 대표 자원 | 현행 대응 |
|---|---|---|
| collect | cpu(네트워크) | radar·ref_batch·kostat |
| script | cpu(LLM API) | `script_hook`, `ai_gateway` |
| tts | gpu | Qwen TTS (`voice/`) |
| render | gpu | `focus_short`, 카툰·통계 렌더 |
| qa_gate | cpu | `ai_gateway/quality_gate.py`, 업로드 게이트 |
| publish | cpu(브라우저) | 유튜브·네이버 클립·블로그 |

### 15-2. `events.jsonl` 표준 필드 (단계 이벤트)
기존 필드(`ts,id,kind,lane,actor,from_state,to_state,ref`, UFP 2-4)에 **필드만 추가**한다(과거 줄은 그대로 읽힘).
```json
{"ts":"2026-12-19T10:00:00+09:00","kind":"stage","id":"<order_id>","run_id":"<실행 1회 uuid>",
 "stage":"render","sub":"clip_03","phase":"end","status":"ok",
 "start_ts":"...","end_ts":"...","duration_ms":84210,"wait_ms":31000,
 "resource":"gpu","gpu_mem_mb_peak":9800,"cpu_pct_avg":42,
 "attempt":1,"error_class":null,"error":null,"host":"pc1","pid":1234,"daemon":"worker"}
```
| 필드 | 뜻 |
|---|---|
| `phase` | `start` / `end` (start 만 있고 end 가 없으면 "실행 중" 또는 "비정상 종료") |
| `status` | `ok` / `fail` / `skip` / `timeout` |
| `duration_ms` | 실제 일한 시간(end−start). `phase=end` 에만 |
| `wait_ms` | **큐 대기시간** = 단계 시작 − 직전 단계 종료(첫 단계는 큐 투입→집음). 잠금(`CODE_LOCK`·GPU 슬롯) 기다린 시간 포함 |
| `resource` | `gpu` / `cpu` / `io` / `net` (한 단계 한 값; 혼합이면 지배적인 쪽) |
| `gpu_mem_mb_peak`, `cpu_pct_avg` | 선택. 못 재면 `null`(추정값 금지) |
| `error_class` | `transient`/`fatal`/`needs_login`/`quota` (2-4 규약) |
| `error` | 원인 1줄(**200자, 비밀·토큰 값 금지**) |
| `daemon` | 이 단계를 맡은 데몬 이름(15-4 재기동 대상 판정용) |

- 계측 헬퍼: `with stage_timer(order_id, "render", resource="gpu"): ...` — 진입 시 `start`, 정상/예외 종료 시 `end` 를 emit 하고 **예외는 다시 던진다**(삼키는 건 emit 쪽뿐). `wait_ms` 는 직전 `end.end_ts` 를 `run_id` 로 찾아 계산.
- 시계는 `time.monotonic()` 으로 길이를 재고 `ts` 는 벽시계로 찍는다(절전·시계 보정에 안 속음).
- 쓰기: 한 줄 JSON 추가 전용(`O_APPEND`), 한 줄 4KB 이하(원자적 추가 보장), 실패는 무시.
- 보존: 30일 롤링(`events-YYYYMM.jsonl` 월 분할 후 90일 gz). 삭제는 `janitor --dry-run` 목록 확인 후.

### 15-3. `python -m sm status` — "지금" 보기 (읽기 전용, 2초 이내)
```
[실행 중]  worker pid 1234  order qk_835a…  stage=render(clip_03) gpu  경과 4m12s  (p50 5m10s)
[대기]     큐 pending 3건 · 가장 오래 기다린 건 18m (wait p90 9m 초과 ⚠)
[데몬]     worker OK(hb 4s) · chat_worker OK · blog_auto STALE(hb 17m) · radar OFF
[재기동]   → blog_auto  (이유: heartbeat 17분 끊김, 마지막 오류 transient)
[최근 오류] 10:02 publish needs_login naver_clip  /  09:40 tts fatal 대본 비어 있음 (order qk_bc39…)
```
- "실행 중"은 `phase=start` 이면서 짝 `end` 가 없는 `run_id` + 해당 `pid` 생존 확인(`psutil`). pid 가 죽었으면 **실행 중이 아니라 "비정상 종료"** 로 표시.
- 데몬 상태 원천: `core/daemon/` 하트비트 파일 + `ps`. 기준 초과(기본 3×주기)면 STALE.

### 15-4. `python -m sm diagnose [--last N=20] [--since 24h] [--json]` — "왜" 보기
한 번에 5블록을 출력한다.
1. **현재 실행**: status 와 동일(요약 1줄).
2. **최근 오류와 원인**: 최근 N건의 `status=fail`/`timeout` 을 `error_class` 별로 묶어 `횟수·최근 시각·원인 1줄·권장 조치`.
   - `needs_login` → "로그인 필요(재시도 금지)", `quota` → "한도, 다음 모델로 우회됨/리셋 시각", `transient` → "자동 재시도 중 n/3", `fatal` → "사람 확인 필요".
3. **재기동 필요한 데몬**: 아래 규칙 중 하나면 이름을 출력(자동 재기동은 하지 않고 **명령만 제시**: `python -m sm daemon restart <이름>`).
   | 조건 | 판정 |
   |---|---|
   | 하트비트가 3×주기 이상 끊김 | STALE → 재기동 |
   | `phase=start` 후 `end` 없이 pid 사망 | 비정상 종료 → 재기동 + 해당 주문 `retry` |
   | 같은 stage 에서 `transient` 3연속 | 재기동 후에도 반복되면 fatal 승격 |
   | 데몬 코드 mtime > 데몬 시작 시각 | "코드가 바뀜" → 재기동(종료코드 75 규약) |
   | `needs_login` | 재기동 **불필요**(로그인 후 재개) — 오진 방지로 명시 |
4. **병목 TOP 3**: 최근 N건(기본 20, `--since` 우선) 완료 작업의 단계별 시간을 집계해 **전체 소요에서 차지하는 비중이 큰 구간 3개**.
   - 순위 키 = 그 구간 `duration_ms + wait_ms` 의 합(= 이 작업을 늦춘 총 시간). 단계×`sub` 단위(예: `render/clip_03`)까지 내려가되, 같은 stage 면 묶어서 1행.
   - 열: `구간 · 자원(gpu/cpu) · 건수 · p50 · p90 · 최대 · 전체 대비% · 대기/실행 비율`.
   - **유형 판정(튜닝 힌트)**:
     | 패턴 | 판정 | 튜닝 포인트 |
     |---|---|---|
     | `wait_ms` ≫ `duration_ms` | 큐/락 병목 | GPU 슬롯·`CODE_LOCK` 경합, 레인 분리(UFP 2-7) |
     | `duration_ms` p90 ≫ p50 (3배↑) | 편차 큼 | 특정 입력(긴 대본·큰 사진) 편중, 캐시 미스 확인 |
     | resource=gpu 이고 앞뒤 단계가 cpu 로 대기 | GPU 직렬화 | cpu 단계(script/qa_gate)를 GPU 단계와 겹치기 |
     | tts/render 재시도(attempt>1) 비중 큼 | 재시도 낭비 | 오류 원인 선제 필터(게이트 앞당김) |
     | 캐시 적중률 낮음(5-5 `cache_hit` 이벤트) | 캐시 효과 부족 | 해시 키 점검 |
5. **튜닝 포인트 제안**: 4번 판정에서 자동 생성한 문장 최대 3줄(예: "render 가 전체의 61%, 그중 대기 38% → GPU 경합. tts 와 render 겹침 검토"). **제안만 하고 설정을 바꾸지 않는다.**
- `--json` 은 위 5블록을 그대로 JSON 으로(관제탑·`github_chat_worker --say` 가 재사용).
- 표본 부족(완료 작업 < 5건)이면 "표본 부족, 참고만" 을 표시하고 TOP 3 는 숫자만 보여 준다.
- 자동 보정: UFP 의 `예상=p50×1.2`, `지연=p90×1.5` 임계값도 이 집계를 그대로 쓴다(집계 로직 1곳).

### 15-5. 튜닝 가능 구조 (한 곳에서 바꾼다)
- `config/observability.json`(상대경로, 14-4 규칙): `stages`(이름·resource 기본값), `heartbeat_factor`(기본 3), `slow_ratio_p90_p50`(3), `wait_dominant_ratio`(1.0), `top_n`(3), `window`(20건/24h), `retention_days`(30).
- 임계값은 코드에 숫자로 박지 않는다(테스트가 고정값 하드코딩을 검사).
- 계측 끄기: `SM_STAGE_EVENTS=0` — 기본 ON. 끄면 `status` 는 "계측 꺼짐" 표시, 다른 동작 무변경.
- 오버헤드 목표: 단계당 emit 2줄(start/end), 작업 1건 총 계측 비용 < 50ms. 초과하면 `gpu_mem_mb_peak`/`cpu_pct_avg` 샘플링을 끈다(필드 `null`).

### 15-6. 테스트 계약 (`tests/test_observability.py`)
- `test_stage_names_fixed`: `collect/script/tts/render/qa_gate/publish` 밖의 stage 는 거부.
- `test_stage_timer_emits_start_end`: 정상 종료 시 start·end 2줄, `duration_ms>=0`, 같은 `run_id`.
- `test_stage_timer_reraises`: 본문 예외는 다시 던지고 end 는 `status=fail`·`error_class` 가 찍힌다.
- `test_emit_failure_swallowed`: 로그 폴더 쓰기 불가여도 본 흐름 정상.
- `test_wait_ms_from_prev_stage`: 직전 단계 end 와 다음 start 차이가 `wait_ms`.
- `test_error_field_no_secret`: `error` 200자 컷, 토큰 패턴(`sk-`·`AIza`·`Bearer `) 마스킹.
- `test_status_running_vs_dead_pid`: start 만 있고 pid 사망이면 "비정상 종료".
- `test_diagnose_top3_ranking`: 합성 events 로 TOP 3 순서·p50/p90·비중 검증, 표본 5건 미만이면 "표본 부족".
- `test_diagnose_restart_rules`: STALE·pid 사망·transient 3연속·코드 mtime·needs_login(재기동 불필요) 5규칙.
- `test_diagnose_json_schema`: `--json` 5블록 키 고정.
- `test_status_empty_events`: 파일 없음/빈 파일에서도 종료코드 0.
- `test_thresholds_from_config`: 임계값을 config 에서 바꾸면 판정이 바뀐다.
- 구현은 `fallback_coder` 가 생성(클로드는 계약만).

### 15-7. 주열님께 확인할 결정
| # | 질문 | 기본 가정 |
|---|---|---|
| D-12 | `diagnose` 가 재기동 명령을 **제시만** 할까요, `--apply` 로 실행까지 허용할까요? | 제시만(안전) |
| D-13 | GPU 메모리 피크(`nvidia-smi` 호출)를 단계마다 재도 될까요(호출당 ~50ms)? | 켬, 느리면 끔 |
| D-14 | 이벤트 보존 30일/90일 gz 로 충분한가요? | 충분 |

---

## 16. 자율 실행 권한 (주열님 직접 지시, 2026-12-19 · 채팅방 #7859105192)

> 주열님: "권한을 좀더 높여서 코드나 권한을 더 많이 가져가라. 다 클로드나 모델들이 할 수 있으면 좋겠어."

이 절이 §12·§14·§15 의 "주열님 확인" 항목보다 우선한다(아래 컨펌 필수 3종 제외).

### 16-1. 무컨펌 자율 실행 (클로드·모델이 직접 처리)
- 로컬 `C:` → `D:` 이관(§14), 중복 파일 정리·`archive/` 이동(`git mv`), `.bat` 제거·통합
- 코드 수정(설계→`fallback_coder` 구현 원칙은 그대로), `pytest`/QA 테스트
- 데몬 재기동, Windows 작업 스케줄러 등록·복구, `diagnose --apply`(§15 D-12 기본값 "제시만"을 "실행 허용"으로 변경)
- 오류 복구, 커밋·푸시(`tools/git_push_locked.py` 락 사용)
- 단, 기능 보존 원칙은 유지: 삭제는 `git mv` 1커밋(롤백 가능)으로만 하고, 이관·정리 전후 결과를 채팅방에 남긴다.

### 16-2. 주열님 1탭 컨펌 필수 (이 3종만)
1. **외부 공개 발행** — 유튜브·블로그·리틀리 등 (업로드 게이트 PASS 후에도 발행 직전 1탭)
2. **금전·결제**
3. **계정 로그인·삭제** (로그인 풀림은 기존대로 `needs_login` 로 멈추고 재시도 없음)

### 16-3. 불변 항목 (권한 상향과 무관)
`studio/.env`·`queue/`·`chrome_*_profile/`·토큰 파일 값 출력·커밋 금지는 그대로다.

---

## 17. 3계 분리 배포 관리 — Test → QA → Production (주열님 지시 2026-12-19 · 채팅방 #7861231046)

> 주열님: "테스트베포 qa 프로덕션 배포 오픈소스툴로 관리하자"

### 17-1. 후보 비교 (0원·Windows 집 PC 1대·RTX 4070)
| 후보 | 상주 데몬 | 1탭 승격 | 1클릭 롤백 | 판정 |
|---|---|---|---|---|
| **A. `git worktree` + git 태그 + `just`** | 없음 | 채팅방 승인 후 `just promote` | `just rollback`(태그 체크아웃) | **채택(뼈대)** |
| **B. GitHub Actions self-hosted runner** | 러너 1개(서비스) | Environments 승인 | 이전 태그 재실행 | **채택(Test 자동 트리거만)** |
| C. `release-please` | 없음(Actions) | 릴리스 PR 머지 | revert PR | 보류(버전·체인지로그 필요해질 때) |
| D. Woodpecker CI / Prefect / Earthly | 서버·Docker 필요 | 가능 | 가능 | 제외(Windows 단일 PC에 과함, 렌더 GPU와 경쟁) |

주의: B 의 Environments "필수 승인자"는 비공개 저장소 무료 플랜에서 제한될 수 있다 → 승인은 **채팅방 1탭**(§16-2)으로 대체하고, Actions 는 Test 자동 실행에만 쓴다.

### 17-2. 3계 구성 (폴더 = 환경, 브랜치/태그 = 버전)
| 계 | 위치 | 기준 | 허용 작업 |
|---|---|---|---|
| Test | `D:\shorts-maker-code-lane` (기존 2차선 worktree) | `test` 브랜치 | 코드 task·pytest·셀프테스트, 렌더 금지 |
| QA | `D:\shorts-maker-qa` (worktree, 신설) | `qa` 브랜치 | 샘플 1편 렌더·`quality_gate`·업로드 드라이런(발행 금지) |
| Prod | `D:\shorts-maker` | `main` + 태그 `prod-YYYYMMDD-N` | 데몬·스케줄러·실제 발행 |

### 17-3. 승격 절차
1. **Test(자동)**: 코드 레인 커밋 → `just test`(관련 pytest + `scripts/asset_kit.py validate`) PASS → 자동으로 `qa` 에 fast-forward.
2. **QA(자동+샘플 확인)**: `just qa` = 샘플 주문서 1편 렌더 → `quality_gate` PASS → 결과 요약(길이·자막·샘플 프레임)을 채팅방에 게시. 실패 시 Prod 는 건드리지 않고 Test 로 되돌림.
3. **Prod(1탭)**: 채팅방에 승격 요청 → 주열님 승인 → `just promote` = `main` 병합 + 태그 + 데몬 재기동. 외부 공개 발행은 §16-2 대로 별도 1탭.
4. **롤백(1클릭)**: `just rollback` = 직전 `prod-*` 태그로 `git revert` 범위 복원 + 데몬 재기동. 무컨펌(§16-1 오류 복구)이며 결과만 채팅방 보고.

### 17-4. 충돌 방지
- 렌더·승격·롤백은 기존 `git_push.lock`·`CODE_LOCK` 안에서만 실행(데몬과 동시 변경 금지). `queue/`·`.env`·프로필은 환경 간 공유하지 않고 Prod 만 보유(QA 는 샘플·드라이런만).
- 초안: `docs/specs/ci_drafts/justfile`, `docs/specs/ci_drafts/test.yml` (적용 전 검토용, 아직 활성 아님).

### 17-5. 적용 순서
- Phase 1(바로): `just` 설치(`winget install Casey.Just`), Test 계 `just test` 만 활성.
- Phase 2: QA worktree 생성 + `just qa`, 샘플 주문서 지정.
- Phase 2 말: self-hosted runner 서비스 등록(선택), `just promote/rollback` 활성.

### 17-6. 용량 분리 원칙 — Git 은 가볍게 (주열님 지시 2026-12-19 · 채팅방 #7861245085)

> 주열님: "툴을 써도 됨. 깃을 이용한 배포 시 용량 문제가 될 수 있음"

**규칙 1. Git 에는 코드·설정·테스트·작은 스펙 문서만 넣는다.** 승격(`just promote`)·푸시·worktree 동기화 대상은 이것뿐이다.
Git 금지(전부 `.gitignore`): Blender 3D 에셋(`.blend`·`.fbx`·`.glb`), HDRI(`.hdr`·`.exr`), PBR 텍스처, `node_modules`, 렌더 `.mp4`/`.wav`, TTS 캐시, 모델 파일(`models_*`, `.safetensors`·`.gguf`·`.pt`), 임시 프레임.
- 1파일 5MB 초과 추가 시 `just test` 에서 실패시킨다(`git ls-files` 크기 검사, 테스트 계약 `tests/test_arch_rules.py` 에 추가).

**규칙 2. 대용량은 `D:\shared_assets\` 1벌을 3계가 공유한다(복사 금지).**
| 자산 | 위치(원본 1벌) | Test/QA/Prod 접근 |
|---|---|---|
| 3D 에셋·HDRI·텍스처 | `D:\shared_assets\3d\` | 각 worktree 의 `assets/shared` 정션(`mklink /J`) 또는 `toolchain.json` 경로 |
| BGM·효과음·폰트 | `D:\shared_assets\audio\`, `fonts\` | 동일 |
| 모델·TTS 캐시 | 기존 `models_*`·`tts_venv`(불가침, 이동 없음) | Prod 만. QA 는 읽기 전용 정션 |
| 렌더 산출물 | `shorts-queue\rendered\` | Prod 만. QA 는 샘플 1편을 `D:\shared_assets\qa_out\` 에 쓰고 승격 후 삭제 |
- 코드는 경로를 하드코딩하지 않고 `toolchain.json`/환경변수 `SM_SHARED_ASSETS` 로만 참조(§14-3). 정션 생성은 `just link-assets`(QA worktree 만들 때 1회, 무컨펌).
- 에셋은 "읽기 전용 공유"다. 쓰기는 Prod 쪽 작업자만. 에셋을 바꿀 땐 파일명에 버전(`_v2`)을 붙여 이전 태그가 깨지지 않게 한다.

**규칙 3. 에셋 버전·동기화 도구 평가 (0원·Windows 1대)**
| 도구 | 용도 | 궁합 | 판정 |
|---|---|---|---|
| 정션/심볼릭 링크 + 버전 접미사 | 단일 원본 공유 | 데몬 0, Git 과 충돌 없음 | **채택(기본)** |
| DVC (로컬 remote=`D:\dvc_store`) | 에셋 해시 버전을 Git 에 `.dvc` 포인터(수 KB)로 기록, 태그와 에셋 버전 연동 | `just promote` 에 `dvc checkout` 1줄. 롤백 시 태그 = 에셋 버전 일치 | **채택(에셋 버전 고정이 필요해질 때 Phase 2 말)** |
| rclone | 외부 디스크·클라우드로 `D:\shared_assets` 백업 | 승격 경로와 무관, 백업 전용 | 보류(백업 필요 시) |
| Syncthing | 다른 PC 와 에셋 동기 | PC 1대라 불필요, 상주 데몬 | 제외(2대 이상일 때 재검토) |
| Git LFS | Git 안에 큰 파일 | 저장소·대역폭 한도, 클론 비대화 | **제외**(주열님 원칙 위배) |

**규칙 4. 배포 도구(§17-1)와의 궁합.** `git worktree`+태그+`just` 는 에셋을 건드리지 않아 가장 가볍다. self-hosted runner 는 `D:` 에서 직접 돌아 정션을 그대로 쓰므로 에셋 업로드·다운로드가 없다(클라우드 러너는 에셋 접근 불가라 제외 유지).
**적용 순서:** Phase 1 `.gitignore` 보강 + 5MB 검사 / Phase 2 `D:\shared_assets` 정리·`just link-assets` / Phase 2 말 DVC 도입 여부 결정.
