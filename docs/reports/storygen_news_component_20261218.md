# StoryGenNews — 세로 뉴스판 Remotion 컴포지션 (2026-12-18)

StoryGen Phase 4 계약(`storygen-studio/docs/specs/news_composition_contract.md`,
props `storygen_news_props_v1`)을 short-maker 쪽에서 구현한 결과.

## 무엇이 들어갔나

| 파일 | 역할 |
|---|---|
| `studio/fusion/remotion/src/components/StoryGenNews.tsx` | 뉴스판 본체 — 배경/킥커/헤드라인 배너/숫자 카드/치론/티커/출처 + 컷 전환 |
| `studio/fusion/remotion/src/components/StoryGenNewsChart.tsx` | 라인·바 차트 카드(축 눈금 없음, 값 라벨·항목 이름·출처만) |
| `studio/fusion/remotion/src/storygenNews.ts` | props 타입 + 좌표·폰트폭·문장 정리 도구 |
| `studio/fusion/remotion/src/storygenNewsDefaultProps.json` | `remotion studio`에서 바로 열어 보는 기본 props(9:16, 2컷) |
| `studio/fusion/remotion/src/Root.tsx` | `Composition id="StoryGenNews"` + `calculateMetadata`(props.format) |
| `tests/test_storygen_news_contract.py` | 등록·기본 props·좌표 사용 규칙 가드(렌더·브라우저 0) |

## 렌더 경로 (StoryGen이 실행하는 그대로)

```
cwd = <SHORT_MAKER_DIR>/studio/fusion/remotion
npx remotion render src/index.ts StoryGenNews <renderDir>/<slug>.mp4 \
  --props=<outDir>/news-props.json --concurrency=50% --muted
```

- 크기·fps·길이는 `props.format`이 결정한다(9:16 1080×1920 / 16:9 1920×1080 공용).
- 컷 배경은 `props.assets[background.asset]` → `staticFile()` 상대 경로. 파일은 StoryGen이 `<remotion>/public/`에 미리 복사한다.
- 폰트는 기존 `src/fonts.ts`(public/fonts/malgun.ttf·malgunbd.ttf)를 그대로 쓴다(public/은 gitignore).

## 화면 규칙

- `layout` 좌표는 계약대로 그대로 쓴다. 렌더러가 위치를 다시 계산하지 않는다.
  (예외: `layout.stats`가 `layout.chiron`과 겹치는 props가 오면 카드 높이만 줄여 치론을 덮지 않게 한다.)
- 배경은 `frames` 기준으로만 크로스페이드(transition_frames). 글자는 컷 시작 프레임에서 바로 뜬다(빈 프레임 방지).
- `photo: "real"` → 사진을 전면에 두고 상·하 스크림, 하단에 `이미지 · 실사 컷` 표시.
  `photo: "graphic"` → 그림을 흐린 질감(45%)으로 깔고 패널 위주로, `이미지 · 그래픽 컷`.
- 차트가 없는 컷은 사진을 가리던 긴 문장 패널(KeyLine)을 없애고 사진 전면 + 짧은 키워드 칩만 얹는다
  (`docs/reports/news_html_mock_and_voice_20261218.md` 에서 변경 — 이 문서 작성 후 갱신). `props.audio` 가
  있으면 `<Audio>` 로 음성 트랙을 재생한다.
- 숫자·퍼센트는 강조색, 하락(−)은 경고색. 축 눈금·축 숫자는 그리지 않는다.

## 검증 (2026-12-18, 워크스페이스)

- `fixtures/nasdaq_20261218.bridge.json` → `newsProps.build()`로 만든 실제 props(7컷·1950프레임)로
  1080×1920 스틸 8장 + 65초 MP4(1950프레임, h264) 렌더 확인.
- 16:9 props도 같은 컴포넌트로 스틸 렌더 확인.
- `pytest tests/test_storygen_news_contract.py`, `tests/test_fusion_news_layout.py`, `tests/test_three3d_394.py` 통과.

## 알려진 것 / 후속

- StoryGen `newsProps.js`의 `LAYOUTS['16:9']`는 `stats`(848~998)가 `chiron`(916~996)·
  `ticker`(1002~1056)와 겹친다. 렌더러는 높이를 줄여 피해 가지만, 근본 수정은 StoryGen 쪽 좌표 조정이 필요하다.
- `voice_studio` 가 붙기 전까지는 `--muted` 렌더가 기본이다(화면 글자로만 정보를 전달).
  (후속: `props.audio` 재생 연결 완료 — `docs/reports/news_html_mock_and_voice_20261218.md`.)
