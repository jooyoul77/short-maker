# direct_run — 클로드 없이 워커가 파이썬만으로 영상 만들기 (#149)

반복 영상 제작은 `direct_run_*.json` 한 장으로 끝낸다. 클로드 CLI 는 코드 수정(`claude_task_*.txt`)에만 쓴다.
(`orders\*.json` 주문서도 원래 파이썬 직행이다 — `studio.cli`/`focus_short` 를 부르며 클로드 호출 없음.)

## 파일 놓는 곳과 결과
- 드라이브 `shorts-queue\` 루트 또는 `shorts-queue\orders\`, GitHub `queue/orders/` 에 `direct_run_<이름>.json`.
- 워커는 파일을 먼저 `done\{시각}_{파일}` 로 옮기고(중복 실행 차단) 실행한다. `--bridge` 와 무관, 클로드 로그인 불필요.
- 결과: `rendered\{name}_final.mp4`·`{name}.srt`·`{name}_meta.txt`·`{name}_final.script.txt/json`, 사용한 payload 는 `{name}_order.json`.
- 로그: `done\{시각}_{파일}_result.log`(성공·실패 모두), 실패는 `failed\{파일}_error.log`. 진행률은 `progress.json`.
- 워커를 켤 때 결과 로그가 없는 direct 파일은 바로 실행하고, 나머지는 기준선으로 무시한다.
- GPU 작업은 claude task 와 같은 `heavy_lock` 아래에서 하나씩만 돈다.

## 계약 (`direct_run_v1`, fail-closed)
```
{"schema":"direct_run_v1","name":"issue_20261210_fomc","job":"issue_short","payload":{...},
 "options":{"dry_run":false,"no_upload":false,"reuse":false}}
```
- 최상위 키는 `schema·name·job·payload·options` 뿐. 모르는 키는 **무시하지 않고 실패**한다.
- `name` = `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`. `options` 값은 bool 만. 파일 64KB 초과 거부.
- payload 안(중첩 포함)에 `cmd·command·shell·exec·args·module·script·python·env·cwd·steps` 가 있으면 거부.
- 문자열에 NUL·개행·제어문자 금지(product_short 의 대본류만 개행·탭 허용). 길이: 문장 300·카드 글자 60·제목 200·설명 줄 300.
- 경로(`bg` 등): 큐·`kits`·`assets`·`input`·`work` 안의 실제 파일만. `..`·절대 경로 탈출 거부.
- 하위 프로세스는 리스트 argv + `shell=False`. 사용자 문장은 argv 에 들어가지 않고(파일 경로만) 환경변수는 코드가 고정(`PYTHONUTF8=1`).
- 허용 키 표는 `studio/direct_run.py` 상수(`ALLOWED_JOBS·JOB_KEYS·OPTION_KEYS·FORBIDDEN_KEYS`) 한 곳. 새 키는 거기만 고친다.

## payload
- `product_short`: 기존 주문서 키 그대로(`kit·title·narration·shot_plan…`). `worker.validate_order` → 1차 필터(`quality_gate_ok`) → focus_short/Runner. `output_name` 기본 = `name`.
- `issue_short`: `title`(필수) · `hook`(2개) · `beats`(2~24개, `[문장, [칩, 큰 글자, 부제]]`) · `facts`(필수 `[{text, source, as_of}]`, 셋 다 채움) ·
  선택 `cta·source_badge·meta{description[],pinned,hashtags}·bg·vtuber(기본 true)·badge·news_head·script_mode`(`complete`|`trailer`, 기본 complete — 롱폼 본편 유입형 대본, `docs/issue-script-gen.md`).

## issue_short 렌더 (`python -m stats_longform.shorts_issue_json --order <json> --out-root <폴더> [--reuse] [--no-vtuber] [--dry-run]`)
shorts_02 렌더러(카드·자막·앵커 PIP·BGM)를 그대로 쓴다. 숫자 잠금이 먼저다: `facts` 를 `research_facts.json` 으로 쓰고 제목·훅·대본·카드 숫자를 검사 —
근거 밖 숫자나 source/as_of 빠진 근거는 **종료 코드 4, 렌더·TTS 0회**. `--dry-run` = 숫자 잠금 + 예상 길이(공백 제외 글자수/6.5초) + 출력 목록만.
메타(`_meta.txt`)의 `출처·기준` 줄은 facts 의 source/as_of 로 항상 채우고 "투자 권유 아님" 문구를 유지한다.

## 실패 규칙
검증 실패·렌더 실패 모두 워커는 죽지 않고 `failed\*_error.log` + 결과 로그를 남긴 뒤 다음 파일로 간다. 재시도 없음(고쳐서 새 파일로 올린다).
예시: `docs/direct-run/example_issue.json` (`dry_run: true`).
