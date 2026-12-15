# #360 paper_topic_miner 설계서

작성: 클로드(설계 전용). 구현은 `studio.fallback_coder`(무료 5단 체인)가 청크 7개로 생성한다.

## 1. 목적·범위
PubMed E-utilities(키 불필요)로 5개 분야 메타분석 초록 50편을 모으고, 무료 LLM 체인(`studio.gemini_text`)으로 생활 훅 제목·논문 조건·변화 기준선(±)·출처 4필드를 뽑아 30개 주제 은행을 만든다.
범위 밖: 카툰 렌더·대본·TTS·업로드.

## 2. 모듈 상수
- `EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"`
- `SLEEP_SEC = 0.5` (요청마다 1회, 최대 2 req/s)
- `CATEGORIES`: `(slug, label, term)` 5개 — strength, endurance, sleep, study, skill (검색식은 지시서 T1 그대로)
- `CAVEAT = "개인 차 있음 — 논문 조건·대상과 다르면 결과도 달라진다"`

## 3. 함수 계약
| 함수 | 입력 → 출력 → 실패 시 |
|---|---|
| `eutils(endpoint, params, *, opener=None, sleep=None) -> str` | endpoint+params(+tool=shortmaker, NCBI_EMAIL 있으면 email) → 응답 본문 → 429 면 sleep(3) 후 1회만 재시도(총 2번 시도), 두 번째도 429 면 `RuntimeError("rate_limit")`. 요청마다 sleep(0.5) 1회 |
| `esearch(term, retmax=10, *, opener, sleep) -> list[str]` | 검색식 → PMID 목록(db=pubmed, retmode=json, sort=relevance) → 실패 시 예외 전파 |
| `efetch(ids, *, opener, sleep) -> list[dict]` | PMID 목록 → paper dict 목록 → ids 비면 `[]`(요청 0회) |
| `collect(per_cat=10, *, opener, sleep, cache=None)` (cache=None 이면 캐시 읽기·쓰기 안 함, 기본 경로는 main 이 넘김)` -> dict` | → `{"categories","papers","skipped","notes"}` → 분야 실패는 `papers=[]`+notes |
| `build_prompt(cat_label, papers) -> str` | → 프롬프트 문자열(스펙 §4 문장) |
| `parse_topics(text, expect=6) -> list[dict]` | 텍스트 → dict 목록 → 실패 시 `[]` |
| `numbers_grounded(topic, papers) -> bool` | protocol·baseline 수치가 초록에 모두 있으면 True. False 면 topic["baseline"] 을 `메타분석 경향: …`로 바꿈 |
| `summarize(label, papers, *, generate=None, stats=None) -> list[dict]` | 분야 요약(파싱 실패 시 재요청 1회) → 항목 목록. `pmid` 가 papers 에 없는 항목은 버리고 `stats["dropped"]` 를 +1 (stats 가 dict 일 때). 호출 실패·최종 파싱 실패는 `[]` 이고 stats["failures"] 리스트에 문자열 추가 |
| `build_db(*, generate=None, opener=None, sleep=None, per_cat=10, cache=None, collected=None) -> dict` | → DB dict(스키마 §5 스펙). `collected` 가 있으면 수집 생략. 분야 항목이 6개가 아니면 `DBError`(속성 `exit_code=5`) |
| `render_md(db) -> str` | DB → 마크다운 |
| `main(argv=None, *, generate=None, opener=None, sleep=None) -> int` | CLI. DBError→5, RuntimeError(rate_limit)→3, LLM 실패→4. `--selftest` 는 네트워크 0 |

## 4. exit code
0 성공 · 2 인자 오류 · 3 네트워크·레이트리밋 · 4 LLM 없음·실패 · 5 산출물 검증 실패(30개·분야당 6개 아님)

## 5. paper dict
`{"pmid","title","journal","year","doi","pubtypes":[…],"abstract":["BACKGROUND: …","RESULTS: …"]}` — DOI 는 `PubmedData/ArticleIdList/ArticleId[@IdType='doi']` 만.

## 6. 청크 분할표
T1 상수·eutils·esearch(≤60) / T2 efetch+XML 헬퍼(≤60) / T3 collect+캐시(≤60) / T4 build_prompt+parse_topics(≤55) / T5 numbers_grounded+summarize(≤60) / T6 build_db+render_md(≤60) / T7 main(≤60, 마커 없음)

## 7. 마커 프로토콜
T1 마지막 줄 `# ==== NEXT ====`. T2~T6 는 edit(old=마커, new=코드+빈 줄+마커). T7 은 마커를 코드로 대체. 한 write/edit 는 60줄 이하(모델 출력 2048토큰).

## 8. 데이터 흐름
esearch → efetch → collect(짧은 초록·중복 제거 → 캐시) → build_prompt → generate → parse_topics → numbers_grounded → build_db → render_md

## 9. 게이트
G0 클로드 구현 0줄 · G1 코더 7/7 · G2 테스트 · G3 수집 · G4 DB 30개 · G5 접지 · G6 캐시 네트워크 0 · G7 offline · G8 git 청결 · G9 상위 3개 인용

## 10. 위험
①2048토큰 절단 → 청크 ≤60줄 ②edit 불일치 → 마커 1곳만, 확인 후 진행 ③무료 체인 429 → 청크 사이 sleep, 재호출 1회

## 11. 주입 계약(테스트와 공유)
- `opener(url: str) -> str` 응답 본문. HTTP 429 는 `urllib.error.HTTPError` 로 올린다. 기본 opener 는 urllib 로 30초 타임아웃.
- `sleep(sec)` 기본 `time.sleep`. `generate(prompt, config=None) -> {"text","error","model","provider"}` 기본 `studio.gemini_text.generate` (함수 안에서 import).
- efetch 파라미터: `db=pubmed&id=1,2&rettype=abstract&retmode=xml&tool=shortmaker`. build_prompt 는 논문마다 `PMID: <pmid>` 줄을 넣는다.
- `DBError(Exception)` exit_code=5, `LLMError(RuntimeError)` — 모든 LLM 호출이 실패했을 때 build_db 가 올림 → main rc 4.
- main 은 종료 직전 `requests: N` 을 출력한다(G6 증거). 기본 캐시 `data/paper_topics/raw_<YYYYMMDD>.json`, 기본 out-dir `docs/specs`, 파일명 `paper_topics_db.json`·`.md`.
