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
| `queue/orders/claude_task_392_shotkit_sian_smoke.txt` | 집 PC 무료 LLM 실주행 직행 주문(DIRECT_SCRIPT) → 실행 후 `queue/done/` |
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
- LLM 은 `studio.gemini_text.generate()` 무료 체인만 호출. 실패·규격 위반이면 오류를 붙여 최대 `--attempts`(기본 3)회 교정 요청.
- 검증 실패 시 HTML 을 만들지 않는다(스키마·enum·타이밍·참조·브랜드 팔레트·자막 단어 수).
- 기본 **웹폰트 링크 없음** → 오프라인 단일 HTML. `--web-fonts` 로 켠다.
- `--json-in <json>`: LLM 없이 재현·점검. `--check <run-dir>`: 만든 실행 폴더 재검증·재렌더.
- 마지막 줄 `RESULT {...}` 1줄, 종료코드 0/1/2.

## 3. 집 PC 무료 LLM 실주행 결과 (living)

`queue/orders/claude_task_392_shotkit_sian_smoke.txt` 를 push 하자 워커가 60초 안에 집어 실행했다(08:48:55 시작 → 08:51:10 완료, 130s).

- **무료 체인**: `provider=nvidia`, `model=qwen/qwen4-35b-a3b`, **calls 3**(1차 실패 → 교정 → 통과), LLM 구간 100.7s
- **검증**: `validator=shotkit` 통과(오류 0), 5컷 · 18.5초 · 자막 5개
- 산출물(드라이브 `shorts-queue/ref_reports/`):
  `392_smoke_rabbit_living.html` 75,561B · `_shots.json` 5,550B · `_text-overlays.json` 2,560B · `_brand-lock.snapshot.md` 1,992B · `_run.json` 922B
- 모델이 만든 구성: 0–3 훅(MS push) / 3–6.5 발견(CU dutch handheld) / 6.5–10.5 선택(MCU rack) / 10.5–14.5 실사 증명(ECU overhead whip) / 14.5–18.5 CTA(WS static), 자막 색은 팔레트 안에서만 사용.

### 실주행에서 드러난 것 2가지 (둘 다 반영함)

1. **CRLF 해시 불일치(버그)**: Windows 텍스트 모드가 `brand-lock.snapshot.md` 의 `\n` 을 `\r\n` 으로 바꿔 `run.json` 에 기록한 해시와 파일 바이트가 달라졌고, preview 하단에 "brand-lock on disk no longer matches" 경고가 붙었다. `_write_text()` 로 **모든 산출물을 UTF-8·LF 고정**하게 고치고, `run.json` 해시 = 실제 파일 바이트 해시를 검사하는 테스트를 추가했다.
2. **증명 컷 연출**: 모델이 실사 비포→도포→애프터 3비트를 한 컷(ECU·overhead·whip)에 몰아넣었다. 스키마·enum 은 통과하지만 한 화면에 담기지 않는 연출이라, 프롬프트에 "증명은 2~3컷으로 나누고 MS/WS·static/push, 제품명·가격은 CTA 컷에서 한 번만" 규칙(13·14)을 넣었다.

### 워커 비용(사실대로)

이 주문은 직행 스크립트 레인(`DIRECT_SCRIPT`)으로 설계했지만, 집 PC 워커는 **클로드 light 레인**으로 처리했다(usage `model=sonnet`, 7 turns, **$0.18**). 스모크 스크립트 자체는 무료 체인만 썼지만, 주문을 워커가 클로드로 집은 비용이 발생했다. `#390` 도 같은 형태였다. 다음부터 0원 직행으로 돌리려면 워커 쪽 direct-lane 라우팅(구동 중인 워커 버전/재시작)을 확인해야 한다.

## 4. 로컬 스모크(재현용, `--json-in`)

무료 LLM 없이 같은 스키마의 JSON 으로 렌더 경로를 고정한 결과:

```json
RESULT {"ok": true, "task": "392", "channel": "living", "brand": "오늘의 리빙픽", "provider": "manual", "model": "--json-in", "calls": 0, "shots": 5, "overlays": 5, "duration_s": 20.0, "validator": "shotkit", "warnings": ["…제작 체크리스트 3개…"], "html_bytes": 73274, "shots_sha256": "58b96190aef15c2b", "seconds": 0.2}
```

- 실행 폴더: `out/shotkit_sian/392_smoke_rabbit_living/` (gitignore 대상)
- HTML: 외부 URL 0개, `--sb-color-bg:#FBF6EE` · `--sb-color-accent:#E1683C`, 5컷, 이미지 없이 계획에서 그리는 스케치(`data-sketch`) 포함.
- 경제 락도 같은 JSON 으로 렌더 확인: `--sb-color-bg:#0B1220` · accent `#F5C451`, 리빙 액센트 `#E1683C` 누출 0, 모델이 준 리빙 색은 팔레트 보정 경고와 함께 대체됨.

## 5. 검증

- `python -m pytest tests/test_shotkit_sian_392.py -q` → **18 passed**
- `python -m pytest tests/test_shotkit_sian_392.py tests/test_direct_lane_386.py tests/test_free_llm_sian_html_390.py -q` → **60 passed**
- 테스트가 고정하는 것: 브랜드 3색 2종, 한글 enum 매핑, 시간 타일링, 자막 참조·창·팔레트, 스키마/enum/타이밍 위반 차단, 렌더 결정성(같은 `--rendered-at` → 바이트 동일), 오프라인(https 0), `--web-fonts` 옵트인, 가짜 무료 LLM 1차 깨진 JSON → 교정 2차 성공, LLM 무응답 시 정직한 실패, `--check` 재렌더, 큐 주문 파싱, **run.json 해시 = 파일 바이트**.

## 6. 남은 것

1. `jsonschema` 가 없는 파이썬이면 내장 검사로 대체하고 `RESULT.validator` 에 `builtin(...)` 이라고 적는다(스키마 검증기가 우선). 집 PC 표준은 `studio\.venv` — 없으면 `pip install jsonschema`.
2. `vendor/` 는 v3.10.1 고정. 원본이 올라가면 다시 복사하고 `VERSION` 만 갱신하면 된다(경로 배치 유지).
3. 실주행 HTML 은 CRLF 경고가 붙은 채로 드라이브에 남아 있다. 코드는 고쳤으니 다음 실행부터 깨끗하다. 지금 파일을 깨끗하게 다시 받으려면 실행 폴더를 LF 로 정규화해 `--check` 로 한 번 렌더하면 된다(클로드 쪽에서 그렇게 만든 사본을 `downloads/sian_392_free_llm_living.html` 로 두었다).
