# 모델별 코딩 성능 최적화 지침서 (MODEL_CODING_GUIDELINES)

> 상태: 설계 문서(코드 수정 없음). 구현은 §6 Phase 1~2 를 `python -m studio.fallback_coder` 로 생성한다.
> 상위 규칙: `CLAUDE.md` 역할 분담 절대 원칙 · `STANDARDS.md` §0. 이 문서는 그 원칙의 **모델별 실행 규격**이다.
> 근거 코드: `studio/fallback_coder.py`(JSON 도구 루프, `MAX_TURNS=25`, `OBS_MAX=4000`, `_default_generate` 의 `maxOutputTokens=2048`, `temperature=0.1`), `ai_gateway/router.py`(`resolve`·`route_and_run`, 설정 `routing_config.json`).

## 0-A. 운영 원칙 (주열님 확정 2026-12-20, 영구)

**무조건 클로드가 설계·감수하고, 실제 구현·초안·테스트·반복 작업은 [1순위 무료 API → 2순위 로컬 LLM] 순서로 진행한다.**

1. **클로드 역할 고정**: 설계·스펙·아키텍처·난해한 디버깅·최종 코드 리뷰/감수만 한다. 대량 코딩·문서 초안·반복 테스트 작성은 직접 하지 않는다.
2. **실행 모델 우선순위**
   - **1순위 — 무료 외부 API**: `gpt-oss-120b` / Groq / OpenRouter / Gemini 무료 티어 등. 로컬 GPU 렌더와 충돌 없이 병렬 처리 가능.
   - **2순위 — 로컬 LLM**: `qwen3:14b` · `gemma4:12b`. 무료 API 실패·한도 소진, 또는 오프라인·보안 작업일 때만, **GPU 렌더 유휴를 확인한 뒤** 사용.
3. 적용 범위: `sm` 구현·보고서·테스트를 포함한 진행 중 모든 작업에 즉시 적용.
4. 아래 §0 표의 층(L0/L1/L2)은 **작업 크기별 한계**이고, 실행 **순서**는 이 절이 우선한다(무료 API 먼저, 로컬은 폴백). 가용성 폴백 순서는 §3.

## 0. 한 장 요약

| 층 | 모델 | 맡는 일 | 하지 않는 일 |
|---|---|---|---|
| L0 | 로컬 Ollama `qwen3:14b` / `gemma4` | 함수 1개 구현·수정, 테스트 1개 통과시키기 | 다중 파일, 설계, 4턴 넘는 디버깅 |
| L1 | 무료 API 체인 gemini → groq → openrouter → nvidia | 모듈(파일 1개) 구현, JSON 구조 출력, 테스트 추가 | 아키텍처 결정, 원인 불명 버그 |
| L2 | `claude -p` | 설계 문서·테스트 계약·복합 디버깅·diff 감수 | 구현 코드 전체 직접 타이핑(예외: 긴급 패치) |

공통 3원칙: ① **작게 자른다**(모델 능력보다 작은 단위) ② **테스트가 먼저**(계약 없이 구현 지시 금지) ③ **패치로 낸다**(전체 파일 재작성 금지).

---

## 1. 모델별 최적 작업 단위 & 입력 포장 규격

### 1.1 로컬 LLM (Ollama qwen3:14b / gemma4)

한계: 컨텍스트 8K 안팎, 긴 출력에서 백틱·들여쓰기 깨짐, 파일 전체를 보면 앞부분을 잊는다.

