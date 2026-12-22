# blog_auto 경제 쇼츠 동일 품질 기준 개편안 (#87626·#87631) — 제안 (Test, 코드 미변경)

## 사고 원인 (naver_1030 베트남 환율, 224526309794)
- `facts.json` 이 `source=rss`: 뉴스 헤드라인 8줄뿐(수수료·비교 요소 0). 빈손으로 초안 생성.
- 이미지는 `typo_card`/`scene_points` 글자카드·ComfyUI 커버 → 사실 민감 소재(지폐)에 무관·잘못된 그림 가능.
- 검사(`checks.py`)는 표 유무·글자수만 봄 → "하세요 나열"도 통과.

## 개편 4축
1. **수집 선행 게이트** `facts.collect`: kind별 `required_slots`(환율 글=기준값·은행앱/트래블카드/현지환전 비교 3축·수수료 함정). grounded 검색을 축마다 1회씩. 채워진 축 < 2 이면 `facts_thin` → 초안 단계 진입 금지(`end('facts_failed')`). RSS 폴백만으론 통과 불가.
2. **근거 3분류 + 행동 표**: facts 값마다 `basis: official|calc|assumed` + `source_url`. 초안 JSON 에 `fact_used[{value,basis,src}]` 필수. 새 검사 `CHK-BASIS`(출처 없는 수치 block), `CHK-ACTIONTABLE`(비교표 또는 체크리스트 ≥1, 본문이 `~하세요` 불릿만이면 block). 가정값은 본문에 "가정"이라 표기.
3. **이미지 차단리스트** `images.py`: `SENSITIVE=('지폐','화폐','신권','국기','인물'…)` 키워드가 title/keyword/장면 문구에 있으면 ComfyUI·스톡·scene 글자카드 금지 → `compare_card`(Pillow, 실측표 카드)·`checklist_card` 만 사용. 실사진은 `real_photos`/출처 명시 이미지만.
4. **컨펌 패키지** `run.approve_slot` 직전: `confirm_sheet.png`(이미지 썸네일 시트) + `confirm_summary.md`(본문 요약·3분류 표·경고)를 만들어 `chat_send`/`D:\shorts_preview\` 에 복사. 시트 없으면 `--approve` 거부.

## 바꿀 파일
| 파일 | 변경 |
|---|---|
| `blog_auto/facts.py` | `REQUIRED_AXES`, 축별 수집, `basis/src`, `facts_thin` 경고 |
| `blog_auto/run.py` | thin 게이트, 컨펌 패키지 생성·approve 선결 |
| `blog_auto/checks.py` | `CHK-BASIS`, `CHK-ACTIONTABLE` |
| `blog_auto/images.py` | `SENSITIVE` 차단, `compare_card`·`checklist_card`, `contact_sheet` |
| `blog_auto/prompts/base_tone.md`, `slot_info.md` | `fact_used` 3분류·행동표 지시, 교과서 요약 금지 |
| `tests/test_blog_auto_parity.py` | 계약 테스트(신규, 구현은 fallback_coder) |
| `docs/blog-auto.md`, `STANDARDS.md` | 규칙 동기화 |

## 샘플
`output/blog_auto/test_vn_fx/` — `draft.md`(재작성 초안) · `card_vn_fx.png`(비교 카드). 발행·기존 글 수정 없음.

## 구현 상태 (Test, 2026-12-22)
- `blog_auto/parity.py` 신규(축 수집·thin 게이트·6단/BASIS/ACTIONTABLE 검사·민감 차단·위젯·컨펌 패키지·approve 게이트), `images.py` 카드 3종·민감 시 ComfyUI 차단, `run.py` 게이트(`BLOG_PARITY=1` 일 때만, 기본 꺼짐)·approve 사인 요구.
- 컨펌 패키지는 `parity.build_confirm_package` 로 만들고 `parity.sign` 전엔 `--approve` 거부. Prod 반영·기존 글 수정 없음.
- 남은 것: 초안 단계에서 새 검사를 `checks` 결과에 연결, 패키지 생성 호출 연결(Prod 반영 전 주열님 확인).
