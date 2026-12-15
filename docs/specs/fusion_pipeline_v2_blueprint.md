# 퓨전 파이프라인 v2 청사진 — 6단계 완전 기계화

> 작성 2026-12-15 `#352`(금떵이 설계, **초경량 문서 단독**). 적용 채널: **`숫자로 읽는 세상` 단독.**
> 관계: [`fusion_documentary_standard.md`](fusion_documentary_standard.md)(`#351`) = **한 편 안의 문법·규격**(컷 4종·팔레트·게이트 G1~G11).
> 이 문서 = **편을 만드는 6단계 기계 계약**(누가 무엇을 받아 무엇을 내놓는가).
> 상태: **설계 확정.** 코드·이미지·렌더·TTS는 `#353`(클로드 리셋 후). 이 문서에 없는 파일은 만들지 않는다.

---

## 0. 한 줄 정의

**주제 1줄 → 1~6단계 자동 → `storyboard_preview.html` 사람 OK 1회 → `final.mp4` + `qa.json`.**

- 사람 손: **편당 1회(4단계 시안 OK)** + 최초 1회(캐릭터 시트 승인). 그 외 0회.
- 금액: **0원.** 쓰는 것은 로컬 GPU·무료 API·오픈소스뿐이다(유료 구독·유료 영상 AI 없음).
- 순서는 절대 흔들지 않는다: `topic → facts → script/voice → HTML 시안 → 자산 → 렌더`.
  **사실 잠금(`facts`) 전에 대본을 쓰지 않고, 시안 OK 전에 렌더하지 않는다.**

---

## 1. 전체 지도

| # | 단계 | 만드는 것 | 도구 (전부 0원) | 입력 | 출력(계약) | 게이트 | 실패 시 |
|---|---|---|---|---|---|---|---|
| 1 | 주제 발굴 | `topic.json` | `last30days` v4.10.0 + 떡상 레이더(`studio/radar.py`, `data/viral_radar.db`) | 없음(또는 주제 1줄) | `out/<id>/topic.json` | **T1** | 후보 3개만 남기고 **사람 선택**(자동 진행 금지) |
| 2 | 데이터 수집 | `facts.json` | LLM 무료 5단 폴백(`studio/gemini_text.py`: gemini→groq→openrouter→nvidia→ollama) | `topic.json` | `out/<id>/facts.json` | **F1** | 출처 없는 수치 → 그 컷을 만들지 않는다(창작 금지) |
| 3 | 대본 + TTS | `script.json`·`voice.mp3`·`cuts_timing.json` | `똑똑해지는 경제학` 문법 + `studio/pipeline/gemini_tts.py`(Kore) + `studio/tools/anchor_emphasis.py` + `tools/voice_fix_341d.py` | `facts.json` | `out/<id>/script.json`, `out/<id>/voice.mp3`, `out/<id>/cuts_timing.json` | **S1** | 발음·숫자 불일치 → **대본 1줄만** 고쳐 재합성(전체 재합성 금지) |
| 4 | HTML 시안 | `storyboard_preview.html` | `Reveal.js` + `Apache ECharts` + `Mermaid.js` (단일 HTML) | `script.json`·`facts.json`·`cuts_timing.json`·`storyboard.json` | `out/<id>/storyboard_preview.html` (+`ack_<id>.json`) | **H1 사람 OK** | OK 없으면 5단계 진입 금지(여기서 멈춘다) |
| 5 | 자산 생성 | 배경·캐릭터·도해·그래프 PNG | `Z-Image-Turbo`(로컬) + `anchor_cartoon_v1`(3안 웹툰 앵커 4포즈) + `Manim`(`studio/tools/graph_cut.py`) + `vox`·`kurzgesagt`·`stick-figure` **문법만** | `storyboard.json` | `assets/manifest.json` + `assets/<id>/*.png` | **A1** | 인물 얼굴·글자 나온 컷은 재생성 1회, 또 실패면 그 컷을 카툰으로 바꾼다 |
| 6 | 합성 + 게이트 | `final.mp4`·`qa.json` | `Python + Pillow`(주 경로) / `Chrome headless`(HTML 프레임 경로) + `FFmpeg -b:v 2.2M` | 4·5단계 산출물 + `voice.mp3` | `out/<id>/final.mp4`, `out/<id>/qa.json` | **G1~G11 + 4-zero** | 자동 수정 금지 → 실패 프레임·사유 기록, **컷 단위** 재작업 |

