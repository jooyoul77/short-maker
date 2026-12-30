# 시스템·소프트웨어·LLM 환경 인벤토리 (2026-12-30)

> 읽기 전용 스캔 결과. API 키·토큰 값은 기록하지 않았고, 환경변수 **이름**만 적었다.
> 오픈소스·블렌더 상세 목록(`docs/installed_oss_inventory.md`, 접수 `aff0372d`)은 스캔 시점에 파일이 아직 없었다. 생성되면 같은 드라이브 폴더에 함께 복사한다.

## 1. 하드웨어·OS
| 항목 | 값 |
|---|---|
| OS | Windows 11 Home 10.0.26300 |
| CPU | AMD Ryzen 5 7600 (6코어) |
| RAM | 31.1 GB |
| GPU | NVIDIA GeForce RTX 4070 SUPER, VRAM 12 GB (12282 MiB) |
| 드라이버 / CUDA | 드라이버 610.88 / CUDA UMD 13.3 (`nvcc` 툴킷은 PATH에 없음) |
| 보조 GPU | AMD Radeon(TM) Graphics (내장) |
| 디스크 여유 | C: 36.3 GB (사용 262.3) · D: 86.5 GB (사용 544.7) · G:(구글 드라이브) 2.3 GB (사용 12.7) |

주의: D:와 C: 여유가 적다. G: 여유가 2.3 GB뿐이라 대용량 복사는 피한다.

## 2. 소프트웨어 버전·경로
| 소프트웨어 | 버전 | 경로·메모 |
|---|---|---|
| Python(시스템 PATH) | 3.14.3 | `C:\Python314` |
| Python 3.12 | 3.12.10 | `C:\Users\ohjoo\AppData\Local\Programs\Python\Python312` (studio·tts 가상환경의 기반) |
| Python 3.10 | 설치됨(세부 버전 미확인) | `...\Python\Python310` |
| `studio\.venv` | 3.12.10 | 주력 가상환경. playwright 1.65.3, selenium 4.55.0, faster-whisper 1.2.1, opencv 5.1.0.95, pillow 13.0.0, pytest 9.2.0 |
| `tts_venv` | 3.12.10 | TTS 전용 |
| `control_tower_mvp\.venv` | 3.14.3 | 관제 탑(streamlit :8501, collector) |
| `C:\point-bot\.venv` | 3.14.3 | PointBot 예약 작업용 |
| Node.js / npm | v24.14.0 / 11.9.0 | `C:\Program Files\nodejs`. 전역 npm 패키지 없음 |
| git | 2.52.0.windows.1 | 저장소 `D:\shorts-maker`, 브랜치 main |
| ffmpeg | 9.1-full_build (gyan.dev) | PATH 등록 |
| Blender | **5.2.6** | 설정 폴더 `%APPDATA%\Blender Foundation\Blender\5.2`. 코드가 참조하는 실행 파일 경로는 `D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe`(주경로), `D:\tools\blender-5.2.6-lts\blender.exe`, `C:\Blender\blender.exe`. **확인 결과: 주경로 `D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe`만 존재**, 나머지 두 경로는 없음 |
| ComfyUI | 0.47.0 (프런트 1.59.15) | `D:\ComfyUI\ComfyUI_windows_portable`, 현재 실행 중. 체크포인트: Realistic_Vision_V5.1, flux1-schnell-fp8, ltx-video-2b-v0.9.5 |
| Ollama | 0.40.24 | `serve` 상시 실행, API 127.0.0.1:11434 |
| Chrome | 159.0.8154.113 | 일반 프로필 + 디버그 프로필 `D:\chrome_debug_profile`(원격 디버깅 포트 9222) 동시 실행 |
| Playwright | 1.65.3 (파이썬, studio venv) | 브라우저 바이너리 설치 상태 미확인 |
| adb | 1.0.41 | `C:\tools\platform-tools\adb.exe` (PATH 미등록). 연결 기기 `192.168.219.119:5555` = S10+ (device 상태) |
| Tailscale | 1.98.4 | `C:\Program Files\Tailscale`, tailscaled 실행 중 |
| 기타 설치 | VS Code, Obsidian, Anki, Pinokio, gortex, muse | `...\AppData\Local\Programs` |
| Remotion | 미확인 | 저장소 루트 `node_modules`에 없음. 하위 프로젝트에 있을 수 있음 |

