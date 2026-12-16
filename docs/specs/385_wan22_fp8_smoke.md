# #385 Wan2.2 TI2V 5B fp8_e4m3fn 2초 I2V 스모크 — 설계서

- 실행기: `tools/wan22_385_smoke.py` (구현은 fallback_coder), 테스트 계약 `tests/test_wan22_385.py`(8개).
- 기존 `ai_gateway/adapters/comfyui_video.py` 의 `build_workflow` 를 그대로 쓰고, UNETLoader `weight_dtype` 만 `default` -> `fp8_e4m3fn` 으로 패치한다.
- 설정: 480x832, 49프레임, 24fps, 20스텝, cfg 5.0, uni_pc/simple, shift 8.0, seed 385, camera_preset push_in.
- 입력: 드라이브 `refs/chibi_kitchen_splash_v3.png`(1,393,008 B, md5 835ffcb4...) -> `D:\cache\wan22_385\` 복사 -> 480x832 리사이즈.
- 함수: sanitize_ok, patch_weight_dtype, prepare_start, build_graph, ffprobe_info, frame_diff_mean, qc_frames, run_job, drive_copy, write_md, main.
- rc: 0 성공 / 2 인자·override / 3 환경·입력 / 4 실행오류 / 5 저장·ffprobe.
- 금지: 다운로드, C: 쓰기, 가짜 모션 폴백, 재시도 설정 변경. 드라이브 업로드 6파일.
- 리포트 스키마·프롬프트 전문은 지시서 #385 §2-C 와 같다(코드의 PROMPT/NEGATIVE 가 원본).