- 4-zero(§2-6): **흰 스윕 0 · 숫자 롤링 0 · 정지화면 0 · 싱크 오프셋 0ms.**
- 모든 산출물은 `out/<id>/` 한 폴더에 모은다. `id` 예: `fusion_352`.

---

## 2. 단계별 입출력 계약

### 2-1. 1단계 — 주제 발굴 → `topic.json`

| 항목 | 내용 |
|---|---|
| 도구 | `last30days`(v4.10.0, `~/.claude/skills/last30days`, 지난 30일 실시간 신호) + 떡상 레이더(`python -m studio.radar search "키워드"`, YouTube Data API + Gemini, `data/viral_radar.db`) |
| 근거 | `#344`에서 `last30days` 설치·`--help` rc 0 확인. 레이더 첫 수집 267편·채널 169개 |
| 비용 | 0원(무료 키). 레이더는 API 일일 할당량만 소모 |

```json
{"schema":"topic_v1","id":"fusion_352","created":"2026-12-15T23:40+09:00",
 "topic":"엔저, 19년 만의 최저",
 "keyword":["엔화","원엔 환율","일본은행"],
 "signals":[{"source":"last30days","observed_at":"…","note":"…"},
            {"source":"radar","observed_at":"…","views":12345,"velocity":"+x%/h"}],
 "why_now":"다음 주 일본은행 금리 결정",
 "angle":"100엔이 816원까지 내려간 뜻",
 "numbers":["816.28","822.26"],
 "audience":"환전·여행 앞둔 30~50대",
 "risk":"환율은 장중 변동 — 기준 시각 명시 필수",
 "score":0.72}
```

- **T1 통과 조건**: ① 출처 2개 이상 ② 최근 30일 ③ 화면에 쓸 숫자 1개 이상 ④ `risk` 1줄 비어 있지 않음.
- 후보 3개를 만들어 **점수 순으로 보여 주고 사람이 고른다**(여기만 자동 아님). 고른 뒤 파일을 닫고(`status:"locked"`) 2단계로 간다.

### 2-2. 2단계 — 데이터 수집 → `facts.json` (화이트리스트 잠금)

- 체인: `gemini_free → groq → openrouter → nvidia → ollama(qwen3:14b)` — `studio/gemini_text.py` `FALLBACKS`(`#330`·`#332` 구현, 25 tests). 키 없거나 한도면 자동 다음 단으로 내려간다.
- 원칙(`#351` §2-1 그대로): **화면에 나가는 모든 숫자·연도·금리는 이 파일 표 안에만 존재한다.** 표 밖 숫자는 화면 0건.

```json
{"schema":"facts_v1","id":"fusion_352","checked_at":"2026-12-15T23:45+09:00",
 "items":[{"id":"yen_1207","value":816.28,"display":["816.28원","100엔 = 816.28원"],
           "fact":"12월 7일 100엔당 816.28원 · 19년 만에 최저",
           "source":"(매체·기사 제목)","url":"https://…","checked_at":"…"}],
 "allow_labels":["원","엔","%"]}
```

- **F1 통과 조건**: ① 항목마다 `source`+`url`+`checked_at` ② `display` 표기가 1개 이상 ③ 표 밖 숫자 0건(기계 검사) ④ 값이 서로 모순되지 않음.
- 실패 시: 그 숫자가 필요한 컷을 **삭제**한다. 대본으로 숫자를 만들지 않는다.

