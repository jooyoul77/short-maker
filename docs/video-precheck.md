# 영상 5대 경량 사전 검증 (#197) · 품질 5대 KPI (#199)

`studio/tools/video_precheck.py`. 렌더 뒤 AI·GPU 없이 검사한다. **검사 불가면 막지 않는다**(`skipped`).

| 룰 | 방법 | 불합격 |
|---|---|---|
| container | ffprobe | 59초 초과 · 해상도 다름 · 오디오 없음 |
| subtitle | Pillow 글자 폭 | 화면 폭 초과 · 빈 줄 · 3줄 이상 |
| cuts | 컷 세그먼트 sha256 | 세그먼트 파일 없음 |
| sync | 이미 있는 단어 타임스탬프 (새 STT 없음) | 시작 0.2초 초과 · 끝이 말 끝~+0.5초 밖 |
| frames | ffmpeg blackdetect·freezedetect | 검은 화면 0.2초 이상 · 정지 합계 4초 초과 |

`work/<이름>/video_manifest.json`: 컷별 `spec_hash`·`file_hash`·`status`. 통과 컷(`pass`·`locked`)은 잠그고, 실패 컷만 최대 2라운드 다시 렌더한다.

주문서 키:
- `video_precheck` (기본 true): 결과를 리포트 `video_precheck` 에 남긴다. 렌더를 실패시키지 않는다.
- `video_precheck_rerender` (기본 false): 실패 컷 재렌더.
- `video_manifest_lock` (기본 false): 다음 실행에서 잠긴 컷 세그먼트 재사용.

## 품질 5대 KPI 성적표 (#199)

| KPI | 방법 | X 판정 |
|---|---|---|
| ① 대사·발음 | `voice_precheck_report.json` 집계(새 STT 없음) | 선검증 불합격 (없으면 `-`) |
| ② 컷·신 | `check_cut_rhythm` | 컷이 상한 초과 (짧은 컷은 경고만) |
| ③ 첫 3초 훅 | `check_hook` 정규식(훅 카드 + 3초 안 자막) | 질문·문제형도 숫자+단위도 없음 |
| ④ 자막 | `subtitle` + `sync` 룰 | 둘 중 하나라도 불합격 |
| ⑤ 소리 | `check_sound` (ffmpeg, 오디오만) | 0.5초 이상 무음(-35dB, 앞 0.5초·끝 1.2초 제외) 또는 컷 음량 편차 10dB 초과 (6dB 초과는 경고) |

- ⑤ 는 최종 mp4(BGM 믹스 뒤) + `work/<이름>/narration.wav`(믹스 전 내레이션, 있으면 · 이슈 쇼츠) 두 트랙을 잰다. 끝 여백(CTA 3초)은 `narration_end`(마지막 대사 끝)로 제외 (#201).
- 컷 프로파일: 제품 쇼츠는 `product`(0.7~3.0초), 이슈 쇼츠는 `issue`(2.0~5.0초).
- 결과: 리포트 `kpi` + `work/<이름>/video_kpi_report.json` + 로그 한 줄 `품질 KPI: …`.
- `strict_kpi` (주문 키, 기본 false): false 면 리포트·경고만. true 면 실패 반환(이슈: 종료 코드 5, 제품: RuntimeError·드라이브 업로드 안 함)하고 실패 컷을 잠금·재렌더 대상으로 표시한다. 검사 자체를 못 하면 막지 않는다.
- 이슈 주문서도 `video_precheck`·`strict_kpi` (true/false)를 받는다.

## 이슈·통계 쇼츠 (#198)

- `shorts_issue_json`·`shorts_render` 는 렌더 뒤 자동 검사 후 `video_manifest.json` 을 `mode: spec`(컷 스펙 해시만)으로 남긴다. 실패해도 렌더는 계속한다. 끄기: 주문 객체 `video_precheck: false`.
- **컷별 재렌더는 없다**: 두 렌더러는 프레임을 한 번에 인코딩해 세그먼트 파일이 없다(재렌더는 제품 쇼츠만).

단독: `python -m studio.tools.video_precheck <영상> [--cuts cuts.json] [--work 폴더] [--expect portrait|landscape]`, `--selftest`.
