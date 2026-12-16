# hypit 레퍼런스 → 정형 JSON DB → 우리 뉴스 템플릿 (0원 워크플로)

> 작업 #369 · 2026-12-16 · 상태: 설치 **검증됨**(스킬·`hypit --version`) / 실제 영상 분석은 **미검증**(이번엔 하지 않음).
> 이 문서는 스키마·절차·예시 1건까지다. 수집기·검증기·`media_slots` 렌더러 코드는 후속 주문이다.

## 1. 한 줄 정의 + 전체 비전
벤치마크 채널의 **조회수 높은 영상**을 모아 → `hypit` + 무료/로컬 모델이 **3대 축**
(① 화면·자료 컷 ② 성우 발성·강조 이유 ③ 효과·모션 의도)으로 뜯어 → **메모가 아닌 정형 JSON(`reference_db_v1`)** 으로 DB화 →
우리 `#368` Remotion 뉴스 슬롯으로 매핑해 **0원**으로 재구성한다.
`hypit` 은 우리 파이프라인을 **대체하지 않는다**. 분석기일 뿐이고, 렌더는 `studio.fusion.render`(Remotion)가 한다.
레퍼런스 영상은 **분석 목적**으로만 쓴다(§10).

## 2. 연결 흐름 — 주열님 확정안
```
 ① 수집            ② 분석                    ③ 매핑                       ④ 제작
 채널·기준 ──▶ hypit + 무료모델 ──▶ remotion_mapping → storyboard.json ──▶ studio.fusion.render
 (영상 1편=레코드1) reference_db_v1 JSON         (C1~C4)  --lock+quality_gate     실사진·기사·실데이터
                    + .svml + raw/*.md                                         (유료 API 0회)
```
| 단계 | 하는 일 | 산출 | 상태 |
|---|---|---|---|
| ① 수집 | 채널 목록, 최근 30일 조회수 상위 N편, 길이·주제 필터. 영상 1편당 1레코드 | `index.json` 행 | 기준·스키마만 정의. **실행은 후속 주문** |
| ② 분석 | 컷 리듬·훅·전개·자막·발성·효과를 §3 스키마로 채움 | `data/reference_db/<platform>/<video_id>.json`, `reference_<slug>.svml`, `raw/<video_id>.md` | 후속 |
| ③ 매핑 | Groq·NVIDIA NIM·Ollama(`qwen3:14b`/`gemma4:12b`)가 `remotion_mapping` 을 `storyboard.json`(C1~C4)으로 옮김. 채택은 `studio.fusion.storyboard --lock` + `quality_gate` 통과 | storyboard 초안 | 후속 |
| ④ 제작 | 실사진·기사 캡처·실데이터 JSON 을 채워 `studio.fusion.render` | mp4 | 기존 파이프라인 |

### 슬롯 매핑 표 (2026-12-16 `studio/fusion/remotion/src/components/` 와 `docs/specs/storyboard_364_fusion_news.json` 확인값)
확인한 컴포넌트: `Anchor`·`ArticleHighlight`·`CompareTable`·`Diagram`·`Frame`·`GraphLine`·`Headline`·`MarkerSwipe`·`NewsChiron`·`NewsPanel`·`NewsStatRow`·`NewsTicker`·`RealChartPanel`·`Rail`·`SplitCompare`·`TimelinePanel`.
스토리보드에서 확인한 kind: `number_card`(id `highlight`)·`real_chart`(id `graph_card`)·`article_card`·`split_compare`·`timeline`(id `chain`).
| 슬롯(역할) | 구현(element kind · 컴포넌트) | 레코드에서 오는 값 |
|---|---|---|
| **BigNumber** | `number_card`(C1 `highlight`) · `NewsStatRow` | `video_and_effects.cuts[]` 중 최대 수치 1개 + `voice_delivery` 의 그 수치 강세 지점 |
| **RealChartPanel** | `graph_card` kind=`real_chart` (`RealChartPanel`) | `borrowed_sources` 의 `stats_chart` → `series[{label,value}]`·`pins[]`·`source` |
| **ArticleHighlight** | `article_card` (`ArticleHighlight`) | `borrowed_sources` 의 `article_capture` → `masthead`·`meta`·`headline[]`·`paras[][]`·`focus`·`zoom`·`hl` |
| **SplitCompare** | `split_compare` (`SplitCompare`) | 비교 축 2개(기존 전망 vs 현재 현실) |
| **TimelinePanel** | `chain` kind=`timeline` (`TimelinePanel`) | 전개 노드 3~4개 + 마지막 `?` 노드 |
| **Closing** | 마지막 컷 `chain`/`NewsChiron` + 마지막 자막·CTA | 마지막 질문·전망 문장, 다음 변수 1개 |

