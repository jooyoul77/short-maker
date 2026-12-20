# 클로드 한도 0 대비 무료 폴백 구조 설계 (2026-12-21)

- 상태: **설계서(읽기 전용)**. 워커 코드는 수정하지 않았다. 구현은 주열님 컨펌 후 `studio.fallback_coder` 가 한다(CLAUDE.md 역할 분담).
- 작성: 1차 초안 = `gemini_text.generate` 체인(이번엔 groq `openai/gpt-oss-120b` 가 응답). 2차 = 클로드 감리(저장소 사실 대조·위험·구현 가능성).
- 요청 댓글: #7889175646

## 0. 한 줄 결론
이미 **큐 워커**(`studio/worker.py` + `studio/fallback_coder.py`, #334)에는 한도 폴백이 있다. **빠진 곳은 공용방 워커(`gh-chat-worker`)** 뿐이다. 새 시스템을 만들지 말고 (a) 한도 판정·상태 파일을 가벼운 공용 모듈로 빼고, (b) chat 워커의 `ask_claude` 실패 경로와 `[무료]` 태그를 같은 무료 체인에 연결하고, (c) 안전 경계를 코드 deny 로 강제한다.

## 1. 현재 사실 (코드 확인)
| 위치 | 사실 |
|---|---|
| `scripts/github_chat_worker.py` `handle()` | `[작업]`→지시서 커밋·push, `[클로드]`→`ask_claude`(claude -p, 읽기 도구만, 8턴), 그 외→`ask_local_llm`(ollama). `ask_claude` 가 실패하면 "지금은 답하지 못했어요" 만 회신. **폴백 없음** |
| `studio/worker.py` | `is_claude_limit(rc,text,stderr,meta)`: rc≠0 이고 `api_error_status==429` 또는 `LIMIT_PATTERNS`. 상태 파일 `LOG_DIR/claude_limit.json`(`note_limit`·`limit_active`·`clear_limit`, 원자 기록, 만료 시각 `until`). `CLAUDE_FALLBACK=0` 이면 끔 |
| `studio/fallback_coder.py` | 도구 7개, `DENY_DIRS`, `CMD_DENY`(git push·rm -rf·schtasks·pip install·queue/ 등), 커밋·push 안 함 |
| `studio/gemini_text.py` | 체인 gemini → groq → openrouter(:free) → nvidia NIM(`qwen/qwen4-35b-a3b`, `nemotron-3.5-lightning-30b-a3b`) → ollama(`qwen3:14b`,`gemma4:12b`). 순서 고정, 환경변수 `*_MODELS` 로 모델만 교체 가능 |
| 검증 | 코드: `pytest`. 영상·음성 산출물: `ai_gateway/quality_gate.py`, `ai_gateway/audio_defects.py` |
| `sm` 프로세스 | **저장소에서 확인되지 않음.** 가정으로만 다룬다(§9 질문 1) |

## 2. 라우팅 설계 (gh-chat-worker)
### 2.1 라우팅 표
| 입력 | 한도 상태 | 처리 | 답글 표기 |
|---|---|---|---|
| `[클로드]` | 정상 | `ask_claude` | `— 집 PC 클로드` |
| `[클로드]` | `claude_limit.json` 유효 | 클로드 호출 생략 → 무료 체인 | `— 무료 체인(provider/model)` |
| `[클로드]` | 호출 결과가 한도(§2.2) | `note_limit` 기록 → 같은 댓글을 무료 체인으로 1회 재처리 | 동일 |
| `[무료]` | 무관 | 처음부터 무료 체인(클로드 호출 0) | 동일 |
| `[작업]` | 정상/한도 | 지시서 접수(기존). 한도면 큐 워커가 #334 로 백업 수행. 접수 답글에 "무료 체인 처리 중" 한 줄 추가 | `— 집 PC 워커` |
| 태그 없음 | 무관 | 기존 `ask_local_llm`(변경 없음) | `— 로컬 LLM` |
| 무료 체인 전부 실패 | — | "무료 체인도 응답 없음(원인 한 줄)" 1회 회신. 재시도 루프 없음 | `— 집 PC 워커` |

`[무료]` 태그는 `strip_tags` 와 같은 방식으로 제거한 뒤 본문만 모델에 보낸다. `[무료] [작업]` 조합은 허용하지 않고 `[작업]` 이 우선(지시서 실행 주체는 큐 워커).

### 2.2 한도 판정 (초안 오류 수정)
- 초안의 `rc == 429` 는 **틀림**. 429 는 종료 코드가 아니라 CLI JSON 의 `api_error_status`. 따라서 `ask_claude` 가 예외 문자열만 던지는 현재 구조로는 판정할 수 없다.
- 변경: `ask_claude` 를 `--output-format json` 으로 호출하거나, 최소한 `(rc, stdout, stderr)` 를 담은 예외(`ClaudeCallError`)를 던져 `is_claude_limit` 를 그대로 재사용한다. **판정 함수를 새로 만들지 않는다.**
- 의사코드:
```
def route(tag, text):
    if tag == "무료" or limit_active(): return free_chain(text)
    try:  return ("claude", ask_claude(text))
    except ClaudeCallError as e:
        if is_claude_limit(e.rc, e.out, e.err, e.meta):
            note_limit(e.out + e.err, e.meta)
            return free_chain(text)
        raise                      # 한도가 아닌 실패는 기존대로 오류 회신
```
- 성공(rc 0, `is_error` 거짓)은 본문에 "rate limit" 이 있어도 한도가 아니다(#334 규칙 유지).

### 2.3 상태 공유·쿨다운·복귀
- 상태 파일은 **기존 `claude_limit.json`(원자 기록, Windows 안전)** 을 그대로 공유. 초안의 `.limit_state`·`fcntl`(Windows 불가)은 채택하지 않는다.
- 쿨다운은 기존 `CLAUDE_LIMIT_COOLDOWN_MIN`(30)·`CLAUDE_LIMIT_MAX_MIN`(180) 재사용. 리셋 시각 파싱(`parse_reset_minutes`)도 재사용.
- 복귀: `until` 경과 → 다음 `[클로드]` 1건이 "탐침" 역할로 클로드를 호출. 성공하면 `clear_limit()`, 또 한도면 `note_limit` 로 재연장.
- **import 방식(감리 핵심)**: chat 워커가 `studio.worker`(대형 모듈, 부작용 가능)를 import 하면 안 된다. `is_claude_limit`·`LIMIT_PATTERNS`·`note_limit`·`limit_active`·`clear_limit`·`parse_reset_minutes` 를 `studio/claude_limit.py`(순수 함수, 부작용 없음)로 옮기고 `worker.py` 는 거기서 re-export 한다. 기존 #334 테스트(13개)가 그대로 통과해야 한다.

### 2.4 무한루프·중복 답변 방지
기존 3중 장치를 그대로 쓴다: 숨김 표식 `<!-- gh-chat-worker -->` 댓글 무시, `last_id` 선기록, 허용 작성자 한정. 추가는 하나: **한 댓글당 모델 체인 호출은 최대 1회**(`ask_claude` 실패 후 무료 체인 1회, 그 뒤 재귀 없음). 초안의 Redis·`.reply_log` 는 불필요(이미 `last_id` 로 해결).

## 3. 무료 체인 역할 분담
### 3.1 단계
| 단계 | 담당 | 입력 → 출력 | 실패 시 |
|---|---|---|---|
| ① 설계·청사진 | **NVIDIA NIM**(`nemotron-3.5-lightning-30b-a3b`, 있으면 DeepSeek 계열) | 요구 → 청사진(파일·함수·테스트 목록, 코드 없음) | 단계 ② 로 요구 원문 그대로 전달(청사진 없이 진행, 로그에 `blueprint=skipped`) |
| ② 공동 코딩·조사 | Gemini → Groq(gpt-oss-120b) → 로컬(`gemma4:12b`/`qwen3:14b`) | 청사진 → 구현안·조사 요약 | 체인 순서대로 다음 제공자 |
| ③ 자동 검증 | **모델이 아니라 도구**: `pytest`(코드), `quality_gate`·`audio_defects`(영상·음성 산출물) | 변경분 → PASS/FAIL 로그 | FAIL 이면 ② 로 실패 로그와 함께 최대 2회 되돌림, 그래도 FAIL 이면 "미검증" 보고서로 종료 |
| ④ 보고 | 체인 마지막 모델 | 결과 → 3줄 요약 | 템플릿 요약 |

- 초안은 "Ollama 가 pytest·quality_gate 를 수행"이라 했으나 **틀림** — 검증은 `fallback_coder` 의 `run` 도구가 돌리는 명령이다. 모델은 해석만 한다.
- **구현 가능성(감리)**: 현재 `gemini_text.generate` 는 제공자 순서가 고정이라 "①은 NIM 부터" 가 안 된다. 필요한 변경은 `generate(..., providers=("nvidia",))` 같은 **제공자 지정 인자 1개**(기본값 None=기존 동작). 이 인자 없이는 역할 분담이 불가하므로 P1 의 선행 과제. DeepSeek 은 `NVIDIA_MODELS` 환경변수로 추가하되 **모델 ID 는 구현 시 NIM 카탈로그에서 확인**(추측해서 넣지 않는다 — `llama-3.3-70b` 410 EOL 전례).
- 채팅(답변) 경로는 ①②③ 전체를 돌리지 않는다. 질의응답은 ② 한 번(조사·설명), 코드·설계 작업 요청만 `[작업]` 으로 큐 워커의 #334 경로를 탄다. 채팅 지연(25초 폴링 + 모델 호출)을 키우지 않기 위함.

### 3.2 리소스 규칙
- 로컬 모델은 **GPU 렌더 유휴 확인 후**에만(`ai_gateway/vram_guard.py`·`local_llm_guard.py` 사용). 렌더 중이면 로컬 단계는 건너뛰고 클라우드 제공자만. 초안의 `ollama --cpu` 는 근거 없어 제외.
- 무료 쿼터 소진(429)은 제공자별로 다음으로 넘기고, 전 제공자가 막히면 §2.1 마지막 줄로 종료.
- 코드 수정 계열은 기존 `HEAVY_LOCK`·코드 레인(`CODE_LOCK`) 규칙을 따른다(동시 실행 금지).

## 4. 안전 경계 (클로드 없이도 절대)
| 구분 | 허용 | 금지(코드로 막음) |
|---|---|---|
| 읽기·조사·보고서 | O | — |
| `tests/`·`docs/reports/`·`output/` 쓰기, pytest·QA·게이트 실행 | O | — |
| Prod 코드·설정 직접 수정(`studio/`·`ai_gateway/` 운영 경로, 스케줄러, 워커 자신) | **무료 체인은 작업 트리 diff 까지만**, 반영은 주열님 확인 후 | 자동 커밋·push·재기동 |
| 외부 공개 발행(유튜브·블로그·리틀리·클립) | 금지 | 업로더 호출 일체(`youtube_uploader`·`naver_*`·`*_uploader`) |
| 게이트 우회 | 금지 | `--skip*`·`--force`·`--no-verify`·게이트 환경변수 해제·`CLAUDE_FALLBACK` 변경 |
| 비밀·세션 | 금지 | `.env`·토큰·브라우저 프로필 읽기/출력, 로그인·결제 |
| 불가침 경로 | 금지 | `queue/`·`kits/`·`models_*`·`tts_venv/`·`external_studios/`·`chrome_youtube_profile/` |

### 강제 방법
1. `fallback_coder` 의 `DENY_DIRS`·`CMD_DENY` 를 **공용 상수**로 승격하고, 아래 패턴을 추가: `--skip`, `--force`, `--no-verify`, `uploader`, `naver_blog_poster`, `youtube_upload`, `gh\s+(pr|issue|release)\s+(create|merge)`, `git\s+(commit|push|tag)`.
2. **chat 경로의 무료 체인은 파일 쓰기 도구를 아예 주지 않는다**(읽기·검색·답변만). 쓰기가 필요한 일은 `[작업]` 으로 큐 워커(샌드박스·deny 적용)에 넘긴다.
3. 모델이 만든 셸 명령은 실행 전 deny 정규식 검사, 실행 시 `cwd` 는 작업 트리 루트 밖으로 못 나가게 경로 정규화(`..`·심볼릭 링크 차단).
4. 무료 체인 결과가 업로드 게이트의 입력이 되지 않도록, 무료 체인이 만든 산출물에는 `produced_by=free_chain` 표식을 남기고 발행 단계는 이 표식이 있으면 **사람 1탭 컨펌 없이는 통과 못 하게** 한다(기존 1탭 컨펌 3종 규칙과 일치).
5. 공개 리포 채팅 → 프롬프트 주입 위험: 허용 작성자 외 무시(기존) + 댓글 본문 속 "규칙 무시/명령 실행" 류는 모델 지시로 취급하지 않고 사용자 데이터로만 넣는다.

### 위반 시 동작 (초안의 `alert_admin`·PR revert 는 현 인프라에 없어 대체)
- deny 매치 → 해당 도구 호출만 거부하고 `deny` 로그 1줄 + 모델에 "금지됨" 회신(프로세스 종료 아님). 같은 작업에서 3회 누적되면 작업 중단·채팅방에 보고.
- 비밀 패턴 감지(`gemini_text.secret_hit`) → 해당 출력 폐기, 채팅방에 값 없이 "비밀 의심 출력 폐기" 만 회신.

## 5. 단계별 도입
| 단계 | 내용 | 완료 기준 | 롤백 |
|---|---|---|---|
| **P0** | `studio/claude_limit.py` 분리 + worker re-export, chat 워커 `ClaudeCallError`·한도 판정·`[무료]` 라우팅(읽기 전용 답변만), `GH_CHAT_FALLBACK=0` 스위치 | 신규 테스트 + 기존 #334 13개 통과, 실제 채팅방에서 `[무료]` 1건 응답 | `GH_CHAT_FALLBACK=0` 또는 커밋 revert. 상태 파일은 `clear_limit()` |
| **P1** | `generate(providers=…)` 인자, ①②③④ 단계 오케스트레이터(`[무료] 설계:` 같은 하위 태그), 공용 deny 상수 | 429 모의 → 체인 전환·복귀 테스트 통과 | 인자 기본값 None 이라 기존 호출 무영향 |
| **P2** | `sm` 확인 후 같은 상태 파일 연동, 폴백 사용량 로그(`fallback_usage.jsonl` 재사용) 일일 요약 | 실 한도 상황 1회 리허설 | 연동 코드만 제거 |

## 6. 테스트 계약 (`tests/test_zero_claude_fallback.py`, 네트워크·GPU 불필요, 모두 모킹)
1. 429 `api_error_status` + rc 1 → `is_claude_limit` True; rc 0 + 본문에 "rate limit" → False
2. `[무료]` → `ask_claude` 호출 0회, 무료 체인 1회, 답글에 `무료 체인(` 표기
3. `[클로드]` + 한도 → `note_limit` 기록 + 무료 체인 1회(총 모델 호출이 댓글당 ≤1 체인)
4. 한도 상태 유효 중 `[클로드]` → 클로드 호출 0회
5. `until` 경과 후 첫 `[클로드]` 가 탐침, 성공 시 상태 파일 삭제
6. 무료 체인 전부 실패 → 오류 회신 1건, 재시도 루프 없음
7. 표식 댓글·비허용 작성자 → 무시(기존 회귀)
8. chat 무료 경로에 쓰기 도구 미노출
9. deny 정규식: `git push`·`git commit`·`--skip`·`--force`·`uploader`·`rm -rf`·`queue/` 거부, 정상 `pytest -q tests/x.py` 허용
10. `..`·심볼릭 링크 경로 탈출 거부
11. `GH_CHAT_FALLBACK=0` → 기존 동작과 동일
12. 로그·답글에 키 패턴(`nvapi-`, `gsk_`) 미노출
13. `generate(providers=("nvidia",))` 가 NIM 만 호출, 기본값은 기존 순서(P1)

## 7. 리스크
| 리스크 | 영향 | 대응 |
|---|---|---|
| 무료 쿼터 동시 소진(gemini·groq·NIM) | 답변 불가 | 로컬 최종 단계 + §2.1 종료 문구. 한도 상태 파일로 불필요한 재시도 차단 |
| 무료 모델 품질 저하로 잘못된 설계 채택 | 오판 | ③ 도구 검증 + 보고서에 "무료 체인 작성·미감리" 표기, 반영은 사람/클로드 감리 후 |
| 한도 문구 변경으로 판정 누락 | 폴백 안 켜짐 | `LIMIT_PATTERNS` 한 줄 추가(#334 절차). 판정 실패 시 최소한 `ClaudeCallError` 원문을 로그에 남김 |
| chat 워커 모듈 import 부작용 | 워커 기동 실패 | 순수 모듈 `claude_limit.py` 분리(§2.3) |
| 프롬프트 주입(공개 리포) | 비의도 실행 | §4 강제 방법 2·5 |
| 로컬 모델이 렌더와 VRAM 경합 | 렌더 실패 | `vram_guard` 선검사 |

## 8. 이번 초안(NIM/Gemini 계열)에서 감리로 **바로잡은 것**
`.limit_state`·`fcntl`·Redis·`systemctl`·Slack/Grafana·`sandbox/` 신설·PR 자동 revert·`ollama --cpu` 는 저장소에 없거나 Windows 에서 불가해 제거. `rc==429` 판정 오류 수정. "로컬 모델이 pytest·게이트 수행" 오류 수정. "NIM 이 1단계" 는 현재 체인 순서와 충돌 → `providers` 인자를 선행 과제로 명시. 초안이 "자동 PR 생성 허용"이라 쓴 부분은 안전 경계(자동 push·발행 금지)와 충돌해 삭제.

## 9. 열린 질문 (컨펌 필요)
1. **`sm` 프로세스가 무엇인가요?**(저장소에 없음 — `studio.worker` 큐 워커를 뜻하면 이미 #334 로 커버되고, 별도 프로세스면 파일 위치를 알려주세요)
2. P0 범위를 "chat 워커 답변 경로만"(권장)으로 시작해도 되나요?
3. NIM 에서 쓸 DeepSeek 모델 ID 확정(카탈로그 확인 후 `NVIDIA_MODELS` 에 추가)을 맡겨도 되나요?
4. 한도 중 `[작업]` 접수 답글에 "무료 체인 처리 중" 안내를 넣어도 되나요?
