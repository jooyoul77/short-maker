# 마스터 플레이북 — 영상 · 블로그 · 4채널 업로드 · 환경 통합 (2026-12-30)

> 근거: `CLAUDE.md`, `STANDARDS.md`, `docs/owner_profile_20261230.md`, `docs/system_software_env_inventory_20261230.md`, `docs/installed_oss_inventory.md`, `docs/complete_project_oss_list_20261230.md`와 실제 존재하는 스크립트.
> 확인하지 못한 것은 추측하지 않고 `미확인`으로 적었다. 키·토큰 값은 적지 않았다.

---

## 1장. 주열님 목표 · 역할 분담 · 원칙

- **본업:** 엔터프라이즈 리눅스 백업·DR 운영(Bareos + ReaR, NetBackup/AD DR). AWS SAA-C03 취득(2026-11).
- **개인 프로젝트:** 집 PC(RTX 4070 SUPER)에서 콘텐츠·수익 파이프라인을 운영한다.
  - 유튜브 3채널: `오늘의 리빙픽` · `숫자로 읽는 세상` · `infra-tech-kr 기술노트`
  - 네이버 블로그 · 구글 블로거 · 네이버 클립 · 쿠팡파트너스/리틀리
- **북극성:** 52세 전 월 300만 원 자동 수익. 블로그·파트너스 수익은 전액 DCA 적립한다.
- **철학:** 무료·오픈소스·로컬 우선. "쉽게 배포·수정·삭제가 목적이고, 채널 퀄리티가 다임." 90% 안정 + 근본 수정.
- **역할 분담:**

| 누가 | 하는 일 |
|---|---|
| 클로(Claude) | 설계·스펙·작업 분할·최종 감리. 구현은 직접 하지 않는다(예외: 긴급 패치, 무료 모델 2회 실패) |
| 무료 모델·로컬 LLM | 초안·구현·반복·테스트/QA. 호출은 `python -m studio.fallback_coder`, `python -m Test.parallel_orch.free_chain --task "..."` |
| 주열님(+피클) | 방향 결정, 시안 컨펌 |

- **원칙:**
  - WIP=1, 토큰 절약 제1원칙(무료 먼저, 반복은 코드·게이트로 자동화).
  - **1탭 컨펌 필수 3종:** 외부 공개 발행, 금전·결제, 계정 로그인·삭제. 공개·실글 삭제·상품 교체도 사전 확인한다.
  - 증거 없으면 완료 금지. 2회 실패하면 원인 보고 후 중단한다.
  - `QA`/`Prod` 단계에서는 코드를 수정하지 않는다. 검증기 바이패스도 금지다.
  - Audio-First, `S10+` 뮤즈 대본 우선.
  - 블로그·쇼츠에 AI 간접 화법(`~다고 해요`), 내부 메모·번호·변명 문구 금지. 저작권 음악 금지.
  - 기본 API나 headless 수집이 막히면 우회하지 않는다. 정상 로그인된 PC 다이브(`gui_agent_v2` 실제 Chrome)나 `S10+`(`mobile_agent`)로 바로 전환한다.
  - 시안 단계는 HTML/CSS/SVG만 쓴다(Remotion·Blender·VoxCPM2 금지). 주열님이 "OK / 본 영상 가자"라고 해야 본 제작을 시작한다.
  - 검수용 완성본은 `D:\shorts_preview\`에 복사한다(`python tools/preview_copy.py`). 시안은 `python scripts/send_preview_tg.py "캡션" 파일`로 `TG_TOPIC_PREVIEW`에 보낸다. 발송은 공개가 아니다.

---

## 2장. 영상 제작 파이프라인 (채널별)

### 공통 뼈대
- 새 영상은 주문서 JSON(`shorts-queue\orders\`)만으로 만든다. 무인 워커 `studio/worker.py`가 큐를 처리한다.
- 진입 명령: 제품 쇼츠 `python -m studio.pipeline.focus_short 주문서.json`, 카툰 `econ_cartoon/render.py --ep <id>`, 통계 롱폼 `python -m stats_longform.longform_render`.
- TTS는 `focus_short.make_voice()`가 `studio/pipeline/number_ko.py`의 `normalize_tts_text`로 가격·수량을 한글 읽기로 바꾼다.
- 품질 게이트는 `ai_gateway/quality_gate.py`다. 대본 AI 티 검수는 `python -m ai_gateway.anti_ai_check "대본"`이다.
- 기준 문서: `BRAND_DESIGN_SYSTEM.md`, `STANDARDS.md`, `docs/SCRIPT_HUMANIZER_RULES.md`, `docs/HUMANIZE_KR.md`, `3D_BUILDING_SPEC.md`.

### A. `숫자로 읽는 세상` (경제 뉴스 쇼츠)
```
주제 → S10+ 뮤즈 대본 → HTML 시안(주열님 OK) → Audio-First(VoxCPM2 + clean_ref)
     → Remotion CNN 6컷 / ECharts 차트 / (필요 시) Blender 5.2.6 3D
     → QC(quality_gate) → D:\shorts_preview 복사 → 1탭 확인 → 업로드
