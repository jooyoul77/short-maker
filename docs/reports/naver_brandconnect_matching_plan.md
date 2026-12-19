# 네이버 브랜드커넥트 고수익 상품 매칭·이중 수익화 설계

> 2026-12-20 · 설계 문서만(코드·라이브 변경 없음). 근거 파일: `sm/cli/main.py`(product-prep·blog-prep), `sm/collectors/{web_fetch,product_research}.py`, `sm/engines/{product_brief,keyword_filter,price_range,revenue_audit}.py`, `docs/naver-clip.md`.
> 표시: **[확인]** 코드·문서로 확인 / **[가정]** 실측 전 가정(구현 첫 단계에서 검증).

## 0. 한 줄 결론
브랜드커넥트는 **"상품 후보를 점수화해 시드에 얹는 소싱 어댑터"** 로 붙이고, 발급·게시는 **집 PC 로그인 세션 + 1탭 컨펌** 경계 안에서만 자동화한다. 새 파이프라인을 만들지 않고 기존 `product-prep`·`blog-prep` 입력(시드 JSON)에 `affiliate` 블록만 추가한다.

## 1. 고수수료 상품 소싱 어댑터

### 1-1. 위치 (기존 구조 재사용)
- 새 모듈 `sm/collectors/brandconnect.py` (collector 층, `product_research.collect(pid, seed, fetch=...)` 의 `fetch` 주입 패턴 그대로). 네트워크는 주입형이라 테스트는 픽스처만 쓴다 [확인: `fetch` 인자 구조].
- 점수화·필터는 `sm/engines/affiliate_score.py` (순수 함수, 외부 접근 없음).
- CLI: 새 명령 대신 기존 플래그 확장만: `sm product-prep <id> --bc` / `sm blog-prep <id> --bc` (`--live` 와 같은 방식으로 어댑터 활성). `--bc` 없으면 현재 동작 100% 동일(회귀 0).

### 1-2. 후보 스키마 (`BCCandidate`)
```json
{"bc_id":"", "name":"", "brand":"", "category":"", "price":0,
 "commission_rate":0.0, "commission_won":0, "campaign_end":"YYYY-MM-DD",
 "product_url":"", "bc_apply_state":"approved|pending|none",
 "naver_shopping_id":"", "search_volume":0, "fetched_at":""}
```

### 1-3. 조회 경로 (우선순위)
1. **브라우저 세션 조회(주경로)** — 집 PC 로그인된 프로필로 `brandconnect.naver.com` 상품 목록 DOM/내부 JSON 응답을 읽는다. 공개 API는 없다고 가정 **[가정: 구현 첫 단계에서 네트워크 탭 덤프로 확정]**.
2. **수동 CSV 가져오기(폴백)** — 주열님이 브랜드커넥트 화면에서 내려받은/복사한 목록을 `shorts-queue/bc/candidates_YYYYMMDD.csv` 에 두면 동일 스키마로 읽는다. 세션이 막혀도 설계 전체가 멈추지 않게 하는 안전판.
3. 검색량은 기존 키워드 도구가 있으면 재사용, 없으면 `search_volume=None` → 점수에서 중립값(§1-4).

### 1-4. 점수식
```
eligible = commission_rate >= 0.10 and price >= 30000 and campaign_end >= today+14d
unit_profit = price * commission_rate                      # 건당 기대 수수료(원)
demand      = log10(1 + search_volume) / log10(1 + 100000) # 0~1, 없으면 0.5
score       = unit_profit * (0.5 + demand)                 # 수수료×단가×검색량 (사용자 요구식, 검색량은 0.5~1.5배 가중으로 완충)
```
- 제외(필수 게이트, 점수 이전): 이미 발행한 키워드(`keyword_filter.check(kw, kind)` 재사용 **[확인]**), 금지 카테고리(의료·성인·건기식 효능 주장 — 목록은 `config/bc_blocklist.json`), 캠페인 종료 임박, 가격 정보 없음.
- 가격 표기는 기존 `price_range.to_range` 로만 노출(정확가 직접 노출 금지 규칙 유지 **[확인: price_range.violations]**).
- 출력: 상위 N(기본 10)을 `shorts-queue/bc/ranked_YYYYMMDD.json` 에 저장 → `product-prep` 시드의 `affiliate` 블록으로 주입.

