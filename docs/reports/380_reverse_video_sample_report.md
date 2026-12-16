# 380 reverse-video + byjlw/video-analyzer 쇼츠 1편 해부 실측

- 쇼츠 4oO7XWfmYn0 (홍아린 AI, 39.6초, 1080x1920) 를 두 도구로 모두 돌렸다. reverse-video 는 컷 9개·평균 3.96초·OCR 기본(`default`).
- byjlw 는 프레임 8장·전사 279자 성공, 다만 `frame_analyses[].response` 는 8개 모두 빈 값(video_description 4652자는 있음).
- 드라이브 `shorts-queue/ref_reports/rv_4oO7XWfmYn0/` 에 분석 산출물 17개 업로드(원본 영상·오디오·frames 제외).

## ① HEAD
- 시작 HEAD: 902185a (기준 329f627 이상) · 끝 HEAD: 푸시 후 RESULT 참조

## ② 파일
| 구분 | 내용 |
|---|---|
| 리포 | docs/reports/380_reverse_video_sample_report.md (신규 1개) |
| 작업폴더 | D:\cache\rv_4oO7XWfmYn0\ (video.mp4, meta.json, measures.json, summary.md, transcript.txt, onscreen_text.txt, listen.json, byjlw_analysis.json, img/*, 로그) |
| 드라이브 | summary.md, measures.json, transcript.txt, onscreen_text.txt, listen.json, byjlw_analysis.json, img/ 11개(hook_5s, pacing_map, palette, sheet_01~04, shots_01, strip_0000.00s, strip_0009.40s, text_crops) = 17개 |
| 스킬 | 패치 없음(로컬 커밋 없음) |

## ③ 게이트
| 게이트 | 결과 |
|---|---|
| G0 | PASS (리포 변경 = 보고서 1개) |
| G1 | PASS fetch rc 0, 5초, video.mp4 2,749,567 B / 39.64초 |
| G2 | PASS measure rc 0, OCR 경로 default, KeyError 없음, errors 1건(아래) |
| G3 | PASS measures.json 64,894B(최종)·summary.md 7,790B·transcript.txt 839B·onscreen_text.txt 3,878B·pacing_map.png·hook_5s.jpg·palette.jpg·text_crops.jpg·sheet_*·shots_* 존재 |
| G4 | PASS listen rc 0, 60초, listen.json 16.7KB, summary.md 에 Listening 절 |
| G5 | PASS strips rc 0, strip_0000.00s.jpg·strip_0009.40s.jpg |
| G6 | PASS byjlw rc 0, 124초, frames_extracted 8, transcription_successful true, 비어있지 않은 response 0개 (qwen3-vl thinking 추정, 스모크와 동일) |
| G7 | PASS 드라이브 17개, video.mp4·오디오·frames 없음 |
| G8 | 보고서 커밋·푸시 (RESULT 참조) |

## ④ reverse-video
- 영상: "영상만 던지면 편집 끝! 클로드 코드로 편집 시키는 법" / 홍아린 AI / 조회 1293 / av1 / 실제 fps 17.4 (30fps 파일)
- 명령·rc·초: `fetch.py <url> <W>` 0/5s · `measure.py <W> --model small` 0/115s · `listen.py <W>` 0/60s · `strips.py <W> 0`, `strips.py <W> 9.4` 0
- OCR 경로: default (패치·폴백 불필요, 스킬 저장소 ff3b3a2 그대로)
- measures: 샷 10, 컷 9 (분당 13.6), 평균 3.96초·중앙 3.25초·p10 1.02·p90 8.29, 최단 0.27·최장 9.37, 첫 컷 9.37초(첫 5초 컷 0), 컷 타입 2(new 8·punch 1), 플래시 2, 펀치줌 1(x3.28), 영역변화 0
- 자막/텍스트: 텍스트 있는 프레임 60.8%, 이벤트 147, 종류 3(text 58·ui/small 78·caption 11), 캡션 11 (분당 16.7, 2단어, 유지 중앙 0.37초, 화면 점유 19.0%)
- 음성: `transcript.txt` 에 Whisper small 한국어 전사 15줄이 정상 생성됨(첫 줄 "편집하느라 또 밤새고 있어?"). `measures.json` `speech.words` 1·말하는 구간 0.5% 는 전사 실패가 아니라 measure.py 의 `WORD_RX = [A-Za-z0-9']+` 가 한글 단어를 세지 않아 숫자 '1' 하나만 집계된 것(상류 한계). 같은 영상에 byjlw(medium)도 279자 전사 성공 — 오인식 예: small "트럼프트는" vs medium "프롬프트는".
- SFX: measure.py 후보 11개, listen.py 분류 = 확신 효과음 4개(a fast swoosh transition 0:00.2, a punch impact 0:00.5, a cartoon boing 0:10.1, a video game coin sound 0:17.8) + 음악 일부 7개. LUFS -19.9, LRA 3.4, true peak -2.4
- errors 1건: "many frames repeat the one before (new content averages ~17.4 fps in a 30 fps file ...): cuts were judged against the other new frames only, so jump cuts inside a talking-head shot can't be told from movement and may be missed; layout and shot changes are counted"
- listen: 음악 존재 구간 81.6%, 장르 Electronic music(점수 0.009, 낮음), 분위기 Funny/Exciting, 음성 구간 38개, SFX 후보 11개 분류

## ⑤ byjlw/video-analyzer
- 명령: `video-analyzer.exe D:/cache/rv_4oO7XWfmYn0/video.mp4 --config D:/tools/video-analyzer/config --model qwen3-vl:8b --whisper-model medium --language ko --max-frames 8` rc 0, 124초
- metadata: client ollama, model qwen3-vl:8b, frames_extracted 8, frames_processed 8, audio_language ko, transcription_successful true
- 전사 279자, 앞부분: "편집하느라 또 밤새고 있어? 상위 1%는 벌써 클로드한테 편집시키고 있어 ..."
- frame_analyses 8개, 비어 있지 않은 response 0개. 각 항목이 `done_reason: length`·`eval_count: 300` 이고 `thinking` 이 1,000~1,250자 — qwen3-vl thinking 이 300토큰 한도를 다 써서 최종 response 전에 잘린 것(원인 확인). video_description(dict)은 response 1,425자(직렬화 4,672자) 생성됨. 이전 산출은 analysis_prev_378.json 으로 보존.

## ⑥ 남은 것
- 상류 measure.py `KeyError: 'frame'` 이슈는 이번 영상에서 재현되지 않음(#379 패치 불필요했음). 이슈 보고는 주열님 확인 후.
- 두 도구 전사 비교: small(transcript.txt 15줄) vs medium(279자) — 둘 다 성공, 소수 오인식 차이. `speech.words` 1 은 한글 미집계 한계.
- ※ 금떵이 사후 검수(2026-12-16 17:5x, Drive 산출물을 직접 내려받아 measures.json·listen.json·byjlw_analysis.json 원문과 대조): 위 캡션 수·SFX 수·영역변화·전사 설명·byjlw response 빈 값 원인을 원문 기준으로 정정.

RESULT {"ok":true,"video_id":"4oO7XWfmYn0","workdir":"D:\\cache\\rv_4oO7XWfmYn0","fetch_rc":0,"measure_rc":0,"ocr_mode":"default","patch_commit":"","listen_rc":0,"strips_rc":0,"byjlw_rc":0,"byjlw_frames":8,"drive_dir":"shorts-queue/ref_reports/rv_4oO7XWfmYn0/","drive_files":["summary.md","measures.json","transcript.txt","onscreen_text.txt","listen.json","byjlw_analysis.json"],"report":"ok","start_head":"902185a","end_head":"see git log"}
