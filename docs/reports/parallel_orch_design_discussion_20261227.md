# 동적 병렬 오케스트레이션 설계 논의 (2026-12-27)

> 설계 논의 문서다. 코드·설정·외부 서비스는 수정하지 않았다.
> 중복 설계를 피하려고 아래 문서의 결론은 반복하지 않고 인용만 한다.
> - `docs/notes/parallel_free_model_utilization.md` (자원 실측, A~E 5단 분배표)
> - `docs/reports/blog_fix_plan_20261227.md` (359/363 PASS, PATCH 판정, W1-A~D)
> - `docs/reports/worker_speedup_plan_20261225.md` §5 (lane_router 오분류)
>
> **시간 수치는 모두 추정**이다. 영상 단계별 실측 로그를 이 문서에서 확인하지 않았다. §6의 Wave 1 계측으로 확정한다.

## 0. 현재 코드가 이미 가진 것 (확인함)

| 항목 | 위치 | 상태 |
|---|---|---|
| side 동시 N개 | `studio/worker.py:1702-1733` `_BoundedSide`, `_side_max()` | 환경변수 `WORKER_SIDE_MAX`, **상한 4 하드코딩**, 프로세스 시작 시 1회만 읽음 → 재기동 없이 못 바꿈 |
| GPU 직렬 | `worker.py:105` `HEAVY_LOCK` (threading.Lock) | 동작 중. 단, 프로세스 안 락이라 **워커 밖 프로세스(수동 실행·Test 스크립트)는 못 막음** |
| 코드 레인 | `worker.py:1701` `CODE_LOCK` | HEAVY_LOCK 과 별개 |
| git push 직렬 | `studio/gitlock.py` | 스레드 락 + 파일 락 2중. **파일 락 패턴이 이미 있다 → gpu/phone 락에 재사용** |
| 외부 조작면 | `tools/mini_bridge_api.py` | `/status /orders /logs /done`(GET), `/enqueue /restart /upload`(POST), 토큰 인증. **설정 변경 엔드포인트는 없음** |
| 레인 강제 | `worker.LANE_HEADER_RE` | 지시서 첫 줄 `# lane: side` 로 라우터 우회 |

핵심 갭 3개: ① 병렬 수가 정적, ② 락이 프로세스 안에만 존재, ③ 폰 락 없음.

---

## 1. 피클 의견 P1~P4 판정

### P1) `side_max` 4→6→8→10 램프업 — **동의 (단, 시간 기반이 아니라 지표 기반 자동 램프로 수정)**
- 근거: 병목은 CPU 코어가 아니라 **공유 자원 경합**이다. 후보는 RAM, 무료 API `429`, `gitlock` 경합, 디스크 I/O, Chrome 프로필 충돌이다. 10개를 한 번에 열면 어느 것이 원인인지 분리가 안 된다.
- 수정점: "사람이 단계마다 올린다"가 아니라 **컨트롤러가 지표를 보고 한 칸씩 올리고, 나쁘면 내린다** (§2.3). 운영자 수동 설정은 목표값(`side_max_target`), 실제 적용값(`side_max_effective`)은 컨트롤러가 정한다.
- 추가 주의: 10개 중 대부분이 Claude 호출이면 병목은 로컬이 아니라 **구독 한도·429**일 가능성이 높다. 램프업의 1차 정지 신호를 RAM이 아니라 `429` 율로 둔다.
- 병렬이 무의미한 구간이 있다. side 일감의 80%가 "무료 LLM 응답 대기"면 N=6에서 이미 포화한다. **10은 상한일 뿐 목표가 아니다.**

### P2) `gpu_lock` 외에 `phone_lock` 필수 — **동의 (+ 락을 프로세스 밖 파일 락으로 승격)**
- 근거: `muse_adb_bridge.ask_full()` 은 입력→대기→회수가 한 트랜잭션이다. 두 스레드가 섞이면 답장이 뒤바뀐다. 폰 1대이므로 직렬이 맞다.
- 반론 아닌 보완 2건:
  1. 락 단위는 `ask()` 1회가 아니라 **"질문→답장 회수 완료"까지**여야 한다. 중간에 풀면 의미 없다.
  2. `gpu_lock`·`phone_lock` 모두 **`gitlock.py` 와 같은 파일 락**으로 만든다. 지금 `HEAVY_LOCK` 은 프로세스 안 락이라 수동으로 띄운 Blender·VoxCPM2 와 워커 렌더가 겹칠 수 있다.
