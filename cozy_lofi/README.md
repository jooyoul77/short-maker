# Cozy Block Lofi 1호기

LLM이 설계하고 봇이 마인크래프트에서 아늑한 집을 한 블록씩 짓는 장면에, 직접 합성한 로파이 음악을 입혀 롱폼(15~60분) 영상을 만드는 파이프라인.

```
cozy_lofi/
├─ start_server.bat          ① 로컬 Paper 1.21.11 서버 (처음 실행 시 서버·Java 자동 다운로드)
├─ cozy_session.bat          ③ 원클릭: 녹화 → 봇 건축 → 완성 장면 → 30분 로파이 영상
├─ pack_video.py             녹화(gdigrab) / 합성(pack) / 원클릭(session)
├─ server/setup_server.py    server.jar + 휴대용 JRE 21 + eula·server.properties·ops.json 자동 구성
├─ bot/
│  ├─ build_bot.js           건축 봇 (지면은 걸어서, 벽·지붕은 비행, 블록마다 결과 검증)
│  ├─ design_blueprint.js    LLM 설계 (Ollama 자동 감지 → Gemini 폴백 → 실패 시 cozy_cabin)
│  ├─ lib/blueprint.js       청사진 스키마 cozy-blueprint/v1 (ops → 블록 목록, 다중 봇 분할)
│  ├─ lib/llm.js · lib/camera.js
│  ├─ blueprints/cozy_cabin.json   검증된 기본 오두막 (394블록)
│  └─ selftest.js            오프라인 테스트
└─ audio/
   ├─ make_lofi_bgm.py       로파이 BGM 생성기 (numpy + ffmpeg, 외부 음원 0개)
   └─ samples/cozy_lofi_3min_seed7.mp3   테스트 샘플 3분
```

---

## 퇴근 후 3단계 (주열님용)

### 1. 서버 켜기
`cozy_lofi\start_server.bat` 더블클릭 → 검은 창에 `Done (…s)!` 이 뜨면 준비 완료. 이 창은 녹화가 끝날 때까지 켜 두세요.

> **처음 한 번만:** 서버 창에 `op 내마크닉네임` 입력 후 엔터 (`/tp`·관전 모드 명령을 쓰려면 OP 권한이 필요합니다).

### 2. 정품 런처로 접속하고 카메라 잡기
1. 마인크래프트 런처 → **설치 설정 → 새 설치 → 버전 `1.21.11`** 선택 → 플레이
2. 멀티플레이 → 직접 연결 → `127.0.0.1:25565`
3. 채팅(T)에 차례대로 입력:
   ```
   /gamemode spectator
   /tp @s 22.1 -45.3 -9.9 135 22.7
   ```
   두 번째 줄은 `cozy_lofi\camera_shots.txt` 의 **hero_se(남동 45°)** 좌표입니다. 다른 각도 4개도 그 파일에 있습니다.
4. **F1** 로 HUD를 숨기고, 창 모드 그대로 1920×1080 크기로 둡니다 (아래 "녹화 팁" 참고).

### 3. 녹화 시작
`cozy_lofi\cozy_session.bat` 더블클릭. 나머지는 자동입니다.
- 마인크래프트 창 녹화 시작 → 봇 접속 → 부지를 비우고 오두막을 새로 지음 (약 2~3분, 블록마다 검증)
- 완공 후 150초 동안 완성된 집을 더 녹화 → 봇은 하늘로 날아가 퇴장
- 건축 구간은 6배속 타임랩스, 완성 장면은 30분까지 반복, 30분짜리 로파이를 새로 만들어 합성
- 결과: `cozy_lofi\output\cozy_lofi_날짜.mp4` (1920×1080 60fps) + 유튜브 챕터가 들어간 `.description.txt`

옵션 예시:
```bat
cozy_session.bat --minutes 60
cozy_session.bat --bot-args "--mood night_lantern"         :: 초저녁 랜턴 (sunset_cozy 기본 · rainy_lofi 비)
cozy_session.bat --bot-args "--design 작은숲속카페"          :: LLM이 새로 설계한 건물
cozy_session.bat --game-audio 0.25                          :: (OBS처럼 소리가 있는 녹화일 때) 게임 소리 섞기
```