- `callout_value` 는 이번에 열어본 파일·스토리보드에서 **확인하지 못했다**. 쓰지 않는다.
- 매핑 규칙: **레퍼런스 컷 수 ≠ 우리 컷 수**. 우리는 4컷 고정(C1~C4). 레퍼런스 8~20컷을 **역할 단위로 묶어** 슬롯에 대응시킨다(1:1 복제 금지).

## 3. `reference_db_v1` — 3축 데이터화 JSON 스키마

### 3-1 원칙
메모·줄글 금지. 모든 레코드는 아래 JSON 이고, 없는 필드는 `null`(빈 문자열·추측 금지). 버전은 `"schema":"reference_db_v1"` 로 관리한다.

### 3-2 저장 위치·인덱스 (규격만. 폴더는 이번에 만들지 않았다)
```
data/reference_db/index.json                  # [{id, platform, channel, title, views, uploaded, collected_at, tags[], schema, sha256}]
data/reference_db/<platform>/<video_id>.json  # 레코드 1건
data/reference_db/raw/<video_id>.md           # 모델 원문 응답(감사용, DB 아님)
```
중복 방지 키 = `video_id`. 조회수는 `collected_at` 기준 스냅샷(갱신은 수집 주문에서).

### 3-3 스키마
```json
{
  "schema": "reference_db_v1",
  "id": "yt_<video_id>",
  "source": {"platform":"youtube","channel":"@bench","channel_title":"…","video_id":"…","title":"…","url":"…",
             "views":1234567,"likes":48210,"comments":812,"uploaded":"2026-12-10","duration_sec":38.4,
             "language":"ko","collected_at":"2026-12-16T14:00:00+09:00","thumbnail":"…"},
  "hook": {"sec":3.0,"type":"question|number|scene","on_screen_text":"…","why":"…"},
  "video_and_effects": {
    "cuts": [{"idx":1,"start":0.0,"dur":1.0,"role":"hook|evidence|turn|outlook","chars":22,"chars_per_sec":7.3,
              "shot":"wide|close|screen_capture","caption":{"text":"…","pos":"bottom_center","font_px":64,
              "safe_bottom_px":340,"words_sync":true,"emphasis_color":"#f6cf55"}}],
    "transitions": [{"at":1.0,"type":"hard_cut|dissolve|whip_pan","frames":8,"intent":"…","psy":"주의 재획득"}],
    "zooms":       [{"at":5.6,"dur":1.2,"from":1.0,"to":1.45,"target":"기사 문장","intent":"…","psy":"몰입"}],
    "sfx":         [{"at":5.6,"kind":"ding|whoosh|pop|snap","gain_db":-13,"intent":"…"}],
    "bgm":         [{"from":0.0,"to":38.4,"mood":"tension|calm|uplift","duck_db":-12,"change_at":[8.0],"intent":"…"}],
    "captions": {"pos":"…","style":"…","karaoke":true,"emphasis_color":"#f6cf55"}
  },
  "voice_delivery": {
    "voice": {"gender":"M|F","register":"news_anchor|podcast|casual","wpm":5.4,"tone":"단호"},
    "utterances": [{"idx":1,"start":0.4,"end":3.2,"text":"…",
      "stress":[{"word":"816원","at":5.8,"level":"strong|weak","rate":"slow|normal|fast","pitch":"up|down|flat",
                 "pause_ms_before":240,"pause_ms_after":120,"reason":"최저라는 사실의 무게"}],
      "breath":"in|out|none","emotion":"단호|경계|안도|궁금|중립"}],
    "rules_extracted": [{"rule":"수치 앞 200ms 쉼","when":"결론 수치","apply":"문장 분리 + 앞 쉼"}]
  },
  "borrowed_sources": [
    {"kind":"article_capture|stats_chart|press_photo|quote_clip|screen_recording","at":5.2,"dur":2.0,
     "provenance":"이데일리 2026-12-07","credit_shown":true,"credit_text":"출처: 이데일리",
     "license_pattern":"보도 인용|공공데이터|CC0|기타","note":"헤드라인만 크롭"}
  ],
  "remotion_mapping": {
    "slots": [{"slot":"BigNumber","cut":"C1","element":"number_card","from":"video_and_effects.cuts[0]","values":{"text":"816.28원"}}],
    "media_slots": [{"id":"m1","cut":"C2","role":"article_capture","src":"assets/media/369/idaily_1207.png","in":150,"dur":90,"credit":"이데일리 2026-12-07"}],
    "motion": [{"id":"pin_pop","from":"video_and_effects.zooms[0]"}],
    "sfx_plan": [{"kind":"ding","at_frame":150,"from":"video_and_effects.sfx[0]"}],
    "not_carried": [{"what":"2.0x 과장 줌","why":"G13 크롭 떨림 위험"}],
    "gates": {"first_cut_sec":1.0,"avg_cut_sec":1.4,"longest_static_sec":1.5,"g5_min_cell_pct":18.0}
  },
  "quality": {"confidence":"high|mid|low","analyzed_by":"hypit|qwen3:14b|gemma4:12b|groq|nvidia",
              "model_runs":[{"model":"…","at":"…"}],"manual_check":["컷 경계 육안 확인"]}
}
```
> 위 예시 값(816.28원·이데일리 등)은 **우리 기존 스토리보드 사례로 채운 예시**다. 실제 레퍼런스 영상에서 뽑은 값이 아니다.

