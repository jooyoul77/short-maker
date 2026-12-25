import sys
from pathlib import Path
import pytest
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import mobile_backend as mb

XML = '''<hierarchy><node text="글쓰기" content-desc="" resource-id="a:id/w" clickable="true" bounds="[100,200][300,400]"/>
<node text="결제하기" content-desc="" resource-id="" clickable="true" bounds="[0,0][10,10]"/></hierarchy>'''
LOGIN = '<hierarchy><node text="로그인이 필요합니다" content-desc="" resource-id="" clickable="false" bounds="[0,0][1,1]"/></hierarchy>'

def test_parse_and_find():
    n = mb.find_node(mb.parse_nodes(XML), "글쓰기")
    assert (n["cx"], n["cy"]) == (200, 300)

def test_never_click_blocks_payment():
    be = mb.MobileBackend(dry_run=True)
    with pytest.raises(mb.SafetyStop):
        be.execute({"op": "tap_text", "text": "결제하기"}, nodes=mb.parse_nodes(XML))

def test_tap_dry():
    r = mb.MobileBackend(dry_run=True).execute({"op": "tap_text", "text": "글쓰기"}, nodes=mb.parse_nodes(XML))
    assert "input tap 200 300" in r["dry"]

def test_login_stops():
    with pytest.raises(mb.NeedsLogin):
        mb.check_screen(mb.parse_nodes(LOGIN))

def test_forbidden_type_text():
    with pytest.raises(mb.SafetyStop):
        mb.MobileBackend(dry_run=True).execute({"op": "type", "text": "지금 발행"})

def test_skill_missing_param(tmp_path):
    with pytest.raises(ValueError):
        mb.run_skill(HERE / "skills" / "blog_app_draft.json", {}, mb.MobileBackend(dry_run=True))
