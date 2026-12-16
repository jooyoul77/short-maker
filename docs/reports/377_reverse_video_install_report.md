# #377 reverse-video 스킬 D:\ 전용 설치 보고서

- 설치 성공: 스킬·.venv·모델 캐시 전부 D: 에만 생성, doctor `Ready.` 통과.
- C: 무오염: `~/.cache/reverse-video` 없음, `~/.cache/huggingface`(3.4G)·`torch`(86M) 전후 동일.
- 단독 실행(클로드 토큰 0): fetch/strips rc 0, `--ocr off` 로 measure/listen rc 0. 단 기본(OCR on) measure.py 는 이 영상에서 KeyError 로 실패(스킬 상류 버그).

## ① HEAD
시작 `ab17e48` / 끝: 이 커밋 직후 `git log -1` 참조.

## ② 파일
| 구분 | 경로 |
|---|---|
| 리포(신규) | `docs/reports/377_reverse_video_install_report.md`, `scripts/setup_reverse_video_d.ps1` |
| 설치물(무시됨) | `D:\shorts-maker\.claude\skills\reverse-video\**` (.venv 포함, 로컬 커밋 1개) |
| 캐시 | `D:\cache\huggingface` 3.3G · `D:\cache\reverse-video` 228K(yunet.onnx) · `D:\cache\uv` 1.2G · `D:\cache\torch` 0 (htdemucs 는 HF 경유로 받아짐) |

## ③ 게이트
| G | 결과 |
|---|---|
| G0 | 리포 변경은 위 2파일뿐 |
| G1 | SKILL.md 17,759 bytes, scripts 7 py, references 3 md, 클론 sha `0b4e1b329c38e7420aeb6d11488ab4c49ef90e7d`, YuNet 패치 로컬 커밋 후 status clean |
| G2 | Python 3.12.10, torch 2.15.0+cpu (cuda False), 패키지 14/14 + rapidocr_onnxruntime 1.4.4 ok |
| G3 | doctor rc 0, `Ready.` |
| G4 | User 변수 3개 등록(기존 값 비어 있었음). 새 프로세스 조회는 미실시(등록 명령 성공만 확인) |
| G5 | `--fetch-models` rc 0, YuNet·Whisper medium·AST·CLAP·Demucs 모두 ok |
| G6 | 통과(위 요약). 단 venv 의 기반 Python 3.12.10 은 기존 C: 설치본(`C:\Users\ohjoo\AppData\Local\Programs\Python\Python312`)을 uv 가 재사용 — 새 파일은 C: 에 안 생김 |
| G7 | 스모크 일부 통과(아래) |
| G8 | 스크립트 1회 실행 rc 0, `Ready.` (이미 설치된 상태라 멱등 확인. 첫 설치는 수동 명령으로 함) |
| G9 | 커밋·push 는 이 보고서와 함께 수행 |

## ④ 설치 상세
YuNet 패치(2줄, measure.py / doctor.py): `Path.home() / ".cache"` 를 `Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")` 로 교체(doctor 는 `os_env.get`). 환경변수: HF_HOME=D:\cache\huggingface, TORCH_HOME=D:\cache\torch, XDG_CACHE_HOME=D:\cache.

## ⑤ 단독 실행 (클로드 토큰 0)
명령은 모두 `.venv\Scripts\python.exe -I scripts\<이름>.py ...`. claude·SKILL.md 호출 없음.
| 진입점 | 인자 | 산출 |
|---|---|---|
| fetch.py | `<url|로컬파일> <workdir>` | video.mp4, meta.json, first_frame.jpg |
| measure.py | `<workdir> [--stems] [--ocr auto\|off] [--model] [--force]` | measures.json, summary.md, transcript.txt, onscreen_text.txt, img/ |
| listen.py | `<workdir> [--no-clap]` | listen.json |
| strips.py | `<workdir> <시각> --dur 0.5` | img/strip_*.jpg |
| compare.py | `<workdir...> --out compare.md` | compare.md (이번엔 미실행) |

스모크: `cozy_lofi/output/cozy_short_live_attic_18s.mp4` (18.0초, 8.5MB, 1080x1920).
- fetch rc 0 (0s) · strips rc 0 (0s, "no real motion in this window" — 컷 없는 영상)
- measure `--model small` (OCR 기본): rc 1, 69s, `text_colours()` 에서 `KeyError: 'frame'` (measure.py:645, 상류 버그, 수정 안 함)
- measure `--model small --ocr off --force`: rc 0, 21s → measures.json 15,229B, summary.md 5,282B(1 shot, 0 cuts), transcript.txt, onscreen_text.txt
- listen: rc 0, 28s → listen.json 11,081B
- img/: hook_5s.jpg, pacing_map.png, palette.jpg, sheet_01/02.jpg, shots_01.jpg, strip_0001.00s.jpg (text_crops.jpg 는 OCR off 라 없음)
- 스모크 폴더는 기록 후 삭제함.

토큰 비용: CLI 직접 실행 = 클로드 토큰 0. 스킬을 `D:\shorts-maker\.claude\skills` 에 두면 세션마다 description 1,215자(약 400~500토큰)가 붙고, 본문 17.7KB 는 호출 시에만 읽힘. 폴더를 밖으로 옮기면 0이지만 자동 인식은 안 됨. 한계: measure 는 첫 실행 모델 로드로 느림, 영상·자막은 타인 저작물이면 공개 금지.

## ⑥ 남은 것
- OCR 경로 KeyError 는 텍스트 있는 영상에서 재확인 필요(실패 시 상류 이슈 보고 또는 `--ocr off`).
- 다음 클로드 세션에서 스킬 인식 확인. 업데이트: `git -C <스킬> pull --rebase`.
- `--stems` 기본 동작(Demucs)은 스모크에서 별도 확인 안 함.

RESULT {"ok":true,"skill_path":"D:\\shorts-maker\\.claude\\skills\\reverse-video","sha":"0b4e1b329c38e7420aeb6d11488ab4c49ef90e7d","venv":"ok","python":"3.12.10","packages":"14/14","torch":"2.15.0+cpu","doctor":"Ready","models_downloaded":true,"cache_sizes":{"huggingface":"3.3G","torch":"0","reverse_video":"228K"},"env":{"HF_HOME":"D:\\cache\\huggingface","TORCH_HOME":"D:\\cache\\torch","XDG_CACHE_HOME":"D:\\cache"},"yunet_patched":true,"c_untouched":true,"standalone":{"smoke":"partial_ocr_off","outputs":["measures.json","summary.md","listen.json","img/pacing_map.png"]},"setup_script":"ok","report":"ok","start_head":"ab17e48","end_head":"see git log"}
