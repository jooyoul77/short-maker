# #392 shotkit 방식 HTML 시안표 정형화 이식 — 완료 보고

- 시작 HEAD: `c61aa23` (`[queue] done … claude_task_390_light_rabbit_mold_sian.txt`)
- 판단 근거: 주열님이 `#391` 비교에서 "1번이네" → **`shotkit` 방식 채택**
- 원칙: 클로드 설계 + 결정적 실행. shotkit 코드는 **한 줄도 고치지 않고 vendoring**했고, 렌더는 원본 `shots-to-html.py` + `preview.html.tpl` 그대로 돌린다.

## 1. 무엇을 만들었나

| 경로 | 역할 |
|---|---|
| `scripts/shotkit_sian_html.py` | **단일 진입점**. `--spec` + `--channel` 한 번으로 무료 LLM → 검증 → HTML |
| `studio/shotkit_sian/pipeline.py` | 실행 폴더 생성(`shots.json`·`text-overlays.json`·`brand-lock.snapshot.md`·`run.json`·`storyboard.md`), 검증, 렌더, RESULT |
| `studio/shotkit_sian/converter.py` | 모델 JSON 1덩어리 → shotkit 문서 변환(시간 타일링, enum 보정, 자막 창·색·글꼴) |
| `studio/shotkit_sian/brands.py` | 브랜드 락 2종 로드(living/economy, 한글 별칭 허용) |
| `studio/shotkit_sian/brand_packs/livingpick.md` | 오늘의 리빙픽 — 크림 `#FBF6EE` / 잉크 `#2E2A26` / 액센트 `#E1683C` |
| `studio/shotkit_sian/brand_packs/economy.md` | 숫자로 읽는 세상 — 네이비 `#0B1220` / 골드 `#F5C451`(Accent) / 레드 `#FF4D4F`(Alert) |
| `studio/shotkit_sian/vendor/` | `whystrohm/shotkit` **v3.10.1**(커밋 `13f5ac9`) 원본 복사 — LICENSE·NOTICE 포함 |
| `docs/specs/392_smoke_rabbit.json` | 스모크 콘셉트(미니토끼 욕실 곰팡이 젤, 20초) |
| `docs/specs/392_smoke_model_rabbit.json` | 모델이 내놓아야 하는 형태의 JSON(스모크·테스트 픽스처) |
| `tests/test_shotkit_sian_392.py` | 계약 테스트 18개(네트워크 0) |
| `queue/orders/claude_task_392_shotkit_sian_smoke.txt` | 집 PC 무료 LLM 실주행 직행 주문(DIRECT_SCRIPT) |
| `studio/direct_lane.py` | `scripts/shotkit_sian_html.py` 직행 허용목록 추가(8번째) |

### vendor 구성(원본 수정 0)

`tools/_shotkit.py` · `_template.py` · `shots-to-html.py` · `validate_shots.py`,
`skills/storyboard-architect/templates/{shots,text-overlays,run}.schema.json`,
`skills/storyboard-html-preview/templates/{preview.html.tpl,styles.css.tpl,print.css.tpl,sketch.js.tpl,card.html.tpl}`,
`skills/visual-prompt-forge/adapters/_capabilities.json`.
`REPO_ROOT` 가 `vendor/` 가 되도록 **원본과 같은 배치**를 유지해 경로 패치가 없다.

## 2. 1커맨드 사용법 (집 PC, 리포 루트)

```bat
studio\.venv\Scripts\python.exe scripts/shotkit_sian_html.py ^
  --spec docs/specs/392_smoke_rabbit.json --channel living ^
  --out out/shotkit_sian/392_living/preview.html ^
  --drive-dir "G:/내 드라이브/shorts-queue/ref_reports"
```