---

## 개별 도구

- live_i2v_forest.py  #317 숲길 시안 → Wan 2.2 5B I2V 8초 심리스 루프(1920x1080·자작 앰비언스 8초) — 본편 렌더·업로드 없음
- make_cozy317_thumb.py  #317 숲길 시안 → 썸네일 1장(1280x720, 3단어 타이틀) / `--scene rain_attic` = 벤치마크 A안(소문자 `rainy attic`)
- rain_attic_ep.py  시안 A 「비 오는 다락방 창가」 8시간 본편 + 45·60·90초 쇼츠 (벤치마크 A안, 업로드 없음)

### 서버
- `python server\setup_server.py [마크닉네임]` — 다시 구성. 닉네임을 주면 ops.json 에 미리 OP 등록 (서버 재시작 후 적용).
- 설정: `online-mode=false`(봇 접속용, `127.0.0.1` 에만 열림), `gamemode=creative`, `difficulty=peaceful`, 평지(meadow 바이옴), `spawn-protection=0`.
- 시간·날씨는 봇이 접속할 때 `--mood` 대로 고정합니다(`bot/lib/mood.js`): `advance_time false`, `time set 12500/14000/13000`, `advance_weather false`, `spawn_mobs false`, `log_admin_commands false` (봇의 명령이 녹화 화면 채팅에 뜨지 않게). 1.21.11 부터 게임룰 이름이 snake_case 로 바뀌었고, 봇은 버전에 따라 알아서 고릅니다.

### 건축 봇 (`cd bot`)
| 명령 | 설명 |
|---|---|
| `node build_bot.js` | 기본 오두막 건축 (이미 있는 블록은 건너뜀 → 중단 후 이어 짓기 가능) |
| `node build_bot.js --clear --delay 300` | 부지를 비우고 느긋하게 새로 짓기 (영상용) |
| `node build_bot.js --design "cozy greenhouse"` | LLM 설계 → 검증 → 건축 |
| `node build_bot.js --bots 3` | 봇 3대가 층마다 구역을 나눠 협동 건축 |
| `node build_bot.js --wait-for-viewer` | 녹화자가 접속할 때까지 기다렸다가 15초 뒤 시작 |
| `node build_bot.js --mood-only` / `--camera-only` / `--clear-only` | 분위기만 적용 / 카메라 좌표만 출력 / 부지만 비우기 |
| `node build_bot.js --mood sunset_cozy` | 분위기: `sunset_cozy`(기본, 12500 노을) · `night_lantern`(14000 초저녁) · `rainy_lofi`(13000 + 비). 화별 무드는 `run_episodes.py` |
| `node build_bot.js --time 15000` | 무드의 시간만 덮어쓰기 (15000 밤 · 23000 새벽) |
| `node build_bot.js --decorate-only` / `--no-surroundings` / `--redecorate` | 조경만 적용 / 조경 없이 건축 / 이미 꾸민 부지에 한 번 더 |

- 주변 조경(`bot/lib/surroundings.js`, 기본 on): 건축 전에 건물 바깥 3~24칸에 참나무·자작나무(8칸 밖), 풀·고사리·꽃, 이끼 낀 조약돌·자갈 오솔길(정면에서 출발), 울타리+랜턴 가로등, 연못(수련잎·사탕수수)을 놓습니다. 건물+여유 2칸·이웃 부지는 건드리지 않고, 메인 카메라 시선 통로에는 나무를 두지 않습니다. 같은 건물은 항상 같은 조경(시드 = 청사진 이름), 부지당 1회(`sites.json` 의 `decor`). 조경을 켜면 새 부지는 이웃 조경 반경(27칸) 밖에 잡힙니다.

