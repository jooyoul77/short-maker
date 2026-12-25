# 집 PC 워커 속도 업 — 병목 진단 + 병렬 트랙 설계 (2026-12-25 완료 로그 기준)

범위: 진단·설계 문서만. 실행 중 Prod 워커(PID 35576)·`queue/`·코드 무변경.
집계 출처: git 커밋 이력 `[queue] processing/done/failed` 261건 + `[chat] 작업 접수` 131건(시각), `chat/worker.log`, `output/worker/status.json`.
한계: `queue/`·`studio/queue/`는 읽기 금지라 지시서 본문·StoreRunner 소스는 보지 않았다. 작업 종류는 **소요시간 구간**으로 나눴다(렌더/코드/조회를 본문으로 분류한 값이 아님).

## 1. 오늘 병목 Top 5

### 핵심 수치
| 항목 | 값 |
|---|---|
| 처리 task | 127건 (done 124 · failed 3), 재시도 포함 |
| 작업 시간 합 | 738분 (12.3시간) |
| 겹쳐 돈 시간 | **0분** — 구간 합집합 = 합계 = 738분. 오늘은 사실상 **완전 직렬** |
| 접수→시작 대기(평균/중앙) | **40.7분 / 44.8분** (123건) |
| 중앙값 / p90 소요 | 3.3분 / 14.0분 |
| 로컬 LLM 답글 | 68건 (이미 0토큰 분업), 집 PC 클로드 133건 |

### 소요시간 분포 (렌더·코드·조회·대기)
| 구간 | 건수 | 합 | 점유 | 성격(추정) |
|---|---|---|---|---|
| < 1분 | 20 | 14분 | 2% | 조회·adb·메모·상태 확인 |
| 1~5분 | 66 | 192분 | 26% | 문서·소규모 수정·pytest 1~2개 |
| 5~15분 | 29 | 225분 | 31% | 코드+테스트, 시안 |
| 15~30분 | 8 | 157분 | 21% | 큰 코드·짧은 렌더 |
| 30분+ | 4 | 150분 | 20% | 렌더(34~45분) |
| 대기 | — | 평균 41분/건 | — | 작업 시간의 약 13배 |

### Top 5
1. **직렬 큐 자체 (원인 불명 아닌 구조)**: 합집합=합계. 건당 중앙값 3분인데 대기 중앙값 45분. 짧은 단건(≤2분) 31건의 평균 대기 **40분, 최대 84분**, 합계 **약 20.9시간**의 대기. 작업이 아니라 줄서기가 시간을 먹는다.
2. **head-of-line 장기 점유 4건 (150분, 20%)**: 
   - 20:57~21:42 `8065268086` (45분, done) — 뒤에 선 단건 2건 대기
   - 11:28~12:08 `8052825856` (40분, done) — 직후 시작된 단건 7건이 평균 약 69분 대기(대기엔 앞선 줄도 포함)
   - 18:20~18:55 `8062074368` (34분, **failed**) → 같은 task 가 18:57~19:22 에 25분 더 재실행
   - 07:28~07:59 `8047997981` (31분, **failed**) → 08:04~08:21 재실행 17분
3. **실패·재시도 낭비**: failed 3건 87분 + 같은 task 재실행(4건 중복 `processing`). 실패 시점까지 락을 잡고 있다가 재시도로 줄 맨 뒤가 아니라 **바로 이어서** 다시 점유.
4. **15~30분 중간급 8건(157분)**: 렌더도 아닌데 락을 길게 잡는 코드·시안 작업. 코드 레인(`# lane: code`)이 있어도 쓰는 task 가 적다.
5. **라우터가 side 로 거의 못 보냄**: `lane_router.route` 는 `MAIN_PATHS`(`d:/shorts-maker`, `studio/`, `tests/`, `scripts/`)가 본문에 한 번만 나와도 `lane_gpu`. 우리 task 본문은 거의 항상 이 경로를 언급하므로 `lane_side` 로 가는 건이 사실상 없다. `status.json` 에도 `lane_*` 키가 없고(오늘 side 실행 흔적 0), `worker_loop.bat` 의 `WORKER_SIDE_MAX=3` 은 놀고 있다.

