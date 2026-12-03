# Cozy Block Lofi 1호기

LLM 이 마인크래프트에서 아늑한 오두막을 짓고, 로파이 음악을 입혀 롱폼 영상을 만드는 파이프라인.
서버 본체(`server/`)·월드·`node_modules`·녹화물은 저장소에 없다 (`.gitignore`). 첫 실행 때 자동으로 준비된다.

## 퇴근 후 3단계
1. `cozy_lofi\start_server.bat` 더블클릭 — 로컬 Paper 서버(`127.0.0.1:25565`, 크리에이티브·평화·밤 고정).
   `server.jar` 가 없으면 `server\setup_server.py` 가 내려받는다.
2. 정품 마인크래프트 런처로 멀티플레이 `127.0.0.1:25565` 접속 (`online-mode=false`).
   채팅에 봇이 건축 후 만드는 `cozy_lofi\camera_shots.txt` 의 `/gamemode spectator` 와 `/tp` 좌표를 입력하고 F1 로 HUD 를 숨긴다.
3. `cozy_lofi\cozy_session.bat` 더블클릭 — 창 녹화 → 봇이 오두막 건축 → 완성 장면 녹화 → 30분 로파이 합성.
   결과: `cozy_lofi\output\` (1920x1080 60fps MP4). 옵션 예: `cozy_session.bat --minutes 60 --bot-args "--design 숲속카페 --time 12500"`

## 구성
- `bot/` — Mineflayer 건축 봇 (`build_bot.js`, `design_blueprint.js`, 청사진 `blueprints/cozy_cabin.json`, `lib/llm.js`).
  설계 LLM 은 로컬 Ollama 우선, 없으면 `.env` 의 `GEMINI_API_KEY` 로 대체. `node selftest.js` 로 점검.
- `audio/make_lofi_bgm.py` — 15~30분 끊김 없는 로파이 BGM 생성 (저작권 걱정 없는 합성음).
- `pack_video.py` — `record` / `pack` / `session` 세 모드.

## 문제 해결
- 서버가 안 뜨면 Java 17+ 확인, `server\logs\latest.log` 확인.
- 봇이 접속 못 하면 서버가 켜져 있는지, `online-mode=false` 인지 확인.
