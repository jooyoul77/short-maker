"""테스트는 실제 Ollama·ComfyUI 를 부르지 않는다 (#196): VRAM 언로드는 기본으로 끈다.
가드를 검증하는 테스트만 이 환경변수를 지우고 가짜 opener 를 쓴다."""
import pytest


@pytest.fixture(autouse=True)
def _skip_vram_free(monkeypatch):
    monkeypatch.setenv("SHORTS_SKIP_VRAM_FREE", "1")


@pytest.fixture(autouse=True)
def _no_llm_fallback(monkeypatch):
    """#330: 실제 키가 있는 PC 에서도 단위 테스트가 Groq·OpenRouter 를 치지 않게 한다."""
    monkeypatch.setenv("SHORTS_NO_LLM_FALLBACK", "1")


@pytest.fixture(autouse=True)
def _no_blog_ref_network(monkeypatch):
    """#399: 단위 테스트가 네이버 블로그 검색(상위 글 참고)을 실제로 치지 않게 한다."""
    monkeypatch.setenv("BLOG_REF_ONLINE", "0")


@pytest.fixture(autouse=True)
def _isolated_llm_health(monkeypatch, tmp_path):
    """#407: 죽은 슬러그·한도 슬러그 기억 파일은 실제 파일(`studio/state/`)을 건드리지 않는다."""
    monkeypatch.setenv("LLM_HEALTH_STATE", str(tmp_path / "llm_model_health.json"))