부가: 현재 GPU VRAM 11.1GB/12.3GB 사용 중(렌더·ComfyUI 상주 추정) → 2번째 GPU 작업이나 로컬 LLM 상주는 불가.

## 2. 병렬 트랙 설계

| 트랙 | 대상 | 슬롯 | 격리 | 락 |
|---|---|---|---|---|
| **A GPU/렌더** | Blender·FFmpeg·TTS·ComfyUI·렌더·qwen3 TTS | **1** | 현행 `D:\shorts-maker` | 기존 `HEAVY_LOCK` |
| **B 코드·테스트·문서** | 코드 수정·pytest·문서 | **1~2** | 코드 레인 worktree `D:\shorts-maker-code-lane` (2슬롯이면 `-code-lane2`) | `CODE_LOCK`(슬롯 2면 BoundedSemaphore) + 파일 경로 겹침 검사 |
| **C 초고속 I/O** | 읽기·조회·adb·`bg_backend`·상태·메모·로컬 LLM 요약 | **2~3** | 쓰기 없음(읽기 전용) 또는 `D:\shorts_preview`·`docs/` 한정 | `SIDE_LOCK`(`WORKER_SIDE_MAX=2~3`) |

이미 코드에 있는 것: `lane_of`(light > code > side > heavy), `CODE_LOCK`, `SIDE_LOCK`(`_BoundedSide`), `lane_router`. **새로 만들 것이 아니라 "실제로 그 레인으로 보내는 신호"가 부족**하다(§1-5).

### 레인 분류 규칙(안)
1. 지시서 첫 줄 명시: `# lane: gpu|code|side` (현재는 `code` 만 지원). 명시가 라우터보다 우선.
2. 명시 없으면 현행 `lane_of` 유지(안전).
3. side 허용은 **읽기 전용 증거**가 있을 때만: 본문에 쓰기 신호(`수정`·`커밋`·`push`·`렌더`·`생성`·`삭제`)가 없고, 조회·진단·adb·메모·로그 집계 키워드만 있음. 경로 언급(`shorts-maker`)만으로 gpu 판정하던 `MAIN_PATHS` 규칙은 **쓰기 신호가 있을 때만** 적용.
4. 모호 → gpu (현행 안전 우선 유지).

### 전처리 0토큰 오프로드 (LLM 호출 전 기계 검사)
- 지시서 실행 전·후 자동 게이트(코드만 실행, 토큰 0): `pytest <관련 1~2파일>`, `locked_assets` 검사, `broll_clean_gate`, `layout_safe_gate`, `ai_gateway.quality_gate`.
- 실패하면 **그때만** 클로드 fix 1회(takt 재시험 결론과 동일: "LLM 1회 + 0토큰 pytest 게이트 + 실패 때만 fix" — `docs/reports/takt_speed_opt_20261225.md`).
- 로컬 `qwen3:14b`/`gemma4:12b`: 로그 요약·diff 요약·상태 보고문 초안·체크리스트 대조. **GPU 렌더 중에는 쓰지 않는다**(VRAM 상한 §3). 렌더 유휴일 때만, 또는 CPU 오프로딩이 가능한 `gemma4:12b` 소형 양자화로 한정.
- 이미 동작 중인 로컬 LLM 답글(오늘 68건)을 "단순 질의 → 로컬, 조회성 작업 → 트랙 C" 로 확장.

## 3. 위험 요소와 대책

