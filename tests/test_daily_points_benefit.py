from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import daily_points_runner as r

TREE = '''
                      - [46] Button "12월 결제로 받은 혜택 안내 보기" [actions=[invoke]]
                      - [47] Text "1" [actions=[text]]
                      - [48] Text "2" [actions=[text]]
                      - [49] Text "," [actions=[text]]
                      - [50] Text "2" [actions=[text]]
                      - [51] Text "6" [actions=[text]]
                      - [52] Text "3" [actions=[text]]
                    - [53] Text "원" [actions=[text]]
                    - [54] Text "상위 " [actions=[text]]
'''


def test_benefit_total_split_digits():
    assert r.benefit_total(TREE) == 12263


def test_benefit_total_fallback_sum():
    t = 'ListItem "제휴카드8,931원"\nListItem "이벤트적립2,566원"\nListItem "결제혜택516원"'
    assert r.benefit_total(t) == 12013


def test_login_marker():
    assert r.is_logged_out('Button "로그인/회원가입"') and not r.is_logged_out('Hyperlink "로그아웃"')
