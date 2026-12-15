# studio/tools 분석 도구 — 오픈소스 라이선스 대장 (video_motion_analyzer)

| 부품 | 역할 | 출처 URL | 라이선스 | 버전 | 사용 위치 | 상업 가능 |
|---|---|---|---|---|---|---|
| PySceneDetect | 컷 감지(ContentDetector 27 / min 8) | https://github.com/Breakthrough/PySceneDetect | BSD-3-Clause | 0.7.3 | `video_motion_analyzer.detect_cuts` | O |
| mediapipe | FaceLandmarker·PoseLandmarker 런타임 | https://github.com/google-ai-edge/mediapipe | Apache-2.0 | 1.4.0 (anchor_gaze_gesture venv) | `cmd_track` | O |
| face_landmarker.task | 얼굴 478점·blendshape·변환행렬 모델 | https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker | Apache-2.0(배포 모델) | 기존 파일 재사용 | `work/anchor_gaze_gesture/models/` | O |
| pose_landmarker_full/lite.task | 포즈 33점 모델 | https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker | Apache-2.0(배포 모델) | float16 latest | `work/anchor_gaze_gesture/models/` | O |
| opencv-python | 디코드·Farneback optical flow·시트 그리기 | https://github.com/opencv/opencv-python | Apache-2.0 | 5.1.0 | `cmd_track`·시트 | O |
| numpy | 수치 | https://numpy.org | BSD-3-Clause | 2.5.5 | `cmd_track` | O |
| Pillow | (이 도구는 쓰지 않음 — cv2 로 그림) | https://python-pillow.org | HPND | 13.0.0 | 미사용 | O |
| yt-dlp | 분석용 영상 다운로드 | https://github.com/yt-dlp/yt-dlp | Unlicense | 2026.11.23 | `download` | O |
| ffmpeg / ffprobe | 오디오 쉼 검출·메타 | https://ffmpeg.org | GPL 빌드 — 실행 파일로만 호출(링크 안 함) | 9.1 | `audio_analysis`·`probe` | O(실행 파일 호출) |
| article-to-art(스킬) | 주제→핵심 갈등→생활 비유 3종 규칙 | https://github.com/stlin256/article-to-art | MIT | main(depth 1) | `~/.claude/skills/article-to-art`·`contrast_visual` | O |
| Z-Image-Turbo | 16:9 실사 플레이트 생성(ComfyUI) | https://github.com/Tongyi-MAI/Z-Image | apache-2.0 | 로컬 설치본 | `contrast_visual.generate_plate` | O |
| 우리 코드 | video_motion_analyzer | — | 사내 | — | studio/tools | O |
| trendspyg | 한국 구글 트렌드 RSS·Explore 수집(키 불필요) | https://github.com/flack0x/trendspyg | MIT | 1.9.0 | `trend_keywords.fetch_rss`/`fetch_explore` | O |
| Agentic-SEO-Skill | 블로거 SEO 검사 항목(JSON-LD·구조·메타) 규칙만 stdlib 로 새로 구현 | https://github.com/Bhanunamikaze/Agentic-SEO-Skill | MIT | — | `blog_seo_gate` (코드 복사 없음, 규칙 참고) | O |
| GoogleIndexingAutomation | RSS diff + 상태 파일 + 일일 200건 제출 구조 | https://github.com/cruizviquez/GoogleIndexingAutomation | MIT | — | `blogger_indexing` (구조만 따름, 새로 구현) | O |
| agentic-engineer-blog | seo_check·Vale 발상만 참고 | https://github.com/Mandalorian007/agentic-engineer-blog | 라이선스 없음(모든 권리 유보) | — | 코드 미사용 — 규칙은 우리 것으로 새로 씀 | 참고만 |
| NCBI E-utilities | PubMed 검색·초록 수집(키 불필요, 2 req/s 이하) | https://www.ncbi.nlm.nih.gov/books/NBK25497/ | NCBI 이용 약관(공공 데이터, 재배포 시 출처 표기) | v1(공개 API) | paper_topic_miner | O |

## 확인
1. InsightFace 미설치 확인: `pip list | findstr /i insight` → anchor_gaze venv 0건 · studio venv 0건. `git grep -il insightface -- '*.py'` → studio/anchor_tuner/mouth_musetalk.py tests/test_anchor_tuner_mouth.py 
2. 비상업 부품 0건 (InsightFace·YOLO-pose(AGPL)·OpenPose·유료 API 미사용).
3. 확인 필요: ffmpeg GPL 빌드를 재배포하게 되면 GPL 조건 재검토 / mediapipe 모델 카드 약관은 배포 시점 재확인 / 분석한 영상 자체의 저작권(분석용 임시 보관만, 재배포 금지).
