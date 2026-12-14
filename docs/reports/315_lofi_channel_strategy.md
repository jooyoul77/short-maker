# #315 로파이·앰비언스 히트 분석과 새 코지 시안 3장 (2026-12-15)

기준 커밋: `45e1d6f` (git pull --ff-only: up-to-date). 표기: `[사실]` 출처 있음 · `[추정]` 근거 1줄 · `[제안]` 주열님 결정 필요.
WebSearch는 쓰지 않았다. 외부 채널 수치는 지시서 §2-1 스냅샷을 그대로 인용했다(재확인 안 함).

## 0. 한 장 요약
1. 두 히트 채널(Velmora·Ailurophile)의 공통점은 **한 장면 + 고정 접미사 제목 + 키워드 줄 + 살아 있는 작은 모션**이고, 우리는 길이 10시간·키워드 없는 제목이라 노출이 안 붙었다. `[추정]`
2. 바꿀 것 3개: ① 1차 길이 90분~3시간 ② 제목 고정 접미사 + 설명 키워드 줄 ③ 장면마다 환경음·모션을 짝 맞추기.
3. 새 시안 3장(숲길·온실·천문도서관) 생성 완료 — 모두 `z_image_turbo` 8스텝, 13~18초/장.
4. 추천 1장: **온실(greenhouse)** — 이미 있는 빗소리·모닥불 합성(`make_lofi_bgm.py`)과 모션 포인트가 바로 맞는다.
5. 주열님이 고를 것: 시안 1장 + 1차 길이(90분 / 3시간 / 10시간).

## 1. 지금 우리 채널 진단 (Cozy Block Lofi)
- `[사실]` 롱폼 10시간 2편 이상 공개: `0jG2pBAnqZI`(15.89GB), `LUjA0AjppEY`(크리스마스 오두막, 2026-12-10 공개, `rendered/cozy_xmas_cabin_piano_10h_upload_report.json` 의 `status: published`). 지시서 기록: 공개 22시간 뒤 조회 1회·CTR 0%.
- `[사실]` 리포 `rendered/cozy_*_upload_report.json` 에는 조회수 필드가 없다 → "리포에 조회 데이터 없음 — 유튜브 스튜디오 확인 필요".
- 코드 확인 4개:
  1. 길이 10시간 고정 — `ai_motion_attic.py` 헤더 `full # 10시간(36000초)`, `christmas_cabin.py` `full # 10시간 본편`. **고정이다.**
  2. 썸네일 자동 생성 — `cozy_lofi/*.py` 에서 thumbnail 처리를 찾지 못함 → **없음**(`grep -il thumbnail cozy_lofi/*.py` 결과 0건).
  3. 제목·설명 키워드 — `metadata_en.py`: 제목은 `10 Hours Cozy Attic Stargazing & Sunrise | Sleep Lofi Beats, Fireplace & Snowfall`(영문, 키워드 포함), 태그는 해시태그 6개. 설명에 **키워드 나열 줄은 없음**.
  4. 루프 모션 — `ai_motion_attic.py`: 8초 원본 → 정방향 7초(1초 크로스페이드) 심리스 루프, `-stream_loop -1` 로 반복.
- 진단 3줄
  - ① 노출 0 원인 후보: 신생 채널(구독 신호 없음)에 10시간 롱폼 2편 — 클릭할 이유가 되는 썸네일 규칙이 없다. `[추정]` (근거: 썸네일 자동화·규칙 없음)
  - ② 검색 유입 키워드: 제목엔 있으나 설명 키워드 줄·고정 접미사가 없다. `[사실]` (metadata_en.py)
  - ③ 이미 가진 것: 합성 음악(빗소리·모닥불·LP·챕터), 8초 루프, 9:16 쇼츠(`short_ep.py`), 영문 메타, Wan 2.2 5B I2V 18초 3편. 없는 것: 썸네일 규칙, 고정 캐릭터 시리즈화, 90분~3시간 중간 길이 파이프라인. `[사실]`