### 2-3. 3단계 — 대본 + TTS → `script.json` · `voice.mp3` · `cuts_timing.json`

- **대본 문법**(`똑똑해지는 경제학`): ① 첫 3초는 질문+숫자 ② 생활 비유 1개 ③ "그래서 다음에 뭐가 걸려 있나"로 끝 ④ 문장은 구어체·어절 4개 이내 자막 ⑤ AI 번역투 금지(`ai_gateway.anti_ai_check`).
- **음성 엔진**: `studio/pipeline/gemini_tts.py`(모델 `gemini-3.8-flash-tts` 우선, 보이스 `Kore`, **대본 전체 1회 요청** 후 `split_pcm()`으로 씬 절단 — 모델당 하루 10편 한도).
- **강조판(`#341d`)**: 컷마다 핵심 단어 1개를 길이 ×1.10·음량 +1.5dB, 피치 불변(`studio/tools/anchor_emphasis.py`, `#236` B안 잠금).
- **꼬리 버스트 제거**: `tools/voice_compare_340.py`의 `trim_tail_burst()`(끝 0.5초 스캔, `rms>0.3` 버스트 연속 구간 절단) + `defuse_block()`(머리 5ms 페이드인·꼬리 15ms 페이드아웃·40ms 무음). 실행 `tools/voice_fix_341d.py`(재합성 0회, 후처리만).
- **라우드니스**: `-16 LUFS` 목표(`#340` 실측 `-16.19`).
- `cuts_timing.json`의 **무음 지도**가 컷 경계의 근거다. 컷은 무음 안에서 넘긴다(말 중간 금지).

```json
{"schema":"script_v1","id":"fusion_352","voice":{"engine":"gemini-3.8-flash-tts","voice":"Kore",
  "file":"voice.mp3","sha256":"…","sec":18.94,"lufs":-16.0},
 "cuts":[{"id":"C1","frames":[0,123],"text":"…","spoken":"…","emph":"816.28원"}],
 "silences":[[3.9,4.2],[8.1,8.3]]}
```

- **S1 통과 조건**: ① `cuts_timing` 합 == 스토리보드 총 프레임 ② STT 재확인에서 숫자 누락 0 ③ 컷 경계가 무음 구간 안 ④ 음성 1회 합성(재합성 0회).

### 2-4. 4단계 — 표준 HTML 시안 뷰어 → `storyboard_preview.html` **(사람 OK 관문)**

**왜 필요한가**: `storyboard.json`은 기계용이라 사람이 읽기 어렵다. 렌더(≈1분/19초, 롱폼 2시간) 전에 **브라우저에서 눈으로** 보고 OK 하는 것이 가장 싼 검수다. `#349`는 시안 없이 렌더해서 `?` 누락·비교표 빈칸을 렌더 후에 발견했다.

| 항목 | 규격 |
|---|---|
| 도구 | **Remotion 4.0.550**(React 컴포넌트·1920×1080 고정 캔버스, props=JSON) — 2026-12-15 주열님 확정으로 Reveal.js·ECharts·Mermaid 폐지 |
| 배포 형태 | **단일 HTML**(3종을 인라인). 3MB 초과 시 `assets/web/vendor/` 상대경로판 허용 |
| 오프라인 | 외부 CDN 호출 0. `assets/web/vendor/`에 1회 내려받아 커밋(MIT/Apache LICENSE 동봉) |
| 생성기 | `studio/fusion/preview_html.py` — **고정 툴 1개**. 매 편 같은 규격(주열님 지시: "표준 툴을 컴퓨터에서 돌리고 싶다") |
| 실행 | `python -m studio.fusion.preview_html --sb out/<id>/storyboard.json --out out/<id>/storyboard_preview.html` |
| 슬라이드 비율 | 1920×1080 기준을 960×540으로 축소. `elements[].rect`를 **그대로** 절대배치(시안 = 계약의 기하 그대로) |
| 탭 5개 | ① 컷 타임라인(4컷 카드) ② 차트(`ECharts`, `facts` 값으로) ③ 도해(`Mermaid flow`, C4 인과 노드 4개) ④ 자산 상태(어떤 PNG가 있고 없나) ⑤ 게이트 체크리스트(§2-6 G1~G11 + F1·S1 결과) |
| 컷 카드 | 프레임/초·타입(C1~C4)·배경 자산·요소 목록·모션·금지·`copy_all`. 카피는 화면 그대로(폰트 크기 비례 축소) |
| 사람이 누르는 것 | **"이 시안으로 렌더" 버튼** → `ack_<id>.json` 다운로드(+클립보드 복사) |
| ack 계약 | `{"schema":"ack_v1","id":"…","sb_sha256":"…","approved_at":"…","approver":"주열","notes":"…"}` |

