# 뜨하하 브랜드 디자인 시스템 (BRAND_DESIGN_SYSTEM.md)

> 이 문서는 `D:\shorts-maker` 를 여는 **모든 작업자(사람, Claude Code, 구글 안티그래비티 등 다른 코딩 AI)** 가
> 같은 톤과 품질로 쇼츠를 만들기 위한 기준이다. 숫자는 **코드에 이미 들어 있는 값**이며,
> 값을 바꿀 때는 아래 "코드 위치"의 파일과 이 문서를 **함께** 고친다.
> 최종 갱신: Phase 28 (2026-12-03) — §14 통계 롱폼 유입 쇼츠 추가

원칙: **영상을 매번 코딩하지 않는다.** 템플릿·규칙은 코드에 한 번 심어 두었고, 새 영상은
주문서(JSON)만 `shorts-queue\orders\` 에 넣으면 0원으로 자동 적용된다.

---

## 1. 컬러 팔레트

| 이름 | HEX | ASS(&HAABBGGRR) | 쓰는 곳 |
|---|---|---|---|
| 브랜드 옐로 | `#FFE500` | `&H0000E5FF` | 훅 타이틀 글자, 자막 숫자·핵심어 강조, 시간/개수 배지 배경 |
| 잉크(검정) | `#111111` | `&H00111111` | 외곽선, 노란 배지 글자, CTA 글자 |
| 화이트 | `#FFFFFF` | `&H00FFFFFF` | 기본 자막 글자, CTA 배지 배경, 가격 배지 글자·테두리 |
| 액센트(핫핑크 레드) | `#FF2D55` | `&H00552DFF` | **가격 배지 전용** 배경 |
| 그림자 | `rgba(0,0,0,.30~.35)` | `&H59000000` | 배지·훅 아래 8~14px 단단한 그림자 |

- 한 화면에 강조색은 **최대 2개**(옐로 + 액센트). 그라데이션·네온·무지개 금지.

## 2. 자막 (하단 내레이션 자막)

| 항목 | 값 | 코드 위치 |
|---|---|---|
| 폰트 | 맑은 고딕 Bold (`Malgun Gothic`). 프리텐다드 설치 시 `Pretendard` | `presets/subtitle_viral.json` |
| 크기 | 80px (1080×1920 기준) | 〃 |
| 글자/외곽선/그림자 | 흰색 / 검정 6px / 3px, 박스 없음 (`border_style 1`) | 〃 |
| 위치 | 하단 중앙 (`alignment 2`), **MarginV 470** → 글자 영역 y≈1290~1450 (화면 67~75%) | 〃 |
| 강조 | 숫자·가격·키워드(종결템, 가성비…)는 옐로 + 104% | `studio/pipeline/highlight.py` |

근거: 살림/제품 쇼츠 조회수 1위 참고 영상(272만회, `tools/analyze_short.py`)의 번인 자막 중심이 화면 높이 73% — MarginV 470 과 일치.

### 넷플릭스 한국어 자막 지침 (자동 적용, `netflix: true`)
1. **한 줄 16자 이내**, 실제 상한은 화면 폭 기준: 80px 폰트 → **한 줄 12자**(공백은 0.35자로 계산).
2. **가급적 한 줄.** 넘치면 두 줄로 나누되, 연결어미(`~면 / ~고 / ~서 / ~요`) 뒤에서 끊고,
   `만에 · 수 · 것 · 때 · 정도 · 있어요 · 주세요` 같은 의존 표현 **앞에서는 끊지 않는다**.
3. **줄 끝 마침표(.) 제거** (물음표·느낌표·말줄임표는 유지).
4. **읽기 속도 초당 12자 이하**(공백 제외). 넘으면 표시 시간을 다음 자막 직전까지 늘리고,
   그래도 넘으면 align 로그·`align-report.txt` 에 경고 → 대본을 줄인다.

코드: `studio/pipeline/align.py` (`netflix_line_chars`, `natural_split`, `wrap_lines(smart)`, `strip_line_periods`, `NF_CPS_MAX`).

## 3. 2초 훅 규칙

- **첫 2.0초 안에** 시청자가 "내 얘기"라고 느끼는 질문·공감형 한 줄 (예: `양파 다지다 눈물 쏙 빠지죠?`).
- 화면: 위쪽 15.6% 지점(y≈300), 노란 굵은 글자 115px + 검정 외곽선 16px, 한 줄 최대 9자 × 2줄.
- 모션: 단어마다 0.09초 간격으로 **톡톡** (55% → 112% → 100%), 2.0초에 짧게 사라짐. **지속 흔들림 금지.**
- 영상: 훅 컷은 I2V 클립 **앞 2.0초만** 사용 (참고 영상 첫 컷 2.33초).
- 효과음: 0초에 `pop` 1회.
- 주문서: `"hook_text": "..."` (없으면 제목에서 해시태그·이모지를 뺀 문구).

## 4. 숫자·가격 강조 배지

- 자막에서 자동 추출, 우선순위 `5,500원`(콤마 가격) > `9900원` > `30%` > `3초 컷`/`5분 컷` > `2,400개`.
- **영상당 최대 2개, 서로 3초 이상 간격**, 훅(0~2초)·CTA 구간에는 넣지 않는다. 1.6초 표시.
- 스타일: 알약형(border-radius 999px), 104px 900 굵기, 흰 테두리 8px, -4° 기울임, 위치 y≈365(화면 19%).
  - 가격·퍼센트 → **액센트 배경 + 흰 글자**
  - 시간·개수 → **옐로 배경 + 검정 글자/테두리**
- 모션: 0 → 114% → 100% 한 번 튀어나오고 멈춤, 끝날 때 0.15초 페이드. 등장 순간 `ding` 1회.
- 수동 지정: 주문서 `"badges": [{"text": "5,500원", "at": 7.2}]`.

## 5. CTA 배지 (마지막)