| 항목 | 규격 |
|---|---|
| 작업 단위 | **함수(또는 메서드) 1개** 구현·수정 |
| 줄 수 상한 | 새 함수 ≤ **40줄**, 수정 diff ≤ **30줄**, 대상 파일 발췌 ≤ **150줄** |
| 입력 총량 | 프롬프트 ≤ **6,000자**(≈4K 토큰). 초과하면 쪼개서 재포장 |
| 필수 포함 | ① 함수 시그니처 ② 한 줄 목적 ③ **예시 테스트 1개 이상**(입력→기대 출력, 실제 실행 가능한 pytest 함수) ④ 주변 import·상수 |
| 금지 | 파일 전체 첨부, 여러 함수 동시 수정, "알아서 리팩터" |
| 출력 | 함수 본문만(§2.2 함수 교체 형식). 설명 금지 |
| 샘플링 | `temperature 0.1`, qwen3 는 `think=False` 기본(복잡한 로직 1회 재시도에서만 `think=True`) |
| 성공 기준 | 지정 테스트 통과 + `python -m py_compile` 통과 |

**입력 포장 템플릿(L0)**

```
[목적] <한 줄>
[대상] <path>::<함수명>
[시그니처] def f(a: int, b: str) -> dict:
[주변 코드] (≤150줄 발췌, 줄번호 포함)
[테스트] (실행 가능한 pytest 1~3개)
[제약] 새 import 금지 / 기존 시그니처 유지 / 40줄 이내
[출력] 함수 전체 1개만, 코드블록 1개
```

### 1.2 무료 API 체인 (Gemini / Groq / OpenRouter / NVIDIA)

한계: 모델마다 출력 한도·레이트리밋이 다르고 `maxOutputTokens` 를 넘으면 중간에서 잘린다(메모리: gemini 4096 토큰, 백틱 잘림). 가장 작은 쪽(≈4K 출력)에 맞춘다.

| 항목 | 규격 |
|---|---|
| 작업 단위 | **모듈(파일) 1개** 또는 클래스 1개 + 그 테스트 |
| 출력 상한 | **4K 토큰(≈ 코드 150줄) 이내**. 넘을 것 같으면 설계 단계에서 파일을 나눈다 |
| 입력 총량 | ≤ 12,000자(`PROMPT_MAX=60000` 의 20% 이하로 유지, 이력 포함) |
| 필수 포함 | 설계 문서 해당 절 발췌 + 테스트 계약 파일 + 관련 인터페이스(시그니처만) |
| 구조화 출력 | 도구 호출·결과는 **JSON 스키마 고정**(§2.1). 코드 본문은 JSON 문자열 안에서 `\n` 이스케이프, 코드펜스 금지 |
| 샘플링 | `temperature 0.1~0.2`, JSON 모드가 있으면 켠다 |
| 성공 기준 | 테스트 통과 + 출력이 `finish_reason=stop`(잘림 아님) |

**입력 포장 템플릿(L1)**

```
[역할] 백업 코딩 에이전트. 지시서 범위만 수행.
[설계] docs/specs/<id>.md §<절> 발췌
[계약] tests/test_<id>.py (전문)
[인터페이스] 호출·피호출 함수 시그니처만
[출력 스키마] {"tool":"edit|write|run|done","args":{...}}  — JSON 하나만
[한도] 파일 1개, 코드 150줄 이내, 새 의존성 금지
```

### 1.3 클로드 (`claude -p`)

가장 비싸고 가장 정확하다. **생각이 필요한 일에만** 쓰고 타이핑에는 쓰지 않는다.

| 맡는 일 | 산출물 | 턴 상한 |
|---|---|---|
| 아키텍처·설계 | `docs/specs/*.md`(인터페이스·데이터 흐름·실패 처리·테스트 목록) | ≤10 |
| 테스트 계약 | `tests/test_*.py`(실패하는 상태로 시작, 경계값·오류 경로 포함) | ≤10 |
| 복합 디버깅 | 원인 가설 + **최소 패치**(§3 에스컬레이션 3단) | ≤10 |
| diff 감수 | 무료 체인이 만든 diff 검토: 계약 위반·보안·회귀·불가침 파일 | ≤5 |

입력 포장: 지시서 첫 줄에 `# lane: code` 여부, 관련 파일 경로(내용 붙여넣지 않음 — 필요한 부분만 offset/limit 로 읽는다), 기대 산출물 경로, 건드리면 안 되는 목록. 호출은 판정형 12회·수정형 18회 이내.

