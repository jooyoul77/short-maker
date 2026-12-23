# 조립 경계 재발 방지 1장 점검표 (2026-12-23)

대상: `OpenMontage(Remotion)` + `PCM WAV 48kHz` + `qa_contract.json`. 코드 수정 없음, 문서만.
`zoompan`·중간 MP3 를 없애도 남는 함정 TOP 5. 각 항목은 1줄 예방법과 코드 게이트 검증법으로 구성한다.

## TOP 5 한눈에

| # | 함정 | 1줄 예방 | 코드 게이트(ffprobe/ffmpeg) |
|---|------|----------|------------------------------|
| 1 | Chromium subpixel·폰트 흔들림 | 이동·확대는 정수 px 또는 `translate3d`+`will-change`로 레이어 고정, 폰트는 `staticFile`로 로드해 `delayRender` 후 렌더, 자막 위치는 소수점 금지 | 연속 프레임 자막 영역 bbox 차이(`ssim`/`blend=difference`)가 정지 구간에서 0 |
| 2 | 최종 인코딩 limiter·true-peak 클리핑 | 믹스는 -16 LUFS 목표, true-peak 상한 -1.5 dBTP 에서 limiter 1회만. AAC 는 인코딩 뒤 피크가 올라가므로 여유를 둔다. 중간 포맷은 끝까지 WAV 48k/24bit(또는 float) | 최종 mp4 에서 `ebur128=peak=true` 로 LUFS·TP 측정, `astats` 로 `Number of samples at peak` 확인 |
| 3 | VFR·실사 클립 fps 충돌 | 실사 입력은 투입 전에 `-vf fps=30 -vsync cfr`(정수 fps)로 CFR 정규화, 컴포지션 fps 와 동일하게 | `ffprobe` 의 `r_frame_rate == avg_frame_rate == 컴포지션 fps` |
| 4 | 장편 10분 렌더 타임아웃·메모리 누수 | 구간(챕터) 단위로 나눠 렌더하고 concat. `--concurrency` 제한, `delayRender` 타임아웃 명시, 이미지·영상은 `<Img>`·`<OffthreadVideo>` 사용 | 구간별 렌더 후 프레임 수·길이 합 검증, 렌더 RSS 상한 감시·초과 시 해당 구간만 재시도 |
| 5 | 합리적 `qa_contract.json` 범위 | 차단(block)과 경고(warn)를 분리, 측정오차 허용폭을 둔다 | 아래 제안표 참조 |

## 1) Chromium CSS transform subpixel·폰트 렌더링 흔들림
- 원인: 소수점 translate/scale 은 프레임마다 래스터 위치가 달라져 글자 가장자리가 떤다. 폰트가 늦게 로드되면 일부 프레임이 대체 폰트로 렌더된다.
- 예방(1줄): 정지 자막은 transform 없이 정수 좌표, 움직이는 요소는 `translate3d` 로 GPU 레이어화하고 폰트는 `delayRender` 로 로드를 보장한다.
- 게이트: 자막 고정 구간에서 인접 프레임 차분(`ffmpeg -vf "tblend=all_mode=difference,crop=자막영역"`)의 평균이 임계 이하. 폰트 대체는 렌더 로그의 font fallback 경고 0건.

## 2) Web Audio/AAC 최종 인코딩의 limiter·true-peak 클리핑
- 원인: 샘플 피크가 0 dBFS 아래여도 AAC 인코딩 중 인터샘플 피크로 클리핑한다. 브라우저 오디오 믹스(Remotion `<Audio>` 여러 개 합산)는 합산 시 1.0 을 넘을 수 있다.
- 예방(1줄): 트랙별 볼륨을 낮춰 합산 헤드룸을 확보하고, 마스터에서 true-peak limiter 를 한 번만 건다. 효과음·BGM 은 덕킹한다.
- 게이트: 최종 mp4 오디오를 `ffmpeg -i out.mp4 -af ebur128=peak=true -f null -` 로 측정해 TP 와 LUFS 를 확인한다. `astats` 로 클리핑 샘플 수를 센다. 이 게이트는 WAV 가 아닌 최종 mp4 에서 측정해야 AAC 이후 피크를 잡는다.

