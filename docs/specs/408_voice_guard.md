# 408 성우 무단 폴백 차단 (TTS 사전 감지 + QA 성우 일관성 게이트)

## 문제
무료 TTS 한도 소진 시 다른 목소리(Edge SunHi 등)로 몰래 바뀌어도 QC PASS 가 났다.

## 원칙
- `strict_voice` 기본 True. 지정 성우 합성 실패·한도 초과면 **폴백하지 않고 중단 + 사유 알림**.
- 끄는 법: 주문서 `strict_voice: false` 또는 환경변수 `STRICT_VOICE=0`(주문서 값이 우선).
- 게이트는 성우 메타 사이드카(`<영상>.voice.json`)를 읽는다. 없으면 `skipped`(통과, 리포트에 표시).

## 모듈 `ai_gateway/voice_guard.py` (표준 라이브러리 + numpy 만, 최상단에서 무거운 import 금지)
```python
class VoiceFallbackError(RuntimeError): ...

def strict_voice(order: dict | None = None) -> bool
    # order 에 "strict_voice" 키가 있으면 bool(값). 아니면 os.environ.get("STRICT_VOICE","1").strip() != "0"

def alert(message: str) -> None
    # stderr 에 "[voice_guard] message" 출력 + JSONL 한 줄 {"time","message"} append.
    # 파일: 환경변수 VOICE_ALERT_PATH, 없으면 <repo>/output/voice_alerts.jsonl. 쓰기 실패는 무시.

def block_fallback(expected: str, actual: str, reason: str, order: dict | None = None, log=None) -> None
    # strict 면 alert(msg) 후 raise VoiceFallbackError(msg). 아니면 log(msg)(있으면) 하고 return.
    # msg 에는 expected, actual, reason 이 모두 들어가고 "폴백 차단"(strict) / "폴백 허용"(비strict) 문구 포함.

def engine_family(engine) -> str
    # 소문자화. "gemini..." → "gemini"; "edge"/"edge_tts"/"edge_sunhi"/"edge-tts" → "edge";
    # "anchor_v2"/"qwen3_tts_clone" → "qwen_clone"; "qwen"/"qwen3_tts" → "qwen"; None/"" → ""; 그 외 그대로.

def audio_profile(wav_path) -> dict   # {"f0_hz": float, "centroid_hz": float}
    # wave 모듈로 16bit PCM 읽기(스테레오는 평균). 앞 60초까지만. 40ms 창 / 20ms hop, RMS 가 최대 RMS 의 10% 이상인 창만.
    # F0: 창마다 평균 제거 후 자기상관(FFT), 60~400Hz 지연 범위 최대값. 정규화 피크 >= 0.3 인 창만. 중앙값(없으면 0.0).
    #     (옥타브 오류 방지: 최대 피크의 90% 이상인 첫 국소 피크의 지연을 고른다)
    # centroid: 창(해닝)별 magnitude 스펙트럼 무게중심의 중앙값.

def compare_timbre(audio, reference) -> list[str]
    # F0 차이 |12*log2(a/b)| > 3.0 반음 → "기본 주파수 차이 ..." (둘 다 > 0 일 때)
    # |centroid_a/centroid_b - 1| > 0.35 → "음색(스펙트럼) 차이 ..."

def check_voice_consistency(expected: dict, actual: dict, audio=None, reference=None) -> dict
    # expected/actual = {"engine": str, "voice_id": str|None}
    # issues: actual engine 없음 / engine_family 불일치 / expected voice_id 가 있는데 actual voice_id 가 다름(대소문자 무시, 없는 것도 불일치)
    # audio, reference 둘 다 주어지고 파일이 있으면 compare_timbre 추가. reference 가 지정됐는데 파일이 없거나
    # 분석 예외면 issues 에 추가(통과시키지 않는다).
    # 반환 {"ok": not issues, "issues": [...], "timbre_checked": bool, "expected":..., "actual":...}

def sidecar_path(video) -> Path      # video.with_suffix(".voice.json")

def write_voice_sidecar(video, expected: dict, actual: dict, audio=None, reference=None) -> Path
    # {"expected","actual","audio": str|None,"reference": str|None} UTF-8 JSON.
    # reference 가 None 이면 <repo>/assets/voice_ref/<family>_<voice_id>.wav 가 있을 때 그 경로(expected 기준).

def voice_gate(video) -> dict
    # 사이드카 없음 → {"ok": True, "issues": [], "skipped": "성우 메타 없음"}
    # JSON 깨짐 → ok False. 있으면 check_voice_consistency(...) 결과.
```

## 연결
1. `ai_gateway/quality_gate.py` `run_upload_gate`: `rep["voice"] = voice_gate(video)` 를 추가하고 `rep["ok"]` 조건에 `rep["voice"]["ok"]` 를 AND.
2. `studio/pipeline/tts.py` `run`: 요청 engine=gemini 인데 edge 로 가려 할 때(합성 실패, 또는 일부 씬 재생성으로 기존 edge 에 맞출 때) `block_fallback("gemini", "edge", 사유, nar, log)`. `--voice` 명시는 사용자의 선택이므로 차단하지 않는다.
3. `studio/pipeline/focus_short.py`: `_speak_gemini` 는 strict 면 지정 `tts_voice` 만 시도(기본 목소리 Kore 로 안 바꿈). `_speak_order` 는 Gemini 실패 시, 그리고 speak() 결과가 `fallback_from` 이 있거나 model 이 qwen3_tts 가 아니면(그리고 ok 면) block_fallback. 렌더 끝(script_sidecar 옆)에서 write_voice_sidecar.
4. `stats_longform/shorts_02.py`: anchor_v2 불가·실패, qwen → edge_sunhi 모두 strict 면 중단(`TTS_NO_FALLBACK=1` 은 그대로 유효).
5. `stats_longform/longform_render.py` `_tts_batch`: qwen → edge 폴백 전에 block_fallback.

## 테스트 계약
`tests/test_voice_guard.py`