---

## 2. 모델별 프롬프트·출력 지침 템플릿

### 2.1 공통 규칙 (모든 모델)

1. **전체 파일 재작성 금지.** 기존 파일은 `edit`(old→new) 또는 함수 교체 또는 unified diff 로만 바꾼다. `write` 는 **새 파일**에만 허용.
2. `old` 는 파일에서 **정확히 1번** 나타나는 문자열(앞뒤 문맥 2~3줄 포함). 0번·2번 이상이면 도구가 거부하고 모델에게 다시 시킨다.
3. 설명·인사·사과 금지. 출력은 형식 하나만.
4. 매 편집 직후 `py_compile`, 이어서 대상 테스트 1개만 실행(전체 스위트는 공통 뼈대 수정 때만).
5. 새 import·의존성·파일 추가는 지시서에 있을 때만.
6. 텍스트는 UTF-8(BOM 없음). 불가침 목록(`studio/.env`·`queue/`·`chrome_youtube_profile/`·`models_*`·`kits/` 등) 접근 금지.

### 2.2 출력 형식 3종 (작업 단위별 선택)

**A. edit JSON — 기본(L0·L1, 현행 `fallback_coder` 도구)**

```json
{"tool":"edit","args":{"path":"studio/x.py","old":"    return a+b\n","new":"    return a + b if b else a\n"}}
```

**B. 함수 교체 — L0 기본**: 모델은 함수 전체만 낸다. 하네스가 AST 로 같은 이름의 함수를 찾아 줄 범위를 치환한다.

````
```python
def normalize(text: str) -> str:
    ...
```
````

(함수명 불일치·함수 2개 이상·구문 오류면 하네스가 거부하고 §3 재시도.)

**C. unified diff — L1 중·대형 수정(여러 hunk)**

```diff
--- a/studio/x.py
+++ b/studio/x.py
@@ -12,3 +12,4 @@
 def f(a, b):
-    return a+b
+    return a + b if b else a
```

하네스는 `git apply --check` 로 먼저 검증하고, 실패하면 모델에게 hunk 오류 메시지만 돌려준다.

### 2.3 모델별 프롬프트 골격

**L0 (로컬)** — 짧고 단정적, 예시 중심, 한국어 지시 + 영어 코드 식별자.

```
너는 함수 1개만 고치는 코더다. 아래 함수만 출력한다. 다른 말 금지.
[규칙] 시그니처 유지 · 새 import 금지 · 40줄 이내 · 코드블록 1개
[함수] ...  [테스트] ...  [실패 로그] (재시도 때만, ≤15줄)
```

**L1 (무료 API)** — 역할·범위·스키마·한도를 항목화. JSON 한 개 출력, 잘림 방지를 위해 "코드 150줄 이내, 넘으면 {"tool":"done","args":{"summary":"분할 필요"}}" 를 명시.

**L2 (클로드)** — 목표·완료 기준·금지 사항만 준다. 구현 방법은 지시하지 않는다. 산출물은 설계 md·테스트 py·리뷰 코멘트.

### 2.4 실패 보고 포맷 (재시도 입력 — 에러 트레이스 요약)

재시도 때 원문 트레이스를 통째로 넣지 않고 **아래 5줄로 요약**한다(현행 `_trim_pytest`, 1200자를 이 형식으로 규격화).

```
[실패 테스트] tests/test_x.py::test_case
[예외] AssertionError: expected 3, got 2
[위치] studio/x.py:42 in f
[기대 vs 실제] 3 / 2
[직전 시도 요지] "b 가 0 일 때 분기 추가" (diff 5줄)
```

---

## 3. 재시도·에스컬레이션 규약

```
시도1 (해당 층 모델)
  └─ 실패 → 에러 트레이스 요약(§2.4) 붙여 시도2 (같은 모델, 1회만)
        └─ 실패 → 상위 모델로 에스컬레이션 (L0→L1, L1→L2)
```

