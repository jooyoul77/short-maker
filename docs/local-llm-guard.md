# 로컬 LLM 샌드박스 가드 (`ai_gateway/local_llm_guard.py`)

저위험·보조 코드 수정을 qwen3:14b 에게 맡길 때 쓴다. **원본 저장소는 절대 안 고친다** — 결과는 `work/llm_sandbox/<id>/patch.diff` 뿐이고 반영은 사람/상위 모델이 한다.

## task.json
```json
{"id":"196_sample","goal":"notify.alert 에 cause 인자 추가 설명 diff 만들기",
 "model":"qwen3:14b","base_url":"http://127.0.0.1:11434","sandbox_root":"work/llm_sandbox",
 "files":["studio/queue/notify.py"],"max_attempts":3,"max_seconds":600,"apply":false}
```
- 상한은 3회·600초(더 크게 적어도 깎는다). `apply:true` 는 샌드박스 사본에만 적용.
- 모델에는 파일당 앞 4,000자만 보낸다(긴 파일의 뒷부분 수정은 맡기지 않는다).
- `kits/`·`output/`·`assets/`·`queue/`·`models*`(최상위)·`.env`·`.git` 은 거부.

## 상태 (`state.json`)
- `ok` / `attempts_exceeded` / `timeout` / `failed`(apply 실패) / `skipped`(Ollama 미실행·생성기 예외·dry-run).
- `escalate:true` 면 `escalate.flag` 생성. `next` 는 `parent_model`(상위 모델) 또는 `manual`(수동).

## 실행
- `python -m ai_gateway.local_llm_guard --task work/task.json [--dry-run]` — `--dry-run` 은 사본·`prompt.txt` 만, 모델 호출 없음.
- `python -m ai_gateway.local_llm_guard --selftest` — 네트워크 없이 상한·거부 동작 확인.
