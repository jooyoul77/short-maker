# StoryGenNews × 3D 디오라마 v3 통합 첫 실전편 — BOJ 1.50% 발표 후 한국 경기·내 지갑 대응 전략 (2026-12-18)

`StoryGenNews` 컴포지션에 **영상 배경 슬롯(`background.kind="video"`)**을 열어, 3D 미니어처 디오라마 v3(`diorama_rate_v3`, 150프레임·30fps·투명 RGBA)를 자막 띠 5개와 함께 실제로 합성 렌더한 첫 편.
유튜브 공개 없음(미리보기 MP4·그리드·HTML 시안만 생성).

## 1. 산출물 (`downloads/`)

| 파일 | 내용 |
|---|---|
| `downloads/sian_20261218_boj_v3_preview.mp4` | 65.500s · 1080×1920 · 30fps · 1965프레임 · h264 High + AAC 48k stereo 192k · 21,963,079 B · LUFS −14.0 · TP −4.4 dBFS · LRA 1.5 |
| `downloads/sian_20261218_boj_v3_grid.jpg` | 25칸 컨택트시트(5×5, 1398×2662) — 타임스탬프·컷 라벨 포함 |
| `downloads/sian_20261218_boj_v3_news.html` | `news_bridge_to_html.py` 시안(8컷 실렌더 프레임 8/8 인라인, 919 KB) |
| `work_boj_v3/news-props-final.json` | 최종 `storygen_news_props_v1` props(audio 포함) |
| `work_boj_v3/boj_20261218_v3.bridge.json` | news 브리지(8컷·65.5s) |

## 2. 이번에 연 슬롯 — `StoryGenNews` 영상 배경

- `storygenNews.ts` `NewsShot.background` → `kind: "still" | "video"` + `muted?`·`loop?`, `tag?`(컷 라벨 재정의), `source?`(컷별 출처 재정의·`""` 면 숨김).
- `StoryGenNews.tsx` `Backgrounds`: `kind==="video"` 컷은 `<Sequence from={f0} durationInFrames={f1-f0}>` 안에서 `<OffthreadVideo src={staticFile(asset)} muted />` 로 재생. `dioramaScrim`(피사체 창 520~1620 을 거의 덮지 않고 위·아래 글자 자리만 어둡게) 적용. 출처 줄은 `chartSource` 가 비면 렌더하지 않음(디오라마 위 글자 겹침 방지).
- `scripts/news_bridge_to_html.py`: 브리지 `shot.news.background = {kind:"video", asset:"...webm"}` → Remotion `public/news_<slug>/NN_<name>.webm` 스테이징 + props `background {kind:"video", …}`. `news.keywords`/`tag`/`source` 도 그대로 props 로 넘김.
- 테스트 `tests/test_storygen_news_contract.py::test_08` 추가. `tsc --noEmit` 통과, `pytest tests/test_storygen_news_contract.py tests/test_news_bridge_to_html.py tests/test_fusion_news_layout.py` → 40 passed.

## 3. 디오라마 v3 통합 검증

- 원본: 집 PC `D:\tools\3d-studio\assets\3d\diorama_rate_v3\frames\frame_0001~0150.png` (1080×1920 RGBA, 150장). 큐 `#428`(claude_task_428, 10초)로 3개 zip(약 55MB×3)을 드라이브 `shorts-queue/3d_exp/v3/`로 받아 해제. `frame_0095.png` sha256 이 기존 드라이브 표본과 동일.
- 알파 WebM 변환: `ffmpeg -framerate 30 -i frame_%04d.png -c:v libvpx-vp9 -pix_fmt yuva420p -b:v 0 -crf 20 -auto-alt-ref 0 -row-mt 1 -an diorama_v3_alpha.webm` → 2,195,198 B · 5.000s · VP9 · `alpha_mode=1` (디코드 알파 평균오차 0.02/255).
- 자막 띠 겹침 0px: 원본 150프레임 전수에서 `progress_bar·kicker·headline·chiron·ticker` 5개 띠의 알파 픽셀 합계 **0** (union bbox 68~1016 × 659~1472 ⊂ 피사체 창 48~1032 × 520~1620).
- 최종 MP4 안에서: 디오라마 컷(579~728f, 19.3~24.3s)의 프레임 620 vs 700 비교 — subject window 평균차 15.38(애니메이션 실제 반영), kicker/headline/chiron 평균차 0.08/0.01/0.04(코덱 노이즈 수준), ticker·progress bar 는 설계상 변화(스크롤·진행).
- 렌더 메모: 1080×1920 4코어 샌드박스에서 `--concurrency=4` 로 디오라마 컷을 포함한 청크를 렌더하면 약 30~40프레임 뒤 FFmpeg ACK 파이프가 끊기는 오류(`FFmpeg closed its Remotion shared-memory ACK pipe` / EPIPE)가 재현됨. **디오라마 컷(150프레임)만 `--concurrency=1` 청크로 분리**하고 나머지는 400프레임 이하 청크로 나눠 렌더 후 concat·`mix.wav` AAC mux 로 완료.

## 4. 편성 (8컷 · 65.5s)