| 단계 | 조건 | 동작 |
|---|---|---|
| 1차 | 첫 시도 | 단위 크기·포장 규격 준수 확인(하네스 사전검증) |
| 재시도(1회) | 테스트 실패·구문 오류·형식 위반 | **요약된 트레이스 + 직전 diff 요지** 만 추가, 컨텍스트 증식 금지 |
| 에스컬레이션 | 재시도도 실패 | 상위 층으로 이관. 이관 패킷 = 원 지시 + 시도1·2 diff + 요약 트레이스 2건 |
| 중단 | L2 까지 실패, 또는 동일 에러 시그니처 반복 | 작업 중단, 어디까지 했는지 3줄 보고(무한 루프 금지) |

세부 규칙:
- **에스컬레이션 즉시 트리거(재시도 없이)**: 출력 잘림 2회 연속, JSON 형식 3턴 연속 실패(현행 `bad>=3`), 불가침 경로 접근 시도, 지시서 범위 밖 파일 수정 시도.
- **상향 전달 시 컨텍스트 축소**: 상위 모델에는 전체 대화가 아니라 §2.4 요약만 전달한다(토큰 절약, 하위 모델의 잘못된 추론 전염 방지).
- **L1 내부 체인**(gemini→groq→openrouter→nvidia→ollama)은 에스컬레이션이 아니라 **가용성 폴백**이다(키 없음·429·타임아웃). 품질 실패와 가용성 실패를 구분해 기록한다: `fail_kind = quality | format | truncated | unavailable`.
- 가용성 실패는 재시도 횟수를 소모하지 않는다. 품질·형식 실패만 소모한다.
- 클로드 구독 한도 소진 시(현행 백업 시나리오)는 L2 대신 L1 최상위 모델 + `think=True` 로 대체하고 리포트 라벨에 `degraded` 표시.
- **감수 필수**: L0/L1 이 만든 diff 중 ① 공통 뼈대(`studio/pipeline/`, `ai_gateway/`) ② 30줄 초과 ③ 에스컬레이션을 거친 것은 L2 가 diff 감수 후 커밋한다.

---

### 3.1 즉각 장애 전환(Failover) + 실패 맥락 인계(Handoff Package)

**원칙: 기다리지 않고 바로 다음 모델로 넘기되, 처음부터 다시 시작하지 않고 앞 모델의 실패 맥락을 이어받아 고친다.**

**(1) 즉각 전환 트리거 — 감지 즉시 대기·재시도 없이 다음 모델로**

| 감지 | 판정 | `fail_kind` |
|---|---|---|
| 타임아웃(모델별 상한 초과, 기본 120초) | 즉시 전환 | `unavailable` |
| 빈 응답·공백만 반환 | 즉시 전환 | `format` |
| 구문 오류(`py_compile`/`ast.parse` 실패, JSON 파싱 실패) | 즉시 전환 | `format` |
| `pytest` 실패 | 즉시 전환(같은 모델 재시도 없음) | `quality` |
| 429·키 없음·연결 오류 | 즉시 전환 | `unavailable` |

- 전환 순서는 §3 체인(gemini→groq→openrouter→nvidia→ollama, 이후 L2 클로드)을 그대로 쓴다. 대기(sleep)·백오프 금지.
- 이 절은 §3 의 "같은 모델 1회 재시도"보다 우선한다: 위 5종은 재시도 없이 바로 전환하고, 인계 패키지로 다음 모델이 이어받는다.
- 전체 체인이 소진되면 중단하고 3줄 보고(무한 루프 금지). 같은 `error_signature` 가 2번 반복되면 체인 잔여와 무관하게 L2 로 건너뛴다.

**(2) 표준 인계 파일 `handoff_context.json`**

작업 폴더(`output/coder_handoff/<task_id>/handoff_context.json`)에 실패 때마다 갱신·누적한다. 다음 모델 프롬프트에는 이 파일을 §2.4 요약 형태로 넣는다(원문 전체 금지).

