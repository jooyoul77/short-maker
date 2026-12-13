# [260b] 참고 앵커 영상 종합 분석 리포트 (ref_motion_260)
> 판정은 주열님. 자동 측정값과 눈으로 확인한 값을 구분해 적었다. 원본 영상은 분석 후 삭제, 통계 수치만 남김.

## 1) 한 줄 요약
- 이 영상은 컷이 3개뿐인 긴 강의(본편 1095.6초 한 컷)라서 컷 길이·컷 경계 눈 규칙은 뽑을 수 없다.
- 앵커가 칠판을 볼 때 옆얼굴이 되어 얼굴 검출 47.5%(게이트 70% 미달)·고개 pitch 편향(게이트⑤ 미달) → 눈·입·고개·어깨 수치는 전부 **참고값**, 옷(flow)·포즈는 비교적 믿을 만함.
- 재사용 도구(`video_motion_analyzer`)는 완성·테스트 통과. URL/mp4 한 명령으로 같은 분석이 돈다.

## 2) 입력·방법
- 입력: https://youtu.be/gwi5TMO__7g · 「뉴스앵커 연습/아나운서 대본 따라읽기] 독학으로 아나운서 되기! 아나도 2회…」 · 채널 박은주 아나운서스피치 · 업로드일 2020-09-14(yt-dlp 메타, 주문서는 09-13).
- 길이 **1103.514초**(게이트 1104±5 통과) · 1280×720(1080 요청했으나 720 스트림) · 29.97fps · h264 · 오디오 있음.
- 컷: PySceneDetect ContentDetector(27 / min 8) · 오디오 쉼: ffmpeg silencedetect -32dB d0.18.
- 얼굴: mediapipe FaceLandmarker(478점+blendshape+변환행렬) · 포즈: PoseLandmarker full · flow: Farneback(0.5,3,15,3,5,1.2), 폭 240 격자.
- 샘플링: 요청 20fps인데 `round(29.97/20)=1` 이라 **모든 프레임(29.97fps, 33,070샘플)** 을 얼굴에 사용. 포즈·flow 는 2샘플마다 = 실제 약 15fps(요청 10fps 보다 촘촘).
- 소요: track 619.6초(최종) · 컷 약 1분 · 다운로드 약 6초.
- **전→후 변경(바꾼 값 기록)**: ① 얼굴을 전체 프레임 검출(1차, face 44.4%) → 머리 주변 3.2배 크롭 재검출·IMAGE 모드(최종, 47.5%) — 효과 미미. ② 스펙은 "얼굴 50% 미만 컷 n/a"였으나 그러면 3컷이 전부 n/a(깜빡임 0건)가 되어, **30초 이상 긴 컷은 얼굴 30% 이상이면 유효**로 하고 얼굴이 잡힌 시간만 집계(`face_time_s` 518.3초). ③ 각도(yaw/pitch/roll)에 5샘플 중앙값 필터(리포트 단계, tracks 원본 유지): nod 27.7→23.4/분, head_speed_mean 63.6→46.1°/s. ④ tracks 에 스펙 외 키 추가: `eye_box`·`el_*`·`hip_*`·`roi`(시트용).
- `#260` 재사용 여부: `video_cut_blink_analyzer.py` 는 있었으나 `cuts.json`·`tracks`·리포트는 없고 `logs/run.log` 만 있어 **처음부터 수행**. 그 파일은 3줄 호환 래퍼로 교체(기존 테스트 7개 통과). `#260` 리포트가 없어 머리말 수정 없음.

