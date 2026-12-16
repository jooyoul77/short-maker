# #370 레퍼런스 3축 분석 + 성우 풀·톤 조절기 운영 설계 (설계 전용)

> 상태: 설계 문서. 코드·테스트·설치·렌더·유료 호출 없음. 구현은 `#371`부터 무료 체인(`studio.fallback_coder`)이 맡는다.
> 근거 표기: `파일:줄` = 이번 작업에서 직접 읽어 확인함 · `지시서` = 작업 지시서에 적힌 사실(재검증 안 함) · `미검증` = 확인하지 못함.

## 1. 한 줄 정의 + 현재 파이프라인 지도

한 줄: 벤치마크 영상·기사를 **3축 JSON(정본) + SQLite(색인)** 으로 쌓고, **점수로 오늘 주제 1개**를 뽑고, **HTML 시안 1장을 사람이 승인한 뒤에만** MP4를 굽는다. `hypit`은 분석기이지 대체 수단이 아니다.

| 단계 | 지금 있는 파일 (근거) | 이번에 새로 붙는 것 | 이번에 안 하는 것 |
|---|---|---|---|
| 수집(영상) | `studio/radar.py` 유튜브 검색·자막 (`지시서`, radar.py 는 이번에 안 읽음) · `studio/radar_db.py:21-24` `videos` 테이블 | `ref_videos` 후보 레코드 | 영상 다운로드 보관 |
| 수집(기사) | 없음 | `article_collect.py` (trafilatura 본문 + 캡처) | 언론사 전수 크롤링 |
| 키워드 수요 | `studio/tools/trend_keywords.py:217-228` `demand_score`·`supply_score` · `:269` `score()` (gap 내림차순) | `topics` 테이블과 연결 | 트렌드 수집 주기 변경 |
| 3축 분석 | 없음 (`hypit` 은 `#369` 에서 설치 예정) | 3축 레코드 `reference_db_v1` | 설치·실행 |
| DB | `studio/radar_db.py:20-34` `data/viral_radar.db` | `data/ref_pipeline.db` 를 **분리** 신설 | 기존 DB 스키마 변경 |
| 선정 | 없음 (`score()` 는 입력만 제공) | `select_rules_v1.json` + 점수식 (§6) | 자동 발행 |
| 스토리보드 | `studio/fusion/storyboard.py` `lock()` (`지시서`) | 차용 자료 슬롯 | 스토리보드 규격 변경 |
| 시안(HTML) | `studio/fusion/preview_html.py:13` `FRAMES`, `:32-62` `build()`·ack 버튼 | 확장점 4개 (§8) | 시안 UI 재작성 |
| 렌더·게이트 | `studio/fusion/render.py:23-40` `gate()` (H1) | 변경 없음 | — |
| TTS | `studio/pipeline/tts.py:39-40` edge `rate` 만 전달 · `studio/pipeline/gemini_tts.py:32-33` 모델·기본 음성 | 톤 조절기 (§7) | 로컬 TTS 설치 |
| 발행 | `youtube_uploader.py` (`지시서`) | 변경 없음 | — |

지시서 대비 정정 7건(근거 확인 결과):
1. `FRAMES` 는 `preview_html.py:13` (지시서 L18). `gate()` 는 `render.py:23-40` (지시서 L28-46).
2. `tts.py:40` 은 `rate` 만 넘긴다. **pitch 는 현 경로에 없다** → 피치 조절은 코드 변경이 필요하다.
3. `gemini_tts.py:34`·`:202-209`: 스타일 **문장은 프롬프트에 들어가지 않는다**(지시문 낭독 사고). 스타일은 `tag`(`pick_tag`)로만 준다. "스타일 지시문"은 쓸 수 없다.
4. 쿼터 계산: 키워드 3개 × 100 units × 2회 = 600 units/일 = **일 10,000 의 6%**(지시서 "3% 이내"는 1회분 기준).
5. `videos` 테이블 실제 컬럼은 지시서보다 많다(`subscribers`·`duration`·`ai_summary`·`raw_json` 포함, `radar_db.py:21-24`).
6. `gap` 은 음수가 될 수 있다(`demand`·`supply` 각각 0~100 클램프). 점수식에는 `max(0, gap)/100` 으로 쓴다.
7. `hypit_reference_workflow.md` 는 **없다**(`docs/guides/` 에 파일 없음). §3 의 키 목록은 지시서 인용만 쓰고, 원본 스키마는 `#369` 완료 후 확인한다.