- 락 보유 상한 시간(TTL)이 필요하다. 폰이 멈추면 락이 영원히 잡힌다 → TTL 초과 시 경보 + 강제 해제는 사람 컨펌 없이 하지 않고 `needs_attention` 로만 표시.

### P3) 영상 가속의 핵심은 GPU 파이프라인 중첩 — **동의 (이것이 가장 큰 이득. 단, 병목 판정은 계측 후)**
- 근거: GPU 가 직렬이면 처리량 = GPU 가 쉬지 않는 시간 비율이다. 대본·팩트·HTML/SVG 카드·린트·사진 배분(`assign_shots`)은 CPU/네트워크라 **다음 편을 미리 준비**해 두면 GPU 대기 0에 수렴한다.
- 조건 1: 프리페치 산출물은 **불변 입력 번들**(주문서 JSON + 대본 + facts + 사진 목록 + 카드 PNG)로 디스크에 완성시킨 뒤 GPU 단계가 읽기만 한다. 중간 상태 공유 금지.
- 조건 2: 프리페치 깊이는 **1~2편**으로 제한한다. 더 앞서가면 규칙이 바뀐 뒤 낡은 번들이 쌓인다(F3·F4 와 같은 유형 사고).
- 한계: 로컬 LLM(Ollama)은 GPU 를 쓴다. `vram_guard` 가 렌더 전 Ollama 를 내리므로 **LLM 도 GPU 락 대상**이다. 즉 "GPU 가 놀 때 LLM 을 돌린다"가 아니라 "LLM 은 렌더 틈에 끼워 넣는 GPU 작업"이다. 렌더 중 LLM 병렬은 불가. 그래서 CPU 단계의 LLM 은 **무료 API 체인(C단)을 우선**하고 Ollama 는 오프라인·보안용으로 둔다(CLAUDE.md 운영 원칙과 일치).

### P4) `blog_auto` pytest 4 FAIL 격리를 Test계 첫 단위로 — **동의 (필수 선행 조건)**
- 근거: F1·F2 는 테스트가 **운영 락 파일 `blog_auto/state/blogger_publish_lock.json` 을 오염**시키는 문제다. 병렬 QA 를 돌리면 오염이 경합으로 번져 **거짓 실패/거짓 통과**가 생긴다. 병렬 전에 격리가 안 되면 무료 모델 QA 결과를 신뢰할 수 없다.
- 수정점: W1-A~D 에 **conftest 오토픽스처(상태 디렉터리 tmp 리다이렉트, blog_fix_plan §5 Wave 2)를 같이 당겨 넣는다.** 4건만 고치면 5번째 오염이 나온다. 병렬 QA 의 전제이므로 선택이 아니라 필수로 올린다.
- 추가: 병렬 pytest 는 같은 파일을 쓰는 테스트가 동시에 돌면 안 된다. 격리 후에도 `-p no:randomly` 가 아니라 **파일 단위 샤딩**(같은 파일 = 같은 슬롯)으로 나눈다.

---

## 2. 동적 병렬 제어 스펙

### 2.1 설정 파일 `state/runtime_config.json`
> 주의: `queue/`·`state/` 일부는 워커 전용 영역이다(CLAUDE.md 불가침). **경로는 `output/worker/runtime_config.json` 을 권장**한다. `gitlock` 이 이미 `output/worker/` 를 쓴다. (사용자 제안 `state/` 이름은 구현 단계에서 확정.)

```json
{
  "version": 1,
  "side_max_target": 4,
  "side_max_cap": 10,
  "ramp": {"auto": true, "step": 2, "min_dwell_sec": 600},
  "guards": {
    "ram_free_min_pct": 20,
    "ram_hard_pct": 10,
    "api_429_rate_max": 0.05,
    "gitlock_wait_p95_sec": 30
  },
  "locks": {
    "gpu":   {"max": 1, "ttl_sec": 5400},
    "phone": {"max": 1, "ttl_sec": 900}
  },
  "updated_at": "ISO8601",
  "updated_by": "api|cli|file"
}
```

