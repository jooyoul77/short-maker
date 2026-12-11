# 영상 5대 경량 사전 검증 (#197)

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

단독: `python -m studio.tools.video_precheck <영상> [--cuts cuts.json] [--work 폴더] [--expect portrait|landscape]`, `--selftest`.
