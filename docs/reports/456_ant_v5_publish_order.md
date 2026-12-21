# 앤트로픽 v5 공개 — 차단 원인과 실행 방법 (2026-12-21, #7905953253)

## 원인
- 허용 목록에는 `youtube_uploader.py` 가 이미 있습니다(`studio/direct_lane.py`, 커밋 1916cd23, 12-18 05:59).
- 워커 프로세스는 그보다 먼저(12-18 04:09) 켜져 예전 목록을 들고 있었습니다.
- 조치: `output/worker/restart.flag` 생성. 진행 중인 작업이 끝나면 워커가 새 코드로 다시 켜집니다(재기동 완료는 아직 확인 전).

## 방법 A — 채팅방 댓글 (권장, 1~2분 뒤)

```
DIRECT_SCRIPT: youtube_uploader.py
DIRECT_ARGS: ["--video","D:/shorts-maker/work/ant_ndx/v5/render/econ_ant_ndx_20261221_cnn_v5.mp4","--meta","D:/shorts-maker/work/ant_ndx/v5/render/econ_ant_ndx_20261221_cnn_v5_meta.txt","--script","D:/shorts-maker/work/ant_ndx/v5/render/econ_ant_ndx_20261221_cnn_v5.script.txt","--channel","숫자로 읽는 세상","--visibility","public","--playlist","오늘의 경제 쇼츠"]
DIRECT_TIMEOUT: 3600
```

## 방법 B — 집 PC PowerShell 1줄 (바로 공개됩니다)

```
cd D:\shorts-maker; .\studio\.venv\Scripts\python.exe youtube_uploader.py --video work/ant_ndx/v5/render/econ_ant_ndx_20261221_cnn_v5.mp4 --meta work/ant_ndx/v5/render/econ_ant_ndx_20261221_cnn_v5_meta.txt --script work/ant_ndx/v5/render/econ_ant_ndx_20261221_cnn_v5.script.txt --channel "숫자로 읽는 세상" --visibility public --playlist "오늘의 경제 쇼츠"
```

A 와 B 중 하나만 실행합니다.

## 참고
- `scripts/publish_bundle.py` 는 채널이 `오늘의 리빙픽` 으로 고정이라 이 영상에는 쓰면 안 됩니다.
- 업로더의 업로드 게이트가 불합격(`qc_failed`)을 내면 공개되지 않습니다(이번 작업에서는 게이트를 돌리지 않았습니다).
