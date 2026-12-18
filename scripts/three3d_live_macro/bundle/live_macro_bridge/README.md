# Live Macro Bridge (3d-studio)

Blender 5.2.6 LTS 라이브 매크로 인터페이스. 열려 있는 Blender 뷰포트에서
단계별 매크로(파일 큐 명령)가 조립되는 과정을 실시간으로 보여줍니다.
실전 경제 쇼츠(`short-maker`) 파이프라인과 완전히 분리된 `D:\tools\3d-studio` 전용 트랙입니다.

## 폴더
- `live_macro_bridge/` — 이 폴더: 확장 소스 + 파일 큐(runtime) + `macros/blocks` + `macros/recipes`
  - `inbox/` → `processing/` → `done/` / `failed/`, `outbox/<id>.result.json`
  - `snapshots/<session>/<seq:04d>_<S#>_SUCCESS.blend`
  - `status.json`(0.5초 하트비트) · `session.json`(스냅샷 인덱스) · `audit/commands.jsonl`
- `../live/blender_profile/` — 전용 `BLENDER_USER_RESOURCES` (기본 블렌더 설정 무간섭)
- `../live/base/live_base_stage0.blend` — 세션 시작 템플릿
- `../assets/catalog.json` — CC0 에셋 카탈로그 (실제 폴더 스캔)

## 주열님 사용법
1. `D:\tools\3d-studio\start_live_blender.cmd` 더블클릭 → 전용 프로필의 라이브 블렌더 창이 뜸 (상태표시줄 `LIVE MACRO …`)
2. 새 터미널에서:
   ```bat
   python D:\tools\3d-studio\run_pilot_scale.py --stage 1 --pause 0.4
   python D:\tools\3d-studio\run_pilot_scale.py --stage 2
   python D:\tools\3d-studio\run_pilot_scale.py --stage 3
   python D:\tools\3d-studio\run_pilot_scale.py --stage 4
   ```
   또는 `--all` 로 4단계 연속. 각 단계 끝에 `S#_SUCCESS.blend` 스냅샷이 생김.
3. `python D:\tools\3d-studio\live_macro.py view --mode MATERIAL` → 재질 확인(2단계 뒤)
4. `python D:\tools\3d-studio\live_macro.py still --frame 1 --frame 57` → `previews/` 스틸 2장
5. `python D:\tools\3d-studio\live_macro.py render --frames 1-90 --out pilot_scale_v1` → 백그라운드 PNG 90장

## 구조 원칙
- 명령은 `{protocol_version,id,seq,session_id,stage,block,macro_id,params,timeout_sec,expected_scene_revision}` JSON뿐.
  코드 문자열(`exec`)은 받지 않음 — 등록된 `BLOCK` 레지스트리만 실행.
- GUI는 조립·구경 전용, 무거운 렌더는 `render_background.py`의 `--background` 프로세스로 분리.
- 되돌리기(`live_macro.py undo|reset|resume`)는 프로세스 재시작 방식.
- 블록 추가는 `macros/blocks/s<1-4>_<name>.py` 한 파일 = `BLOCK` + `apply(api, params, ctx)` (≤300줄).
