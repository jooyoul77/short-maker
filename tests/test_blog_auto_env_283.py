"""#283: env_file 이 루트 .env + studio/.env 를 병합한다. 키 값은 테스트 안에서만 쓴다."""
import pytest

from blog_auto import config, keywords

KEYS = ("NAVER_AD_CUSTOMER_ID", "NAVER_AD_ACCESS_LICENSE", "NAVER_AD_SECRET_KEY")


@pytest.fixture
def fake_root(tmp_path, monkeypatch):
    (tmp_path / "studio").mkdir()
    monkeypatch.setattr(config, "ROOT", tmp_path)
    for k in KEYS:
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def test_root_only_keys_recognized(fake_root):
    (fake_root / ".env").write_text("\n".join(f"{k}=v{i}" for i, k in enumerate(KEYS)), encoding="utf-8")
    assert config.has_env(*KEYS)


def test_studio_wins_on_conflict(fake_root):
    (fake_root / ".env").write_text("A_KEY=root\n", encoding="utf-8")
    (fake_root / "studio" / ".env").write_text("A_KEY=studio\n", encoding="utf-8")
    assert config.env_file()["A_KEY"] == "studio"


def test_studio_only_key(fake_root):
    (fake_root / "studio" / ".env").write_text("B_KEY=x\n", encoding="utf-8")
    assert config.env_file() == {"B_KEY": "x"}


def test_no_files(fake_root):
    assert config.env_file() == {}
    assert not config.has_env("ANY")


def test_parsing(fake_root):
    (fake_root / ".env").write_text('# c\n\nexport A="q1"\nB=\'q2\'\nC=a=b=c\n  D = e \n', encoding="utf-8-sig")
    e = config.env_file()
    assert e == {"A": "q1", "B": "q2", "C": "a=b=c", "D": "e"}


def test_select_falls_back_without_keys(fake_root, monkeypatch):
    monkeypatch.setattr(config, "FACTS", fake_root / "facts")
    r = keywords.select("naver_1930", "2026-12-14", fetch=None, rows=[])
    assert "keyword_api_off" in r["warnings"]
