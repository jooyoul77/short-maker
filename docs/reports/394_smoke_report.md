# #394 Econ3D 스모크 실주행 보고
- T13 수정으로 `npx remotion still|render` 로 고쳤고 pytest 25개 통과.
- 설치·tsc·스틸 4장·8초(240프레임) 렌더·게이트 6개 모두 PASS, gl=angle(1회 시도).
- 드라이브에 mp4 1 + 스틸 4 복사 완료(drive_error 없음).

- 시작 HEAD: 73ae6a0
- T13 rc: 0 / pytest: 25 passed / --plan: remotion still·render 확인
- gate.checks: accent, black, dims, flat, luma, motion 전부 true
- gl: angle, gl_attempts: 1
- drive_files: econ3d_394.mp4, econ3d_394_f000/f045/f120/f210.png, drive_error: ""
- npm_rc 0, npm_seconds 1.0, render_seconds 50.9
- mp4: econ3d_394.mp4 4712699 B / 스틸: f000 246331, f045 239068, f120 278768, f210 292124 B

RESULT {"cache": "D:\\cache\\npm", "drive_error": "", "drive_files": ["econ3d_394.mp4", "econ3d_394_f000.png", "econ3d_394_f045.png", "econ3d_394_f120.png", "econ3d_394_f210.png"], "gate": {"checks": {"accent": true, "black": true, "dims": true, "flat": true, "luma": true, "motion": true}, "ok": true}, "gl": "angle", "gl_attempts": 1, "meta": {"black": 0, "fps": 30.0, "frames": 240, "height": 1080, "motion": 17.774, "width": 1920}, "mp4": {"bytes": 4712699, "name": "econ3d_394.mp4", "sha256": "85745f80dc753d11"}, "npm_rc": 0, "npm_seconds": 1.0, "ok": true, "render_seconds": 50.9, "root": "D:\\shorts-maker", "seconds": 52.7, "still_files": [{"bytes": 246331, "name": "econ3d_394_f000.png"}, {"bytes": 239068, "name": "econ3d_394_f045.png"}, {"bytes": 278768, "name": "econ3d_394_f120.png"}, {"bytes": 292124, "name": "econ3d_394_f210.png"}], "stills": {"econ3d_394_f000.png": {"gold_pct": 0.0, "mean": 18.26, "red_pct": 0.0, "std": 14.99}, "econ3d_394_f045.png": {"gold_pct": 0.134, "mean": 35.01, "red_pct": 0.0, "std": 50.69}, "econ3d_394_f120.png": {"gold_pct": 0.156, "mean": 50.6, "red_pct": 0.0, "std": 64.22}, "econ3d_394_f210.png": {"gold_pct": 0.859, "mean": 55.05, "red_pct": 0.06, "std": 67.51}}, "task": "394", "tsc_ok": true}
