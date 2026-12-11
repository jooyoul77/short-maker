# `stats_longform/shorts_render.py` — DEPRECATED (#201)

렌더 본체는 폐기. `longform_render` 에서 `SR`·`VOICE`·`_tts_one`·`fmt_srt`·`probe`·`stage_bg`·`has_nvenc`·`time_chunks` 8개가 사라져 #198 이전부터 실행되지 않는다.

**대체**: 이슈 쇼츠 `stats_longform/shorts_issue_json.py`, 새 통계 쇼츠는 `shorts_02.py` 기반.

**남기는 이유**: `shorts_02.py` 와 `tests/test_cta_fit.py`·`tests/test_issue_anchor_teaser.py` 가 카드 레이어를 쓴다.

| 구분 | 이름 |
|---|---|
| import 해도 됨 | `SW`·`SH`·`CTA_Y`·`SUB_*`·`cta_layer`·`cta_size_for`·`teaser_layer`·`teaser_for`·`validate`·`rich_segments`·`top_layer`·`vlayer`·`reframe_layer`·`Frames` |
| 조건부 | `plan` (`lr.time_chunks` 가 필요 — 테스트는 monkeypatch) |
| 쓰지 말 것 | `render`·`prepare`·`tts`·CLI(`main()` 은 즉시 종료 코드 2) |

- 사라진 이름을 부르면 `_legacy()` 가 `RuntimeError("[DEPRECATED] ...")` 를 낸다.
- pytest 는 위 두 테스트가 초록이어야 한다. `python -m stats_longform.selftest` 9번 항목은 `plan` 때문에 이전처럼 실패한다.
