# #376 로컬 qwen3-vl:8b 키프레임 Vision 연동 — 설계서

## 1. 목적·범위
`ref_analyze.analyze()` 가 임시 `media.mp4` 를 지우기 전에 컷별 키프레임(최대 8장, 448px)을 ffmpeg 로 뽑아
로컬 Ollama `qwen3-vl:8b` 에게 `[프레임 + 구간 자막]` 을 읽혀 화면 구성·자막 스타일·편집 기법·차용 자료를 JSON 으로 받고,
`cuts[].intent`, `borrowed_sources[].note`, `captions` 에 병합한다. 실패는 전부 조용히 `[]` 폴백(기존 373 동작 유지).

## 2. 함수 계약 (시그니처 고정)
| 파일 | 이름 | 계약 |
|---|---|---|
| ref_vision | `extract_keyframes(media_path, timestamps, out_dir, max_frames=8, size=448)` | media 가 파일 아니면 subprocess 0 + `[]`. 정렬·중복제거·균등 선택. 예외 전부 삼킴 |
| ref_vision | `analyze_keyframes(frames, subtitles_by_ts, model, ollama_url, timeout=120, transport=None)` | `/api/chat` 프레임별 호출. 실패 프레임 건너뜀 |
| ref_analyze | `keyframe_times(cut_times, duration, max_frames=8)` | 범위 내 컷 시각 / 없으면 균등 분할 |
| ref_analyze | `subtitles_by_ts(transcript, duration, times, window=1.5)` | 시간 비례 자막 조각 |
| ref_analyze | `merge_vision(axes, vision_cuts)` | intent·note·emphasis_color·vision_emphasis·quality.vision |
| ref_analyze | `normalize_axes` | `quality.vision` 보존 |
| ref_analyze | `analyze(..., use_vision=True)` / `main --no-vision` | 반환 dict 는 기존 그대로 |

## 3. ref_vision 상수·ffmpeg
`VISION_MODEL="qwen3-vl:8b"`, `OLLAMA_URL="http://localhost:11434"`, `MAX_FRAMES=8`, `FRAME_SIZE=448`, `FIELDS=(layout, caption_style, technique, borrowed_visual, why_used)`.
`ffmpeg -y -hide_banner -loglevel error -ss {t:.3f} -i {media} -frames:v 1 -vf scale={size}:{size}:force_original_aspect_ratio=decrease -q:v 3 {out}/kf_{i:02d}_{t:07.2f}.jpg` (timeout 30).

## 4. Ollama 요청/응답
POST `{url}/api/chat`, body `{model, messages:[{role:user, content, images:[b64]}], stream:false, format:"json", options:{temperature:0.1, num_ctx:4096}}`.
응답 `message.content` → 코드펜스 제거 → 첫 `{`~마지막 `}` → dict. 연결 거부·404·타임아웃·깨진 JSON → 그 프레임 건너뜀, 전부 실패면 `[]`.
결과 `t` 는 요청한 프레임의 t(모델 값 무시).

## 5. 병합 규칙
계약(작업 지시서 §2-C) `merge_vision` 그대로. 빈 입력은 무변경.

## 6. analyze() 순서
`detect_scene_changes` 직후 vision 블록(키프레임은 `tmp/"kf"`) → signals 에 `vision_cuts`(use_vision 일 때만) → `analyze_three_axes` 직후 `merge_vision`. 임시 파일은 기존 `finally rmtree(tmp)` 가 지운다.

## 7. 청크 분할 — T1~T20 (`docs/specs/376_coder_tasks/`)
T1~T6 ref_vision.py 신규(마커 `# ==== NEXT ====` 방식), T7~T20 ref_analyze.py 수정.

## 8. 위험
1. 373 테스트 정확 순서·정확 반환 → media 미존재 시 subprocess 0, dry-run 반환 유지
2. `edit` old 불일치 → 코더가 read 후 정확 복사
3. 모델 미설치·Ollama 꺼짐 → 빈 리스트 폴백
4. 코드펜스/비JSON 응답 → 펜스 제거 + `{...}` 추출, 실패 프레임만 건너뜀
