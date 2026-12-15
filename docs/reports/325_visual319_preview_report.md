# #325 L1 칩 정리·L5 수치 라벨 + LAYOUTS_ON 30초 프리뷰

## 1. 기준
- 시작 head `a1ab6de`(지시서의 4704ccd 아님, pull 은 up-to-date). PIL 13.0.0 · ffmpeg 9.1 · `work/stats_06_jp_rates/bg` PNG 20장 사용.
- 코드 커밋 `704c3d0`(L1·L5 수정) + 프리뷰 도구·테스트 커밋(푸시 후 SHA 는 git log 참조). `queue/state.json` 은 워커가 바꾼 것이라 stage 안 함.

## 2. 수정
| 파일 | 바뀐 곳 |
|---|---|
| `stats_longform/layouts.py` | L1 chips (96,600,1124,652) · L5 spark (760,700,1360,880) |
| `studio/pipeline/cards.py` | 칩을 카드 안 (36,480)에 · `split_chips` 신규 · `spark_bars` 수치 라벨 |
| `studio/pipeline/news_frame.py` | 로어서드와 같은 카드 칩 제거(`dropped_chips`)·`layout` info · L5 수치 전달 |
| `tools/visual_sample_319.py` | CH1 칩 `17~18일/금리 인상`·L5 bars text·meta 파일명 `visual_<out끝>_meta.json`·notes |

- 칩 위치: 전 = 캔버스 1100×740, 카드 아래 y=680 / 후 = 1100×660, 카드 안 y=480.
- `spark_bars`: 전 `(values, labels, size=(600,140))` / 후 `(values, labels, size=(600,180), value_labels=None)`.

## 3. 시안 2장 (1920×1080 RGB)
| 파일 | 바이트 | density | check_boxes | dropped_chips |
|---|---|---|---|---|
| l1_headline_sample.png | 1,169,319 | 64.5% (목표 52~67) | [] | 없음(시안 칩이 서로 달라 뺄 게 없음) |
| l5_bignumber_sample.png | 1,641,906 | 34.7% (목표 32~46) | [] | 해당 없음 |
- 자막이 16자 초과(25자·20자)라 지시서 문구 그대로 두고 폭만 줄임.

## 4. 프리뷰 (`preview_319_layouts_30s.mp4`, 5,013,697 B, 렌더 61초)
- 30.0초 · 1920×1080 · 25fps · 오디오 0 → 통과.
- `LAYOUTS_ON` 상수 **False** / `layouts_on()` **True**.
- 필터: si0 `fade=t=in:st=0:d=0.25` · si1~8 `null` · si9 `fade=t=out:st=2.75:d=0.25`.
- blackdetect: `[0.0, 0.08]` 1개만. 컷 경계(3~27초) 검정 0. 끝 구간은 안 잡힘(마지막 프레임 29.96초가 완전 검정이 아님) — 지시서의 "끝 2구간" 기대와 다름.
- 장면 전환: 3·6·9·12·15·18·21·24·27초 정확히 9개.
- 경계 프레임 YAVG: 2.95초 **55.2**, 3.05초 73.7 → 2.95초는 기준 60 미만. 검정이 아니라 어둡게 처리한 배경 탓(프레임 확인).
- A/B `_fadeoff.mp4`(5,313,803 B): blackdetect 가 0·3·5.96·9·11.96·15·17.96·21·23.96·27초에 검정 잡힘 → 하드컷 효과 확인.
- 프레임 12장은 `rendered/visual_325/frames/`.

## 5. 드라이브
copied → `G:\내 드라이브\shorts-queue\visual_319_preview\`: mp4(5,013,697)·fadeoff mp4(5,313,803, 수동 cp, 바이트 크기 일치)·PNG 2장(덮어쓰기)·frames 4장(2.95·3.05·cut01·cut02).

## 6. 하지 않은 것
전체 롱폼 렌더·유튜브/네이버 업로드·TTS·이미지 생성·L1/L5 실제 클립 합성(2단계)·`longform_render` 수정. `research_facts.json` 은 열지 않고 지시서 문구를 그대로 사용.

## 7. 눈으로 본 소감
① 카드 안 칩이 부제와 출처 사이 빈 곳을 채움. ② 로어서드(17~18일·금리 인상)와 카드(엔저·1,323조 엔·31년 만)는 다른 말. ③ 816.28·822.26 이 막대 위에 읽힘(막대 높이 차이는 작음). ④ 컷 경계에 검정 없음(첫 0.08초만).
