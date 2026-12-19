# 통합 프레임워크 청사진 (UNIFIED_FRAMEWORK_PLAN)

- 작성: 2026-12-19 · 채팅방 댓글 #7858368085 접수 · **조사·설계 문서만, 코드 수정 없음**
- 조사 기준: `D:\shorts-maker` 실제 파일 + `D:\tools\3d-studio` + 기존 `SYSTEM_INVENTORY.md`(12-13)
- 한계(정직하게): Windows 작업 스케줄러·구글 드라이브(`G:\내 드라이브\shorts-queue`)는 직접 조회하지 않았다. "미확인" 표시는 증거를 못 찾았다는 뜻이다. `voice_studio`·`Remotion`·`텍스처 처리기`는 이름 그대로의 폴더가 없어, 실제 대응 파일을 아래에 적고 **(추정)** 으로 표시했다.

---

## 0. 한 줄 결론

지금 시스템은 **부품은 이미 좋은데 "문"이 3개, "기록장"이 6개, "경보기"가 4개**다. 새로 만들 것은 거의 없고, **이미 있는 `queue/` 골격(상태=폴더, `state.json`, lease, `alerts`)을 표준 척추로 승격**해서 나머지를 그 척추에 꽂으면 된다.

---

## 1장. 현행 전수 지도

### 1-1. 배포·업로드