```json
{
  "schema": "handoff_context/v1",
  "task_id": "chat_7859175861",
  "original_instruction": "원 지시 요약(≤500자)",
  "target_files": ["studio/x.py"],
  "chain_position": {"from": "gemini/...", "to": "groq/...", "tier": "L1", "attempt_no": 2},
  "fail_kind": "quality | format | truncated | unavailable",
  "partial_work": {
    "diff": "실패 모델이 만든 부분 코드 unified diff (최대 80줄, 초과 시 앞뒤 절단)",
    "applied": true,
    "worktree_state": "diff 적용 상태 유지 | 롤백됨"
  },
  "failed_tests": ["tests/test_x.py::test_case"],
  "error_summary": [
    {"test": "tests/test_x.py::test_case", "exception": "AssertionError: expected 3, got 2",
     "location": "studio/x.py:42 in f", "expected_vs_actual": "3 / 2"}
  ],
  "error_signature": "AssertionError@studio/x.py:42",
  "forbidden_approaches": [
    "b==0 분기를 f 바깥에서 처리하는 방식(시도1 실패)",
    "전체 파일 재작성(범위 이탈)"
  ],
  "keep": ["이미 통과한 test_a, test_b 는 건드리지 않는다"],
  "history": [{"model": "gemini/...", "fail_kind": "quality", "error_signature": "...", "sec": 41}]
}
```

필드 규칙:
- `partial_work.diff`: 실패 모델 출력 중 **구문이 유효한 부분만**(구문 오류·빈 응답이면 빈 문자열, `applied:false`).
- `error_summary`: §2.4 5줄 형식 필드, 최대 3건. 트레이스 원문은 넣지 않는다.
- `forbidden_approaches`: 실패한 접근을 1줄씩 누적(최대 5줄). 다음 모델은 이를 **다시 시도하지 않는다**.
- `history`: 앞선 모델 목록·실패 종류만(토큰 절약). 하위 모델의 추론 서술은 넣지 않는다(오류 전염 방지).

**(3) 다음 모델에게 주는 지시 골격 ("이어서 재구성·수정")**

```
[역할] 앞 모델이 실패한 작업을 이어서 수정한다. 처음부터 다시 쓰지 않는다.
[입력] handoff_context.json (원 지시 / 부분 diff / 실패 테스트 / 에러 요약 / 금지 접근)
[규칙] 1) partial_work.diff 가 유효하면 그것을 출발점으로 실패 테스트만 통과하도록 최소 수정
       2) forbidden_approaches 의 방식은 쓰지 않는다
       3) keep 의 통과 테스트는 깨지 않는다
       4) diff 가 무효(구문 오류·빈 응답)면 원 지시 + 에러 요약만으로 새로 작성하되 금지 접근은 지킨다
[출력] §2.2 에서 지정한 출력 형식 그대로
```

**(4) 하네스 동작**
1. 실패 감지 → `build_handoff(obs, prev_ctx) -> dict` 로 `handoff_context.json` 갱신.
2. `partial_work.diff` 가 구문 유효하고 적용 가능하면 worktree 에 유지, 아니면 `git checkout -- <target_files>` 로 롤백(불가침 경로 제외).
3. 다음 모델 호출 시 위 골격 + 패키지를 주입. 성공하면 `history` 를 `output/coder_stats.jsonl` 에 합쳐 기록.
4. L2(클로드)로 넘어갈 때도 같은 패키지를 쓴다(§3 "컨텍스트 축소" 준수).

---

## 4. 작업 → 층 자동 배정표

