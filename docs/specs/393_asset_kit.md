# #393 bang-film 고정 자산 공장 (`studio/asset_kit`)

`bangtutorial/bang-film` 의 **locked bible** 규칙을 우리 `shotkit`(#392) 뒤에 붙인다.
사람이 매번 프롬프트를 손보지 않아도, 캐릭터·세트장·소품의 고정 문구가 **글자 그대로** 모든 컷에
들어가고, 렌더 전에 기계가 누락을 잡는다.

- 엔진: `studio/asset_kit/` (읽기·바인딩·검증·자리 생성)
- 저장소: `assets/studio_kit/` (자산 폴더 규격)
- 연결: `studio/shotkit_sian/converter.py`(잠금 주입) · `pipeline.py`(`--asset-kit`) · `scripts/shotkit_sian_html.py`
- 계약 테스트: `tests/test_asset_kit_393.py`
- 1호 시드: `mini_rabbit` · `kr_bathroom_01` · `kr_bedroom_01` · `homsuta_mold_gel_26`

## 1. 폴더 규격

```
assets/studio_kit/
  characters/<char_id>/bible.json   고정 외모·헤어밴드·체형 문구 + sheet.png  (3면 기준 시트 자리)
  sets/<set_id>/bible.json          고정 공간·타일·조명·색보정 문구 + plate.png (빈 세트장 plate 자리)
  props/<prop_id>/bible.json        제품명·규격·리틀리 번호 + product.png      (쿠팡 제품 사진 자리)
```

이미지 파일 이름은 **폴더 안에서 고정**이다(`sheet.png` / `plate.png` / `product.png`).
bang-film 은 `<id>_sheet.png` 처럼 id 를 파일명에 넣어 시트가 바뀌는 것을 막는다. 우리는 폴더가
id 이므로 파일명이 고정이어도 같은 보장이 된다(다른 캐릭터의 시트가 그 폴더에 들어갈 수 없다).
대신 이미지 토큰 `[gambar_<id>]` 가 프롬프트에 들어가 어느 자산인지 프롬프트 안에서 드러난다.

## 2. `bible.json` 스키마

공통 키: `id`(폴더명과 같다) · `kind`(`character|set|prop`) · `name` · `token`(`[gambar_<id>]`) ·
`sentence`(고정 롱 블록, **수정 금지**) · `short`(한 줄 요약, series_lock 에 쓴다) ·
`fixed`(sentence 안에 **글자 그대로** 들어 있어야 하는 토큰 목록) · `forbidden`(프롬프트에 나오면 실패하는 금지어) ·
`image`(`{"path": "sheet.png", "status": "placeholder|approved", "slot": "..."}`) · `notes`

종류별 추가 키:

| kind | 추가 키 | 설명 |
|---|---|---|
| `character` | — | `fixed` 에 외모·헤어밴드·체형 토큰을 넣는다 |
| `set` | `lighting`(필수), `color_grade` | 조명·색보정 고정 문구 |
| `prop` | `product` = `{name, spec, price, littly_no}` | 스펙의 `product` 와 대조한다 |

```json
{
  "id": "mini_rabbit", "kind": "character", "name": "미니토끼",
  "token": "[gambar_mini_rabbit]",
  "sentence": "미니토끼 = 하얀 2.5D 치비 토끼 마스코트. …",
  "short": "하얀 2.5D 치비 토끼, 분홍 헤어밴드 고정.",
  "fixed": ["하얀 2.5D 치비 토끼", "분홍색 푹신한 헤어밴드"],
  "forbidden": ["사람 얼굴"],
  "image": {"path": "sheet.png", "status": "placeholder", "slot": "3면 기준 시트"}
}
```

`fixed` 토큰이 `sentence` 에 없으면 **바이블 자체가 틀린 것**이라 로드 단계에서 실패한다(자기모순 금지).
`forbidden` 이 `sentence` 안에 있으면 같은 이유로 실패한다.

자산 id 는 소문자·숫자·밑줄만 쓴다(`mini_rabbit`). 잠금 id 가 shotkit 스키마의 40자 규격을 넘으면
로드 단계에서 실패한다 — 폴더 이름이 곧 잠금 id 이므로 여기서 막는다.

## 3. 잠금(lock) 매핑 — shotkit 1.3 그대로

vendor 스키마 1.3 에 이미 `locks` 가 있다(bang-film 의 cast/set 블록과 같은 뜻, `sentence` 는 프롬프트에
한 글자도 바꾸지 않고 들어간다). 새 스키마를 만들지 않고 그것을 쓴다.

- 바이블 → `shots.json` 의 `locks[]`:
  `{"id": "lock_character_mini_rabbit", "kind": "character", "name": "미니토끼", "sentence": <bible.sentence>, "image": <run 폴더 기준 상대경로>}`
- `kind` 매핑: `character→character`, `set→place`, `prop→prop`
- 컷 → `shot.locks: ["lock_character_mini_rabbit", "lock_place_kr_bathroom_01"]`
- 잠금이 하나라도 있으면 `version` 은 `1.3`(vendor 규칙). 없으면 지금처럼 `1.2`.
- `series_lock` 은 잠금이 있으면 **바이블로 다시 쓴다**(모델이 쓴 값은 무시, 경고 1줄):
  `character` ← 캐릭터 `short` 합집합, `environment` ← 세트 `short` 합집합,
  `lighting` ← 세트 `lighting`, `color_grade` ← 세트 `color_grade`(없으면 브랜드).

자산 id 는 컷마다 `character_id` / `set_id` / `prop_id`(문자열 또는 배열)로 적고,
스펙 `assets: {characters:[], sets:[], props:[]}` 는 **모든 컷에 붙는 기본값**이다(컷 지정과 합집합).
장소가 여러 곳인 편은 스펙 `sets` 를 비워 두고 컷마다 `set_id` 로 고른다. 세트장을 한 번이라도 쓰는 편은
**모든 컷에 장소 잠금이 하나씩** 있어야 한다(없으면 error — 장소 없는 컷이 세트가 흐트러지는 구멍이다).

## 4. 검증 (`validate_bindings`) — 렌더·생성 전 게이트

입력: 킷 인덱스, `shots.json` 문서, 실행 폴더, (선택) 스펙. 출력: `(errors, warnings, report)`.

| # | 검사 | 결과 |
|---|---|---|
| A1 | 킷 폴더·구역(`characters|sets|props`)이 있다 | 없으면 error |
| A2 | 바이블 필수 키·id/폴더 일치·token 일치·image.path 일치 | error |
| A3 | `fixed` 토큰이 `sentence` 에 글자 그대로, `forbidden` 이 `sentence` 에 없음 | error |
| B1 | `shot.locks` 의 모든 id 가 `shots.json` 의 `locks[]` 에 있다 | error |
| B2 | 그 id 가 킷의 바이블로 해석된다 | error (`없는 자산`) |
| B3 | `lock.sentence`/`lock.name` 이 바이블과 **바이트 동일** | error (`바이블 드리프트`) |
| C1 | 컷 프롬프트(아래 §5)에 바인딩된 자산의 `fixed` 토큰이 빠짐없이 있다 | error(빠진 토큰 목록) |
| C2 | 토큰 `[gambar_<id>]` 가 프롬프트에 있다 | error |
| C3 | 이미지 파일이 있다 / `status=approved` | 없으면 warning( `--strict-assets` 면 error) |
| C5 | 세트장을 쓰는 편은 모든 컷에 장소 잠금이 하나 | error |
| D1 | `forbidden` 문구가 프롬프트에 없다 | error |
| E1 | prop 의 product(name/spec/littly_no)가 스펙 product 와 같다 | error |
| E2 | prop 이 바인딩된 편은 **마지막 컷**에 리틀리 번호가 있다 | error |

검증 결과는 실행 폴더에 남긴다: `asset-bindings.json`(기계 판독), `prompts.md`(사람 검수용 컷 프롬프트),
`run.json.inputs.asset_kit`(킷 경로·잠금 해시·prompts.md 해시).

## 5. 컷 프롬프트 합성

```
[CHARACTERS]
[gambar_mini_rabbit] <bible.sentence 그대로>

[LOCATION]
[gambar_kr_bathroom_01] <bible.sentence 그대로>
LIGHTING <bible.lighting>
GRADE <bible.color_grade>

[PROPS]
[gambar_homsuta_mold_gel_26] <bible.sentence 그대로>

[SHOT]
<shot.subject>
```

순서는 `character → set → prop`, 같은 종류 안에서는 id 사전순 — 실행마다 같은 바이트가 나온다.
`C1` 은 이 합성 결과를 검사한다. 모델이 쓴 `subject` 가 아니라 **생성기에 실제로 들어가는 글자**를 본다.

## 6. CLI

```
# 검증까지 통과하는 1커맨드(집 PC, 리포 루트)
studio\.venv\Scripts\python.exe scripts/shotkit_sian_html.py ^
  --spec docs/specs/393_smoke_asset_kit.json --channel living ^
  --json-in docs/specs/393_smoke_model_asset_kit.json ^
  --asset-kit assets/studio_kit --run-dir out/shotkit_sian/393_asset_kit

# 이미 만든 실행 폴더 재검증
... scripts/shotkit_sian_html.py --check out/shotkit_sian/393_asset_kit --asset-kit assets/studio_kit

# 킷 자체 점검·새 자산 자리 만들기
python scripts/asset_kit.py validate --kit assets/studio_kit
python scripts/asset_kit.py new character --id mini_rabbit --name "미니토끼" --sentence "..."
```

`--asset-kit` 만 쓰면 `assets/studio_kit` 이다. `--strict-assets` 는 자리(placeholder) 이미지도
실패로 본다(승인 시트를 넣기 전에는 통과시키지 않는 모드).

## 7. 비목표와 한계

- **이미지를 생성하지 않는다.** 시트·plate·제품 사진은 사람이 넣고 `status` 를 `approved` 로 바꾼다.
  자리 PNG 는 크기·구도를 맞춰 두는 빈 슬롯이고, 이름표에 `PLACEHOLDER` 를 찍어 승인본과 구별한다.
- 새 자산 문구를 LLM 이 쓰게 하지 않는다. 바이블 문구는 한 번 사람이 확정하면 코드가 바꾸지 않는다.
- vendor(`studio/shotkit_sian/vendor/`)는 고치지 않는다. 잠금 표시는 `storyboard.md`·`prompts.md` 에서 한다.
