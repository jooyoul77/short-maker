# 통계청(국가데이터처) 보도자료 주제 후보 (#288)

`kostat.go.kr` 는 `mods.go.kr`(국가데이터처)로 넘어갔다. 보도자료 RSS + 7개 게시판 목록(물가·가계·산업활동·고용·인구 등) + 본문을 모아,
"왜 지금 위기인지" 1줄이 붙은 쇼츠 주제 후보를 만든다. 수집·후보 생성까지만 한다(렌더·TTS·업로드·큐 투입 없음).

## 산출물 (모두 `data/` = .gitignore)
- `data/brief/kostat_candidates.md` — 30초 훑어보기 표 / `kostat_candidates.json` — `kostat_candidates_v1`
- `data/brief/kostat_facts/<id>.json` — `scripts/generate_issue_script.py --facts` 입력 그대로(`{"facts":[{text,source,as_of}]}`)
- `data/brief/kostat/YYYY-MM-DD.json` — 날짜별 사본(지우지 않는다)
- `data/kostat_seen.json` — 중복 제거 상태(500건 상한, 원자적 쓰기) / `data/kostat_cache/last_good.json` — 마지막 성공 원본 30건
- `output/kostat/run_YYYY-MM-DD.log` — 건수·게시판 ok·LLM·drop 이유만(키·전화번호·담당자 이름 없음)

## 명령 (`studio\.venv\Scripts\python.exe -m scripts.kostat_topics ...`)
| 옵션 | 뜻 |
|---|---|
| (없음) | 오늘 수집 → 후보 5건 |
| `--dry-run` | 파일 안 쓰고 요약만 출력 |
| `--date D --days N --limit N --fetch-detail N` | 기준일·최근 N일(14)·후보 수(5)·본문 수집 수(10) |
| `--rescan` | 이미 후보로 낸 발표도 다시 |
| `--no-llm` / `--no-gemini` | 결정론 폴백만 / Gemini 만 끔 |
| `--offline DIR` | 픽스처로(네트워크·LLM 없음) |
| `--selftest` · `--gemini-probe` | 자기검사 · 키 있음/없음·모델 목록만 |
| `--emit-order ID` | `work/kostat/orders/` 에 direct_run 뼈대 저장(검증만, 실행·큐 투입 없음) |

종료 코드: 0 정상 / 2 인자 오류 / 3 수집 실패(데이터·캐시 없음) / 4 저장 실패.
네트워크 실패 시 캐시로 후보를 만들되(`stale=true`) 기존 후보 파일은 덮어쓰지 않는다.

## 규칙
- LLM 은 숫자를 만들지 않는다. title·hook·why_crisis·numbers 의 숫자가 원문(제목+수치 줄)에 없으면 후보를 버린다(`dropped`, `number_not_in_source`). 부호는 무시하고 값으로 비교.
- 방향은 숫자 그대로. 코드가 원문에서 개선(증가·실업 감소 등)뿐이라 보면 위기로 쓰지 않고 `calm`(⚪). `calm` 인데 "위기" 단어가 있으면 버린다.
- 로컬 `qwen3:14b` → `gemma4:12b`(설치된 것만) → Gemini → 결정론 폴백(`llm=fallback:none`, tier `low`).
- 후보 풀: 최근 N일 · 후보로 낸 적 없는 발표. 이미 받은 본문은 캐시를 재사용한다.
- LLM 이 원문에 없는 원인·표현("불균형" 등)을 덧붙일 수 있다 — 숫자만 코드가 검증하므로 문구는 사람이 훑어 고른다.

## 픽스처 갱신 (`tests/fixtures/kostat/`)
`rss.xml`(RSS), `list_<key>.html`(`board.es?mid=<mid>&bid=<bid>`), `view_<key>.html`(`…&act=view&list_no=<n>`)를 `curl` 로 다시 받아 덮어쓴다.
날짜가 바뀌면 `tests/test_kostat_topics.py` 의 기대값(10건·산업활동 448159 등)을 함께 확인한다.

## 하루 1회 스케줄 (등록은 주열님 승인 후)
`powershell -ExecutionPolicy Bypass -File install_kostat_topics_task.ps1`  (`-Time "06:40"` 기본, `/Run` 은 부르지 않는다)
