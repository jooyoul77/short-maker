import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import naver_3in1_points as m  # noqa: E402

CFG = m.load_config()


def test_filter_click_only_and_dedupe():
    items = ["1원 받기", "1원 받기", "참여완료", "받기 완료", "관심없음", "퀴즈 참여"]
    picked, skipped = m.filter_candidates(items, CFG["point"]["click_texts"], CFG["point"]["done_texts"],
                                          CFG["skip_words"], 10)
    assert picked == ["1원 받기", "퀴즈 참여"]
    assert any(s.startswith("done:") for s in skipped)


def test_payment_signup_skipped():
    picked, skipped = m.filter_candidates(["카드발급 1원 받기", "가입하고 적립", "방문 적립"], ["적립", "받기"], [],
                                          CFG["skip_words"], 10)
    assert picked == ["방문 적립"]
    assert len(skipped) == 2 and all(s.startswith("payment_or_signup") for s in skipped)


def test_max_items():
    picked, skipped = m.filter_candidates([f"적립{i}" for i in range(5)], ["적립"], [], [], 2)
    assert len(picked) == 2 and len(skipped) == 3


def test_delay_range():
    rng = random.Random(1)
    assert all(3.0 <= m.random_delay(rng) <= 6.0 for _ in range(100))


def test_dry_run_no_browser(capsys):
    assert m.main(["--mode", "all"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["live"] is False
    assert [r["mode"] for r in doc["results"]] == ["point", "cookie", "live"]
    assert doc["results"][1]["status"] == "skip_no_config"  # 펫쿠키 URL 미설정


def test_result_json_roundtrip_and_gain():
    r = m.make_result("point", "ok", clicked=3, balance_before=1000, balance_after=1007)
    assert r["gain"] == 7
    rows = m.parse_result_json(json.dumps({"results": [r, {"mode": "x"}]}))
    assert rows == [r]
    assert m.parse_amount("12월 1,263원") == 1263
