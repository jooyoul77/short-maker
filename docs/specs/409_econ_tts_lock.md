# 409 경제 채널 성우 잠금 (Gemini Kore → 로컬 Qwen 복제만, Edge 자동 폴백 금지)

## 새 모듈 `ai_gateway/econ_tts.py` (표준 라이브러리만, 무거운 import 는 함수 안)
상수: `PRIMARY="gemini_kore"`, `CLONE="qwen3_tts_clone"`, `GEMINI_VOICE="Kore"`, `CLONE_VOICE_ID="econ_kshape_b"`, `SEEDS=(101,202,303)`,
`ROOT=Path(__file__).resolve().parents[1]`, `REF_WAV=ROOT/"assets/voice_ref/econ_kshape_b_ref.wav"`, `REF_TXT=REF_WAV.with_suffix(".txt")`.

`gemini_batch(items, log)`: items=[{"text","out"}]. `from studio.pipeline import gemini_tts as G` 후 문장마다
`G.synth(it["text"], Path(it["out"]), voice="Kore")`. 실패는 예외 그대로.

`clone_batch(items, log)`: REF_WAV·REF_TXT 가 없으면 RuntimeError. jobs JSON
`{"language":"Korean","ref_audio":str(REF_WAV),"ref_text":REF_TXT 내용.strip(),"items":[{"text","out","seed":101}]}` 를
첫 out 의 폴더에 `econ_clone_jobs.json`(UTF-8, ensure_ascii=False) 으로 쓰고
`subprocess.run([str(ROOT/"tts_venv/Scripts/python.exe"), str(ROOT/"tools/qwen3_tts_clone_worker.py"), "--jobs", 경로, "--force"], check=True)`.
끝난 뒤 out 파일이 하나라도 없으면 RuntimeError.

`speak_batch(items, order=None, log=print, gemini_fn=None, clone_fn=None) -> dict`:
- gemini_fn/clone_fn 기본값은 위 두 함수. 모두 `fn(items, log)` 로 부른다.
- gemini_fn 성공 → `{"engine":"gemini_kore","voice_id":"Kore","count":len(items)}`.
- gemini_fn 예외 → log 로 사유를 남기고 **items 전체**를 clone_fn 으로 다시 합성(한 영상에 두 목소리 섞기 금지)
  → `{"engine":"qwen3_tts_clone","voice_id":"econ_kshape_b","count":n,"fallback_reason":str(e)[:200]}`.
- clone_fn 도 예외 → `from ai_gateway.voice_guard import alert, VoiceFallbackError`; alert(msg) 후 raise VoiceFallbackError(msg).
- Edge/SunHi 는 어떤 경우에도 부르지 않는다. order 는 지금은 쓰지 않는다.
