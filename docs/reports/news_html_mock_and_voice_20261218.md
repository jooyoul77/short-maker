# StoryGenNews 보완 + 뉴스 브리지 → HTML 시안 생성기 (2026-12-18)

`StoryGenNews` 세로 뉴스판(#423)의 후속. 주열님 원칙 "긴 문장은 화면 자막에서 빼고, 짧은 키워드 + 실사 그림 +
숫자 카드 + 나레이션 분리"를 컴포넌트에 반영하고, 아무 `news` 브리지 JSON이나 실제 컴포지션 렌더 프레임으로
보는 HTML 시안 1장으로 뽑는 스크립트를 추가했다.

## 1. `StoryGenNews.tsx` 변경

| 무엇 | 전 | 후 |
|---|---|---|
| 차트 없는 컷의 가운데 | `line` 나레이션을 통째로 넣은 "포인트" 문장 패널(`KeyLine`)이 배경 사진을 덮음 | 문장 패널 삭제 → **실사/그래픽 그림이 화면 끝까지** 보이고, `layout.chart` 자리 위쪽에 **짧은 키워드 칩**만 얹음 |
| 배경 스크림 | 차트 유무와 무관하게 47%부터 짙어져 그림이 위쪽 띠만 보임 | 차트 컷은 기존 그대로. **차트 없는 컷은 좌표(`headline`/`chart`/`stats`/`chiron`) 기준으로 위·아래만 어둡게** (중간 α≈0.1) |
| 그래픽 컷(`photo:"graphic"`) | 항상 흐린 질감 45% | 차트 없는 컷은 62% 로 조금 더 또렷하게 |
| 음성 | 없음(무음) | `props.audio.file`이 있고 `muted:false`면 `<Audio src={staticFile(audio.file)} />` 로 실제 재생(`voice_studio` 계약) |
| 서명 카드(`SignOff`) | 차트·스탯·문장이 다 없는 컷에 가운데 카드 | 삭제(그 자리에 사진이 보인다) |

### 키워드 칩 규칙 (`storygenNews.ts` `keywordChips`)

1. `shots[i].keywords`(선택 필드)가 있으면 그대로 쓴다(최대 3개). ← 새 `newsProps`/브리지 빌더가 넣어 줄 수 있음.
2. 없으면 `chiron`을 **띄어쓰기 있는 구분자** `' · '`, `' | '`, `' / '` 로 쪼갠다.
   - `"왜 올랐나 · AI·반도체"` → `["왜 올랐나", "AI·반도체"]`
   - `"비트코인·금·원유"`(띄어쓰기 없음) → `["비트코인·금·원유"]` (한 칩)
3. `chiron`이 없으면 프로젝트 헤드라인 1개.

칩 스타일: `#070b14` 78% 바탕 + 액센트 70% 테두리 + 44px(칠 글자), 숫자는 `richText` 강조색.
차트가 있는 컷은 기존 차트 카드가 본문을 맡으므로 칩을 띄우지 않는다.

### `audio` 계약

- `storygen_news_props_v1.audio = { file, url, muted, duration_s }` (`storygen-studio/docs/specs/voice_studio_contract.md` §7).
- `muted:false && file` 일 때만 `<Audio>` 를 마운트한다. 렌더 명령에서 `--muted` 를 빼면 소리가 MP4에 실린다
  (StoryGen `newsProps.js` 가 음성 트랙이 있을 때 `--muted` 제거). `file:null`/`muted:true` 이면 지금처럼 무음.

## 2. `scripts/news_bridge_to_html.py` (0원 HTML 시안 생성기)

```bash
python scripts/news_bridge_to_html.py \
  --bridge <news bridge.json> --assets <그림 폴더> [--assets ...] \
  --out downloads/sian_xxx_news_YYYYMMDD.html
# 이미 만든 props 로:  --props news-props.json --out ...
```

하는 일

1. `project.template == "news"` 브리지(`shots_bridge_v1`) → `storygen_news_props_v1` props.
   StoryGen `newsProps.build()` 와 같은 팔레트·타입·레이아웃(9:16/16:9)·프레임 계산을 그대로 옮겼고,
   컷 그림은 `assetId` 파일명 → 없으면 `references[].id` 이름(확장자 유무)으로 찾아
   `<remotion>/public/news_<slug>/NN_<name>` 로 스테이징한다(이미 스테이징된 것이 있으면 덮어쓴다).
2. 컷마다 대표 프레임(기본 컷 가운데, `--frame-pos` 로 조정) 1장을 **실제 `StoryGenNews` 컴포지션**으로 렌더:
   `npx remotion still src/index.ts StoryGenNews out/frames/cut_01_f0194.png --props=<work>/news-props.json --frame=194`
3. 카드 1장 = [실렌더 프레임] + [화면 키워드 칩] + [헤드라인/치론] + [숫자 카드 표] + [차트 요약] +
   [나레이션 TTS 대본(점선 박스, 화면 자막 아님 표시)] + [씬·연출 메모(브리지 description)·배경 파일].
   이미지는 base64 인라인 JPEG(세로 420px·가로 640px 폭) → 외부 링크 0, 파일 하나로 어디서나 열린다.
4. 작업 폴더(기본 `<out 폴더>/news_html_work/<slug>/`)에 `news-props.json` 과 `frames/*.png` 를 남긴다.
   HTML 아래쪽에 이 props 로 MP4를 굽는 명령을 그대로 적어 둔다:

```
npx remotion render src/index.ts StoryGenNews out/<slug>.mp4 --props="news-props.json" --concurrency=50% [--muted]
```

옵션: `--props`(기존 props 사용) · `--assets`(반복) · `--work-dir` · `--remotion-dir` · `--node-bin`
· `--frame-pos 0.5` · `--no-render`(렌더 없이 배경 그림으로 폴백) · `--render-timeout 300`.

## 3. 검증 (2026-12-18, 리눅스 샌드박스)

- `fixtures/nasdaq_20261218.bridge.json` + `work_1218_nasdaq/assets` 로
  **`downloads/sian_nasdaq_news_20261218.html`** (753 KB, 7컷, 실렌더 7/7) 생성.
  - 컷별 실렌더 프레임: 194 / 554 / 877 / 1147 / 1372 / 1634 / 1867 프레임.
  - 차트 없는 컷(2·4·5·6·7)에서 사진이 전면에 보이고 키워드 칩(예: `왜 올랐나` `AI·반도체`)만 얹힘 확인.
  - 차트 컷(1·3)은 기존과 동일(회귀 없음) 확인.
- `<Audio>` 검증: 1초 440Hz WAV 를 `public/voice_test_audio/dialogue.wav` 에 두고
  `audio:{file,muted:false}` props 로 41프레임 렌더 → MP4에 `aac` 스트림·실신호(mean −22.2 dB) 확인(임시 파일 삭제).
- `tsc --noEmit` 통과.
- `pytest tests/test_storygen_news_contract.py tests/test_news_bridge_to_html.py tests/test_fusion_news_layout.py tests/test_three3d_394.py` → 64 passed.
  - 새 가드: `KeyLine`/"포인트" 제거·`keywordChips` 사용(계약 테스트 06), `<Audio src={staticFile(audioFile)}>` 연결(07),
    생성기 `keyword_chips`·props 빌드/스테이징·HTML 분리 표시(`test_news_bridge_to_html.py` 3개).
- 샌드박스 렌더 메모: 브라우저 기동에 `LD_LIBRARY_PATH=<sysroot>/usr/lib/x86_64-linux-gnu`(libnspr4 등) 가 필요했고,
  Node 의 `localhost` 이름해석이 안 돼 `--no-render` 외 렌더는 시스템 설정에 의존했다(PC 에서는 해당 없음).

## 4. 남은 것 / 후속

- StoryGen `newsProps.js` 는 아직 `shot.keywords` 를 만들지 않는다 → 컴포넌트가 `chiron` 을 쪼개 칩을 만든다.
  컷별로 더 짧은 키워드를 주고 싶으면 브리지 `shot.news.keywords` 를 추가해 StoryGen 쪽에서 그대로 넘기면 된다.
- StoryGen 16:9 레이아웃에서 `stats` 가 `chiron`·`ticker` 와 겹치는 기존 이슈는 그대로(컴포넌트가 높이를 줄여 방어).
- `voice_studio` 음성 파일이 실제로 `public/voice_<slug>/dialogue.wav` 로 스테이징된 뒤의 전체 렌더는 StoryGen 굽기에서 확인.