### 2.2 읽기·쓰기 규칙
- 워커는 **매 디스패치 직전**에 `mtime` 을 보고 변경 시에만 재로드한다(핫 리로드, 재기동 불필요). 파싱 실패 시 **직전 유효값 유지**하고 경보.
- 쓰기는 임시 파일 → `os.replace` 원자 교체. 동시 쓰기는 파일 락.
- 값 검증: `1 ≤ side_max_target ≤ min(side_max_cap, 10)`. 범위 밖이면 **거부**(클램프 후 저장하지 않는다. 조용한 보정은 원인 추적을 어렵게 한다). `side_max_cap` 자체는 10 초과 저장 불가, **파일 편집이 아닌 코드 상수 `HARD_CAP=10`** 으로도 이중 방어.
- `_BoundedSide` 를 **동적 한도**로 교체한다. `BoundedSemaphore` 는 한도 변경이 안 되므로 `threading.Condition` + `active < limit` 방식. **한도를 내려도 실행 중인 일감은 죽이지 않고** 빠질 때까지 신규 진입만 막는다(드레인).

### 2.3 자동 백오프 규칙 (컨트롤러, 30초 주기)
| 조건 | 동작 |
|---|---|
| 여유 RAM < `ram_hard_pct` | 즉시 effective = 현재 active 유지·신규 진입 중지, 경보 |
| 여유 RAM < `ram_free_min_pct` 또는 최근 5분 `429` 율 > 5% | effective −2 (최소 2), 램프 정지 600초 |
| `gitlock` 대기 p95 > 30초 | effective −1, 푸시 몰림 알림 |
| 위 모두 정상이 `min_dwell_sec` 지속 | effective +`step` (target 까지, 최대 10) |
- 하향은 즉시, 상향은 느리게(비대칭). 진동 방지.
- 모든 변경은 `runtime_config_events.jsonl` 에 `{ts, from, to, reason, metrics}` 로 남긴다(원인 추적용).

### 2.4 온라인 변경 엔드포인트 (`tools/mini_bridge_api.py` 확장안)
기존 토큰 인증·`_scrub` 규칙을 그대로 쓴다.
| 메서드 | 경로 | 동작 |
|---|---|---|
| GET | `/runtime` | 설정 + effective + active 수 + 락 보유자 + 최근 지표 |
| POST | `/runtime` | `{"side_max_target": 6}` 부분 갱신. 범위 밖 400. 결과에 effective 반환 |
| POST | `/runtime/pause` | 신규 진입 정지(드레인). 실행 중 일감은 유지 |
| POST | `/runtime/resume` | 재개 |
- CLI 동치: `python -m studio.runtime_ctl get|set side_max_target=6` (API 없이 파일 직접, 같은 검증 코드 공유).
- 외부 공개 발행·결제·로그인 같은 **1탭 컨펌 대상은 이 API 로 열 수 없다.** 병렬 수만 건드린다.

---

## 3. 자원 락 3종과 라우팅

| 락 | 한도 | 종류 | 대상 | 비고 |
|---|---|---|---|---|
| `cpu_io` | **동적 N (≤10)** | 세마포어(§2.2) | 순수 Python, 무료 API, pytest, Claude side, 린트, 카드 렌더 | 기존 `SIDE_LOCK` 대체 |
| `gpu_lock` | **1** | 파일 락 + 스레드 락 | Ollama, VoxCPM2, Blender, Remotion/영상 렌더, GPU 인코딩 | 기존 `HEAVY_LOCK` 흡수. 프로세스 밖 실행도 보호 |
| `phone_lock` | **1** | 파일 락 | S10+ 뮤즈(`ask_full`), `adb` 입력 전부 | TTL 900초 |

### 3.1 라우팅 규칙 (일감 → 락)
작업이 **필요한 자원 집합**을 선언한다. 지시서 헤더 확장안: `# lane: side` + `# needs: cpu_io,phone`.
1. `needs` 가 비면 `cpu_io`.
2. 여러 락이 필요하면 **고정 순서로 획득**: `phone → gpu → cpu_io` 가 아니라, 획득 순서는 `gpu < phone < cpu_io` 로 통일(데드락 방지). 획득 불가 시 이미 잡은 락을 모두 놓고 재시도.
3. **락을 쥔 채 기다리지 않는다.** CPU 준비가 끝난 뒤에 GPU 락을 잡는다(락 보유 시간 최소화 = P3 의 핵심).
4. Ollama 호출은 코드 어디서든 `gpu_lock` 필요. 현재 `ai_gateway` 경유 호출은 래퍼 1곳에서 강제한다(호출자별 수정 금지).
5. `lane_router` 오분류(`worker_speedup_plan` §5) 때문에 **Test계 지시서는 첫 줄 `# lane: side` 필수**.
6. 뮤즈는 한 질문에 블로그·쇼츠를 묶는 기존 팁 유지(폰 직렬 비용 감소).