## 3) 오픈소스 선택
| 역할 | 부품 | 라이선스 | 이유 |
|---|---|---|---|
| 컷 감지 | PySceneDetect ContentDetector | BSD-3-Clause | CPU·결정적, 기존 split_cuts 와 같은 27/8 |
| 눈·입·표정·고개 | mediapipe FaceLandmarker | Apache-2.0 | blendshape 점수 + 고개 4×4 행렬 |
| 어깨·팔·손 | mediapipe PoseLandmarker | Apache-2.0 | 같은 런타임 |
| 옷·상체 | OpenCV Farneback | Apache-2.0 | 모델 불필요 |
| 오디오 쉼 | ffmpeg silencedetect | GPL 빌드(실행 파일 호출) | 기존 방식 |
- 안 쓴 것: TransNetV2(GPU·모델 배포 조건 확인 필요), InsightFace(비상업 라이선스), YOLO-pose(AGPL). 손 21점(HandLandmarker)은 비용 때문에 생략.

## 4~5) 핵심 수치 표 + 컷별 표 (전 컷, 자동 생성 `tables.md`)
- 단위: s·ms·px·px/s·°/s·torso/s(어깨폭 단위/초). `cuts_na`=얼굴 부족 컷. 컷별 표의 "깜빡임 n/a" 는 얼굴 30% 미만(엔딩 카드).
- 컷 #0(오프닝 타이틀 이미지)은 블링크 0 — 사람 사진이 있는 정지 그래픽이라 의미 없음.

| 지표 | 값 |
|---|---|
| n_cuts | 3  |
| cut_mean_s | 367.838 s |
| cut_median_s | 5.083 s |
| cut_p10_s | 3.259 s |
| cut_p90_s | 877.519 s |
| cut_min_s | 2.803 s |
| cut_max_s | 1095.63 s |
| n_cuts_valid_face | 2  |
| n_cuts_na | 1  |
| zero_blink_cut_ratio | 0.5  |
| zero_blink_cut_ratio_under3s | 1  |
| zero_blink_cut_ratio_3s_plus | 0  |
| n_blinks | 287  |
| blinks_per_min | 33.23 /min |
| interval_mean_s | 1.419 s |
| interval_median_s | 1.234 s |
| interval_p10_s | 0.5 s |
| interval_p90_s | 2.469 s |
| dur_mean_ms | 140.7 ms |
| dur_median_ms | 100 ms |
| dur_p10_ms | 66 ms |
| dur_p90_ms | 233.4 ms |
| n_long_closures | 13  |
| share_speech | 78 % |
| share_rest | 21.6 % |
| share_pre_cut | 0.3 % |
| share_post_cut | 0 % |
| blink_within_1s_after_cut | 0.3 % |
| blinks_per_10s_p50 | 4  |
| blinks_per_10s_p90 | 8  |
| speech_ratio | 0.782  |
| n_rests_per_min | 33.71 /min |
| rest_mean_s | 0.382 s |
| rest_median_s | 0.35 s |
| longest_rest_s | 1.456 s |
| blink_src_both_ratio | 0.288  |
| n_blink_ear | 265  |
| n_blink_blend | 106  |
| n_blink_both | 83  |
| dropped_at_cut | 1  |
| jaw_mean_speech | 0.042  |
| jaw_mean_rest | 0.078  |
| jaw_median_speech | 0.021  |
| jaw_median_rest | 0.053  |
| jaw_max_speech | 0.974  |
| jaw_max_rest | 0.898  |
| jaw_max | 0.974  |
| rest_jaw_below_0p1_ratio | 0.695  |
| mouth_cycles_per_min | 33.7 /min |
| nod_per_min | 23.39 /min |
| turn_per_min | 19.68 /min |
| head_speed_mean | 46.12 °/s |
| head_speed_p90 | 117.9 °/s |
| yaw_range_p90 | 10.63  |
| head_change_pre_cut_0p5s_deg | 1.47 ° |
| shoulder_speed_mean | 1.2782 torso/s |
| shoulder_speed_p90 | 1.706 torso/s |
| wrist_speed_mean | 9.3898 torso/s |
| wrist_speed_p90 | 11.5198 torso/s |
| arm_up_ratio | 0.065  |
| flow_mean_overall | 31.79 px/s |
| flow_p90_overall | 50.34 px/s |
| flow_quiet_ratio_mean | 0.756  |
| flow_mean_speech | 31.67 px/s |
| flow_mean_rest | 32.27 px/s |
| face_coverage | 0.475  |
| pose_coverage | 0.996  |
| roi_fallback_ratio | 0  |
| face_h_median_px | 142 px |
| torso_w_median_px | 124.5 px |
| thr | 0.14  |
| p50 | 0.3114  |
| p80 | 0.3578  |
| sample_fps | 20  |
| pose_fps | 10  |
| detector | pyscenedetect_content  |
| elapsed_s | 619.6 s |
| face_time_s | 518.3 s |
| n_intervals | 207  |
| n_windows_10s_face5s | 47  |
| head_median_deg (yaw/pitch/roll) | {'yaw': -3.09, 'pitch': -12.3, 'roll': 3.29} |
| cuts_na (얼굴<50%) | [2] |

