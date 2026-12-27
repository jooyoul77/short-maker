# 무료·로컬 모델 병렬 최대 활용 — 실측 + 분배표 (2026-12-27)

> 보강 문서다. 3단 역할 기준(Claude / 로컬 LLM / 순수 Python)은 `role_split_3tier.md` §1 이 원본이고 여기서 반복하지 않는다.
> 이 문서는 (1) 오늘 실측한 놀고 있는 자원, (2) 4단 분배표(뮤즈 추가), (3) 오늘부터 쓰는 병렬 호출 순서만 다룬다.
> 기존 코드·서비스는 수정하지 않았다. 시크릿 값은 열람·출력하지 않았다.

## 1. 실측 (2026-12-27 19:1x)

| 항목 | 결과 |
|---|---|
| GPU | RTX 4070 SUPER 12GB. 사용 1.6GB / 12.3GB, 사용률 19%. **약 10.6GB 여유** |
| Ollama 상주 | `/api/ps` 비어 있음. 지금 올라간 모델 0개 → 호출 시 콜드 로드 수 초 |
| 설치 모델 | `qwen3:14b`(9.3GB) · `gemma4:12b`(8.0GB) · `qwen3.5:9b`(6.6GB) · `qwen2.5-coder:14b`·`my-coder`(9.0GB) · `qwen3-vl:8b`(6.2GB) |
| 동시 적재 | 12GB 라 14B급은 **1개씩**. `qwen3.5:9b`+`qwen3-vl:8b`도 합 12.8GB 라 빠듯 → 로컬 LLM 은 **직렬 1줄 큐**, 병렬은 Python·무료 API·뮤즈와 사이에서 낸다 |
| 무료 API 체인 | `studio/gemini_text.py` 가 gemini→groq→openrouter→nvidia→ollama 순. 키 이름만 확인: `GEMINI_API_KEY`·`GROQ_API_KEY`·`OPENROUTER_API_KEY`·`NVIDIA_API_KEY`. `.env` 열람이 차단돼 **값·유효 여부는 미확인**(연결 가능 여부는 `fallback_coder` 1회 스모크로 확인 필요) |
| 모델 라우터 | `ai_gateway/routing_config.json` — `script_hook` 은 `gemma4_12b`→`qwen3_5_9b`. `ai_gateway/vram_guard.py` 가 GPU 작업 전 Ollama 를 `keep_alive 0` 으로 내림 |
| 뮤즈(S10+) | `Test/ai_warroom/muse_adb_bridge.py` 의 `ask(text)`·`ask_full()`(마지막 답장 원문 100% 회수). 이 셸에서 `adb` 가 PATH 에 없어 **기기 연결은 미확인**(`--dry-run` 이 기본, `--live` 는 1회 스모크 후) |
| 워커 병렬 | `studio/worker.py` `SIDE_LOCK` = `_BoundedSide(WORKER_SIDE_MAX)`, 코드상 기본 2·상한 4. `worker_loop.bat:8` 은 `WORKER_SIDE_MAX=4`. 즉 **side 동시 4개**, `HEAVY_LOCK`(gpu)·`CODE_LOCK`(code)은 별개 |
| 병목 | `docs/reports/worker_speedup_plan_20261225.md` §5: `lane_router` 가 본문에 `d:/shorts-maker`·`studio/` 같은 경로가 한 번만 나와도 `lane_gpu` 로 보낸다. 그래서 side 슬롯 4개가 놀기 쉽다. 지시서 **첫 줄 `# lane: side`** 를 명시하면 라우터를 우회한다(`LANE_HEADER_RE`) |

## 2. 분배표

| 단 | 비용 | 맡길 일 | 맡기지 않을 일 |
|---|---|---|---|
| A. 순수 Python | 0토큰 | 수집·파싱·정합성 대조, `qa_naver_blog` 류 검수, `pytest`, `anti_ai_check`, `normalize_tts_text`, 2x PNG 렌더, 파일 복사(`preview_copy`) | 판단·문장 생성 |
| B. 로컬 LLM (Ollama) | 0원, 직렬 1줄 | 원문 요약, 키워드 분류, 태그·제목 후보 변주, AI 말투 1차 린트, 단순 JSON 변환, 로그 1차 분류 | 가격·수량·퍼센트 확정, 긴 창작(품질 낮음) |
| C. 무료 API 체인 | 0원, 한도 있음 | 코드 초안·테스트 초안(`fallback_coder`), 긴 요약. 로컬이 막힐 때 우회 | 비밀·내부 데이터가 든 프롬프트(→ B) |
| D. 뮤즈 (`ask_full`) | 0원, 폰 1대 = 직렬 | 블로그 원고·쇼츠 대본·연출 아이디어 **원샷** 작성. 질문 1개에 구조화된 결과 1개를 받는다 | 사실 숫자 확정, 동시 다발 질문(폰 1대) |
| E. Claude (`side` 병렬 ≤4) | 토큰 | 설계·아키텍처, 버그 RCA, 어려운 코드 수정, **1차 출처 팩트 최종 심판**, 최종 QA 감리 | 요약·변주·초안·반복 검수·렌더 대기 |

