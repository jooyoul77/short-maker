# 455 앤트로픽 나스닥100 v5 스틸 시트

새 파일 `scripts/make_ant_ndx_sheet.py` 하나만 만든다. 다른 파일은 수정 금지. 렌더(mp4)·TTS·발행 없음.
UTF-8(BOM 없이). 네트워크 불필요. playwright(sync, chromium) + Pillow 사용.

## 입력 (저장소 루트 R 기준)
- `R/docs/reports/sian_ant_ndx_v5_20261221/script.txt`: 6줄 = 6장면
- 같은 폴더 `data.json`: {"source", "tsla":{title, series:[[날짜,종가]], marks:[{date,value,label}], stats:[문자열]}, "spcx":{같은 구조}}
- ECharts: `R/studio/fusion/remotion/node_modules/echarts/dist/echarts.min.js` (HTML 에 내용을 인라인)
- 배경 사진: `R/studio/fusion/remotion/public/news_econ_ant_ndx_20261221/nasdaq_tower.jpg` (base64 data URI 인라인)

## 함수
- `scene_html(i: int, line: str, data: dict, echarts_js: str, photo_uri: str) -> str` (i=0..5): 1080x1920 완결 HTML.
- `render(out: Path | None = None) -> Path`: 6장면을 `OUT/cut01.png`~`cut06.png` 로 찍고 3열x2행 `OUT/sheet.jpg`(1620x1920, quality 90) 저장 후 그 경로 반환. OUT 기본값은 입력 폴더.
- `python scripts/make_ant_ndx_sheet.py` 실행 시 render() 호출.

## 디자인 (CNN 뉴스 스타일)
색: 배경 #070b14, 패널 #0f1723, 빨강 #CC0000, 흰 #f2f6fb, 강조 #f6cf55. 폰트 'Malgun Gothic'. 글자는 화면 밖으로 넘치거나 서로 겹치면 안 된다.
공통 배치(px, absolute):
- top 80: 빨강 라벨 "마켓 브리핑" + 흰 라벨 "뉴욕증시", 오른쪽 "숫자로 읽는 세상" (40px)
- top 1440~1740: 흰 바탕 헤드라인(64px, 검정, 한 줄) + 아래 남색 바탕에 해당 장면 line 전문을 자막으로(42px, 흰, word-break:keep-all, 최대 4줄)
- top 1840: 아주 작은 유의 문구(24px, #9fb0c3, 가운데) "투자 권유가 아닙니다 · 투자 판단과 책임은 본인에게 있습니다". 6장면 모두.
- 본문 영역 top 180~1400.
장면별 헤드라인 / 본문:
1. "앤트로픽, 나스닥100 입성" / 배경 사진(cover) 위 큰 글자 "12/21" (300px) + "나스닥100 신속 편입"
2. "지수 펀드는 사야 합니다" / 큰 글자 "16조 원" + "JP모건 추산 · 127억 달러" + 3단계 흐름 상자 "지수에 편입 → 추종 펀드는 지수 복제 → 새 종목 매수"
3. "테슬라: 고점 뒤 -36%" / data["tsla"] 차트
4. "스페이스X: 저점 -32.5%" / data["spcx"] 차트
5. "오늘 밤 관전 포인트" / 번호 카드 3개: "개장 직후 주가 방향", "금요일 마감 실제 체결액(확인 전)", "편입 첫날 종가: 테슬라 -6.49% · 스페이스X -6.83%"
6. 흰 헤드라인 띠 없음 / 공통 헤더 유지(배경 사진 위) / 반투명 다크 엔딩 카드(둥근 모서리·얇은 테두리): 라벨 "NEXT · 12/22 개장 결과 2편 예고", 제목 "앤트로픽 첫날, 진짜 버틸까?", 알약형 CTA "🔔 구독 · 좋아요하고 결과 바로 보기"
장면 3·4 차트: ECharts line, `animation:false`, x=category(날짜), y=scale true, 달러. 차트 div 는 1000x900. marks 를 markPoint(원형 점)로 표시하고 라벨에 "{label}\n${value}" (26px, 흰, 배경 #CC0000, 서로 겹치지 않게 position 을 top/bottom 으로 나눔: label 이 '저점' 이면 bottom, 나머지 top; '편입 발표'·'편입일' 은 top, grid 여백 충분히). "편입일" 날짜에는 세로 점선(markLine, #f6cf55). 차트 위에 title(44px), 아래에 stats 문자열을 강조색 40px 상자로, 그 아래 data["source"] 22px.
`scene_html` 은 3·4번 장면 HTML 에 해당 종목의 series 와 marks 라벨을 JSON(ensure_ascii=False)으로 넣는다.
