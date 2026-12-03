# 숫자로 읽는 세상 — 16:9 통계 롱폼 파이프라인 (`stats_longform/`)

15분 안팎 가로형(1920×1080 30fps) 통계 스토리텔링 영상을 **I2V 없이** 가볍게 만든다.
FLUX 정적 배경 + 움직이는 데이터 차트 + edge-tts 내레이션 + 넷플릭스식 자막 + 합성 로파이 BGM.

```
episodes/<ep>/episode.json   ← 사람이 쓰는 '주문서': 사실(고정 시드)·파생값·차트·숫자 카드·배경 프롬프트·챕터 개요·제목 후보 3개
        │  script_builder.py   (Ollama qwen2.5:14b → Gemini → 다른 로컬 모델, 챕터별 생성 + 규칙 검사 + 재작성)
        ▼
episodes/<ep>/script.json    ← 챕터별 장면(beat): {"text": 내레이션, "visual": "chart:id | stat:id | bg:id"}  (손으로 고쳐도 됨)
        │  longform_render.py  (bg → tts → plan → video → audio → mux → thumb → publish)
        ▼
output/stats_longform/<ep>/final.mp4 · thumb.png · final.srt · description.txt · report.json
        └→ shorts-queue/rendered/<ep>.mp4 · stats_NN_thumb.png · <ep>.srt · <ep>_description.txt
        │  shorts_render.py   (longform_render 의 마지막 단계 `shorts` — 매번 자동)
        ▼
output/stats_longform/<ep>/shorts/shorts.mp4 · meta.txt · shorts.srt
        └→ shorts-queue/rendered/stats_NN_shorts.mp4 · stats_NN_shorts_meta.txt · stats_NN_shorts.srt
```

## 실행

```bat
:: 0) ComfyUI(FLUX schnell) 켜기 — 배경용. 꺼져 있으면 네이비 그라데이션으로 대체(경고)
5_start_comfyui.bat

:: 1) 대본 (약 1~3분)
studio\.venv\Scripts\python.exe stats_longform\script_builder.py --ep stats_01_wealth_gap
::    손으로 고친 뒤 재검사 / 한 챕터만 다시
studio\.venv\Scripts\python.exe stats_longform\script_builder.py --ep stats_01_wealth_gap --check
studio\.venv\Scripts\python.exe stats_longform\script_builder.py --ep stats_01_wealth_gap --only c3

:: 2) 차트 미리보기 (선택) — output\stats_longform\<ep>\charts\*.png/mp4, --alpha 면 투명 .mov
studio\.venv\Scripts\python.exe stats_longform\chart_animator.py --ep stats_01_wealth_gap

:: 3) 렌더 + shorts-queue\rendered 복사 (15분 영상 기준 약 10분)
studio\.venv\Scripts\python.exe stats_longform\longform_render.py --ep stats_01_wealth_gap
::    파일럿: 일부 챕터만 (publish 안 함, output\...\partial\)
studio\.venv\Scripts\python.exe stats_longform\longform_render.py --ep stats_01_wealth_gap --chapters intro,c1

:: 4) 본편 유입용 9:16 쇼츠만 다시 (30~45초, 롱폼 렌더 때는 자동으로 함께 만들어짐)
studio\.venv\Scripts\python.exe stats_longform\shorts_render.py --ep stats_01_wealth_gap
::    미리보기 프레임만: --frames 0.5,9,22,38   /  복사 안 함: --no-publish
::    롱폼 렌더러로 쇼츠만: longform_render.py --ep stats_01_wealth_gap --stages shorts,publish

:: 점검 (네트워크·GPU 불필요)
studio\.venv\Scripts\python.exe stats_longform\selftest.py
```

## 사실 조작 방지 (가장 중요)

- LLM 은 **문장과 장면 id 만** 쓴다. 화면에 뜨는 숫자(차트 값·숫자 카드)는 전부 `episode.json` 의 고정 값.
- 대본 속 숫자는 `allowed_numbers`(발표 수치 + 그 수치로 계산한 파생값 + 연도) 밖이면 불합격 → 오류를 알려 주고 다시 쓰게 한다.
- 파생값(부채 9,700만 원 = 5억 9,400만 − 4억 9,700만, 1년 증가 약 2,600만 원, 12배, 약 8배, 10년 가정)은
  `derived` 에 계산 근거와 함께 적고, 가정 그래프는 화면·설명란에 **가정**이라고 밝힌다.