### 1-5. product-prep / blog-prep 연결
- `product-prep`: 시드에 `affiliate:{channel:"brandconnect", bc_id, commission_rate, bc_apply_state}` 추가. 시안 마크다운 하단에 "수익 정보(내부용)" 1줄. 훅·가격 검증 로직은 변경 없음.
- `blog-prep`: 후보의 `name`/카테고리를 `--keyword` 로 넘겨 상위 10위 벤치마킹 흐름 그대로 사용. 블로그 링크 삽입은 `normal` 복귀 후에만(§3-3), 그 전엔 시안 단계에서 링크 자리표시자만.
- 광고 표기: 대가성 문구(필수 공정위 표기)를 시안·블로그 초안·클립 설명에 **자동 삽입 + 게이트 검사 항목 추가**(없으면 `BLOCKED`).

## 2. 기존 쇼츠 `[02]~[34]` 이중 수익화 매칭

### 2-1. 원칙
- 영상(이미 발행)은 **건드리지 않는다**. 이중 수익화 = ① 고정댓글/설명란 링크 교체·추가, ② 같은 품목 계열의 **신규 클립/쇼츠 시안**, ③ 블로그 글.
- 쿠팡 링크가 있는 기존 영상은 링크 병기(쿠팡 + 브랜드커넥트)가 아니라 **수수료 높은 쪽 1개 우선** (정책: 한 영상 1 제휴 링크 권장, 쿠팡 파트너스 고지는 유지).

