"""테스트는 실제 Ollama·ComfyUI 를 부르지 않는다 (#196): VRAM 언로드는 기본으로 끈다.
가드를 검증하는 테스트만 이 환경변수를 지우고 가짜 opener 를 쓴다."""
import pytest


@pytest.fixture(autouse=True)
def _skip_vram_free(monkeypatch):
    monkeypatch.setenv("SHORTS_SKIP_VRAM_FREE", "1")
