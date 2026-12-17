# 고정 자산 킷 (`assets/studio_kit`) — #393

`bangtutorial/bang-film` 방식의 **고정 자산(bible) + 자리(plate/sheet)** 저장소다.
`shotkit_sian` 이 컷을 만들 때 이 폴더의 바이블 문구를 **글자 그대로** 프롬프트에 넣는다.
엔진: `studio/asset_kit/` · 검증: `studio/asset_kit/bind.py` · CLI: `scripts/asset_kit.py`

## 폴더

```
characters/<char_id>/bible.json + sheet.png    3면 기준 시트 (왼쪽 클로즈업, 오른쪽 전신 정면·후면)
sets/<set_id>/bible.json       + plate.png     빈 세트장 배경 (가장 중요한 와이드 컷 앵글)
props/<prop_id>/bible.json     + product.png   실제 제품 사진 (라벨 판독 가능한 정면)
```

이미지 파일 이름은 폴더 안에서 **고정**이다. 폴더가 자산 id 이므로 다른 자산의 시트가 섞일 수 없다.

## 현재 1호 스튜디오 자산

| 종류 | id | 이름 | 이미지 상태 |
|---|---|---|---|
| character | `mini_rabbit` | 미니토끼 (하얀 2.5D 치비 토끼 + 분홍 헤어밴드) | placeholder (sheet.png) · **포즈 팩 3장 `poses/`** (402b 현관 편, #406) |
| set | `kr_entrance_curtain_27` | 한국 원룸 현관 + 까르데코 가림막 커튼(리틀리 27번) 비포/애프터 실사 4장 | approved (before·after·detail_before·detail_after) |
| set | `kr_bathroom_01` | 한국 가정식 욕실 (아이보리 사각 타일·회색 줄눈) | placeholder |
| set | `kr_bedroom_01` | 아늑한 무드등 침실 | placeholder |
| prop | `homsuta_mold_gel_26` | 홈스타 바르는 곰팡이 싹 세정제 (리틀리 26번) | placeholder |

`assets/studio_kit/fonts/Jua-Regular.ttf` — 자막·카드용 한글 폰트(OFL, `OFL.txt`). `sian_to_video.py` 가 이 폰트를 먼저 찾는다.
포즈 팩은 `characters/mini_rabbit/poses.json` 이 정본(누가·무슨 장면·카메라·i2v 프롬프트)이고, `sian_to_video.py --character mini_rabbit` 가 비트 순서로 골라 쓴다.

`placeholder` 는 **승인 전 빈 슬롯**이다. 그림 위에 `PLACEHOLDER — 승인 자산 아님` 이 찍혀 있다.

## 승인하는 방법 (사람이 하는 일)

1. 실제 시트·plate·제품 사진을 만들어 같은 파일 이름으로 덮어쓴다(`sheet.png`·`plate.png`·`product.png`).
2. `bible.json` 의 `image.status` 를 `"placeholder"` → `"approved"` 로 바꾼다.
3. `python scripts/asset_kit.py validate --strict` 가 0 으로 끝나는지 확인한다.

`--strict-assets` 로 시안을 돌리면 승인 전 자산이 있는 편은 **실패**한다(승인 없이 렌더 금지).

## 바이블을 고칠 때

- `sentence` 는 생성기에 그대로 들어가는 고정 문구다. 한 번 확정하면 **아무도 바꾸지 않는다.**
  바꾸면 이전 실행 폴더의 `prompts.md`·`shots.json` 과 어긋나므로, 그 편은 다시 만들어야 한다
  (`--check` 가 `바이블 드리프트` 로 잡는다).
- `fixed` 는 `sentence` 안에 **글자 그대로** 있어야 한다(없으면 로드 실패). `fixed` 는 "이 말이
  프롬프트에서 빠지면 실패"하는 검사 목록이다.
- `forbidden` 은 프롬프트에 나오면 실패하는 금지어다(예: 소품의 `99.9%`). `sentence` 안에 넣으면
  자기모순으로 로드 실패한다.
- `short` 는 `series_lock` 에 쓰는 한 줄 요약이다. 여기 적힌 문구도 컷 검사에 쓰인다.

## 새 자산 추가

```bash
python scripts/asset_kit.py new character --id mini_cat --name "미니냥" \
  --sentence "미니냥 = 회색 2.5D 치비 고양이. 분홍 목걸이를 찬다." \
  --fixed "회색 2.5D 치비 고양이" --fixed "분홍 목걸이" --forbidden "사람 얼굴"
```

폴더·`bible.json`·빈 슬롯 PNG 가 만들어진다. 그림은 직접 넣는다(이 도구는 이미지를 생성하지 않는다).