| 작업 종류 | 시작 층 | 비고 |
|---|---|---|
| 오타·상수·문구·1줄 수정 | L0 | 테스트 불필요 시 `py_compile` 만 |
| 함수 1개 신규·버그 수정(원인 명확) | L0 | 예시 테스트 1개 필수 |
| 모듈 신규(≤150줄) + 테스트 | L1 | 계약 테스트 선행 |
| 파일 2~3개 연동 수정 | L1(파일별 분할) | 파일마다 별도 호출, 인터페이스는 시그니처 고정 |
| 설계·테스트 계약·인터페이스 변경 | L2 | 산출물은 md·test 만 |
| 원인 불명 버그·재현 어려움·동시성·렌더 파이프라인 | L2 | 가설→최소 패치 |
| 보안·결제·업로드 게이트·불가침 인접 | L2 | 무료 체인에 맡기지 않음 |

---

## 5. 오류율을 낮추는 하네스 사전·사후 검증

모델에게 "조심하라"고 말하는 대신 **하네스가 걸러낸다**.

| 시점 | 검증 | 실패 시 |
|---|---|---|
| 입력 전 | 포장 규격 린트: 글자 수·필수 항목(시그니처·테스트)·줄 수 상한 | 모델 호출 안 하고 작업 쪼개기 요청 |
| 출력 직후 | 형식 파서(JSON/함수/diff), 잘림 감지(닫히지 않은 펜스·괄호) | `format`/`truncated` 실패로 기록, 재시도 |
| 적용 직후 | `old` 유일성, 경로 안전(`safe_path`), 불가침 목록 | 거부 + 사유만 모델에 반환 |
| 적용 후 | `py_compile` → 대상 테스트 → (L1 이상) 관련 테스트 묶음 | §3 재시도 |
| 완료 시 | diff 크기·범위 점검(지시서 밖 파일 변경 없음) | 범위 초과 시 되돌리고 에스컬레이션 |

---

## 6. 기존 `fallback_coder.py` / `ai_gateway/router.py` 연동 설계

현황 정리:
- `fallback_coder._default_generate` 는 모델 층 구분 없이 `gemini_text.generate(task_type="code", prefer_local=True)` 한 경로다. `maxOutputTokens=2048` 고정, 단위 크기 검증 없음, 재시도는 `critique` 옵션 1건뿐이다.
- `router.resolve/route_and_run` 은 `task_type`(현재 `script_hook` 등 6종) → chain 순서의 모델 배정·폴백을 이미 갖췄으나 **코딩 task_type 이 없다**.

### Phase 1 — 규격을 설정·검증으로 강제 (파일 3개, 기존 동작 호환)

1. **`ai_gateway/routing_config.json`** 에 코딩 라우트 추가(kind=`text`):
   - `code_micro`(L0 함수 단위): chain `qwen3:14b`→`gemma4`, `limits`:`{max_prompt_chars:6000, max_new_lines:40, max_diff_lines:30, require_test:true, think:false}`
   - `code_module`(L1 모듈 단위): chain 무료 4종 순서, `limits`:`{max_prompt_chars:12000, max_output_tokens:4000, output:"json"}`
   - `code_review`(L2): `claude`, `limits`:`{max_turns:10}`
   - `escalate_to` 필드로 `code_micro→code_module→code_review` 체인을 데이터로 선언(코드에 하드코딩 금지).
2. **신규 `studio/coder_packager.py`**(순수 함수, 네트워크 없음): §1 의 포장 템플릿 3종을 만들고 `lint(pack) -> list[str]` 로 규격 위반(글자 수 초과·시그니처/테스트 누락)을 반환. 위반이면 호출하지 않고 "쪼개라" 결과를 낸다.
3. **신규 `studio/coder_parsers.py`**: `parse_function_block`(AST 로 함수 치환), `parse_unified_diff`(`git apply --check`), `detect_truncation`. `fallback_coder.parse_action`/`run_tool(edit)` 가 이를 사용.
4. **테스트 계약** `tests/test_coder_packager.py`·`tests/test_coder_parsers.py`: 상한 경계값(40줄/41줄), 시그니처 누락 거부, 잘린 JSON 감지, `old` 중복 거부, 함수명 불일치 거부.
5. `fallback_coder._default_generate` 가 `task_type` 인자를 받아 `limits` 로 `maxOutputTokens`·`think`·`temperature` 를 정한다(기본값은 현행 유지 → 기존 호출 호환).

