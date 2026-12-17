# #394 smoke report (FAILED, rc 2)

- 시작 HEAD: 16f9cc2
- 실행 명령: `studio\.venv\Scripts\python.exe scripts\three3d_smoke.py --drive-dir "G:/내 드라이브/shorts-queue/3d_exp"`
- RESULT: `{"ok": false, "error": "스틸 실패 frame=0", "gl": "", "gl_attempts": 0, "npm_rc": 0, "npm_seconds": 4.4, "tsc_ok": true, "cache": "D:\\cache\\npm", "root": "D:\\shorts-maker", "task": "394"}`
- 설치: npm_rc 0, 캐시 D:\cache\npm (npm_config_cache 확인됨), tsc --noEmit 통과
- 스틸: frame=0 실패. still_tail 에 `Usage: still [path] -o [output path]... Missing required arguments: o` 와 swig/consolidate 계열 deprecated 경고 → `npx still` 이 Remotion still 이 아니라 npm 의 다른 패키지 `still` 로 해석된 것으로 보임 (설계 쪽 수정 필요: `npx remotion still` 사용 여부 점검)
- mp4/스틸: 생성 안 됨. gate.checks: 실행 안 됨. gl/gl_attempts: 없음/0
- 드라이브 파일: 복사 없음
- 스크립트·테스트는 지시대로 수정하지 않음.
