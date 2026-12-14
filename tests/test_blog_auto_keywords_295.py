"""#295 keyword 경고 3분류. 네트워크 0."""
from blog_auto import config, keywords


def sel(tmp_path, monkeypatch, fetch):
    monkeypatch.setattr(config, "FACTS", tmp_path)
    return keywords.select("naver_1030", "2026-12-14", fetch=fetch, rows=[])


def test_api_error_labeled(tmp_path, monkeypatch):
    def boom(seed):
        raise ConnectionError("x")
    out = sel(tmp_path, monkeypatch, boom)
    assert out["warnings"] == ["keyword_api_error:ConnectionError"] and out["keyword"]


def test_pool_empty_labeled(tmp_path, monkeypatch):
    out = sel(tmp_path, monkeypatch, lambda s: [{"relKeyword": "저검색 키워드 하나", "monthlyPcQcCnt": 10, "monthlyMobileQcCnt": 10}])
    assert out["warnings"] and out["warnings"][0].startswith("keyword_pool_empty:")


def test_small_response_uses_lower_floor(tmp_path, monkeypatch):
    out = sel(tmp_path, monkeypatch, lambda s: [{"relKeyword": "욕실 곰팡이 제거 방법", "monthlyPcQcCnt": 30, "monthlyMobileQcCnt": 40, "compIdx": "낮음"}])
    assert out["warnings"] == [] and out["keyword"] == "욕실 곰팡이 제거 방법"
