# #323 코지 BGM 비교 샘플 보고

① 결과: 1안 성공 · 2안 성공(vllm 백엔드, 1회차) · 드라이브 업로드 완료(`G:\내 드라이브\shorts-queue\cozy_audio_compare\` mp3 3개 + 들어보기.txt)

② 파일
| 파일 | 길이 | BPM | LUFS | 비고 |
|---|---|---|---|---|
| cozy_lofi/audio/samples/cozy_sample_python_78bpm.mp3 | 61.5초 | 78 | -16.35 | 44.1kHz, 크기 1.48MB |
| cozy_lofi/audio/samples/cozy_sample_acestep_1.mp3 | 120.0초 | 78 | -16.26 | 48kHz 192k, seed 7801 |
| cozy_lofi/audio/samples/cozy_sample_acestep_2.mp3 | 120.0초 | 78 | -16.23 | 48kHz 192k, seed 7802 |
- 1안: `studio\.venv\Scripts\python.exe cozy_lofi\audio\make_lofi_bgm.py --minutes 1 --seed 781 --preset forest_lofi --out cozy_lofi\audio\samples\cozy_sample_python_78bpm.mp3`
- 2안: `D:\tools\ACE-Step-1.5\.venv\Scripts\python.exe cozy_lofi\audio\acestep_sample.py --seeds 7801 7802` 후 ffmpeg 2패스 loudnorm(-16, TP -1.5, 192k mp3)
- ACE-Step 커밋 2e59c9d · DiT acestep-v15-turbo(int8_weight_only, CPU offload) · LM acestep-5Hz-lm-1.7B · backend vllm

③ 사실 비교 (판정 아님)
| | 파이썬 forest_lofi | ACE-Step 1.5 |
|---|---|---|
| 제작 시간 | 9초(CPU) | 곡당 108.7초(첫 곡)·80.7초(둘째), 모델 로딩 별도 |
| VRAM 피크 | 없음 | 측정 못 함(생성이 백그라운드로 끝나 둘째 곡 도중 측정 누락) |
| 파일 크기 | 1.48MB | 2.88MB |
| 설정 | rain .3 fire .15 vinyl .25 night .6 drums .7, 78BPM | turbo 8step shift3 bpm78 dur120, guidance 1.0 |
- 참고: 생성 시 GPU는 RTX 4070 SUPER(12GB)로 잡힘.

④ 남은 것: 주열님 청취 후 채택 결정 · 채택 시 10시간 본편 반영 여부 · ACE-Step LoRA/XL(4B)은 범위 밖

⑤ 로그: 커밋 후 `git log --oneline -3` 참고. 원본 wav는 .gitignore 처리.

⑥ 실패 시 다음 한 수: 해당 없음(VRAM 피크만 필요하면 생성 중 nvidia-smi 1회 측정)