- 문구 고정: **`설명란 · 고정댓글 확인 👇`** (주문서 `cta_text` 로만 변경).
- 마지막 2.6초, 흰 알약 + 검정 글자 60px, 위치 y≈1120(자막 바로 위, 자막과 겹치지 않음).
- 모션: 아래에서 올라오며 등장, 👇 는 **두 번만** 콕콕 (무한 반복 금지). 등장 순간 `pop` 1회.

## 6. 컷 템포 — I2V 앞 2.4초 규칙

- I2V 4~5초 클립은 0~2.5초가 가장 자연스럽고 3초 이후 형태가 뭉개진다 → **모든 컷은 소스 앞 2.4초만** 사용
  (`export.tempo.clip_max_sec = 2.4`, 훅 `hook_clip_max_sec = 2.0`).
- 씬이 더 길면 같은 앞부분을 **펀치인(112%) 컷**으로 한 번 더 쓴다 (뒤쪽 뭉개진 구간은 절대 쓰지 않음).
  `repeat: "pingpong"` 이면 반복 컷을 역재생. 소스가 짧으면 소스 길이까지만(정지 프레임 금지).
- 참고 영상 중간 샷 길이 2.8초 → AI 클립은 그보다 짧은 2.4초 이하로 빠르게.
- 코드: `studio/core/timeline.py` (`tempo_expand`, `_front_cuts`).

### 6-1. 물리 작동·변화 장면 — 비포 → 애프터 빠른 컷 (Phase 24)

- **기계 작동·조리 변화·세척 결과 장면은 억지 I2V 대신 `before → after` 빠른 컷 전환을 사용한다.**
  I2V 로 '끈을 당기면 야채가 다져진다', '세제가 거품으로 변한다' 같은 물리 인과를 만들면 형태가 뭉개지고 어색하다.
- 지정: 주문서 `"before_after": [{"match": "3초 만에 다져져요"}]` (씬 대본 일부 문구) 또는 `{"scene": "s05"}`,
  씬 설정 `"mode": "before_after"` / `"action_type": "mechanical"`. 수동: `python -m studio.cli before-after --kit K --scene s05`.
- 이미지: before(`img/sXX.png`) · after(`img/sXX_after.png`) 두 장을 **같은 seed·같은 구도 문구**로 FLUX 생성.
  프롬프트는 `before`/`after` 로 직접 주거나, 생략하면 대본 키워드(다지기·거품·세척·조리·건조)로 초안. 이 씬은 I2V 를 만들지 않는다.
- 컷: 씬 길이를 **0.7~0.9초(기본 0.8) 컷**으로 나눠 before → after → before → after … 교차, **마지막 컷은 항상 after**
  (홀수면 마지막 after 를 112% 펀치인). 최소 2컷. project.json 은 씬당 클립 1개 그대로, 렌더 사본에서만 쪼갠다.
- 효과음: before → after 로 바뀌는 순간마다 `snap`(-13 dB, 0.09초), 화면 컷과 정확히 맞춤(VAD 로 옮기지 않음).
- 이미지가 없으면 그 씬은 기존 클립 그대로 렌더하고 경고만 남긴다(안전 폴백).
- 코드: `studio/pipeline/before_after.py` (`plan_cuts`, `expand`, `apply_order`), 렌더 `render.build`, 효과음 `sfx.plan`.

### 6-2. 실제 상품 사진 모드 — `real_photo_mode` (Phase 66)