### 3.2 안전 규칙
- 락 파일에 `{pid, task_id, acquired_at, ttl}` 기록. 소유 프로세스가 죽었으면(pid 없음) 자동 회수 가능, **TTL 만 지난 경우는 pid 생존 확인 후** 회수(살아있는 렌더를 끊지 않는다).
- 렌더 도중 GPU 락 강제 해제 금지.

---

## 4. Test계 블로그 4종 — 기존 로직 재사용 매핑

원칙: **새로 짜지 않고 `blog_auto` 의 살아 있는 모듈을 조립**한다(ponytail_lite 2번). 359/363 PASS 이력과 사고 재발 방지 게이트를 보존한다.

| 종류 | 재사용 모듈 (`blog_auto/`) | 병렬 자원 | 새로 필요한 것 | 비고 |
|---|---|---|---|---|
| **신규** | `slots`(슬롯 결정론 배정) → `keywords` → `facts` → `sectioned`(6단 칸별 생성, 칸 단위 재시도) → `typed_gen`/`parity` → `gates`(팩트·시점) → `local_review` → `guard`·`circuit` | 초안 생성=`cpu_io`(무료 API), 로컬 리뷰=`gpu`, 뮤즈 원샷=`phone` | 칸 단위 **병렬 호출**(6칸 동시, 무료 API) | `sectioned` 는 이미 칸 독립이라 병렬화가 쉽다. 발행은 1탭 컨펌, 이 문서 범위 아님 |
| **수정** | `feedback`(룰 누적) + `draft`/`sectioned` 의 실패 칸 재시도 + `gates` 재검증 + `facts` 재대조 | `cpu_io` | **변경 범위 diff 고정**(고친 칸만 재검수) | 수정 후에도 `gates` 전체 통과 필수 |
| **정리** | `inventory`(현황 수집), `retract`(`--status/--plan` 읽기 전용, `--apply --confirm` 은 1탭 컨펌), `ledger`, `index_check`, `watchdog` | `cpu_io` | 읽기 전용 **정리 리포트**(고아 글·무기록·비공개 후보) | 비공개 전환·삭제 = 컨펌 필수, Test계에선 `--plan` 까지만 |
| **중복** | `dedup`(장부+`runs.jsonl`+미발행 초안 키워드·제목), `ledger` 멱등, `slots` | `cpu_io` | **유사도 점수 병렬 계산**(순수 Python) | 신규 생성 **전 단계 필수 게이트**로 연결 |

공통 선행: P4 격리(W1-A~D + conftest 오토픽스처). 그 전엔 위 4종 병렬 QA 결과를 신뢰하지 않는다.
공통 금지: 라이브 발행·로그인·비공개 전환은 Test계 자동 경로에 넣지 않는다.

**Test계 QA 분업**: 무료 모델·Python 이 1차 검증(pytest, `qa_naver_blog`, `anti_ai_check`, `gates`), Claude 는 설계와 최종 감리만. 1차에서 PASS 한 건만 Claude 로 올린다(토큰 절약, CLAUDE.md 역할 분담 원칙).

---

## 5. 영상 제작 가속 — 파이프라인 중첩

### 5.1 목표 구조
```
편 N   :  [CPU 준비] → ┤GPU: TTS → 렌더 → 인코딩├ → [CPU 후처리·QA·복사]
편 N+1 :        [CPU 준비 프리페치] ─────────────→ ┤GPU 대기 0 → 시작├
편 N+2 :                 [CPU 준비 프리페치 (깊이 ≤2)]
```

