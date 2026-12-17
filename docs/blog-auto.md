# blog-auto — 블로그 완전 자동화

## 겹침 경계 (누가 언제부터 발행하나)

| 슬롯 | 시각 | 자동 발행 시작 | 그 전까지 |
|---|---|---|---|
| naver_1030 / naver_1500 / naver_1930 | 10:30 · 15:00 · 19:30 | 2026-12-14 10:30 | 금떵이 (12/13 15:00·19:30, 12/14 08:00 포함) |
| magazine_sat | 토 11:00 | 2026-12-19 | 금떵이 |
| blogger_0800 | 08:00 | 2026-12-15 (preflight 통과 시만 `enabled=true`) | 금떵이 (통과 못 하면 계속 금떵이) |

`blog_auto/config/blog_auto_schedule.json` 의 슬롯별 `active_from` 이 이 경계를 코드로 막는다.

## 1. 누가 무엇을 하나
- 클로: 설계·프롬프트·검수 규칙·안전장치·스케줄러·문서·테스트만. **매일 실행 경로에는 없다**(`python -m blog_auto.selftest --no-claude` 로 검사).
- 제미나이 API: 초안 작성·수정, 검색 그라운딩.
- 로컬 Ollama: 교차 검수. 모델은 **Meta Llama 계열 우선 → qwen3:14b → gemma4:12b**(없는 모델은 받지 않는다). 지금 쓰는 모델은 `status.json` 슬롯의 `review_model`(`review_model_source`), 확인은 `python -m blog_auto.local_review --models`. 지정은 `--review-model` > `BLOG_REVIEW_MODEL` > schedule `review_model`.
- Python: 키워드·실측·결정론 검사·이미지·발행·원장·알림.

## 2. 실행
```
studio\.venv\Scripts\python.exe -m blog_auto.run --slot naver_1030 --dry-run      # 기본값이 드라이런
studio\.venv\Scripts\python.exe -m blog_auto.run --due --publish                  # 스케줄러가 쓰는 형태
studio\.venv\Scripts\python.exe -m blog_auto.run --slot blogger_0800 --preflight  # 로그인·HTML 보기·임시저장까지만
```
파이프라인: guard → keywords → facts → draft(제미나이→Ollama 검수→1회 수정) → checks → images → publish → ledger/status/alert.
산출물: `output\blog_auto\drafts\<날짜>_<슬롯>\`(원고·이미지·facts), `rendered\blog_auto\<날짜>_<슬롯>_report.json`, `output\blog_auto\logs\`.

## 3. 상태 파일 읽는 법
`blog_auto/state/status.json` (raw: `https://raw.githubusercontent.com/jooyoul77/short-maker/main/blog_auto/state/status.json`), 사람용 `state/published.md`.
슬롯 `state`: published · failed · skipped · outside_window · not_active · review_failed · already_published · disabled · dry_run.

| error_code | 뜻 | 사람이 할 일 |
|---|---|---|
| needs_login | 네이버 로그인 풀림 (재시도 0회) | 집 PC 크롬에서 네이버 1회 로그인 |
| captcha_detected | 캡차·보안 인증 (재시도 0회) | 직접 통과 |
| blogger_needs_login | 구글 로그인/인증 (재시도 0회, 비번 자동입력 안 함) | 크롬에서 구글 로그인 |
| blogger_needs_setup | preflight 실패 → blogger_0800 꺼짐 | 선택자·로그인 확인 후 재실행 |
| coupang_blocked | 쿠팡 IP 차단 2건 이상 → 링크 없는 정보글로 강등 | 약 10분 뒤 회복 |
| fact_check_failed | 원고 숫자가 facts 에 없음 (수정 1회 후에도) → 발행 중단 | 원고 확인 |
| review_failed | 검수·결정론 block 위반이 수정 후에도 남음 → 발행 중단 | 룰·원고 확인 |
| publish_failed | 발행 버튼 무반응 등 (RSS 확인 후 1회만 재시도) | 화면 직접 확인 |
| llm_unavailable | 제미나이 응답 없음/JSON 아님 | `GEMINI_API_KEY`·쿼터 확인 |
| image_failed | 이미지 일부 실패(발행은 계속) | 로그 |
| inventory_stale | 수익형 인벤토리 없음/8일 초과 → 링크 없는 특가 비교 글 | `00_inventory_refresh.bat` |
| keyword_api_off | 검색광고 키 없음 → 파일·직전 키워드 폴백 | 키 확인 |
| feedback_json_invalid | 룰 json 오류 → md 만 사용 | json 수정 |
| python_env | 파이썬 환경 문제 | venv 확인 |

