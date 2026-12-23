import re

def slugify(text: str) -> str:
    # 소문자화
    text = text.lower()
    # 영숫자 외 문자를 하이픈으로 대체
    text = re.sub(r'[^a-z0-9]+', '-', text)
    # 앞뒤 하이픈 제거
    text = text.strip('-')
    return text