### 5.2 단계별 예상 단축 (추정치, 실측 전)
| 단계 | 현재(추정) | 개선 | 예상 효과 |
|---|---|---|---|
| 대본·훅·팩트·제목 | GPU 구간 앞에서 직렬 | 무료 API 체인 + 프리페치 | **GPU 앞 대기 거의 0** |
| 사진 배분·카드(HTML/SVG)·자막 분할·린트 | 렌더 직전 직렬 | 순수 Python 프리페치 | 편당 수 분 단위 (추정) |
| TTS(VoxCPM2) | GPU 직렬 | 유지(GPU 락). **문장 배치 1회 로드**로 콜드 로드 제거 | 편당 모델 재로드 감소 |
| Ollama 로컬 LLM | 렌더와 충돌 시 `vram_guard` 로 내림 | LLM 작업을 **렌더 사이 배치로 몰아서** 1회 로드 | 콜드 로드 횟수↓ |
| 렌더·인코딩 | GPU 직렬 | 유지 | 이득 없음(물리 한계) |
| 후처리·QA·`preview_copy` | GPU 락 안에서 이어짐 | **락 해제 후 CPU 쪽으로 이동** | 다음 편 GPU 시작 앞당김 |
| 업로드 준비 | 직렬 | `cpu_io` 병렬 | 대기 제거 |

전체 효과는 "GPU 점유율이 현재 X% → 90%+" 로 말해야 정확하다. **현재 X 는 미측정**이다.

### 5.3 병목 1순위 (가설, Wave 1 계측으로 확정)
**GPU 락 안에서 CPU 일을 하는 시간.** 렌더 락이 대본/QA/복사까지 감싸고 있으면 GPU 가 비어도 다음 편이 못 들어간다. 확인 방법: 편당 `gpu_lock` 보유 시간 대비 실제 GPU 사용률(`nvidia-smi` 샘플링)의 차이. 차이가 크면 이것이 1순위, 작으면 2순위 후보인 **TTS/Ollama 콜드 로드**로 넘어간다.

### 5.4 하지 말 것
- GPU 동시 실행으로 속도 올리기(12GB·직렬 절대 규칙 위반).
- 프리페치 깊이 3 이상.
- 시안 단계(HTML 전용)에 Remotion/Blender/VoxCPM2 호출(CLAUDE.md "시안·본 영상 분리"). 프리페치는 **본 영상 승인된 편**에만.

---

## 6. 구현 Wave 계획 (파일 비충돌 분리)

| Wave | 내용 | 주 파일 (겹침 없음) | 예상 | 완료 기준 |
|---|---|---|---|---|
| **W1-a** 격리 | blog_fix_plan W1-A~D + `tests/conftest.py` 상태 디렉터리 격리 오토픽스처 | `tests/test_blog_*.py`, `tests/conftest.py` | 60~90분 | `-k "blog or littly or qa_naver"` 0 FAIL, 실행 후 `git status` 깨끗 |
| **W1-b** 계측 | 편당 `gpu_lock` 보유시간·GPU 사용률·단계 시간 JSONL 기록(읽기 전용 훅) | 신규 `tools/stage_timing.py` | 60분 | 영상 5편 분 단계표 → §5.3 병목 확정 |
| **W1-c** 락 | 파일 락 공용 모듈(`gitlock` 패턴 복제, gpu/phone/TTL/pid) + 단위 테스트 | 신규 `studio/reslock.py`, `tests/test_reslock.py` | 90분 | 락 경합·pid 회수·TTL 테스트 PASS |
| **W2-a** 동적 병렬 | `runtime_config` 로더 + 동적 한도 세마포어 + 컨트롤러(백오프) | 신규 `studio/runtime_cfg.py`, `worker.py` 의 `_BoundedSide`·`_side_max` 만 | 반나절 | 재기동 없이 4→6 반영, RAM/429 모의 백오프 테스트 |
| **W2-b** API | `/runtime` 엔드포인트 + `runtime_ctl` CLI | `tools/mini_bridge_api.py`, `tests/test_mini_bridge_api.py` | 90분 | 범위 밖 400, 토큰 인증, 이벤트 로그 |
| **W2-c** Test 블로그 4종 | 신규·수정·정리·중복 조립 러너(기존 모듈 호출만), `needs` 헤더 | 신규 `blog_auto/orch_test.py` | 반나절 | 4종 드라이런(발행 0) + 병렬 QA 재현성 3회 |
| **W3-a** 프리페치 | 불변 번들 생성기 + 깊이 ≤2 큐 + GPU 단계 분리 | `studio/pipeline/` 주문서 앞단 | 1일 | 편 N 렌더 중 N+1 번들 완성, GPU 유휴 계측 비교 |
| **W3-b** 램프업 운영 | 4→6→8→10 자동 램프, 24시간 관찰, 10 은 지표 정상일 때만 | 설정만 | 관찰 1~2일 | 이벤트 로그에 백오프 후 안정 |