## 2. 수집 (요구 1)

| 후보 | 판정 | 이유 (1줄) |
|---|---|---|
| `radar.py` 검색 + `viral_radar.db` (**발견**) | **채택** | 쿼터·캐시·DB가 이미 있다. 조회수 정렬로 후보를 찾는다. |
| `yt-dlp` (**확보**: 선정된 3~5편의 자막·오디오만) | **채택(제한)** | 발견 단계에 쓰면 호출·차단 위험이 커진다. 선정 후에만 쓴다. 오디오는 **분석용 임시 파일**로만 쓰고 분석 직후 삭제한다(보관 금지). |
| `trafilatura` (기사 본문·발행일·언론사 메타) | **채택** | 본문·메타를 한 번에 뽑는다. 국내 언론사 추출률은 `미검증`. |
| Playwright (기사 캡처 1장, 증빙용) | **채택(제한)** | 캡처는 출처 증빙에만 쓴다. **설치돼 있다**: `studio/requirements.txt:11` `playwright>=1.40`(집 PC 크롬 사용, 브라우저 다운로드 불필요) · 사용처 `scripts/littly_sync.py:236`. |
| `newspaper3k` | **기각** | 유지보수가 멈췄고 파이썬 3.10+ 에서 불안정하다 (`지시서`). |

- 필수 원칙: **영상은 분석 목적만. 재업로드·재배포·다운로드 보관 금지.** 저장물은 레코드 JSON과 원문 메모까지만. 썸네일·영상 프레임 저장 금지.
- 발견 → 확보 순서: `radar.py` 후보 20편 → 상위 3~5편만 `yt-dlp`. 기사 원문 전문은 저장하지 않고 `body_sha256` 만 둔다. 실행 결과는 `collect_runs` 에 남긴다.

## 3. 3축 분석·저장 (요구 2)

| 축 | 도구 | 산출 필드 (`reference_db_v1` 키, `지시서`) | 사람이 읽는 설명 | 우리가 못 옮기는 것 |
|---|---|---|---|---|
| ① 화면·자료 컷 | `hypit` (SVML 워크플로, `#369`) | `video_and_effects.*`, `borrowed_sources[]` | 컷 길이·전환·자막 위치·자료 화면 | 원본 연출의 모션 디테일 |
| ② 발성·강조·쉼 | `prosody-lens` (+Parselmouth 선택) | `voice_delivery.utterances[].stress[]`, `breath` | 어느 시점이 강하고 어디서 쉬는가 | 단어 단위 강세 (전사·정렬 없으면 불가) |
| ③ 차용 자료 | `yt-dlp` · `trafilatura` · Playwright 캡처 | `borrowed_sources[].provenance·credit_shown·license_pattern` | 어떤 사진·캡처를 어떻게 출처 표기했나 | 라이선스 확정 (분석만 가능) |

스키마 원본은 `#369` 의 `docs/guides/hypit_reference_workflow.md` §3-3 이다. 현재 파일이 없으므로 JSON 전체 복사는 하지 않는다.

**정직하게 짚는 한계 (prosody-lens 단어 귀속)**: prosody-lens 는 "피크의 순위"만 준다. 단어에 귀속하려면 전사·정렬이 필요하다.

- 대응 ⓐ 로컬 faster-whisper 단어 타임스탬프로 최근접 단어 귀속 (GPU·모델 추가, 정렬 오차) → **보류**.
- 대응 ⓑ `at`(ms) 시각만 저장, 단어명은 `null` (0원) → **권고**. 근거: 우리 TTS 는 단어 강세를 조절하지 못한다(`tts.py:40` 은 rate 만). 쓸 데 없는 귀속에 Whisper 를 붙이지 않는다.

**prosody-lens 붙이는 방식**: (a) 외부 레포 `D:\labs\prosody-lens` 를 CLI 로 호출(파이썬 버전·의존성 충돌, 외부 경로 의존) vs (b) `studio/tools/prosody_probe.py` 에 F0·강도·무음 구간 20~40줄 재구현(의존 0, 오프라인, 0원).
**권고: (b).** 필요한 값은 F0 피크·강도·무음 구간 3개뿐이다. 한국어 피치 정확도는 `미검증`이므로 `T4` 에서 샘플 1편으로 확인한다. 설치·실행은 **후속 주문**이다.