- AI 가 제품을 새로 그리면 모양·로고·질감이 실제와 달라 이질감이 생긴다. **실제 쿠팡 상품 사진이 있으면 이 모드를 쓴다.**
- 지정: 주문서 `"real_photo_mode": true` + `"reference_images": ["사진경로 또는 https URL", {"path": "2.jpg", "scenes": ["s03"]}]`.
  상대 경로는 `shorts-queue\` → `orders\` → `reference\` → 저장소 → `kits\<kit>\` 순으로 찾는다. 배경 `"real_photo_fit": "blur"`(기본)|`"white"`.
- 동작: FLUX/z_image 가상 제품 생성·Wan/LTX I2V·RIFE 를 **건너뛰고**, 사진을 9:16(1080×1920)에 **자르지 않고** 맞춘다
  (같은 사진을 흐리게·어둡게 깐 배경 + 화면 위쪽 44% 중심에 원본, 아래 자막 띠 비움).
- 컷 템포: `ai_gateway/presets/coupang_rhythm.json` (쿠팡 인기 쇼츠 3편 실측). **첫 훅 컷 0.9~1.2초 · 본문 1.2~1.6초**(Phase 72),
  컷 경계는 범위 안의 **자막 시작 시각**을 우선 골라 자막과 화면이 같이 바뀐다. 컷마다 사진을 돌려 쓰고(연속 같은 사진 금지)
  카메라 포커스를 `줌인 → 왼쪽 패닝 → 디테일 포커스 → 줌아웃 → 오른쪽 패닝 → 디테일 포커스` 순으로 바꾼다
  (줌 1.00→1.08, 패닝 5%, 디테일 포커스 = 사진 안 한 점(칼날·자석 등)으로 1.35→1.45배 크롭, smoothstep).
- 효과음: 컷 전환 **2번에 1번** `kitchen_snap`(스윽-착 0.18초), 화면 컷과 정확히 맞춤 — §7 의 1.2초 간격 규칙은 그대로.

### 6-3. 제품 쇼츠 기본 파이프라인 — 실사진 포커스 이동 + 음성·자막 (Phase 72)

- **쿠팡 제품 쇼츠는 AI 동영상(Wan 2.2·LTX I2V)·RIFE 를 만들지 않는다.** 손 겹침·제품 이질감이 사라진다.
  `template: product_short`/제품 장르 주문은 가드가 `real_photo_mode: true` 를 기본으로 넣고, 워커가 `studio/pipeline/focus_short.py` 로 만든다
  (예전 I2V 방식은 `"real_photo_mode": false` 또는 `"pipeline": "classic"`).
- 그림: ① 실제 상품 사진(`reference_images`, `{"id","path|url","focus":[[x,y]]}`) 우선 → ② 모자란 장면만 `stills`
  (FLUX.2 klein 4B · 50mm·f/8 · **사람·손 절대 없음** — 손 단어가 있으면 1차 필터가 막고 생성도 안 함). stills 가 없으면 `product_en` 으로 기본 4장.
  `shot_plan: [{"match": "문장 일부", "visuals": ["id", ...]}]` 로 문장마다 보여 줄 장면(전체 → 칼날 → 자석 뒷면 → 냉장고 부착 …)을 정한다.
- 음성: Qwen3-TTS **소희**(`speak`) → 앞뒤 무음 정리 + `voice_tempo`(기본 1.0) → 아나운서 방송 EQ 마스터링(-14 LUFS). 최종 믹스도 -14 LUFS.
  **훅 임팩트(#266, B4)**: 첫 문장(훅) 분리 합성 + 훅 전용 지시 + 앞무음 0.00초 + 마스터 뒤 첫 1.1초 +3.5dB + 0ms 팝 -6dB (`voice_hook_impact`, 기본 ON, 끄기 `false`).
- 자막: `ai_gateway/kinetic_subs.py`(faster-whisper 단어 시간) 큼직한 중앙 강조 자막 96px·한 줄 10자·MarginV 640(y≈1100~1280),
  말하는 어절만 옐로 팝업. 훅 문구(`hook_text`)는 §3 대로 위쪽 노란 글자 1.8초.
- 결과: `{이름}.mp4`(1080×1920·30fps)·`{이름}_cover.png`·`{이름}_report.json`(이미지 출처 실사/정지컷·평균 컷·총 길이·LUFS·1차 필터).
  단독 실행 `studio\.venv\Scripts\python.exe -m studio.pipeline.focus_short 주문서.json [--reuse] [--no-upload]` → `rendered\` + 드라이브.
  예시 주문서 `docs/orders/wrap_cutter_v1_real.json`.
- 리듬 다시 뽑기: `studio\.venv\Scripts\python.exe tools\coupang_rhythm.py --extract --verify --publish`
  (yt-dlp + PySceneDetect, 받기 실패 영상은 건너뜀, 결과 `coupang_rhythm_report.json`). 레퍼런스는 **리듬만** 쓴다.
- 코드: `studio/pipeline/real_photo.py` (`apply_order`, `plan_scene`, `expand`), 렌더 `ffmpeg.segment_args`(`kb`), 효과음 `sfx.plan`.
- **외부 실사 클립 브리지 (Phase 73)**: Dreamina·Hailuo 등에서 받은 `.mp4` 를 드라이브 `shorts-queue/clips/`(또는 로컬 `clips/`)에 넣고
  주문서 `"external_clips": [{"id": "hand", "path": "파일.mp4"}]` + `shot_plan` 에 그 id 를 쓴다 (`studio/pipeline/external_clips.py`).
  워터마크 자동 크롭: 가로·정사각 → **가운데 9:16 세로 크롭**(1120x832 → 468x832, 정사각은 위아래 12%도 자름), 세로 → **각 변 6% 안전 크롭** → 1080x1920.
  모서리 구역(가로 25%·세로 12%)과 겹치면 리포트 `watermark_removed: false`·경고. 클립은 컷 길이(1.0~1.6초)만큼 겹치지 않게 차례로 잘라
  정지 사진 포커스 컷 사이에 섞는다(카메라 움직임 없음). 담요·침구는 `"sfx_kind": "fabric_soft"`, `"sfx_gain_db": -15`.
  예시 `docs/orders/bubble_blanket_v1.json`.
  **3:4 세로(Dreamina 832x1120, Phase 75)**: 가운데 9:16(630x1120+101)은 우하단 'Dreamina AI' 로고에 걸리므로 **하단 6.5%·좌상단 10%x5% 를 피한 9:16**
  (자동 588x1046+122+0, 또는 주문서 `"crop": "585:1040:85:0"` 로 직접) → 1080x1920. 리포트 `watermark.overlap_pct` 가 네 모서리 모두 0% 여야 한다.
  회전 메타데이터(-90°)만 붙은 세로 영상도 화면 기준 크기로 판정한다. 예시 `docs/orders/winter_gift_vol1_v1.json`(매거진 실사진 + 클립).

## 7. 효과음 믹싱 기준

| 언제 | 소리 | 볼륨 |
|---|---|---|
| 훅 진입(0초) | `pop` | -14 dB (**리빙픽 `focus_short` 만 -6 dB·0 ms** — B4 승인값, #266) |
| 큰 장면 전환(beat 변경) | `whoosh` — **최대 2회, 서로 3초 이상** | -13 dB |
| 가격·숫자 배지 등장 | `ding` — 배지 수만큼(최대 2) | -13 dB |
| CTA 배지 등장 | `pop` | -14 dB |
| 비포 → 애프터 컷 전환 (Phase 24) | `snap` — before→after 마다 | -13 dB |
| 실사진 컷 전환 (Phase 66→72) | `kitchen_snap`(스윽-착 0.18초) — 컷 전환 2번에 1번 (§6-2·6-3) | -13 dB |
| 담요·침구 컷 전환 (Phase 73) | `fabric_soft`(포슥 0.32초, 클릭 없음) — 컷 전환 2번에 1번 | -15 dB |
| 실사용 효과음 `sfx_profile` (Phase 37) | `spray`(칙)·`wipe`(쓱)·`boil`(보글)·`chop`(탁) — 훅 `pop` 과 비포애프터 `snap` 을 이 소리로 바꾸고, 비포애프터 컷이 없으면 시연 씬(beat `solution`/`demo`, 없으면 2번째 씬) 시작에 1회 | -13 dB |

- **매 컷마다 넣지 않는다.** 영상당 최대 6회, 효과음끼리 최소 1.2초 간격.
- 볼륨은 항상 **-14 ~ -12 dB** 로 고정(clamp). (이 `-14 ~ -12 dB` 고정·"-12 dB보다 큰 효과음 금지"는 **컷마다 넣는 효과음** 규칙이고, 리빙픽 0초 훅 팝 1회만 예외다.) 내레이션(A1)을 가리지 않도록 `earshot`(VAD, 음성 구간 감지)으로
  말소리를 찾아 whoosh/pop 을 ±0.3초 안에서 **말소리가 가장 적은 곳**으로 자동 이동.
- 소리 파일 우선순위: `assets/sfx/plink/<kind>.wav`(Phase 240 plinkfx CC0 실음원) → `assets/sfx/<kind>.wav`(직접 넣은 무료 효과음) → numpy 합성음(0원). 되돌리려면 plink 파일만 지운다.
  Phase 240부터 `pop`(0.067초·피크 -5.5 dBFS)·`whoosh`(0.436초·-3.0)·`ding`(0.431초·-2.0)·`snap`(0.071초·-3.0)은 plinkfx v0.3.0(소리 CC0 1.0·엔진 MIT, github.com/maximilianfeix/plinkfx)에서 뽑아 48 kHz stereo 로 맞췄다 — 출처·재현 명령은 `assets/sfx/plink/README.md`.
  `alert_low`(0.2초)와 실사용 4종(`spray`·`wipe`·`boil`·`chop`)·`kitchen_snap`(0.18초)·`fabric_soft`(0.32초)는 그대로 numpy 합성(피크 -3 dBFS, 앞뒤 페이드):
  `studio\.venv\Scripts\python.exe -m studio.pipeline.audio_kit` (없는 것만) / `--force` (다시 만들고 옛 파일은 `assets/_audio_backup/`).
- 코드: `studio/pipeline/sfx.py`, 믹스 `studio/pipeline/ffmpeg.py::final_args`.

## 8. 내레이션 (TTS)

- 기본: **Gemini TTS** (무료 키 `GEMINI_API_KEY`, 목소리 `Kore`) — 밝고 자연스러운 쇼츠 톤.
  - 3.x 모델은 자연어 지시문을 **소리 내어 읽어 버리므로** 오디오 태그 `[bright and cheerful]` 만 붙인다.
  - **한 영상 = 한 모델** (씬마다 모델이 바뀌면 음색이 섞인다).
  - 무료 한도: 모델당 **하루 10회 요청**(`GenerateRequestsPerDayPerProjectPerModel-FreeTier`).
    Phase 24부터 **영상 1편 = 요청 1회**(대본 전체를 한 번에 합성 → 말 사이 쉼에서 씬별로 자름) → 모델당 하루 10편.
    (Phase 23까지는 씬 1개 = 1회라 11씬 영상이 한도 10회를 넘어 chopper_v2 가 edge 로 폴백됐다.)
  - 하루 한도가 끝난 모델은 `studio/state/gemini_quota.json` 에 기록해 재시도 시각까지 건너뛴다. 분당 한도는 잠깐 기다렸다 1회 재시도.
  - 초과·실패 시 **영상 전체를 edge-tts 로 자동 폴백**, 이유는 리포트 `tts.fallback_reason` 에 남는다.
- 폴백/대안: edge-tts `ko-KR-SunHiNeural`, 속도 +15%.
- 문장 사이 무음 0.25초 이하로 정리, 씬 사이 간격 0.15초.
- 코드: `studio/pipeline/gemini_tts.py`, `studio/pipeline/tts.py`. 비교: `tools/ab_tts.py`.
- 경제 채널(`숫자로 읽는 세상`) 기본 성우는 **Edge SunHi `+15%` · `+3Hz` + 경제 앵커 마스터**(`ai_gateway/econ_voice.py`, #267). 속도 배수는 1.0(rate 안에 반영). 리빙픽 제품 쇼츠는 이 값을 쓰지 않는다(소희 유지).

## 9. 대본 · 제목 카피 규칙

**대본**
- 실제 사람이 말하듯 **짧은 구어체**. 한 문장 20자 안팎, 씬당 한두 문장.
- AI 번역투 금지: `~을 통해`, `~측면에서`, `~제공합니다`, `~할 수 있습니다`, `~에 있어서`, `혁신적인`, `다양한 기능`.
  (`studio/guards.py` 가 주문 시 경고)
- 숫자는 아라비아 숫자 + 단위: `5,500원`, `3초`, `2,400개`.
- CTA: **"링크" 금지** → `제품 정보는 설명란과 고정댓글에 있어요` / `설명란·고정댓글에서 확인해 보세요`.

**유튜브 제목**
- 구체적 숫자/혜택 포함 + 클릭 유도형 **후보 3개**를 만든 뒤 **최적 1개** 선택.
  주문서에 `"title_candidates": [..3개..]` 를 넣으면 `guards.pick_title` 이 숫자·단위·혜택어·길이(40자)·금지어로 점수를 매겨 자동 선택.
- 예: `마늘·양파 3초 컷! 원터치 채소 다지기 🧄 #주방꿀템 #살림템`, 해시태그 2개.