### 3-4 필드 표
| 블록 | 설명 |
|---|---|
| `source` | 영상 메타. 조회수·좋아요는 `collected_at` 시점 스냅샷. 중복 키는 `video_id` |
| `hook` | 첫 3초에 무엇을 보여 주나. `type` 은 질문/숫자/장면 중 하나, `why` 는 한 줄 이유 |
| `video_and_effects` | 축 ①③. 컷·전환·줌·SFX·BGM·자막. 모든 효과에 `intent`(의도)와 `psy`(시청자 심리)를 단다 |
| `voice_delivery` | 축 ②. 발화 단위별 강세·쉼·속도·피치·감정, 그리고 `rules_extracted`(우리 대본에 옮길 규칙) |
| `borrowed_sources` | 레퍼런스가 빌려 온 자료(기사 캡처·차트·보도 사진·인용 클립)와 출처 표기 여부 |
| `remotion_mapping` | 우리 슬롯으로 옮기는 계획. `not_carried` 에 **안 가져가는 것과 이유**를 반드시 적는다 |
| `quality` | 분석 모델·신뢰도·사람이 확인할 항목 |

### 3-5 수집→적재 절차 5단계
1. **채널·기준 정하기**: 채널 목록, 최근 30일 조회수 상위 N편, 길이·주제 필터.
2. **영상 1편 분석**: hypit + 무료 모델로 §3-3 을 채우고 원문 응답은 `raw/<video_id>.md` 에 저장.
3. **JSON 검증**(코드 추가 없이 아래 한 줄):
   ```bash
   python -c "import json,sys;d=json.load(open(sys.argv[1],encoding='utf-8'));assert d['schema']=='reference_db_v1';assert all(k in d for k in ('source','hook','video_and_effects','voice_delivery','borrowed_sources','remotion_mapping'));print('ok',d['id'])" data/reference_db/youtube/<video_id>.json
   ```
4. **`index.json` 갱신**: `video_id` 중복이면 덮어쓰지 않고 건너뛴다. `sha256` 기록.
5. **매핑 후보 표시**: 채택할 만한 레코드에 `tags` 로 `map_candidate` 를 단다.