### 2-2. 매칭 규칙 (`sm/engines/affiliate_match.py`, 순수 함수)
입력: 기존 품목(주문서 `orders\` 의 `product_name`, 카테고리, 가격대) × BC 후보 목록.
1. **동일 상품**: 정규화한 상품명(`keyword_filter.norm`) + 브랜드 일치 → `match=exact` (신뢰 1.0)
2. **동급 대체**: 같은 카테고리 + 가격대 ±30% + 핵심 스펙 키워드 겹침 ≥ 2 → `match=equivalent` (신뢰 0.6~0.9, 겹침 비율)
3. 신뢰 < 0.6 은 버림. 대체 상품일 때 **영상 속 제품과 다름을 설명란에 명시**(허위 광고 방지: "영상 속 제품과 동일 모델 아님" 문구 자동).
4. 정렬: `confidence × score`(§1-4). 품목당 최대 3개 제안, **자동 적용 없음 — 매칭표만 생성**.
- 산출물: `shorts-queue/bc/match_report.md` (`[번호] 품목 → BC 후보, 일치도, 수수료, 쿠팡 대비 예상 건당 수익 배수`). 쿠팡 1~3% 대비 배수를 같이 보여 우선순위를 정한다.

### 2-3. 네이버 클립 쇼핑커넥트 태그 연결 흐름
```
ranked/match 승인(1탭) → 클립 스펙(product_name=상품명, bc_id) 생성
 → naver_clip_uploader: 업로드 → 정보 태그 '쇼핑커넥트' → 상품 선택(product_pick) → 등록
```
- **현재 막힘 [확인: docs/naver-clip.md]**: `product_tag` 요소는 확인, `product_pick`(`button:has-text('선택')`)은 쇼핑커넥트 패널을 못 열어봐서 미검증 → 상품 지정 게시는 `publish_blocked_selectors` 로 입구 차단됨. **선행 작업 = `--dump-form` 로 패널 DOM 덤프 후 셀렉터 확정**(revenue_audit 도 같은 항목을 지적 **[확인]**).
- 쇼핑커넥트 패널에서 검색되는 상품은 "브랜드커넥트 승인 상품"이어야 한다 **[가정]** → `bc_apply_state=approved` 상품만 클립 스펙으로 넘긴다.
- 발행 자체는 업로드 게이트 PASS + **1탭 컨펌** 필수(외부 공개 발행).

## 3. 세션·자동화 경계

### 3-1. 자동화 가능 (집 PC, 로그인 유지된 전용 브라우저 프로필)
| 작업 | 자동 | 비고 |
|---|---|---|
| BC 상품 목록 읽기·점수화 | O | 읽기 전용, 클릭 최소 |
| 매칭 리포트 생성 | O | 로컬 계산만 |
| 이미 승인된 캠페인의 제휴 링크 조회 | O | 읽기 |
| 클립 업로드 초안 → 쇼핑커넥트 태그·상품 선택 | O(셀렉터 확정 후) | 등록 직전까지 |
| 블로그 초안에 링크 삽입 | O(`normal` 복귀 후) | |

### 3-2. 자동화 불가 / 사람 필요
- **캠페인 참여 신청·제휴 신청**(약관 동의·승인 대기가 있는 경우): 계정 행위 → 1탭 컨펌 필수.
- **로그인 풀림·2단계 인증·캡차**: 재시도 없이 `needs_login` 으로 종료(클립은 `clip_upload_blocked`, 종료코드 2) **[확인: CLAUDE.md 규칙]**.
- **원격(서버/다른 IP/헤드리스) 실행**: 네이버가 비정상 접속으로 로그인 재인증·차단할 수 있어 **집 PC 고정 세션에서만** 실행. 원격 워커는 CSV 폴백·리포트 생성까지만.
- 정산·수수료 입금 계정·결제 정보 접근: 금전 항목, 자동화 금지.
- 쿠키·토큰 값 출력·커밋 금지(`chrome_*_profile/` 불가침 목록 준수).

### 3-3. 선행 조건 / 블로그
- 블로그는 `normal` 복귀 전 링크 게시 금지(시안·초안까지만). 복귀 판정 신호가 없으므로 구현 시 `blog_audit` 상태 필드를 읽는 가드 1개 추가 **[가정: 상태 필드 위치는 구현 때 확인]**.

### 3-4. 장애·안전장치
- 호출 빈도 제한(수동 사용 수준: 세션당 목록 조회 ≤ 3페이지, 요청 간 2~5초 랜덤 지연) — 계정 보호 우선.
- 실패 시 `shorts-queue/bc/last_error.json` 기록 후 CSV 폴백 안내. 자동 재시도 없음.
- 모든 어댑터는 `SM_ENV=test` 에서 픽스처만 읽고 실서비스 접근 금지(기존 prep 명령 규칙 동일).

## 4. 구현 순서 (Test → QA 단위)
| # | 단위 | 테스트 계약 (`tests/`) | 네트워크 |
|---|---|---|---|
| 1 | `affiliate_score` 점수·게이트(§1-4) | `test_sm_affiliate_score.py`: 임계값 경계(10%/3만원/D-14), 검색량 None, 중복 키워드 제외, 가격 범위 표기 | 불필요 |
| 2 | `affiliate_match` 매칭(§2-2) | `test_sm_affiliate_match.py`: exact/equivalent/버림 경계, 동급 면책 문구 | 불필요 |
| 3 | CSV 어댑터 + `--bc` 플래그 배선 | `test_sm_brandconnect_csv.py`: 스키마 검증, `--bc` 없을 때 기존 prep 출력 불변 | 불필요 |
| 4 | 대가성 표기 게이트 | 기존 gate 테스트에 케이스 추가 | 불필요 |
| 5 | (집 PC) BC 화면 DOM 덤프·라이브 어댑터 | 수동 QA: 덤프 → 픽스처화 → 파서 테스트 | 필요(1회) |
| 6 | (집 PC) 쇼핑커넥트 패널 셀렉터 확정 | `--dump-form` 후 SEL 추가, `publish_blocked_selectors` 해제 테스트 | 필요(1회) |

**추천 첫 지시서: 1+2+3 (순수 로직 + CSV 경로)** — 세션·네트워크 없이 끝나고, 주열님이 CSV 만 주면 바로 매칭 리포트(쿠팡 대비 배수)가 나와 수익성 판단이 가능하다. 5·6은 집 PC 세션이 필요한 별도 지시서.

## 5. 미확인 항목 (구현 시 첫 검증)
1. 브랜드커넥트 상품 목록의 실제 데이터 접근 방식(내부 JSON/DOM)과 수수료율 노출 위치.
2. 쇼핑커넥트 패널에서 검색 가능한 상품 범위가 BC 승인 상품과 일치하는지.
3. 클립/블로그 링크 발급이 캠페인별 사전 승인을 요구하는지.
4. 수수료율·정책은 캠페인마다 변동 → 점수 산출 시점(`fetched_at`) 기록, 오래된 캐시(>7일) 사용 금지.
