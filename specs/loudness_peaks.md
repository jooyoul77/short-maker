# 시범 모듈 — 강조 구간 감지
module: studio/pipeline/loudness_peaks.py
allowed_imports: json, re, math, difflib, wave, array, pathlib, statistics, collections, typing
max_lines: 120
min_tests: 4
python: 3.11+
stdlib_only: true

## 목적
WAV 음성에서 평소보다 크게 말한 강조 구간을 찾고, 그 구간이 몇 번째 컷인지 매긴다.

## 공개 함수(시그니처 원문)
- `def read_wav_mono(path: str | Path) -> tuple[list[float], int]`
  16-bit PCM 만. 그 외 ValueError("16-bit PCM WAV 만 지원: <설명>"). 샘플은 -1.0~1.0 float.
- `def find_emphasis_spans(samples: list[float], sample_rate: int, *, window_sec: float = 0.05, min_gap_sec: float = 0.12, rel_db: float = 6.0, max_spans: int = 8) -> list[dict]`
  창별 RMS dB. 무음(-inf) 제외. 중앙값 대비 rel_db 이상 큰 구간을 min_gap_sec 미만이면 병합.
  반환 [{"start":float,"end":float,"peak_db":float,"mean_db":float}] — start 오름차순, 최대 max_spans(피크 큰 것부터 고른 뒤 정렬).
- `def spans_to_cut_index(spans: list[dict], cut_sec: list[float]) -> list[int]`
  cut_sec 누적합 기준. 범위 밖이면 마지막 컷으로 클램프. 반환 길이는 spans 길이와 같다.

## 입출력 예
- 16kHz 0.1 진폭 사인 3.0초 + 0.8 진폭 0.3초 버스트 → span 1개, start 3.0±0.05.
- 전부 0.0 → [].
- 24-bit WAV → ValueError.

## 참고 파일 시그니처
없음(독립 모듈).

## 금지
- allowed_imports 밖 import 금지. torch·numpy·requests·subprocess·os 금지.
- 네트워크·GPU·환경변수·절대경로 금지. eval/exec/__import__ 금지. print 금지.
- 확실하지 않은 API 를 지어내지 말고 NotImplementedError 로 남길 것.
- 테스트는 tmp_path 만 쓴다.
- 테스트 파일에서도 필요한 stdlib import(`math` 등)를 빠뜨리지 말 것.

## 출력 형식
`# === MODULE ===` 아래 ```python 블록 하나, `# === TEST ===` 아래 ```python 블록 하나. 다른 말 금지.