- 위치: 청사진 이름별로 `logs/sites.json` 에 저장됩니다. 같은 건물은 같은 자리에, 새 건물은 겹치지 않게 옆 부지에 짓습니다 (`--origin x,y,z` / `--new-origin`).
- 설치 방식: 상태값이 없는 단순 블록은 봇이 손으로 직접 설치하고, 방향·연결 상태가 필요한 블록(계단·통나무 축·문·유리판·랜턴)과 실패한 블록은 `/setblock` 으로 놓습니다. 매 블록 놓은 뒤 결과를 확인하고, 끝나면 전체를 다시 대조합니다.
- 로그: `logs/build_*.log`, 블록별 이동/설치 시간은 `set COZY_DEBUG=1` 후 실행하면 남습니다.

### 어린왕자 작은 행성 월드 (Phase 31)
무한 평지 대신 노을 하늘 위에 떠 있는 둥근 섬(B-612) 위에 짓습니다. 화가 늘 때마다 위성 행성이 옆에 떠오르고 다리로 이어집니다.

```bat
:: 1) 서버를 공허(Void) 월드로 전환 (월드 폴더 cozy_planet, 기존 평지 cozy_world 는 그대로 남음) → 서버 재시작
studio\.venv\Scripts\python.exe cozy_lofi\server\setup_server.py --world planet --config-only
:: 되돌리기: --world flat --config-only
:: 2) 1화: 행성 섬 + 오두막 + 유리 덮개 장미 (server.properties 가 공허면 자동으로 행성 모드)
cd cozy_lofi\bot && node build_bot.js --mood sunset_cozy
```

| 옵션 | 설명 |
|---|---|
| `--planet` / `--no-planet` | 행성 모드 강제 켜기 / 끄기 (기본: 공허 월드면 자동) |
| `--planet-only` / `--rebuild-planet` | 행성(과 다리)만 만들고 종료 / 이미 만든 행성 다시 생성 |
| `--new-origin` | 다음 위성 행성에 짓기 (2화 = 동쪽 나무 현수교, 3화 = 서쪽 돌다리, … 10부작 슬롯 `lib/planet.js` `SLOTS`) |
| `--eco auto\|cabin\|cafe\|greenhouse\|none` | 완공 후 생태계 (기본 auto = 청사진 이름·테마로 결정) |
| `--cam-drift tour\|sway --drift-seconds 150` | 완공 후 카메라: 전체 행성 ↔ 장미·모닥불 클로즈업을 부드럽게 오가거나(tour) 아주 느린 좌우 호(sway). 끝나면 정확히 처음 자세 → 반복 재생 이음매 없음 |

- 지형(`bot/lib/planet.js`): 본 행성 중심 (0,120,0) 반경 24(건물이 크면 최대 26), 윗면 y=120 잔디 + 완만한 언덕(건물 자리는 평평), 밑면은 흙 → 돌 → 심층암으로 둥글게 깎여 y=112 까지. 가장자리에 보이지 않는 방벽(barrier) 2칸 → 동물이 떨어지지 않음. 위치 기록은 `logs/planets_cozy_planet.json`·`logs/sites_cozy_planet.json`.
- 생태계(`bot/lib/ecosystem.js`): 1화 유리 덮개 속 붉은 장미(양귀비)·참나무·꽃·풀·연못(+청사진의 마당 모닥불) / 2화 자작나무·벌집·꿀벌 4·고양이 1 / 3화 꽃밭·벌집·꿀벌 3 추가·여우 1. 생물은 모두 `PersistenceRequired:1b` + 태그 `eco_<청사진>` (다시 실행하면 지우고 다시 소환 → 중복 없음).
- 카메라: `hero_se` 는 행성 지름의 약 2.8배 거리·높이 +13 에서 내려다봐 둥근 밑면 실루엣과 하늘이 함께 보입니다. `under_glow` 는 밑면을 올려다보는 노을 역광, `rose_close`·`campfire_close` 는 클로즈업.