```
- 경제 CNN 렌더 표준: 6컷, 전환 10프레임, 임의 분할 금지.
- 시안 폴더 예: `Test/sian_20261227_econ_muse_cnn`, `Test/sian_20261226_us10y*`.
- 업로드: `youtube_uploader.py`. 업로드 게이트가 PASS일 때만 실행한다.
- 3D가 필요한 건은 `3D_BUILDING_SPEC.md` 수치만 따른다. 도구는 `studio/blender_kit`과 Blender `D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe`다.
- ECharts 연결 코드 위치는 **미확인**이다.

### B. `오늘의 리빙픽` (제품 쇼츠)
```
상품/리뷰 → 실사·공식 이미지 레일(본체 고정, 배경만 교체) → S10+ 뮤즈 대본
          → Audio-First → 렌더(focus_short / product_engine) → QC → 1탭 확인 → 업로드 + 리틀리 번호
```
- 렌더 전에 대본 전문과 스틸 시트를 먼저 보고한다(컨펌 규칙).
- 쿠팡·네이버 클립은 공식 제공 이미지를 최대한 쓰고 실후기를 넣는다. AI 간접 화법은 0건이어야 한다.
- 사진 배분은 `assign_shots`로 한다(4컷 재사용 금지).
- 관련 코드: `studio/pipeline/product_engine.py`, `product_hooks.py`, `real_photo.py`.

### C. `infra-tech-kr 기술노트`
- 확인된 것: 구글 블로거 `infra-tech-kr` 글 발행 경로(3장 참조).
- 영상 제작 방식은 **미확인**이다.

### D. `Cozy Block Lofi`
- 확인된 것: `cozy_lofi/` 폴더에 `voxel_attic.py`, `stargaze_episode.py`, `auto_upload.py`, `pack_video.py`가 있다. 규칙은 `cozy_lofi/README.md`다.
- 사용 방식 요약: voxel 풍 씬을 렌더하고 `pack_video.py`로 묶은 뒤 `auto_upload.py`로 올린다. 세부 흐름은 **미확인**이다.

---

## 3장. 블로그 · 텍스트 업로드 파이프라인

### 3-1. 네이버 블로그 (`ohjooyoul`)
```
초안 생성 → HTML 시안 검수(.html 원본을 TG_TOPIC_PREVIEW 로 발송) → publish_precheck
         → 1탭 확인(올려) → 업로드 / 수정 / 삭제 → naver_blog_poster.py 검증