| # | 시작 | 끝 | 길이 | 얼굴% | 깜빡임 n(시각) | 감김 ms | jaw 평균/최대 | 입사이클/분 | 고개 °범위(Y/P/R)·°/s | 어깨·손목 torso/s | 옷 flow px/s | 맥락 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 0.00 | 2.80 | 2.80 | 100 | 0 | - | 0.003/0.191 | 0 | 0.1/0.2/0.4·13 | 0.138/1.98 | 0.77 | 말 93% |
| 1 | 2.80 | 1098.43 | 1095.63 | 48 | 287 (3.7, 4.1, 5.4, 7.0, 7.8, 9.2…) | 133, 267, 100, 267, 734, 100 | 0.049/0.974 | 15.9 | 11.8/36.1/12·46.2 | 1.281/9.412 | 31.9 | 말 78% |
| 2 | 1098.43 | 1103.51 | 5.08 | 1 | n/a | n/a | 0.004/0.004 | 0 | 0/0/0·None | 0.906/6.448 | 59.69 | 말 97% |
## 6) 컷 길이 분포
- 컷 3개: 2.80초 / 1095.63초 / 5.08초 → p10 3.26 · 중앙 5.08 · p90 877.5 · 평균 367.8. 합 1103.51초(= 영상 길이 100%).
- `STANDARDS.md` 첫 컷 0.6~1.2초·평균 0.9~1.7초와 비교: 첫 컷 2.80초(타이틀 그래픽)로 기준 초과, 평균은 의미 없음. **강의 영상이라 쇼츠 기준과 다르다**(컷 편집이 거의 없는 원샷 강의).

## 7) 눈 (참고값 — 자동 검출 신뢰 낮음)
- 간격: 평균 1.42 · 중앙 1.23 · p10 0.5 · p90 2.47초(207개 간격, 얼굴 연속 구간만). 지속: 평균 140.7 · 중앙 100 · p10 66 · p90 233ms. 긴 감김 13회.
- 10초당 p50 4회 · p90 8회(얼굴 5초 이상 잡힌 47개 창). 분당 33.2회(287회/얼굴 518초).
- 말 78.0% · 쉼 21.6% · 컷직전 0.3% · 컷직후 0.0%. 컷 직후 1초 이내 0.3%. 컷이 3개뿐이라 **컷 경계 통계는 의미 없음**.
- EAR 265건 · blendshape 106건 · 둘 다 83건 → **일치율 28.8%** (합집합 287). 컷 직후 오검출 1건 제거.
- **분당 33회는 과대**: 일치율이 낮고, 대본을 내려다볼 때 눈이 반쯤 감겨(EAR↓) 오검출됨(아래 육안 소견). 눈 빈도 수치는 규칙 근거로 쓰지 않는다.

## 8) 입 (참고값)
- jaw 평균: 말 0.042 · 쉼 0.078 (중앙 0.021 / 0.053) · 최대 0.974(쉼 구간 최대 0.898). 입 벌림 사이클 33.7회/분. 쉼 샘플 중 jaw<0.1 비율 69.5%.
- 쉼 구간 jaw 가 말 구간보다 큼 → silencedetect(-32dB) 쉼이 "입 닫힘"과 일치하지 않거나, 정면일 때만 측정되는 편향. "쉼에서 입이 닫힌다"는 **이 데이터로 확인되지 않음**.