### 3-6 정직한 범위
이번 문서는 스키마·절차·예시까지다. 수집기·검증기 코드는 후속 주문이고 `data/reference_db/` 는 만들지 않았다.

## 4. 입력 → 출력 계약
- 레퍼런스 1편 = 레코드 1건.
- `hook` → `STANDARDS.md` §4 첫 3초 규칙.
- `cuts[].dur` → 주문서 `cut_durations`. 첫 컷 0.6~1.2s, 평균 1.7s 이하(§1).
- 대본 숫자 → §8(`to_spoken`·`space_units`, `studio/pipeline/number_ko.py`).

## 5. `media_slots` 규격 — 실제 사진·기사 캡처·인용 클립 (축 ①)
```json
"media_slots": [{"id":"m1","cut":"C2","rect":[1040,180,820,470],"z":20,
  "role":"article_capture|press_photo|quote_clip|chart_shot","kind":"image|video",
  "src":"assets/media/369/idaily_1207.png","in":150,"dur":90,"fit":"cover|contain",
  "kenburns":"in|out|none","mask":"none|panel|rounded","credit":"이데일리 2026-12-07 캡처",
  "license":"보도 인용(출처 표기)","caption":"출처: 이데일리"}]
```
규칙
1. `src` 는 `assets/media/<작업번호>/` 에 두고 출처·라이선스를 `credit`/`license` 에 반드시 적는다.
2. 얼굴 클로즈업 AI 생성 금지(§3). 실제 인물 사진은 보도·인용 범위, 얼굴 크롭·합성 금지.
3. 인용 클립은 **3초 이하·무음**, 원본 배속 유지(역재생 금지).
4. 차트·수치 이미지도 **출처 배지**를 함께 둔다.
5. G5 12칸 ≥18%, G13 크롭 떨림 회귀가 없도록 `in`/`dur` 를 모션과 겹치지 않게 잡는다.

**정직하게**: 현재 `FusionVideo.tsx` 는 `media` 요소를 직접 지원하지 않는다. 이 문서는 규격과 꽂을 자리(배경 plate·새 `el(kind:"media")`·assets manifest)까지다. 구현은 후속 주문(예: `#370`)이다. "이미 된다"는 뜻이 아니다.

## 6. 발성·강조·발음 이유 — "성우가 왜 그렇게 말했나" (축 ②)
`voice_delivery.utterances[].stress` 한 줄 예시(§3-3 과 같은 키):
```json
{"word":"816원","at":5.8,"level":"strong","rate":"slow","pitch":"down","pause_ms_before":240,"pause_ms_after":120,"reason":"최저라는 사실의 무게"}
```
이유 분석 3층
| 층 | 보는 것 | 예 |
|---|---|---|
| ① 의미 | 숫자·반전·경고 어절은 강세·앞 쉼 | 결론 수치 앞 240ms 쉼 |
| ② 호흡 | 문장 길이·쉼표·숨 지점 | 긴 문장 뒤 `breath:"in"` |
| ③ 톤 | 앵커 억양 vs 대화체, 문장 끝 처리 | 단정형 하강 종결 |

**우리 TTS 대본으로 옮기는 규칙** (실제로 바꿀 수 있는 것만)
- 강조 = 어절 앞뒤 **쉼(80~240ms)·문장 분리**.
- 느리게 = **문장 쪼개기**. `ECON_TTS_SPEED` 는 1.0 유지, 1.2 초과 금지.
- 높임/낮춤 = **문장 재작성**으로 근사.
- 발음 = `studio/pipeline/pronunciation_dict.json` 의 `replace`·`stt_equiv` 를 **짝으로** 고친다.
- 숫자 = §8 규칙.
- TTS 가 지원하지 않는 파라미터(피치 미세조정·미세 배속)를 지원하는 것처럼 쓰지 않는다.

음성별 가능/불가(이번엔 직접 청취·실험하지 않은 일반 설명이다. 실제 지원은 렌더 후 확인)
| 음성 | 쉼·문장 분리 | 피치·배속 미세조정 |
|---|---|---|
| Edge `ko-KR-SunHiNeural` | 가능(문장 분리) | 불가로 간주 |
| Gemini `Kore` | 가능(문장 분리) | 불가로 간주 |
| `ko-kr-podcaster-4` 계열 | 미확인 | 미확인 |