## 10. 금지 사항 (전부)

- 화면 텍스트·대본·제목에 **영어 혼입** 금지 (CTA, link, SALE, NEW 등). 이미지 프롬프트는 `no text, no letters` 유지.
- **"링크"** 단어 금지 (CTA 장면에 영어 글자가 그려지는 사고 + 쇼츠 정책상 링크 클릭 불가).
- 의미 없는 **지속 흔들림·무한 줌인·무한 반복 애니메이션** 금지. 모든 모션은 한 번 튀어나오고 멈춘다.
- 자막 영역(y 1290~1450)을 침범하는 오버레이 금지. 오버레이 글자는 훅 1줄 / 배지 1개 / CTA 1개만 동시에.
- 효과음 매 컷 삽입·-12dB보다 큰 효과음 금지.
- I2V 클립 2.5초 이후 구간 사용 금지 (`clip_max_sec`).
- 제품 쇼츠에서 `chain_last_frame` 금지 (컷이 겹쳐 보임, 가드가 자동 false).

## 11. 모션 오버레이 엔진

- 1순위 **Hyperframes** (HTML/CSS + GSAP, `tools/overlay` 의 npm 패키지) → 투명 ProRes 4444 `overlay.mov` → FFmpeg `overlay` 로 영상 위·자막 아래 합성.
- 템플릿: `studio/templates/overlay/product_short/index.html` (이 문서의 색·크기와 동일해야 함).
- 실패(노드/크롬 없음 등) 시 같은 계획을 **ASS 애니메이션**으로 번인하는 폴백 (`studio/pipeline/overlay.py::ass_events`).
- 같은 계획이면 캐시(`output/<kit>/overlay/plan.sha`) 재사용. 1080×1920 16초 렌더 ≈ 25~35초.
- 설치: `cd tools\overlay && npm install` (Node ≥ 22.19, Chrome).