## 9) 고개 (참고값)
- 속도 평균 46.1 · p90 117.9°/s(필터 후에도 검출 떨림 포함 → 상한값으로 본다). yaw 중앙 -3.09° · roll +3.29° · **pitch 중앙 -12.3°(편향)**. 컷별 yaw 범위 p90 10.6°.
- nod 23.4/분 · turn 19.7/분(떨림 포함 상한). 컷 직전 0.5초 각도 변화 평균 1.47°(경계 2개뿐).
- **게이트⑤ 미달**: 정면으로 확인한 3프레임(1.4s·5.36s·550.6s) 각도 yaw/pitch/roll = 4.7/-22.8/3.4 · 2.5/0.9/2.1 · -6.3/-17.9/2.8. yaw·roll 은 <10° 이나 **pitch 는 -18~-23° 로 편향**(정면인데 -18°). 축 규약을 바꿔 맞추지 않고 그대로 두었으며 pitch 절대값은 쓰지 않는다(상대 변화는 가능).

## 10) 어깨·손·옷
- 어깨 속도 평균 1.28 · 손목 속도 평균 9.39 torso/s(p90 1.71 / 11.52), arm_up 6.5%. **이 값은 무효**: 옆얼굴 프레임에서 어깨 두 점이 겹쳐 `torso_w` 분모가 0 근처로 붕괴해 부풀려진다(중앙 torso_w 124.5px).
- 옷 flow 평균 31.8 · p90 50.3 px/s(720p 기준), 조용한 픽셀 비율 75.6%, 포즈 못 잡아 fallback 박스를 쓴 비율 0%, 포즈 검출률 99.6%. 말할 때 31.7 vs 쉼 32.3 px/s — 구분되지 않음(몸 전체가 계속 조금씩 움직임, 압축 노이즈 포함 가능).

## 11) 대표 움직임 해석 (눈으로 본 것)
- 모션 시트(3컷 전부): #0 노란 타이틀 이미지(손팻말 든 인물 사진, flow 0.8 정지) · #1 본편: 초록 칠판 슬라이드가 왼쪽, 앵커 상반신이 오른쪽 아래, 손으로 슬라이드를 가리킴(카메라 고정) · #2 검정 엔딩 카드(사람 없음).
- 블링크 시트 육안: **행 B(t=5.46s) = 맞음** — 한 프레임에서 양눈이 실제로 감김(ear 0.082), 앞뒤는 열림 → 지속 ≈100ms. **행 A(t≈1098s) = 애매/아님** — -350~-50ms 내내 눈이 반쯤 감긴 채 내려보는 상태(ear 0.056~0.065)가 이어져 깜빡임이 아니라 아래보기에 가깝다. 즉 자동 검출 일부는 깜빡임이 아님. 두 행뿐이라 정확도를 수치로 말할 수 없다.
- 얼굴이 안 잡힌 구간: 278구간(중앙 0.9초), 3초 넘는 구간 합 431.7초, 최장 11초. 한 프레임(576초) 확인 시 앵커가 칠판을 향한 **옆얼굴** 상태 → 미검출 원인은 옆얼굴(대본·슬라이드 읽기)로 보인다(전수 확인은 안 함).
- 눈으로 본 시트·타임라인: 블링크 시트·얼굴/몸 타임라인·모션 시트가 열리고 라벨이 읽힘. 다만 모션 시트·얼굴 타임라인은 1차 실행본, 몸 타임라인은 각도 필터 적용 전 본을 봤고 최종본은 다시 열어 확인하지 않았다. 블링크 시트 크롭은 눈 가로 띠라 세로로 얇게 레터박스됨(잘림은 아님).

