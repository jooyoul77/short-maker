# 주간 AI 오픈소스 Top 2 — 자막·VRAM 큐 패턴 (읽기 전용 분석, 2026-12-20)

범위: 코드 수정·설치·발행 없음. 원격 파일 열람만 했다. 비교 기준은 우리 `studio/worker.py`(HEAVY_LOCK), `studio/pipeline/align.py`, RTX 4070 12GB.

## 0. 확인된 사실 (주문서와 다른 점)
- `huyikai/video-craft` 는 없다. 실제 저장소는 **`huyikai/video-craft-skill`** (MIT, 2026-12-17 푸시).
- `gmidave/ai-motion-studio`: LICENSE 파일은 MIT, GitHub 메타는 NOASSERTION. 38개 도구를 묶은 **라우팅·큐레이션 저장소**다. 코드는 셸 스크립트 4개와 Remotion 스타터(약 40줄)뿐이다.

## 1. ai-motion-studio — 자막·모션
- 자막: `pipelines/auto-captions.sh` = whisper.cpp(`base.en`) → SRT → ffmpeg `subtitles` 필터로 번인. 단어 타이밍이 없고 영어 모델 기본값이다.
- 지침: 세로 영상 3~5단어/비트, 하단 12~15% 안전영역, 흰 글자+검정 외곽선.
- 모션: Remotion `spring()` 한 번(등장 reveal) 수준. 재사용할 연출이 없다.
- 마스터링: `render-and-master.sh` = 60fps, `loudnorm I=-14 TP=-1.5 LRA=11`, faststart.

### 가져올 만한 점
1. **마스터링 단계에 loudnorm -14 LUFS 고정 + ffprobe 검증** 체크리스트. 우리 최종 믹스에 같은 수치가 걸려 있는지 확인한다. 없으면 추가한다. 비용은 ffmpeg 옵션 한 줄이다.
2. **라이선스 사전 플래그 목록**을 "상용 안전 / 제한" 두 표로 만든다(AGENTS.md Golden Rule 3). 우리 외부 도구 도입 전 점검표로 쓸 만하다.

### 불필요
- 자막 파이프라인 전체. 우리는 Qwen3 강제정렬(→ whisper → 비례 폴백)에 16자·초당 12자 규칙이 이미 있어 더 낫다.
- Remotion 스타터·38개 도구 라우팅. 우리는 `sm/engines/remotion*`이 있다.

## 2. video-craft-skill — 2레인 VRAM 큐
핵심은 `scripts/vc_queue.py`(약 44KB)와 `vc_gpu.py`다.
- **레인 2개**: `gpu`(모델을 올리는 작업, 한 번에 1개)와 `local`(음성 목록, CPU 화자 유사도, 클라우드 TTS 등). 둘은 동시에 돈다. 렌더 뒤에 가벼운 작업이 막히지 않는다.
- **카드 점유 확인**: 시작 전 `nvidia-smi`의 사용 MiB가 idle 기준(기본 3000 MiB)을 넘으면 큐에 남아 대기한다(`waiting_gpu`, 순번·ETA 표시). 자기 프로세스의 PyTorch 캐시(`own_reserved_mib`)는 빼고 센다. 게임 등 다른 프로그램이 쓰는 VRAM만 본다.
- **남의 작업 보호**: ComfyUI `/queue`가 실행 중이면 `/free`를 부르지 않고 지켜보기만 한다. 한가할 때만 주기적으로 `/free`(unload+free_memory)를 요청한다.
- **프로세스 간 락**: `msvcrt.locking` / `fcntl.flock` 파일 락(`runner.lock`)이라 프로세스가 죽으면 락도 풀린다. `start.lock`으로 러너 중복 기동을 막는다. `recover()`가 죽은 PID의 RUNNING 작업을 되살린다. 작업은 `job.json`+`history.jsonl` 파일 기반이라 DB·데몬이 없다.
- 작업 상태에 `cancel`/`pause`/`retry`와 이력 기반 ETA가 있다.

### 가져올 만한 점 (우선순위순)
1. **VRAM 유휴 가드** (효과 큼·작업량 작음). 우리는 `HEAVY_LOCK`(스레드 락)으로 우리 작업끼리만 직렬화한다. 사용자가 게임이나 다른 AI 도구를 켜면 12GB 카드에서 FLUX→I2V 중 OOM 위험이 있다. 렌더 GPU 단계 진입 전 `nvidia-smi --query-gpu=memory.used,memory.total` 한 번 읽고, 기준(예: 3500 MiB, 12GB 기준) 초과면 대기·재시도하게 한다. 자기 프로세스 점유는 제외하고, nvidia-smi가 없거나 읽기 실패면 그대로 진행한다(vc_gpu와 동일). 적용 지점은 `studio/worker.py` 의 GPU 단계 직전과 `comfy_free()` 호출부다.
2. **`comfy_free()` 조건부화**. 지금은 모델 전환마다 무조건 `/free`다. ComfyUI `/queue`에 실행 중인 작업이 있으면 건너뛰도록 바꾸면, 수동으로 ComfyUI를 쓰는 중에 모델이 빠지는 사고를 막는다.
3. **파일 락 + PID 복구**(중간 우선). `HEAVY_LOCK`은 워커 프로세스 안에서만 유효하다. 수동 실행한 `focus_short` 등과 워커가 동시에 GPU를 잡으면 막지 못한다. `queue/gpu.lock` 파일 락(프로세스 종료 시 자동 해제)으로 바꾸면 해결되고, 죽은 워커의 `processing` 작업 복구도 단순해진다. 단 `queue/`는 워커 전용 영역이라 별도 경로(예: `shorts-queue/` 아래)를 쓰는 편이 안전하다.

### 불필요
- SSH 원격 실행·프로젝트 미러링(`vc_client`/`vc_host`), stdio MCP 서버(20개 도구), 웹 뷰어. 우리는 단일 PC에 GitHub 채팅 워커 구조다.
- 이미 있는 것: 단어 정렬 자막(`vc_align`/ASS)은 우리 `align.py`와 중복이다.
- SeedVR2 7B 업스케일, H3 롱테이크 I2V, CosyVoice 3, Qwen3-VL-8B 감수. 12GB에서 빠듯하거나 우리 파이프라인(LTX-V + RIFE)과 맞지 않는다.
- 2레인 자체: 우리에겐 이미 `light`/`code`/`heavy` 3레인이 있다(`lane_lock`). 새 큐를 통째로 들이지 말고 **가드 로직만** 이식한다.

## 3. 결론
| 항목 | 출처 | 판단 |
|---|---|---|
| VRAM 유휴 가드(nvidia-smi, 자기 캐시 제외) | video-craft-skill | **채택 권장** |
| `/free` 전 ComfyUI 실행 중 여부 확인 | video-craft-skill | **채택 권장** |
| 파일 락 기반 GPU 락 + PID 복구 | video-craft-skill | 검토(수동 실행과 겹칠 때만 필요) |
| loudnorm -14 LUFS 마스터 확인 | ai-motion-studio | 현황 확인 후 필요 시 |
| 자막·Remotion·MCP·SSH·큐 전체 | 양쪽 | 불필요 |

후속은 별도 지시서로 진행한다(코드 레인 `# lane: code`, 테스트 계약 먼저).