## 4. DB 스키마·저장 구조 (요구 5·핵심)

**원칙 (4줄)**
- JSON = **정본**(사람이 읽는 레코드 1건), SQLite = **색인·연결**.
- 레코드 경로: `data/reference_db/<platform>/<video_id>.json`. `index.json` 은 **파생물**이라 언제든 DB 로 재생성한다.
- 레코드의 **JSON sha256 을 DB(`ref_records.sha256`)에 저장**해 불일치를 잡는다. 스키마 버전은 `schema_version` 테이블에 둔다.
- DB 는 `data/ref_pipeline.db` 로 **신설**한다. `viral_radar.db` 와 섞지 않는다. 필요하면 `ATTACH ... AS radar` 로 읽기 전용만 쓴다(`trend_keywords.py:231-243` 과 같은 `mode=ro` 패턴).

**DDL 초안**

```sql
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS schema_version(id INTEGER PRIMARY KEY CHECK(id=1), version TEXT NOT NULL, applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ref_videos(video_id TEXT PRIMARY KEY, platform TEXT NOT NULL, channel TEXT, title TEXT, views INTEGER, uploaded TEXT, collected_at TEXT NOT NULL, viral_score REAL);
CREATE TABLE IF NOT EXISTS ref_records(video_id TEXT NOT NULL REFERENCES ref_videos(video_id), record_path TEXT NOT NULL, sha256 TEXT NOT NULL, analyzed_by TEXT, confidence REAL, created_at TEXT NOT NULL, PRIMARY KEY(video_id, record_path));
CREATE TABLE IF NOT EXISTS ref_cuts(video_id TEXT NOT NULL REFERENCES ref_videos(video_id), idx INTEGER NOT NULL, role TEXT, sec REAL, chars INTEGER, shot TEXT, PRIMARY KEY(video_id, idx));
CREATE TABLE IF NOT EXISTS voice_utterances(video_id TEXT NOT NULL REFERENCES ref_videos(video_id), idx INTEGER NOT NULL, start_ms INTEGER, end_ms INTEGER, stress_json TEXT, PRIMARY KEY(video_id, idx));
CREATE TABLE IF NOT EXISTS articles(url_hash TEXT PRIMARY KEY, url TEXT NOT NULL, outlet TEXT, published TEXT, title TEXT, fetched_at TEXT NOT NULL, body_sha256 TEXT);
CREATE TABLE IF NOT EXISTS borrowed_sources(id INTEGER PRIMARY KEY AUTOINCREMENT, video_id TEXT REFERENCES ref_videos(video_id), kind TEXT, provenance TEXT, license_pattern TEXT, asset_path TEXT, asset_sha256 TEXT NOT NULL, credit_text TEXT);
CREATE INDEX IF NOT EXISTS ix_borrowed_asset ON borrowed_sources(asset_sha256);
CREATE TABLE IF NOT EXISTS topics(topic_id TEXT PRIMARY KEY, keyword TEXT NOT NULL, day TEXT NOT NULL, score REAL, score_json TEXT, state TEXT NOT NULL DEFAULT 'candidate', UNIQUE(keyword, day));
CREATE TABLE IF NOT EXISTS topic_articles(topic_id TEXT REFERENCES topics(topic_id), url_hash TEXT REFERENCES articles(url_hash), PRIMARY KEY(topic_id, url_hash));
CREATE TABLE IF NOT EXISTS topic_refs(topic_id TEXT REFERENCES topics(topic_id), video_id TEXT REFERENCES ref_videos(video_id), PRIMARY KEY(topic_id, video_id));
CREATE TABLE IF NOT EXISTS our_videos(our_id TEXT PRIMARY KEY, topic_id TEXT REFERENCES topics(topic_id), storyboard_path TEXT, sb_sha256 TEXT, ack_path TEXT, ack_at TEXT, mp4_path TEXT, youtube_id TEXT, published_at TEXT, views_24h INTEGER);
CREATE TABLE IF NOT EXISTS collect_runs(run_id TEXT PRIMARY KEY, kind TEXT, started_at TEXT, n_new INTEGER, n_dup INTEGER, quota_used INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS select_runs(run_id TEXT PRIMARY KEY, day TEXT, input_n INTEGER, picked_topic_id TEXT, rules_version TEXT);
```