## 12) 우리 앵커 쇼츠에 적용 (전부 참고값, 판정은 주열님)
1. 깜빡임 지속: 중앙 100ms(p10 66~p90 233ms) — 육안 1건 확인 + 자동값. 쇼츠 앵커 눈 감김 길이 참고.
2. 깜빡임 빈도: 이 영상 자동값 33/분은 과대(일치율 29%)라 **규칙으로 정하지 않는다**. "12초에 N회" 같은 규칙은 얼굴이 정면인 다른 참고 영상으로 재측정 후 정한다.
3. 컷 경계 회피·쉼에서 깜빡임: 컷 3개·쉼↔jaw 불일치로 **근거 없음**.
4. 고개: yaw 중앙 -3.1° · roll +3.3°, 컷 yaw 흔들림 p90 10.6°(떨림 상한) → yaw ±5° 안쪽을 1차 후보로.
5. 몸·옷: 강의 앵커 옷 flow 31.8px/s·조용한 픽셀 75.6% — 완전 정지가 아니라 계속 미세하게 움직임. 쇼츠 기준값은 이 수치만으로 정하지 않고 비교용으로만.
6. 쉼: 33.7회/분 · 평균 0.38초 · 중앙 0.35초 · 최장 1.46초 — 말 끊김 간격 참고.

## 13) 한계
- 얼굴 약 140px·눈 높이 약 11px → EAR 이 ±0.09 흔들림, 샘플 간격 33ms. 옆얼굴·내려보기가 블링크로 섞임(긴 감김/아래보기 구분 불완전).
- 얼굴 47.5% → 눈·입·고개는 정면 구간만. pitch 편향, 고개 떨림. torso_w 붕괴로 몸 속도 무효.
- 강의 영상(원샷·긴 컷) ↔ 쇼츠(짧은 컷)는 구조가 달라 컷 규칙 이전 불가. flow 는 압축 노이즈에 민감.

## 14) 재사용 방법
```
studio\.venv\Scripts\python.exe -m studio.tools.video_motion_analyzer run <새 URL> --name refXXX --cleanup
studio\.venv\Scripts\python.exe -m studio.tools.video_motion_analyzer run <로컬.mp4> --name refXXX
```
- 출력: `output/ref_analysis/<name>/`(cuts.json·tracks.jsonl·ref_motion_*.json), `rendered/ref_motion_<태그>/`(시트 4장·metrics·tables.md). 환경: ffmpeg, `work/anchor_gaze_gesture/venv`(mediapipe·cv2), 포즈 모델 자동 다운로드. 종료코드 0/1/2.

## 15) 라이선스·전달·검증
- 라이선스: 전부 상업 가능(BSD-3·Apache-2.0·Unlicense, ffmpeg 는 실행 파일 호출). InsightFace 미설치. 상세 `studio/tools/LICENSES.md`.
- Drive: G:내 드라이브shorts-queueenderedef_motion_260 (7개 복사, 폴더 id 조회 안 함)
- 커밋: 메시지 `feat(analysis): #260b 참고 앵커 영상 컷·눈·입·고개·몸·옷 움직임 분석 + 재사용 도구(video_motion_analyzer)` (SHA 는 `git log` 로 확인).
- 테스트 마지막 줄(새 10개 + #260 호환 7개, 최종 실행): `17 passed in 0.31s`
- 디스크: C: 여유 57G D: 여유 374G 
- 게이트 결과: ① 통과(1103.514초) ② 통과(3컷, 합 100%) ③ **미달**(face 0.475 / pose 0.996) ④ 행B 맞음·행A 애매 ⑤ **미달**(pitch 편향) ⑥ 열림·라벨 읽힘(일부 최종본 재확인 못함) ⑦ 위 줄.
- **못 한 것·버린 시도**: 얼굴 70% 확보 실패(옆얼굴) · pitch 축 보정 안 함 · 어깨/손목 속도 무효(torso_w 붕괴, 재계산 안 함) · 쉼↔입 닫힘 불일치 원인 미확인 · 블링크 육안 확인 2건뿐 · 컷 경계 통계는 컷 3개라 무의미 · 1차 전체 프레임 검출은 크롭 재검출로 교체.