### LLM 설계 (`node design_blueprint.js --theme "..."`)
1순위 로컬 Ollama(`127.0.0.1:11434`)에서 설치된 모델을 자동으로 고릅니다 (qwen2.5 → qwen3.5 → … 순서, `COZY_OLLAMA_MODEL` 로 지정 가능). 꺼져 있으면 `GEMINI_API_KEY`(cozy_lofi/.env → studio/.env 순서로 찾음)로 Gemini를 씁니다. 결과는 블록 이름·상태·크기를 검증하고, 틀리면 오류를 알려 주며 최대 3회 다시 요청합니다. 그래도 안 되면 cozy_cabin 을 씁니다.
검증 결과: qwen3.5:9b 가 숲속 카페(502블록)를 1회 만에 통과했고(92초), 실제 건축 후 502/502 일치했습니다.

**청사진 스키마 `cozy-blueprint/v1`** — 상대좌표, y=0 = 잔디 위 첫 층, +z = 남쪽(정면). 뒤에 나온 op 가 같은 칸을 덮어씁니다.
```json
{"op":"fill","from":[0,0,0],"to":[8,0,6],"block":"cobblestone"}
{"op":"walls","from":[0,1,0],"to":[8,3,6],"block":"spruce_planks"}
{"op":"blocks","at":[[2,2,0],[4,2,0]],"block":"glass_pane"}
{"op":"gable_roof","from":[-1,5,-1],"to":[9,5,7],"axis":"x","block":"dark_oak_stairs","ridge":"dark_oak_slab[type=bottom]","gable_fill":"spruce_planks"}
```
새 테마(카페·온실 등)는 JSON 만 추가하면 되고, 새 모양(원형 탑 등)이 필요하면 `lib/blueprint.js` 의 `OPS` 에 함수 하나를 더하면 됩니다. 유리판·울타리 연결 상태는 컴파일러가 자동으로 계산합니다.

### 로파이 BGM (`audio\make_lofi_bgm.py`, studio venv 의 python 사용)
```bat
..\studio\.venv\Scripts\python.exe audio\make_lofi_bgm.py --minutes 30 --seed 7
   --rain 1.2 --fire 0.8 --vinyl 1.0 --no-drums --bpm 70 --lufs -16 --wav
```
- 샘플·사운드폰트 없이 전부 코드로 합성합니다 (FM 로즈 피아노 재즈 코드 + 베이스 + 붐뱁 드럼 + 멜로디 + 빗소리·모닥불·LP 노이즈) → 저작권 걱정이 없습니다.
- 프리셋: `stargaze_piano`(별자리 다락방·58 BPM·드럼 없음) · `forest_lofi`(숲길·78 BPM) · `rain_attic_sleep`(시안 A 수면·64 BPM·드럼 없음·빗소리 1.4·−18 LUFS). `--print-preset <이름>` 으로 해석 결과만 볼 수 있습니다.
- 2~3분마다 조성·코드 진행·리듬이 바뀌고, 챕터 목록 `.chapters.txt` 가 같이 나옵니다.
- 끊김 없는 루프: 마지막 구간의 잔향을 파일 맨 앞에 감아 넣고, 마스터 필터는 곡 끝 3초로 미리 데워서 끝→처음 이음매에 클릭 잡음이 없습니다 (이음매 점프 0.035 < 곡 내부 99퍼센타일 0.050).
- 속도: 3분 ≈ 20초, 15분 ≈ 2분, 30분 ≈ 4분 (RTX 불필요, CPU만 사용). −16 LUFS로 정규화합니다.
- MusicGen 같은 AI 음악 모델은 현재 venv 에 torch 가 없어 넣지 않았습니다.