**연결 관계 (1줄 그림)**: `articles → topic_articles → topics ← topic_refs ← ref_videos → ref_records / ref_cuts / voice_utterances / borrowed_sources`, `topics → our_videos` (발행 이력 → 다음 선정의 성과 입력).

- 차용 자료는 `asset_sha256` 으로 **재사용을 감지**한다. 같은 사진이 최근 2편 안에 다시 나오면 선정에서 감점한다(§6). 유니크 제약은 걸지 않는다. 재사용을 막는 게 아니라 **감지**가 목적이기 때문이다.

**무결성 (3줄)**
- `PRAGMA journal_mode=WAL`, `foreign_keys=ON` 을 연결 때마다 건다(`radar_db.py:50` 과 같은 방식).
- **레코드 없는 DB 행 금지**: JSON 쓰기 → 성공 확인 → DB upsert 를 한 트랜잭션 순서로 한다.
- 백업은 `data/backup/` 로테이션(`radar_db.BACKUP_KEEP=20` 과 같은 방식, `radar_db.py:18` 참고).

## 5. 수집 주기·중복 (요구 6)

| 작업 | 주기 | 시각 (KST) | 실행 | 1회 상한 | 쿼터 |
|---|---|---|---|---|---|
| ① 유튜브 후보 갱신 | 1일 2회 | 07:10 · 19:10 | `radar.py search`, 키워드 2~3개 | 상위 20편만 후보 레코드 | 300 units/회 → 600/일 = 일 10,000 의 **6%** |
| ② 기사 수집 | 1일 2회 | 07:20 · 19:20 | 트렌드 상위 5개 × 언론사 3곳, trafilatura 본문 + 캡처 1장 | 기사 15건 | 쿼터 없음(요청 수만 제한) |
| ③ 심층 분석 (hypit·prosody) | 1일 1회 | 21:30 (발행 후) | 그날 채택 안 된 후보 2편만 | 2편 | 로컬 자원 (GPU 는 §7 뮤텍스 적용) |
| ④ 파생 지표 갱신 | 1일 1회 | 07:00 | `our_videos.views_24h` 갱신 | 발행 편 전체 | API 조회 1회/편 |

- 중복 키 표

| 대상 | 키 | 정규화 |
|---|---|---|
| 영상 | `video_id` | 그대로 |
| 기사 | `url_hash` (= sha256 of `url`) + `body_sha256` | `utm_*`·`amp`·쿼리 파라미터 제거 |
| 사진·캡처 | `asset_sha256` | 파일 바이트 기준 |
| 주제 | `(keyword 정규화, day)` | 공백·대소문자·특수문자 제거 |

- 규칙 1줄: 같은 키가 있으면 **갱신만** 한다. 조회수는 `views` 를 덮지 않고 **스냅샷 컬럼**(`collected_at` 기준)으로 쌓는다.
- 시각 근거 1줄: 07:10 과 19:10 은 12시간 간격이라 `radar.CACHE_HOURS`(`studio/radar.py:30` = 6h)·`trend_keywords.COOLDOWN_HOURS`(`studio/tools/trend_keywords.py:19` = 6h)를 넘어 항상 신규 조회가 된다.
- 스케줄러는 **기존 Windows 작업 스케줄러 `.bat` 방식**(`지시서`: `26_install_worker_task.bat` 계열)을 재사용한다. 새 스케줄러는 도입하지 않는다.

## 6. 발행 키워드 선정 규칙 (요구 7)

**점수식 1개** (0~100, 결정론적, 항목별 근거 출력). 가중치 합 = 1.00.

