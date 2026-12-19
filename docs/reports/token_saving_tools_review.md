# 토큰 절약·컨텍스트 압축 오픈소스 조사 (플러그인 이식 관점)

작성: 2026-12-19 · 범위: 조사·비교만(코드 수정 없음) · 기준: `docs/specs/UNIFIED_FRAMEWORK_PLAN.md` Phase 1~2, `docs/specs/STANDARD_CODE_ARCHITECTURE.md` 2-10(플러그인 = `manifest.json` + `adapter.py ≤150줄` + `selftest.py`, 폴더 삭제 시 `fallback` 우회)

## 0. 한 줄 결론
**TOP1 = RTK(이미 설치·운영 중)를 `plugins/rtk`로 공식화**, **TOP2 = Repomix `--compress`를 `fallback_coder` 입력 패커로 추가**. LLMLingua-2는 Phase 2 후반 "섀도 측정" 후보, GPTCache는 제외.

## 1. 조사 방법과 한계 (정직 고지)
- 웹 검색(표준 모드)으로 라이선스·기능을 확인했다. 검증 수준을 항목별로 표시했다(✅ 이번 조사에서 출처 확인 / ⚠️ 기억 기반, 도입 전 LICENSE 파일 재확인).
- "클로드와 무료/로컬 LLM 토론"은 **실행하지 못했다**. 이번 작업은 클로드 단독 조사다. 로컬 LLM 토론이 필요하면 `fallback_coder` 체인에 아래 6개 표를 던져 반론을 받는 후속 지시서를 따로 내야 한다.
- 절감률(%)은 각 프로젝트의 자체 주장이다. 우리 환경 실측은 RTK만 있다.

## 2. 우리 환경 사실
- RTK 1.3.0 설치됨. 누적 2,158 명령, 입력 399.9K → 절감 186.4K 토큰(**46.6%**). (`rtk gain` 실측, 2026-12-19)
- 코드 지도: 이미 Graphify(`studio\graphify-out`) 사용 중 → "코드맵 요약" 계열은 중복 가능성이 크다.
- 로컬 LLM: `qwen3:14b`, `qwen2.5-coder:14b`, `my-coder` 등 Ollama. 컨텍스트 8192 제한(메모리 `draft-module-llm-limits`) → **입력이 짧아질수록 직접 이득**이 큰 구조.
- 무료 체인(gemini→groq→openrouter→nvidia→ollama)은 요청당 토큰·분당 한도가 병목 → 압축은 곧 한도 여유.

## 3. 후보 6개 비교
| # | 도구 (저장소) | 유형 | 라이선스 | 절감 효과 | 도입 난이도 | 정보 손실·오탐 위험 | `plugins/` 적합성 |
|---|---|---|---|---|---|---|---|
| 1 | **RTK** `rtk-ai/rtk` | CLI 출력 압축 프록시(Rust) | Apache-2.0 ✅(공식 README·다수 집계). MIT라 적힌 글은 포크·비공식 | 자체 주장 60~90%, **우리 실측 46.6%** | 매우 낮음(이미 설치) | 낮음~중. 압축으로 에러 상세가 줄 수 있음 → `rtk bypass` 탈출구 있음 | 높음. 외부 바이너리 = `voice_studio`·`yt-dlp`와 같은 "외부 도구 + 어댑터" 유형 |
| 2 | **Repomix** `yamadashy/repomix` | 저장소를 한 파일로 패킹, `--compress`(Tree-sitter로 시그니처만) | MIT ✅(다수 목록) | 코드 컨텍스트 대폭 감소(구현 본문 제거). 수치 미검증 | 낮음(npx 1줄, 결정적·GPU 불필요) | 중. 본문이 빠져 *수정용* 입력엔 부적합, *참조용*에만. 지원 언어 밖 파일은 조용히 누락 가능 ✅ | 높음. 단일 CLI → adapter 1개 |
| 3 | **LLMLingua / LLMLingua-2** `microsoft/LLMLingua` | 학습 기반 프롬프트 토큰 삭제(최대 20배 주장) | MIT ⚠️(이번 검색에서 확정 못 함) | 긴 문서·RAG 컨텍스트에서 큼 | 중간(파이썬 의존성·모델 다운로드, CPU도 가능하나 느림) | **높음**. 숫자·고유명사·한국어 조사 탈락 가능 → 가격·수량이 생명인 대본·주문서에 금지 | 중간. 모델 상주 필요, 서비스형(`llm-zip` MIT ✅ 래퍼도 존재) |
| 4 | **aider repo-map** `Aider-AI/aider` (재구현 `RepoMapper`) | Tree-sitter + 그래프 랭킹으로 토큰 예산 맞춘 코드맵 | aider Apache-2.0 ⚠️ / RepoMapper 라이선스 미확인 | 중간~큼 | 높음(aider 전체는 과함, 재구현 선택 필요) | 낮음~중 | 낮음. **Graphify와 기능 중복** |
| 5 | **LiteLLM 프록시 캐시** `BerriAI/litellm` | 정확일치/시맨틱 응답 캐시 + 라우터 | MIT(단 `enterprise/` 폴더는 별도 라이선스) ⚠️ | 반복 호출에만. 같은 프롬프트 재실행(재시도·재렌더)에서 100% | 중간(프록시 상시 구동) | 정확일치는 0, 시맨틱은 중 | 중간. 우리 `ai_gateway/router.py`와 역할 겹침 → 통째 도입보단 **정확일치 캐시 아이디어만 자체 구현** |
| 6 | **GPTCache** `zilliztech/GPTCache` | 시맨틱 캐시 | MIT ⚠️ | 반복 질의에만 | 중간(벡터DB 필요) | **높음**: 비슷하지만 다른 대본·수치를 같은 답으로 돌려줄 위험. 유지보수 활발도 낮다는 인상(미검증) | 낮음 |

