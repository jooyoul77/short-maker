# SFX + 전환 레고 규격 v1

SFX 20종은 `assets/sfx_lego/`(`catalog.json`)에 있다. 전부 `tools/sfx_lego_build.py`가 numpy로 합성한 파일이다. 외부 음원은 0개이고 라이선스는 CC0 상당이다. 모든 파일은 mono 44.1kHz이고 피크는 -3 dBFS다.
다시 만들 때는 `python tools/sfx_lego_build.py`, 데모는 `python tools/sfx_lego_demo.py`를 쓴다.

## 1. SFX 20종
| 카테고리 | id (한글) |
|---|---|
| 충격/임팩트 | impact_boom(둥) · impact_thud(탁) · impact_deep_bass(딥베이스) · impact_slam(쾅) · impact_sub_drop(서브 드롭) |
| 데이터/차트 | data_count_tick(카운트 틱) · data_ding(띠링) · data_pop(팝) · data_typing(타자) · data_warn_beep(경고 비프) |
| 전환/움직임 | trans_whoosh(우쉬) · trans_glitch(글리치) · trans_slide(슬라이드) · trans_shutter(셔터) · trans_swoosh_up(상승 스우시) |
| 긴장/서스펜스 | susp_clock_tick(시계 째깍) · susp_low_drone(저음 드론) · susp_riser(라이저) · susp_heartbeat(심장박동) · susp_stinger(스팅어) |

## 2. 컷 전환 5종 (ffmpeg xfade, 기본 0.5초)
| 전환 | xfade | 기본 SFX | SFX 시작(전환 시작 기준) |
|---|---|---|---|
| 하드 컷 | (없음, concat) | impact_thud / impact_boom | 0.0초 (컷 프레임에 정확히 맞춘다) |
| 좌우 와이프 | wipeleft | trans_whoosh / trans_slide | -0.1초 |
| 스포트라이트 줌 | circleopen | trans_shutter / trans_swoosh_up | -0.1초 |
| 페이드 쓰루 | fade | trans_swoosh_up / susp_low_drone | -0.2초 |
| 스플릿 대결 | vertopen | impact_slam / trans_glitch | 0.0초 |

허용 오차는 ±0.1초다. SFX는 전환보다 먼저 시작해야 하고, 늦게 시작하면 안 된다.

## 3. 3층 레고 × 3종 템플릿
층은 배경층, ECharts/데이터층, SFX/전환층 순서다. 아래 표는 템플릿마다 각 층에 무엇을 쓰는지 정한다.

| | 속보 | 다큐 | 리빙픽 |
|---|---|---|---|
| 배경층 | 어두운 남색 + 붉은 띠 | 사진/B-roll + 어두운 비네트 | 밝은 생활 사진 + 크림 톤 |
| 데이터층 | 1포인트 막대/숫자 카운트업 | 라인 차트 1개 + 주석 | 가격 비교 카드(2~3개) |
| 오프닝 | 하드 컷 + impact_boom + data_warn_beep | 페이드 쓰루 + susp_low_drone | 하드 컷 + data_pop |
| 숫자 등장 | data_count_tick 반복 → impact_thud(착지 ±0.1) | data_ding | data_pop |
| 컷 전환 | 좌우 와이프 + whoosh, 스플릿 대결 + slam | 스포트라이트 줌 + shutter, 페이드 쓰루 | 좌우 와이프 + slide |
| 결론/CTA | impact_slam | susp_riser → impact_deep_bass | data_ding |

데이터층은 컷당 포인트 1개만 둔다(`STANDARDS.md`). ECharts는 `type`, `data`, `highlight` 3개 키만 쓴다.

## 4. 자동 오디오 덕킹 프리셋 (`assets/sfx_lego/ducking.json`, `lego_duck_v1`)
- BGM은 평소 -18 dB다. SFX가 나오면 sidechain으로 -24 dB 근처까지 내린다(threshold 0.03, ratio 6, attack 5ms, release 250ms).
- SFX 피크는 `alimiter=limit=0.84`(약 -1.5 dB)로 보호한다. BGM이 SFX를 먹지 않게, BGM만 압축한다.
- ffmpeg 필터:
  `[bgm]volume=-18dB[b];[sfx]asplit[sc][sx];[b][sc]sidechaincompress=threshold=0.03:ratio=6:attack=5:release=250[bd];[bd][sx]amix=inputs=2:normalize=0,alimiter=limit=0.84`

## 5. 검증
`D:\shorts_preview\sfx_lego_demo.mp4`는 10초이며 전환 4개와 SFX 5종(boom·whoosh·shutter·ding·glitch)을 넣었다. 측정값은 max -1.3 dB, mean -22 dB다.