| 기능 | 실제 파일·경로 | 역할 | 중복/단절 지점 |
|---|---|---|---|
| 유튜브 업로드 | `youtube_uploader.py`(루트, 1,600줄+), `chrome_youtube_profile/` | Playwright로 Studio 업로드·고정댓글·게이트 | 결과 리포트가 `rendered\*_upload_report.json` (채널별 제각각 형식) |
| 번들 발행 | `scripts/publish_bundle.py`(868줄) | encode→유튜브→리틀리 카드→네이버 클립→Studio 재확인. 기본 dry-run, `--approve`만 실발행. 종료코드 0~5 규약 | **가장 잘 설계된 발행기**. 종료코드·dry-run이 다른 발행기엔 없음 |
| 발행 스케줄 | `studio/publish_{schedule,times,due,run,status,channels,all,mini}.py`, `config/publish_schedule.json` | 예약 시각·마감·상태 | `publish_*` 8개 파일이 흩어짐, `publish_bundle`과 호출 관계 불명확 |
| 네이버 클립 | `studio/uploaders/naver_clip_uploader.py` **+ `tools/naver_clip_uploader.py`** | 클립+쇼핑커넥트 | **2벌 중복** (인벤토리 #7) |
| 블로그 자동화 | `blog_auto/`(run·draft·checks·images·publish_naver·publish_blogger·ledger·circuit·alert·guard) | 키워드→사실→초안→검수→발행. kill switch·circuit breaker 보유 | 알림이 `blog_auto/alert.py`(하루1회) 따로, `ledger.jsonl`·`status.json` 따로 |
| 네이버 블로그 단발 | `naver_blog_poster.py`(루트), `tools/naver_blog_{banner,verify,publish_1212_verify}.py` | 스마트에디터 발행·검증 | `blog_auto/publish_naver.py`가 이걸 감쌈 → 호출 경로 2개 |
| 구글 블로거 | `blog_auto/publish_blogger.py`, `tools/publish_blogger_once.py`, `scripts/pin_retry.py` | 블로거 발행 | 로그인 만료 시 `blogger_needs_login`으로 정지(정상 설계) |
| 리틀리 | `scripts/littly_sync.py`, `livingpick_health.py`, `chrome_littly_profile/` | 상품 링크 블록 등록·점검 | 가동 미확인 |
| 로파이 | `cozy_lofi/auto_upload.py` | 10시간 본편+쇼츠 | `youtube_uploader` 재사용(좋음) |
| 댓글 정리 | `tools/yt_comment_cleanup.py` | 중복 고정댓글 | 수동 도구 |

**공통 단절**: ① 업로드 결과가 **"영상 1편 = 레코드 1개"로 모이는 곳이 없다**(유튜브/클립/블로그/리틀리가 각자 JSON). ② 업로드 게이트(`publish_allowed`)가 업로더 안에 내장되어 모델이 바뀌면 규칙이 달라질 수 있다.

### 1-2. 콘텐츠 제작

| 기능 | 실제 파일·경로 | 역할 | 중복/단절 지점 |
|---|---|---|---|
| 제품 쇼츠 | `studio/pipeline/focus_short.py`, `real_photo.py`, `product_hooks/meta.py`, `scenes.py`, `render.py` | 주문서 JSON→실사진 포커스 쇼츠 | 정상 척추. `make_shorts.py`·`econ_cartoon/`은 구세대 병존 |
| 직행 계약 | `studio/direct_run.py` (`direct_run_v1`) | 클로드 없이 파이썬만. **화이트리스트·fail-closed** | **프레임워크 스키마의 모범**. 새 키는 상수표만 고침 |
| 통계 롱폼·쇼츠 | `stats_longform/`(`longform_render`, `shorts_issue_json`, `chart_animator`, `graph_cut_insert`) | 숫자 경제 롱폼+이슈 쇼츠 | `shorts_02/03/auto_ev/fomc/tax`, `thumb_*`, `finalize_auto_*` **에피소드마다 파일 복제** (`shorts_issue_json`이 대체 가능) |
| 경제 카툰 | `econ_cartoon/render.py --ep` | 카툰 | 신/구 병존 |
| 로파이 | `cozy_lofi/`(`voxel_attic`, `stargaze_episode`, `forest_ep` …) | 복셀·Wan2.2 I2V 루프 | 자체 README로 독립 운영 |
| Remotion/오버레이 **(추정)** | `tools/overlay/`(node), `ai_gateway/kinetic_subs.py` | 오버레이·키네틱 자막 | Remotion 전용 폴더는 못 찾음 → 위치 확정 필요 |
| StoryGen **(추정)** | `D:\storygen-studio`(backend/frontend/openspec, **별도 앱**), `studio/remake.py`(원클릭 리메이크) | 이야기형 생성 | `shorts-maker`와 **연결 계약 없음**(완전 분리) |
| 음성·TTS | `tools/qwen3_tts_{worker,batch_worker,clone_worker,voice_design_worker}.py`, `studio/pipeline/{tts,gemini_tts,number_ko,align,align_qwen}.py`, `ai_gateway/{econ_voice,tts_numbers,audio_mastering}.py`, `models_audio/` | Qwen3-TTS 앵커 음성, edge-tts 폴백, 정렬 | 실험 스크립트(`voice_compare_*`, `voice_fix_*`)가 `tools/`에 누적 |
| 발음 교정 | `studio/pipeline/pronunciation_dict.json`, `critical_terms.json`, `studio/phonetic_normalizer.py`, `studio/tools/voice_plan.py`, `studio/preflight_audio_timing.py` | 숫자·고유명사 읽기 | 사전이 `pipeline/`·`stats_longform/common.py`에 **복수 사본 위험** |
| 블렌더 3D | `D:\tools\3d-studio`: `toolchain.json`(Blender 5.2.6 핀·sha256), `live_macro_bridge/`(inbox→processing→done/failed, outbox, audit/commands.jsonl), `local_gorani/`(gorani-0.4.0), `macros/blocks`·`recipes`, `run_recipe.py`, `render_background.py`; 쪽 `scripts/three3d_*.py` 30여 개 | **JSON 명령 큐 + 등록된 BLOCK만 실행(exec 금지)** | 큐 형식은 `queue/`와 **같은 사상이나 다른 구현**. `three3d_*` 일회성 설치 스크립트 다수 |
| 에셋 카탈로그 | `D:\tools\3d-studio\assets\catalog.json`(+`.bak_v2`), `assets/{3d,hdri,materials,models,osm,_licenses}`, `live_macro_bridge/tools/build_catalog.py`; 쪽 `assets/studio_kit/`, `studio/asset_kit/`, `scripts/asset_kit.py` | CC0 에셋 + 캐릭터·세트·소품 바이블 | **카탈로그 2종**(3D용 vs 쇼츠 asset_kit) 서로 모름 |
| 텍스처 처리기 **(추정)** | `assets/materials`, `scripts/three3d_facade_fetch.py`, `studio/pipeline/{upscale,image,image_gate,proxy}.py`, `tools/selftest_upscale_chain.py` | 텍스처/이미지 업스케일·게이트 | 전용 "텍스처 처리기" 모듈 없음 → 입출력 규격 부재 |
| 트렌드/상품 검색 | `studio/radar{,_batch,_db}.py`, `studio/longform_radar.py`, `data/viral_radar.db`·`longform_radar.db`, `studio/ref_{analyze,batch,db,trends,vision}.py`, `scripts/coupang_fetch`, `sa_keywords.py`, `kostat_topics.py`, `issue_kostat_mapper.py` | 떡상 레이더(매일 03:30), 참고영상 DB, 쿠팡·검색광고·통계청 | **DB 5개**(`viral_radar`·`longform_radar`·`ref_pipeline`·`trends_archive`·`none_ref*`), 후보 주제가 공통 형식 없이 각자 저장 |
| 대본·검수 | `ai_gateway/{anti_ai_check,fact_check,humanize_preserve}.py`, `studio/script_naturalness.py`, `scripts/{generate_issue_script,draft_module_llm}.py` | 대본 생성·AI티 검수 | 규칙 문서 4종(BRAND·STANDARDS·HUMANIZER·HUMANIZE_KR)은 **좋은 단일 기준** |
| 모델 라우팅 | `ai_gateway/{router,registry,server,bench,vram_guard,local_llm_guard}.py`, `routing_config.json`, `studio/{gemini_text,fallback_coder}.py` | 역할별 모델 선택, 무료 5단 체인 | 라우터(`ai_gateway`)와 체인(`gemini_text`)이 **두 군데** |

### 1-3. 작업 지시·협업·기록

**작업 지시 창구가 실제로 몇 개인가 (핵심 발견)**

| # | 창구 | 위치 | 누가 쓰나 | 문제 |
|---|---|---|---|---|
| A | 채팅방 | GitHub `issues/1` (`chat/room.json`, `scripts/github_chat_worker.py`, 25초 폴링) | 주열님(폰)·금떵이·집 PC 클로드 | 접두어(`[클로드]`·`[작업]`)가 사실상 라우팅 규약인데 문서화는 454번 보고서뿐 |
| B | git 단일 큐 | `queue/orders/` (+`processing/done/dead_letter/archived`, `state.json`) | 워커(`studio/worker.py`, 60초 pull) | **공식 원본(#190)**. `[작업]`은 `claude_task_chat_<댓글id>.txt`로 여기에 떨어짐 |
| C | 드라이브 브리지 | `G:\내 드라이브\shorts-queue\orders\*.json`·루트 `claude_task_*.txt` (`studio/worker.py`의 `CAND_NAMES=("shorts-queue",)`) | 대용량 전달·옛 흐름 | **읽기만 해서 B로 가져옴**. 그러나 `CLAUDE.md`·`AGENTS.md`는 아직 "주문서는 `shorts-queue\orders\`"라고 안내 → **문서와 현실 불일치** |
| D | 예시·샘플 주문서 | `docs/orders/*.json`, `docs/direct-run`, `docs/clip_specs` | 사람이 참조 | 실행 대상 아님인데 같은 이름 규칙이라 혼동 |
| E | 코드 레인 | 파일명 `_code_`/`code_only` 또는 첫 줄 `# lane: code` → `D:\shorts-maker-code-lane` worktree + `CODE_LOCK` | 코딩 지시 | 규칙이 **파일명·첫 줄 관례**로만 존재 |
| F | 직행 | `direct_run_*.json` (`direct_run_v1`) | 영상 제작 | 스키마 있음(좋음) |
| G | 3D 큐 | `D:\tools\3d-studio\live_macro_bridge\inbox\` | 3D 매크로 | **별도 큐**, 알림·상태 공유 없음 |

**모델별 논의 공간과 기록 구조 (현재)**

| 모델/주체 | 논의·산출 위치 | 비고 |
|---|---|---|
| 주열님 | GitHub `issues/1` 댓글(폰) | 공개 리포 → 비밀 금지 |
| 금떵이 | 같은 계정으로 `[금떵이]` 머리말 댓글 | 별도 계정이 아님 → 작성자만으로 구분 불가 |
| 집 PC 클로드 | `claude -p` 워커 실행, 지시서 `queue/orders`, 결과 `done/<이름>.result.json`, 보고서 `docs/reports/NNN_*.md` | 이력 `docs/CLAUDE_HISTORY.md` |
| 로컬 LLM(ollama qwen3:14b) | 채팅방 기본 응답, `local_llm_guard` 샌드박스(`work/llm_sandbox`, `patch.diff`만) | 읽기 전용 |
| 무료 체인(gemini→groq→openrouter→nvidia→ollama) | `studio/fallback_coder.py`(커밋·push 안 함, diff 보고만) | CLAUDE.md의 "구현은 이쪽" 원칙 |
| 버드·뮤즈 | **저장소에서 이름이 확인되는 구현 없음** (`grep` 결과 코드·설정 0건) | 역할만 규약(3장)에서 정의 필요 |
| 기록 | `queue/state.json`, `queue/done/*.result.json`, `chat/.state.json`·`worker.log`(gitignore), `docs/reports/`, `docs/specs/NNN_coder_tasks/`, 커밋 메시지(`[queue]`·`[ALERT:kind]`) | **대화 원문의 영구 저장소 없음**(이슈 댓글은 GitHub에만 존재, 로컬 미러 없음) |

### 1-4. 감시·품질

| 기능 | 실제 파일 | 역할 | 중복/단절 |
|---|---|---|---|
| 하트비트 | `studio/queue/heartbeat.py` → `output/worker/heartbeat.json` (`queue_heartbeat_v1`) | 워커 생사 | 3D 워커·채팅 워커·블로그 워커는 **하트비트 없음** |
| 워치독 3종 | `studio/queue/watchdog.py`(1분), `scripts/worker_watchdog.py`(10분), 루트 `watchdog.py`(4줄) | 워커 정지 감시·재시작 | **역할 겹침**, 1분짜리 등록 여부 미확인 |
| 텔레그램 | `studio/queue/notify.py` (3종: worker_down/queue_stall/dead_letter) | 알림 | 토큰 위치 확인 필요(`env→studio/.env→config/telegram.json`) |
| 실패 신호 | `studio/alerts.py` → `queue/alerts/{latest.json,history.jsonl}` (`kind`: dead_letter·qc_failed·upload_failed·pin_fail·review_failed·fact_check_failed·publish_failed·llm_unavailable·needs_login·blogger_needs_setup·other) | 마지막 실패 1건·커밋 태그 `[ALERT:kind]` | **가장 버스에 가까운 부품**. 단 텔레그램(notify)과 연결 안 됨 |
| 상태 합본 | `studio/queue/status.py` → `output/worker/status.json` | heartbeat+큐+워치독+알림 | 업로드·발행 결과 미포함 |
| 관제탑 | `control_tower_mvp/`(collector·rules R-01…R-11·streamlit 8501·sources 7개) | 읽기 전용 신호등 | 블로그·3D·채팅 소스 없음 |
| 블로그 자체 감시 | `blog_auto/{alert,circuit,guard}.py`, kill switch `00_blog_auto_stop.bat` | 하루1회 알림·차단기 | 독자 체계 |
| 제작 전 게이트 | `ai_gateway/quality_gate.py`(1,570줄, `check_shorts_order`→`{passes,reasons,metrics}`): 첫 컷 1.5초·평균 컷 1.8초·손 금지·1편1개념·3초 훅·정지 4초 | 렌더 전 1차 필터 | **반환형이 표준에 가까움** |
| 제작 후 게이트 | `quality_gate`(4프레임+STT), `voice_precheck`, `video_precheck`, `studio/preflight_audio_timing.py`, `ai_gateway/{audio_mastering,audio_anima_audit,stt_suspects,cohere_stt}.py`, `studio/pipeline/{loudness_peaks,image_gate}.py` | 길이·자막·발음·LUFS·해상도 | 항목마다 **통과 기준이 코드에 박혀** 있고 결과 형식이 제각각. LUFS·해상도는 `audio_mastering`/`ffmpeg`에 분산 |
| 테스트 | `tests/`(110+), `tools/selftest_phase*.py` 20여 개 | 단위 검증 | 정상 |

### 1-5. 한눈에 보는 "단절 7선"

1. 문(창구) 3개+: 채팅(A)·git 큐(B)·드라이브(C)·3D 큐(G) — 문서는 C를 아직 정답처럼 안내
2. 기록장 6개: `queue/state.json`, `rendered/*_report.json`, `blog_auto/ledger.jsonl`, `output/naver_*`, `output/worker/status.json`, `docs/reports/*.md` — **영상 1편 단위 통합 레코드 없음**
3. 경보기 4개: `notify`(텔레그램)·`alerts`(git 태그)·`blog_auto/alert`·`control_tower` — 서로 안 읽음
4. 스키마가 있는 곳은 `direct_run_v1`·`queue_state_v1`·`queue_heartbeat_v1`·3D 명령뿐, **`order`·`scene`·`publish`·`gate`는 주문서 JSON 관례만 존재**
5. 카탈로그·DB 중복: 에셋 2종, 레이더·참조 DB 5개, 발음 사전 복수
6. 같은 일을 하는 파일 2벌: 네이버 클립 업로더, 워치독 3종, 구/신 파이프라인
7. 대화 기록: 이슈 댓글은 GitHub에만, 모델별 논의방·결정 로그 없음

---

## 2장. 통합 프레임워크 구조

### 2-1. 원칙 (기존 것을 버리지 않는다)

- **새로 짓지 않고 승격한다**: 척추 = `queue/`(상태=폴더, `state.json`, lease, 지수 재시도, dead_letter) + `direct_run`의 fail-closed 화이트리스트 + `publish_bundle`의 dry-run/`--approve`/종료코드 + `quality_gate`의 `{passes,reasons,metrics}`.
- **모든 모델은 같은 봉투(envelope)로 말한다**: 사람 말은 채팅, 기계 말은 JSON. 둘은 1:1 변환.
- **읽기 쉬운 폴더, 얇은 어댑터**: 기존 스크립트는 그대로 두고 어댑터(≤100줄)가 스키마↔기존 CLI를 잇는다.

### 2-2. 단일 작업 창구 (Single Intake)

```
 [폰/채팅 issues/1] ─┐
 [금떵이]            ├─►  intake(정규화·검증)  ─►  queue/orders/<id>.json  ─► 워커 ─► 레인 라우팅
 [G: 드라이브 브리지]─┤        ▲ 유일한 입구                                    ├ video lane   (direct_run)
 [3D live inbox]    ─┘        │                                               ├ code lane    (worktree)
                          규칙: 봉투 스키마 + 멱등키 qk_<sha1>                   ├ 3d lane      (live_macro inbox 어댑터)
                                                                                └ publish lane (publish_bundle)
```

**결정 사항**
1. **정답 창구 = `queue/orders/` 하나.** 채팅(A)·드라이브(C)는 *입구 어댑터*일 뿐 직접 실행 금지. 이미 `[작업]`→`claude_task_chat_*.txt`, 드라이브→읽어서 가져오기가 그 구조라 **추가 개발 거의 없음**.
2. `shorts-queue\orders\`는 **"대용량 첨부 전달 전용 우편함"**으로 명칭 격하. `CLAUDE.md`·`AGENTS.md`의 "주문서는 shorts-queue\orders" 문구를 `queue/orders`로 정정(Phase 1).
3. `docs/orders/`는 `docs/examples/orders/`로 의미 분리(실행 대상 아님 명시). 실제 이동은 Phase 3, Phase 1에서는 README 한 줄.
4. 3D 큐(G)는 자체 `inbox`를 유지하되, **큐 항목 하나(`lane:"3d"`)가 inbox 파일을 생성하고 outbox를 `result.json`으로 되가져오는 어댑터**로 연결(양쪽 모두 `id`로 멱등).

### 2-3. 공통 API / JSON 스키마 4종

모든 문서는 공통 머리글을 가진다.

```json
{ "schema": "<이름>_v1", "id": "qk_<16hex>", "created_at": "ISO8601+09:00",
  "author": {"role":"owner|claude|geumddungi|free_llm|bird|muse|worker","model":"…","via":"chat|file|api"},
  "trace": {"parent_id":null,"chat_comment_id":null,"commit":null} }
```

**① `order_v1` — 무엇을 만들/할 것인가**
```json
{ "schema":"order_v1", "lane":"video|code|3d|publish|research",
  "job":"product_short|issue_short|longform|blog_post|asset_build|…",
  "payload":{ },                         // 레인별 화이트리스트(direct_run 방식, 모르는 키 거부)
  "options":{"dry_run":false,"no_upload":false,"reuse":false},
  "gates":{"pre":["quality_gate.order"],"post":["qc.video","qc.audio"]},
  "approval":{"required":true,"granted_by":null} }
```
- `direct_run_v1`은 `order_v1`의 `lane:"video"` 특수형으로 **하위 호환 유지**(별칭 처리, 기존 파일 수정 없음).
- 코드 레인은 지금의 `# lane: code` 첫 줄 관례를 `lane:"code"`로 정식화(첫 줄 관례도 계속 인식).

**② `scene_v1` — 영상·3D의 최소 단위**
```json
{ "schema":"scene_v1", "scene_id":"s03", "t_start":0.0, "dur":1.4,
  "kind":"photo|cartoon|chart|3d|before_after|i2v|overlay",
  "assets":[{"ref":"catalog://3d/yeouido/building_a","license":"CC0"}],
  "narration":{"text":"…","tts_text":"이만 삼천팔백 원","voice":"anchor_v1"},
  "caption":{"lines":["…"],"max_chars":16,"max_cps":12},
  "fx":{"sfx":[],"zoom":"in"}, "constraints":{"no_hand_closeup":true} }
```
- 현재 `studio/core/schema.json`·`timeline.py`가 사실상 이 위치. **새 스키마를 만들기보다 이 파일을 확장하는 것을 1순위로 검토**(Phase 2 첫 작업).
- `catalog://` 단일 URI 도입: `D:\tools\3d-studio\assets\catalog.json`과 `assets/studio_kit/`를 같은 해석기로 조회(읽기 전용 통합 뷰, 원본 이동 없음).

**③ `publish_v1` — 영상 1편 = 레코드 1개 (통합 기록의 핵심)**
```json
{ "schema":"publish_v1", "video_id":"ls_028", "src":{"mp4":"…","meta":"…","order_id":"qk_…"},
  "channels":{
    "youtube":{"state":"planned|published|failed|needs_login","url":null,"pinned_comment":true,"playlist":"…","ai_label":true},
    "naver_clip":{"state":"…"}, "littly":{"state":"…"}, "naver_blog":{"state":"…"}, "blogger":{"state":"…"}},
  "gate":{"result_ref":"gate_v1:…","passed":true},
  "exit_code":0 }
```
- 종료코드는 `publish_bundle` 규약 그대로 표준화: **0 완료/계획 · 1 실패 · 2 로그인 필요 · 3 계획 오류 · 4 일부 실패 · 5 2단계 인증/캡차**.
- 위치: `queue/publish/<video_id>.json` (git 추적, 대용량 제외). 기존 `*_upload_report.json`·`ledger.jsonl`은 **그대로 두고 어댑터가 읽어 이 레코드를 채움**(원본은 건드리지 않음).

**④ `gate_v1` — 품질 판정의 공통 반환형**
```json
{ "schema":"gate_v1", "gate":"qc.audio", "target":"out/xxx_final.mp4",
  "passes":true, "severity":"block|warn", "reasons":[], "metrics":{"lufs":-14.1,"dur_sec":28.4},
  "thresholds_ref":"STANDARDS.md#…", "checked_at":"…", "tool":"ai_gateway.audio_mastering@sha" }
```
| 게이트 | 현재 구현(재사용) | 표준 지표 |
|---|---|---|
| `order.rhythm` | `quality_gate.check_shorts_order` | 첫 컷≤1.5s, 평균≤1.8s, 정지≤4.0s |
| `order.content` | 같은 모듈 | 1편1개념, 3초 훅, 손 금지 |
| `script.ai_tell` | `anti_ai_check`·`humanize_preserve`·`fact_check` | 번역투·영어혼입·CTA |
| `caption` | `kinetic_subs`·자막 규칙 | ≤16자/줄, ≤12자/초, 줄끝 마침표 없음 |
| `voice.pronounce` | `number_ko`·`pronunciation_dict`·`stt_suspects` | tts_text 변환·STT 대조 |
| `qc.audio` | `audio_mastering`·`loudness_peaks` | LUFS 목표·피크 |
| `qc.video` | `quality_gate`(4프레임)·`video_precheck` | 해상도·길이·프레임 |
- **원칙: 임계값은 코드가 아니라 `STANDARDS.md`를 단일 원본으로 두고, 코드는 `thresholds_ref`로 참조.** 이번 단계는 수치를 옮기지 않고 *반환형만* 맞춘다.

### 2-4. 공용 상태·대화 로그 저장소

기존 폴더를 쓰되 **한 곳에 인덱스**만 만든다.

```
queue/                      (git 추적, 이미 존재)
 ├ orders/ processing/ done/ dead_letter/ archived/ state.json   ← 작업 상태(변경 없음)
 ├ alerts/ {latest.json, history.jsonl}                          ← 경보(변경 없음)
 ├ publish/<video_id>.json                                        ← 신규: publish_v1
 ├ gates/<video_id>/<gate>.json                                   ← 신규: gate_v1
 └ ledger/ events.jsonl                                           ← 신규: 추가 전용 이벤트 로그
chat/                       (현재 .state.json·worker.log 는 gitignore)
 └ log/YYYY-MM/<comment_id>.md                                    ← 신규: 채팅 원문 미러(비밀 마스킹 후 커밋 여부는 주열님 결정)
docs/reports/NNN_*.md       ← 사람이 읽는 완료 보고(기존 유지, 3줄 요약 규칙 유지)
```
- **`events.jsonl` (추가 전용)**: 한 줄 = `{ts, id, kind, lane, actor, from_state, to_state, ref}`. 큐 전이·게이트 결과·발행·경보·채팅 접수가 모두 한 줄씩. 관제탑은 이 파일 하나만 읽으면 된다.
- 채팅은 이슈에만 있고 로컬에 없다 → **로컬 미러(읽기 전용)**를 두어 "모델과 나눈 대화·진행내역"을 검색·인용 가능하게 한다. 공개 리포이므로 **미러를 커밋할지는 보안상 주열님 결정**(기본: gitignore, 로컬만).
- 3D의 `audit/commands.jsonl`·`session.json`은 원본 유지, `events.jsonl`에는 요약 1줄만 이중 기록.

### 2-5. 통합 오류 감시 버스

```
 생산자(워커·blog_auto·업로더·3D·채팅워커·게이트)
        │  emit(kind, subject, reason, report_path, severity)    ← studio/alerts.py 의 기존 시그니처 재사용
        ▼
   queue/ledger/events.jsonl  +  queue/alerts/latest.json (기존)
        │
        ├─► notify(텔레그램)  : severity=block 만, 같은 원인 60분 1회 (기존 규칙)
        ├─► control_tower     : events.jsonl 읽기 소스 1개 추가
        └─► status.json       : publish·gate 요약 필드 추가
```
- **kind 어휘 통일**: 기존 11종(`dead_letter, qc_failed, upload_failed, pin_fail, review_failed, fact_check_failed, publish_failed, llm_unavailable, needs_login, blogger_needs_setup, other`) + 신규 `worker_down, queue_stall, gate_failed, 3d_failed, chat_error, task_slow, queue_backlog`(후자 2종은 2-6). **기존 kind는 이름 변경 금지**(관제탑 R-규칙 호환).
- **하트비트 일반화**: `queue_heartbeat_v1`을 `heartbeat_v1{service,pid,at}`로 확장해 채팅 워커·3D 워커·블로그도 같은 파일 규약 사용. 워치독 3종은 **`studio/queue/watchdog.py` 하나로 정본화**, 나머지 2개는 Phase 3에서 폐기 후보(삭제는 별도 승인).
- **절대 규칙(기존 계승)**: 로그인 풀림·2단계 인증은 재시도 없이 `needs_login`(종료코드 2/5)으로 종료. 알림 본문에 토큰·키 출력 금지.

### 2-6. 제어 규격 3종 (필수) — 오류·응답·지연

> 수치는 **현재 코드 값**(`studio/queue/model.py` `MAX_ATTEMPTS=3`, `watchdog.py` `BACKOFF_MIN=(1,2,5)`·`STALL_MIN=30`)을 기준선으로 삼고, 새 값은 "제안"으로 표시한다. 임계값 원본은 `STANDARDS.md`, 코드는 설정 참조만 한다(2-3 `gate_v1` 원칙 동일).

#### A. 오류 컨트롤 (`control.error_v1`)

**A-1. 작업별 재시도 상한 (lane별)**

| lane | 최대 시도 | 대기(분) | 소진 시 |
|---|---|---|---|
| video / code / research | 3 (현행) | 1→2→5 (현행) | `dead_letter` + alert `dead_letter` |
| publish | **1** (재시도 금지, 중복 발행 방지) | — | `failed` + alert `publish_failed` |
| 3d | 2 (제안) | 2→5 | `dead_letter` + alert `3d_failed` |
| 채팅 접수 | 3 | 1→2→5 | `chat_error` |

- 시도 횟수는 `state.json`의 `attempts`에 이미 있다. 상한은 `order_v1.options.max_attempts`로 **낮추기만** 허용(올리기 금지).

**A-2. 치명 오류 즉시 중단 (Dead-letter 직행, 재시도 0회)**
- 대상: `needs_login`(종료 2)·2단계 인증/캡차(종료 5), 계획 오류(종료 3), 화이트리스트 위반·스키마 검증 실패, 비밀 파일 접근 시도, 게이트 `severity=block` FAIL, 디스크 부족, 잘못된 입력 경로.
- 동작: 즉시 중단 → `dead_letter/` 이동 → `events.jsonl` 기록 → alert 1회. **게이트 FAIL은 어떤 모델도 우회 금지**(3-3 계승).
- 재시도 허용(일시 오류): 네트워크 단절, 429/5xx, 타임아웃, 락 경합(`git_push.lock`), lease 만료. 이것만 A-1 횟수로 재시도.
- 오류 분류 필드: `error_class: "fatal" | "transient" | "needs_human"`. 분류 불가 시 **fatal 아님·transient로 1회만** 재시도 후 `needs_human`.

**A-3. 무료 LLM 체인·엔진 자동 폴백 + 서킷 브레이커**
- 폴백 순서(기존 `fallback_coder`): `gemini → groq → openrouter → nvidia → ollama`. 한 호출이 실패(타임아웃·429·5xx·응답 검증 실패)하면 **같은 작업 안에서** 다음 단계로 즉시 넘긴다(작업 시도 횟수는 소모하지 않음, 체인 전체 소진 시 1회로 계산).
- 영상 엔진도 동일 구조: 주 엔진 실패 → 지정된 대체 엔진(예: TTS·렌더 엔진 목록은 `docs/CLAUDE_DETAIL.md` 기준) → 전부 실패 시 `llm_unavailable`/`other` alert.
- **서킷 브레이커** (공급자·엔진별, `queue/ledger/circuit.json` 신규):

| 상태 | 조건 | 동작 |
|---|---|---|
| CLOSED | 정상 | 호출 허용 |
| OPEN | 최근 10분 내 **연속 3회 실패** 또는 실패율 ≥50%(최소 6호출) | **즉시 건너뜀**(호출 안 함) 10분 |
| HALF-OPEN | OPEN 10분 경과 | **시험 호출 1건**만 허용, 성공 시 CLOSED, 실패 시 OPEN 재연장(×2, 상한 60분) |

- 429는 `Retry-After` 우선, 없으면 해당 공급자 OPEN. 체인 **전부 OPEN**이면 큐 소비 일시정지 + alert `llm_unavailable`(block).
- 상태 변화(CLOSED↔OPEN)는 `events.jsonl`에 `kind=circuit`으로 1줄 기록.

#### B. 모델 응답 제어 (`control.model_call_v1`)

**B-1. 호출별 타임아웃 상한 — 무한 대기 금지**
- **모든** 모델·외부 호출은 타임아웃 필수. 값 없으면 호출 거부(코드에서 기본값 강제).

| 호출 종류 | 연결 | 전체 상한 | 비고 |
|---|---|---|---|
| 클라우드 LLM(텍스트) | 10s | **60s** | 체인 단계당. 체인 전체 합계 ≤ 180s |
| 무료 체인 코딩(`fallback_coder`) | 10s | **120s**/단계 | 큰 diff 허용 |
| 로컬 LLM(ollama) | 5s | **120s** (`local_llm_guard` `max_seconds` 재사용) | 초과 시 `stop("timeout")` 기존 동작 유지 |
| STT·TTS·이미지/영상 생성 | 10s | 작업별 상한(예: STT 900s 현행) | 값은 `STANDARDS.md` 원본 |
| `claude -p` 워커 서브프로세스 | — | 턴 상한(`CLAUDE_MAX_TURNS`=50, light 15) + **벽시계 상한 제안 40분**(light 10분) | 초과 시 프로세스 트리 강제 종료 |
| 알림·HTTP 보조 | 3s | 10s (현행) | |

- 타임아웃 = `transient` 오류 → A-3 폴백·서킷 집계 대상. 강제 종료 시 자식 프로세스까지 정리하고 lease 반납.

**B-2. 응답 검증 — 빈 응답·형식 불일치는 즉시 차단**
- 모델 출력은 **검증 통과 전에는 다음 단계로 넘기지 않는다.** 검증 순서:
  1. **비어 있음**: `strip()` 후 길이 0, 또는 `null`/`"none"`/사과문만 → 차단.
  2. **형식**: JSON이면 파싱 + 스키마(`order_v1`·`scene_v1`·`result_v1` 등) 검증, 코드면 구문 검사(`py_compile`), 대본이면 길이·언어(영어 혼입)·`anti_ai_check`.
  3. **잘림**: 백틱 닫힘 불일치, JSON 중간 끊김, `finish_reason=length` → 차단(메모리 `draft-module-llm-limits` 사례: gemini 4096토큰·ollama 8192 ctx).
  4. **범위**: 스펙 밖 파일 수정, 비밀 경로 언급, 금지 키 → 차단.
- 차단 시: 같은 공급자 **재질의 0~1회**(형식 교정 프롬프트) → 여전히 실패면 해당 호출을 실패로 기록(서킷 집계) 후 다음 폴백. 검증 실패 원문은 `queue/gates/<id>/response_check.json`(`gate_v1`, `gate:"model.response"`)에 저장(비밀 마스킹).
- 반환형은 `gate_v1` 그대로: `{passes, severity:"block", reasons:["empty"|"schema"|"truncated"|"scope"], metrics:{chars, latency_ms, provider}}`.

#### C. 지연·큐 적체 감시 (`control.latency_v1`)

**C-1. 작업별 예상 소요 시간(ETA) 초과 = 지연**

| lane / job | 예상(기준) | 경고(×1.5) | 지연 알림(×2) | 강제 점검 |
|---|---|---|---|---|
| code(지시서) | 15분 | 22분 | 30분 | 40분(B-1 벽시계) |
| product_short·issue_short | 20분 | 30분 | 40분 | 60분 |
| longform | 60분 | 90분 | 120분 | 180분 |
| publish | 10분 | 15분 | 20분 | 30분 |
| 3d | 20분 | 30분 | 40분 | 60분 |

- 위 값은 **제안 초기값**. Phase 1에서 `events.jsonl`의 실제 소요 중앙값(p50)·p90을 7일 수집해 `예상=p50×1.2`, `지연=p90×1.5`로 **자동 보정**한다.
- 측정 기준: `processing` 진입(`from_state→processing`) ~ 현재. lease 갱신(하트비트)이 살아 있는데 시간만 초과면 "지연", 하트비트도 끊기면 "멈춤"(`worker_down`)으로 구분.

**C-2. 큐 대기 적체 임계치** (기준선: `watchdog.STALL_MIN=30`)

| 지표 | 주의(warn) | 위험(block) |
|---|---|---|
| `pending` 개수 | ≥ 5 | ≥ 10 |
| 가장 오래된 대기(`oldest_pending_min`) | ≥ 30분 (현행) | ≥ 120분 |
| `processing=0` 이면서 `pending>0` | 15분 지속 | 30분 지속 → `queue_stall` |
| 최근 1시간 `dead_letter` 증가 | ≥ 2건 | ≥ 4건 |
| 서킷 OPEN 공급자 수 | 1개 | 체인 전체 |

**C-3. 자동 경고·알림 규격**
- 감시 주체: `studio/queue/watchdog.py`(정본, 2-5) 1분 주기. 계산 결과를 `queue/alerts/latest.json`에 `{kind, subject, reason, severity, value, threshold}`로 emit.
- kind: 지연=`task_slow`, 적체=`queue_backlog`, 멈춤=`queue_stall`/`worker_down` (신규 `task_slow`·`queue_backlog` 2종 추가, 기존 kind 이름 변경 금지).
- 알림 정책: `warn`=기록+관제탑 표시만(텔레그램 없음), `block`=텔레그램. **같은 원인 60분 1회**(기존 규칙), 해소 시 "복구" 알림 1회. 본문에 토큰·키·경로 비밀 출력 금지.
- 자동 조치(안전한 것만): 적체 block 시 신규 접수는 계속 받되 **저우선순위 lane(research) 소비 보류**, 지연 작업은 **자동 취소하지 않고** 알림만(영상 렌더 중 강제 종료는 B-1 강제 점검 시간에만).
- 관제탑 표시: `status.json`에 `latency{p50,p90,over_eta[]}`·`backlog{pending,oldest_min}` 필드 추가(필드 추가만, 기존 삭제 금지).

### 2-7. 자원·동시성 기반 실행 레인 분리 (`exec_lane`)

2-2의 `lane`(video/code/3d/publish)은 **무엇을 만드는가**의 구분이고, `exec_lane`은 **어떤 자원을 쓰는가**의 구분이다. 모든 작업 단계(step)는 `exec_lane: "gpu" | "cpu_net"` 하나를 가진다(봉투에 필드 추가만, 기존 필드 변경 금지). 한 주문이 두 레인을 오가도 되며, 단계마다 레인이 바뀐다.

```
            ┌─ GPU 순차 레인 (단일 큐, 동시 1건) ──► [VRAM 락] ─► 블렌더·ollama·ComfyUI/Wan2.2·faster-whisper·GPU 인코딩
 queue ──►  │
            └─ CPU/네트워크 병렬 레인 (비동기, 동시 N건) ─► 대본·품질 검사, 트렌드/상품 검색, Git·업로드 데몬, 감시 워커
```

#### A. GPU 전용 순차 레인 (Single-Flight / VRAM 락)

**대상(GPU 점유 작업)**: 블렌더 렌더(Cycles/EEVEE), 로컬 LLM(`ollama` — `qwen3:14b` 등), ComfyUI·Wan2.2 영상 생성, `faster-whisper`(CUDA), GPU 인코딩(NVENC), Qwen TTS 등 GPU 모델 추론.

| 규칙 | 내용 |
|---|---|
| **Single-Flight** | GPU 작업은 **어떤 경우에도 동시 실행 금지**. 단일 순차 큐 1개, 동시 실행 수 = 1. 2번째 작업은 락이 풀릴 때까지 `waiting_gpu` 상태로 대기(실패 아님, 재시도 횟수 소모 없음). |
| **VRAM 락** | `queue/locks/gpu.lock`(원자적 생성 `O_EXCL`) 하나. 내용: `{holder_job, step, pid, vram_mb_est, acquired_at, heartbeat_at}`. 획득 후 30초마다 하트비트 갱신, 하트비트가 3분 끊기면 **stale**로 보고 pid 생존 확인 후 회수(기존 lease 규칙과 동일). 락 없이 GPU 호출 금지 → 래퍼 `with gpu_slot(job, step, vram_mb):`만 사용. |
| **VRAM 해제 의무** | 락 획득 직후 `ai_gateway.vram_guard.free_gpu()`로 ollama 상주 모델을 내리고(기존 #196), 작업 종료 시 점유 프로세스 종료 확인 후 락 해제. `try/finally`로 예외에도 반드시 해제. `SHORTS_SKIP_VRAM_FREE=1`이면 해제 생략(기존 규칙 유지). |
| **점유 우선순위** | 큐 내 정렬: ① 진행 중 작업의 **후속 GPU 단계**(락을 연속 보유, 모델 재적재 비용 절감) ② 긴급 장애 패치·수동 승인(`[승인]`) 건 ③ publish 직전 필수 단계(자막 `faster-whisper`·인코딩) ④ 일반 영상 렌더(shorts → longform) ⑤ 3D·Wan2.2 등 장시간 생성 ⑥ 로컬 LLM 초안·research. 같은 순위는 FIFO. **선점(preemption) 금지** — 실행 중인 GPU 작업은 끝까지 두고, 순위는 *다음에 누가 락을 잡는가*만 결정. 단, 4순위 이하가 30분 넘게 기아면 한 단계 승급(aging). |
| **로컬 LLM 특례** | ollama는 GPU 락 안에서만 호출. 무료 체인(`gemini→groq→openrouter→nvidia`)은 네트워크 호출이므로 **cpu_net 레인**이고, 체인 최후 보루 `ollama` 단계에서만 GPU 락을 요청한다. GPU가 렌더로 점유 중이면 ollama 단계를 **건너뛰지 말고 대기**하되, 대기가 B-1 벽시계 한도의 50%를 넘으면 `error_class=transient` 로 체인 실패 처리(2-6-A). |
| **VRAM 예산** | 단계 선언에 `vram_mb_est`를 적는다. 현재는 동시 1건이라 합산하지 않으나, 값은 `events.jsonl`에 기록해 두었다가 실측 최댓값으로 보정한다(미래에 소형 작업 2건 공존 허용 시 근거). 보정 전까지 기본값은 "GPU 전체 점유"로 간주. |
| **OOM·멈춤 처리** | CUDA OOM·드라이버 오류 = `error_class=transient`(1회 재시도 전 `free_gpu()`+10초 대기), 같은 작업 2회 연속이면 `fatal`로 dead_letter. GPU 하트비트 끊김(`gpu_stall`)은 `queue_stall`과 별도 kind로 alert(필드 추가만). |
| **관측** | `status.json`에 `gpu{holder, since_min, waiting[], vram_mb_est}` 필드 추가. 대기 중 GPU 작업이 5건 이상이면 `queue_backlog`(2-6-C) warn. |

기존 `ai_gateway/vram_guard.py`·`local_llm_guard.py`는 **버리지 않고** 락 래퍼의 하위 부품으로 흡수한다(Phase 2-8).

#### B. CPU/네트워크 병렬 레인

**대상**: 대본 생성·`anti_ai_check`·`quality_gate` 등 검사기, 트렌드·상품 검색기, Git 배포(`git_push_locked`)·유튜브/블로그/리틀리 업로드 데몬, 감시 워커(`watchdog`·`chat worker` 하트비트), 무료 LLM 체인 네트워크 호출.

| 규칙 | 내용 |
|---|---|
| **GPU와 완전 분리** | 이 레인은 `gpu.lock`을 **획득하지도 기다리지도 않는다**. GPU 렌더가 몇 시간 걸려도 대본·검색·업로드·감시가 멈추면 안 된다(2-6-C의 "영상 렌더 중 감시 정지" 방지). |
| **비동기 병렬** | `asyncio` 세마포어 또는 스레드풀로 **레인 내부 동시 N건**. 기본 상한: 검사기·LLM 체인 호출 4, 검색기 4, 업로드 데몬은 **플랫폼당 1**(유튜브·네이버·블로그·리틀리 각각 직렬, 플랫폼끼리는 병렬), 감시 워커 상시 1. 상한은 `routing_config.json`/설정으로 조정. |
| **공유 자원 락은 유지** | 병렬이어도 충돌하는 자원은 기존 락을 그대로 쓴다: Git은 `git_push.lock`, 코드 레인은 `CODE_LOCK`, 로그인 프로필(`chrome_*_profile`)은 프로필당 1건. 병렬 = "서로 다른 자원끼리"만 의미한다. |
| **업로드 게이트 불변** | 업로드·발행은 여전히 게이트 PASS일 때만, 로그인 풀림이면 재시도 없이 `needs_login`(CLAUDE.md 규칙). 병렬화가 이 규칙을 우회하지 않는다. |
| **속도 제한 준수** | 공급자별 레이트 리밋·서킷(2-6-B)은 레인과 무관하게 적용. 병렬 호출 폭주로 429가 나면 해당 공급자만 서킷 OPEN. |
| **GPU 대기와의 파이프라이닝** | GPU 큐가 렌더 중일 때 CPU 레인은 **다음 주문의 대본·검색·검사**를 미리 끝내 둔다(선행 준비). 결과는 `queue/orders/<id>` 단계 산출물로 저장되어 GPU 슬롯이 나자마자 바로 소비된다. |

#### C. 레인 배정표 (현행 부품 → `exec_lane`)

| 부품 | exec_lane | 비고 |
|---|---|---|
| 블렌더 렌더, 3D 건물(3d lane) | **gpu** | `3D_BUILDING_SPEC.md` 렌더 단계 |
| ComfyUI·Wan2.2 i2v, Qwen TTS | **gpu** | `14_all_i2v.bat` 등 일괄 실행도 락 경유 |
| `faster-whisper`, NVENC 인코딩 | **gpu** | 자막·최종 인코딩 단계 |
| `ollama` 로컬 LLM(체인 최후 보루) | **gpu** | 락 안에서만 |
| `gemini_text`/`fallback_coder` 네트워크 체인 | cpu_net | 무료 5단 중 ollama 이전 4단 |
| `anti_ai_check`·`quality_gate`·`check_shorts_order` | cpu_net | 순수 CPU |
| 트렌드·상품 검색기, 인벤토리 갱신 | cpu_net | 네트워크 |
| `publish_bundle`·유튜브/네이버 클립/블로그/리틀리 업로더 | cpu_net | 플랫폼당 1 |
| `git_push_locked` | cpu_net | `git_push.lock` 유지 |
| `watchdog`·채팅 워커·관제탑 | cpu_net | 항상 가동, GPU 락 무관 |

**불변 원칙**: ① 레인 분리는 *스케줄링 계층 추가*일 뿐 기존 워커·CLI 시그니처를 바꾸지 않는다(어댑터가 `gpu_slot`으로 감싸기). ② 단계에 `exec_lane`이 없으면 **fail-safe로 gpu 취급**(안전하게 직렬). ③ 플래그 `SHORTS_LANE_SPLIT=0`이면 현행 동작(레인 구분 없음)으로 즉시 복귀.

---

### 2-8. 수집기 입력/출력 표준화 (`collect_item_v1`)

#### A. 현행 수집기 목록 (코드에서 확인한 사실)

| 수집기 | 파일 | 입력 | 수집 대상 | 저장소 | 비고 |
|---|---|---|---|---|---|
| `ref_batch` (유튜브·경제 트렌드) | `studio/ref_batch.py`, `ref_trends.py`, `ref_analyze.py`, `ref_db.py` | URL 목록·`config/ref_categories.json` 카테고리 | ① 구글 트렌드 RSS(KR/US/JP) ② 유튜브 자동완성 ③ 떡상 레퍼런스 영상(조회수 1만+, 15~120초) 분석 | `data/reference_db/youtube/<id>.json`(정본)+`data/ref_pipeline.db`, `data/ref_batch/` 캐시 6시간 | 요약 `out/ref_summary_latest.md` |
| 쇼츠 `radar` | `studio/radar.py`, `radar_batch.py`, `radar_db.py` | `config/radar_targets.json`(키워드 15·경쟁 채널)+`studio/state/radar_watch.json` | 유튜브 쇼츠 검색·경쟁 채널(조회수·구독자·떡상 점수·훅·컷 템포·Gemini 요약) | `data/viral_radar.db` | 매일 03:30, 하루 약 1,500 units, 9,000 units 근처에서 중단 |
| `longform_radar` | `studio/longform_radar.py` | `radar_targets.json`의 `longform` 블록 | 8~30분 해외경제 롱폼 | `data/longform_radar.db`, `data/longform/latest.json` | 쿼터를 쇼츠 레이더와 공유 |
| (참고) 통계 주제 | `data/kostat_*`, `data/paper_topics/` | 통계청·논문 | 통계 롱폼 주제 | 각자 JSON | 이번 표준화 2차 대상 |

> "상품 radar"는 저장소에서 상품 전용 수집기를 찾지 못했다. 쇼츠 `radar`(살림·다이소 키워드)가 그 역할로 보인다. **주열님 확인 필요**(5장 6번).

**단절**: 저장소 3곳(SQLite 2개+JSON), 필드 이름이 제각각(`keyword`/`title`/`topic`), 수집 시각 형식이 다르고, "이미 시안으로 쓴 주제인지"를 아무도 모른다.

#### B. 통일 출력 스키마

수집기마다 **원래 저장은 그대로 두고**, 끝에 어댑터가 아래 한 줄을 `data/collect/items.jsonl`에 *추가*한다(기존 DB 형식 변경 금지).

```json
{ "schema":"collect_item_v1",
  "item_id":"ci_<sha1(source+topic_norm)[:12]>",
  "topic":"금리 동결 그 후 환율",
  "source":"ref_batch.trends|ref_batch.suggest|ref_batch.video|radar.shorts|longform_radar|kostat",
  "key_numbers":[{"label":"조회수","value":1250000,"unit":"회"},{"label":"구독자","value":8200,"unit":"명"}],
  "collected_at":"2026-12-19T03:30:00+09:00",
  "channel_hint":"economy|living|lofi|longform",
  "ref":{"video_id":"…","url":"…"},
  "score":0.0 }
```
- 필수 4개: `topic`·`source`·`key_numbers`·`collected_at`. 나머지는 선택.
- `key_numbers`는 항상 배열(없으면 `[]`). 수치는 숫자형, 단위는 `unit`에 분리 → TTS·차트가 그대로 소비.
- `topic_norm` = 공백·특수문자 제거 소문자. 같은 `item_id`는 같은 주제로 본다.
- 수집기는 **쓰기만**, 판단(시안 채택)은 2-9 원장이 한다.

### 2-9. 시안·성과 통합 원장 (`data/content_history.jsonl`)

**목적**: `수집 → 시안 제안 → 선택/보류 → 발행 → 21시 성과`를 **하나의 `content_id`**로 잇는다. 쓰기는 *추가 전용*(append-only), 상태 변경은 새 줄로 쓴다(수정·삭제 금지).

#### A. 한 줄 = 한 사건

```json
{ "schema":"content_history_v1","seq":42,"ts":"2026-12-19T09:10:00+09:00",
  "content_id":"ct_20261219_ab12cd",
  "item_id":"ci_…",
  "stage":"collected|proposed|selected|held|rejected|published|metrics",
  "topic_norm":"…","channel":"economy",
  "data":{ } }
```

| stage | 누가 쓰나 | `data` 내용 |
|---|---|---|
| `collected` | 2-8 어댑터 | `source`, `key_numbers` 요약 |
| `proposed` | 시안 생성(`shotkit_sian_html`, `title_candidates`) | `title_candidates[3]`, `sian_path` |
| `selected` | 주열님 `[승인]` | `chosen_title`, `order_id` |
| `held` / `rejected` | 주열님 | `reason_code`, `reason_ko`, `revisit_after` |
| `published` | `publish_bundle` 성공 시 | `platform`, `video_id`/`url`, `published_at` |
| `metrics` | 매일 21시 수집 | `views`, `clicks`, `likes`, `age_h`, `platform` |

`reason_code`(탈락 사유 고정 목록): `duplicate`·`off_brand`·`weak_hook`·`no_numbers`·`fact_risk`·`too_late`·`gate_fail`·`owner_pass`·`other`.

#### B. 중복 제안 방지

- 시안 제안 직전 `topic_norm`·`item_id`로 최근 60일 줄을 조회. `selected`·`published`가 있으면 제안 금지, `rejected`(`duplicate` 제외)는 `revisit_after` 전까지 금지, `held`는 기한 후 1회 재제안 허용.
- 판정은 `studio/content_history.py`의 `is_duplicate(topic)`(제안 예정) 한 함수로만. 차단 시 이유를 사람 말로 돌려준다.

#### C. 다음 수집 가중치 반영

- 채널·소스·키워드별 최근 28일 `metrics`의 중앙값(조회수·클릭)으로 `weight`를 계산해 `data/collect/weights.json`에 쓴다(예: 소스 `ref_batch.trends`=1.3). 수집기는 읽기만, 키워드 선별 시 `score`에 곱한다.
- 표본이 5건 미만이면 가중치 1.0 고정(소수 표본으로 흔들리지 않게). 가중치 범위 0.5~1.5로 잘라 한쪽으로 쏠림을 막는다.
- `rejected`·`held` 사유가 반복되는 소스(예: `no_numbers` 3회)는 어댑터에서 경고만 낸다(자동 삭제 금지).

#### D. 21시 성과 수집

- **현재 저장소에서 21시 성과 수집기는 찾지 못했다(미구현, 확인 필요).** 신규 작업: 예약 작업 `content_metrics_2100`이 `published` 줄의 영상별로 조회수·클릭을 읽어 `metrics` 줄을 추가. 업로드 후 1·3·7일 시점 최대 3회만(API 쿼터 보호), 로그인 풀림이면 `needs_login`로 끝내고 재시도하지 않는다.
- 유튜브는 Data API `videos.list`(1 unit/50개), 네이버 클립·블로그는 기존 로그인 프로필 화면 값(값 비공개·원본 저장 금지). 클릭은 링크 단축·UTM이 있을 때만, 없으면 `null`.

#### E. 기존 기록장과의 관계

- `queue/ledger/events.jsonl`(2-4, 기계 상태 전이)과 **별개**다. 원장은 "콘텐츠 의사결정 이력", events는 "작업 실행 이력". `content_id` ↔ `order_id`로 서로 참조만 한다.
- 비밀·토큰·계정 정보는 원장에 쓰지 않는다. 개인 시청 데이터 원본도 저장하지 않고 집계 수치만.

### 2-10. 오픈소스 플러그인 구조 (필수 규격, 옵시디언식)

새 오픈소스(3D·TTS·비디오·수집기 등)는 **코어를 고치지 않고 `plugins/<name>/` 폴더 하나**로 꽂고 뺀다. 기존 `voice_studio` 연동(계약 문서 `voice_studio_contract.md`, 외부 `storygen-studio`)이 이 패턴의 원형이며, 이후 모든 외부 도구가 같은 규격을 따른다.

#### A. 폴더 규격 (격리)

```
plugins/<name>/
  manifest.json      # 필수. 아래 스키마
  adapter.py         # 필수. 엔트리포인트 (run(input)->output, healthcheck())
  README.md          # 설치·라이선스·ON/OFF 방법
  vendor/            # (선택) 오픈소스 원본·가상환경. 커밋 금지(.gitignore)
  tests/             # (선택) 어댑터 계약 테스트
```
- 플러그인은 **자기 폴더 안에서만** 쓴다(임시·결과는 `work/plugins/<name>/`). 코어(`queue/`, `studio/worker.py`, `events.jsonl`) 파일을 import로 수정하거나 덮어쓰지 않는다.
- 코어는 플러그인을 **이름 문자열로만** 부른다. 코어 코드에 `import plugins.<name>` 를 직접 적지 않는다(레지스트리가 동적 로딩).

#### B. `manifest.json` 스키마 (`plugin_manifest_v1`)

| 필드 | 필수 | 설명 |
|---|---|---|
| `schema` | ✔ | `"plugin_manifest_v1"` |
| `name` | ✔ | 폴더명과 동일(소문자·`_`) |
| `version` | ✔ | semver. 코어는 `min_core`로 호환 판단 |
| `kind` | ✔ | `3d`·`tts`·`video`·`collector`·`gate`·`uploader`·`other` |
| `enabled` | ✔ | `true`/`false` — **ON/OFF 토글**. 기본 `false`(설치 직후 꺼짐) |
| `entry` | ✔ | `{"module":"adapter","func":"run","health":"healthcheck"}` |
| `lane` | ✔ | 2-7의 `exec_lane`: `gpu`·`cpu`·`net` (+ `vram_mb_est`) |
| `inputs` / `outputs` | ✔ | JSON Schema(또는 `docs/schemas/*_v1.json` 참조). 입출력은 `order_v1`/`result_v1` 봉투 안의 `payload`로만 오간다 |
| `deps` | ✔ | `{"python":["pkg==ver"],"bin":["ffmpeg"],"models":["경로"],"plugins":["다른플러그인"]}` — 코어 `.venv`에 설치하지 않고 플러그인 전용 환경 사용 |
| `license` | ✔ | 오픈소스 라이선스 식별자(SPDX). 상업 이용 불가면 `enabled` 기본 false·경고 |
| `timeout_s` | ✔ | 2-6 타임아웃 강제값 |
| `fallback` | 권장 | 실패·비활성 시 대체(`{"plugin":"x"}` 또는 `"skip"`/`"core_default"`) |
| `min_core` | 권장 | 필요한 코어 최소 버전 |

#### C. 레지스트리·실행 규칙

- `studio/plugin_registry.py`(신규, 코어 쪽 유일한 접점)가 시작 시 `plugins/*/manifest.json`을 **읽기만** 해서 목록을 만든다. 잘못된 manifest·로딩 실패 플러그인은 **그 플러그인만 건너뛰고** `alerts`(kind=`plugin_load_failed`)로 알린다. 코어는 멈추지 않는다.
- 호출은 항상 서브프로세스 격리(어댑터 = CLI `python -m plugins.<name>.adapter --in in.json --out out.json`). 플러그인이 죽어도 워커는 `error_class`(2-6)로 분류해 `fallback` 또는 `dead_letter`로 보낸다.
- 레인(`lane`)은 2-7의 `gpu_slot()`·세마포어를 그대로 쓴다. 플러그인이 자체 GPU 점유를 하지 않는다.
- 상태 기록은 코어 규약 그대로: 플러그인은 `events.jsonl`에 **직접 쓰지 않고**, 어댑터 결과를 받은 코어가 `emit_event(plugin=<name>, ...)` 로 남긴다. 따라서 `queue/`·`events.jsonl` 형식은 불변(필드 추가만).

#### D. 무중단 이식·삭제

| 동작 | 방법 | 코어 수정 |
|---|---|---|
| 추가 | `plugins/<name>/` 복사 → `enabled:false` 로 `healthcheck` 통과 확인 → `enabled:true` | 없음 |
| 끄기 | `manifest.json`의 `enabled:false` (진행 중 작업은 끝까지, 새 작업만 `fallback`) | 없음 |
| 삭제 | 폴더 삭제. 레지스트리가 다음 스캔에서 제외, 그 플러그인을 요구한 order는 `fallback` 또는 `needs_plugin` 상태로 보류(손실 없음) | 없음 |
| 교체 | 같은 `kind`의 새 플러그인을 켜고 옛것을 끔(`order`의 `plugin` 지정 또는 kind 기본값 설정) | 없음 |

- **안전 조건**: ① 삭제·OFF 후에도 `queue/`·`events.jsonl`의 과거 줄은 그대로 읽힌다(플러그인 이름은 문자열일 뿐). ② 다른 플러그인이 `deps.plugins`로 요구하면 레지스트리가 삭제 전 경고. ③ 플러그인이 만든 산출물은 `work/plugins/<name>/`·`out/`에 있어 삭제해도 영상 결과물에 영향 없음.
- **금지**: 코어 파일 패치, 코어 `.venv`에 의존성 설치, 비밀·토큰을 manifest에 기록, 플러그인 간 직접 import(요청은 레지스트리를 통해서만).
- **표준화 대상(기존)**: `voice_studio`(TTS) → `plugins/voice_studio/`(kind=`tts`)로 manifest·어댑터만 추가해 감싼다. 기존 호출 경로는 유지하고, 플러그인 경로가 안정되면 전환(롤백 = `enabled:false`).

#### E. 검증(테스트 계약, 클로드 작성 → 구현은 무료 체인)

`tests/test_plugin_registry.py`: ① 잘못된 manifest는 건너뛰고 나머지는 로드 ② `enabled:false` 는 호출 거부 + fallback ③ 폴더 삭제 후 재스캔에도 코어 예외 없음 ④ 어댑터 크래시가 워커를 죽이지 않음(`error_class` 기록) ⑤ `events.jsonl` 기존 줄 파싱 불변 ⑥ `lane:gpu` 플러그인 2건 동시 실행 불가.

### 2-11. 로컬 `D:\` vs Google Drive 용량 분리·자동 정리 (`storage_policy_v1`)

원칙: **무거운 것·오래 두는 것은 전부 로컬 `D:\`, 드라이브(`shorts-queue`)는 "지금 진행 중인 주문 + 최종 검수본"만.** 드라이브 무료 용량(15GB)을 보호한다.

#### A. 저장 위치 배정표

| 종류 | 위치 | 드라이브 업로드 |
|---|---|---|
| 임시(temp)·중간 렌더본·TTS 조각·프레임·`work/` | 로컬 `D:\shorts-maker\work\`·`rendered\tmp\` | **금지** |
| 배포 완료 영상 아카이브(mp4·썸네일·리포트) | 로컬 `D:\shorts-archive\<YYYY-MM>\<video_id>\` | **금지** |
| 진행 중 주문서·첨부(사진·참고자료) | 드라이브 `shorts-queue\` (우편함) | 허용 |
| 최종 검수본(게이트 PASS 직전 1편) | 드라이브 `shorts-queue\review\` | 허용(발행 전까지만) |
| 로그·`events.jsonl`·원장 | 로컬 `queue\ledger\`·`data\` | 금지 |

- 정본은 항상 로컬이다. 드라이브는 **사본·우편함**이라 지워져도 손실이 없어야 한다(2-2 "정답 = `queue/orders`" 원칙과 동일).

#### B. 자동 정리 규칙 (`studio/storage_janitor.py`, 신규·일 1회 예약 `storage_janitor_0400`)

| 대상 | 규칙 |
|---|---|
| 로컬 임시·중간 렌더본 | 마지막 수정 후 **14일** 지나면 삭제. 단, 상태가 `processing`·`pending`·`held` 인 주문의 파일과 **발행 완료본(아카이브)** 은 제외 |
| 배포 완료 영상 | 발행 확인(`publish_v1` 전 채널 `published`) 즉시 로컬 아카이브로 **이동**(복사→해시 확인→원본 삭제). 아카이브는 자동 삭제하지 않음(디스크 여유 < 10%일 때만 알림) |
| 드라이브 `shorts-queue` | 주문이 `done`·`dead_letter`·`archived` 가 되면 **24시간 후** 해당 주문의 첨부·검수본 삭제. 로컬 아카이브 존재를 확인한 뒤에만 지운다 |
| 드라이브 고아 파일 | 대응 주문이 없고 7일 지난 파일 → 삭제 후보 목록만 만들고 첫 2회는 삭제하지 않음(드라이런) |

- **안전 조건**: ① 삭제 전 `--dry-run` 목록을 `queue/ledger/events.jsonl`(`storage.plan`)에 기록 ② 아카이브 이동은 해시 일치 확인 후에만 원본 삭제 ③ 불가침 경로(`studio/.env`·`queue/`(상태 파일)·`chrome_youtube_profile/`·`models_*`·`kits/` 등 CLAUDE.md 목록)는 정리 대상에서 하드 제외 ④ 14일·24시간 값은 `config/storage_policy.json`에서 조정.
- **용량 감시**: 드라이브 사용률 ≥ 80% 면 `alerts`(kind=`drive_quota_warn`), 로컬 `D:\` 여유 < 10% 면 `disk_low`(기존 `vram_guard`·`watchdog` 알림 규칙 60분 1회 유지). 알림에는 경로와 용량 숫자만 담는다.
- **테스트 계약** `tests/test_storage_janitor.py`: ① 14일 미만·진행 중 주문 파일은 삭제 안 함 ② 해시 불일치 시 이동 중단·원본 보존 ③ 불가침 경로 하드 제외 ④ 드라이버 오류(오프라인)여도 로컬 정리는 진행 ⑤ 드라이런 모드는 아무것도 지우지 않음.

### 2-12. 세션·API 키 헬스체크 (`health.credential_v1`)

목표: 로그인 쿠키·API 키 만료를 **미리·즉시 감지**하고, **"어느 것이 만료됐는지"만** 알린 뒤 재로그인 후 **끊긴 지점부터 이어서** 재개한다. 값(쿠키·키·토큰)은 어디에도 출력·저장하지 않는다.

#### A. 점검 대상 (이름만 등록, 값은 읽지 않고 유효성만 확인)

| id | 종류 | 점검 방법(읽기 전용·저비용) |
|---|---|---|
| `youtube_session` | 로그인 쿠키(`chrome_youtube_profile/`) | 스튜디오 페이지 접속 시 로그인 화면으로 가는지 확인, 쿠키 만료 시각 확인 |
| `youtube_api` | OAuth 토큰 | 토큰 파일 `expiry`·`videos.list` 1 unit 호출 |
| `coupang_session` | 쿠팡 파트너스 로그인 | 파트너스 대시보드 접속 확인 |
| `naver_session` | 네이버(클립·블로그) 로그인 | 로그인 프로필로 글쓰기 화면 접속, 2단계 인증 요구 여부 |
| `llm_gemini`·`llm_groq`·`llm_openrouter`·`llm_nvidia` | 무료 LLM API 키 | `/models` 목록 같은 무료 조회 1회(토큰 소모 없음). 401·403·쿼터 소진 구분 |
| `llm_ollama` | 로컬 서버 | 포트 응답 확인 |

#### B. 상태값과 감지 시점

- 상태: `ok` · `expiring`(만료 3일 전, 쿠키·토큰 만료일을 아는 경우만) · `expired`(401·403·로그인 화면) · `quota`(키는 살아 있으나 한도 소진 — 키 교체가 아니라 대기) · `unknown`(네트워크 오류 — 만료로 단정하지 않음).
- **사전 감지**: 예약 작업 `credential_health_0800`(하루 1회) + 업로드·발행 단계 시작 직전 해당 id만 즉시 점검(preflight).
- **즉시 감지**: 업로더·`fallback_coder`·`naver_*` 가 `needs_login`·401·403 을 만나면 같은 id 를 `expired` 로 기록(`error_class=auth`, 2-6 기준 **fatal·재시도 금지**). 기존 규칙(로그인 풀림·2단계면 재시도 없이 `needs_login`, 클립은 `clip_upload_blocked` 종료 2)을 그대로 쓴다.
- LLM 키 `expired`/`quota` 는 서킷 브레이커(2-6 B)가 해당 단만 건너뛰고 체인의 다음 모델로 넘긴다(작업 전체를 막지 않음).

#### C. 알림 형식 (`alerts` kind=`credential_expired`·`credential_expiring`)

- 내용은 **id 와 상태 한 줄**뿐: 예) `만료: naver_session (재로그인 필요)`, `곧 만료(2일): youtube_api`. 값·계정·URL 쿼리·쿠키 조각은 넣지 않는다.
- 같은 id 는 60분 1회(기존 알림 폭주 방지 규칙). 여러 개면 한 메시지에 id 목록으로 묶는다.
- 상태 파일 `queue/health/credentials.json`: `{id: {status, checked_at, since}}` — 값 없음, 관제탑이 읽기 전용 표시.

#### D. 재로그인 후 이어서 재개

1. 만료 id 를 요구하는 단계의 주문은 `needs_login`(해당 id 명시)으로 **보류**한다. 드롭·`dead_letter` 로 보내지 않는다. 렌더·검수 등 로그인이 필요 없는 단계는 계속 진행한다.
2. 주열님이 재로그인(또는 키 교체) 후 채팅·관제탑에서 `[재개] <id>` 를 보내거나, 다음 점검에서 `ok` 로 바뀌면 자동으로 해당 id 의 보류 주문을 `pending` 으로 되돌린다.
3. 재개는 **산출물이 이미 있는 단계는 건너뛰고** 마지막 성공 단계의 다음부터 이어 간다(렌더 재실행 없음 — 2-9 원장·`publish_v1` 의 단계별 상태를 기준으로 중복 업로드를 막는다).
4. 재로그인 직후 `ok` 확인 전에는 업로드를 시작하지 않는다(업로드 게이트 PASS 규칙 불변).

#### E. 테스트 계약 `tests/test_credential_health.py`

① 만료 id 만 알림에 나오고 값이 들어가지 않음 ② `quota` 와 `expired` 구분 ③ 네트워크 오류는 `unknown` (만료 단정 금지) ④ 보류 주문이 `ok` 전환 시에만 `pending` 복귀 ⑤ 로그인 불필요 단계는 보류 중에도 진행 ⑥ 같은 id 60분 1회 제한.

### 2-13. `.bat` 정리와 단일 CLI (`python -m studio.cli <subcommand>`)

현황: 루트에 `.bat` 약 110개(`ls *.bat` 실측)가 난립. 이미 `studio/cli.py` 가 있으므로 **새 파일을 만들지 않고 그 파일을 단일 진입점으로 확장**한다.

- **원칙**: 신규 기능은 `.bat` 를 만들지 않는다. 서브커맨드로만 추가한다. 예) `python -m studio.cli worker start|stop|restart|status`, `queue pending|retry <id>`, `render <order.json>`, `publish <video_id>`, `health`, `janitor --dry-run`, `bat list`(옛 `.bat` → 서브커맨드 대응표 출력).
- **루트에 남기는 것(2~3개)**: `start.bat`(워커+워치독 기동), `stop.bat`(안전 정지), 필요 시 `status.bat`. 셋 다 `python -m studio.cli ...` 한 줄 호출만 한다(로직 금지).
- **나머지**: Phase 3 에서 `scripts/archive_bat/` 로 이동. 이동 전 `.bat` 를 ① 현행(서브커맨드로 흡수) ② 예약 작업이 참조 ③ 폐기 후보로 분류한 **목록만 먼저** 주열님 승인(3-6, 삭제 금지·이동만).
- **예약 작업 안전**: 작업 스케줄러·바로가기가 루트 `.bat` 경로를 참조하므로, 이동 전 `Get-ScheduledTask` 로 참조 전수 확인. 참조되는 것은 이동 대신 얇은 래퍼(`.bat` → `studio.cli`)로 바꾼다. `archive_bat/` 안의 파일도 동작은 유지(경로 상대 호출 점검).
- **경로 규칙**: 불가침 목록(`studio/.env`·`queue/` 등)은 CLI 도 직접 열지 않는다. 값 출력 금지.
- **테스트 계약** `tests/test_studio_cli.py`: ① 모든 서브커맨드 `--help` 가 네트워크·GPU 없이 종료코드 0 ② `bat list` 가 `archive_bat/` 의 모든 파일을 대응표에 포함 ③ 루트 `.bat` 는 3개 이하이고 각 파일 본문에 `studio.cli` 호출이 있음 ④ 알 수 없는 서브커맨드는 종료코드 2.

### 2-14. 데몬 자동·원격 재기동 (Self-Restart)

목표: `git pull` 로 새 코드가 들어와도 사람이 `24_restart_worker.bat` 를 누르지 않게 한다. **작업 중 강제 종료는 절대 하지 않고**, 현재 작업이 끝난 직후 안전하게 내려 새 코드로 다시 올린다.

#### A. 재기동 요청 (3가지 경로, 결과는 같은 파일)

모두 `queue/control/restart.request.json` `{requested_at, reason, source, target(worker|all)}` 한 개로 합쳐진다(값·토큰 없음).

1. **자동 감지**: 워치독이 1분 주기로 `git rev-parse HEAD` 와 워커 기동 시 기록한 `queue/health/worker_boot.json`(`code_sha`)을 비교. 달라졌고 **재기동 대상 파일(`studio/`·`ai_gateway/`·`queue 처리 코드`)이 바뀐 경우**에만 요청 생성(문서·`tests/` 만 바뀌면 무시).
2. **공용방 신호**: 채팅 워커가 `[재기동]` 접두어 메시지를 받으면 요청 생성(1분 이내 반영). 허용 작성자는 허용 목록(기존 채팅 워커 권한 규칙)만. 그 외는 무시하고 기록만.
3. **CLI**: `python -m studio.cli worker restart [--now]`.

#### B. 안전 재기동 절차 (드레인 → 정지 → 기동)

1. 워커가 요청을 보면 **새 작업 집기를 멈춘다**(`draining` 상태, `status.json` 에 표시). 진행 중 작업은 끝까지 수행.
2. 작업 완료 직후(락·`lease` 반납, `state.json` 기록 확인 뒤) 워커가 **스스로 종료코드 75(재기동 요청)로 종료**.
3. 셀프 리스타터(`studio/self_restart.py`, 워치독이 1분마다 확인·기동)가 종료코드 75 또는 `draining` 정지를 감지해 **같은 방식으로 워커를 다시 기동**(기존 `24_restart_worker.bat` 내용을 `studio.cli worker start` 로 흡수).
4. 새 워커가 `worker_boot.json` 을 갱신하고 요청 파일을 삭제. 완료 알림 1건(`alerts` kind=`worker_restarted`, 이전→새 SHA 앞 7자리만).
- **GPU 작업 중**: 2-7 `gpu.lock` 이 풀린 뒤에만 종료. **업로드 단계 중**: 해당 단계가 끝나거나 안전 지점(중복 업로드 방지, 2-9·`publish_v1`)에서만.
- **`--now`(긴급)**: 진행 작업을 `pending` 으로 되돌리고(재시도 횟수 증가 없음) 즉시 재기동. 주열님 지시일 때만 사용.

#### C. 가드레일

- **루프 방지**: 15분 안에 재기동 3회 초과, 또는 새 코드로 기동 직후 하트비트 실패면 **자동 재기동 중단 + 직전 SHA 로 되돌리지 않고** `alerts`(block)만 올린다(코드 롤백은 사람이 판단).
- **검증 선행**: 재기동 전 `python -m compileall` 수준의 임포트 점검(`studio.cli selftest`)이 실패하면 재기동하지 않고 알림(옛 워커 유지가 안전).
- **코드 레인 분리**: `D:\shorts-maker-code-lane` 의 워커도 같은 규칙으로 각각 재기동하고, 서로의 락(`CODE_LOCK`·영상 락)은 건드리지 않는다.
- **플래그**: `SHORTS_SELF_RESTART=0` 이면 감지·신호를 알림만 하고 재기동하지 않는다(Phase 2 초기 기본값).
- **권한**: 재기동 권한은 `restart.request.json` 을 만들 수 있는 3경로로만 한정. 임의 명령 실행·원격 쉘 금지.

#### D. 테스트 계약 `tests/test_self_restart.py`

① 코드 파일 변경 시에만 요청 생성, 문서만 변경이면 무시 ② 작업 중에는 종료하지 않고 완료 직후에만 종료코드 75 ③ `draining` 중 새 작업을 집지 않음 ④ 15분 3회 초과 시 중단+알림 ⑤ 허용 목록 밖 `[재기동]` 은 무시 ⑥ `SHORTS_SELF_RESTART=0` 이면 재기동 없음 ⑦ `--now` 는 진행 작업을 `pending` 복귀(재시도 카운트 불변) ⑧ selftest 실패 시 재기동 안 함.

### 2-15. 통합 시스템 데몬 (`studio.daemon`) — 모든 백그라운드 워커 편입

현황: 워커마다 제각각 기동한다(영상 워커=`shorts-queue-worker` 작업+`worker_loop.bat`, 드라이브 브리지=`22_watch_drive_bridge.bat` 창, 블로그=`blog-auto` 작업, 감시=`worker_watchdog` 작업(10분), 채팅=`github_chat_worker.py` 별도 실행 등). 부팅 후 어떤 게 떠 있는지 사람이 모른다. → **데몬 1개가 전부 자식으로 띄우고 감시**하고, OS 에는 데몬 1개만 등록한다.

#### A. 구조: 감독자(supervisor) 1 + 서비스 N

- OS 등록은 **작업 스케줄러 1개 `shorts-daemon`** 만(트리거: 로그온+부팅 시 지연 30초, 실패 시 1분 간격 3회 재시작, 숨김 창, 최고 권한 불필요). 기존 개별 작업(`shorts-queue-worker`·`blog-auto`·워치독 등)은 Phase 3 에서 **비활성화(삭제 금지)**.
- Windows 서비스(NSSM 등)는 쓰지 않는다: Chrome 프로필·G: 드라이브·GPU 가 **사용자 세션**에 묶여 서비스(세션 0)에서는 동작하지 않기 때문. 사용자 로그온 작업이 기본, 자동 로그인 PC 가정.
- `python -m studio.daemon run` 이 감독자. 서비스 정의는 `studio/daemon_services.json`(코드 아닌 데이터, 플러그인 2-10 방식으로 추가):

| 서비스 id | 기동 명령(기존 코드 재사용) | 종류 | 비고 |
|---|---|---|---|
| `video_worker` | `studio/worker.py` | 상시 | 2-7 GPU 레인, 2-14 드레인·종료코드 75 |
| `code_lane_worker` | 코드 레인 워커(`D:\shorts-maker-code-lane`) | 상시 | `CODE_LOCK` 별도 |
| `chat_worker` | `scripts/github_chat_worker.py` | 상시 | 허용 목록 권한 유지 |
| `drive_bridge` | 드라이브 브리지(`22_watch_drive_bridge.bat` 내용 흡수) | 상시 | G: 끊기면 재마운트 대기 |
| `blog_auto` | `blog_auto.run --due` | 주기(분) | 발행은 사람 컨펌 유지(#399) |
| `watchdog` | 워커 정체·용량·키 헬스(2-11·2-12) | 주기 | 데몬 내부 스레드로 흡수 |
| `radar`·`ref_batch`·`kostat_topics` 등 | 기존 작업 스케줄러 항목 | 주기 | 주기 서비스는 cron 식으로 이관 |

각 서비스 필드: `id, cmd, cwd, kind(always|interval), interval_min, env_allowlist, lane(gpu|cpu|net), depends_on, max_restarts_15m, enabled`. 비밀 값은 정의 파일에 넣지 않고 기존 `studio/.env` 를 자식 프로세스가 직접 읽는다.

#### B. 생존 감시 (heartbeat)

- 감독자가 자식 PID 생존을 10초마다 확인하고, 각 서비스는 `queue/health/<id>.heartbeat.json`(`ts, state, pid, code_sha`)을 60초마다 갱신. 3회(=3분) 미갱신이면 **정지로 판정 → 재기동**(작업 중이면 2-14 B 의 드레인 절차 우선, 응답 없는 프로세스만 강제 종료 후 작업은 `pending` 복귀·재시도 카운트 불변).
- **지수 백오프**: 비정상 종료 시 5s→15s→60s→5분 대기. 15분 내 `max_restarts_15m`(기본 3) 초과 서비스는 **격리(quarantine)** + `alerts` block, 다른 서비스는 계속 동작.
- **감독자 자신의 감시**: 작업 스케줄러가 `/RI 5분` 반복 트리거로 `studio.daemon ensure`(이미 실행 중이면 즉시 종료)를 호출 → 데몬이 죽어도 5분 안에 복구. 단일 실행은 `queue/health/daemon.lock`(PID+시작시각)로 보장, 죽은 PID 의 락은 인수.
- 의존: `depends_on`(예: 브리지가 G: 확인 후 `video_worker`)과 시작 순서·지연. G: 미접속이면 해당 서비스만 `waiting_drive`.
- 상태 집계: `python -m studio.cli daemon status` 가 서비스별 `state(running|draining|backoff|quarantined|disabled)`·PID·가동시간·최근 재시작 수·`code_sha` 를 한 표로 출력(2-5 오류 버스 `kind=daemon_*` 로도 기록).

#### C. 단일 명령 (2-13 과 합류, `.bat` 신규 금지)

- `python -m studio.cli daemon install|uninstall|start|stop|restart|status|logs <id>` — `install` 은 작업 스케줄러 `shorts-daemon` 1개를 등록(기존 `install_*_task.ps1` 흡수), `uninstall` 은 이것만 제거.
- `daemon restart [--only <id>] [--now]`: 기본은 2-14 안전 재기동(드레인→종료→기동), 전체 재기동은 서비스 의존 역순 정지→순서대로 기동. 루트 `start.bat`·`stop.bat` 은 각각 `daemon start`·`daemon stop` 한 줄.
- 2-14 와의 관계: `restart.request.json` 의 `target` 을 `worker|all|<service id>` 로 확장하고, 자동 감지·`[재기동]`·CLI 3경로는 그대로 **데몬이 소비**한다(워치독 1분 폴링 대체). `self_restart.py` 는 데몬의 재기동 모듈로 편입.
- 로그: 서비스별 `output/daemon/logs/<id>.log`(일 단위 회전, 7일 보관), UTF-8, 키·토큰 마스킹.

#### D. 가드레일·이행

- 데몬은 **작업을 하지 않는다**(기동·감시·재기동만). 큐 처리·업로드·렌더 로직은 기존 코드 그대로.
- 임의 명령 실행 금지: 기동 가능한 명령은 `daemon_services.json` 에 등록된 것뿐이며, 이 파일 변경은 코드 변경과 같은 리뷰 대상.
- 이중 기동 방지: 기존 작업 스케줄러 항목·바로가기와 중복되면 서비스별 PID 락이 후발을 `already_running` 으로 종료. Phase 3 전환 전까지 **섀도 모드**(`SHORTS_DAEMON_MODE=observe`: 감시·보고만, 기동 안 함) → `manage` 로 올릴 때 서비스 하나씩 이관(채팅 → 브리지 → 블로그 → 영상 워커 순, 영상 워커는 마지막).
- 롤백: `daemon uninstall` + 기존 작업 스케줄러 항목 재활성화(비활성화만 했으므로 즉시 복귀).
- 가드: 로그오프·G: 미마운트·GPU 점유 중에는 해당 서비스만 대기. Chrome 프로필 사용 서비스(업로드)는 동시 1개(2-7).

#### E. 테스트 계약 `tests/test_daemon.py` (네트워크·GPU 불필요, 가짜 자식 프로세스 사용)

① 서비스 정의 로드·필드 검증(알 수 없는 필드·미등록 명령 거부) ② 자식이 죽으면 백오프 후 재기동 ③ 15분 `max_restarts_15m` 초과 시 격리+알림, 타 서비스 영향 없음 ④ 하트비트 3회 미갱신 시 정지 판정·재기동 ⑤ `daemon.lock` 중복 기동 차단·죽은 PID 락 인수 ⑥ `depends_on` 순서·G: 미접속 시 `waiting_drive` ⑦ `observe` 모드에서는 어떤 프로세스도 띄우지 않음 ⑧ `restart --only` 가 해당 서비스만 드레인 재기동 ⑨ `status` 출력에 모든 서비스 포함, 로그·상태에 비밀 값 없음 ⑩ `install` 은 `--dry-run` 시 등록 명령만 출력.

---

---

## 3장. 모델 간 협업·분업 규약

### 3-1. 역할표

| 주체 | 역할 | 해도 되는 것 | 하면 안 되는 것 |
|---|---|---|---|
| **주열님** | 최종 승인 | 승인/반려, 우선순위, 공개 발행 컨펌 | — |
| **금떵이** | 기획·총괄 | 주제·콘셉트·우선순위 정리, `order_v1` 초안, 결과 취합 | 직접 렌더·발행 |
| **클로드** | 설계·감수 | 설계 문서(`docs/specs/*.md`), **테스트 계약**(`tests/test_*.py`), 스키마, 최종 리뷰·게이트 판정 검토. 최소 턴(≤10턴) | 구현 코드 전체 직접 타이핑(예외: 긴급 장애 패치, 무료 체인 2회 실패 후 최소 패치) |
| **무료 LLM 체인** (gemini→groq→openrouter→nvidia→ollama, `fallback_coder`) | 반복 코딩 | 스펙+테스트 계약대로 구현·수정, `git diff --stat` 보고 | 커밋·push, 비밀 파일 접근, 스펙 밖 수정 |
| **버드** | 반복 코딩 보조 / 1차 검토 | (역할 정의만: 스펙→구현 초안, 린트·테스트 실행 결과 정리) | — |
| **뮤즈** | 검토·창작 보조 | (역할 정의만: 대본 후보·제목 후보 3개·훅 변주, 한국어 AI티 1차 검수) | 발행 결정 |
> 버드·뮤즈는 저장소에서 구현체를 찾지 못했다. **이 표는 "역할 계약"이며, 실제 연결 방식(어떤 모델·어떤 창구)은 주열님 확인 필요.** 연결되면 이 표의 `author.role` 값만 추가하면 된다.

### 3-2. 입출력 표준 (모든 모델 공통)

**입력 = 작업 봉투 3요소**: ① `order_v1`(JSON) ② 설계 문서 경로(`docs/specs/NNN_*.md`) ③ 테스트 계약 경로(`tests/test_*.py`).
**출력 = 결과 봉투**: 
```json
{ "schema":"result_v1","id":"qk_…","author":{…},"status":"ok|partial|failed|needs_login|needs_human",
  "summary_ko":"3줄 이내 쉬운 한국어","artifacts":[{"path":"…","sha256":"…"}],
  "gates":["gate_v1 참조"],"diff_stat":"…","next":"…" }
```
- `summary_ko`는 기존 규칙(완료 보고 3줄 이내)과 동일. 기존 `done/*.result.json`(`rc, seconds, log, outputs, finished_at`)은 **필드 추가만**(삭제 금지)으로 호환.

### 3-3. 핸드오프 규약 (누가 누구에게)

```
주열님 ─(말/사진)→ 금떵이 ─ order_v1 초안 ─→ [intake]
[intake] ─→ 클로드: 설계 문서 + 테스트 계약 작성(≤10턴)
         ─→ 무료 체인: 구현·테스트 통과까지 반복(최대 2회)
         ─→ (2회 실패) 클로드 최소 패치
         ─→ 뮤즈/버드: 검토 의견(차단 아님, severity=warn)
         ─→ 게이트(gate_v1) PASS ─→ 주열님 승인 ─→ publish lane
```
- **게이트 FAIL이면 어떤 모델도 우회 금지.** 우회 요청은 `needs_human`으로 올린다.
- **한 작업 = 한 주인(lease 소유자)**. 두 모델이 같은 `id`를 동시에 쓰지 못한다(기존 lease 규칙 재사용). 코드 레인 커밋·push는 워커가 `git_push.lock` 안에서만.
- **금지(전 모델 공통, 기존 CLAUDE.md 계승)**: `studio/.env`·`queue/`(워커 전용 쓰기)·`chrome_*_profile/`·`models_*`·`tts_venv/`·`external_studios/`·`kits/`·토큰 파일 접근/출력/커밋.
- **대화 규약**: 채팅 머리말을 정식화 — `[금떵이]`(기획)·`[클로드]`(읽기 전용 문의)·`[작업]`(큐 접수)·`[검토]`(버드·뮤즈 의견, 신규)·`[승인]`(주열님 발행 컨펌, 신규). **접두어 하나 = 라우팅 하나**.

### 3-4. 모델별 논의 공간

| 공간 | 용도 | 비고 |
|---|---|---|
| 채팅방 `issues/1` | 전 구성원 공용·진행 보고 | 공개 → 비밀 금지. 길어지면 월별 이슈 분리 검토 |
| `docs/specs/NNN_*.md` | 설계 논의의 결론(클로드 작성) | 단일 진실 |
| `docs/reviews/` (기존 폴더, 현재 거의 비어 있음) | 버드·뮤즈 검토 의견 | 이름 규칙 `NNN_<role>_review.md` |
| `queue/ledger/events.jsonl` | 결정·상태 전이 기록 | 기계용 |
| `chat/log/` | 채팅 원문 로컬 미러 | 2-4 참조 |

### 3-5. 모델 프로파일·길이 제한·난이도 라우팅

> 수치 표기: **[확정]** = 저장소 코드·실측에서 확인(`local_llm_guard.py` num_ctx 8192, `draft_module_llm.py` gemini 4096토큰 등). **[미확인]** = 저장소에 근거 없음 → 연결·실측 후 채운다. 추측값을 확정처럼 쓰지 않는다. 수치의 원본은 `ai_gateway/routing_config.json`(이 표는 사람용 요약, 바뀌면 둘을 함께 고친다).

#### A. 모델별 프로파일 표 (적합도: ◎ 주력 / ○ 가능 / △ 제한적 / ✕ 금지)

| 모델 | 코딩 | 설계 | 검토 | 입력 컨텍스트 한도 | 출력 길이 제한 | 비고 |
|---|---|---|---|---|---|---|
| **클로드** (`claude -p`, 워커 sonnet/haiku) | ○ 긴급·최소 패치만 | ◎ | ◎ | 대형(모델 사양 따름) [미확인: 실제 상한은 계정·모델별] | 턴 상한 50(light 15) [확정], 설계 작업은 ≤10턴 | 비싼 자원 → 설계·테스트 계약·복합 디버깅에 집중 |
| **Gemini** (무료 API, `gemini_text`) | ◎ 단위 함수 | △ | ○ | [미확인] (큰 편이나 무료 쿼터·분당 제한) | **4096 토큰** (`--max-tokens` 무시) [확정] | 체인 1순위. 300줄+ 모듈 한 번에 생성 불가 |
| **Groq** (무료 API) | ○ | △ | △ | [미확인] | [미확인] | 빠름. 체인 2순위 |
| **OpenRouter** (무료 모델) | ○ | △ | △ | [미확인] (모델마다 다름) | [미확인] | 3순위. 모델 교체 잦음 |
| **NVIDIA** (무료 API) | ○ | △ | △ | [미확인] | [미확인] | 4순위 |
| **로컬 `qwen3:14b`** (ollama) | ○ 규격 내 단위 함수·테스트 | ✕ | △ | **8192** (`num_ctx`) [확정] | num_ctx 안에서 입력과 공유 | 체인 최후 보루, 오프라인 가능. GPU는 `vram_guard`가 조정 |
| **로컬 `gemma4:12b` / `qwen2.5-coder:14b`** | ○ | ✕ | △ | 8192 [확정, 어댑터 고정값] | 위와 동일 | 코딩은 coder 계열 우선, gemma는 요약·한국어 윤문 보조 |
| **네이버 버드** | △ (역할 정의만) | ✕ | ○ 1차 검토 | [미확인 — 연결 방식 확인 필요] | [미확인] | 3-1 주석대로 구현체 없음 |
| **메타 뮤즈** | ✕ | ✕ | ○ 대본·제목 후보, AI티 1차 검수 | [미확인 — 연결 방식 확인 필요] | [미확인] | 발행 결정 금지 |

- **실행 전 자기 점검**: 라우터는 모델 호출 직전 `입력 추정 토큰 ≤ 한도의 70%`(출력 몫 30% 확보)를 확인한다. [미확인] 모델은 보수적으로 **8192 토큰(로컬과 동일)** 으로 간주한다.
- 한도 값이 [미확인]에서 [확정]으로 바뀌면 이 표와 `routing_config.json`에 함께 기록(실측일 포함).

#### B. 길이 초과 방지 규칙

1. **전체 파일 투척 금지.** 대상 파일이 한도 70%를 넘거나 300줄을 넘으면 통째로 프롬프트에 넣지 않는다.
2. **분할 우선순위**: ① 함수/클래스 1개 단위(시그니처+docstring+해당 테스트만) → ② 모듈 단위(공개 인터페이스 요약 + 수정 대상 함수 본문) → ③ 요약본(파일 목록·함수 시그니처·호출 관계는 `graphify query`로 뽑은 지도 발췌).
3. **신규 모듈 한 번에 300줄+ 생성 금지.** 설계 문서에서 함수 단위로 쪼개 순서대로 생성하고, 매 단계 해당 테스트만 통과시킨 뒤 다음으로 간다(출력 4096토큰 절단 방지).
4. **절단 감지**: 출력이 한도 근처에서 끊김(닫히지 않은 코드블록·구문 오류·백틱 3개가 든 문자열 로 인한 블록 오판)이면 **재시도가 아니라 더 작게 쪼개서** 재요청. 같은 크기로 재요청 금지.
5. **컨텍스트 최소 원칙**: 입력 = 작업 봉투 3요소(3-2) + 대상 함수 본문 + 관련 테스트 1~2개. 로그·전체 diff·이력 문서(`CLAUDE_HISTORY.md` 등)는 넣지 않는다.
6. **요약본 전달 시** 원본 경로와 줄 범위를 함께 적어, 받는 모델이 "요약이 전부"라고 오해해 스펙 밖을 건드리지 않게 한다.
7. 분할 결과를 합칠 때의 통합·충돌 해결은 **한 주인(lease 소유자)** 이 한다(3-3).

#### C. 난이도별 자동 라우팅

| 난이도 | 판정 기준(자동 판정 신호) | 1차 담당 | 에스컬레이션 |
|---|---|---|---|
| **L0 단순** | 단일 함수·문서 문구·포맷, 테스트 계약 이미 존재, 변경 ≤50줄 | 로컬 LLM(`qwen2.5-coder`/`qwen3:14b`) | 실패 1회 → 무료 API 체인 |
| **L1 규격 내 구현** | 설계 문서+테스트 계약 있음, 변경 파일 ≤3, 신규 모듈이라도 함수 단위 분할 가능 | 무료 체인 (gemini→groq→openrouter→nvidia→ollama) | 2회 실패 → L3 |
| **L2 검토·창작** | 대본/제목 후보, 한국어 AI티 검수, 린트·테스트 결과 정리 | 뮤즈·버드(연결 시), 미연결이면 gemma4 로컬 | 차단 아님(severity=warn) |
| **L3 복합** | 아키텍처·스키마 변경, 여러 모듈에 걸친 원인 불명 버그, 게이트 판정 검토, 무료 체인 2회 실패 | **클로드** (설계 문서·테스트 계약 작성 또는 최소 패치) | 해결 안 되면 `needs_human` |

- **자동 판정**: intake가 `order_v1`에서 `lane`·변경 대상 파일 수·테스트 계약 유무·`attempts`(실패 횟수)·추정 토큰으로 L0~L3를 계산해 `author.role`을 배정. 테스트 계약이 없으면 **무조건 L3 선행(클로드가 계약부터 작성)**.
- **상향만 자동, 하향은 수동**: 실패·한도 초과 시 L이 올라가고, 내려가는 건 클로드 판단으로만.
- **비용 원칙**: 클로드는 설계·테스트 계약·L3 디버깅에만 쓰고, 구현 코드 대량 타이핑은 계속 금지(개발 역할 분담 절대 원칙 유지).
- **금지**: 어떤 라우팅도 게이트 FAIL 우회·비밀 파일 접근을 허용하지 않는다(3-3 공통 금지 계승).
- **이행**: Phase 1에서는 이 표를 문서·`routing_config.json` 주석으로만 두고(관측), 자동 배정은 Phase 2 이후 intake에 붙인다.

---

## 4장. 단계별 이행 로드맵 (운영 중단 0)

**공통 안전장치**: ① 항상 *추가*부터, 삭제·이동은 마지막 ② 기존 파일 형식 변경 금지(필드 추가만) ③ 각 Phase 끝에 기존 워커 정상(heartbeat·pending 0) 확인 ④ 모든 코드 변경은 CLAUDE.md 원칙대로 *스펙+테스트 계약은 클로드, 구현은 무료 체인* ⑤ 한 Phase는 코드 레인 지시서로 쪼개 `queue/orders`에 `# lane: code`로 투입.

### Phase 1 — "이름 붙이기" (읽기·문서·관측만, 위험 거의 0)
| # | 작업 | 산출 | 위험 |
|---|---|---|---|
| 1-1 | `CLAUDE.md`·`AGENTS.md`의 `shorts-queue\orders` 안내를 "정답 = `queue/orders`, 드라이브는 첨부 우편함"으로 정정 | 문서 2건 | 없음 |
| 1-2 | 스키마 4종 + `plugin_manifest_v1` JSON Schema 파일 추가(`docs/schemas/{order,scene,publish,gate,plugin_manifest}_v1.json`) + 예시 | 문서·샘플 | 없음(실행 코드 미사용) |
| 1-3 | `queue/ledger/events.jsonl` **쓰기 전용 어댑터**(`emit_event()`)를 `studio/alerts.py` 옆에 추가, 워커 전이 지점 3곳(집음·완료·dead_letter)에만 호출. 예외 삼킴 | 모듈 1+테스트 | 낮음(실패해도 본 흐름 무영향) |
| 1-4 | 관제탑에 `events.jsonl` 읽기 소스 1개 추가 | `control_tower_mvp/sources/` 1파일 | 낮음(읽기 전용) |
| 1-5 | 접두어(`[검토]`·`[승인]`) 문서화, 채팅 미러 로컬(gitignore) 저장 | 문서+소규모 | 낮음 |
| 1-7 | **레인 관측**(2-7): 각 단계에 `exec_lane`·실제 GPU 점유 시간을 `events.jsonl`에 기록(강제 없음, 읽기·기록만), 현행 GPU 작업 목록과 겹침(동시 실행) 발생 횟수 집계 | 낮음 |
| 1-8 | **수집기 어댑터**(2-8): `ref_batch`·`radar`·`longform_radar` 끝에 `collect_item_v1` 한 줄 추가(기존 DB 형식 불변) | 낮음 |
| 1-9 | **용량·세션 관측**(2-11·2-12): 로컬 `D:\`·드라이브 사용량과 임시 파일 나이 분포를 집계, 세션·키 점검 결과를 `queue/health/credentials.json` 에 기록(알림만, 삭제·보류·재개 없음) | 낮음(읽기·기록만) |
| 1-6 | **제어 규격 관측 단계**(2-6): `events.jsonl`에 소요 시간·`error_class`·모델 호출 지연 기록, `watchdog`에 `oldest_pending`·`pending` 임계치 **경고만**(차단·자동조치 없음) 추가, 7일 p50/p90 수집 | 모듈 소규모+테스트 | 낮음 |
**완료 기준**: 새 작업 1건이 events.jsonl에 시작→완료로 찍히고, 기존 결과·알림이 그대로. 소요 시간 통계가 쌓이기 시작.

### Phase 2 — "봉투 씌우기" (새 규격을 기존 부품에 어댑터로 연결)
| # | 작업 | 위험 |
|---|---|---|
| 2-1 | `gate_v1` 래퍼: `check_shorts_order`·`anti_ai_check`·`audio_mastering`·`video_precheck` 반환을 `gate_v1`로 감싸 `queue/gates/`에 저장(기존 호출 시그니처 유지) | 낮음 |
| 2-2 | `publish_v1` 집계기: `rendered/*_upload_report.json`·`blog_auto/ledger.jsonl`·`naver_clip_upload_report.json`을 **읽기만** 해서 `queue/publish/<video_id>.json` 생성(역방향 쓰기 없음) | 낮음 |
| 2-3 | `order_v1` 수용: `direct_run`이 `order_v1(lane=video)`도 받도록 별칭 추가(기존 `direct_run_v1` 그대로 통과) + 코드 레인 `lane` 필드 인식 | 중간(워커 검증부 수정 → 테스트 계약 선행 필수) |
| 2-4 | 3D 어댑터: `lane:"3d"` 항목 ↔ `live_macro_bridge/inbox` 변환, `catalog://` 읽기 해석기 | 중간(3d-studio는 별도 트랙, 읽기부터) |
| 2-5 | 알림 통합: `alerts.emit` → `notify`(severity=block만) 연결, kind 신규 5종 추가 | 중간(알림 폭주 방지: 기존 60분 1회 규칙 유지) |
| 2-6 | `heartbeat_v1` 일반화: 채팅 워커·블로그에 하트비트 추가 | 낮음 |
| 2-7 | **오류·응답·지연 제어 적용**(2-6): ① 모델 호출 공통 래퍼(타임아웃 강제 + `model.response` 검증 게이트) ② 서킷 브레이커 `circuit.json` + `fallback_coder` 연동 ③ `error_class` 분류로 fatal 즉시 dead_letter ④ `task_slow`·`queue_backlog` alert 2종 + 텔레그램 block 연결 ⑤ ETA를 1-6 실측 p50/p90으로 보정 | 중간(워커 재시도 경로 수정 → **테스트 계약 선행**, 서킷은 플래그로 끌 수 있게) |
| 2-8 | **실행 레인 분리 적용**(2-7): ① `gpu_slot()` 래퍼 + `queue/locks/gpu.lock`(하트비트·stale 회수·`vram_guard` 흡수) ② 단계 `exec_lane`·`vram_mb_est` 필드 추가(없으면 gpu 취급) ③ GPU 우선순위·aging 큐 ④ CPU/네트워크 레인 세마포어(플랫폼당 1 업로드) ⑤ `status.json`에 `gpu{}` 필드. 플래그 `SHORTS_LANE_SPLIT`로 끌 수 있게 | 중간(워커 스케줄링 수정 → **테스트 계약 선행**: 동시 GPU 2건 불가·락 stale 회수·CPU 레인이 GPU 점유 중에도 진행) |
| 2-9 | **콘텐츠 원장**(2-9): `content_history.jsonl`·`is_duplicate()`·`weights.json`·21시 `content_metrics_2100`. **테스트 계약 선행**: 중복 차단·`held` 재제안·표본<5 가중치 1.0·append-only | 중간 |
| 2-10 | **플러그인 구조**(2-10): `plugins/` 규격·`plugin_manifest_v1` JSON Schema·`studio/plugin_registry.py`(읽기 스캔·ON/OFF·fallback) + `voice_studio` 를 첫 플러그인으로 감싸기. **테스트 계약 선행**(2-10 E 6항) | 중간(코어는 레지스트리 1접점만 추가, 끄면 원복) |
| 2-11 | **용량 분리·자동 정리**(2-11): `config/storage_policy.json`·`studio/storage_janitor.py`(드라이런 2회 후 실삭제)·`storage_janitor_0400` 예약·`drive_quota_warn`/`disk_low` 알림. **테스트 계약 선행**(2-11 5항) | 중간(삭제 동작 → 드라이런·해시 확인·불가침 경로 제외 필수, `SHORTS_JANITOR_APPLY=0` 으로 끌 수 있게) |
| 2-12 | **세션·키 헬스체크**(2-12): `studio/credential_health.py`·`queue/health/credentials.json`·`credential_health_0800` 예약·업로더/LLM 체인 preflight 연결·`needs_login` 보류→`[재개]` 복귀. **테스트 계약 선행**(2-12 E 6항) | 낮음~중간(읽기 점검 위주, 보류·재개는 워커 상태 전이 수정이라 테스트 선행) |
| 2-13 | **단일 CLI**(2-13): `studio/cli.py` 에 `worker`·`queue`·`render`·`publish`·`health`·`janitor`·`bat list` 서브커맨드 추가(기존 `.bat` 은 그대로 둠, 신규 `.bat` 생성 금지). **테스트 계약 선행** | 낮음(추가만) |
| 2-15 | **통합 데몬**(2-15): `studio/daemon.py`·`daemon_services.json`·`queue/health/*.heartbeat.json`·`studio.cli daemon ...`. 처음엔 `SHORTS_DAEMON_MODE=observe`(감시만) → 서비스 1개씩 `manage` 이관. **테스트 계약 선행**(2-15 E 10항) | 중간(기존 작업 스케줄러와 이중 기동 위험 → 섀도 모드·PID 락) |
| 2-14 | **셀프 리스타트**(2-14): `studio/self_restart.py`·`queue/control/restart.request.json`·워커 `draining`/종료코드 75·`[재기동]` 신호·`worker_restarted` 알림. 플래그 `SHORTS_SELF_RESTART` 기본 0(알림만)→안정 확인 후 1. **테스트 계약 선행**(2-14 D 8항) | 중간(워커 수명주기 수정 → 테스트 선행, 플래그로 끌 수 있게) |
**완료 기준**: 영상 1편이 order→gate→publish가 `video_id` 하나로 조회되고, 관제탑에서 한 화면에 보임. 이 기간 기존 업로더·워커 코드 경로는 **그대로** 동작.

### Phase 3 — "정리·단일화" (Phase 2가 2주 이상 안정일 때만)
| # | 작업 | 전제 |
|---|---|---|
| 3-1 | 창구 단일화 강제: 드라이브 브리지 직접 실행 경로 제거(가져오기만 유지), `docs/orders` → `docs/examples/orders` 이동 | 드라이브 경유 직접 실행 0건 확인 |
| 3-2 | 네이버 클립 업로더 2벌 → `studio/uploaders/` 1벌, `tools/` 쪽은 얇은 호출 래퍼 | 양쪽 호출처 grep 전수 + 테스트 |
| 3-3 | 워치독 3종 → 1종(`studio/queue/watchdog.py`)으로 정본화, 나머지 폐기 | 예약 작업 등록 현황 직접 확인 후 주열님 승인 |
| 3-4 | 에피소드 복제 파일(`shorts_*`, `thumb_*`, `finalize_auto_*`) → `shorts_issue_json` + 주문서로 치환 | 에피소드별 렌더 결과 동일성 비교 |
| 3-5 | `publish_*` 8개 모듈 → 발행 레인 하나의 진입점으로 정리 | `publish_bundle` 종료코드 규약 보존 |
| 3-6 | 루트 `.bat` 약 110개를 `scripts/archive_bat/` 로 정리, 루트는 `start/stop`(+선택 `status`) 2~3개만 유지(2-13). 분류(현행/예약 참조/폐기 후보) 목록 먼저 | 삭제 금지·이동만, 목록 승인 후, 예약 작업 참조 전수 확인, 커밋 1개=묶음 1개 |
| 3-7 | 셀프 리스타트 기본 ON(`SHORTS_SELF_RESTART=1`), `24_restart_worker.bat` 은 `archive_bat/` 로 이동(`start/stop` 이 대체) | 2-14 가 2주 이상 오탐·루프 없이 안정 |
**완료 기준**: 새 모델이 와도 "`queue/orders`에 `order_v1`을 넣고 `result_v1`을 받는다" 한 줄로 온보딩된다.

### 롤백 규칙
- Phase 1·2는 *추가*만이므로 해당 어댑터 호출 한 줄을 지우면 원복. 
- Phase 3의 이동·삭제는 **git 커밋 1개 = 변경 1개**로 쪼개 `git revert` 가능하게 한다. `queue/dead_letter/archived/`처럼 옮겨도 `state.json`은 건드리지 않는 기존 규칙 준수.

---

## 5장. 주열님께 확인받을 결정 (코딩 전 필수)

1. **버드·뮤즈**: 어떤 모델/도구이며 어느 창구로 일하나요? (저장소에서 구현체 확인 불가)
2. **채팅 로컬 미러**를 git에 올릴까요? (공개 리포 → 기본은 올리지 않음 권장)
3. **드라이브 브리지**(`G:\내 드라이브\shorts-queue`)를 언제 "첨부 전용"으로 내릴까요? 지금도 쓰는 흐름이 있으면 Phase 3까지 병행.
4. **Remotion·StoryGen·텍스처 처리기**의 실제 위치(이 문서는 추정 표시): `D:\storygen-studio`가 맞는지, Remotion은 `tools/overlay`가 맞는지.
5. **워치독 등록 현황**(`shorts-queue-watchdog` 1분)을 PC에서 직접 확인해 주세요(`Get-ScheduledTask`). 문서만으로 판정 불가.
6. **상품 수집기**: 상품 전용 `radar`가 따로 있나요, 아니면 쇼츠 `radar`(살림·다이소 키워드)를 말씀하신 건가요? 21시 성과 수집은 지금 어디서 하나요(저장소에서 못 찾음)?

## 6장. 부록 — 이번 조사에서 확인한 사실 vs 못 한 것

- **확인함**: 큐 폴더 구조·`state.json` 스키마·lease·워치독 3종·`alerts` kind 목록·`direct_run_v1` 계약·`publish_bundle` 단계·종료코드·`quality_gate` 차단 조건·채팅워커 동작/접두어·3D live_macro 큐 구조·`toolchain.json` 핀·카탈로그 위치·`studio/worker.py`의 `shorts-queue` 후보 이름.
- **못 함/추정**: 스케줄러 실제 등록 여부, 드라이브 폴더 내용, 버드·뮤즈 구현체, Remotion·텍스처 처리기 전용 모듈, 각 `publish_*` 간 정확한 호출 순서(파일 머리말만 확인), 품질 게이트별 현재 임계 수치의 전수 대조.