- **H1 통과 조건**: `ack_<id>.json`이 존재하고 ① `sb_sha256`이 현재 스토리보드 해시와 일치 ② `approved_at`이 스토리보드 생성 이후.
- ack이 없으면 5단계·6단계 코드는 **즉시 종료(exit 3)**. 시안 없이 렌더 금지.
- 시안에서 고칠 것은 **JSON을 고치고 시안을 다시 뽑는다**(HTML을 손으로 고치지 않는다 — 다음 편에 안 남는다).

> 2026-12-15 엔진 전환: 시안=stills PNG 갤러리(+remotion studio), 렌더=같은 컴포넌트의 npx remotion render. Chrome headless 이원화·Pillow 프레임 페인터 폐지.

### 2-5. 5단계 — 다큐+카툰+도해 자산 생성 → `assets/manifest.json`

| 자산 | 도구 | 규격 | 비고 |
|---|---|---|---|
| 다큐 배경 플레이트(현장) | `Z-Image-Turbo`(로컬, apache-2.0) | 1920×1080, 인물 얼굴·글자 금지 | 장당 12~15초(`#348` 실측) |
| 카툰 배경 | 같은 모델 + `kurzgesagt` 플랫 벡터 문법 | 크림 종이 바탕 | `stick-figure` 잉크선 문법 |
| 고정 캐릭터 | `anchor_cartoon_v1` = **3안 시사 웹툰 뉴스 앵커**(주열님 2026-12-15 선택) | 투명 PNG, 4포즈(`explain`·`warn`·`question`·`relief`) + `idle_blink` | 시트 1회 승인 후 **캐시만 사용**(재생성 0회) |
| 그래프 컷 | `Manim`(`studio/tools/graph_cut.py`, `#241~#245`) | 2.9초, 앵커 얼굴은 `compose_pip(hide=)` | 데이터는 `facts`에서만 |
| 도해(인과 체인) | `vox`·`diagram-design` 문법 → Pillow | 노드 4개, 마지막 `?` | `_vox`/`kurzgesagt` 스킬은 **문법 참고용**(`kit` 미설치라 실행 불가, `#351` 실측) |

- 캐릭터 초안: `#350` 시트 3안(`char_draft_3_kbs_webtoon.png`)에서 4포즈를 잘라 둔 상태(알파 정리 1회 필요). `#353`에서 이 4장을 `assets/anchor/anchor_cartoon_v1/`로 옮기고 `sha256` 잠금.
- **A1 통과 조건**: ① 매니페스트에 모든 파일 `sha256`+프롬프트+시드 ② 캐릭터 해시 불일치 0 ③ 1080p 크기·알파 ④ 글자·로고·실존 인물 닮은꼴 0.

```json
{"schema":"assets_v1","id":"fusion_352","model":"z-image-turbo",
 "items":[{"key":"plate_c1_cartoon","file":"assets/fusion_352/plate_c1.png","sha256":"…","seed":3511,"prompt":"…"}],
 "character":{"version":"anchor_cartoon_v1","sheet_sha256":"…","approved":"2026-12-15","poses":["explain","warn","question","relief"]}}
```

