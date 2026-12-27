import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from demolab_lint import verify_claims, lint_html

SRC = {"s1": {"value": 3.5, "unit": "%", "url": "https://x.example/a", "date": "2026-12-01"}}


def test_claims_ok():
    assert verify_claims([{"id": "c1", "value": 3.5, "unit": "%", "source_id": "s1"}], SRC) == []


def test_claims_bad():
    e = verify_claims([{"id": "a", "value": 3.6, "unit": "%", "source_id": "s1"},
                       {"id": "b", "value": 3.5, "unit": "bp", "source_id": "s1"},
                       {"id": "c", "value": 1, "unit": "%", "source_id": "zz"}], SRC)
    assert len(e) == 3


def test_lint():
    ok = "<style>h1{font-size:64px}p{font-size:32px}small{font-size:20px}</style>"
    assert lint_html(ok) == []
    bad = ("<style>a{font-size:1px}b{font-size:2px}c{font-size:3px}d{font-size:4px}"
           ".t{background-clip:text}.g{backdrop-filter:blur(8px)}</style><ul><li>✅ x</li></ul>")
    assert len(lint_html(bad)) == 4
