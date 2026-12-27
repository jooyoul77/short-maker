import json
F=[
 dict(id="F1",claim="GDPNow 4분기 3.1%(12/1)→0.8%(12/23)",value="3.1→0.8",unit="%",status="pass",note="공식 GDP 아님, 애틀랜타 연은 모델 추정치. 대본의 '성장률'을 'GDPNow 추정치'로 교정",source="Atlanta Fed GDPNow; investinglive 12/1(3.1→1.6), stockanalysis/econotimes 12/23(1.5→0.8)",url="https://atlantafed.org/cqer/research/gdpnow",asof="2026-12-23"),
 dict(id="F2",claim="1월 금리 인상 확률 85%",value=85,unit="%",status="conditional",note="CME FedWatch 12/24 보도(Metal.com) 단일 2차 출처, 시점값. 'CME FedWatch 12/23 기준' 표기 필수",source="CME FedWatch via Metal.com",url="https://news.metal.com/newscontent/X6YOUEEXR7XP6VYR3HQO3QOXB346JM5JXMGDPMA-us-fed-likely-to-hike-rates-by-25-basis-points-in-january-50-basis-points-by-march",asof="2026-12-23"),
 dict(id="F3",claim="美 10년물 5.03%",value=5.03,unit="%",status="conditional",note="12/22 종가 5.02% 보도·12/18 4.98%(재무부)와 근접. 5.03%는 직전 시안 검증값(12/23)이나 이번 재검색에선 5.02%만 확인 → '5%대(약 5.03%)'·기준일 표기",source="US Treasury par yield; journalarta/Kalkine 12/22",url="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve",asof="2026-12-23"),
 dict(id="F4",claim="한미 금리차 1.25%p",value=1.25,unit="%p",status="excluded",note="미국 상단 4.25% − 한국 3.25% = 1.00%p. 1.25%p는 인상 전 구간 또는 하단 혼용 가능성, 근거 없어 제외",source="Dailian '한미 금리차 다시 1%p'",url="https://www.dailian.co.kr/news/view/1725730/",asof="2026-12-23"),
 dict(id="F5",claim="한미 금리차 1.00%p(상단 기준)",value=1.00,unit="%p",status="conditional",note="연준 12/9 인상 4.00~4.25%(만장일치) 확인. 한은 3.25%는 직접 기사 미확인, 금리차 1%p 보도로 간접 확인",source="FOMC 12/9; Dailian; fnnews 12/10",url="https://www.federalreserve.gov/monetarypolicy/openmarket.htm",asof="2026-12-23"),
 dict(id="F6",claim="환율·대출금리 영향",value=None,unit="",status="conditional",note="사실이 아닌 해석. '받을 수 있다' 가능성 표현으로 교정",source="해석",url="",asof="2026-12-27"),
]
json.dump(dict(script="docs/scripts/muse_econ_20261227_us_gdp_rate.md",checked="2026-12-27",facts=F),open("verified_facts.json","w",encoding="utf8"),ensure_ascii=False,indent=1)
