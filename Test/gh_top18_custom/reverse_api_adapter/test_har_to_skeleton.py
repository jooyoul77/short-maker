import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import pytest
from har_to_skeleton import generate, select_entries


def ent(url, method="GET", status=200, mime="application/json"):
    return {"request": {"url": url, "method": method, "headers": [{"name": "Cookie", "value": "LEAKME"}]},
            "response": {"status": status, "content": {"mimeType": mime + "; charset=utf-8"}}}


HAR = {"log": {"entries": [
    ent("https://api.example.org/v1/rates?cur=KRW"),
    ent("https://api.example.org/v1/rates?cur=KRW"),
    ent("https://api.example.org/login", method="POST"),
    ent("https://other.example.net/x"),
    ent("https://api.example.org/page", mime="text/html"),
]}}


def test_filter():
    keep, skipped = select_entries(HAR, {"api.example.org"})
    assert len(keep) == 2
    assert any(s.startswith("method:") for s in skipped) and "host:other.example.net" in skipped


def test_generate_compiles_and_clean():
    code = generate(HAR, {"api.example.org"}, tos_ok=True)
    compile(code, "gen", "exec")
    assert code.count("def fetch_") == 1
    assert "LEAKME" not in code and "other.example.net" not in code and "Cookie" not in code


def test_requires_tos():
    with pytest.raises(PermissionError):
        generate(HAR, {"api.example.org"}, tos_ok=False)
