> **갱신 규칙: 새 부품을 넣으면 여기 먼저 적는다.** (2026-12-12 #253 기준, 설치된 실제 버전·리포 안 LICENSE/NOTICE 확인. 못 연 것은 "확인 필요")

# 앵커 스튜디오 부품 라이선스 대장

| 부품 | 역할 | 출처(URL) | 라이선스 | 버전·커밋 | 사용 위치 | 상업 가능 |
|---|---|---|---|---|---|---|
| MuseTalk 1.5 코드 | 입 모양(립싱크) | https://github.com/TMElyralab/MuseTalk | MIT (Tencent Music Entertainment, MuseTalk/LICENSE 열어 확인) | 커밋 c7513c27 (`work/anchor_lipsync/MuseTalk`) | `mouth_musetalk.py` 가 외부 프로세스로 호출 | 가능 |
| MuseTalk 1.5 가중치 `unet.pth` | 입 모양 모델 | https://huggingface.co/TMElyralab/MuseTalk | HF 모델카드 license 필드 = `mit` (**2026-12-12 HF API 조회**; #248 때는 "별도 표기 없음"이었음). NOTICE 는 "HDTF·비공개 데이터로 학습, 상업화는 HDTF 소유자와 확인" 이라고 적음 | HF sha b32b9e5e (2026-12-12 조회) | 같은 곳 | **조건부 — HDTF 데이터 상업 이용은 확인 필요** |
| sd-vae-ft-mse | 이미지 인코딩/디코딩 | https://huggingface.co/stabilityai/sd-vae-ft-mse | MIT (MuseTalk/NOTICE) | 설치본 `models/sd-vae` | MuseTalk 내부 | 가능 |
| whisper-tiny | 음성 특징 | https://github.com/openai/whisper | MIT (NOTICE) | `models/whisper` | MuseTalk 내부 | 가능 |
| DWPose (dw-ll_ucoco_384) | 얼굴 랜드마크 | https://huggingface.co/yzd-v/DWPose | Apache-2.0 (NOTICE) | `dw-ll_ucoco_384.pth` | MuseTalk 내부 | 가능 |
| face-parse-bisent (79999_iter·resnet18) | 입 영역 마스크 | https://github.com/zllrunning/face-parsing.PyTorch | MIT (NOTICE). resnet18-5c106cde 는 torchvision 배포 가중치 — 라이선스 **확인 필요** | `models/face-parse-bisent` | MuseTalk 내부 | 가능(resnet18 확인 필요) |
| LatentSync syncnet | 동기 점수 | https://github.com/bytedance/LatentSync | Apache-2.0 (NOTICE) | `models/syncnet/latentsync_syncnet.pt` | MuseTalk 내부 | 가능 |
| face-alignment / S3FD | 얼굴 검출 | https://github.com/1adrianb/face-alignment | BSD (METADATA). S3FD 가중치 라이선스 **확인 필요** | face_alignment 1.5.0 | MuseTalk 내부 | 가능(S3FD 확인 필요) |
| mmpose | 포즈 추정 | https://github.com/open-mmlab/mmpose | Apache-2.0 (METADATA) | 1.3.2 | MuseTalk 내부 | 가능 |
| mmdet | 검출 | https://github.com/open-mmlab/mmdetection | Apache-2.0 (METADATA) | 3.3.0 | MuseTalk 내부 | 가능 |
| mmcv-lite | mmlab 공통(CPU판) | https://github.com/open-mmlab/mmcv | 리포 LICENSE 파일 있음(Apache-2.0 로 알려짐, METADATA 에 값 없음 — **확인 필요**) | 2.1.0 | MuseTalk 내부(`mmcv.ops` 더미는 sitecustomize) | 확인 필요 |
| mmengine | mmlab 엔진 | https://github.com/open-mmlab/mmengine | LICENSE 파일 있음(Apache-2.0 로 알려짐 — **확인 필요**) | 0.10.7 | MuseTalk 내부 | 확인 필요 |
| mediapipe | 얼굴 랜드마크 478점(캐시 1회) | https://github.com/google/mediapipe | Apache 2.0 (METADATA) | 1.4.0 (`work/anchor_gaze_gesture/venv`) | `landmarks.py` 최초 1회만 | 가능 |
| torch / torchvision | 추론 | https://pytorch.org | BSD-3-Clause / BSD (METADATA) | 2.5.1+cu121 / 0.20.1+cu121 | MuseTalk venv | 가능 |
| numpy | 수치 | https://numpy.org | BSD 계열(METADATA 에 저작권 문구만 — 표준 BSD-3, **확인 필요**) | 1.26.4 | 전체 | 가능 |
| opencv-python | 영상 처리 | https://opencv.org | Apache 2.0 (METADATA) | 4.9.0.80 (MuseTalk venv) | 전체 | 가능 |
| ffmpeg (Gyan full build) | 인코딩·합성 | https://ffmpeg.org | 이 빌드는 `--enable-gpl --enable-version3` (GPL v3) | 9.1-full_build (gyan.dev) | 별도 실행 파일로만 호출 | 가능(GPL — 아래 ②) |
| `studio/anchor_tuner/` | 우리 코드 | 이 리포 | 사내 전용(비공개) | #253 커밋 | 앵커 스튜디오 | 사내 사용 |

## ① InsightFace 검증 → **비상업 부품 0건**
- `venv\Scripts\pip.exe list | findstr /i insight` → 결과 없음(종료코드 1). 설치 패키지 96개 중 insightface 0개.
- `MuseTalk\requirements.txt` grep `insightface` → 0줄(종료코드 1).
- `git grep -il insightface` → 코드 0건. 문서·지시서 4개(`docs/reviews/anchor_lipsync_preview_report.md`·`queue/done/…248·249·250`·이번 지시서)만 "LivePortrait 는 InsightFace 때문에 제외" 처럼 **언급**.
- 판정: 설치·코드에 InsightFace 없음. 다만 위 표의 "확인 필요" 4건(HDTF 상업 확인, resnet18, S3FD, mmcv/mmengine/numpy 문구)은 사실 확인 전까지 상업 사용 결론을 내리지 않는다.

## ② GPL 분리
ffmpeg(GPL v3 빌드)는 `subprocess` 로 별도 실행 파일만 호출한다. 우리 코드와 링크·내장되지 않는다.

## ③ 갱신 규칙
새 부품을 넣으면 이 표에 먼저 적는다(이름·출처·라이선스·버전·사용 위치·상업 가능).