## 3. LLM 구성
### 3-1. 역할 분담 (CLAUDE.md · `docs/specs/MODEL_CODING_GUIDELINES.md` §0 기준)
| 층 | 모델 | 하는 일 | 하지 않는 일 |
|---|---|---|---|
| L2 | Claude Code (`claude -p`; 워커는 일반 `sonnet`, light 작업은 `haiku`) | 설계·스펙·아키텍처·난해한 디버깅·최종 감수. 설계 문서와 테스트 계약만 작성 | 구현 코드 전체를 직접 타이핑하는 일(예외: 긴급 패치, 무료 체인 2회 실패 시) |
| L1 | 무료 API 체인 | 모듈(파일 1개) 구현, JSON 구조 출력, 테스트 추가, 초안·반복 작업 | 아키텍처 결정, 원인 불명 버그 |
| L0 | 로컬 Ollama `qwen3:14b` / `gemma4:12b` | 함수 1개 구현·수정, 테스트 1개 통과시키기 | 다중 파일, 설계, 4턴 넘는 디버깅 |

운영 원칙: 클로드는 지휘관이고, 구현·초안·QA 작성은 무료 모델에 위임한다. 우선순위는 무료 외부 API → 로컬 LLM(무료 API 실패·오프라인·보안 시, GPU 렌더가 유휴일 때).

### 3-2. 폴백 체인 (코드 기준)
- **`studio.fallback_coder` / `studio.gemini_text.generate`** (코드 작업): gemini → groq → openrouter → nvidia → ollama (5단). EXAONE_API_KEY도 후보로 확인함.
- **`Test/parallel_orch/free_chain.py`** (클로 지휘관 위임용): `gemini → gemini_2 → nim → groq → openrouter → ollama → claude`. 키가 채워진 단계만 순서대로 쓰고, ollama는 로컬이며, claude는 항상 마지막이다.

| 단계 | 모델 |
|---|---|
| gemini / gemini_2 | gemini-3.5-flash-lite (`gemini_text.py`에는 gemini-3.8-flash도 있음) |
| nim (NVIDIA) | qwen/qwen4-35b-a3b |
| groq | openai/gpt-oss-120b |
| openrouter | google/gemma-4-26b-a4b-it:free |
| ollama | qwen3:14b |
| claude | haiku |

### 3-3. 로컬 Ollama 설치 모델
| 모델 | 크기 |
|---|---|
| qwen3:14b | 9.3 GB |
| qwen2.5-coder:14b | 9.0 GB |
| my-coder:latest | 9.0 GB (자체 구성) |
| gemma4:12b | 8.0 GB |
| qwen3-vl:8b | 6.2 GB |
| qwen3.5:9b | 6.6 GB |

### 3-4. 콘텐츠용 모델 라우팅 (`ai_gateway/routing_config.json`)
| 라우트 | 종류 | 체인 |
|---|---|---|
| script_hook (훅·구어체 대본) | 텍스트 | gemma4_12b → qwen3_5_9b (`humanizer` 켜짐, 업그레이드 후보 qwen4_api_plus는 꺼짐) |
| structured_json | 텍스트 | qwen3_5_9b → gemma4_12b |
| image_product | 이미지 | z_image_turbo → flux1_schnell |
| image_cartoon | 이미지 | flux2_klein_4b → flux1_schnell → anima |
| video_motion | 영상 | wan2_2_5b |
| tts_voice | 음성 | qwen3_tts → edge_tts (별칭: narration, tts) |

대본 톤은 gemma4:12b가 1등이다(Phase 46 벤치, RTX 4070 SUPER 12GB 기준). 영상 본 제작의 TTS는 `CLAUDE.md` 기준으로 VoxCPM2, 렌더는 Remotion이다.

