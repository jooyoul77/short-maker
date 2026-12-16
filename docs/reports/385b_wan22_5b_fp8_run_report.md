# #385b Wan2.2 5B fp8 스모크 재실행 보고 (중단: ComfyUI 기동 실패)

- 결과: **ComfyUI 가 `ensure_comfy(wait=420)` 로도 켜지지 않아 스모크를 실행하지 못했다.** 영상·드라이브 파일 없음.
- `RESULT.ok=false`, reason: `ComfyUI off — ensure_comfy failed`.
- 주열님이 ComfyUI 를 수동으로 켜야 하는 상태다.

## ① HEAD
- 시작 HEAD: `0209605` (`git pull --ff-only` → Already up to date). 코드 수정 0줄.
- push SHA: 커밋 후 `git log` 로 확인(보고서 1파일만).

## ② 파일 표
| 위치 | 파일 | 상태 |
|---|---|---|
| 리포 | `docs/reports/385b_wan22_5b_fp8_run_report.md` | 신규 |
| 작업폴더 `D:\cache\wan22_385` | 없음(생성되지 않음) | - |
| 드라이브 `ref_reports/wan22_385` | 6파일 모두 없음 | - |

## ③ 게이트
| 게이트 | 결과 |
|---|---|
| G0 pull | PASS (`0209605`) |
| ComfyUI up | **FAIL** (`ensure_comfy` 가 420초 후 `RuntimeError`) |
| 노드 11종·fp8 선택지·그래프·ffprobe·QC·드라이브 6파일 | 미실행 |
| 테스트 | `#385` 에서 8 passed (이번엔 재실행 안 함) |

## ④ 실행 기록
- 기동 출력: `ComfyUI 가 꺼져 있어 자동으로 켭니다 (5_start_comfyui.bat)` → `ensure_comfy failed: RuntimeError('ComfyUI 가 420s 안에 켜지지 않았습니다.')` → `COMFY_UP False`.
- 스모크 rc: 실행 안 함.
- 포트 상태: `netstat -ano | grep ":8188"` 결과 없음(아무도 8188 을 열고 있지 않음).
- `5_start_comfyui.bat` 는 `cd /d D:\ComfyUI\ComfyUI_windows_portable` 후 `call run_nvidia_gpu.bat`. 해당 폴더에 `run_nvidia_gpu.bat`·`python_embeded`·`ComfyUI` 모두 존재한다.
- `comfyui.log` 마지막 25줄은 새 기동 출력이 아니라 과거 실행분이었다(프레임 보간 `Prompt executed in 8.23 seconds`, 에셋 스캔). 그 뒤 로그 끝에 아래 내용이 있다.
  - `If you see this and ComfyUI did not start try updating your Nvidia Drivers ... c10.dll ... vc_redist`
  - `Press any key to continue`(깨진 한글) 와 `'run_nvidia_gpu.bat' is not recognized as an internal or external command`(깨진 한글). 출력 순서상 이번 기동분인지 과거분인지는 이 로그만으로 구분되지 않는다.
- 추정 원인(미확정): 로그 끝의 `Press any key` 대기는 ComfyUI 가 비정상 종료 후 배치가 멈춘 모양이다. `stdin` 이 없는 무창 실행에서는 서버 기동 전에 끝났을 수 있다. 확인에는 수동 기동 후 콘솔 출력이 필요하다.
- `wan22_385_report.json` 은 만들어지지 않아 `job`·`weight_dtype`·`video`·`vram_dtype_choices` 값 없음.

## ⑤ QC 3프레임
영상이 없어 확인 불가.
1. 물 튐: 해당 없음
2. 부르르 떨림·울상: 해당 없음
3. 카메라 밀고 들어옴: 해당 없음
4. 형태·색 유지: 해당 없음

## ⑥ RESULT
```
RESULT {"ok": false, "reason": "ComfyUI off — ensure_comfy failed", "start_head": "0209605", "smoke_rc": null, "video": null, "drive_files": 0}
```

## 다음에 필요한 것
- ComfyUI 를 수동으로 켜서(`5_start_comfyui.bat` 더블클릭 후 창에 에러가 나는지 확인) `http://127.0.0.1:8188` 이 응답하면 `python tools/wan22_385_smoke.py --run` 만 다시 돌리면 된다.
