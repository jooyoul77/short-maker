"""공통 환경 읽기(studio.env.load_env)가 루트 로컬 설정 파일(.env.local)의 Gemini 키(GEMINI_API_KEY*)만 보충한다.
둘째 키(GEMINI_API_KEY_2)가 글 생성·라우터의 키 회전에서도 보이게 하려는 것. 가짜 값만 사용."""
import os

from studio import env


def _setup(tmp_path, monkeypatch, studio_env="GEMINI_API_KEY=k1\n", local="GEMINI_API_KEY_2=k2\nOTHER_SECRET=zzz\n"):
    (tmp_path / "studio").mkdir()
    (tmp_path / "studio" / ".env").write_text(studio_env, encoding="utf-8")
    if local is not None:
        (tmp_path / ".env.local").write_text(local, encoding="utf-8")
    monkeypatch.setattr(env, "ROOT", tmp_path)
    for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "OTHER_SECRET"):
        monkeypatch.delenv(k, raising=False)


def test_second_gemini_key_is_loaded_from_local_file(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    env.load_env()
    assert os.environ.get("GEMINI_API_KEY") == "k1"
    assert os.environ.get("GEMINI_API_KEY_2") == "k2"


def test_only_gemini_keys_are_taken_from_local_file(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    env.load_env()
    assert "OTHER_SECRET" not in os.environ


def test_existing_environment_value_is_not_overridden(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY_2", "already")
    env.load_env()
    assert os.environ["GEMINI_API_KEY_2"] == "already"


def test_explicit_path_does_not_read_local_file(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    env.load_env(path=tmp_path / "studio" / ".env")
    assert "GEMINI_API_KEY_2" not in os.environ


def test_missing_local_file_is_fine(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, local=None)
    env.load_env()
    assert os.environ.get("GEMINI_API_KEY") == "k1" and "GEMINI_API_KEY_2" not in os.environ