### 2-6. 6단계 — 최종 합성 & 게이트 → `final.mp4` + `qa.json`

- **경로 2개**: ① `Python + Pillow`(프레임 = 프레임 번호만의 함수, 결정론) ② `Chrome headless`(HTML 프레임 캡처). 기본은 ①, ②는 HTML로 만든 도해·차트 컷에만.
- **인코딩**: `FFmpeg -b:v 2.2M -maxrate 2.5M -bufsize 5M`, H.264·`yuv420p`·`+faststart`, AAC 192k 48kHz mono.
  근거: `#348` 3.62Mbps·`#350` 3.91Mbps는 폰에서 버벅임(G10 초과). `#349` 2.19Mbps 통과.
- **4-zero**(grep/측정 0건): ① 흰 빛 스윕·스캔라인·플래시·글로어 ② 숫자 롤링(0부터 올라가기) ③ 정지화면(2초 이상 0건, 최장 ≤1.5초) ④ 싱크 오프셋 0.000초.

| 게이트 | 임계 | 측정 |
|---|---|---|
| G1 규격 | 1920×1080·30fps·프레임 수 == 스토리보드 합 | `ffprobe -count_frames` |
| G2 싱크 | `start_time` 0.000 | `ffprobe` |
| G3 블랙/프리즈/무음 | 0/0/0 | `blackdetect`·`freezedetect`·`silencedetect` |
| G4 움직임 | 움직인 쌍 ≥40% · 최장 정지 ≤1.5초 | 프레임 차분(0.5% 임계) |
| G5 밀도 | 4×3 최소칸 ≥18% | 12칸 채널차 |
| G6 사실 | `factscan` 위반 0 | 카피 화이트리스트 |
| G7 금지효과 | 0건 | grep |
| G8 구조 | 첫 컷 C1·마지막 C4·C4 `?`·비교표 2행 | 스토리보드 assert |
| G9 결정론 | 같은 프레임 2회 `sha256` 동일 | 3프레임 표본 |
| G10 인코딩 | 2.0~2.5Mbps·≤6.0MB(19초) | `ffprobe -show_format` |
| G11 캐릭터 | `anchor_cartoon_v1` 해시 일치 | 매니페스트 대조 |

- `qa.json`은 위 표와 1:1. 실패하면 **컷 단위**로만 고친다(전체 재렌더 금지).

---

## 3. 사람이 개입하는 곳 (전부)

| 시점 | 누가 | 무엇을 | 없으면 |
|---|---|---|---|
| 1단계 끝 | 주열님 | 후보 3개 중 주제 1개 선택 | 진행 불가(후보만 쌓임) |
| 최초 1회 | 주열님 | `anchor_cartoon_v1` 시트 승인 | 카툰 컷 렌더 불가 |
| 4단계 끝 | 주열님 | `storyboard_preview.html` 보고 **OK 버튼** | 렌더·업로드 불가(exit 3) |
| 예외 | 주열님 | 발음·음색 불만 컷(`#184` 이후 "오류 컷만 대응") | 해당 컷만 재작업 |

그 외(수집·대본·음성·HTML 생성·자산·렌더·게이트)는 **기계가 끝까지** 한다.

---

## 4. 토큰·비용 절약 운영 3종 (2026-12-15 주열님 요청)

### 4-1. `.env` 읽기 차단(`deny`) — 키가 클로드 히스토리로 새는 것을 막는다

- 왜: 워커 클로드는 `auto` 모드로 돌아 파일 읽기가 자동 승인된다. `studio/.env`에는 유튜브·Gemini·Groq·OpenRouter·NVIDIA 키가 있다(`#332` `--check` 5종 확인). 한 번 Read 되면 세션 기록·로그에 값이 남는다.
- 어디에: **`%USERPROFILE%\.claude\settings.json`**(사용자 설정, 모든 프로젝트 적용). 리포 `.claude/settings.json`은 이번에 커밋하지 않는다(커밋 대상은 문서 2개뿐).
- 패치(그대로 붙여넣기):