Wave 내부 **같은 Wave 의 항목은 파일이 겹치지 않아 병렬 가능**하다. 단 W2-a 와 W2-b 는 `worker.py`/`mini_bridge_api.py` 로 분리되어 있으나 W2-b 는 W2-a 의 스키마에 의존하므로 **스키마(§2.1)를 먼저 동결**한다.
구현 주체는 CLAUDE.md 규칙대로: 클로드는 스펙·테스트 계약, 구현은 `fallback_coder`.

---

## 7. 합의안 요약
1. P1 동의(자동·지표 기반으로 수정), P2 동의(파일 락·TTL 추가), P3 동의(병목은 계측 후 확정), P4 동의(필수 선행으로 격상).
2. `side_max` 는 `runtime_config` 핫 리로드 + 드레인, 상한 10 은 코드 상수로 이중 방어.
3. 락 3종은 `gpu < phone < cpu_io` 순 획득, GPU/폰은 프로세스 밖까지 보호하는 파일 락.
4. Test계 블로그 4종은 신규 코드 없이 기존 `blog_auto` 모듈 조립, 라이브 발행은 범위 밖.
5. 영상 가속은 GPU 동시 실행이 아니라 **GPU 유휴 제거**. 1순위 가설은 "락 안의 CPU 작업".

## 스킵·미확인 / 리스크
- 영상 단계별 시간·GPU 사용률 **미측정**(§5 수치는 추정). 무료 API 키 유효·한도, 뮤즈 폰 연결(`adb`)도 **미확인**(앞선 노트와 동일).
- `state/` 대 `output/worker/` 경로는 불가침 영역과 얽혀 있어 구현 시 확정 필요.
- 10 동시 Claude side 는 구독 한도·`429` 가 먼저 막을 가능성이 높다. 상한 10 은 도달 목표가 아님.

---

## 8. 보완 감사 — "클로 토큰 최소화" 기준 (nonce 20261227-1936-token-min-audit)

> 코드·설정 수정 없음. 키 값은 출력하지 않고 설정 여부만 확인했다.

### 8.1 냉정한 진단: §1~7 은 '병렬 수'를 키우는 설계이고 '클로를 빼는' 설계가 아니다
- §6 말미에 "구현은 `fallback_coder`"라고 한 줄만 적었고, **Wave 표 어디에도 담당 주체(py/free/ollama/phone/claude) 열이 없다.** 그대로 두면 관성적으로 클로가 W1~W3 를 직접 타이핑한다.
- 클로가 아직 개입하도록 남은 단계(무료/파이썬으로 내릴 수 있음):
  1. W1-a 테스트 4건 수정·conftest 픽스처 — 보일러플레이트 패치(무료 체인 대상).
  2. W1-b `stage_timing.py`, W1-c `reslock.py`(gitlock 복제) — 구현 코드(무료 체인 대상).
  3. W2-a/b/c 구현 전부 — 단, `worker.py` 동시성 변경은 난이도가 높아 무료 모델 품질 리스크 있음.
  4. §4 "1차 QA" — 문서는 무료/파이썬 1차로 적었지만 **Test계 지시서를 클로 세션(`claude -p`)으로 실행**하는 구조면, 단순 pytest·린트 반복에도 클로 턴이 소모된다.
  5. 실패 로그 해석·재시도 판단 — 1줄 요약은 Ollama, 재시도 여부는 파이썬 규칙으로 충분.
  6. 카드(HTML/SVG)·수치 대조·OCR·PNG/GIF 렌더 — 전부 결정론적, 클로 불필요.

### 8.2 클로 최소 개입형 병렬 구조 — 보정표
| 계층 | 비용 | 담당 일감 | 직렬/병렬 |
|---|---|---|---|
| **순수 Python** | 0토큰 | 디스패치·락·`runtime_config` 컨트롤러, `pytest`, `qa_naver_blog`, `anti_ai_check`, DemoLab 린트, OCR(`ReadText.exe`), 2x PNG/GIF 렌더, 수치 대조, JSON/파일 검증, `git diff --stat` 게이트 | cpu_io 동적 N |
| **무료 API 체인** | 0원 | `fallback_coder` 코드 초안, 테스트 작성, 보일러플레이트·conftest 패치. 폴백 시에만 클로 | cpu_io (429 율로 N 제한) |
| **Ollama** | 0원 | 요약·태그·1차 린트·실패 로그 1줄 요약 | gpu_lock 1직렬 |
| **S10+ 뮤즈** | 0원 | 원고·대본·연출·테마 리서치(블로그+쇼츠 묶음 1질문) | phone_lock 1직렬 |
| **클로** | 구독 토큰 | ① 설계 스펙+테스트 계약 **1회** ② **2회 연속 실패 시 RCA** ③ 최종 감리·승격 사인 | 사실상 직렬, 턴 ≤10 |