| 컷 | 구간 | 길이 | 헤드라인 · 치론 | 배경 | 핵심 수치 |
|---|---|---|---|---|---|
| 1 | 0.0–10.1 | 10.1s | 금리 1.50%, 엔화는 160엔 선 · 31년 만의 최고 | boj_building | BOJ 1.50%(+0.25%p) · 달러·엔 160엔 선 · 코스피 5,150.48(−0.06%) |
| 2 | 10.1–19.3 | 9.2s | 우에다 “계속 올린다”… 속도는? · 우에다 기자회견 | press_briefing(생성) | 표결 7대 2 · 기준금리 1.50% · 3월 인상 확률 약 60% |
| 3 | 19.3–24.3 | 5.0s | 금리 1.50%의 무게 · 금리 인상 · 가계 압박 | **3D 디오라마 v3 (video)** | 150f 알파 WebM·자막 겹침 0px |
| 4 | 24.3–33.6 | 9.3s | 코스피 5,150, 보합 마감 · 오늘 한국 증시 | seoul_skyline + 라인차트 | 코스피 5,150.48(−0.06%) · 코스닥 746.92(+0.47%) · 원/달러 1,338.10원 |
| 5 | 33.6–42.1 | 8.5s | 엔캐리 청산, 이번엔? · 한국 증시 영향 | yen_notes + 바차트 | 2024.8.5 −8.77% vs 오늘 −0.06% · 외국인 −6,043억 |
| 6 | 42.1–50.4 | 8.3s | 엔저 이어지면 수출·물가 흔들 · 한국 경기 영향 | tokyo_night | 미국 4.00~4.25% · 일본 1.50% · 내년 상반기 1.75~2.00% 전망 |
| 7 | 50.4–59.3 | 8.9s | 내 지갑, 이렇게 대응 · 여행·환전 · 투자 | japan_trip | 달러·엔 160~162엔 · 개입 경계선 163.99엔 · 100엔 831.71원 |
| 8 | 59.3–65.5 | 6.2s | 우에다의 한마디, 어떻게 보셨나요? · 댓글로 의견을 | tokyo_night | CTA |

## 5. 팩트·음성·검증

- **15:30 우에다 기자회견 반영**: 15:38 JST 공동통신 속보 “경제·물가 정세에 따라 계속 정책금리를 올린다”를 컷 2 내레이션·헤드라인에 반영. 시장의 3월 인상 확률 약 60%(investingLive·OIS 56.9% OANDA)는 “시장 전망”으로 표기.
- **오늘 한국 마감(확정치)**: 코스피 5,150.48(−0.06%, 장중 고 5,236.44·저 5,113.76) · 코스닥 746.92(+0.47%) · 원/달러 1,338.10원(15:30 기준가, −6.7원) · 원/엔 100엔 831.71원 · KOSPI 외국인 −6,043억·기관 +5,718억 (연합뉴스 15:37·머니투데이 15:36·연합 외국환시세 15:35·이투데이 15:38).
- BOJ: 1.25→1.50%(+0.25%p, 7대 2, 1995년 이후 31년 만 최고, 올해 3번째·1989년 이후 최초, 12/21 적용) · 일본 10년물 2.690%(장중 2.720%) · 달러·엔 15시 160.88~160.92(로이터) · 11월 일본 근원 CPI 2.6%.
- 음성: `ai_gateway.econ_voice`(Edge SunHi +15%·+3Hz, anchor266 마스터) 컷별 합성 → 문장 사이 ≥0.42s 쉼을 0.30s 로 압축(디오라마 컷은 연출 박자를 위해 원음 유지) → `audio/mix.wav` 48k mono 65.5s · −14.0 LUFS · TP −1.4 dBFS → AAC 192k stereo mux.
- 최종 MP4: LUFS −14.0 · TP −4.4 dBFS · LRA 1.5 · blackdetect 0 · freezedetect 0 · silencedetect(−50dB, 0.5s) 2건(디오라마 컷 문장 사이 호흡 0.87s 포함, 의도).
- faster-whisper small 재전사: 116단어 전부 컷 구간 안(밖 0) · 숫자(1.5%, 31년, 160엔 선, 0.06%, 0.47%, 1,338원, 8.77%, 2.5%포인트, 160~162엔, 163.99엔, 3월) 정확. (small 모델의 동음 오인: 긍리←금리, 앤화←엔화, 오해다←우에다 등 — 기존 편과 같은 유형)
- 재현: `work_boj_v3/{build_bridge.py, make_timeline.py, compress.py, whisper_check.py}`, `render2/chunks3.sh`(7청크), `news-props-final.json`.

## 6. 남은 것

- `storygen-studio` 쪽 `shots_bridge_v1.schema.json` 의 `news_shot`(additionalProperties:false) 과 `newsProps.js` 는 아직 `background.kind:"video"`·`keywords`·`tag`·`source` 를 모른다. 이번 편은 `short-maker` 의 `news_bridge_to_html.py --bridge` 경로로 props 를 만들어 StoryGenNews 를 실제 렌더했다. StoryGen 작업대의 자체 ‘뉴스(Remotion)’ 굽기에서도 쓰려면 같은 필드를 그쪽에 옮겨야 한다(후속).
- 디오라마 컷은 150프레임(5.0s) 고정이라 나레이션 4.43s 를 0.20s 뒤에 시작시켰다(끝 0.37s 여유). 다른 컷도 5s 이상으로 늘이려면 장면을 이어 붙이거나 반복해야 한다.