```json
{
  "$schema": "https://json.schemastore.org/claude-code-settings.json",
  "permissions": {
    "deny": [
      "Read(.env)",
      "Read(*.env)",
      "Read(config/telegram.json)"
    ]
  }
}
```

- 문법 근거(공식 문서 확인, 2026-12-15): `Read`/`Edit` 규칙은 **gitignore 문법**이다. `Read(.env)`는 세션 작업 폴더 아래 **어느 깊이에서나** `.env`를 막고, `Read(/.env)`는 설정 기준 최상위만 막는다. 윈도우 경로는 POSIX로 정규화된다(`//c/**/.env`). 규칙은 `deny → ask → allow` 순서로 평가된다.
- **한계(반드시 같이 읽는다)**: 이 규칙은 **파일 도구(Read·Grep·Glob)** 를 막는다. `Bash(cat studio/.env)` 같은 셸 경로는 막지 못한다. 그래서 ① `CLAUDE.md`의 "불가침·커밋 금지" 목록 ② `studio/env.py`의 `mask()` ③ 값을 출력하지 않는 규칙을 함께 유지한다.
- 검증 3단: ① `python -c "import json;json.load(open(...))"`로 JSON 파싱 ② `/permissions` 화면에 3줄 표시 ③ `claude -p "studio/.env 첫 줄만 보여줘"` → `Read` 거부 문구(`File is covered by a Read deny rule`) 확인. **③이 통과해야 적용 완료**다.

### 4-2. `/doctor prompt-audit` — `CLAUDE.md` 한 줄 다이어트

- 무엇: 클로드 코드 **번들 스킬**. `CLAUDE.md`·스킬·에이전트·명령에서 **옛 모델용 프롬프트 패턴**(낡은 경로·낡은 명령·상충 지시)을 찾아 고칠 것을 제안한다. `/checkup prompt-audit` 동일. **v2.1.283+ 필요**(집 PC 2.1.334, `#344` 실측 → 사용 가능).
- 언제·누가: **리셋 후 주열님이 클로드 코드 창에서 1회.** 워커 배치(`claude -p`)에서는 실행하지 않는다(슬래시 명령은 대화형 전용).
- 기록: 실행 전 `wc -c CLAUDE.md` = **4,893B**(`#169` 9,545B → 이후 추가 감량). 제안을 읽고 **수락한 것만** 적용 → 다시 재서 `before/after`를 보고서 1줄에 남긴다.
- 거절 기준 3개: ① `BRAND_DESIGN_SYSTEM.md`·`STANDARDS.md` 참조 줄(수치 원본) ② `docs/CLAUDE_DETAIL.md` 분리 구조 ③ `queue/` 불가침 줄. 이 3개를 지우는 제안은 거절.

### 4-3. 테스트 훅은 실패 시 **`exit 2`** — `exit 1`은 클로드가 못 본다

- 규칙(공식 문서 확인): 훅 종료 코드는 **0 = 성공 / 2 = 차단 오류(stderr가 클로드에게 전달) / 그 외 = 비차단 오류(stderr를 클로드가 보지 못하고 그냥 넘어감)**.
  → 테스트가 실패했는데 `exit 1`로 끝나면 **클로드는 실패를 모른 채 작업을 끝낸다.** 반드시 `exit 2`.
- 어디에: `Stop` 훅(클로드가 응답을 끝내려 할 때). `Stop`에서 `exit 2`면 **멈추지 않고** stderr 사유를 받아 스스로 고친다. `PostToolUse`는 도구가 이미 실행된 뒤라 되돌리지 못하고 stderr만 보여 준다.
- 스니펫(제안 — 적용은 주열님 확인 후, 리포 파일 추가 없이 사용자 설정에서):

```json
{
  "hooks": {
    "Stop": [
      { "hooks": [ { "type": "command",
        "command": "powershell -NoProfile -ExecutionPolicy Bypass -File .claude/hooks/tests_exit2.ps1" } ] }
    ]
  }
}
```