## 12. 주문서 예시 (product_short)

```json
{
  "kit": "veggie_chopper", "genre": "product_fast", "output_name": "chopper_v2",
  "title_candidates": ["마늘·양파 3초 컷! 원터치 채소 다지기 🧄 #주방꿀템 #살림템",
                       "칼질 그만! 줄만 당기면 끝나는 다지기", "주방 필수템 채소 다지기 추천"],
  "hook_text": "양파 다지다 눈물 쏙 빠지죠?",
  "before_after": [{"match": "3초 만에 다져져요"}],
  "narration": "양파 다지다 눈물 쏙 빠지죠? 이거 넣고 줄만 서너 번 당기면 끝입니다. ... 제품 정보는 설명란과 고정댓글에 있어요."
}
```
생략한 키는 `presets/genre_product_fast.json` → `export_viral_30fps.json` 기본값(이 문서의 모든 규칙)이 적용된다.
선택 키: `overlay`, `badges`, `cta_text`, `clip_max_sec`, `tts_engine`(gemini|edge), `sfx`, `sfx_profile`(spray|wipe|boil|chop|none, §7),
`before_after`(물리 작동 씬 목록, §6-1), `real_photo_mode`+`reference_images`(실제 상품 사진, §6-2) — 설명은 `studio/worker.py` 머리말.

## 13. 16:9 통계 롱폼 — 숫자로 읽는 세상 (`stats_longform/`, Phase 27)

쇼츠와 같은 원칙(주문서만으로 제작·영어 혼입 금지·'링크' 금지·번역투 금지·넷플릭스 자막·무한 반복 모션 금지)에
가로형 롱폼 값만 따로 둔다. 주문서 = `stats_longform/episodes/<ep>/episode.json`. 자세한 사용법은 `stats_longform/README.md`.

| 항목 | 값 | 코드 위치 |
|---|---|---|
| 해상도·음량 | 1920×1080 30fps, H.264 + AAC 192k, -14 LUFS | `longform_render.py` |
| 팔레트 | 네이비 `#09122A`·`#111E3F` 바탕 + **골드 `#E8B84A`** 강조 + 경고/악화 **코랄 `#FF6B6B`** (강조색 최대 2개) | `common.py::PAL` |
| 자막 | 맑은 고딕 Bold 54px, 흰색 + 검정 외곽선 5px, 중심 y=968. **한 줄 16자 이내·가급적 한 줄·줄 끝 마침표 없음**, 문장 경계(edge-tts)에 맞춰 배분 | `longform_render.py::time_chunks` (`align.chunk_text/wrap_lines` 재사용) |
| 차트 | 패널 y 80~860 (자막 띠 y≥880 침범 금지), 약 3초 안에 한 번 그려지고 멈춤. 값은 주문서 고정 값만 | `chart_animator.py` · 세로 쇼츠 그래프 컷은 `Manim`(MIT, `studio/tools/graph_cut.py`) |
| 사실 검증 | 대본 숫자는 `allowed_numbers` 밖이면 불합격·재작성. 파생·가정 수치는 근거를 `derived` 에, 가정 그래프는 화면·설명란에 '가정' 표기 | `script_builder.py::validate_chapter` |
| 배경 | FLUX schnell 1920×1088 8~10장, 켄번스 1.00↔1.06 장면당 한 번. 차트 뒤는 흐림+어둡게 | `longform_render.py::stage_bg/grade` |
| 내레이션 | **Edge SunHi `+15%`·`+3Hz`** + 앵커 마스터(`ai_gateway/econ_voice.py`, 기본 `--engine edge`) — `--engine qwen` 이면 소희, 소수는 '영 점 육삼삼'처럼 읽기 변환 | `common.py::tts_text`, `longform_render.py::_tts_batch` |
| BGM | 합성 로파이(드럼·빗소리 없음) 바닥 약 -30 LUFS + 사이드체인 더킹 | `longform_render.py::stage_audio` |
| 썸네일 | 1280×720, 큰 골드 숫자 + 흰 두 줄 + 코랄 태그 | `longform_render.py::stage_thumb` |
| CTA | 엔딩 카드 '구독하고 다음 숫자 보기' + '통계 원문 출처는 설명란과 고정댓글에 있어요' | `_end_frame` |

## 14. 통계 롱폼 → 9:16 유입 쇼츠 (`stats_longform/shorts_render.py`, Phase 28)

롱폼 렌더(`longform_render.py`)의 마지막 단계 `shorts` 로 **매번 함께** 만든다 (실패해도 본편은 그대로).
주문서 = `episode.json` 의 `"shorts"` 블록. 없으면 본편 `script.json` 에서 숫자가 많은 차트/숫자 카드 장면 3개 + CTA 장면을 자동 선택.