흐름: `스펙+테스트 계약(클로 1회)` → `fallback_coder 구현(무료)` → `pytest·린트(py)` → PASS 면 **클로 감리 1회(diff 요약만 전달)** / FAIL 2회면 클로 RCA 1회 → 무료 체인 재구현.
Wave 표에 "담당" 열 추가 권고: W1-a·W1-b·W1-c·W2-b·W2-c = 무료 체인 구현+py 검증, W2-a(worker.py 동시성) = 무료 초안 후 클로 감리 필수, W3-a = 스펙만 클로.

### 8.3 W1 을 클로가 직접 코딩 vs 무료/파이썬 먼저·클로는 감리만
| 항목 | 클로 직접 | 무료·py 먼저, 클로 감리 |
|---|---|---|
| 속도·품질 | 빠르고 1회 정답 확률 높음 | 반복 1~3회 필요, 간단한 테스트 수정·픽스처는 충분 |
| 클로 토큰 | W1 전체 구현·디버깅 턴 전부 소모 | 스펙(1회)+감리(1회)+실패 RCA 시에만 |
| 리스크 | 낮음 | 모델이 테스트를 **통과시키려고 단언을 약화**하거나 운영 락 파일을 건드릴 수 있음 → 감리에서 `git diff` 로 단언 삭제·`state/` 변경을 반드시 검사 |
| 확인된 제약 | — | **무료 키는 GEMINI 항목만 값이 채워져 있고, GROQ·OPENROUTER·NVIDIA 항목은 studio 환경 파일에서 찾지 못함**(값 미출력). 실질 체인은 gemini → ollama 2단. 한도·유효성은 미검증 |
| Ollama 품질 | — | 14b 급은 단일 파일 소규모 패치·테스트 작성은 가능, **`worker.py` 같은 스레드/락 코드는 신뢰 낮음**. 컨텍스트 8192·gemini 출력 4096 토큰 한계(기존 메모)로 큰 파일은 잘림 |
| GPU 충돌 | — | Ollama 는 gpu_lock 대상 → 영상 렌더 중엔 못 돌린다. 무료 API 가 막히면 코딩 폴백이 **렌더 유휴 시간에만** 가능 |

**실제 토큰 절감 효과(추정, 미실측):** 절감분은 "구현·반복 디버깅 턴"만큼이다. W1-a~c 같은 소형·정형 일감은 70~80% 절감 가능하다고 보지만, 무료 체인이 2회 실패하면 클로 RCA+최소 패치가 들어가 **절감이 20~30% 로 줄어든다**. 설계·감리 비용은 줄지 않는다. 가장 확실한 절감은 **반복 QA·린트·로그 요약을 클로 세션 밖(파이썬)으로 빼는 것**이고, 이건 모델 품질과 무관하게 즉시 효과가 난다.

### 8.4 권고 (실행 순서)
1. 먼저 키 3종(groq/openrouter/nvidia) 유무·한도 확인 → 없으면 체인이 gemini 1개로 사실상 단일 장애점.
2. W1-c(`reslock`)·W1-a(conftest) 를 무료 체인 파일럿으로: 성공률·재시도 횟수·클로 개입 턴을 기록 → 이 수치로 W2 이후 분업 확정.
3. `worker.py` 동시성(W2-a)은 무료 초안 + 클로 감리 1회 고정.
4. Test계 일감은 `claude -p` 가 아니라 파이썬 러너(`pytest`·QA 스크립트) 직접 실행, 실패 시에만 클로 호출.

**스킵·미확인 / 리스크:** 토큰 절감 비율은 추정(파일럿 전 미실측). gemini 외 키 항목 부재는 이름 매칭 결과이며, 다른 이름·경로로 설정됐을 수 있음. `751fa7e8` 비간섭.
