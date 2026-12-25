"""슬롯 정의·날짜별 결정론 배정·시간창. LLM 에게 맡기지 않는다."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from . import config

# #399: 정보글 글자수 현실화 — 링크 0 원칙은 그대로, 본문은 1,000~1,500자 심화 정보글.
INFO_CHARS = (1000, 1500)

SLOTS = {
    "naver_1030": {"platform": "naver", "kind": "info", "category": "◆ 살림·주방·해외꿀템", "category_no": "11",
                   "revenue": False, "chars": INFO_CHARS, "label": "국내 이슈·생활 정보"},
    "naver_1500": {"platform": "naver", "kind": "foreign", "category": "◆ 살림·주방·해외꿀템", "category_no": "11",
                   "revenue": False, "chars": INFO_CHARS, "label": "해외 떡상템 한국판 비교"},
    "naver_1930": {"platform": "naver", "kind": "revenue", "category": "⚡ 오늘의 특가·득템", "category_no": "12",
                   "revenue": True, "chars": (500, 800), "label": "5만~20만 원대 특가 비교"},
    "magazine_sat": {"platform": "naver", "kind": "magazine", "category": "★ 시즌 매거진·룩북", "category_no": "14",
                     "revenue": False, "chars": (700, 900), "label": "시즌 매거진"},
    "blogger_0800": {"platform": "blogger", "kind": "econ", "category": "글로벌 경제·시장", "category_no": "",
                     "revenue": False, "chars": (1300, 2000), "label": "IT·리눅스·백업/DR·클라우드", "domain": "it"},
}
ORDER = ["blogger_0800", "naver_1030", "magazine_sat", "naver_1500", "naver_1930"]
REVENUE_SLOT = "naver_1930"
THEMES_1930 = ["청소", "주방", "스마트홈", "생활장비"]
# #399 주열님 확정 지시(2026-12-17): "신문·뉴스에 나온 것을 키워드로 블로그 정보 발행과 상품 글을 각각 분리해 가자"
# → 정보 슬롯은 상품 씨앗을 아예 쓰지 않는다(위생마스크→투명마스크→식당마스크 3연속 사고의 원인).
INFO_SLOTS = ("naver_1030",)
# 2026-12-25(#8053618984): blogger_0800(infra-tech-kr)은 IT·리눅스·백업/DR·AWS 클라우드 전용. 생활 이슈(김장 등)와 완전 분리.
IT_SLOTS = ("blogger_0800",)
IT_SEEDS = ["UrBackup 백업", "Bareos 백업", "ReaR 복구", "리눅스 백업 자동화", "재해복구 DR 계획", "AWS S3 백업",
            "AWS EC2 스냅샷", "리눅스 rsync 백업", "AWS 클라우드 비용", "리눅스 서버 모니터링", "백업 3-2-1 규칙", "리눅스 cron 백업"]
# IT 슬롯에 섞이면 안 되는 생활·시즌 낱말(시드·후보·제목 어디서든 차단)
IT_BANNED = ["김장", "김치", "양념", "난방", "가스요금", "전기요금", "지원금", "연말정산", "건강보험", "설 명절", "추석",
             "한파", "물가", "환율", "금리", "로보락", "청소기", "에어프라이어", "여행", "캐리어", "마스크"]
# IT 후보로 인정하는 최소 도메인 낱말(하나라도 있어야 한다)
IT_ALLOW = ["백업", "복구", "리눅스", "linux", "aws", "클라우드", "서버", "재해", "dr", "urbackup", "bareos", "rear",
            "rsync", "스냅샷", "s3", "ec2", "cron", "모니터링", "스토리지", "데이터", "ubuntu", "우분투", "nas", "raid", "도커", "docker"]
SEEDS = {
    "naver_1030": [],          # 상품 씨앗 없음 — ISSUE_SEEDS(뉴스·생활 이슈)만 쓴다
    "naver_1500": ["일본 생활용품", "미국 주방템", "해외 인기템", "일본 주방 수납템", "미국 생활 꿀템", "해외 겨울 난방템"],
    "naver_1930": ["로봇청소기", "에어프라이어", "스마트홈", "로봇청소기 물걸레 비교", "에어프라이어 용량 비교", "스마트 플러그 추천"],
    "magazine_sat": ["겨울 여행", "여행 필수템", "여행 캐리어", "겨울 국내 여행", "여행 짐 싸기", "기내용 캐리어 추천"],
    "blogger_0800": list(),     # IT_SEEDS 로 대체(아래 seeds_for)
}
# 정보 슬롯 전용 씨앗: 그 달 신문·뉴스에서 반복되는 생활·경제 이슈(상품명 아님).
# 상품 슬롯(naver_1930·naver_1500)은 SEEDS 를 그대로 쓴다.
ISSUE_SEEDS = {
    1: ["연말정산", "건강보험료", "설 명절", "한파", "전기요금", "물가", "지원금", "환율", "금리", "학자금"],
    2: ["설 명절", "종합소득세", "건강보험료", "환율", "물가", "신학기", "한파", "전기요금", "지원금", "금리"],
    3: ["신학기", "황사", "미세먼지", "종합소득세", "환율", "물가", "전기요금", "지원금", "금리", "건강보험료"],
    4: ["벚꽃", "황사", "미세먼지", "종합소득세", "환율", "물가", "전기요금", "지원금", "금리", "나들이"],
    5: ["가정의달", "종합소득세", "어버이날", "환율", "물가", "전기요금", "지원금", "금리", "여행", "캠핑"],
    6: ["장마", "제습", "에어컨 전기요금", "환율", "물가", "금리", "지원금", "건강보험료", "휴가", "종합소득세"],
    7: ["폭염", "에어컨 전기요금", "장마", "환율", "물가", "금리", "지원금", "건강보험료", "휴가", "열대야"],
    8: ["폭염", "에어컨 전기요금", "환율", "물가", "금리", "지원금", "태풍", "건강보험료", "개학", "휴가"],
    9: ["추석", "환율", "물가", "금리", "지원금", "전기요금", "건강보험료", "태풍", "명절 선물", "가을"],
    10: ["김장", "난방비", "환율", "물가", "금리", "지원금", "전기요금", "가스요금", "단풍", "건강보험료"],
    11: ["김장", "난방비", "가스요금", "환율", "물가", "금리", "지원금", "전기요금", "블랙프라이데이", "연말정산"],
    12: ["연말정산", "연말정산 미리보기", "환율", "전기요금", "가스요금", "한파", "김장", "지원금", "물가", "연말 모임"],
}
FRESH_TERMS = {
    1: ["새해", "겨울", "한파", "설날", "신학기"], 2: ["설날", "졸업", "입학", "환절기", "겨울"],
    3: ["봄", "신학기", "황사", "이사", "새학기"], 4: ["봄", "벚꽃", "미세먼지", "나들이", "봄맞이"],
    5: ["가정의달", "어버이날", "캠핑", "초여름", "장마준비"], 6: ["장마", "제습", "여름", "휴가", "에어컨"],
    7: ["폭염", "휴가", "여름", "선풍기", "열대야"], 8: ["폭염", "휴가", "개학", "여름", "처서"],
    9: ["추석", "가을", "환절기", "선물세트", "개학"], 10: ["가을", "단풍", "환절기", "난방", "김장"],
    11: ["김장", "블랙프라이데이", "초겨울", "난방", "월동"], 12: ["겨울", "연말", "크리스마스", "송년", "한파", "김장", "연말정산"],
}
MAGAZINE_ROTATION = ["리빙", "건강", "여행", "패션/뷰티", "시즌·자동차"]
MAGAZINE_BASE = (date(2026, 12, 19), 2)      # (기준일, 로테이션 인덱스) = 여행 Vol.2


def fresh_terms(day) -> list[str]:
    return list(FRESH_TERMS.get(to_date(day).month, []))


def issue_seeds(day) -> list[str]:
    """그 달의 뉴스·생활 이슈 씨앗. 정보 슬롯은 이것만 쓴다(#399)."""
    return list(ISSUE_SEEDS.get(to_date(day).month, []))


def seeds_for(slot: str, day) -> list[str]:
    """날짜별 회전: 같은 씨앗 3개를 매일 쓰지 않는다(3일 연속 마스크 사고 방지)."""
    if slot in IT_SLOTS:
        base = list(IT_SEEDS)
    else:
        base = issue_seeds(day) if slot in INFO_SLOTS else list(SEEDS.get(slot, []))
    if not base:
        return []
    n = to_date(day).toordinal() % len(base)
    return base[n:] + base[:n]


# 중복 판정에서 무시하는 IT 일반어(모든 IT 글에 들어가므로 이것만 겹쳐선 중복이 아니다)
IT_GENERIC = {"백업", "복구", "리눅스", "linux", "aws", "클라우드", "서버", "방법", "설정", "자동화", "계획", "비용", "규칙", "모니터링", "dr", "s3", "ec2"}


def is_it_slot(slot: str) -> bool:
    return slot in IT_SLOTS


def it_topic_ok(text: str) -> bool:
    """IT 슬롯 주제 적합성: 생활·시즌어가 없고 IT 도메인 낱말이 하나 이상."""
    t = str(text or "").lower()
    if any(b.lower() in t for b in IT_BANNED):
        return False
    return any(a in t for a in IT_ALLOW)


def to_date(d) -> date:
    if isinstance(d, datetime):
        return d.date()
    return d if isinstance(d, date) else date.fromisoformat(str(d))


def assignment(slot: str, d) -> dict:
    """그날 이 슬롯이 맡는 역할. 하루 3편 중 수익형은 naver_1930 한 편뿐."""
    d = to_date(d)
    info = dict(SLOTS[slot])
    info["slot"] = slot
    if slot == "naver_1930":
        info["theme"] = THEMES_1930[d.toordinal() % len(THEMES_1930)]
    if slot == "magazine_sat":
        base, idx = MAGAZINE_BASE
        weeks = (d - base).days // 7
        n = idx + weeks
        info["theme"] = MAGAZINE_ROTATION[n % 5]
        info["vol"] = 2 + n // 5          # 순환 2바퀴째(리빙 12/5·건강 12/12·여행 12/19)가 Vol.2
    return info


def daily_revenue_slots() -> list[str]:
    return [s for s, v in SLOTS.items() if v["platform"] == "naver" and v["revenue"]]


def slot_time(slot: str, d, cfg: dict) -> datetime:
    hh, mm = (cfg.get("slots", {}).get(slot, {}).get("at") or "00:00").split(":")
    d = to_date(d)
    return datetime(d.year, d.month, d.day, int(hh), int(mm))


def in_window(slot: str, now: datetime, cfg: dict) -> bool:
    sc = cfg.get("slots", {}).get(slot, {})
    wk = sc.get("weekday")
    if wk is not None and now.weekday() != wk:
        return False
    w = int(sc.get("window_min", 10))
    return abs((now - slot_time(slot, now, cfg)).total_seconds()) <= w * 60


def due_slots(now: datetime, cfg: dict) -> list[str]:
    return [s for s in ORDER if s in cfg.get("slots", {}) and in_window(s, now, cfg)]


def active_from(slot: str, cfg: dict) -> datetime | None:
    v = cfg.get("slots", {}).get(slot, {}).get("active_from")
    try:
        return datetime.fromisoformat(v) if v else None
    except ValueError:
        return None