### 영상 (`pack_video.py`)
```bat
python pack_video.py record                                  :: Minecraft 창 자동 탐지, q 로 종료
python pack_video.py pack --intro recordings\build.mkv --intro-speed 6 --main recordings\idle.mkv --minutes 30
python pack_video.py pack --main obs.mp4 --audio audio\out\cozy_lofi_30min_seed7.mp3 --game-audio 0.25
```
NVENC(RTX)가 있으면 자동으로 쓰고, 없으면 libx264 로 인코딩합니다. 출력은 1920×1080 60fps H.264 + AAC 192k, 앞뒤 페이드가 들어갑니다.
- generate_library_concepts.py  도서관+동물 시안 3장 — Gemini(--probe) / 로컬 ComfyUI(--backend comfyui --comfy-check), 렌더·업로드 없음
- generate_kyoto_cat_concepts.py  교토 복셀 고양이 시안 3장 — 로컬 ComfyUI(z_image_turbo), 렌더·업로드 없음
- generate_cozy315_concepts.py  로파이 히트 분석 기반 새 코지 시안 3장(숲길·온실·천문도서관) — 로컬 ComfyUI(z_image_turbo), 렌더·업로드 없음

---

## 녹화 팁 / 문제 해결
- **gdigrab 은 창 모드에서만 확실히 잡힙니다.** 전체화면(F11)에서 검은 화면이 나오면 창 모드로 바꾸거나 OBS(게임 캡처)로 녹화한 뒤 `pack --main 녹화.mp4` 를 쓰세요.
- 셰이더(선택): Fabric + Iris + Complementary Reimagined 를 쓰면 랜턴·모닥불 빛이 훨씬 아늑해집니다. 바닐라로도 동작합니다.
- 오프라인 모드 서버라서 정품 계정 스킨이 기본 스킨으로 보일 수 있습니다 (관전 모드 녹화에는 영향 없음).
- 봇이 "킥"되거나 접속이 안 되면: 서버 창이 켜져 있는지, 버전이 1.21.11 인지 확인하세요.
- 테스트: `cd bot && node selftest.js` (서버·LLM 불필요)


---

## 실내 고정 앵글 (Phase 85, 작업 지시서 #90)

`build_bot.js` 기본 촬영 모드 = `--shot-mode indoor_fixed` (기존 바깥 대각선은 `--shot-mode orbit`, 1~3화는 orbit 으로 고정).
- 청사진 `bot/blueprints/cozy_indoor_room.json`: 10x8 통나무방. 북쪽 벽에 **비 오는 큰 창 + 벽난로(모닥불)**, 카펫·책장·랜턴·앉은 늑대. 무드 `indoor_rain_night` = `/time set 18000`(midnight) + `/weather rain` 고정.
- 건축 장면은 녹화하지 않는다: 봇이 다 지은 뒤 녹화자를 방 안 고정 카메라(`camera.indoor_fixed`)로 옮기고 `logs/camera_ready.json` 을 쓰면 그때부터 녹화. 카메라는 20초 주기로 ±0.7° 숨 쉬듯만 움직이고 녹화본은 20초 정수배로 잘려 이음매 없는 루프가 된다.
- `studio\.venv\Scripts\python.exe indoor_episode.py preflight | preview | full` — 30초 미리보기 `cozy_ep02_preview_30s.mp4`, 60분 본편 `ep02_cozy_cabin_indoor_60min.mp4`(루프 클립 복사 반복 + 로파이·빗소리·장작 소리), 리포트 `cozy_ep02_report.json` (드라이브 `shorts-queue/rendered/`).

