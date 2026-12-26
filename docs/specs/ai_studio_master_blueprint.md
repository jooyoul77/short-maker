# AI 스튜디오 마스터 설계서 (1장) — 3채널 운영 단일 기준표

> 주열님 지시(2026-12-26): "시스템은 어떻게 되는지 다 정리해서 가자."
> 원칙: **새로 개발하지 않는다. 이미 있는 자산만 연결한다.** 세부 규칙은 각 원본 문서가 기준이고, 이 문서는 지도(색인)다.

## 1. 4단 공용 파이프라인 (모든 채널 공통)

| 단계 | 하는 일 | 쓰는 기존 자산 | 사람 손 |
|---|---|---|---|
| ① AI 편집국 단톡방 | 소재·훅·각도 합의 (무료 LLM 체인이 초안, 클로드는 구조·감수) | GitHub 채팅방 `jooyoul77/short-maker#1`, `tools/telegram_bridge.py`, `scripts/github_chat_worker.py`, `docs/specs/EDITOR_FIRST_READER_4STEP.md` | 지시만 |
| ② 데이터·2출처 검증 | 수치·사실을 2개 출처로 대조, 근거 없는 수치 삭제 | `docs/specs/396_claim_check.md`, `ai_gateway/quality_gate.py`, `docs/SCRIPT_HUMANIZER_RULES.md`, `docs/HUMANIZE_KR.md` | 없음 |
| ③ 연출표 JSON | 채널별 연출표로 렌더 (아래 표) | 주문서 `shorts-queue\orders\*.json`, `studio.pipeline.focus_short`, `econ_cartoon/render.py`, `stats_longform`, `naver_blog_poster.py` | 없음 |
| ④ 1탭 승인·발행 | QA PASS 산출물만 큐 등록 → 주열님 승인 1회 → 발행 | `scripts/approved_publish.py` (enqueue → approve → run, 기본 dry-run, 승인 TTL 24h), `tools/preview_copy.py`(검수본 `D:\shorts_preview\`) | **승인 1탭** |

③ 연출표 종류: 쇼츠 **R01~R10** 컷 표 / 네이버 **부의남자 5단** 글 구조 / 블로거 **IT 데모** 글.
(R01~R10·부의남자 5단의 세부 수치는 `STANDARDS.md`·`BRAND_DESIGN_SYSTEM.md`·`docs/blog-auto.md` 를 따른다. 이 문서에 복제하지 않는다.)

## 2. 채널 역할 분리표

| 채널 | 역할 | 형식·톤 | 연출표 | 발행 경로 | 금지·제한 |
|---|---|---|---|---|---|
| **오늘의 리빙픽** | 제품 추천 쇼츠 | 유튜브 쇼츠 + 리틀리 | R01~R10 | `youtube_uploader.py`, 리틀리(`chrome_littly_profile`) | 가격·수량 한글 읽기, CTA 는 "설명란·고정댓글" |
| **숫자로 읽는 세상** | 경제·통계 | CNN 스타일, 딥네이비 | 6컷·전환 10프레임 | `approved_publish.py` (일부공개 → +1h 공개) | 6컷 임의 분할 금지, 1포인트 차트 |
| **네이버 블로그** | 부의남자 5단 글 | safe 모드, **직링크 0** | 5단 구조 | `naver_blog_poster.py`, `naver_clip_uploader` | 직링크 금지, 200자 1인칭 |
| **infra-tech-kr** | IT 데모 글 + GitHub 고스타 데모 | 블로거 IT 데모 | 데모 글 | `approved_publish.py`(blogger), GitHub | 새 기능 개발 금지, 있는 데모만 연결 |

## 3. 현재 상태 (솔직 표기 — 이 세션에서 직접 실행 확인한 것만 ✅ 로 쓰지 않음)

| 항목 | 상태 | 근거·메모 |
|---|---|---|
| 채팅방 → 워커 접수(`github_chat_worker`) | ✅ 가동 중 | 이 지시가 이 경로로 접수됨 |
| 승인 발행 큐 `approved_publish.py` | ✅ 코드 존재 | enqueue/approve/run 구현. 실제 발행은 승인 후 `--execute` 만 |
| 품질 게이트·2출처 검증 | ✅ 코드 존재 | `quality_gate.py`, `396_claim_check.md` |
| `telegram_bridge` | ⏳ 가동 여부 미확인 | 코드는 있음(`once`/`run`). 상주 프로세스 점검 필요 |
| 크롬 9222 분리(작업용/로그인용) | ⏳ 대기·미완 | 프로필은 `chrome_youtube_profile`·`chrome_littly_profile` 로 분리돼 있으나 9222 포트 분리는 확정 안 됨 |
| `S10+` 뮤즈 브릿지 | ⏳ 대기·미완 | `docs/reports/338_muse_ember_report.md` 참고, 상시 연결 미확인 |
| `naver_blog_delete`(삭제) | ⏳ 미완 | 전용 스크립트 확인 안 됨(블로거 쪽은 `blogger_delete_one.py` 존재). 삭제는 1탭 컨펌 대상 |
| `git push` | ⏳ 조건부 | 일반 지시서는 `tools/git_push_locked.py` 사용, 코드 레인은 워커가 대신 push |
| 네이버 블로그 자동 발행 | ⏳ 로그인 풀림 시 `needs_login` 로 중단 | 재시도 없이 종료가 규칙 |

## 4. 단순화 원칙

| 구분 | 규칙 |
|---|---|
| 1탭 승인 유지 | 외부 공개 발행(유튜브·블로그·리틀리), 금전·결제, 계정 로그인·삭제 — **이 3종만** |
| 무컨펌 자율 | 코드 수정, 테스트, 렌더, 데몬 재기동, 오류 복구, 커밋·푸시, 정리·이관 |
| 조회·삭제·재시작 | 최소 변경. 새 기능·옵션 추가 금지, 기존 스크립트 그대로 호출 |
| 규칙이 갈릴 때 | `BRAND_DESIGN_SYSTEM.md` · `STANDARDS.md` · `SCRIPT_HUMANIZER_RULES.md` · `HUMANIZE_KR.md` 4개가 유일 기준 |
| 이 문서 갱신 | 상태표(§3)만 바꾼다. 파이프라인·채널 구조를 바꾸려면 코드와 원본 문서를 먼저 고친다 |

스킵·미확인 / 리스크: §3 의 ⏳ 항목은 코드 존재만 확인했고 실제 가동은 직접 점검하지 못함. R01~R10 원문 위치는 검색 시간초과로 확인 못 함.
