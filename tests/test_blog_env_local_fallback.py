"""blog_auto 설정은 루트 로컬 설정 파일(.env.local)도 읽되, 기존 파일 값을 덮어쓰지 않는다(가짜 값만 사용)."""
from blog_auto import config


def _setup(tmp_path, monkeypatch, root_env="", local_env=""):
    (tmp_path / "studio").mkdir()
    if root_env:
        (tmp_path / ".env").write_text(root_env, encoding="utf-8")
    if local_env:
        (tmp_path / ".env.local").write_text(local_env, encoding="utf-8")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY_2", raising=False)
    monkeypatch.delenv("DUMMY_KEY", raising=False)


def test_local_file_fills_missing_key(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, local_env="GEMINI_API_KEY_2=fake-local\n")
    assert config.get_env("GEMINI_API_KEY_2") == "fake-local"


def test_local_file_does_not_override_existing(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, root_env="DUMMY_KEY=from-root\n", local_env="DUMMY_KEY=from-local\n")
    assert config.get_env("DUMMY_KEY") == "from-root"