## 3화 별자리 다락방 · 10시간 일출 엔딩 (Phase 87, 작업 지시서 #92)
`studio\.venv\Scripts\python.exe cozy_lofi\stargaze_episode.py preflight|preview|full|selftest`
- 청사진 `bot/blueprints/cozy_stargaze_attic.json`: 동쪽(+X) 큰 창 + 동향 계단식 천창, 카메라는 서쪽에서 올려다봄, 창밖 낮은 능선 + 등불 3개(`bot/lib/stargaze.js`).
- 무드 `stargaze_attic`: 맑은 밤 + 게임룰 `send_command_feedback`·`command_block_output`·`advance_time` false (채팅 로그 없음).
- 시간은 `--sky-rate/--sky-from/--sky-to` 로 봇이 `/time set` 을 잘게 보냄: 밤 14000→22000(0.224틱/초), 일출 22500→24000(5틱/초, 5분).
- **본편(#93 분리 합성)**: ① 실내 레이어 = 하늘 시간 고정·10분 심리스 루프(`--stream_loop` 반복, 불꽃·랜턴 자연 속도) ② 하늘 레이어 = 같은 고정 카메라로 밤 14000→22000(20분 1회) + 일출 22500→24000(5분) 촬영 → 밤 패스를 9h55m 로 늘려(2fps) 일출과 10초 크로스페이드 ③ 창 유리 마스크(`--window-rect x:y:w:h` 기본 `960:0:960:620`, 또는 `--window-mask 마스크.png` 흰=하늘)로 alphamerge → 실내 위 overlay, 최종 NVENC 1회 인코딩. 같은 별자리 반복 없이 10시간 천천히 이동 + 마지막 5분 동쪽 일출. 창 위치는 `composite-test`(20초 합성)로 먼저 확인. 오디오 `make_lofi_bgm.py --preset stargaze_piano`.


## 6화 최종 — AI 리얼 모션 루프 + 10시간 하늘 합성 (Phase 93, 작업 지시서 #100)
`studio\.venv\Scripts\python.exe cozy_lofii_motion_attic.py loop|preview|full|selftest`
- 확정본 `cozy_voxel_attic_i2v_8s.mp4`(드라이브 → `assets/`) → 정방향 8초 + 역방향 8초(크로스페이드 0.5초) = 15.5초 심리스 루프.
- 열린 창·천창 하늘 픽셀만 마스크 교체: 별자리(10시간 비반복 이동)·유성·산타·눈송이·마지막 5분 일출. 실내는 영상 그대로.
- 오디오: `cozy_sleep_01~03` 크로스페이드 + 영상 속 장작 소리(22%). 미리보기 `rendered/cozy_ep06_final_preview_30s.mp4`, 본편 `output/ep06_stargaze_attic_10h.mp4`(4프로세스 병렬, 약 5시간), 상태 `output/cozy_ep06_report.json`.

## 글로벌 영어 채널 (Phase 96, #105)
향후 모든 에피소드는 영문 메타가 기본. `python -m cozy_lofi.metadata_en stargaze_10h --out x_meta.txt` → `youtube_uploader.py --channel "Cozy Block Lofi" --video x.mp4 --meta x_meta.txt` ([언어] English 자동 설정). 10시간 본편 `ai_motion_attic.py full` 은 `_meta.txt` 를 자동 생성. 기존 한국어 1화는 그대로.

## 유입용 9:16 쇼츠 (Phase 97, 작업 지시서 #106)
`python -m cozy_lofi.short_ep build` → `output/cozy_ep06_short_vertical.mp4` (1080x1920·18초·100% 영문 자막 2줄·`cozy_sleep_01.mp3` 하이라이트) + `_meta.txt`(제목·설명·태그·언어 English). `ai_motion_attic.py full` 이 끝나면 자동 호출(`--no-short` 로 끔). 업로드: `python youtube_uploader.py --channel "Cozy Block Lofi" --video <쇼츠> --meta <쇼츠_meta.txt> --instrumental` (대사 없는 영상은 STT 게이트 생략, 4프레임 검수만).
길이 15~90초(앰비언스는 45·60·90초), `--bgm` 으로 다른 곡, 화면 자막에는 광고 문구(`… on our channel`)를 넣지 않는다(본편 링크는 설명·고정댓글).

## 시안 A 「비 오는 다락방 창가」 8시간 수면 편 (벤치마크 2026-12-18)
장면 그림 1장만 있으면 나머지는 자산만으로 8시간 본편 + 45/60/90초 앰비언스 쇼츠 3편을 조립한다(업로드 없음).
```bat
:: 0) 장면 그림 (로컬 ComfyUI z_image_turbo · seed 318 · 프롬프트는 make_cozy317_thumb.SCENES["rain_attic"])
studio\.venv\Scripts\python.exe -m cozy_lofi.rain_attic_ep scene
:: 또는 프롬프트만 받아 직접 생성: -m cozy_lofi.make_cozy317_thumb --scene rain_attic --print-scene
studio\.venv\Scripts\python.exe -m cozy_lofi.rain_attic_ep selftest
studio\.venv\Scripts\python.exe -m cozy_lofi.rain_attic_ep all
::  또는 단계별: bgm → loop → preview(30초 드라이런) → full(8시간) → meta → thumb → shorts
:: 길이 바꾸기: full --minutes 180 (3시간) / 쇼츠만: shorts --secs 45,60,90
:: 원클릭: 94_cozy_rain_attic_a.bat (selftest → preview → 확인 후 full·meta·thumb·shorts)
```
- **장면 원본** (둘 중 하나): ① I2V 8초 클립 `output/rain_attic/cozy_rain_attic_loop_8s.mp4` (`--src`) — 비·불꽃이 실제로 움직인다 ② 정지 그림 `output/rain_attic/cozy_rain_attic.png` (`--image`, 느린 줌 20초 루프 — GPU·ComfyUI 불필요). 1280x720 클립도 유닛에서 1920x1080 으로 정규화(레터박스 없음).
- **장면 프롬프트·시드**: `python -m cozy_lofi.make_cozy317_thumb --scene rain_attic --print-scene` (z_image_turbo · 1344x768 · seed 318 · 같은 프롬프트에 `rain / attic window / warm lamp vs cold rain / sleeping cat / fixed camera`). 같은 그림으로 I2V 를 뽑으면 화면과 썸네일이 같은 장면이 된다.
- **소리**: `make_lofi_bgm.py --preset rain_attic_sleep` (64 BPM·드럼 없음·빗소리 1.4·−18 LUFS). 12분 마스터를 만들고(8분 이상은 한 구간이 1.5배 길어져 조 전환이 잦지 않다) WAV 마스터를 8시간에 `-stream_loop` 로 반복 — 영상은 유닛을 `-c copy` 로 반복하므로 재인코딩은 유닛 1회뿐이다.
- **메타**: `metadata_en.py` 의 `rain_attic_8h` — `it's raining on the attic window... (cozy lofi, soft rain & fireplace, 8 hours)` (형식 A: 소문자 훅 + 괄호 소리 목록 + 길이), 설명에 `AI disclosure: AI-supported composition, human-led creative direction and editing.`, `[NO AI]` 없음, 고정댓글은 질문형. `--hook` 으로 훅만 바꿔 A/B.
- **썸네일**: `make_cozy317_thumb.py --scene rain_attic` → 1280x720 소문자 2단어(`rainy attic`). 자동 프레임 대신 반드시 이 파일을 지정한다.
- **크기·시간**: 비트레이트 상한 `--maxrate 2.5M` 기본 → 8시간 최대 약 9GB(장면 복잡도에 따라 4~9GB). 업로드가 부담되면 `--maxrate 1.5M`(약 5~6GB)로. 20분본이 49초, 60분본이 56초에 나오므로 8시간은 약 7~10분(오디오 AAC 인코딩·최종 mux 가 대부분) 예상. 유닛은 `-c copy` 로 반복하므로 8시간 내내 재인코딩하지 않는다.


## 자동 공개 업로드 (작업 지시서 #112)
`ai_motion_attic.py full`(10시간) 이 끝나면 수동 대기 없이 `cozy_lofi/auto_upload.py` 가 4프레임 검수 → 본편 공개 업로드 → 본편 링크를 넣은 유입 쇼츠 업로드까지 한다. 끄기는 `--no-upload`. 단독 실행 `python -m cozy_lofi.auto_upload`. 500MB 이상은 파일 전송이 끝난 뒤에 게시한다. 같은 파일 이름으로 이미 올린 기록(`rendered/*_upload_report.json`)이 있으면 다시 올리지 않으므로 새 화는 파일 이름을 바꾼다. 결과 `rendered/cozy_ep06_upload_report.json`(+ 드라이브). 15분 넘는 영상은 채널 전화번호 인증(https://www.youtube.com/verify)이 선행 조건이며, 없으면 `needs_verification` 으로 멈추고 쇼츠도 올리지 않는다.