## 2. Tales of Velmora 뜯기
- `[사실]` 구독 19.5K · 영상 167개 · 총 조회 5.7M · 평균 길이 209분 · 주 3~4회 · 일본 · 영어 · 2026년 개설 (https://channeldb.com/c/@talesofvelmora, 스냅샷 2026-10-21)
- `[사실]` 참고 영상 `_B4NpBJIKq0` "The Silent Forest Path | Medieval Fantasy Music for Focus and Relax", 1:34:10, 2026-03-31 공개 (https://www.youtube.com/watch?v=_B4NpBJIKq0)
- `[사실]` 길이 변화: 초기 1:34 → 최근 업로드 3:06~3:31, 최신작 조회 1.9K~4.3K (https://maxtube.lawrie.co.nz/channel/UCAgvRH7W1rs1sXzXLke6RUg)
- `[사실]` 제목 = `<장면 시적 문장> | Medieval Fantasy Music for Focus and Relax` (접미사 전 영상 고정)
- `[사실]` 설명 6단: 시적 5~8줄 → About This Video → What You'll Experience(불릿 5, "공중에 떠다니는 빛 입자" 포함) → Benefits/Uses → Best Scenes to Listen → 키워드 16개 쉼표 줄
- `[사실]` 세계관("Each video is a different corner of the same realm"), 환경음 없는 "Pure music only" 버전 별도 발행(https://www.youtube.com/watch?v=sy7-xbcGsmA), AI 사용을 "made with AI tools and shaped by hand" 로 공개.

## 3. Lofi Ailurophile 뜯기
- `[사실]` 구독 79.7K · 영상 301개 · 총 조회 21.8M · 평균 길이 24시간 · 주 3~4회 · 미국 · 2023년 개설 (https://channeldb.com/c/@lofiailurophile-lq4oi, 2026-12-14)
- `[사실]` 최근 조회 1.2K~8K, 6개월 전 히트작 `Moonlit Lakeside` 14K (https://www.youtube.com/channel/UCOT-eNBexIBeAIg4Lt9jDHw)
- `[사실]` 제목 `<장면> Lofi Cat | <용도> [<장면 디테일·조명>]` — 대괄호 장면 태그. 고양이가 전 영상 고정 캐릭터.
- `[사실]` 음악은 외부 아티스트 라이선스(타임스탬프·Spotify 링크). **우리는 못 쓴다** → `make_lofi_bgm.py` 자작 합성만 사용.
- `[사실]` 12~24시간 스트림이 기본, 라이브 다수.
- `[추정]` 24시간급은 79.7K 구독 규모에서나 의미가 있다 — 신생 채널의 선례가 아니다(근거: 평균 길이 대비 최근 조회 1~8K 수준).

## 4. 공통 성공 요인 4가지
### 4-1. 클릭되는 썸네일 구도
`[추정]` 두 채널 공통 = 장면 1개 · 광원 1개 · 캐릭터/실루엣 1개 · 글자 최소(근거: 두 채널 제목 템플릿이 장면+고정 캐릭터 구조).
### 4-2. 유지율을 만드는 루프 모션
`[사실]` Velmora 설명이 "떠다니는 빛 입자·나뭇잎 사이 바람"을 상품 설명으로 쓴다. 우리는 8초 루프·I2V 가 이미 가능(§1).  `[제안]` 빛 일렁임·입자·비·작은 동물, 8~20초 심리스.
### 4-3. 검색 유입 제목·설명 템플릿
고정 접미사 + 키워드 마지막 줄 + 시적 3~5줄(§5-2, 5-3).
### 4-4. 적정 길이 — 1.5~3시간 vs 10시간

| 채널 | 평균 길이 | 업로드 빈도 | 최근 조회 | 우리가 낼 수 있는가 |
|---|---|---|---|---|
| Tales of Velmora | 209분 | 주 3~4회 | 1.9K~4.3K (최신작) | 90분~3시간 — 파일 약 1.4~4.8GB 추정(10h=13.4~15.9GB 실측에서 비례 환산, `[추정]`) |
| Lofi Ailurophile | 1,440분 | 주 3~4회 | 1.2K~8K (히트 14K) | 24시간 = 10시간 실측 파일의 2.4배(약 32~38GB, `[추정]`) — 비현실적 |
| Cozy Block Lofi (우리) | 600분 | 불규칙 | 22시간 뒤 1회(`LUjA0AjppEY`) | 10시간 렌더 가능(실측 13.44GB·15.89GB), 노출 신호 0 |

## 5. Cozy Block Lofi 적용안 (`[제안]`)
- **5-1 길이**: 1차는 90분~3시간. 10시간은 트래픽이 붙은 화만 확장. (근거: Velmora 209분 / 우리 10시간 2편 노출 0)
- **5-2 제목 3안**(고정 접미사 `| Cozy Voxel Ambience for Focus and Sleep`)
  1. `Rainy Night in the Glass Greenhouse | Cozy Voxel Ambience for Focus and Sleep`
  2. `The Quiet Forest Path at Daybreak | Cozy Voxel Ambience for Focus and Sleep`
  3. `Stargazing in the Old Observatory Library | Cozy Voxel Ambience for Focus and Sleep`
- **5-3 설명**: 시적 3~5줄 → About this video → What you'll experience(불릿 4~5) → Best for(공부·수면·작업) → 마지막 줄 키워드 12~16개 쉼표 나열(cozy ambience, lofi cat, rain ambience, study music …). 음악은 "original, synthesized in-house" 로 표기. AI 사용은 숨기지 않고 짧게 명시(Velmora 방식).
- **5-4 썸네일 규칙**: ① 장면 1개 ② 따뜻한 광원 1개 ③ 고양이 실루엣 1마리, 글자 3단어 이내.
- **5-5 주기·쇼츠**: 롱폼 주 1~2회(90분 기준 렌더 부담 낮음) + `short_ep.py` 9:16 쇼츠 1편씩.
- **5-6 환경음**: `make_lofi_bgm.py` 의 `--rain`·`--fire`·`--vinyl` 옵션(헤더 사용 예 확인)을 장면별로 맞춘다 — 온실: rain+fire / 숲길: rain 0, 새·바람 쪽(현재 프리셋 없음, `night`·낮은 fire 로 근사) / 천문도서관: `stargaze_piano` 프리셋.

## 6. 새 시안 3장
모델 `z_image_turbo`(apache-2.0, 상업 가능), 1344x768 → 1920x1080, seed 315, 8스텝. 폴백 없이 3장 모두 1회 성공. 리포트: `cozy_lofi/output/cozy315_concepts/cozy315_report.json`.

| # | 파일명 | 용량 | 소요 | 피크 VRAM |
|---|---|---|---|---|
| 1 | `cozy315_1_forest_z_image_turbo_09befb1e1c67_1920x1080.png` | 1,707,468 B | 18.3초 | 11,486MB |
| 2 | `cozy315_2_greenhouse_z_image_turbo_a8809417d060_1920x1080.png` | 2,008,882 B | 13.3초 | 11,457MB |
| 3 | `cozy315_3_observatory_z_image_turbo_9fe6922850b8_1920x1080.png` | 1,866,762 B | 13.2초 | 11,565MB |

시트 `cozy315_sheet.png`(640x1080). 드라이브 `G:\내 드라이브\shorts-queue\cozy_lofi_315\` 에 3장+시트 복사(`copied`).

I2V 모션 포인트 2개:
- forest: 안개 흐름 / 광선 속 반딧불·먼지 (고양이는 작아서 썸네일 땐 크롭 필요)
- greenhouse: 유리 빗방울 흐름 / 난로 불빛·등불 흔들림
- observatory: 촛불 일렁임 / 별빛·먼지 입자

**추천: greenhouse** — 따뜻한 광원 1개(난로)+주황 고양이가 또렷하고, 빗소리·모닥불 합성음이 이미 있어 음악·모션 짝이 가장 쉽다. (눈으로 본 판단 `[추정]`)

## 7. 다음 단계 (이번엔 하지 않음)
주열님이 장면·길이를 고르면: ① 그 장으로 Wan 2.2 5B I2V 8초 심리스 루프 → ② `make_lofi_bgm.py` 90분/3시간 음악+환경음 → ③ 썸네일 1장 → ④ 업로드(15분 초과는 전화 인증 선행). 각 단계 별도 승인.
이번에 하지 않은 것: I2V·음악·렌더·ffmpeg·업로드·큐/스케줄 변경·WebSearch·외부 수치 재확인.

## 8. 출처·확인 불가
- https://channeldb.com/c/@talesofvelmora (2026-10-21 스냅샷)
- https://www.youtube.com/watch?v=_B4NpBJIKq0
- https://www.youtube.com/watch?v=sy7-xbcGsmA
- https://maxtube.lawrie.co.nz/channel/UCAgvRH7W1rs1sXzXLke6RUg
- https://channeldb.com/c/@lofiailurophile-lq4oi (2026-12-14)
- https://www.youtube.com/channel/UCOT-eNBexIBeAIg4Lt9jDHw
- 리포: `rendered/cozy_xmas_cabin_piano_10h_upload_report.json`, `cozy_lofi/metadata_en.py`, `cozy_lofi/ai_motion_attic.py`, `cozy_lofi/audio/make_lofi_bgm.py`
- 확인 불가: 우리 영상별 조회수(리포에 없음), 외부 채널 수치 재검증(이번 조회 안 함), 환경음 낮 숲 프리셋 유무.