| 항 | 가중치 | 계산 (각 항 0~1 클램프) |
|---|---|---|
| 급상승 | 0.30 | `r = (views/(hours+2)^1.3) ÷ 채널 중위값`, 항 = `min(1, r/3)` (3배면 만점, `지시서` 외 내 설정값) |
| 기사량 | 0.20 | 24시간 내 **서로 다른 언론사 수 ÷ 5** |
| 채널적합 | 0.20 | 우리 채널 주제 태그 일치 비율 (태그 사전 필요, `미검증`) |
| 빈집 | 0.15 | `max(0, gap) / 100`, `gap` 은 `trend_keywords.score()` |
| 신선도 | 0.10 | `1 - hours_since_publish / 72` (0~1 클램프) |
| 과거성과 | 0.05 | 최근 10편 `views_24h` 중위 대비 배수 (데이터 없으면 0.5 중립) |
| 감점 | 최대 −10 | 같은 카테고리 최근 3일 발행 시 −10, 재사용 차용 자료 1건당 −5 |

**하드 게이트 (점수와 무관하게 탈락)**

| # | 게이트 | 판정 근거 |
|---|---|---|
| P1 | 검증 가능한 실데이터 수치 1개 이상 | 기사 본문 또는 영상 자막에 수치 |
| P2 | 차용 자료 출처·라이선스 확보 | `borrowed_sources.provenance`·`license_pattern` 존재 |
| P3 | 우리가 이미 다룬 주제 (30일) 중복 아님 | `our_videos` + `topics` 조회 |
| P4 | 저작권 위험 없음 (음원·영상 재사용) | `license_pattern` 이 재사용 금지면 탈락 |
| P5 | 1편 = 1개념 | 사람이 `topics.state` 에서 확인 (자동 판정 아님) |

> 게이트 이름은 **P1~P5(선정 게이트)** 로 쓴다. `quality_gate` 의 G5(12칸 ≥18%)·G12/G13, 시안 ack 게이트 H1 과 이름이 겹치지 않게 하기 위해서다.

**출력 규격**
- `data/reference_db/picks/<YYYY-MM-DD>.json` = 상위 3개 + 항목별 점수 분해 + `why`(1줄) + `picked`(1개 또는 `null`).
- 규칙·가중치는 `data/reference_db/select_rules_v1.json` 에 둔다(코드 수정 없이 조정).
- **임계값 미달이면 "오늘은 발행 보류"를 정상 결과로 둔다.** 억지 발행은 금지한다.
- 이 점수는 **참고용 순위**다. 최종 채택은 주열님 확인이다(발행은 사람 몫).

## 7. 성우 풀 + 음성 톤 조절기 (요구 3)

**3단계 (지금 → 다음 → 확장)**

| 단계 | 엔진 | 조절 가능 항목 | 비용 | 상태 |
|---|---|---|---|---|
| T0 | edge-tts (`ko-KR-SunHiNeural`·`ko-KR-InJoonNeural`·`ko-KR-HyunsuMultilingualNeural`) | `rate` · 문장 분리 · 무음 삽입(쉼) · `pronunciation_dict.json` 치환 | 0원 | 현 경로는 `rate` 만 (`tts.py:40`). pitch 는 코드 추가 필요 |
| T1 | Gemini TTS `gemini-3.8-flash-tts` (모델당 10회/일) | 스타일 **태그**(`pick_tag`) · 음성 ID · 폴백 사다리 | 무료 티어 한도 내 0원 | `ko-kr-podcaster-4` 는 **미검증** (아래) |
| T2 | 로컬 GPU: Fish Speech vs IndexTTS-2.5 | 음색·클로닝 | 0원 (전기·VRAM) | **1편 A/B(같은 대본 10문장) 귀 판정 후** 채택 |

- **edge-tts 의 SSML `<break>`**: edge-tts 라이브러리가 text 를 XML escape 하는지 `미검증`. 그래서 "SSML 로 쉼을 넣는다"고 쓰지 않는다. 쉼은 **문장 분리 + 무음 파일 삽입**으로 구현한다(`tts.py:23` `GAP_MS=80` 방식을 프리셋으로 확장).
- **Gemini 스타일**: 스타일 문장은 프롬프트에 넣지 않는다(`gemini_tts.py:34`, `:202-209`). 감정은 태그로만 준다. 태그 목록에 없는 톤은 만들 수 없다.
- **`ko-kr-podcaster-4` 주의**: 작업 지시서는 이것을 Gemini 3.8 **확장 음성 라이브러리 ID**(서울 한국어·여성)로 기재했고, 3.8 TTS 는 Interactions API 로 부른다고 했다(`지시서`, 웹 확인 인용·이번에 재검증 안 함). 우리 `gemini_tts.py` 는 `generateContent` + `prebuiltVoiceConfig.voiceName`("Kore") 경로라 **확장 ID 가 그 경로에서 먹는지는 미검증**이다.
- **T1 프로브**: 1회 실측으로 성공 / 400 / 404 를 구분한다. 결과에 따라 폴백 사다리를 정한다: `podcaster-4` → `Kore` → edge `SunHi`.
- **T2 VRAM 목표**: 12GB 중 **모델 상주 6GB 이하**. Fish Speech·IndexTTS-2.5 의 한국어 품질·VRAM 실측은 모두 `미검증`.

