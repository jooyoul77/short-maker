# assets/sfx/plink — plinkfx CC0 실음원 (Phase 240)

`studio/pipeline/sfx.py::ensure_sfx()` 가 `assets/sfx/plink/<kind>.wav` 를 **가장 먼저** 집는다.
여기 파일이 없으면 `assets/sfx/<kind>.wav`(직접 넣은 파일) → numpy 합성음 순으로 내려간다.

## 출처·라이선스
- 원본: <https://github.com/maximilianfeix/plinkfx> v0.3.0 — **소리 정의와 렌더 결과는 CC0 1.0** (`LICENSE-SOUNDS`), 엔진·도구 코드는 MIT (`LICENSE`).
- CC0 이므로 상업 사용·수정·재배포 가능, 표기 의무 없음. 아래 표기는 예의상 남긴다.

## 파일 (4개, 48 kHz · stereo · pcm_s16le)
| kind | plinkfx 원본 | 길이 | 피크 | 교체한 합성음 | 쓰이는 곳 |
|---|---|---|---|---|---|
| `pop` | `ui/pop` | 0.067초 | -5.5 dBFS | pop 0.12초, -5.5 dBFS | 훅 진입(0초)·CTA 배지 |
| `whoosh` | `world/whoosh` | 0.436초 | -3.0 dBFS | whoosh 0.25초, -3.0 dBFS | 큰 장면 전환(최대 2회) |
| `ding` | `pickup/xp-orb` | 0.431초 | -2.0 dBFS | ding 0.35초, -3.5 dBFS | 가격·숫자 배지 |
| `snap` | `ui/click` | 0.071초 | -3.0 dBFS | snap 0.09초, -3.0 dBFS | 비포→애프터 컷 전환 |

- plinkfx 원본은 48 kHz **mono** 다. 우리 믹스(`ffmpeg.final_args`)와 같은 형식으로 맞추려고 stereo 로 올렸다
  (`-ac 2` 는 채널당 -3 dB 를 먹으므로, 변환 **뒤**에 피크를 다시 맞췄다).
- 피크는 "교체 대상이던 합성음"의 피크에 맞췄다. 그래야 `-14 ~ -12 dB` clamp 와 기존 믹스 밸런스가 그대로 유지된다.
- 배치 규칙(최대 6회·1.2초 간격·VAD 로 말소리 회피·볼륨 clamp)은 건드리지 않았다. 소리만 바뀐다.

## 다시 만들 때
```
npx -y plinkfx@0.3.0 render pop -o raw.wav            # 또는 릴리스 zip 의 ui/pop-1.wav
npx -y plinkfx@0.3.0 render whoosh -o raw.wav        # world/whoosh-1.wav
npx -y plinkfx@0.3.0 render xp-orb -o raw.wav        # pickup/xp-orb-1.wav  (ding 자리)
npx -y plinkfx@0.3.0 render click -o raw.wav         # ui/click-1.wav      (snap 자리)

ffmpeg -y -i raw.wav -ac 2 -ar 48000 -c:a pcm_s16le out.wav
ffmpeg -hide_banner -nostats -i out.wav -af volumedetect -f null -   # max_volume 확인
ffmpeg -y -i out.wav -af "volume=<목표-측정>dB" -ac 2 -ar 48000 -c:a pcm_s16le <kind>.wav
```

## 되돌리기
- 전체: 이 폴더(`assets/sfx/plink/`)를 지우면 예전 합성음으로 돌아간다.
- 한 종류만: 그 `<kind>.wav` 만 지운다(예: `pop.wav` 만 지우면 훅·CTA 만 합성음으로 돌아간다).
- 주문서 단위 선택은 없다 — `export.sfx.kind` 로 이름을 바꾸려면 `assets/sfx/plink/` 에 없는 이름(예: `kitchen_snap`)을 써야 한다.

## 주의
`assets/` 는 `.gitignore` 대상이라 이 4개만 `git add -f` 로 추적한다(합성·BGM·백업 파일은 커밋하지 않는다).