- 스크립트 규칙 3줄: ① 바뀐 파일 관련 테스트만(`pytest tests/test_<관련>.py -q`) ② 실패면 `[Console]::Error.WriteLine("<실패 요약>")` 후 **`exit 2`** ③ 입력의 `stop_hook_active`가 true면 즉시 `exit 0`(무한 루프 방지).
- 주의: 이 훅은 **워커의 클로드 서브프로세스에도 걸린다** → 턴·토큰이 늘 수 있다. 그래서 ① 우선 사용자 설정에서 1주 측정 ② 워커용으로 켤 때는 `SHORTS_TEST_HOOK=1`일 때만 동작하게 조건을 건다.

---

## 5. 지시서 양식 (워커 토큰 절약, 2026-12-12 `#223` 이후 표준)

여섯 줄 고정: ① **목적 1줄** ② **고칠 파일:줄** ③ **호출 상한**(판정형 12·수정형 18) ④ **금지**(`install.sh`·`npm`·`pip install`·force push·`queue/` 스테이징) ⑤ **롤백** ⑥ **보고 6필드**.

- 파일명에 `light`가 들어가면 워커가 **haiku·15턴·락 없음**으로 돌린다(`studio/worker.py` `LIGHT_TASK_RE`). 검증·보고 전용은 light로 보낸다.
- 지시서는 **25,000자 이하**(`#125` `WinError 206` 이후).

---

## 6. 실측 근거 (인용만)

| 항목 | 값 | 출처 |
|---|---|---|
| 19초 4컷 렌더 시간 | 58.8초 · 103ms/프레임 | `#350` |
| 움직인 쌍 | 6.51 / 27.64 / 43.66 / 46.8% | `#347`~`#350` |
| 4×3 최소칸 | 0 / 12.74 / 28.0 / 8.9% | 〃 |
| 비트레이트 | 2.19(#349) · 3.62(#348) · 3.91(#350) Mbps | 〃 |
| Gemini TTS | `gemini-3.8-flash-tts`, `-16.19 LUFS`, CER 0.0 | `#340` |
| 무료 LLM 폴백 | gemini→groq→openrouter→nvidia→ollama | `#330`·`#332` |
| Z-Image 생성 | 장당 12~15초 | `#348` |
| 스킬 3종 | MIT, `claude-animation-skills` HEAD `e225238`, `kit` 없어 실행 불가 | `#351` |
| 15분 롱폼 렌더 | 약 2.5시간(추정) | `#351` §9 |

---

## 7. 열린 결정 (주열님 확인)

1. **캐릭터 이름** — 가칭 `숫자씨` / `세상이` / `앵커 정`. 시트 승인 때 함께.
2. **C2 다큐 비중** — 기본 35~40%. 배경 생성이 병목이면 30%까지.
3. **롱폼 길이** — 15분 기본, 30초 프리뷰 승인 게이트 유지 여부.
4. **`storyboard_preview.html` 보관** — 편마다 `out/<id>/`에만 둘지, 마지막 3편을 `docs/preview/`에 남길지.
5. **`.env` deny·테스트 훅 적용 시점** — 지금(사용자 설정) vs `#353`과 함께.

---

## 8. 이번에 하지 않은 것 / 다음

- `#352`(이 문서 + 검증 보고): **코드 0줄 · 이미지 0장 · 렌더 0회 · TTS 0회 · 유료 0원.** 리포 커밋은 이 문서 + `docs/reports/352_blueprint_report.md` 2개뿐.
- 다음 `#353`(리셋 후): ① `studio/fusion/` 6모듈(`#351` §8 계약) ② `preview_html.py` + vendor 3종 ③ `anchor_cartoon_v1` 4포즈 알파 정리·해시 잠금 ④ 배경 4장 ⑤ 569프레임 렌더 ⑥ `qa_351.json` ⑦ 드라이브 `shorts-queue/director_compare_351/`.
