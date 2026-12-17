# sian_to_video — 시안(shots.json) → 실제 .mp4 직행 조립 (#406)

`shotkit_sian` 이 만든 **HTML 스토리보드**와 **렌더된 영상** 사이에 비어 있던 구간을 채운다.
시안 두 장(`shots.json` · `text-overlays.json`)만 있으면 클로드 개입 없이 0원으로 `.mp4` 가 나온다.

```
scripts/sian_to_video.py
  shots.json + text-overlays.json
    → 컷별 그림(고정 자산 킷 / 실사 사진 / 분할)
    → 모션 (Wan2.2 TI2V 5B fp8 2초 클립, 안 되면 켄번즈 폴백)
    → Edge TTS 대사 (컷 길이에 맞춰 atempo/트림)
    → 자막(kicker+본문+강조색) PNG 번인
    → 효과음(비트별) + 선택 BGM 믹스
    → 1080×1920 30fps h264 + aac .mp4 · .srt · 컷 그리드 · report.json
```

## 왜 이 방향인가
- 402 시안까지는 HTML 미리보기까지만 나왔다. 영상은 매번 손으로 만들거나 새 스크립트를 써야 했다.
- 고정 자산(`assets/studio_kit/`) + 바이블 문구를 재사용하면 캐릭터 일관성이 유지되고, 컷마다 그림을 다시 그리지 않는다(#401 무료 모델 3곳 자문 공통 결론).
- Wan2.2 가 없거나 OOM 이어도 **같은 자리에서 켄번즈로 폴백**하므로 파이프라인이 멈추지 않는다.

## 실행
```bash
# 1) 계획만 확인 (렌더 없음, 그림 누락을 여기서 잡는다)
python scripts/sian_to_video.py --shots docs/sian/402b/shots.json \
  --overlays docs/sian/402b/text-overlays.json --visuals docs/sian/402b/visuals.json --dry-run

# 2) 실제 조립
python scripts/sian_to_video.py --shots docs/sian/402b/shots.json \
  --overlays docs/sian/402b/text-overlays.json --visuals docs/sian/402b/visuals.json \
  --out-dir D:/cache/sian_video/rab402b --name rab402b \
  --drive-dir "G:/내 드라이브/shorts-queue/rendered"
```

| 인자 | 기본 | 설명 |
|---|---|---|
| `--shots` / `--overlays` | (필수/선택) | 시안 JSON |
| `--visuals` | 없음 | 컷별 그림 지정(아래) |
| `--asset-kit` / `--character` | `assets/studio_kit` / `mini_rabbit` | 캐릭터 자산 |
| `--real-dir` | 없음 | 실사 사진 폴더(`reframe`·`proof` 컷 자동 배정) |
| `--motion` | `auto` | `auto`=Wan2.2 가능하면 i2v, `still`=켄번즈만 |
| `--max-i2v` / `--i2v-seconds` / `--i2v-hold` | `2` / `2.0` / `1.3` | Wan2.2 클립 개수·생성 길이(개당 약 55초)·화면에 쓰는 최대 길이 |
| `--tts` / `--voice` / `--rate` | `auto` / `ko-KR-SunHiNeural` / `+8%` | Edge TTS |
| `--sfx` / `--bgm` | `auto` / 없음 | 비트별 효과음(`hook`=ding, `pain`=whoosh, `reframe·proof`=snap, `cta`=ding) |
| `--width/--height/--fps` | 1080/1920/30 | 출력 규격 |
| `--drive-dir` / `--no-copy-drive` | 없음 | 결과 복사(업로드는 하지 않는다) |
| `--dry-run` / `--json-out` | | 계획만 / report 경로 |

## `--visuals` 계약
```json
{"shots": {
  "shot_01": {"image": "assets/studio_kit/characters/mini_rabbit/poses/pose_01_entrance_guard.png",
              "camera": "push_in", "i2v_prompt": "english motion prompt"},
  "shot_03": {"real": "short_20_after_detail.png"},
  "shot_04": {"split": ["before.png", "after.png"], "labels": ["전", "후"], "camera": "static"},
  "shot_05": {"clip": "output/i2v/clip05.mp4"}
}}
```
같은 키를 `shots.json` 샷 안에 직접 넣어도 된다(우선순위: `--visuals` > 샷 키 > 자동).
자동 규칙: `beat` 가 `reframe`/`proof` 이고 `--real-dir` 가 있으면 실사(2장 이상이면 분할), 그 밖에는 `poses/` 에서 비트 순서대로(hook→첫 장, pain→둘째, cta→마지막).

## 게이트 (report.json `gates`)
| 게이트 | 내용 |
|---|---|
| `G1_plan` | 모든 컷에 모션 클립이 생겼다 |
| `G2_duration` | 실제 길이가 `project.duration_s` 와 ±0.35초 이내 |
| `G3_audio` | 오디오 스트림이 있다(TTS 를 켰을 때) |
| `G4_format` | h264 · 1080×1920 |
| `G5_overlays` | 자막 PNG 가 전 컷에 구워졌다 |
| `G6_grid` | 컷 그리드 PNG 가 있다 |

전부 통과해야 종료 코드 0. 하나라도 실패하면 3 + `report.json` 에 이유.

## 직행 레인 등록
`studio/direct_lane.py` 의 `ALLOWED_SCRIPTS` 에 등록돼 있어 `queue/orders/` 에 아래 한 장이면 워커가 클로드 없이 실행한다.
```
DIRECT_SCRIPT: scripts/sian_to_video.py
DIRECT_ARGS: ["--shots","docs/sian/402b/shots.json","--overlays","docs/sian/402b/text-overlays.json",
              "--visuals","docs/sian/402b/visuals.json","--out-dir","D:/cache/sian_video/rab402b",
              "--name","rab402b","--drive-dir","G:/내 드라이브/shorts-queue/rendered"]
DIRECT_NAME: sian_rab402b_video
DIRECT_TIMEOUT: 3600
```

## 실측
- 2026-12-17 클라우드(ffmpeg·PIL, GPU 없음) `--motion still`: 18.00초 · 1080×1920 · 7.2MB · 게이트 6/6 · 약 75초.
- 2026-12-17 집 PC 실전(402b, 최종 `queue/orders/claude_task_406e` → `rab402b_v3`): **18.00초 · 1080×1920 · 30fps · 7.4MB · 게이트 6/6 · 전체 125초**.
  Wan2.2 2컷(48.7s·50.6s, 피크 VRAM 11.7GB, 49프레임) + 켄번즈 3컷, TTS 5줄, 효과음 5개. 드라이브 `shorts-queue/rendered/` 로 복사 확인.
- 같은 실행에서 잡은 버그 2건: ① 클립을 2초 넘게 늘리면 얼굴이 녹음 → `blend_i2v_shot` ② `.srt` 자막 중복 ③ Jua 에 없는 `→` 두부 → `sanitize_text`.
- 켄번즈는 `scale=3×` 로 키운 뒤 zoompan 해서 계단 현상을 줄인다(1080×1920 컷당 약 2~3초).
- Wan2.2 구간은 #385c 실측(480×832 · 2.0초 · 20스텝 · fp8 · 약 54초 · 피크 11.8GB)을 그대로 쓴다.
- 2026-12-17 402b 첫 실전: 2초 클립을 2.8~3.6초로 늘리면 뒤쪽에서 얼굴이 녹는 드리프트가 보였다(2.4초 프레임에서 확인).
  그래서 클립은 앞 `--i2v-hold`(기본 1.3초)까지만 쓰고, 남은 구간은 같은 정지화면 켄번즈로 채운 뒤 0.35초 xfade 로 잇는다(`blend_i2v_shot`).

## 열린 것
- Wan2.2 클립을 480×832 로 뽑아 1080×1920 으로 키우므로 2초 구간만 화질이 부드럽다. 704×1216 이 12GB 에서 OOM 없이 도는지 재시험 여지.
- 자막 `position: center` 는 화면 34% 지점 고정. 캐릭터 얼굴을 피하려면 시안에서 `lower-third` 를 쓰는 편이 낫다.
- BGM 은 `--bgm` 으로 파일을 줘야 한다(자동 생성 없음).
