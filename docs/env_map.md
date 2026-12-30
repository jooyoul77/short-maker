생성 시각: 2026-12-30 13:45

### 런타임
| 이름 | 버전/값 | 상태 |
|---|---|---|
| python | Python 3.14.3 | 직접확인 |
| node | v24.14.0 | 직접확인 |
| npm | v11.9.0 | 직접확인 |
| git | git version 2.52.0.windows.1 | 직접확인 |
| ffmpeg | ffmpeg version 9.1-full_build-www.gyan.dev Copyright (c) 2000-2026 the FFmpeg developers | 직접확인 |
| blender | 존재함 | 직접확인 |
| remotion(sm/engines) | 선언 4.0.550 / 설치 4.0.250 | 직접확인: 버전 불일치 |
| remotion(studio/fusion) | 선언 4.0.550 / 설치 4.0.550 | 직접확인 |
| playwright 브라우저 | .links, chromium-1255, chromium_headless_shell-1255, ffmpeg-1013, winldd-1007 | 직접확인 |

### 가상환경
| 가상환경 | 패키지 수 | 핵심 패키지 버전 | 용량(GB) | 상태 |
|---|---|---|---|---|
| studio/.venv | 132 | playwright: 1.65.3, selenium: 4.55.0, faster-whisper: 1.2.1, opencv-python: 5.1.0.95, pillow: 13.0.0, pytest: 9.2.0 | 3.1 | 직접확인 |
| tts_venv | 89 | torch: 2.11.0+cu128, pillow: 12.3.0 | 5.0 | 직접확인 |
| .venv-align | 95 | torch: 2.14.1+cu126, pillow: 12.3.0 | 6.6 | 직접확인 |
| .venv-graphify | 32 | - | 0.2 | 직접확인 |
| control_tower_mvp/.venv | 43 | pillow: 12.3.0, pytest: 9.2.0 | 0.4 | 직접확인 |
| tts_compare/venv | 0 | - | 5.5 | 미확인: pip list 실패 |
| point-bot/.venv | 3 | playwright: 1.65.3 | 0.1 | 직접확인 |

### 모델
| 모델명 | 크기(GB) | 상태 |
|---|---|---|
| qwen3-vl:8b | 5.8 | 직접확인 |
| my-coder:latest | 8.4 | 직접확인 |
| qwen2.5-coder:14b | 8.4 | 직접확인 |
| qwen3:14b | 8.6 | 직접확인 |
| qwen3.5:9b | 6.1 | 직접확인 |
| gemma4:12b | 7.5 | 직접확인 |

### 캐시 변수
| 변수명 | 경로 값 | 존재 여부 | 상태 |
|---|---|---|---|
| PIP_CACHE_DIR | D:\cache\pip | 존재 | 직접확인 |
| UV_CACHE_DIR | D:\cache\uv | 존재 | 직접확인 |
| npm_config_cache | D:\cache\npm | 존재 | 직접확인 |
| HF_HOME | D:\cache\huggingface | 존재 | 직접확인 |
| U2NET_HOME | D:\ai-cache\rembg | 존재 | 직접확인 |
| TORCH_HOME | D:\cache\torch | 존재 | 직접확인 |
| PUPPETEER_CACHE_DIR | D:\cache\puppeteer | 존재 | 직접확인 |

디스크 사용량: C: 사용 180.6GB / 여유 118.1GB | D: 사용 411.1GB / 여유 220.1GB

### 미확인 목록
- venv tts_compare/venv: pip list 실패