## 4. 우리 구조에 대입
- **`claude -p` 워커**: 병목은 *도구 출력*(pytest·git·ls·빌드 로그). RTK가 정확히 이 지점. 이미 효과 입증.
- **`fallback_coder` 5단 체인**: 병목은 *입력 컨텍스트 크기*(gemini 4096토큰·ollama 8192 ctx). 코드 참조 파일을 시그니처 수준으로 줄이는 Repomix `--compress`가 맞다. 단 *수정 대상 파일은 원문 그대로* 넣는다.
- **`qwen3:14b` 로컬**: 8192 ctx에서 LLMLingua-2류는 이득이 크지만 한국어 정확도 검증 전엔 위험. 대본·가격 텍스트에는 쓰지 않는다(CLAUDE.md의 숫자 한글 읽기 규칙과 충돌).

## 5. 추천
### TOP1 — RTK → `plugins/rtk` (Phase 1 말~Phase 2-10과 함께)
- 이유: 이미 46.6% 실측, 도입 비용 0, 가역(바이너리 호출 한 줄).
- 할 일(제안, 이번엔 미실행): `plugins/rtk/manifest.json`(capabilities: `shell_output_compress`, fallback: 원본 명령 그대로 실행) + adapter가 `rtk gain` 수치를 `events.jsonl`에 일 1회 기록 → 관제탑에서 절감량 가시화. 미설치·오류 시 fallback으로 무압축 통과.
- 주의: 출력이 "비어 있음/모순"일 땐 `rtk bypass`(RTK.md 규칙 유지). 게이트·테스트 판정 명령은 종료코드 기준으로만 판정.

### TOP2 — Repomix `--compress` → `fallback_coder` 입력 패커 (Phase 2, 플래그로 on/off)
- 이유: MIT, 결정적(ML 없음), GPU 불필요, 무료 체인 토큰 한도 직접 완화.
- 조건: ① 참조용 컨텍스트에만 적용 ② 수정 대상은 원문 ③ `SHORTS_PACK_COMPRESS=0`으로 끌 수 있게 ④ 기존 Graphify와 A/B(같은 task 5건 성공률·입력 토큰 비교) 후 우세할 때만 유지. Graphify가 동등하면 TOP2는 **보류**하고 그 사실을 기록.
- 구현은 규칙대로 클로드는 스펙+테스트 계약, 코드는 `fallback_coder`.

### 보류(관측 후 판단)
- **LLMLingua-2**: Phase 2 후반에 *섀도 모드*(압축본을 만들어 토큰·정보손실만 로그, 실제 입력엔 미사용)로 한국어 숫자·고유명사 보존율 측정 → 99% 미만이면 영구 제외.

### 제외
- **GPTCache**: 시맨틱 오탐이 가격·수량 콘텐츠에 치명적, 벡터DB 의존.
- **LiteLLM 프록시 통째 도입**: `ai_gateway/router.py`와 중복, 상시 프록시 운영 부담. (정확일치 캐시만 자체 구현하는 안은 별도 검토)
- **aider repo-map / RepoMapper**: Graphify와 중복, 재구현체 라이선스 미확인.

## 6. 미확인·후속
1. LLMLingua·GPTCache·LiteLLM·aider 라이선스는 도입 직전 각 저장소 LICENSE 파일로 재확인(⚠️ 표시).
2. Repomix `--compress`의 실제 절감률은 우리 저장소로 측정한 적 없음.
3. 로컬/무료 LLM 반론 라운드 미실시.

Sources: [rtk-ai/rtk README](https://raw.githubusercontent.com/rtk-ai/rtk/HEAD/README.md) · [RTK 집계(ecosyste.ms)](https://awesome.ecosyste.ms/projects/github.com%2Frtk-ai%2Frtk) · [microsoft/LLMLingua](https://github.com/microsoft/LLMLingua) · [llm-zip](https://pypi.org/project/llm-zip/) · [Repomix(dev.co)](https://dev.co/ai/frameworks/repomix) · [Repomix(docsearch)](https://docsearch.algolia.com/mcp/docs/repo/yamadashy/repomix) · [Aider repo map](https://aider.chat/docs/repomap.html) · [RepoMapper](https://github.com/Cryect/RepoMapper)
