# 394 스모크 보고 (2차: 구도 수정)
- 2차(구도 수정) 결과: T14a rc=0, T14b rc=0, pytest 25 passed, 렌더 ok(gate 6/6, gl=angle).
- 참고: 1~4번 수정은 스냅샷 커밋(HEAD)에 이미 포함돼 checkout 이 되돌리지 못했고, 이번에 5번(라벨 y)과 카드 위치(top:150)가 추가돼 5곳 모두 반영됨.
- 메모: 구도 육안 확인은 스틸(Drive 3d_exp)로 별도 필요.

## 상세
- git diff --stat(HEAD 기준): Econ3DVideo.tsx 1줄, EconStage3D.tsx 1줄
- RESULT: ok=true, task=394, gl=angle, gl_attempts=1, render_seconds=48.6, seconds=50.1
- mp4: econ3d_394.mp4 3369981 bytes
- 스틸: f000 217677 / f045 218060 / f120 250044 / f210 263850 bytes
- gate.checks: accent, black, dims, flat, luma, motion 모두 true
- drive_files(5): econ3d_394.mp4, f000, f045, f120, f210 png