- 그 밖에 영어 혼입, '링크', 번역투(`studio/guards.py`), 챕터 분량, 차트 누락을 검사한다.

## 새 에피소드 만들기

1. `episodes/stats_02_xxx/episode.json` 을 1호기처럼 만든다 (facts·derived·allowed_numbers·charts·stats·backgrounds 8~10장·outline·thumb·title_candidates).
2. 차트 종류: `stack_bar` · `hbar` · `line`(증가율 반복 가정) · `ratio_bars` · `gauge` · `donut` · `waffle`, 숫자 카드는 `stats`.
3. `script_builder.py` → `script.json` 확인(필요하면 손으로 고치고 `--check`) → `longform_render.py`.

## 화면·소리 규칙 (요약 — 기준은 `BRAND_DESIGN_SYSTEM.md` §13)

| 항목 | 값 |
|---|---|
| 해상도 | 1920×1080, 30fps, H.264(NVENC) + AAC 192k, -14 LUFS |
| 팔레트 | 네이비 `#09122A`/`#111E3F` + 골드 `#E8B84A` (+ 경고 코랄 `#FF6B6B`), 강조색 최대 2개 |
| 자막 | 맑은 고딕 Bold 54px, 흰 글자 + 검정 외곽선 5px, 중심 y=968, **한 줄 16자 이내**, 줄 끝 마침표 없음 |
| 차트 | 패널 y 80~860 (자막 띠 침범 금지), 약 3초 안에 한 번 그려지고 멈춤 |
| 배경 | FLUX 배경 켄번스 1.00↔1.06 (장면마다 한 번, 반복 없음). 차트·숫자 카드 뒤는 흐림+어둡게 |
| 구성 | 프롤로그 → 챕터 카드(4초) + 장면들 × 4 → 에필로그 → 엔딩 카드(8초, 구독·출처 안내) |
| 내레이션 | edge-tts `ko-KR-InJoonNeural`, 장면마다 말 앞 0.25초·뒤 0.55초, 차트 장면 최소 6.5초 |
| BGM | `cozy_lofi/audio/make_lofi_bgm.py` 합성 로파이(드럼·빗소리 없음), 바닥 약 -30 LUFS + 말할 때 사이드체인 더킹 |
| 썸네일 | 1280×720: 큰 골드 숫자 + 흰 두 줄 + 코랄 태그 |

Gemini TTS 는 무료 한도(모델당 하루 10회)와 요청당 길이 때문에 15분 롱폼에는 쓰지 않는다.

## 9:16 유입 쇼츠 (`shorts_render.py`)

`episode.json` 에 `"shorts"` 블록을 쓴다 (없으면 본편 대본에서 숫자 많은 장면을 자동 선택):

```json
"shorts": {
  "title": "월급 0.7% 오를 때 금융자산 8.8%... 12배 격차의 진실",
  "title_candidates": ["...", "...", "..."],
  "hook": ["월급 0.7% 오를 때", "금융자산 8.8%↑"], "hook_colors": {"0.7%": "coral"},
  "source_badge": "국가데이터처", "bg": "b04", "cta_text": "풀영상은 관련 동영상 👇",
  "charts": {"versus": {"type": "versus", "items": [...], "badge": "12배↑", "badge_cue": 2}, ...},
  "beats": [{"text": "월급은 1년 새 0.7% 올랐어요. ...", "visual": "v:versus"}, ...,
            {"text": "... 풀영상에서 숫자로 하나씩 읽어 드릴게요.", "visual": "v:recap", "cta": true}]
}
```

- `visual`: `v:<shorts.charts id>` (세로 차트 `versus`·`donut`·`waffle`·`stat`) · `chart:<본편 차트>`(16:9 리프레임) · `stat:<본편 숫자 카드>` · `bg:<배경>`.
- 같은 `visual` 이 연달아 오면 차트를 다시 그리지 않고 이어 간다. `badge_cue`/`rest_cue` = 그 차트 구간의 몇 번째 문장 시작에 띄울지.
- 길이는 30~45초에 맞춘다 (대본 약 170~230자). 규칙은 `BRAND_DESIGN_SYSTEM.md` §14.
