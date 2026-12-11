# 0원 섹터·지표 스캐너 (#201)

`studio/tools/market_signal_scanner.py` — `숫자로 읽는 세상` 소재 후보를 무료 Yahoo 일봉(yfinance)으로 고른다.

**유니버스 15개**

| 묶음 | 티커 |
|---|---|
| 지수 | SPY · QQQ · DIA · IWM |
| 섹터 | XLK · XLF · XLE · XLV · XLI · SOXX · KWEB |
| 금리·원자재 | TLT · GLD |
| 한국 | 069500.KS · 229200.KS |

**4대 지표** (항목당 1점, 0~4점, 기본 3점 이상이 후보)

1. 52주 근접: 종가 ≥ 252봉 고가×0.95 또는 ≤ 저가×1.05
2. RSI14(Wilder): 70 이상 또는 30 이하
3. 거래량: 오늘 ÷ 직전 20봉 평균 2.0배 이상
4. 200일선: 위·아래·당일 돌파·이탈. **계산만 되면 항상 1점**이라 실질 기준은 "1~3 중 2개 이상"

**훅 규칙**: 60자 이하, 숫자+단위, 물음표, 영문 없음. 훅 숫자는 모두 `fact_draft` 에 같은 표기로 들어간다.

```
python -m studio.tools.market_signal_scanner --selftest   # 오프라인 검사
python -m studio.tools.market_signal_scanner --dry-run    # 합성 데이터, 파일 저장 없음
python -m studio.tools.market_signal_scanner              # 실조회 → work/market_signals_latest.json
```

**출력**(`market_signals_v1`): `as_of_max·scanned·cache·universe·errors·candidates[{ticker,name_ko,score,signals,as_of,stale,hook,hook_alt,fact_draft}]`.
200봉 미만은 `errors`, 마지막 봉이 7일 넘게 지났으면 후보에서 제외. 종료 코드 3 = yfinance 없음·전부 실패.

**다음 단계**: 이 JSON 의 훅을 아침 08:30 주문서로 옮기는 일은 아직 자동 연결이 아니다.
