# 393 bang-film 고정 자산 공장 이식 — 실행 보고

- 시작 HEAD: `8e2b023` → 커밋 `aa80ff4`(구현) · `ee675e7`(CLAUDE.md 진입점), origin/main 에 push 완료
- 엔진: `studio/asset_kit/` (kit·bind·scaffold) · 자산: `assets/studio_kit/` · CLI: `scripts/asset_kit.py`
- 연결: `studio/shotkit_sian/converter.py`(잠금 주입)·`pipeline.py`(`--asset-kit`)·`scripts/shotkit_sian_html.py`
- 설계: `docs/specs/393_asset_kit.md` · 계약 테스트: `tests/test_asset_kit_393.py`

## 스모크 결과 (LLM 없이 기록된 모델 JSON 으로 결정적 실행)

```
python scripts/shotkit_sian_html.py \
  --spec docs/specs/393_smoke_asset_kit.json --channel living \
  --json-in docs/specs/393_smoke_model_asset_kit.json \
  --asset-kit assets/studio_kit --run-dir out/shotkit_sian/393_asset_kit \
  --rendered-at 2026-12-17T00:00:00Z
```

| 항목 | 값 |
|---|---|
| RESULT | `ok=true`, task **393**, validator **shotkit** (vendor 그대로), shots 5, overlays 5, 20.0초 |
| 잠금 | 4 — `lock_character_mini_rabbit` · `lock_place_kr_bathroom_01` · `lock_place_kr_bedroom_01` · `lock_prop_homsuta_mold_gel_26` |
| shots.json | **version 1.3**, 컷별 `locks` (1·2 → 욕실, 5 → 침실), `series_lock` 은 바이블 `short` 로 재작성 |
| 프롬프트 | `prompts.md` 7,526B · sha256 `de8dbf81…` — 바이블 `sentence` 가 컷마다 글자 그대로 |
| 경고 | 5건 전부 "승인 전 자리(placeholder) 이미지" — 시트/plate/제품 사진을 넣어야 사라진다 |
| 산출물 | `preview.html` 73,546B · `storyboard.md`(고정 자산 표·컷별 자산 열) · `asset-bindings.json` · `run.json` |

재검증: `--check out/shotkit_sian/393_asset_kit --asset-kit assets/studio_kit` → `ok=true`, 오류 0.
`--strict-assets` 로 돌리면 같은 실행이 `stage=asset-bindings` 로 **실패**한다(승인 전 자산 차단 확인).

## 테스트

- `tests/test_asset_kit_393.py` — **24 통과** (바이블 규격·자기모순·자리 생성·잠금 주입·9개 게이트·프롬프트 결정성·1커맨드·`--check`·CLI·레인 인자)
- 회귀: `tests/test_shotkit_sian_392.py` 18 통과 · `tests/test_direct_lane_386.py` 35 통과 (합 77)

## 잡히는 것을 실제로 확인한 게이트

| 게이트 | 확인 방법 |
|---|---|
| 없는 자산 | `lock_character_ghost` 를 컷에 붙임 → `없는 자산` |
| 바이블 드리프트 | `locks[].sentence` 를 손으로 고침 → `바이블 드리프트` |
| 고정 문구 누락 | `series_lock.character` 를 다른 문장으로 바꿈 → `series_lock.character 에 … 고정 문구가 없다` |
| 금지어 | 증명 컷 subject 에 `99.9%` 추가 → `금지어 '99.9%'` |
| 제품 불일치 | 스펙 규격을 `200ml × 1개` 로 바꿈 → `제품 불일치` |
| CTA 누락 | 마지막 컷 자막·대사에서 `26` 을 뺌 → `CTA 누락` |
| 장소 누락 | 컷에서 세트장 잠금을 뺌 → `세트장 잠금이 없다` |
| 승인 전 자산 | `--strict-assets` → `stage=asset-bindings` 실패 |
| 프롬프트 손편집 | `prompts.md` 에 줄 추가 후 `--check` → `어긋난다` |

## 사용법

```bash
# 1) 시안 (자산 잠금 포함, LLM 1회)
studio\.venv\Scripts\python.exe scripts/shotkit_sian_html.py ^
  --spec docs/specs/393_smoke_asset_kit.json --channel living ^
  --asset-kit assets/studio_kit --run-dir out/shotkit_sian/<slug>_living

# 2) 다시 검증만
... scripts/shotkit_sian_html.py --check out/shotkit_sian/<slug>_living --asset-kit assets/studio_kit --strict-assets

# 3) 킷 관리
python scripts/asset_kit.py list
python scripts/asset_kit.py validate --strict
python scripts/asset_kit.py new character --id mini_cat --name "미니냥" --sentence "..." --fixed "..."
```

스펙에서 자산을 쓰는 법: `assets: {characters:[], sets:[], props:[]}` 는 **모든 컷 기본값**,
컷마다 `character_id`/`set_id`/`prop_id` 로 덮어쓴다. 장소가 여러 곳이면 스펙 `sets` 는 비워 둔다.

## 남은 사람 일

1. `assets/studio_kit/characters/mini_rabbit/sheet.png` 자리에 승인 시트(3면)를 넣고 `image.status` → `approved`
2. `sets/kr_bathroom_01/plate.png` · `sets/kr_bedroom_01/plate.png` 에 빈 plate
3. `props/homsuta_mold_gel_26/product.png` 에 쿠팡 제품 사진(라벨 판독 가능한 정면)
4. 세트장이 늘면 `python scripts/asset_kit.py new set ...` 으로 자리부터 만든다

## 한계

- 이미지를 생성하지 않는다(빈 슬롯만 만든다). 승인 판단은 사람 몫 — 그래서 `status` 를 따로 둔다.
- vendor(`studio/shotkit_sian/vendor/`)는 손대지 않았다. 잠금 표시는 `storyboard.md`·`prompts.md` 에서 한다.
- 이 작업 환경에는 무료 코더 체인 API 키가 없어(`gemini_text.api_key()` False) `studio.fallback_coder` 를
  돌릴 수 없었다. `CLAUDE.md` 예외 조항(무료 체인 불가 시 직접 최소 구현)에 따라 설계 문서·테스트 계약을
  먼저 쓰고 구현·검증을 직접 완주했다.
