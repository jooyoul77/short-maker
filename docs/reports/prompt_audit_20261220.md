# 프롬프트 감사 보고서 (읽기 전용 진단) — 2026-12-20

> 범위: `CLAUDE.md`·`STANDARDS.md`·`docs/CLAUDE_DETAIL.md`·`.claude/settings.json`·`~/.claude/settings.json`·스킬 목록.
> 방법: `/doctor prompt-audit` 는 비대화형 워커 세션에서 실행할 수 없어, 같은 기준(구식·중복·과적용·말→훅 전환)으로 파일을 직접 읽어 수동 진단했다. **어떤 설정·규칙 파일도 수정하지 않았다.** 발행·Prod 승격 없음.
> 선행 조건(나스닥 실렌더·4종 Test): 작업 시점에 ffmpeg/blender/comfy 프로세스가 없고 `rendered/` 에 나스닥·papercraft 산출물 흔적도 못 찾았다. 렌더 완료 여부는 확인하지 못했다. 이 보고서는 파일만 읽으므로 렌더와 충돌하지 않는다.
> 크기 근거: `CLAUDE.md` 7,266B · `STANDARDS.md` 24,645B · `CLAUDE_DETAIL.md` 9,218B. 한국어는 대략 0.4 토큰/바이트로 어림했다(실측 아님).

## 0. 로딩 구조 요약
- 세션마다 자동 로딩: 전역 `CLAUDE.md`→`RTK.md`(453B), 프로젝트 `CLAUDE.md`(≈2.9k 토큰), `MEMORY.md`.
- `STANDARDS.md`(≈9.9k 토큰)는 `@` 임포트가 아니라 "영상 작업 전에 읽는다"로 지시만 된다. 영상 작업 때마다 전체를 읽으면 그만큼 든다.
- 스킬 38개가 `~/.claude/skills` 에 있고, 설명문이 매 세션 목록에 들어간다.

## 1. 제거·경량화 후보