**성우 풀 레지스트리** `data/voice_pool_v1.json`

| 필드 | 뜻 |
|---|---|
| `id` | 풀 내부 식별자 (예: `sunhi_anchor`) |
| `engine` | `edge` · `gemini` · `local` |
| `voice_id` | 엔진별 음성 ID |
| `rate` · `pitch` | 기본 속도·피치 (pitch 는 T0 에서 코드 추가 후 사용) |
| `tone_preset` | `단호` · `경계` · `안도` · `궁금` 중 기본값 |
| `register` | `news_anchor` · `podcast` · `casual` |
| `channels[]` | 쓸 수 있는 채널 목록 |
| `sample_path` | A/B 샘플 wav 경로 (없으면 `null`) |
| `license` | 라이선스 식별자 |
| `commercial_ok` | 상업 사용 가능 여부 (불명이면 `false`) |
| `ab_score` | 귀 판정 점수 (미판정이면 `null`) |
| `note` | 자유 메모 |

예시 3행

| id | engine | voice_id | rate | pitch | register | channels | commercial_ok |
|---|---|---|---|---|---|---|---|
| `sunhi_anchor` | edge | `ko-KR-SunHiNeural` | `+15%` | `+3Hz` | news_anchor | econ | true (`ai_gateway/econ_voice.py:26` 기본값) |
| `injoon_talk` | edge | `ko-KR-InJoonNeural` | `+10%` | `+0Hz` | casual | stats | `미검증` → `false` |
| `podcaster4_trial` | gemini | `ko-kr-podcaster-4` | — | — | podcast | 없음 | `미검증` → `false` |

**톤 조절기 API 계약** (구현은 `#371` 이후, 아래는 계약만)

```python
# studio/pipeline/tone.py (계약. 구현 금지 상태)
def tone(text: str, preset: str) -> list[tuple[str, str, str, int]]:
    """문장 단위로 쪼개 (segment, rate, pitch, pause_ms) 목록을 돌려준다.
    preset: '단호' | '경계' | '안도' | '궁금' 중 하나. 그 외 값이면 ValueError.
    - segment: 문장 1개(40자 초과면 ',' 에서 한 번 더 쪼갠다)
    - rate: '+0%' 형식. 허용 범위 -20%~+20%. (ECON_TTS_SPEED 1.0 기준, 1.2배 초과 금지)
    - pitch: '+0Hz' 형식. 현재 edge 경로에 미연결(§1 정정 2)
    - pause_ms: 이 segment 뒤에 넣을 무음 길이. 0~400
    """
```

| 프리셋 | 쉼 (pause_ms, 문장 끝) | rate | pitch (Hz) | 문장 분리 |
|---|---|---|---|---|
| 단호 | 160 | +0% | +0 | 짧게 (마침표마다) |
| 경계 | 240 | −5% | −2 | 쉼표에서도 분리 |
| 안도 | 240 | −5% | +2 | 마침표마다, 끝 문장 뒤 400 |
| 궁금 | 80 | +5% | +4 | 질문형 끝에서 분리 |

- 바꿀 수 있는 것은 **쉼·문장 분리·rate·pitch 세 가지뿐**이다. 단어 강세·호흡은 바꾸지 않는다(§9).
- 프리셋 4개의 수치는 **내 초안**이다. 귀 게이트(주열님) 전에는 `미검증`이다.

