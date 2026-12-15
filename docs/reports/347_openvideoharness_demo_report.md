# #347 OpenVideoHarness 격리 설치·시범편 보고서 (1번 감독 시스템)

시작 HEAD `6659ef5` · 끝 HEAD: 이 보고서 커밋(아래 RESULT 의 commit). TTS 0회 · 유료 0회 · 업로드 0회. 리포 변경은 이 문서 1개뿐(`queue/state.json` 의 변경은 워커 몫이라 건드리지 않음).

## 1. 설치
- 경로 `D:\tools\OpenVideoHarness` · clone HEAD `d606fec` (`--depth 1`, autocrlf=false/eol=lf, 한 번에 성공).
- 사전 점검: node v24.14.0 · ffmpeg/ffprobe 9.1 · Python 3.14.3 · uv 0.13.15 · Chrome 설치됨. Node 22 보충·uv 설치는 필요 없었다.
- `doctor --first`: "Not ready" — 부족하다고 한 것은 **Claude Code/Codex(에이전트 CLI)와 TTS** 뿐. 이번엔 에이전트를 OVH 안에서 안 돌리고 음성도 기존 mp3 라서 해당 없음. (page 엔진 렌더에는 영향 없었다.)
- **Windows 함정 1건**: LF 로 clone 하면 `bin\vh.cmd`·`ovh.cmd` 가 "배치 라벨을 찾을 수 없다(path_done)"로 죽는다. `.cmd` 2개만 CRLF 로 바꿔 해결(`sed -i 's/$/\r/'`). 지시서의 "eol=lf" 지시와 충돌하므로 다음 시스템 설치 때 `.cmd` 는 CRLF 로 둘 것. 격리 폴더 안의 수정이다.
- 격리 확인: `D:\shorts-maker` 에 OVH 산출물 0 · `~/.claude/skills` 45개 → 45개(불변) · `install-skill` 미실행.
- 실제로 설치한 것: **0개**(npm·pip·uv 패키지 모두 0). clone + `LOCAL.md` 복사만.

## 2. 제작
프로젝트 `D:\tools\OpenVideoHarness\projects\2026-12-15-fx816-822` · 프레임 569 · 렌더 17초(4 workers, 29ms/프레임).
```bash
git -c core.autocrlf=false -c core.eol=lf clone --depth 1 --single-branch https://github.com/ZLHad/OpenVideoHarness.git /d/tools/OpenVideoHarness
cd /d/tools/OpenVideoHarness && cp -n LOCAL.example.md LOCAL.md
sed -i 's/$/\r/' bin/vh.cmd bin/ovh.cmd
./bin/vh.cmd doctor --first
./bin/vh.cmd new 05-data-story fx816-822 --engine page --aspect 16:9 --res 1080p --effort quick --lang en --no-install
# BRIEF.md, film.html 작성 → audio/narration_341.mp3 복사(sha256 일치)
./bin/vh.cmd frames <P> --at 0.5,3.8,5.5,7.9,9.5,11.0,12.9,14.5,16.5,18.8
./bin/vh.cmd render <P> --out <P>/out/draft.mp4 --workers 4 --crf 16            # → 570프레임/19.000초 (올림)
./bin/vh.cmd render <P> --out <P>/out/draft.mp4 --frames 0:569 --workers 4 --crf 16 --fresh   # → 569프레임
./bin/vh.cmd mux <P>/out/draft.mp4 <P>/audio/narration_341.mp3 <P>/out/director_347_ovh_demo.mp4
./bin/vh.cmd check <P>
./bin/vh.cmd sheet <P>/out/director_347_ovh_demo.mp4
```
- 처음 렌더는 `DURATION 18.9667` 을 **570프레임(19.000초)으로 올림**했다. 완료 조건(18.94~18.99)을 맞추려 `--frames 0:569` 로 다시 렌더(수정 1회, +17초).
- `frames` 확인은 1회에 통과(수정 0회).

## 3. 4컷 표
| 컷 | 시간 | 연출 | 카피 | 새로 움직인 것 |
|---|---|---|---|---|
| C1 | 0.00–4.10 | 2분할, 남색 패널의 円+번지는 링+스캔선, 헤드라인 상승, 규칙선, 날짜 타이핑 | 19년 만에 / 가장 낮은 엔화 / 2026.12.07 · 100엔 = 816.28원 | 격자 흐름, 스캔선, 링, 줄별 입장, 선 긋기, 타이핑 |
| C2 | 4.10–8.12 | 12px 와이프 후 우하향 도식, 6.6초 점 착지+링, 숫자 890→816.28 롤다운 | 816.28 원 / 19년 만에 가장 낮은 값 | 곡선 그려짐, 머리점, 착지 링, 숫자 굴러내림, 점선 흐름 |
| C3 | 8.12–13.25 | 같은 그래프에서 빨간 선이 위로 꺾임, 10.9초 822.26 착지(1.06→1.0), 하단 띠 채움 | 822.26 원 / 12월 11일 · 6원 가까이 반등 | 반등선, 숫자 롤업, 착지 스케일, 띠 채움 |
| C4 | 13.25–18.97 | 와이프 후 "다음 주 일본은행 금리 결정" 하강, 816 방어선 점선, "816원 선" 라벨, "지켜질까?" 우→좌 슬라이드, 마지막 1.5초 눌리는 점 | 다음 주 일본은행 금리 결정 / 816원 선, 지켜질까? | 점선 흐름, 질문 슬라이드, 점 바운스(마지막 프레임도 운동 중) |