| 항목 | 값 | 코드 위치 |
|---|---|---|
| 해상도·길이·음량 | 1080×1920 30fps, **30~45초**(밖이면 경고·검증 실패), AAC 192k, -14 LUFS | `shorts_render.py::verify` |
| 상단 25% (y 0~480) | `숫자로 읽는 세상` + 출처 배지(`출처 · 국가데이터처`, 네이비 알약 + 골드 테두리) + **훅 2줄** 104px 900, 숫자는 골드(`hook_colors` 로 코랄 지정). 0초에 한 번 튀어나오고 고정 | `top_layer` |
| 중앙 50% (y 480~1440) | 세로 차트 카드 `versus`(막대 2개 + 배수 배지) · `donut` · `waffle` · `stat`. 막대·배지는 **내레이션 문장 시작(큐)** 에 맞춰 등장 (`badge_cue`·`rest_cue`). 그 밖의 본편 차트는 16:9 패널만 잘라 리프레임 | `VDRAW`, `reframe_layer` |
| 하단 25% (y 1440~1920) | 자막 78px, **한 줄 12자**·가급적 한 줄·마침표 없음·초당 12자 이하, 숫자 골드, 중심 y=1565 | `sub_layer`, `plan` |
| CTA | **마지막 3초** `풀영상은 관련 동영상 👇` (흰 알약 + 검정 글자, 👇 두 번만 콕콕), y=1765. '링크' 금지 | `cta_layer` |
| 배경 | 본편 FLUX 배경 가운데를 9:16 으로 잘라 흐림+어둡게, 줌 1.00↔1.05 한 번 | `vbg`, `kenburns_v` |
| 내레이션 | edge-tts `ko-KR-InJoonNeural` **+12%** (본편과 같은 목소리, 조금 빠르게) | `tts` |
| BGM·효과음 | 본편 로파이 BGM 구간 + 사이드체인 더킹. 효과음: 훅 `pop` · 배지 `ding` · 큰 전환 `whoosh` 1회 · CTA `pop`, 최대 6회·1.2초 간격·-14~-12 dB, whoosh 는 earshot VAD 로 말소리 피함 | `sfx_events`, `mix` |
| 검사 | 대본·훅·화면 글자 숫자는 `allowed_numbers` 안, 영어·'링크'·번역투 금지 (훅에 `vs` 대신 `오를 때`·`대`) | `validate` |
| 산출물 | `rendered/<prefix>_shorts.mp4` · `_shorts_meta.txt`(제목·설명·해시태그·본편 '관련 동영상' 연결 안내) · `_shorts.srt` | `publish`, `write_meta` |
| 그래프 컷 (`Manim`, MIT) | `issue_short` 주문서 `graph_cut` 블록 하나로 **1080×1920 · 2.9초(≤3.0)** 세로 그래프 컷을 그려 지정한 컷(beat)의 **배경 영상**으로 깔아요. 값은 주문서 고정 값(`prev`·`close`)에서 계산하고, 계산·반올림이 선언값과 어긋나면 렌더 전에 멈춰요. 그 컷에서는 카드·훅을 빼고 채널명·출처 배지와 자막만 얹어요(자막 띠 y≥1500은 컷이 비워 둠). Manim 미설치·렌더 실패·숫자 불일치는 **기존 카드로 폴백**(렌더 중단 없음) | `studio/tools/graph_cut.py`, `stats_longform/graph_cut_insert.py` |

## 15. 1분 경제학 카툰 쇼츠 — 숫자로 읽는 세상 (`econ_cartoon/`, Phase 32)

주문서 `econ_cartoon/episodes/<id>.json` 1개 → `econ_cartoon/render.py --ep <id>` → `rendered/<prefix>_preview.png · _final.mp4 · _meta.txt · _report.json`.
`--preview-only` 는 씬 1(훅) 합성 PNG 만 먼저 뽑는다(선검수). 점검: `econ_cartoon/selftest.py`.
`--variant v2` 는 시험 빌드: `<prefix>_v2_test.mp4 · _v2_report.json · _v2_preview.png` (meta 없음 → 업로더 대상 아님).

