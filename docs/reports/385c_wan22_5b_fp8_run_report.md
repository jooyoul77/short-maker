# #385c Wan2.2 5B fp8 2초 스모크 재실행 2차 (직접 기동) 결과

- 요약 1: ComfyUI 를 `python_embeded\python.exe -s ComfyUI\main.py --windows-standalone-build` 로 직접 기동해 성공 (bat 경유 안 함).
- 요약 2: 스모크 rc 0. 54.31초, 피크 VRAM 11785 MB, 480x832, 49프레임, 2.04초, 851,512 B (h264).
- 요약 3: QC 3프레임 육안 4항목 모두 예. 드라이브 복사 `copied`.

## ① HEAD
시작 HEAD `a7d6d6b` (git pull --ff-only: Already up to date). 끝 HEAD·push SHA 는 커밋 후 RESULT 에 기록.
참고: 지시서의 `--run` 인자는 실행기에 없음(`--check-only`·`--dry-run` 만). 첫 호출은 argparse rc 2 로 끝났고, 인자 없이 재실행해 본 실행. 코드 수정 0줄.

## ② 파일
| 위치 | 파일 | 바이트 |
|---|---|---|
| D:\cache\wan22_385 | wan22_385_chibi_kitchen_2s.mp4 | 851,512 |
| 〃 | wan22_385_report.json | 약 2.9K |
| 〃 | wan22_385_report.md | 801 |
| 〃 qc | qc_f00 / f24 / f48.png | 569,616 / 607,874 / 605,807 |
| 드라이브 ref_reports\wan22_385 | 위 6파일 | mp4 851,512 · json 2,513 · md 801 · png 3장 동일 |

드라이브 json(2,513 B)은 복사 시점본이라 로컬 json(drive 블록 추가 후, 약 2.9K)보다 작다. 나머지 5개는 바이트 동일.

## ③ 게이트
| G | 항목 | 결과 |
|---|---|---|
| G0 | 테스트 | `#385` 8 passed 인용 |
| G1 | 모델 3파일 installed | PASS |
| G2 | missing_nodes 없음 | PASS |
| G3 | ComfyUI 기동 | PASS (직접 기동) |
| G4 | 잡 실행 error 없음 | PASS |
| G5 | weight_dtype fp8_e4m3fn | PASS |
| G6 | 480x832·49프레임·24fps | PASS |
| G7 | 길이 약 2.04초·h264 | PASS |
| G8 | 드라이브 복사 6파일 | PASS |
| G9 | QC 3프레임 | PASS |
| G10 | C:\ 새 파일 없음 | PASS (코드가 D:\ 만 사용) |

## ④ 진단 출력
- `NoDefaultCurrentDirectoryInExePath = 1` (환경에 설정됨 -> `call run_nvidia_gpu.bat` 가 현재 폴더에서 안 찾아지는 원인으로 추정, 확정은 아님)
- `run_nvidia_gpu.bat`: `.\python_embeded\python.exe -s ComfyUI\main.py --windows-standalone-build`
- TORCH_TEST rc 0: `torch 2.14.1+cu130 cuda True NVIDIA GeForce RTX 4070 SUPER`
- LAUNCH_CMD: `['...\\python_embeded\\python.exe', '-s', 'ComfyUI\\main.py', '--windows-standalone-build']`
- COMFY_UP True, SMOKE_RC 0
- `comfyui_385c.log` 끝: `model weight dtype torch.float8_e4m3fn`, `Requested to load WAN22`, 20/20 스텝(약 1.9 s/it), `Prompt executed in 53.05 seconds`
- job: `{ok: True, prompt_id: 1716e94b-cbbd-4097-9f4b-99f1c2461e56, elapsed_sec: 54.31, peak_vram_mb: 11785, baseline_vram_mb: 2185, error: None}`
- weight_dtype `fp8_e4m3fn`, vram_dtype_choices `['default','fp8_e4m3fn','fp8_e4m3fn_fast','fp8_e5m2']`
- video `{codec h264, 480x832, nb_read_frames 49, r_frame_rate 24/1, duration 2.041667, bytes 851512}`
- settings: 480x832·length 49·24fps·20스텝·cfg 5.0·uni_pc·simple·shift 8.0·seed 385·push_in
- prompt_sent: "the tiny white bunny mascot on the wet stainless steel kitchen sink edge shivers and trembles, its long droopy ears quivering, teary eyes and pouting face, water splashing over the rim of the washing bowl and droplets bouncing off its head and ears, ripples spreading through the puddle around its feet, the character keeps its exact shape and colors, the camera slowly dollies in toward the bunny, photorealistic candid smartphone footage, natural window daylight, slow smooth camera push in toward the subject"

## ⑤ QC (f00 / f24 / f48 직접 확인)
1. 물 튐: 예 - 머리·귀에 물방울이 맺히고 싱크대 위 물 튐·파문이 보인다. 다만 f24 이후 수돗물 줄기는 캐릭터가 아니라 배수구 쪽으로 떨어진다.
2. 부르르 떨림·울상: 울상은 예(눈물 맺힌 눈·찡그린 입 모든 프레임). 떨림은 정지 3장으로는 확정 불가, 귀 위치가 프레임마다 바뀐 것으로 미세 움직임 추정.
3. 카메라 밀고 들어옴: 예 - 수도꼭지·캐릭터가 프레임이 갈수록 커지고 배경(창)이 잘려 나간다.
4. 형태·색 유지: 예 - 흰 토끼 형태·색 유지. 귀 모양이 약간 달라지고 표면이 젖은 질감으로 바뀐 점은 있음.

## RESULT