## 4. 수치
- 1920×1080 · 30fps · 569프레임 · **영상 18.9667초** · 음성 18.9435초(파일), mux 후 오디오 스트림 18.9667초(AAC, 끝의 0.023초는 무음 패딩) · 시작 오프셋 **0**(video/audio 모두 start_time 0).
- 용량 2,684,505 bytes · 평균 비트레이트 약 1,132 kbps(영상 ≈937 / 오디오 ≈185 kbps).
- `check`: **종료 0, 통과**. spec(해상도·fps·프레임·길이) PASS · 고립 프레임 없음 PASS · 색(BT.709 태그 4종) PASS · 경고 3건:
  - 검은 화면 4.37–4.87s, 13.37–13.67s — 와이프 직후 거의 빈 어두운 배경(차트가 아직 안 그려진 구간). 의도한 블랙 아님. 다음 판에서 와이프 직후 요소를 일찍 배치하면 해결(미수정, 시간 절약).
  - 라우드니스 -16.1 LUFS(OVH 기본 목표 -14와 -2 차이) — 기존 승인 음성이 원래 -16 이라 그대로 둠.
  - 움직임: 프레임 쌍의 28% 만 0.5% 이상 움직임, 2초 이상 정지 구간 11%.
- `readcheck`·`determinism` 은 별도 실행하지 않음(생략). `sheet`: OVH 정식 도구로 생성(ffmpeg 폴백 불필요, uv 다운로드 지연 없음).
- 드라이브 `G:\내 드라이브\shorts-queue\director_compare_347\`: 영상(2,684,505 bytes, 18.9667초 — 원본과 동일), contact sheet PNG, `director_347_film.html`, `director_347_frames/` 10장.

## 5. OVH 가 해 준 것 vs 손으로 한 것
- **OVH**: 프로젝트 골격·BRIEF 템플릿, 프레임 추출(`frames`), Chrome 직접 구동 렌더+청크 병렬+x264, 먹싱 길이 검증, `check`(spec·블랙·색·라우드니스), contact sheet.
- **손**: 컷 시간을 음성 무음 지도에 맞춘 것, BRIEF 작성, 모든 연출·애니메이션·색·카피(film.html 약 250줄 전부), 와이프·착지 타이밍, 숫자 롤링, 프레임 점검.
- **OVH 가 안 해 준 것**: 연출 자체. page 엔진은 빈 캔버스 계약(`window.film`)만 주므로 "감독"은 에이전트·사람 몫이다. `doctor` 가 요구한 에이전트 CLI 가 곧 그 감독이다.
- **마찰**: Windows `.cmd` 줄바꿈 문제, doctor 출력이 CP949 로 깨짐(`PYTHONUTF8` 로도 안 풀림 — 영어 메시지 일부는 정상), 렌더가 길이를 올림.

## 6. 15분 롱폼 판단
- 좋았던 점: ① 설치가 clone 한 번(0 패키지)이고 19초 렌더가 17초 — 15분(27,000프레임)도 약 14~15분 예상. ② 렌더가 청크 단위라 끊겨도 이어서 가능, 컷 단위 캐시(`edit.json`)가 있어 부분 수정이 싸다. ③ `check`·`sheet` 가 자동으로 실패 원인을 짚어 준다(스펙·블랙·라우드니스).
- 막힌 점: ① 모든 연출을 코드로 직접 써야 해 15분이면 film.html 이 수천 줄이 된다(템플릿·컴포넌트 `components/` 활용 필요). ② 컷 시간을 음성에 손으로 맞춰야 함(OVH 의 `tts` 는 `timeline.json` 을 주지만 외부 mp3 에는 없음). ③ Windows 에서 `.cmd`·인코딩 잔마찰.
- 예상 병목: 렌더보다 **연출 코드 작성 토큰**과 **컷 관리**(15분 = 컷 80~150개, 컷별 `shots`/`texts` 등록). 자료 이미지·도표를 "가득" 채우려면 에셋 수집 단계가 별도로 필요하다(OVH 는 `assets`·라이선스 기록은 제공).

RESULT {"ovh_head":"d606fec","installed":"D:\\tools\\OpenVideoHarness","node":"v24.14.0","uv":"yes","project":"projects/2026-12-15-fx816-822","video":{"w":1920,"h":1080,"fps":30,"dur":18.97,"bytes":2684505,"audio_dur":18.9435,"offset":0.0},"check":"pass","sheet":"ovh","drive":"ok","commit":"see git log"}
