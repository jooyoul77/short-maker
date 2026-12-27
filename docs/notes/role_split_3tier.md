# 3단 역할 분리 — Claude / 로컬 LLM / 순수 Python (0토큰)

> 목적: 반복 작업에서 토큰·대기시간을 걷어낸다. 판단은 위에서, 반복은 아래에서.
> 상태: **설계 문서만**. 실행 중인 작업(`0c4d2f31`·`ad85ea44`)과 Prod 는 건드리지 않는다.

## 1. 3단 기준

| 단 | 담당 | 해야 할 일 | 금지 |
|---|---|---|---|
| 1. Claude (`sonnet`) | 판단·설계 | 신규 아키텍처 설계, 장애 RCA, 코드 버그 수정, QA 실패 원인 분석, 1차 출처 팩트 **최종 심판** | 반복 렌더·합성·발송 직접 수행 |
| 2. 로컬 LLM (`gemma4` 등, 0원) | 초안·분류 | 뉴스/리뷰 원문 요약, 1차 대본 초안, 제목·해시태그 변주, 로그 1차 분류 | **최종 숫자 확정**(가격·수량·퍼센트는 Claude 가 출처로 확정) |
| 3. 순수 Python (0토큰) | 반복 실행 | 아래 §2 파이프라인 전 구간 | LLM 호출 |

원칙
- 위 단으로 올리는 조건: 로컬 LLM 결과에 숫자·고유명사가 있으면 Claude 가 1차 출처 대조 → 확정 후 spec JSON 에 고정.
- 같은 오류가 2번 나면 Python 단에서 고치지 않고 Claude RCA 로 올린다.
- 기존 규칙 유지: 구현 코드는 `studio.fallback_coder` 무료 체인(CLAUDE.md 개발 역할 분담), 업로드·발행은 1탭 컨펌.

## 2. 순수 Python 원샷 흐름 (0토큰)

```
spec.json
 → [1] VoxCPM2 + clean_ref 음성 합성
 → [2] auto_debreath 숨소리 제거 (기본 ON, --keep-breath 로 끔)
 → [3] v3 마스터 HTML 타임라인 조립 (econ_live_v3)
 → [4] 1080×1920 30fps mp4 렌더
 → [5] 텔레그램 발송: 4번(PREVIEW) / 469번(LAB)
```

재사용 대상 (이미 존재/생성 중)
- `Test/audio_utils/auto_debreath.py` — `auto_debreath(src, dst, report=None, ...)`, CLI `in out [--report] [--model small]`. 단어 타임스탬프 기반으로 비발화 구간을 무음 처리.
- `econ_live_v3` — `0c4d2f31` 산출물. 경로·진입점은 완료 후 확정(§5 미확정 항목).
- 음성: `scripts/us10y_v4_voxcpm2_assemble.py` 등 기존 VoxCPM2 조립 스크립트 패턴.
- 발송: `tools/event_router.py` (`emit_preview`, 토픽 env `TG_TOPIC_PREVIEW` 등). 4번/469번은 토픽 thread id.

## 3. CLI 래퍼 스펙 — `scripts/run_shorts_pipeline.py`

```
python scripts/run_shorts_pipeline.py --spec <spec.json> [--keep-breath]
    [--stage voice|debreath|html|render|send]   # 해당 단계만(재실행용)
    [--from <stage>]                            # 해당 단계부터 끝까지
    [--send preview|lab|none]                   # 기본 preview(4번), lab=469번
    [--out-dir <dir>] [--dry-run]
```

종료 코드: 0 성공 / 1 입력 오류(spec 검증 실패) / 2 단계 실패(`stage_failed` 출력) / 3 로그인·외부 차단.

### spec.json 최소 스키마
```json
{
  "id": "econ_20261227_xx",
  "script": [{"line": "문장1", "tts_text": "선택: 한글 읽기 변환본"}],
  "voice": {"engine": "voxcpm2", "clean_ref": "path/to/clean_ref.wav"},
  "template": "econ_live_v3",
  "timeline": [{"cut": 1, "start": 0.0, "end": 3.2, "layer": {"...": "템플릿 슬롯"}}],
  "render": {"w": 1080, "h": 1920, "fps": 30},
  "send": {"preview": true, "lab": false},
  "facts_confirmed": true
}
```
- `facts_confirmed: true` 가 아니면 렌더 전에 중단(숫자는 Claude 확정 후에만).
- TTS 문장은 `normalize_tts_text` 통과(가격·수량 한글 읽기).

### 단계 계약
| 단계 | 입력 | 출력 | 비고 |
|---|---|---|---|
| voice | script, clean_ref | `<out>/voice/raw.wav` | 기존 wav 가 있으면 대본 해시 비교, 다르면 폴더 비움(wav 재사용 함정 방지) |
| debreath | raw.wav | `voice.wav`, `debreath_report.json` | 기본 ON. `--keep-breath` 면 복사만. 리포트의 `removed_count/removed_sec` 를 요약에 포함 |
| html | spec, voice.wav, 단어 타임스탬프 | `master.html` | v3 마스터 타임라인. 시안 단계 규칙은 별도(본 영상 승인 후만 실행) |
| render | master.html | `<id>.mp4` (1080×1920, 30fps) | GPU 렌더 유휴 확인 후 |
| send | mp4, 요약 | 텔레그램 4번/469번 | `event_router.emit_preview`. 외부 공개 발행(유튜브 등)은 포함하지 않음 |

구현 지침
- 각 단계는 얇은 어댑터: 기존 모듈 import 호출만, 새 로직 최소(ponytail_lite).
- 단계마다 `<out>/pipeline_state.json` 에 `{stage, status, t_sec}` 기록 → `--from` 재개.
- 구현은 `fallback_coder` 로 생성, 테스트 계약(`tests/test_run_shorts_pipeline.py`)은 spec 검증·단계 스킵·`--keep-breath` 분기·`--dry-run` 만 네트워크·GPU 없이 확인.
- 코드 레인 지시서로 진행(`# lane: code`), 커밋·push 는 워커가 수행.

## 4. 예상 시간 단축 포인트
1. 초안·요약·변주를 로컬 LLM 으로 내려 Claude 호출을 설계·RCA·팩트 심판으로만 제한.
2. 음성→숨소리 제거→HTML→렌더→발송을 CLI 1줄로 묶어 수동 전환·재지시 제거.
3. 단계별 상태 기록 + `--from` 재개로 실패 시 전체 재렌더 대신 해당 단계만 재실행.

## 5. 미확정 / 주의
- `econ_live_v3` 실제 경로·진입 함수: `0c4d2f31` 완료 후 확인해 §3 어댑터에 반영.
- `auto_debreath.py` 는 현재 `Test/audio_utils/` 에 있음 — Prod 승격 위치는 `ad85ea44` 결과에 따름. 래퍼는 import 경로를 한 곳 상수로 둔다.
- 텔레그램 4번/469번은 토픽 thread id 로 가정 — 실제 env 키 매핑(`TG_TOPIC_*`) 확인 필요.