## 3) VFR 입력·실사 클립 혼입 시 fps 충돌
- 원인: 휴대폰 실사 클립은 VFR 이다. Remotion 은 컴포지션 fps 로 프레임을 샘플링하므로 VFR 에서 프레임이 중복·누락되고, 영상과 오디오 길이가 어긋난다.
- 예방(1줄): 투입 단계에서 CFR 로 재인코딩하고 오디오는 48k 로 리샘플한다. 29.97 같은 분수 fps 는 쓰지 않고 30 으로 통일한다.
- 게이트: 입력 클립 전수 `ffprobe -show_streams` 로 `r_frame_rate` 와 `avg_frame_rate` 가 같고 정수일 것. 최종 mp4 의 `|영상 길이 - 오디오 길이|` 가 한 프레임(33ms) 이하.

## 4) Remotion 렌더 타임아웃·메모리 누수 (10분 다큐 기준)
- 원인: 10분 × 30fps = 18,000 프레임. 프레임이 많고 큰 이미지·영상이 반복 디코딩되면 Chromium 메모리가 누적되고, `delayRender` 기본 타임아웃(30초)에 걸려 실패한다.
- 예방(1줄): 60~90초 챕터로 쪼개 렌더 후 `-c copy` 로 이어 붙인다. 이때 챕터 경계는 키프레임·CFR·동일 코덱 설정이어야 한다. 큰 사진은 사전 리사이즈한다.
- 게이트: 챕터별 프레임 수 = 길이 × fps 일치, 합산 길이 = 오디오 길이 ± 33ms. 렌더 프로세스 RSS 가 상한(예: 6GB)을 넘으면 중단하고 해당 챕터만 재시도(최대 2회). 이어 붙인 경계에서 오디오 클릭이 없는지 `astats` 로 경계 ±20ms 구간 피크 확인.

## 5) 과잉 차단 없는 `qa_contract.json` 수치 범위 제안
원칙: 눈·귀로 문제가 되는 것만 `block`, 나머지는 `warn`. 측정 오차는 허용폭에 반영한다. 아래 수치는 제안값이며, 기존 `quality_gate` 값(`docs/CLAUDE_DETAIL.md`)이 있으면 그쪽이 우선이고 이 표는 신규 항목에만 적용한다.

| 항목 | warn | block | 비고 |
|------|------|-------|------|
| 통합 음량 LUFS | -16 ± 2 | -16 ± 4 밖 | 쇼츠/장편 공통 |
| true-peak dBTP | > -1.5 | > -0.5 | AAC 후 측정 |
| 클리핑 샘플 수 | > 0 | > 10 | `astats` |
| 오디오 샘플레이트 | - | 48000 아님 | 최종 mp4 |
| 영상·오디오 길이차 | > 33ms | > 100ms | 한 프레임 = 33ms |
| fps | - | CFR 아님 또는 컴포지션 fps 불일치 | 정수 fps만 |
| 정지 구간 자막 흔들림(프레임 차분) | 평균 > 0.5% | > 2% | 자막 bbox 기준 |
| 무음 길이(중간) | > 0.8초 | > 2초 | 의도된 정적은 `allow_silence` 구간 표기 |
| 챕터 경계 오디오 피크 점프 | > -6 dBFS | > -1 dBFS | 클릭 감지 |
| 렌더 RSS | > 4GB | > 6GB | 초과 시 재시도 |
| 누락 프레임·중복 프레임 | > 0 | > 0.5% | `mpdecimate` 등 |

운영 규칙:
1. `block` 은 해당 항목이 실제 시청 결함일 때만 둔다. 확신이 없으면 `warn` 으로 시작하고 2주 데이터를 본 뒤 승격한다.
2. 항목마다 `allow` 예외(의도된 무음·의도된 흔들림 연출)를 컷 단위로 선언할 수 있게 한다.
3. 측정 도구 버전·옵션을 계약에 기록해 환경 차이로 인한 오탐을 피한다.

## 렌더 직전 30초 점검 (체크리스트)
- [ ] 입력 실사 클립 전부 CFR·정수 fps 로 정규화했다
- [ ] 폰트는 로컬 파일로 로드하고 `delayRender` 로 보장했다
- [ ] 자막·고정 요소에 소수점 transform 이 없다
- [ ] 마스터 limiter 1회, TP 상한 -1.5 dBTP, 중간 포맷은 WAV 48k
- [ ] 10분 이상은 챕터 분할 렌더, 동시성 제한
- [ ] 최종 mp4 에서 LUFS·TP·길이차·fps 를 측정해 `qa_contract.json` 과 대조했다

## 한계
- 위 수치는 일반 기준과 이 저장소 규칙을 바탕으로 한 제안이다. 레포에 `qa_contract.json` 이 아직 없어 실제 렌더로 검증하지 못했다. 도입 시 첫 3편은 전부 `warn` 으로 돌려 실측 분포를 보고 `block` 값을 확정하는 것을 권한다.