검증은 렌더 후 **귀로 확인**(주열님 게이트) + `rendered/<이름>.script.txt` 대조.

## 7. 효과·모션 의도 — "왜 이 타이밍에 이 효과를 넣었나" (축 ③)
`effects` 예시:
```json
{"fx":"pin_pop","at_frame":150,"dur_frames":12,"intent":"수치가 결론임을 각인","psy":"사실 강조","our_slot":"motion: article_zoom / sfx: ding"}
```
`fx` 후보: `zoom_in|hl_swipe|pin_pop|whoosh|ding|pop|cross_dissolve|title_slam|bgm_duck`. `psy` 후보: 주의 환기 / 시간 압축 / 사실 강조 / 전환 인지 / 긴장→이완.

레퍼런스 1편 뜯기 워크시트
| 축 | 레퍼런스에서 본 것 | 왜 그렇게 했나(의도) | 시청자 심리 | 우리 슬롯·규칙 |
|---|---|---|---|---|
| ① 화면·자료 컷 | 5.2s 기사 캡처가 수치 옆에 붙음 | 숫자의 출처를 동시에 보여 신뢰 | "말이 아니라 사실" | `media_slots` role=`article_capture`, `article_card` |
| ② 성우 발성 | "816원" 앞 240ms 멈춤·낮게 | 최저라는 무게 | 결론 직전 집중 | 대본 문장 분리 + 앞 쉼 |
| ③ 효과·모션 | 핀 등장 순간 ding, 컷 경계 whoosh | 수치 도착·장면 전환 인지 | 리듬·전환 인지 | `sfx.py` ding/whoosh, `pin_pop`, `cross_dissolve` |
(표의 행은 작성용 **예시**다. 실제 레퍼런스 관찰이 아니다.)

**우리 효과·SFX 슬롯 규칙**
- `studio/pipeline/sfx.py` 4종만: 훅 `pop` / 큰 장면 전환 `whoosh`(최대 2회) / 숫자·가격 배지 `ding` / CTA `pop` / 비포→애프터 `snap`.
- **최대 6회·간격 1.2초·-14~-12dB·VAD 로 말소리 회피**.
- 모션은 storyboard `motion` id: `kenburns`·`panel_in`·`graph_draw`·`pin_pop`·`date_label_fade`·`note_rise`·`article_in`·`article_zoom`·`hl_swipe`. 전환은 `cross_dissolve 8f`.
- **4초 정지 금지·2프레임 교차 흔들기 금지(G12/G13)·G5 12칸 ≥18%**.

**BGM 규칙(정직하게)**: 현재 뉴스 템플릿에는 BGM 트랙이 없다. 오프닝 2초 징글(`assets/sfx/jingles/breaking_2s.mp3`)만 있다(파일 존재 확인). BGM 은 **라이선스 있는 무료 음원만**(저작권 음악 금지), 내레이션 대비 덕킹 -12dB 이하, `audio` 블록 해시 규칙을 깨지 않는 **별도 주문**으로 한다.

결론: 레퍼런스 효과를 **복제하지 않고**, 같은 심리 효과를 내는 **우리 SFX 4종·모션 9종 안에서** 고른다. 없는 효과는 후속 주문.

## 8. 무료/로컬 모델 라우팅 (0원 우선, 유료는 승인 후)
| 단계 | 무료/로컬 선택 | 비고 |
|---|---|---|
| 구조·발성·효과 분석, 레코드 작성, 슬롯 매핑 | 로컬 Ollama `qwen3:14b`·`gemma4:12b`, Groq 무료 한도, NVIDIA NIM 무료 크레딧 | 텍스트만. 프롬프트·출력 JSON 을 `data/reference_db/raw/` 에 보관 |
| 단어 정렬(STT) | 로컬 WhisperX / faster-whisper | Python 3.10–3.13·`uv`. 첫 준비 수 GB |
| 이미지·B롤 | 집 PC 로컬 ComfyUI | 생성 모델 서비스 호출 없음 |
| TTS | Edge `ko-KR-SunHiNeural`·로컬 CosyVoice·Gemini `Kore` | 숫자 규칙·`ECON_TTS_SPEED` 1.0 |
| 최종 렌더 | `studio/fusion`(Remotion) 또는 ffmpeg | hypit 런타임 렌더는 선택 |
| 유료(Seedance·GPT Image·HypiHub) | **쓰지 않음** | 주열님 승인 + 예상 비용 1줄 후에만 |

