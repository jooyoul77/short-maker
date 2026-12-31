# preflight_gate — 영상 직후 업로드 검사 예행 (주열님 원칙 2026-12-31: 데이터는 시스템, 사람은 눈·귀만)

## 목적
영상을 만든 직후 실제 업로드와 똑같은 품질 검사(`ai_gateway.quality_gate.run_upload_gate`)를 **업로드·로그인 없이** 먼저 돌려,
막힐 이유를 한 번에 모은다. 사람에게는 "듣기·보기" 항목만 컷 번호로 골라 전한다.

## 재사용(새로 만들지 않는다)
- 검사 본체: `ai_gateway.quality_gate.run_upload_gate(video, script, rerender, expect=)` (youtube_uploader.qc_gate 와 같은 호출)
- 면제 규칙: 이미 `run_upload_gate` 안에서 영상 옆 `.owner_listen.json` 을 읽는다(결과 `qc["stt"]["owner_waived"]`).
- 대본 위치: 영상 옆 `<영상이름>.script.txt` (없으면 `--script`).

## 순수 함수(테스트 대상)
- `classify(failed_cuts) -> {"data": [...], "listen": [...]}`
  - 사유 type 이 `mispronounced` 뿐인 컷 = listen(사람이 귀로 확인할 컷). 그 밖의 사유(number_*·타이밍 등)가 하나라도 있으면 data(시스템이 고칠 것).
  - 각 항목은 `{"cut": 번호, "reasons": [type...], "script": 대본 한 줄}`.
  - 사유는 문자열이거나 `{"type": ..., "detail": ...}` dict 둘 다 받는다.
- `format_report(ok, classified, owner_waived) -> str` 한국어 5줄 이내: 합격/불합격, data 컷과 사유, "귀로 확인하실 컷: 2, 8", 이미 면제된 컷.
- `exit_code(ok, classified) -> int`: 0=합격, 2=data 사유 있음, 3=듣기 확인만 남음.

## 입출력
- CLI `python -m tools.preflight_gate --video V [--script S] [--landscape]`.
- 결과 JSON 을 `output/preflight/<영상이름>.json` 에 저장. 네트워크·로그인·업로드 없음.