규칙 3개
1. 위 단으로 올릴 때만 비용을 쓴다: A 실패 → B/C → D → E. 숫자·고유명사는 어떤 단에서 나와도 E 가 출처로 확정.
2. 같은 일이 2번 틀리면 단을 올리지 말고 E 의 RCA 로 간다(`role_split_3tier.md` 원칙 그대로).
3. GPU 렌더(`lane_gpu`)가 돌 때는 B 를 멈춘다. 끝나면 `vram_guard` 로 내린다. 렌더가 없을 때만 B 를 쓴다.

## 3. 오늘부터 쓰는 병렬 워크플로 (블로그 1편 + 쇼츠 1편)

핵심: **Claude 는 T0 에 일감을 뿌리고 T3 에 심판만 한다. 사이 시간은 A·B·D 가 동시에 돈다.**

```
T0  Claude(side)  주제·출처 URL 확정, 지시서 3장 투입 (각각 첫 줄 "# lane: side")
      │
      ├─[A] Python  수집·파싱·숫자 표 추출 → facts.json            (0토큰, 수 초)
      ├─[D] 뮤즈     "블로그 원고 1편 + 쇼츠 대본 6컷 원샷" 질문 → ask_full() 로 원문 회수
      └─[B] Ollama  출처 요약 + 태그·제목 후보 3개 + 키워드 분류     (qwen3:14b, 직렬 1줄)
T1  (위 셋 동시 진행, Claude 는 대기하지 않고 다른 side 일감 처리)
      ├─[A] facts.json 과 뮤즈 원고의 숫자·고유명사 정합성 diff
      ├─[A] anti_ai_check + qa_naver_blog 1차 린트
      └─[B] AI 말투 1차 린트 결과로 고칠 줄 목록 (고치는 건 뮤즈에 재질문 또는 Claude)
T2  [A] pytest·2x PNG 렌더·preview_copy → D:\shorts_preview\
T3  Claude(side)  불일치 숫자만 1차 출처로 확정 + 최종 QA 감리 → 통과 시 1탭 컨펌 요청
      (발행·계정 로그인은 1탭 컨펌, 자율 실행 금지)
```

실행 팁
- 지시서마다 첫 줄에 `# lane: side`. 이게 없으면 경로 언급 때문에 `lane_gpu` 로 가서 직렬이 된다.
- side 4슬롯 배분 예: ① 블로그 원고 파이프 ② 쇼츠 대본 파이프 ③ 코드 초안 확인 ④ 예비(RCA·재작업).
- 뮤즈는 폰 1대라 블로그·쇼츠를 **한 질문에 묶어** 보내고 `ask_full()` 한 번으로 회수한다. 질문 2개 동시 금지.
- B 는 한 번에 한 모델만. 요약→태그→린트를 한 프롬프트에 JSON 으로 묶으면 콜드 로드가 1번으로 끝난다.
- 코드가 필요하면 Claude 가 스펙·테스트만 쓰고 `python -m studio.fallback_coder` 가 구현(CLAUDE.md 역할 분담).

## 4. 먼저 확인할 것 / 미확인

1. 무료 API 키 4종의 유효·한도: `.env` 열람이 막혀 미확인. `fallback_coder` 소량 호출로 확인.
2. S10+ 연결: 이 셸에 `adb` 없음. 뮤즈 브리지는 `--dry-run` 기본이라 `--live` 1회 스모크 후 투입.
3. 워커가 실제로 `WORKER_SIDE_MAX=4` 로 떠 있는지(`status.json` 에 lane 키가 없어 확인 불가). `worker_loop.bat` 설정만 확인함.
4. `qa_naver_blog` 모듈의 정확한 경로(`scripts/approved_publish.py` 가 참조). 호출 전 위치를 한 번 확인.