| 위험 | 대책 |
|---|---|
| 파일 충돌(B·C 가 같은 파일을 동시 수정) | B 는 worktree 격리. C 는 쓰기 금지. 지시서 본문의 경로를 추출해 실행 중 task 와 겹치면 대기(경로 락). |
| Git 충돌·동시 commit/push | 이미 있는 `git_push.lock` 안에서만 commit/push. 코드 레인은 워커가 대신 push(현행). C 트랙은 commit 금지. |
| VRAM 12GB (RTX 4070) | 트랙 A 1슬롯 고정. 로컬 LLM 상주 금지(렌더 중). C 트랙은 GPU 호출 금지. 시작 시 `nvidia-smi` 여유 < 2GB 면 GPU 키워드 task 는 대기. |
| 메모리(RAM) | C 최대 3, B 최대 2, 클로드 서브프로세스 합 ≤ 5. `claude -p` 1개당 대략 0.4~0.6GB 가정(미측정). |
| 계정 쿼터(동시 호출↑) | 기존 `quota_park` 공유 유지. 동시 클로드 수 상한을 환경변수화. |
| 한쪽 task 실패가 다른 레인을 막음 | 레인별 독립 락·독립 타임아웃(`WORKER_TASK_TIMEOUT_SEC`, 렌더 레인만 길게). |
| 실패 task 재시도가 락을 연속 점유 | 실패 재시도는 줄 맨 뒤로(또는 다음 틱). 같은 task 연속 2회 점유 금지. |
| 불가침 | `queue/`·`studio/.env` 등은 지금처럼 워커만 접근. 문서·코드는 레인 규칙만 바꾼다. |

## 4. 적용 순서

1. **[내일 1단계] 명시 레인 신호 켜기** (아래 최소 패치)
2. 실패 재시도 줄 뒤로 보내기 + 레인별 타임아웃.
3. 라우터 `MAIN_PATHS` 규칙을 "쓰기 신호 있을 때만"으로 완화 → 읽기 전용 자동 side.
4. 0토큰 사전 게이트 훅(`pytest`/`locked_assets`/`broll_clean_gate`/`layout_safe_gate`)을 task 종료 후 자동 실행.
5. 트랙 B 2슬롯(worktree 2개) + 경로 락.
6. 렌더 유휴 감지 시 로컬 LLM 요약 오프로드.

## 5. 내일 바로 켤 수 있는 최소 패치 (1단계)

효과 기대: 조회·adb·메모·상태 확인성 단건(오늘 약 31건·평균 40분 대기)이 45분 렌더를 기다리지 않고 즉시 처리. 코드 약 15줄 + 재시작 1회.

1. `studio/worker.py` `LANE_HEADER_RE` 확장: `# lane: (code|side|gpu)` 를 모두 인식. `lane_of` 에서 `side` 면 `"side"`, `gpu` 면 `"heavy"` 를 **라우터보다 먼저** 반환. (`code` 처리는 그대로)
2. `scripts/github_chat_worker.py` : 채팅에서 접수한 task 중 "조회·확인·adb·메모·상태·집계" 류이고 GPU/쓰기 키워드가 없으면 첫 줄에 `# lane: side` 를 붙여 접수. (애매하면 붙이지 않음 = 현행과 동일)
3. 워커 재기동은 **렌더가 끝난 유휴 시점**에 기존 `restart_when_idle` 로 한다(지금 도는 PID 35576 은 건드리지 않음). `worker_loop.bat` 에 `WORKER_SIDE_MAX=3` 이미 설정돼 있어 추가 설정 불필요.
4. 롤백: `WORKER_LANE_ROUTER=0` 이면 side 비활성(기존 동작), 코드 revert 는 해당 커밋 1개.
5. 검증: `tests/test_lane_router.py`·`tests/` 중 `lane_of` 테스트에 `# lane: side` / `# lane: gpu` 케이스 추가 후 관련 파일만 pytest. 적용 후 `output/worker/status.json` 에 `lane_side` 가 `running` 으로 찍히는지, `[queue] processing` 구간이 겹치는지(오늘 겹침 0분) 확인.

**확인 필요(내가 못 본 것)**: 기본 경로인 `StoreRunner`(`studio/queue/runner.py`, 읽기 금지)가 `lane_of`/`SIDE_LOCK` 으로 실제 병렬 실행하는지. 오늘 겹침 0분과 `status.json` 에 lane 키가 없는 점으로 보아 **단일 큐(git-store) 경로가 task 를 하나씩만 가져가는 것으로 의심**된다. 그렇다면 1단계에 "claim 을 레인별로 나눠 side 는 락 없이 별도 스레드로 시작" 이 추가돼야 한다(권한 가진 쪽이 `runner.step` 확인 필요).