### 1-1 `CLAUDE.md`
| 위치 | 문제 | 제안 |
|---|---|---|
| 맨 위 인용 2개(개발 역할 분담 / 운영 원칙) | 같은 취지(클로드=설계, 구현=무료 LLM)가 **3곳 중복**: `CLAUDE.md` 2개 단락 + `STANDARDS.md §0` + `MODEL_CODING_GUIDELINES.md §0-A`. 날짜도 2026-12-16/12-20 으로 엇갈림 | `CLAUDE.md` 에는 1줄 포인터만. 원문은 `STANDARDS.md §0` 한 곳 |
| 「검수용 기본 폴더」 | `STANDARDS.md §18` 표준 명칭 표(검수 기본 경로)와 중복 | 한 곳만 두고(§18) 나머지는 삭제. 복사는 `preview_copy.py` 가 강제하게 |
| 「작업 전」 첫 불릿(Graphify 사용법) | `docs/GRAPHIFY.md` 와 중복. 게다가 gortex MCP 지침이 이미 코드 탐색을 안내해 **탐색 도구가 두 갈래** | 지도 도구를 하나로 정리(gortex vs graphify) 후 1줄만 |
| 「호출은 판정형 12회·수정형 18회 이내」 | 말로만 된 예산. 지키는지 검증 수단 없음 | 훅/워커 턴 상한(`CLAUDE_MAX_TURNS`)으로 대체(§2 참고) |
| 「파이프라인 상세」 진입 명령 줄 | `CLAUDE_DETAIL.md` 와 일부 중복 | 상세 문서로 이동 |
| cozy_lofi·고정 자산 시안(#393) 불릿 | 특정 작업에만 필요한 폴더 설명. 매 세션 로딩 가치 낮음 | `CLAUDE_DETAIL.md` 로 이동하고 트리거 단어 1줄만 남김 |
| 「워커·테스트·비밀」 2차선(#333) 3줄 | 코드 레인 전용 규칙이 일반 세션에도 로딩됨 | 코드 레인 지시서 템플릿 쪽(워커가 주입)으로 이동 |
| `docs/CLAUDE_HISTORY.md 는 읽지 않는다` | 읽지 말라는 문서를 가리킴. 자체가 낭비 | 파일을 `docs/archive/` 로 옮기면 지시문 불필요 |
| 마지막 줄 「완료 보고는 3줄 이내」 | 유효하나 위치가 흩어져 있음 | 유지(짧음). `RTK.md` 와 함께 보고 형식 한곳에 |

### 1-2 `STANDARDS.md` (24.6KB — 규칙 문서이자 이력 문서가 섞임)
| 절 | 문제 | 제안 |
|---|---|---|
| §0 | `CLAUDE.md` 와 3중 중복 | 이 절만 원본으로 두고 다른 곳은 링크 |
| §6 | "블로그 검사는 다음 단계"(현재 자동 차단 없음) — 구식 표시가 남음 | 현황 확인 후 삭제 또는 갱신 |
| §11 | 말속도 문단이 `Edge SunHi` 기준인데 §18 은 `Edge TTS` 금지·`ko-kr-podcaster-4` 지정 — **서로 모순** | §11 갱신(가장 시급) |
| §11 | `econ_cartoon` 중심 서술인데 §18 은 `econ_cartoon` 신규 사용 금지 | 통합 정리 |
| §13 | 2026-12-08 "하루 흐름" 운영 서술. 현재 워커/지시서 구조와 겹치고 일부 구식(금떵이·수동 지시서 올리기) | 한 단락으로 축약 |
| §14 | 커밋 해시로 고정된 확정 기술 기준(업로더·Ken Burns). 코드·테스트가 이미 보증 | 규칙만 한 줄씩. 해시·경위는 주석/테스트로 |
| §15 | 로컬 `qwen3:14b` 초안 분업 — §0·`MODEL_CODING_GUIDELINES` 와 중복 | §0 로 병합 |
| §16 | 실측 표(2개 대본)·집행 지점 표 = 경위 자료. 규칙 본문보다 길다 | 표는 `docs/specs/` 로 이동, 임계값만 남김 |
| §17 | 블로그 규격 6항 + 예시. 블로그 작업이 아니면 불필요(≈20줄) | 별도 `docs/BLOG_REVIEW_SPEC.md` 로 분리, §17 은 포인터 |
| 「단점·불편 컷」 | 번호 없는 소절 하나가 §17 과 §18 사이에 끼어 있음 + §18 표에 또 중복 | §3 근처로 이동, 표에서는 삭제 |
| §10 | 리틀리 안내 상세(#85). 제품 쇼츠 작업이 아니면 불필요 | `CLAUDE_DETAIL.md` 제품 쇼츠 절로 이동 |

### 1-3 스킬·플러그인
- `~/.claude/skills` 38개 중 영상 파이프라인과 무관해 보이는 것: `apple-design`·`article-to-art`·`gepeto`·`pinokio`·`synced`·`deep-research`(플러그인 `anthropic-skills:deep-research` 와 이름 중복) 등. 자주 안 쓰면 설명문이 매 세션 목록 토큰만 먹는다. 쓰는 것만 남기고 나머지는 비활성화 검토.
- gortex 스킬 20여 개는 서로 설명문이 비슷하다(`gortex-explore`/`gortex-debug`/`gortex-impact`/`gortex-safe-edit`…). MCP 서버 지침이 이미 같은 내용을 담으므로, 자주 쓰는 3~4개만 노출하는 것을 권한다.
- 프로젝트 `.claude/skills` 는 `reverse-video` 1개뿐인데 플러그인 `rea-video` 와 역할이 겹친다.

## 2. 말(`MUST`/`금지`) → 훅(`exit 2`)·`deny`·게이트로 잠글 하드 룰

현재 `.claude/settings.json` 은 gortex MCP allow 만 있고 **`deny` 규칙·프로젝트 훅이 하나도 없다.** `~/.claude/settings.json` 의 훅도 `rtk hook claude` 1개뿐이다. 아래는 지금 문장으로만 있는 규칙이다.

| # | 규칙(현 위치) | 잠글 방법 | 근거·비고 |
|---|---|---|---|
| 1 | 불가침 파일 읽기·쓰기 금지: `studio/.env`·`queue/`·`chrome_youtube_profile/`·`models_*`·`tts_venv/`·`external_studios/`·`kits/`·토큰 파일 (CLAUDE.md) | `permissions.deny` 에 `Read(studio/.env)`·`Edit/Write(queue/**)`·`Read(chrome_youtube_profile/**)` 등 | 비밀 유출 방지. 말로 두는 가장 위험한 규칙 |
| 2 | 값을 출력하지 않는다(비밀) | `PreToolUse` 훅: `cat`·`type`·`Get-Content` 대상이 `.env`/토큰이면 `exit 2` | deny 로 못 막는 셸 우회 차단 |
| 3 | 무단 발행 금지, 외부 공개 발행은 1탭 컨펌 후에만 (§18·CLAUDE.md) | `deny`: `Bash(python youtube_uploader.py:*)`·`naver_clip_uploader`·`naver_blog_poster`·`littly_sync`. 승인 후에만 워커가 실행. 업로더 코드는 업로드 게이트 PASS + `approved` 플래그 없으면 `exit 2` | 금전·계정과 함께 3대 컨펌 항목 |
| 4 | `--skip-qc` 금지 (§18) | 훅이 명령줄에서 `--skip-qc`·`--skip-preview` 감지 시 `exit 2`. 근본책은 옵션 자체 제거 | 이번 조사에서 `.py` grep 에 `--skip-qc` 가 잡히지 않았다. 옵션이 이미 없으면 §18 표 행은 삭제 가능. 있으면 코드에서 제거 |
| 5 | 롱폼 10분+ 전체 렌더 전 `--approve-preview` (§9) | 이미 코드가 종료 코드 3 으로 막음 — 유지. 다만 `--skip-preview`(비권장 우회)는 훅 차단 | 말(비권장)→게이트로 승격 |
| 6 | 업로드는 업로드 게이트 PASS 일 때만 (CLAUDE.md) | 업로더 진입부에서 게이트 리포트 확인 후 실패 시 `exit 2` | 이미 일부 구현, 우회 경로 점검 필요 |
| 7 | 손 클로즈업 AI 생성 금지 (§3) | `quality_gate` 로 이미 FAIL — 문서에서는 한 줄만 | 게이트가 원본. 문서 설명 삭제 |
| 8 | 낡음·황변 프롬프트 금지(§18·단점 컷) | `quality_gate.check_worn_prompts` 가 이미 존재. 문서 중복 삭제 | 동일 |
| 9 | 컷 길이·첫 컷·4초 정지(§1·§7) | `quality_gate` 로 이미 FAIL. 문서는 수치 표로 축약 | 동일 |
| 10 | AI 번역투·`~다`체 금지(CLAUDE.md·§16) | `anti_ai_check`·`script_builder.BANNED` 가 있음 → 렌더 진입 시 fail 이면 중단(현재는 경고) | §16 표는 "경고" 인데 하드 룰로 승격할지 주열님 판단 필요 |
| 11 | `git push` 는 락 스크립트로(CLAUDE.md) | `deny`: `Bash(git push:*)` + `allow`: `Bash(python tools/git_push_locked.py:*)` | 락 없이 푸시하는 사고 방지 |
| 12 | 코드 레인 지시서는 커밋·push 하지 않는다 | 코드 레인 worktree 에 `deny: git commit/push` | 워커가 대신 하므로 안전 |
| 13 | `backup/pre-139` 푸시 금지(메모리) | `pre-push` 훅(`.git/hooks` 는 현재 샘플뿐)에서 해당 브랜치면 `exit 1` | 메모리 규칙을 코드로 |
| 14 | 텍스트 파일 UTF-8 BOM 없이 | 커밋 전 훅/`pytest`: BOM 검출 시 실패 | 말로 두기엔 반복 사고 항목 |
| 15 | 호출 횟수 12/18회 이내 | 워커 `CLAUDE_MAX_TURNS`(50)·`CLAUDE_LIGHT_MAX_TURNS`(15)와 불일치. 숫자를 한 곳으로 | 말과 설정값이 다름 |
| 16 | 용어 통일(`StoryGenNews`·`Qwen3-TTS Sohee` 등, §18 표) | 지시서 린트 스크립트: 금지어(`econ_cartoon` 신규·`Edge TTS`)가 새 지시서에 있으면 경고 | 금지어표 자체는 린트 목록으로 이전 |

참고: 위 deny·훅 제안은 **제안만** 한다. 적용은 주열님 승인 후 별도 작업으로 한다.

## 3. 예상 토큰 절약 (어림치, 실측 아님)
| 조치 | 절감 |
|---|---|
| `CLAUDE.md` 중복·특수 작업 불릿을 상세 문서로 이동 (7.3KB → 약 4.5KB) | 세션마다 약 1.1k 토큰 |
| `STANDARDS.md` §0·§13·§15 병합/축약, §16 표·§17·§10 분리 (24.6KB → 약 12KB) | 영상 작업 1회당 약 5k 토큰(문서 전체를 읽을 때) |
| 구식·모순 정리(§11·§6·§14) | 토큰보다 **오작동 감소**가 이득(모순된 지시가 렌더 설정을 흔듦) |
| 스킬 설명문 정리(38개 → 필요한 것만) | 세션마다 수 백~1.5k 토큰(설명문 길이에 따라) |
| 말 규칙 → deny/훅/게이트 | 문장 삭제분 약 0.5~1k 토큰 + 위반으로 인한 재작업 비용 감소 |
| **합계** | 세션 시작 약 1.5~2.5k, 영상 작업 1회당 추가 약 5k 안팎 |

## 4. 권장 순서 (주열님 승인 시)
1. `STANDARDS.md` §11 vs §18 모순 해소(제일 급함).
2. 비밀·발행·push 를 `deny` + 훅으로 잠금(§2 의 1~3, 11).
3. `CLAUDE.md` 중복 제거, `STANDARDS.md` 분리.
4. 스킬 정리.