**VRAM 충돌 방지 규칙** (요구 3의 절반)
1. GPU 작업은 **단일 뮤텍스** `output/worker/gpu.lock` 으로 잠근다(`gitlock.push_lock` 과 같은 파일락 패턴).
2. TTS → 렌더는 **순차**다. 동시 실행 금지(Remotion 은 Chromium GPU 사용).
3. 시작 전 `python -m ai_gateway.vram_guard` 로 Ollama 를 언로드한다(`ai_gateway/vram_guard.py`, `지시서`).
4. 로컬 TTS 는 Ollama 와 **동시 기동 금지**. TTS 가 끝나면 프로세스를 종료한다(모델 상주 금지).
5. 실패·OOM 시 **edge 폴백 1회** 후 중단한다. 재시도 루프는 금지.

## 8. HTML 시안 → 렌더 연결 (요구 8)

**이미 있는 것** (먼저 못 박는다): `preview_html.py` 는 시안 갤러리다(`:1` 주석, `:32-62` `build()`, `:62` "이 시안으로 렌더" 버튼이 ack JSON 을 내려받게 한다). `render.py:23-40` `gate()` 가 H1 게이트다(ack 없음 / `schema != ack_v1` / `sb_sha256` 불일치 / `approved_at < storyboard mtime` → 거부).

**확장점 4개만 추가한다**

| # | 현재 | 확장 |
|---|---|---|
| ① | `FRAMES = (60,117,…,504)` 하드코딩 (`preview_html.py:13`) | 스토리보드 `cuts[]` 의 중앙 프레임에서 계산 (뉴스 4컷이면 8장) |
| ② | 차용 자료 표시 없음 | 시안에 **차용 자료 카드** 추가: `media_slots` 의 실사진·기사 캡처 + `credit`·`license` 표시 |
| ③ | ack 에 `id`·`sb_sha256` 만 있음 (`:53-54`) | ack 에 `picked_topic_id`·`record_id` 추가 (어느 레코드에서 왔는지) |
| ④ | 선정 근거 없음 | 시안 상단에 **선정 점수 + `why` 1줄** (§6) |

**흐름 (8단계)**

```
후보(radar·article) → 레코드(ref_records) → 주제 선정(picks) → 스토리보드(storyboard.lock)
  → props → stills 8장(npx remotion still) → preview.html(눈으로 확인)
  → 주열님 ack 버튼 → render.py(H1 통과 시) → quality_gate(G5·G12·G13)
```

**ack 없이는 렌더가 물리적으로 거부된다** (`render.py:25-26` 이 `ack 없음` 으로 막는다).

**함정 (2줄)**
- `approved_at` 을 스토리보드 mtime 과 비교하므로, **파일을 복사·재생성한 뒤에는 기존 ack 를 재사용할 수 없다** (`render.py:38-39`).
- ack 는 **사람이 버튼으로 받은 것만** 인정한다. 스크립트가 ack JSON 을 직접 써서 넘기는 것은 금지.

## 9. 병목·위험 2가지 + 해결책 (요구 4)

**위험 ① GPU/VRAM 경합** (로컬 TTS · Remotion · Ollama)
- 해결: §7 단일 뮤텍스 + 순차 실행 + `vram_guard` + 실패 시 edge 폴백 1회.
- 탐지 지표: 렌더 실패 로그의 `out of memory` 문자열, TTS 첫 문장 latency 급증.

**위험 ② "발성은 뜯었는데 우리 TTS 가 못 내는 것"** (피치 미세조정·단어 강세·호흡)
- 해결: 레퍼런스 충실도를 목표로 삼지 않는다. **옮길 수 있는 3개(쉼·문장 분리·rate/pitch)만** 옮긴다.
- 나머지는 `remotion_mapping.not_carried[]` 에 이유와 함께 남긴다.
- 최종 판정은 **귀 게이트**(주열님)로 한다.

그 외 짧게
- 무료 한도(모델당 10회/일): 초과 시 edge 폴백. 429 기록은 `studio/state/gemini_quota.json`(`gemini_tts.py:13`). 기사 캡처는 증빙용만, 라이선스 불명이면 P2 탈락.
- API 쿼터 일 6%(§5). 소진 시 발견 단계만 건너뛰고 기존 레코드로 선정한다.

## 10. `#371` 이후 구현 순서 (요구 4 후반)