| 항목 | 값 | 코드 위치 |
|---|---|---|
| 화면 | 1080×1920 30fps, 배경 다크 네이비 `#0B1220`, 제목 y≈250 · 그림 y 450~1290 · 자막 그 아래 | `W,H,BG,TITLE_Y,ART` |
| 색 | 상승 `#FF5A5F` · 하락 `#3D8FEF` (한국식 빨강↑/파랑↓, 어두운 배경 색각 검증 통과) · 보합 회색 · 시그니처 강조 골드 `#FFC857` | `PAL` |
| 그림 | FLUX.1 schnell, 2D 에디토리얼 웹툰체·따뜻한 색. **프롬프트에 글자·숫자 금지**, OCR 로 글자 잡히면 시드 바꿔 재생성 | `flux`, `lint` |
| 씬 type | `hook_contrast`(사선 2분할 + 수치 알약) · `cartoon`(위아래 가장자리를 배경에 녹인 1컷 + 말풍선/라벨) · `chart`(matplotlib 가로 막대, 값은 막대 끝/0선 오른쪽) · `signature`(흐린 그림 위 한 줄 코멘트 + 출처) | `compose`, `make_chart` |
| 내레이션 | 기본 **Edge SunHi `+15%`·`+3Hz`** + 앵커 마스터(주문서 `voice`/`rate`/`pitch` 가 없을 때). 기존 볼린저 시리즈는 주문서에 인준이 명시돼 있어 그대로(`InJoonNeural` `+8%`), 문장별 합성 → 씬 길이는 말 길이 + 여운, 목표 48~55초에 못 미치면 여운을 고르게 늘림 | `tts`, `plan` |
| 자막 | 맑은 고딕 Bold 78px 흰색 + 검정 외곽선 6, `MarginV 420`, 한 줄 12자·2줄 이내·줄 끝 마침표/쉼표 없음, faster-whisper 단어 시각에 맞춤 | `SUB`, `subtitles` |
| 전환·모션 | `xfade=fade` 0.25초, 그림 씬 zoompan 1.00→1.045 (차트 1.015). 말풍선·라벨은 씬 시작 0.35초에 0.12초 페이드로 '톡' 등장 | `XF`, `POP_AT`, `scene_clip` |
| 그려지는 차트 (Phase 37) | 지표 차트는 matplotlib 프레임 누적(30fps, 약 4.75초 = 대기 0.3 + 그리기 4.0 + 여운): 주가선·밴드·보조지표가 왼쪽→오른쪽으로 그려지고(펜 끝 흰 점), 신호 표시(X·O·박스·라벨)는 그 날까지 그려지는 순간 0→120%→100% 로 톡, 선 끝 이름은 다 그린 뒤 페이드인. 제목·70/30 기준선은 처음부터. 끄려면 `"chart": {"animate": false}` | `animate_chart`, `ANIM` |
| 소리 (Phase 37) | 내레이션 + BGM `assets/bgm/calm_econ_loop.wav`(72BPM 잔잔한 코드 루프, 주문서 `"bgm"` 으로 교체 가능 — YuE2 Studio 등으로 만든 wav 를 같은 이름으로 덮어써도 자동 교체) **말할 때 내레이션 대비 13.5%**, 쉬는 틈 +3dB 덕킹, 앞 1초·뒤 1.8초 페이드 + 효과음: 씬 전환 `whoosh` -13 · 말풍선/라벨 `pop` -14 · 차트 진짜 신호 O `ding` -12 · 가짜 신호 X `alert_low` -13 (서로 0.3초 이상) → numpy 믹스 피크 -1 dBFS 이하 → -14 LUFS, 리미터 -1.5 dB. 리포트 `audio.final.clipping`·`chart_anim` 으로 확인 | `sfx_plan`, `mix_audio`, `audio_check`, `chart_anim_check` |

| 9:16 풀스크린 (Phase 38) | 주문서 `"layout": "fullbleed"`(새 기본, 기존 주문서는 `"classic"` 고정). FLUX 세로 768×1344 → 1080×1920 꽉 (위아래 검은 띠 없음). 제목 자리 위 그라데이션(y 0~640, 85%→0)·자막 자리 아래 그라데이션(y 1000~1920, 0→88%)만 깔아 그림은 꽉, 글자는 또렷 | `layout`, `fb_shade`, `FB_TOP/FB_BOT` |
| 여러 컷·웹툰 분할 (Phase 38) | cartoon 씬 `"cuts": [...]` 1~4개 → 50초에 8~10컷(4~5초마다). 컷 = `{"prompt","seed","focus_y"}`(세로 풀스크린) 또는 `{"split": [위칸, 아래칸]}`(사선 흰 테두리 웹툰 2컷: 위 = 전체 상황, 아래 = 캐릭터 클로즈업/결과, 칸 그림 1152×1024). 컷 수 = 문장 수면 문장 시작 직전에 하드 컷, 아니면 고르게(1.2초 미만 금지). 컷 전환 whoosh -17 dB, 컷마다 줌인/줌아웃 교대(6%). **한 컷의 강조(말풍선·라벨)는 2개 이하** — 소품·배경·표정은 풍부하게, 크게 띄우는 건 핵심 수치·결론 1~2개. 말풍선·라벨 xy 는 두 레이아웃 모두 ART(450~1290) 기준. 분할 위칸 프롬프트엔 "인물은 아래쪽 절반" 문구가 자동으로 붙는다(얼굴이 제목에 가리지 않게) | `cuts_of`, `split_panels`, `cut_times`, `SPLIT_TOP_HINT` |
| 세로 차트 (Phase 38) | 풀스크린 차트 씬: 차트 y 260~1600 (위 패널 300~1020 · 아래 패널 1060~1380), 제목 y≈140, 자막은 차트 아래 여백(MarginV 330). 콜아웃 글자 1.5배·표시 1.8배, 핵심 신호(진짜 반등·상단 돌파·진짜 돌파) 라벨은 골드 테두리 배지 | `chart_fig`, `FB_CHART` |
| 시험 시안 | `--variant <이름>` 이면 컷마다 가운데 프레임을 뽑아 `<prefix>_<이름>_test.png` 한 장으로 올린다 (밀도·가독성 확인) | `contact_sheet` |

- 온도계는 "thermometer" 라고 쓰면 FLUX 가 눈금 숫자를 그린다(OCR 통과해도). 풀스크린 주문서에선 "completely smooth unmarked clear glass tube with a round bulb" 로 쓴다.

**지표 특강 확장 (Phase 33, `bollinger_rsi_01`)**
- 비유는 일상 사물·생활 공간으로: 볼린저밴드 = 늘어나는 고무줄 울타리, RSI = 심리 온도계 + 가게 앞 줄. 온도계·가게는 FLUX 가 눈금 숫자·간판을 그리기 쉬우니 "plain blank tube", "blank walls" 로 막고 후보 여러 장 중 글자 없는 컷을 고른다.
- 차트 `"chart": {"kind": "bollinger_rsi"}`: 바탕 `#0F172A`, 위 = 주가 + 볼린저밴드(20, 2)(선 이름은 선 끝에 직접), 아래 = RSI(14) + 70 과열(빨강)/30 침체(파랑) 점선. 이중 축 금지, 가짜 신호 X(하단 터치·RSI 높음) / 진짜 반등 O(하단 + RSI 30 아래, 골드). 예시 데이터는 가상이며 설명란에 밝힌다. (`make_bb_chart`)
- `"terms": {"RSI": "알에스아이", "MACD": "맥디"}`: 자막엔 지표 이름 그대로, 음성만 한글 발음. 그 외 대본 영어 혼입은 계속 금지. (`say`, `lint`)
- `"footer_note"`: 자막 아래(y≈1560) 고정 안내 — 투자 지표 영상 마지막 씬엔 "※ 투자 권유가 아닌 지표 공부 콘텐츠입니다" 필수.