- `--channel living|economy` (한글 `리빙픽`·`경제` 허용). 없으면 스펙의 `"brand"`.
- LLM 은 `studio.gemini_text.generate()` 무료 체인만 호출(클로드 $0). 실패·규격 위반이면 오류를 붙여 최대 `--attempts`(기본 3)회 교정 요청.
- 검증 실패 시 HTML 을 만들지 않는다(스키마·enum·타이밍·참조·브랜드 팔레트·자막 단어 수).
- 기본 **웹폰트 링크 없음** → 오프라인 단일 HTML. `--web-fonts` 로 켠다.
- `--json-in <json>`: LLM 없이 재현·점검. `--check <run-dir>`: 만든 실행 폴더 재검증·재렌더.
- 마지막 줄 `RESULT {...}` 1줄, 종료코드 0/1/2.

## 3. 스모크 결과 (living)

```json
RESULT {"ok": true, "task": "392", "channel": "living", "brand": "오늘의 리빙픽", "provider": "manual", "model": "--json-in", "calls": 0, "shots": 5, "overlays": 5, "duration_s": 20.0, "validator": "shotkit", "warnings": ["실사 욕실 컷은 실물 촬영본만 사용하고 AI로 욕실을 만들지 않는다", "제품 라벨·가격·리틀리 번호가 실제와 같은지 마지막 컷에서 확인", "효능 수치·소요 시간 표현이 들어가지 않았는지 확인"], "html_bytes": 73274, "shots_sha256": "58b96190aef15c2b", "seconds": 0.2}
```

- 실행 폴더: `out/shotkit_sian/392_smoke_rabbit_living/` (`preview.html` 73KB + shots/text-overlays/brand-lock/run/storyboard)
- HTML: 외부 URL 0개, 브랜드 변수 `--sb-color-bg:#FBF6EE` · `--sb-color-accent:#E1683C`, 5컷, 이미지 없이 계획에서 그리는 스케치(`data-sketch`) 포함.
- `warnings` 3개는 모델이 준 제작 체크리스트(검증 경고 아님).
- 경제 락도 같은 JSON 으로 렌더 확인: `--sb-color-bg:#0B1220` · accent `#F5C451`, 리빙 액센트 `#E1683C` 누출 0, 모델이 준 리빙 색은 팔레트 보정 경고와 함께 대체됨.

## 4. 검증

- `python -m pytest tests/test_shotkit_sian_392.py -q` → **18 passed**
- `python -m pytest tests/test_shotkit_sian_392.py tests/test_direct_lane_386.py tests/test_free_llm_sian_html_390.py -q` → **60 passed**
- 테스트가 고정하는 것: 브랜드 3색 2종, 한글 enum 매핑, 시간 타일링, 자막 참조·창·팔레트, 스키마/enum/타이밍 위반 차단, 렌더 결정성(같은 `--rendered-at` → 바이트 동일), 오프라인(https 0), `--web-fonts` 옵트인, 가짜 무료 LLM 1차 깨진 JSON → 교정 2차 성공, LLM 무응답 시 정직한 실패, `--check` 재렌더, 큐 주문 파싱.

## 5. 남은 것 / 한계

1. **무료 LLM 실호출은 이 작업 환경에서 못 했다.** 리포에 `.env`·API 키가 없고, 호출은 집 PC 체인 전용이다. LLM 경로는 (a) 가짜 generate 로 1차 실패→2차 성공 테스트, (b) 같은 스키마의 `--json-in` 렌더로 검증했다. 실제 무료 체인 1회 주행은 `queue/orders/claude_task_392_shotkit_sian_smoke.txt` 로 넣어 두었다.
2. **이 저장소 사본은 GitHub 로 push 할 수 없다** — `gh auth status` 토큰 무효, `git fetch` 403. 그래서 커밋은 로컬에만 있다. 집 PC 가 코드를 받으려면 이 커밋을 push 해야 하고, 그때 큐 주문도 함께 올라가 워커가 60초 안에 집는다.
3. `jsonschema` 가 없는 파이썬이면 내장 검사로 대체하고 `RESULT.validator` 에 `builtin(...)` 이라고 적는다(스키마 검증기가 우선). 집 PC 표준은 `studio\.venv` — 없으면 `pip install jsonschema`.
4. `vendor/` 는 v3.10.1 고정. 원본이 올라가면 다시 복사하고 `VERSION` 만 갱신하면 된다(경로 배치 유지).