| T# | 제목 | 새 파일 / 수정 파일 | 한 일 | 테스트 계약 | 선행 | 예상 규모 (≤1 코더 주문) |
|---|---|---|---|---|---|---|
| T1 | 레퍼런스 DB 규격·upsert | 새: `studio/tools/ref_db.py`, `tests/test_370_ref_db.py` | §4 DDL 생성, JSON 쓰기 → DB upsert, sha256 저장 | 빈 DB 생성 · 같은 키 갱신 · FK 위반 거부 | 없음 | 소 |
| T2 | 영상 후보 수집 어댑터 | 새: `studio/tools/ref_collect.py`, `tests/test_370_ref_collect.py` | `viral_radar.db` 를 `mode=ro` 로 읽어 후보 JSON 만 낸다 (다운로드 없음) | 읽기 전용 확인 · 상위 20편 제한 · 중복 키 갱신 | T1 | 소 |
| T3 | 기사 수집 | 새: `studio/tools/article_collect.py`, `tests/test_370_article_collect.py` | trafilatura 본문·메타 + Playwright 캡처 1장 | URL 정규화 · body_sha256 · 캡처 경로 저장 (네트워크 mock) | T1 | 중 |
| T4 | 발성 프로브 | 새: `studio/tools/prosody_probe.py`, `tests/test_370_prosody_probe.py` | F0 피크·강도·무음 구간 검출, parselmouth 없으면 degrade | 무음 파일 → 구간 0개 · parselmouth 없을 때 예외 없음 | T1 | 소 |
| T5 | 레코드 빌더·검증기 | 새: `studio/tools/ref_record.py`, `tests/test_370_ref_record.py` | 스키마 assert + `index.json` 재생성 | 필수 키 누락 시 실패 · index 재생성 결정론 | T1, T4 | 중 |
| T6 | 톤 조절기 | 새: `studio/pipeline/tone.py`, `tests/test_370_tone.py`; 수정: `studio/pipeline/tts.py` | §7 계약 구현, edge 어댑터에 pitch 연결 | 문장 분리 · pause_ms 범위 · 1.2배 초과 거부 | 없음 | 중 |
| T7 | podcaster-4 프로브·폴백 사다리 | 새: `studio/pipeline/voice_probe.py`, `tests/test_370_voice_probe.py` | 1회 실측(유료 0), 성공/400/404 분류 | 분류 함수 단위 테스트 (실호출은 수동 1회) | T6 | 소 |
| T8 | GPU 뮤텍스 + 로컬 TTS 어댑터 + preview 확장 | 수정: `studio/fusion/gpu.py`, `studio/fusion/preview_html.py`; 새: `studio/pipeline/local_tts.py`, `tests/test_370_gpu_lock.py` | §7 뮤텍스, 로컬 TTS 플래그 off 기본, §8 확장점 ①~④ | 뮤텍스 중복 획득 거부 · 플래그 off 시 미호출 · ack 필드 존재 | T6, T7 | 대 (분할 권장) |

- 완료 조건: 각 T는 **`pytest` 통과 + 실제 산출물 1건(파일 경로)** 이 있어야 완료다.
- 1줄: **T1~T3 는 GPU 0 · 네트워크 최소**. **T8 은 주열님 승인 후**에만 착수한다.
- 실행 순서: T1 → (T2 · T4 · T6 병행) → T3 · T5 → T7 → T8.

## 11. 하지 않는 것 / 미검증 (정직)

**하지 않은 것**: 수집기·검증기 코드(T1~T8, `#371` 이후), `prosody-lens`·`hypit` 설치·실행, `podcaster-4` 실호출, 로컬 TTS 설치, 웹 검색·다운로드·렌더·TTS 합성·유료 호출, BGM 추가(현재 뉴스 템플릿엔 BGM 없음, `지시서`).

**미검증 목록**
1. 확장 음성 ID(`ko-kr-podcaster-4`)의 `generateContent` 호환.
2. Fish Speech · IndexTTS-2.5 의 한국어 품질·VRAM 실측.
3. prosody-lens(또는 `prosody_probe`)의 한국어 피치 정확도.
4. trafilatura 의 국내 언론사 본문 추출률.
5. edge-tts 의 text XML escape 여부(SSML `<break>` 가능 여부).
6. `hypit_reference_workflow.md` 의 §3-3 스키마 (파일 자체가 아직 없음).

**문서 자신의 한계**: 이 문서는 **설계**이고 코드는 `#371` 부터 무료 체인으로 만든다. 수치(프리셋 값, 점수 가중치, 3배 상한)는 초안이며 실데이터로 조정해야 한다.