### Phase 2 — 재시도·에스컬레이션 자동화

1. **`fallback_coder.run` 에 실패 분류**: 반환 dict 에 `fail_kind`(`quality|format|truncated|unavailable`)·`attempts`·`tier` 추가. `_trim_pytest` 출력을 §2.4 5줄 포맷으로 정규화(`summarize_failure(obs) -> str`).
2. **재시도 1회 규칙**: 품질·형식 실패 시 요약 트레이스만 붙여 같은 층에서 1회. 가용성 실패는 카운트 제외.
3. **`router.escalate(task_type, packet)`**(신규 함수): `resolve` 로 다음 층 `order` 를 얻어 `route_and_run` 으로 이관 패킷(원 지시+diff 2건+요약 2건) 전달. 최종 실패 시 `RouteError` 대신 `{ok:false, report:3줄}` 반환.
4. **리포트 라벨 확장**: 현행 `[fallback-coder: provider/model]` → `[coder: L1 gemini/… · attempts 2 · escalated L0→L1]`. 클로드 감수 대상 판정 `needs_review`(§3 감수 필수 조건)를 결과에 포함.
5. **관측**: `output/coder_stats.jsonl` 에 (task_type, tier, model, fail_kind, attempts, 성공 여부) 1줄씩 기록 → 모델별 오류율을 집계해 `routing_config.json` chain 순서를 데이터로 조정(1~2주 후).
6. **즉각 전환·인계(§3.1)**: `fallback_coder` 에 `build_handoff(obs, prev_ctx)`·`write_handoff(task_id, ctx)` 추가, 타임아웃·빈 응답·구문 오류·pytest 실패 시 대기 없이 다음 provider 로 전환하며 `handoff_context.json` 을 프롬프트에 주입. 계약 `tests/test_coder_handoff.py`: ① 빈 응답→즉시 전환 ② 구문 오류 diff 는 `applied:false` ③ 두 번째 모델 프롬프트에 `forbidden_approaches` 포함 ④ 같은 `error_signature` 2회→L2 점프 ⑤ 스키마 필수 키 검증.
7. **테스트 계약** `tests/test_coder_escalation.py`: 가짜 `generate` 로 ① 1차 실패→재시도 성공 ② 재시도 실패→상위 층 이관 ③ `unavailable` 은 재시도 미소모 ④ 3층 모두 실패 시 3줄 보고 ⑤ 잘림 2회 연속 즉시 에스컬레이션.

### 구현 순서(역할 분담 준수)

1. 클로드: 이 문서 + 위 테스트 계약 3개(실패 상태) 작성 (≤10턴).
2. `python -m studio.fallback_coder` 로 `coder_packager`·`coder_parsers` 구현 → Phase 1 테스트 통과.
3. 같은 방식으로 Phase 2. 공통 뼈대(`router.py`) 수정이라 완료 후 전체 스위트 1회.
4. 클로드: diff 감수 1회(§3 감수 필수 대상) 후 커밋.

---

## 7. 점검표 (작업 착수 전 30초)

- [ ] 단위가 층 한계 안인가(함수 ≤40줄 / 모듈 ≤150줄)?
- [ ] 테스트(예시 1개 이상)가 먼저 있는가?
- [ ] 출력 형식(edit JSON / 함수 교체 / diff)을 지정했는가? 전체 파일 재작성 요청은 없는가?
- [ ] 실패 시 재시도 1회 → 상위 층 이관 경로가 정해졌는가?
- [ ] 실패 시 `handoff_context.json`(부분 diff·실패 테스트·에러 요약·금지 접근)으로 이어받기가 가능한가(§3.1)?
- [ ] 불가침 경로·git push·결제·업로드에 닿지 않는가?