참고: 이 PC 의 Python 은 3.14.3 이다. hypit 라이브 빌드 준비물은 Python 3.10–3.13 이라, 로컬 STT·런타임을 쓰려면 별도 3.13 이하 환경이 필요하다.

## 9. 변환 5단계
1. 레코드 읽기 → 2. 컷 역할 표(hook/evidence/turn/outlook → C1~C4) → 3. 대본 재작성(AI 티 제거, 숫자 한글 읽기) → 4. `storyboard_*.json` 골격 → 5. 게이트.
검증: `python -m ai_gateway.quality_gate`, **G5 ≥18%**, 첫 컷 0.6~1.2s, 평균 1.7s 이하, 4초 정지 0, G12/G13 회귀 없음, `studio.fusion.storyboard --lock` 통과.

## 10. 안전·비용·저작권
- 유료 호출은 **주열님 승인 후에만**. 호출 전 예상 비용 1줄을 적는다.
- `hypit` 프로젝트는 `D:\hypit-lab`(저장소 밖). 저장소 루트에서 `npm install` 하지 않는다.
- 비밀값(토큰·키) 커밋 금지. 로그인·키 입력 화면이 나오면 멈추고 보고.
- **레퍼런스 영상은 분석만**: 다운로드·재업로드·재배포 금지. 저장은 레코드 JSON 과 원문 메모까지. 벤치마크 채널 영상도 **분석 목적**이다.
- 기사 캡처·사진은 **출처 표기 + 보도 인용 범위**.
- 스킬 보안: 설치 시 skills.sh 평가에서 Gen=Safe, Socket=0 alerts, **Snyk=High Risk(4건)** 가 나왔다. 스킬은 에이전트 권한으로 실행되므로, 쓰기 전에 `https://skills.sh/hypit-ai/hypit/hypit/security/snyk` 를 검토한다.

## 11. 설치·점검 명령 요약 (이번 PC 실측)
| 명령 | 실측 |
|---|---|
| `npx -y skills@latest add hypit-ai/hypit -g -a claude-code -s hypit -y` | 성공. `~\.claude\skills\hypit` 에 복사(copied) |
| `npx -y skills@latest list -g` | `hypit` 이 Source `hypit-ai/hypit` 로 표시 |
| `npx -y @hypit/hypit@latest --version` | `0.3.8` |
| `npx -y @hypit/hypit@latest doctor` | 프로젝트 밖에서는 `CLI_ERROR No Hypit project was found; run inside a package.json with hypit.project set to true, or pass --project <directory>` |
| 업데이트 | `npx -y skills@latest update -g -y` (이번엔 실행 안 함) |
| 제거 | `npx -y skills@latest remove hypit -g -y` (이번엔 실행 안 함) |

## 12. 한계 (정직)
- 이번엔 실제 영상 1편을 hypit 로 렌더·분석하지 않았다. 레코드 예시는 우리 기존 스토리보드(816.28원) 사례다.
- `media_slots`·수집기·검증기는 규격만 있다. `FusionVideo.tsx` 는 `media` 요소를 아직 지원하지 않는다.
- `doctor` 는 hypit 프로젝트(`package.json` 의 `hypit.project`)가 있어야 돌아가는 것으로 확인됐고, 프로젝트를 만들지 않아 점검 결과는 못 얻었다.
- Python 3.14 라서 hypit 로컬 런타임·WhisperX 는 별도 환경이 필요하다. 첫 준비 비용(수 GB)이 있다.
- HypiHub·유료 모델은 미연결(미설정)이다.