같은 오류코드는 하루 1회만 텔레그램 알림(성공은 조용). 하드블록은 `state/errors/open.json` 에 남고 성공 1회에 자동 해제.

## 3-1. 노출 서킷 브레이커·안전모드 (#289)
네이버에서 최근 글이 검색에 안 잡히면(누락) 스스로 감속한다. 판정은 LLM 0원 파이썬(`blog_auto/index_check.py`·`circuit.py`).
- 상태 파일(금떵이가 GitHub 에서 읽는다): `blog_auto/state/index_health.json` — https://raw.githubusercontent.com/jooyoul77/short-maker/main/blog_auto/state/index_health.json
  (`rendered/` 는 gitignore 라서 커밋되는 사본을 `state/` 에 둔다. 로컬 사본은 `rendered/blog_auto/index_health.json`)
- 점검 주기: 발행 실행 직전(마지막 점검 후 300분 이상일 때) + 매일 22:00(`run_blog_index_check.bat`, 또는 같은 작업의 22:00 트리거가 `--due` 로 점검만 수행). 점검 명령 `python -m blog_auto.index_check [--dry|--probe]`
- 점검 대상: 최근 5편(ledger+RSS), 글마다 네이버 모바일 블로그 검색 1요청(실패 시 PC 1회), 요청 간격 15초±3초. 캡차·차단·빈 응답·HTTP 오류는 `UNKNOWN`(모드 판정에 안 씀)

| | 안전모드(safe, 초기값) | 정상모드(normal) |
|---|---|---|
| 하루 편수 | 1편 (`naver_1030` 정보글) | 2편 (`naver_1030` 정보 + `naver_1930` 수익) |
| 링크 | 0건 (링크·CTA·대가성 문구 금지, `CHK-SAFE-LINK` block) | 기존 규칙 |
| 시각 | 10:30 + 랜덤 0~25분 지터 | 10:30 · 19:30 |
| 들어가는 조건 | 최근 5편 중 MISSING ≥ 2 (표본 3편 이상) — 즉시 | — |
| 돌아오는 조건 | — | 최신부터 연속 3편 INDEXED |