**지표 특강 2탄 (Phase 34, `bollinger_macd_02`)**
- 비유: 볼린저 스퀴즈 = 좁아진 고무줄 울타리 안에 꽉 눌린 용수철, MACD = 방향 나침반 + 초록불(골든크로스). 캐릭터는 1탄과 같은 안경·겨자색 후드 투자자로 시리즈 통일. 캐릭터와 사물이 한 몸으로 붙어 나오면 프롬프트에 "on the left side … / on the right side, well apart" 로 자리를 나눈다. 나침반은 "plain blank face" 로 눈금 글자를 막는다.
- 차트 `"chart": {"kind": "bollinger_macd"}`: 바탕 `#0F172A`, 위 = 주가 + 볼린저밴드(20, 2) + 골드 점선 `스퀴즈 구간` 박스 + `상단 돌파`(빨강), 아래 = MACD(12, 26, 9) 흰 실선 · 시그널 골드 점선 · 0선 히스토그램(양수 빨강/음수 파랑) + `골든크로스` 골드 동그라미 · `0선 위로`. 가상 데이터는 "돌파 직전 0선 아래 골든크로스 → 데드크로스 없이 돌파 → 곧 양전환, 스퀴즈 폭 < 앞 구간 45%" 를 만족하는 첫 시드. (`make_bb_macd_chart`, `squeeze_series`)
- 숫자 회차("3탄")는 음성이 엉뚱하게 읽지 않도록 `terms` 에 `"3탄": "삼탄"` 처럼 적는다.

**지표 특강 3탄 · 3부작 완결 (Phase 36, `bollinger_volume_03`)**
- 비유: 가짜 돌파 = 고무줄 울타리 밖으로 혼자 나갔다가 끌려 돌아옴, 거래량 = 문 열고 우르르 함께 달려 나가는 사람 무리. 마무리 = 위치(볼린저)·심리(RSI)·방향(MACD)·힘(거래량) 4장 카드.
- 카드·타일 소품은 "playing cards" 로 쓰면 FLUX 가 K·A 같은 모서리 글자를 그리고 OCR 도 놓친다 — "plain picture tiles with no corner markings" 로 쓰고 합성 컷을 눈으로 확인한다.
- 차트 `"chart": {"kind": "bollinger_volume"}`: 바탕 `#0F172A`, 위 = 주가 + 볼린저밴드(20, 2) + `가짜 돌파` 파랑 X(상단 0.8~3% 살짝 넘고 중심선 아래로) · `진짜 돌파` 골드 O, 아래 = 거래량 막대(평소 회청색) + 직전 20일 평균 흰 점선, 가짜 구간 `평균 이하(조용)` 파랑 · 돌파 날 `거래량 2.5배 폭발` 골드 · 뒤 3일 빨강. (`make_bb_volume_chart`, `breakout_series`)

**AI 슬롭 금지 5원칙** (`lint` 가 막는다): 제목 위 작은 영어 대문자 라벨 금지 · 제목 한 단어만 기울임 금지 · 섹션마다 1·2·3 번호 배지 금지 · 모든 내용을 같은 네모 카드에 넣기 금지 · 버튼·배지·자막 끝 화살표(`→`,`↗`) 금지.

## 16. 쇼츠 스토리 'AI 티' 빼기 5원칙 (Phase 42)

상세·예시: **`docs/SCRIPT_HUMANIZER_RULES.md`**. 검수기 `ai_gateway/anti_ai_check.py` (`POST /v1/script/check`).
1. **첫 3초 훅** — "요즘 ~하시죠?" 인사 금지. 숫자나 생활 장면으로 바로 시작 (3초 안 컷 전환 권장).
2. **7~12자 입말** — "~할 수 있습니다", "결론적으로", "다양한" 등 번역투·설명서 말투 금지. 한 호흡 단문.
3. **생활 비유 1개만** — "거대한 파도", "톱니바퀴" 금지. 집·지갑·은행·고무줄·주방 비유 1개를 끝까지.
4. **단점·예외 1개** — "첫째, 둘째, 셋째" 나열 대신 아쉬운 점 1개나 가짜 신호 주의점.
5. **시그니처 한 줄 마무리** — "구독과 좋아요", "현명한 소비 하세요" 금지. 채널 시그니처로 끝낸다.

대본 생성(`router` 의 `script_hook`, gemma4:12b / qwen3.5:9b)은 시스템 지시문에 5원칙이 자동으로 들어가고 결과를 바로 검수한다.


### 6-4. 제품 쇼츠 고정 틀 (작업 지시서 #76)
- 실사 사진 + Ken Burns + 0.9~1.7초 컷 / I2V 금지(`no_i2v`).
- 상단 둥근 배지: `BEFORE · 상황`(회색), `AFTER · 결과`(노랑), 핵심 스펙 1개(흰색, 훅 이후). 하단 굵은 한글 자막(TTS 동기).
- 마지막 3초: `BEFORE vs AFTER` 상하 분할 컷(위 BEFORE·아래 AFTER, 흰 구분선+VS).

## 가격대 표기 (short_27~)
- 커버 제목·음성·자막에는 `59,900원` 대신 `N만 원대`/`N천 원대` 범위만 쓴다(`sm/engines/price_range.py`, QA 게이트가 차단).
- 정확한 가격은 `meta.txt`(설명란·고정댓글, `(확인일 기준 ○○원)`)와 리틀리 배지에만 둔다.
- 기발행 영상 품절·가격변동은 영상 삭제 없이 `sm youtube-audit --src 스냅샷.json` 이 만든 패치안(제목 `[품절]` 접두·고정댓글·리틀리 `[NN번]` 대체 링크·확인일 가격 갱신)을 1탭 컨펌 후 반영한다.