### 3-5. 연결된 외부 API (이름만, 값 없음)
- `studio/.env`에 있는 변수 이름: `GEMINI_API_KEY`, `YOUTUBE_API_KEY`, `TELEGRAM_BOT_TOKEN`, `BRIDGE_API_TOKEN`
- 루트 `.env`에 있는 변수 이름: `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `NVIDIA_API_KEY`, `EXAONE_API_KEY`, `GITHUB_MODELS_TOKEN`, `NAVER_AD_SECRET_KEY`
- 코드가 참조하지만 `.env`에서 확인하지 못한 이름: `GEMINI_API_KEY_2`, `DASHSCOPE_API_KEY`(Qwen4 DashScope)
- 서비스: Gemini, Groq, OpenRouter, NVIDIA NIM, EXAONE, GitHub Models, YouTube Data API, Telegram Bot, 네이버 광고 API, GitHub(`gh`)

## 4. Windows 작업 스케줄러 (사용자 등록분, 시스템·벤더 제외)
| 이름 | 주기 | 실행 | 상태 |
|---|---|---|---|
| shorts-queue-worker | 로그온 시 | `shorts_worker_hidden.vbs` (무인 워커) | Ready |
| shorts-queue-watchdog | 1분마다 | `studio.queue.watchdog --once` | Ready |
| ShortsWorkerWatchdog | 10분마다 | `scripts\worker_watchdog.py` | Ready |
| shorts-telegram-bridge | 로그온 시 | `tools\telegram_bridge.py run` | Ready (프로세스는 실행 중) |
| shorts-mini-bridge | 로그온 시 | `tools\mini_bridge_api.py` | Running |
| control-tower-mvp | 로그온 시 | `control_tower_hidden.vbs` | Running |
| shorts-daily-points-0700 | 매일 07:00 | `tools\daily_points_task.pyw` | Ready |
| shorts-login-preflight-0650 | 매일 06:50 | `tools\login_preflight.py --recover` | Ready |
| shorts-git-backup-0500 | 매일 05:00 | `tools\git_backup_push.py` | Ready |
| shorts-radar-daily | 매일 03:30 | `radar_daily_hidden.vbs` | Ready |
| shorts-longform-radar | 매일 04:10 | `longform_radar_hidden.vbs` | Ready |
| shorts-ref-batch | 매일 04:30 | `ref_batch_hidden.vbs` | Ready |
| blog-auto | 매일 08:00 | `blog_auto_hidden.vbs` | Ready |
| blog-index-check | 매일 09:30 | `run_blog_index_check.bat` | Ready |
| livingpick-health | 매일 20:00 | `livingpick_health_hidden.vbs` | Ready |
| yt-metrics-2040 | 매일 20:40 | `tools\yt_api_metrics.py` | Ready |
| overnight-summary-20261227 | 1회성(2026-12-27 08:00 시작) | `tools\send_overnight_summary_20261227.py` | Ready |
| shorts-maker-blog-verify-1212 | 1회성(2026-12-12 11:10 시작) | `naver_blog_publish_1212_verify.py` | Ready |
| PointBot_Morning | 매일 09:00 | `C:\point-bot\run_point_bot.py --mode morning` | Ready |
| PointBot_Live_09/10/11/12/18/19/20/21/22 | 매일 각 시각 :05 | `run_point_bot.py --mode live` | Ready |

일부 작업의 "다음 실행" 시각은 조회하지 않았다. 목록의 시각은 트리거 시작 시각이거나 반복 기준 시각이다.
그 밖에 CCleanerSkipUAC, KMSAuto(10일 주기), Edge·Chrome·Google·Aside·OneDrive 업데이트 작업도 등록돼 있다. Aside는 이 문서 범위 밖으로 두고 이름만 적는다.

## 5. 상시 실행 프로세스·브리지 (스캔 시점)
| 구성 | 내용 |
|---|---|
| 무인 워커 | `python -m studio.worker --bridge` (studio venv 및 Python312 사본 각 1개) |
| 텔레그램 브리지 | `tools\telegram_bridge.py run` (pythonw) |
| 미니 브리지 API | `tools\mini_bridge_api.py` |
| GitHub 채팅 워커 | `scripts\github_chat_worker.py` |
| 관제 탑 | `control_tower_mvp`: collector(60초 루프), streamlit 127.0.0.1:8501, 트레이 |
| Ollama | `ollama serve` (11434) |
| ComfyUI | 포터블 `main.py` 실행 중 (포트 8188 응답 확인) |
| Chrome | 일반 프로필 + `D:\chrome_debug_profile` (포트 9222) |
| Tailscale | tailscaled + tailscale-ipn |
| 기타 | `Test/ai_warroom/warroom.py serve --port 8765`, `http.server` 8765·8801, vite preview 5199, kaestral(MCP http) |

`ops_hub`·`event_router`는 이번 스캔에서 별도 상주 프로세스로 보이지 않았다. `event_router`는 `tools/event_router.py`로 워커가 호출하는 도구다(CLAUDE.md 기준).

## 6. 미확인 항목
- Playwright 브라우저 바이너리 설치 여부, Remotion 설치 위치·버전, Python 3.10 세부 버전
- `ops_hub` 프로세스(상주 여부 불명)
- 오픈소스·블렌더 애드온 상세 목록(`installed_oss_inventory.md` 미생성)
- 이 문서는 스캔 시점 스냅샷이라 이후 변경은 반영되지 않는다.