- `naver_1500` 은 두 모드 모두 `mode_hold`(하루 2편 상한, `mode_policy.hold`). `magazine_sat`·`blogger_0800` 은 모드와 무관(`exempt_slots`).
- 상태 `mode_hold`: 현재 모드에서 그 슬롯은 발행하지 않음(오류 아님). 오류코드 `index_drop`: 모드가 바뀌었다는 정보 알림.
- 오류코드 `seo_gate_failed`(#357): 발행 직전 `studio/tools/blog_seo_gate.py` 가 block 을 내면 발행 중단(`review_failed` 상태). 블로거 글자수는 1,300~2,000자. 색인 큐 `python -m studio.tools.blogger_indexing diff|report|submit`(색인 보장 아님).
- 점검 결과가 48시간 넘게 낡으면 현재 모드를 유지하고 경고(`index_health_stale`)만 남긴다.
- **수동 복귀**(검색이 계속 막혀 `UNKNOWN` 만 쌓일 때): `python -m blog_auto.circuit --set normal --reason "수동 점검 통과" --hours 72` · 현황 `python -m blog_auto.circuit --show`. `manual_until` 전까지는 자동 판정보다 수동 값이 우선.
- 실사 사진: `blog_auto/real_photos/` 에 1~2장 넣으면 커버 바로 뒤에 우선 삽입(없으면 `real_photos_missing` 경고만, 발행 계속). 키워드는 3~4어절 초세부·시즌어 가산(`keywords.rank`).

## 4. 멈추기·재실행
- 멈추기: `00_blog_auto_stop.bat` (kill_switch=true + 작업 중지). 다시 켜려면 `blog_auto_schedule.json` 의 `kill_switch` 를 false 로.
- 작업 등록/해제: `install_blog_auto_task.ps1` / `uninstall_blog_auto_task.ps1` (작업명 `blog-auto`, 트리거 5개, 늦게 도는 실행 금지).
- 강제 재실행: `--slot <슬롯> --publish --force` (시간창·active_from 무시, 멱등은 유지), 같은 날 이미 발행한 슬롯은 `--again` 까지 줘야 한다.

## 5. 피드백 룰 추가
- 한 줄 추가: `python -m blog_auto.feedback --add "룰 문장" --scope naver_info [--severity block] [--check banned_phrases]` · `--list` · `--render-md`.
- 또는 `blog_auto/config/blog_feedback_rules.md` 맨 끝 `## 추가 피드백` 아래에 `- 문장` 한 줄 → 다음 실행부터 warn 룰로 자동 적용(제미나이 프롬프트·로컬 검수에 들어감).
- 매 실행 처음에 두 파일을 읽고 `rules_hash` 를 report·status 에 남긴다. json 이 깨지면 md 만 쓰고 `feedback_json_invalid` 경고.

### 뮤즈 3대 검수 규칙 (#270, 결정론이 차단 · LLM 은 경고)
| id | 규칙 | 검사 | 심각도 |
|---|---|---|---|
| M-001 | 수치·가격이 원본과 일치(합계·차액은 원본으로 재계산, ±1원) | `number_grounding` | block |
| M-002 | 제휴 링크는 인벤토리 원본 그대로(subId만 허용) | `link_original` | block |
| (subId) | 슬롯별 쿠팡 `subId`: naver_1930=`nb1930`·naver_1030=`nb1030`·naver_1500=`nb1500`·magazine_sat=`nbmg`·blogger_0800=`nbbl`. 없으면 코드가 붙인다(#283, `inventory.stamp_subids_in_draft`) | — | — |
| M-003 | 제목과 첫 문단이 같은 주제 | `title_topic_match` | block(다른 제품으로 시작) / warn(핵심어만 없음) |
| M-004 | CTA 는 한 개(정보글·매거진 0, 블로거는 유튜브 앵커까지) | `cta_count` | block |
| M-005 | AI 말투·번역투·금지어 없음 | `banned_phrases` | block |
| M-006 | 과장 표현 없음 | `exaggeration_phrases` | block |

M-003 은 명백한 불일치(제목 핵심어 0회 + 다른 제품명 등장)만 차단하고, 핵심어만 없는 경우는 경고로 남긴다. 튜닝은 `muse_params` 값으로만 한다.

## 6. 알려진 한계
- 쿠팡 차단 문구 "사용권한이 없습니다" 는 IP 단위(약 10분). 상품은 슬롯당 최대 3건·60±30초 간격.
- 구글 로그인 만료 시 블로거는 사람이 로그인해야 한다. 블로거 편집기 선택자는 preflight 로 확인한다.
- Ollama 가 죽어 있으면 결정론 검사만 하고 `local_review_unavailable` 경고로 진행한다.
- 인벤토리 `--refresh`(파트너스 브라우저 세션)는 미구현(P2). 비어 있으면 수익형도 링크 없는 글로 나간다.
- 블로거 그래프는 지표표의 숫자 열로 만든다(시계열 아님).

## LLM 폴백
- 우선순위 `Gemini → Groq → OpenRouter(:free)`. 키 이름 `GROQ_API_KEY`·`OPENROUTER_API_KEY`(루트 `.env`·`studio/.env` 모두 읽음, 없으면 건너뜀).
- 환경변수: `GROQ_MODELS`·`OPENROUTER_MODELS`(콤마, 최대 2개), `LLM_FALLBACK_JSON=1`(json_object 요청), `SHORTS_NO_LLM_FALLBACK=1`(끄기).
- #407: 죽은(404)·한도(429) 슬러그는 `studio/state/llm_model_health.json` 에 기억해 다음 실행에서 건너뛴다(404 는 7일 · 429 는 30분, `LLM_HEALTH_STATE` 로 경로 변경). 상태는 `python -m studio.gemini_text --check`, 살아 있는 무료 슬러그는 `--models`.
- #407: 로컬 `qwen3` 계열 호출에는 `/no_think` 접두가 자동으로 붙는다(`OLLAMA_NO_THINK=0`·`BLOG_NO_THINK=0` 으로 끔).
- 리포트 필드 `gen_provider`(gemini|groq|openrouter). 키 상태 확인 `python -m studio.gemini_text --check`.
- 크로스 유입(#359): 블로거 글 첫 h2 뒤에 채널 영상 iframe 1개(`cross_video`), 유튜브 설명란 `블로그 정리글:` 1줄, 질문형 제목 규칙 `SEO-Q01~04`(warn). 스위치 `blog_auto/config/cross_links.json`(네이버 링크는 꺼짐: 안전모드·M-004).
