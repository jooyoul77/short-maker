# 앵커 튜닝 중간 도구 #252 보고

## 7항목
- 도구 실행 방법: 슬라이더 UI `studio\.venv\Scripts\python.exe -m studio.anchor_tuner.app` → http://127.0.0.1:8781 / 명령줄 `python -m studio.anchor_tuner.cli --config studio/anchor_tuner/configs/anchor_tuning_config.json --set eye_size=1.05 --preview --eyes --gates --verify-reload`
- 설정 파일 예시: `studio/anchor_tuner/configs/anchor_tuning_config.json`(#185 기준 실제본, name=`anchor_tuning_v1_base185`, locked=false), `anchor_tuning_config.example.json`
- 12초 미리보기 파일명: `anchor_tuning_preview_12s.mp4` (work/anchor_tuner/out, Drive 사본)
- 눈 클로즈업 3프레임 파일명: `anchor_tuner_eye_open.png`·`anchor_tuner_eye_half.png`·`anchor_tuner_eye_closed.png`·`anchor_tuner_eye_strip_3.png` (미리보기 mp4 의 실제 프레임 {'open': 0, 'half': 47, 'closed': 50}, 크롭 x450~670·y550~620, 2배 lanczos)
- 연동 가능한 도구와 변환 안 되는 항목: 메타휴먼(`metahuman_face.json`) ← 얼굴 8개 모두 전달(direct 6·approx 2: 코 높이·얼굴 너비; 머리 스타일은 이름만), 입 높이·움직임 전부 unsupported. LivePortrait/MuseTalk(`liveportrait_musetalk_motion.json`) ← 움직임 5개 매핑, 얼굴 형태 8개·입 모양·제스처는 두 엔진 모두 unsupported(MuseTalk=립싱크 전용, LivePortrait=아이덴티티 고정). 실제 엔진에 넣어 본 적은 없음(확인 필요).
- 호출 수: 17회(상한 18)
- 추천: 조정 후 재테스트 — 근거는 아래(눈 감은 프레임의 눈꺼풀이 평평한 피부색, mp4 기준 MAD 1.59>1.0, UI 브라우저 육안 미확인). 최종 판정은 주열님.

## §6 게이트 실측
| 게이트 | 값 | 판정 |
|---|---|---|
| ① 기본값 재현성(모두 기본+움직임 끔) | SSIM 1.0, 픽셀 완전 동일=True | 통과(≥0.999) |
| ② 설정 재현성(저장→불러오기→재렌더, 8프레임) | SSIM 최소 1.0 / 평균 1.0, 설정 동일=True | 통과(≥0.999) |
| ③ 얼굴 동일성(저장본, 0초 프레임, 얼굴 bbox 크롭) | 원시 프레임: SSIM 1.0, bbox 0.00%, 눈·입 밖 MAD 0.0. 인코딩된 mp4: SSIM 0.9815, MAD 1.59 | SSIM·bbox 통과, **mp4 MAD 1.59 는 ≤1.0 미달**(원시 0.0 이라 h264 crf18+yuv420p 손실로 추정, 확인 필요) |
| ③ 참고: 값을 건드린 표본(eye 1.08·입 1.05·얼굴폭 1.02·피부 +1·눈간격 2·코 2) | SSIM raw 0.9695 / mp4 0.9535, bbox 1.96%, MAD raw 3.61 / mp4 4.22 | SSIM·bbox 통과, MAD 미달(피부색·얼굴폭이 눈·입 밖을 바꾸므로 당연). bbox 는 변위장 1차 근사 |
| ④ 눈 감은 프레임 홍채색 픽셀 | 좌 0 / 우 0 (뜬 프레임 참고값 207/180 — 측정이 작동함) | 통과. 속눈썹 선 띠(±4px)는 제외하고 센 값 |
| ⑤ 손가락 | 해당 없음(손 에셋 없음) | 해당 없음 |
| ⑥ ffprobe | video h264 1080x1920 25/1 12.000000s / audio aac 24000Hz 1ch 12.000000s | 통과(오디오는 원본 mp3 가 24kHz 모노라 그대로 aac 192k 로 담김) |

체크리스트(육안, 눈 3프레임 확인): 무서운 눈 **통과**(단, 감은 눈꺼풀이 주변보다 약간 밝고 평평해 '스티커' 느낌 — 주열님 판단 필요) / 겹친 눈동자 **통과** / 이상한 손가락 **해당 없음**.

## §5 자동 배치(타임라인 auto)
| 초 | 종류 | 값 | 이유 |
|---|---|---|---|
| 0.35 | nod | light | 강세 후보 0.5초(RMS 0.207, 상위15% 기준 0.154) |
| 0.402 | gaze | front | 문장 시작 |
| 1.725 | pupil | fixed | 쉼 1.73~2.20초 눈동자 고정 |
| 1.805 | blink | pause | 쉼 구간 깜빡임(쉼 우선, 쉼 1.73~2.20) |
| 2.198 | gaze | graph | 그래프 설명 문장 |
| 2.55 | nod | light | 강세 후보 2.7초(RMS 0.185, 상위15% 기준 0.154) |
| 4.108 | pupil | fixed | 쉼 4.11~4.80초 눈동자 고정 |
| 4.188 | blink | pause | 쉼 구간 깜빡임(쉼 우선, 쉼 4.11~4.80) |
| 4.799 | gaze | front | 문장 시작 |
| 5.25 | nod | light | 강세 후보 5.4초(RMS 0.208, 상위15% 기준 0.154) |
| 6.0 | blink | interval | 주기 4.0초 |
| 7.362 | pupil | fixed | 쉼 7.36~8.05초 눈동자 고정 |
| 7.442 | blink | pause | 쉼 구간 깜빡임(쉼 우선, 쉼 7.36~8.05) |
| 8.05 | gaze | front | 문장 시작 |
| 10.0 | blink | interval | 주기 4.0초 |
| 10.604 | gaze | front | 마지막 문장 끝 → 정면 복귀 |
| 10.604 | pupil | fixed | 쉼 10.60~11.05초 눈동자 고정 |
| 10.604 | note | blink_skipped | 쉼이 짧아 깜빡임이 쉼 안에 안 끝남 → 생략(클립 끝 정면 유지) |

그래프 컷·자막·손 이미지는 이번 미리보기에 쓰지 않음: 얼굴·움직임 판정용이라 앵커 단독 12초로 가야 눈을 볼 수 있다(화면이 바뀌면 눈이 안 보임).
gesture 는 기본 enabled=false 라 요청 이벤트 없음. 켜면 `gesture_asset_missing` 으로 기록하고 렌더엔 안 넣는다.

## unsupported 판정
- `lip_sync`: 입 모양은 립싱크 엔진(MuseTalk 등) 담당. 2D 워프로 흉내 내지 않음
- `brow_expression`: 눈썹 표정 변화는 사진 한 장으로 자연스럽게 못 만듦(눈썹 워프는 얼굴이 바뀌어 보임)
- `head_yaw_3d`: 3D 고개 회전은 깊이 정보가 없어 불가(#249: 고개 흉내는 SSIM 0.687). 2D 이동·회전 0.6도까지만
- `hair_motion`: 머리카락 흔들림은 단일 사진에서 분리 불가
- `weight_shift`: 몸 무게중심 이동·어깨 움직임은 단일 사진에서 불가
- `hair_style`: bob=원본 사진 그대로(워프 없음), 변환 스크립트의 그룹(groom) 파라미터로만 전달

## 경고 문구 (UI·CLI·리포트 공통, 저장은 막지 않음)
- 눈 작게·입 작게·피부 차갑게·얼굴 좁게 중 2개 → "늙어 보일 수 있음(주의)", 3개 이상 → "늙어 보임(강한 경고)" (휴리스틱)
- pupil_motion=true → "눈동자 움직임은 무섭게 보일 수 있음(#중단 기준)"
- blink_interval_s=null → "깜빡임 없음: 정지 사진처럼 보일 수 있음"
- 저장한 기본 설정의 경고: 없음

## 구현 메모·근사
- 랜드마크: mediapipe FaceLandmarker 478점 1회 검출(주 venv 에 mediapipe 가 없어 `work/anchor_gaze_gesture/venv` 로 실행) → `face_landmarks_185.json` 캐시 커밋. Haar 폴백은 검출이 성공해서 구현하지 않음.
- nose_height_px 는 2D 근사(코밑점 영역 세로 이동). face_width 는 눈 바깥 코너 안쪽은 고정하고 바깥만 가로 배율. eye_spacing_px 는 두 눈이 각각 px/2 씩 반대로 이동(간격 변화=px).
- 옷 색: 기준 사진의 블레이저는 네이비라기보다 **짙은 보라 계열**. 색 임계만으로는 왼쪽 모니터·책상 유리 반사가 같이 바뀌어 사진 고정 다각형 ROI ∩ 색 임계로 제한(육안 확인: 모니터·의자·유리·머리 침범 없음, 재킷 오른쪽 가장자리 얇은 띠 일부는 확인 필요). 다른 사진엔 다각형을 다시 잡아야 함.
- 시선: 눈동자 고정(pupil_motion=false)일 때 gaze 는 고개 1.5px·0.3도 이하로만 표현(#249: 고개 흉내가 크면 SSIM 0.687). pupil_motion=true 면 첫 시선 이동 1회 ±3px.
- 저장 이력의 sha256 은 history 를 뺀 내용 해시(`content_sha256_16`) — 파일 자기 자신의 해시는 파일 안에 넣을 수 없어서.
- 끝 구간: 11.05초 뒤 정면 응시 유지·마지막 0.25초 페이드아웃. 클립 끝 쉼(10.60~11.05)은 깜빡임이 안 끝나 생략.

## 시도했다 버린 것
- 열마다 눈꺼풀 색 샘플링 → 감은 눈에 이음선·얼룩 → 눈 위·아래 피부 중앙값 세로 그라디언트로 교체.
- 옷 마스크: 색 임계+가장 큰 덩어리 → 왼쪽 모니터 침범 / V≤60 → 재킷 일부만·책상 반사 침범 → 다각형 ROI 로 교체.

## 못 한 것
- 슬라이더 UI 는 서버 응답(/api/state)·페이지 로드만 테스트했고 **브라우저에서 눌러 본 적은 없음(확인 필요)**. 같은 기능은 CLI 로 확인 완료.
- 실제 메타휴먼·LivePortrait 에 변환 JSON 을 넣어 본 적 없음(확인 필요).
- 손 제스처·3D 고개·눈썹·머리카락·립싱크는 미지원(위 목록).
- 오류: 없음.