```
- 초안 규칙: 쿠팡 공식 이미지, 실사용 후기 필수, 200자 1인칭. AI 간접 화법과 내부 메모는 금지다. 파트너스 대가성 문구를 넣는다.
- 미리보기 `.html`과 실제 업로드 본문/PNG는 같은 빌드에서 만든다. 주열님이 OK한 파일과 다른 파일은 올리지 않는다.
- 코드: `naver_blog_poster.py`(`validate_post` 검증), `tools/naver_blog_ops.py`(채널 어댑터 경유). 파트너스 링크가 없으면 상품 글은 차단된다(`channel_current.set_draft`의 "파트너스 링크 먼저").

### 3-2. 구글 블로거 (`infra-tech-kr`)
- `Blogger API v3`를 쓴다. 브라우저는 열지 않는다(0회). 인증은 `secrets/google/token.json`이다.
- 모드는 `isDraft`(초안)와 `live`(공개) 두 가지다.
- 코드: `tools/blogger_blog_ops.py`(create/update/delete), `tools/publish_blogger_once.py`, `tools/update_blogger_post.py`, `scripts/blogger_delete_one.py`.
- 현재 `token.json`의 스코프는 `blogger` 하나뿐이다(6장 참조).

### 3-3. 네이버 클립 (`@livingpick26`)
- **`draft`(임시저장): 지원·실기 검증 완료.** 2026-12-29에 카테고리·쇼핑커넥트 상품 카드·검토 화면까지 확인했다. 작업 요청서의 "3/3 검증"은 코드 주석으로 일부만 확인했다.
- **`live`(실제 공개 업로드): 미구현.** `ChannelOps`의 `naver_clip`·`youtube` 어댑터는 `dry_run`만 구현돼 있고, 실행은 `not_wired`로 차단된다. 업로더에 `naver.me` 링크를 찾는 코드는 있지만, 공개 업로드 후 링크를 추출하는 흐름이 실제로 돌았다는 증거는 **미확인**이다.
- 코드: `studio/uploaders/naver_clip_uploader.py`(MODES에 `draft`, `publish` 등). 로그인이 풀리거나 2단계 인증이 걸리면 재시도 없이 `needs_login`(종료 2)으로 끝낸다.
- 주의: 파일을 고르는 순간 서버에 초안이 생긴다. 실행 전후로 콘텐츠 목록을 비교해 우리가 만든 초안만 정리한다(`docs/naver-clip.md`).

---

## 4장. 4채널 통합 `ChannelOps` · 성과 추적 · 자동화

### 4-1. ChannelOps
- 대상 4채널: `naver_blog`, `blogger`, `naver_clip`, `youtube`.
- **단일 슬롯:** 채널마다 `state/current/<채널>.json` 하나(`tools/channel_current.py`). 슬롯은 항상 하나만 있다.
- **3마디**(`tools/tg_three_word.py`): `올려` / `시안 다시` / `지워 줘`. 말머리로 채널을 정한다(예: "블로거 올려"). 말머리가 없으면 가장 최근에 갱신된 슬롯을 쓴다. 이 단계는 1탭 컨펌 버튼을 만들거나 작업을 등록하는 데까지만 한다. 공개·삭제는 버튼 콜백(`tools/tg_publish_approval.py`)이 실행한다.
- **precheck:** `tools/publish_precheck.py`가 버튼 발송 전에 검증한다. 터질 버튼은 발송을 막는다.
- **mode 2개:** `draft`(기본, 임시저장·비공개)와 `live`. `live`는 blogger·naver_blog만 실제 공개한다. 기본값이 안전하다.
- **통합 진입점:** `tools/channel_ops.py`의 `dispatch(channel, action, payload, confirm_title, dry_run=True, mode='draft')`. `update`와 `delete`는 `confirm_title` 가드를 통과해야 하고, `url:null` 결과는 차단된다.

### 4-2. 성과 추적
- `yt-metrics-2040`: 매일 20:40 `tools/yt_api_metrics.py`. YouTube Data API v3 읽기 전용이고, 공개 데이터는 `YOUTUBE_API_KEY`로 읽는다.
- 피클 21:00 추적: 작업 요청서에서 언급된 항목이다. 이 저장소에서 스케줄러 등록이나 코드 근거를 찾지 못해 **미확인**이다. 피클 연동 코드는 `tools/tg_pickle_claude_relay.py`, `tg_pickle_direct.py`, `pickle_invite_fix.py`가 있다.
- 그 밖: `livingpick-health`(20:00), `blog-index-check`(09:30), `blog-auto`(08:00).

### 4-3. 텔레그램 토픽 구조
코드에서 확인한 `TG_TOPIC_*` 이름: `PREVIEW`(🎬 검수 미리보기), `PUBLISH`, `OPS`, `ALERTS`, `QUEUE`, `VIDEO`, `REVENUE`, `LAB`, `CHAT`, `SYSTEM`, `WARROOM`, `CLAUDE_DIRECT`, `PICKLE_CLAUDE`. 라우팅은 `tools/tg_topic_router.py`가 맡는다.

### 4-4. 브리지 · 스케줄러
- 브리지: `tools/telegram_bridge.py run`(텔레그램), `tools/mini_bridge_api.py`(127.0.0.1 바인딩, 외부 노출은 `tailscale funnel`). Tailscale 1.98.4가 실행 중이다.
- 상시 프로세스: 무인 워커, 관제 탑(streamlit :8501), Ollama(:11434), ComfyUI(:8188), Chrome 디버그 프로필(:9222).
- 작업 스케줄러(사용자 등록분):

| 시각 | 작업 |
|---|---|
| 로그온 | `shorts-queue-worker`, `shorts-telegram-bridge`, `shorts-mini-bridge`, `control-tower-mvp` |
| 1분 / 10분마다 | `shorts-queue-watchdog` / `ShortsWorkerWatchdog` |
| 03:30 · 04:10 · 04:30 | `shorts-radar-daily` · `shorts-longform-radar` · `shorts-ref-batch` |
| 05:00 | `shorts-git-backup-0500` |
| 06:50 · 07:00 | `shorts-login-preflight-0650` · `shorts-daily-points-0700` |
| 08:00 · 09:30 | `blog-auto` · `blog-index-check` |
| 20:00 · 20:40 | `livingpick-health` · `yt-metrics-2040` |
| 09:00~22:05 | `PointBot_Morning`, `PointBot_Live_*` (`C:\point-bot`) |

---

## 5장. 하드웨어 · LLM 라우팅 · 오픈소스 핵심 지도

### 하드웨어
Windows 11 Home · Ryzen 5 7600 · RAM 31.1GB · RTX 4070 SUPER 12GB · C: 여유 36.3GB · D: 여유 86.5GB · G: 여유 2.3GB.
S10+(`192.168.219.119:5555`, adb 연결됨)가 실기기 폴백이다.

### LLM 라우팅
| 층 | 모델 | 용도 |
|---|---|---|
| L2 | Claude (`sonnet`, light 작업은 `haiku`) | 설계·감수 |
| L1 | 무료 API 체인 | 구현·초안·QA |
| L0 | Ollama `qwen3:14b`, `gemma4:12b` | 무료 API 실패·오프라인·보안 시 |

- `fallback_coder`: gemini → groq → openrouter → nvidia → ollama.
- `free_chain`: gemini → gemini_2 → nim → groq → openrouter → ollama → claude.
- 콘텐츠 라우팅(`ai_gateway/routing_config.json`): 대본 `gemma4_12b → qwen3_5_9b` / 이미지 `z_image_turbo → flux1_schnell` / 음성 `qwen3_tts → edge_tts`(본 제작 TTS는 VoxCPM2).

### 오픈소스 핵심 지도
| 영역 | 핵심 도구 |
|---|---|
| 렌더 | Remotion 4.0.550, HyperFrames + GSAP, FFmpeg 9.1, ECharts |
| 3D | Blender 5.2.6, MPFB, `studio/blender_kit`, CC0 에셋 `D:\tools\3d-studio` |
| 음성 | VoxCPM2(주력), Qwen3-TTS, edge-tts, faster-whisper, qwen-asr(정렬) |
| 이미지·영상 | ComfyUI 0.47.0 (flux1-schnell, ltx-video) |
| 로컬 LLM | Ollama 0.40.24 |
| 자동화 | Playwright 1.65.3, selenium, adb, Tailscale, Chrome 디버그 프로필 |
| 수집 | yt-dlp, PySceneDetect 등 |

세부 목록 3종:
- `D:\shorts-maker\docs\system_software_env_inventory_20261230.md` (하드웨어·소프트웨어·LLM·스케줄러)
- `D:\shorts-maker\docs\installed_oss_inventory.md` (블렌더 생태계·영상·음성·이미지 도구 상태표)
- `D:\shorts-maker\docs\complete_project_oss_list_20261230.md` (D:\ 전체 경로 전수)

---

## 6장. 아직 미완 · 주의할 점 (실제 확인한 것만)

| 항목 | 상태 |
|---|---|
| 구글 드라이브(G:) 여유 | **2.3GB.** 대용량 복사 금지 |
| `secrets/google/token.json` 스코프 | 확인 결과 **`blogger` 하나뿐**이다. YouTube 스코프가 없다. YouTube OAuth가 필요한 작업은 재로그인이 필요하다(1탭 컨펌 대상). 지표 수집은 API 키로 처리하므로 영향이 없다 |
| `naver_clip` `live` | **미구현.** `draft`까지만 지원하고 `not_wired`로 차단된다 |
| `youtube` 어댑터 | `ChannelOps`에서는 `dry_run`만 구현돼 있다. 실제 업로드는 기존 `youtube_uploader.py`를 쓴다 |
| `google-keys` env | `shorts-queue`에 `google-keys-*.env` 파일이 **현재 없다**. `studio/env.py --import`는 최신 파일이 있을 때만 동작한다. `GEMINI_API_KEY_2`, `DASHSCOPE_API_KEY`도 `.env`에서 확인되지 않았다 |
| 피클 21:00 추적 | 근거 코드·스케줄러를 못 찾았다. **미확인** |
| Remotion 위치 | 인벤토리 기준 `sm\engines\remotion`, `studio\fusion\remotion`. Playwright 브라우저 바이너리 설치 여부는 **미확인** |
| 디스크 | C: 36GB, D: 86GB로 넉넉하지 않다 |
| Blender 경로 | 주경로만 존재한다. 코드가 참조하는 나머지 두 경로는 없다 |
