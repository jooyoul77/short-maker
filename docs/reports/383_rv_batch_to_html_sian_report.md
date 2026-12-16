# 383 수집본 3편 reverse-video 해부 + HTML 시안 3장 보고서

**3줄 요약**
1. 3편 모두 fetch·measure(기본 OCR)·listen 이 rc 0 이었다. 18.0초 9샷, 15.1초 5샷, 53.9초 25샷이고 평균 컷은 2.0초, 3.0초, 2.2초다.
2. `scripts/rv_sian_html.py` 로 HTML 시안 3장(453,501B, 443,439B, 1,117,305B)과 `sian_index.html`(7,407B)을 만들었다.
3. 드라이브 `shorts-queue/ref_reports/rv_batch_383/` 에 48개 파일을 올렸다. `video.mp4`·오디오는 없다. 남은 것 없음.

## ① HEAD
- 시작 HEAD: `4312c89` / 끝 HEAD: 푸시 후 `git log` 참조(커밋 1개 추가)

## ② 파일
| 구분 | 내용 |
|---|---|
| 리포 신규 | `docs/reports/383_rv_batch_to_html_sian_report.md` 1개 |
| 작업폴더 | `D:\cache\rv_<id>\**` 3개, `D:\cache\rv_batch_383\`(시안 3장 + `sian_index.html`) |
| 드라이브 | `shorts-queue\ref_reports\rv_batch_383\` 48개 (시안 3, `shots_01_<id>.jpg` 3, `sian_index.html`, 편별 폴더 3) |
| 스킬·스크립트 변경 | 0 |

## ③ 게이트
| 게이트 | 결과 |
|---|---|
| G0 | 통과. 리포 변경은 보고서 1개뿐이다. |
| G1 | 통과. 3편 fetch rc 0(5초, 5초, 4초). |
| G2 | 통과. 3편 measure rc 0, OCR 경로는 3편 모두 `default`. `KeyError: 'frame'` 은 발생하지 않았다. |
| G3 | 통과. measures.json, summary.md, transcript.txt, onscreen_text.txt, shots_01.jpg, pacing_map.png, hook_5s.jpg 가 3편 모두 있다. |
| G4 | 통과. 3편 listen rc 0, `listen.json` 있음. |
| G5 | 통과 예외 1건. 3장 모두 샷 카드 수가 샷 수와 같고 9개 절이 다 있다. 크기는 453,501B, 443,439B, 1,117,305B. 150KB 기준은 모두 넘었다. |
| G6 | 통과. `sian_index.html` 7,407B, 3장 링크. |
| G7 | 통과. 48개 파일을 올렸고 BAD 목록이 비어 있다. |
| G8 | 아래 커밋·푸시 결과 참조. |
| G9 | 통과. `studio/.venv` 로 `10 passed`. 시스템 python 에는 pytest 가 없었다. |

## ④ 편별 실행 기록
| 항목 | kIpu42HysIo | hkODqyNppG0 | sG5qgb42a1I |
|---|---|---|---|
| 제목 | 문 열기 전에 누가 왔는지 화면부터 보세요 | 현관문 열면 방이 다 보이는 자취방이라면 | 다이소 바세린 샀다가 뒷면 보고 놀란 사람들 |
| 채널·조회 | 살림꿀단지 · 229,211 | 쓸만한 발견 · 465,308 | 쓱삭숏 · 767,543 |
| 길이·해상도 | 17.97초 · 1080x1920 | 15.09초 · 1080x1920 | 53.94초 · 1080x1920 |
| 샷·컷 | 9·8 | 5·4 | 25·24 |
| 분당 컷 | 26.7 | 15.9 | 26.7 |
| 평균·중앙 컷 | 2.0초·1.57초 | 3.02초·2.96초 | 2.16초·1.82초 |
| 첫 컷 | 1.53초 | 3.33초 | 2.85초 |
| 최장 컷 | 측정값 없음 | 측정값 없음 | 측정값 없음 |
| 화면 텍스트 이벤트 | 9 | 0 | 8 |
| SFX 후보 수 | 7 | 7 | 42 |
| 음악 비율 | 0% | 57.1% | 94.2% |
| LUFS | -16.5 | -14.7 | -18.3 |
| measures `errors` | 없음 | 없음 | 1건(저프레임 반복 경고: 60fps 파일에 새 내용 약 0.9fps, 토킹헤드 안 점프컷은 놓쳤을 수 있음) |
| fetch / measure / listen | rc0 5초 / rc0 45초 / rc0 31초 | rc0 5초 / rc0 29초 / rc0 32초 | rc0 4초 / rc0 118초 / rc0 104초 |

- SFX 수는 `listen.json` 의 `sfx` 항목 개수다. 확신 SFX 만 센 값이 아니라 후보 수일 수 있다.
- 자막 수는 `text_events` 개수로 대신했다.
- `shots.longest` 는 `measures.json` 에 값이 없었다.

## ⑤ HTML 시안
| 편 | 크기 | 샷 카드 | 인라인 이미지 | 9개 절 |
|---|---|---|---|---|
| kIpu42HysIo | 453,501B | 9 | 14 | 모두 있음 |
| hkODqyNppG0 | 443,439B | 5 | 9 | 모두 있음 |
| sG5qgb42a1I | 1,117,305B | 25 | 30 | 모두 있음 |

- `sian_index.html` 은 7,407B이고 시안 3장을 연결한다.
- 생성은 `python scripts/rv_sian_html.py --workdir <폴더> --out <폴더>/sian_<id>.html --url <URL>` 로 했다. 묶음은 `--index --scan` 이다.
- 시안 내용은 요약하지 않았다. 직접 열어 보면 된다.

## ⑥ 남은 것
- 3편의 적용 권장 차이 비교는 금떵이 몫이다.
- `byjlw/video-analyzer` 는 돌리지 않았다. #380 에서 응답이 비었고, 이번 요청은 reverse-video 에서 HTML 로 변환하는 일이라 필요 없었다.
- sG5qgb42a1I 의 저프레임 경고 때문에 컷 수는 실제보다 적을 수 있다.

RESULT {"ok":true,"batch":"383","ids":["kIpu42HysIo","hkODqyNppG0","sG5qgb42a1I"],"fetch_rc":{"kIpu42HysIo":0,"hkODqyNppG0":0,"sG5qgb42a1I":0},"measure_rc":{"kIpu42HysIo":0,"hkODqyNppG0":0,"sG5qgb42a1I":0},"ocr_mode":{"kIpu42HysIo":"default","hkODqyNppG0":"default","sG5qgb42a1I":"default"},"listen_rc":{"kIpu42HysIo":0,"hkODqyNppG0":0,"sG5qgb42a1I":0},"sian":{"kIpu42HysIo":{"bytes":453501,"cards":9},"hkODqyNppG0":{"bytes":443439,"cards":5},"sG5qgb42a1I":{"bytes":1117305,"cards":25}},"index_bytes":7407,"drive_dir":"shorts-queue/ref_reports/rv_batch_383/","drive_files":48,"pytest":"10 passed","report":"ok","start_head":"4312c89","end_head":"see git log"}
