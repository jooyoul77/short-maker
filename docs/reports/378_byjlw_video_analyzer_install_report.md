# #378 byjlw/video-analyzer D: 전용 설치 보고서

- 설치 성공: `D:\tools\video-analyzer` + `.venv`(Python 3.12.10) + 로컬 Ollama `qwen3-vl:8b` config. `--help` rc 0.
- 캐시는 전부 `D:\cache`(HF 3.8G·uv 2.0G), `C:\Users\ohjoo\.cache` 는 전/후 동일(huggingface 3.4G·torch 86M, whisper 없음).
- 스모크(클로드 토큰 0) 성공: 로컬 mp4 한국어 전사 + 프레임 2장 + 영상 설명 생성, 53초. 단 프레임별 `response` 가 빈 값(아래 한계).

## ① HEAD
시작 `b1b24c9` (리포 코드 변경 없음, 끝 HEAD 는 아래 RESULT 의 end_head)

## ② 파일
| 구분 | 경로 |
|---|---|
| 리포(신규) | `docs/reports/378_byjlw_video_analyzer_install_report.md`, `scripts/setup_video_analyzer_d.ps1` |
| 설치물(리포 밖) | `D:\tools\video-analyzer`(클론 sha `2b095faf8a965eda5ba055ef29eb0cd71698ae6f`), `.venv`, `config\config.json`(`.git/info/exclude` 에 `config/`) |
| 캐시 | `D:\cache\uv`(2.0G, #377 공유 1.2G 포함) · `D:\cache\huggingface`(3.8G, 변동 없음 — medium 모델 재사용) · `D:\cache\va_help.log` |
| 스모크 | `D:\cache\va_smoke` (실행 후 삭제) |

## ③ 게이트
| 게이트 | 결과 |
|---|---|
| G0 | PASS — 리포 변경은 보고서+ps1 뿐(`queue/state.json` 은 워커 것, 스테이징 안 함) |
| G1 | PASS — 4개 파일 존재, sha 기대값 일치, 제3자 저장소 `git status` 깨끗 |
| G2 | PASS — Python 3.12.10, import 전부 ok, torch 2.15.0+cpu(cuda False), cv2 5.1.0 |
| G3 | PASS — `video-analyzer.exe --help` rc 0, `-m video_analyzer.cli --help` rc 0. `pkg_resources` 오류 발생 -> `setuptools<81`(80.10.2) 설치로 해결 |
| G4 | PASS — User 환경변수 HF_HOME=D:\cache\huggingface, TORCH_HOME=D:\cache\torch, XDG_CACHE_HOME=D:\cache (이미 등록돼 있었음) |
| G5 | PASS — 기본값과 다른 키 5개(clients.default, ollama.url, ollama.model, audio.language, output_dir)뿐, 최상위 키 집합 동일, Config 로드 확인, `/api/tags` 에 `qwen3-vl:8b`(vision) 존재 |
| G6 | PASS — C:\.cache 전/후 동일, C: 에 클론·venv·uv 없음 |
| G7 | PASS(부분) — 아래 ⑤ |
| G8 | PASS — setup 스크립트 실행 rc 0, `--help` 출력, 재실행 시 config 변경 없음(멱등). 2회째 실행은 위 1회가 기존 설치 위 재실행이라 그것으로 갈음 |
| G9 | 커밋·푸시 결과는 RESULT 참조 |

## ④ 설치 상세
- 경로: 리포 밖이라 `.gitignore` 수정이 필요 없고 사내 `video-analyzer/`(#215)와 이름이 겹치지 않음.
- 버전: torch 2.15.0(CPU), faster-whisper 1.2.1, ctranslate2 4.9.3, opencv-python 5.1.0.95, numpy 2.5.5, openai-whisper 20250625, av 15.1.0, setuptools 80.10.2.
- **추가 핀 2개(소스 패치 0)**: `setuptools<81`(pkg_resources), `av<16`. 기본 설치된 av 19.1.0 은 faster-whisper 1.2.1 의 `av.open(metadata_errors=...)` 호출과 맞지 않아 `unexpected keyword argument 'metadata_errors'` 로 전사가 실패했다. av 15.1.0 으로 낮추니 전사 성공. 설치 스크립트에 둘 다 반영.
- Ollama 모델: qwen3-vl:8b(vision·thinking), my-coder, qwen2.5-coder:14b, qwen3:14b 등.

## ⑤ 단독 실행 (클로드 토큰 0)
진입점:
```
cd D:\tools\video-analyzer
set HF_HOME=D:\cache\huggingface
.venv\Scripts\video-analyzer.exe <mp4> --config D:/tools/video-analyzer/config --model qwen3-vl:8b --whisper-model medium --language ko --max-frames N --duration 초 [--prompt "..."]
```
대체: `.venv\Scripts\python.exe -m video_analyzer.cli ...`. 산출: config `output_dir`(`D:/tools/video-analyzer/output`)의 `analysis.json`.

독립성: 기본 클라이언트는 로컬 Ollama `/api/generate`, 전사는 로컬 faster-whisper, `anthropic` 호출 없음. 이 CLI 실행 = 클로드 토큰 0.

스모크 3회:
1. `rendered/anchor_lipsync_preview_12s.mp4`(11초): av 문제로 전사 실패 -> av 핀 후 해결.
2. `anchor_studio_255_A_noblink_12s.mp4`(12초), whisper medium, 31초, rc 0: 전사 성공("오늘 밤 새벽 4시 미국 기준금리가 결정됩니다..."). **프레임 0개** — 거의 정지 영상이라 업스트림의 프레임 차이 임계값(`FRAME_DIFFERENCE_THRESHOLD`)을 못 넘음. 이때 설명(`video_description`)은 프레임이 없는데도 만들어져 **실제 영상과 무관한 환각 내용**이 나온다(골목 장면). 정지 영상 결과는 믿지 말 것.
3. `rendered/wrap_cutter_v1_real.mp4`(25.8초, `--duration 15 --max-frames 2`), 53초, rc 0, analysis.json 20,418바이트: metadata model=qwen3-vl:8b, frames_extracted=2, transcription_successful=True, 전사 "랩 듣다 3초만에 둘둘 말린 적 있죠? 이건 한번 당기고 쓱 밀면 칼같이 잘려요 ...", 설명은 "close-up shot of a magnetic kitchen wrap being demonstrated..." 로 영상 내용과 부합. 단 `frame_analyses` 2개의 `response` 가 빈 문자열(qwen3-vl 이 thinking 모델이라 응답 본문이 비는 것으로 추정 — 미확인, 원인 조사 안 함).
- whisper 모델은 `#377` 이 받아 둔 medium 재사용(추가 다운로드 0). 로컬 mp4 외 다운로드 0.

## ⑥ 한계·다음 할 일
- `--output` 인자 무시(업스트림 버그) -> 출력 위치는 config `output_dir`. 실행 위치가 도구 폴더가 아니면 `--config D:/tools/video-analyzer/config` 필수.
- Ollama 호출 timeout 없음 -> 셸에서 `timeout`. Whisper medium 은 CPU 라 길이에 비례해 느림.
- 정지/루프 영상은 프레임 0개 + 환각 설명. 프레임 `response` 빈값 문제(qwen3-vl thinking)는 다음 작업에서 `--model` 을 non-thinking 비전 모델로 바꾸거나 확인 필요.
- 영상·자막은 타인 저작물이라 공개 금지. 업데이트: `git -C /d/tools/video-analyzer pull --ff-only`(그 뒤 setup 스크립트 재실행으로 av·setuptools 핀 복구).
- 다음: 같은 레퍼런스 1편을 `reverse-video`(#377)와 비교.

RESULT {"ok":true,"install_path":"D:\\tools\\video-analyzer","sha":"2b095faf8a965eda5ba055ef29eb0cd71698ae6f","python":"3.12.10","venv":"ok","packages":"ok","torch":"2.15.0+cpu","help":"ok","config":"D:\\tools\\video-analyzer\\config\\config.json","ollama_model":"qwen3-vl:8b","env":{"HF_HOME":"D:\\cache\\huggingface","TORCH_HOME":"D:\\cache\\torch","XDG_CACHE_HOME":"D:\\cache"},"c_untouched":true,"smoke":"ok","smoke_outputs":["analysis.json"],"setup_script":"ok","report":"ok","start_head":"b1b24c9","end_head":"see git log"}
