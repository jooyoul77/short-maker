"""테스트는 실제 Ollama·ComfyUI 를 부르지 않는다 (#196): VRAM 언로드는 기본으로 끈다.
가드를 검증하는 테스트만 이 환경변수를 지우고 가짜 opener 를 쓴다."""
import os
import tempfile

import pytest

# 운영 상태 폴더(state/approved_publish)의 failures.jsonl 등을 테스트가 오염시키지 않게, 어떤 모듈 import 보다 먼저
# 임시 폴더로 돌린다. 모듈 이름(approved_publish / scripts.approved_publish)과 무관하게 적용된다(2026-12-30 14:19 사례).
os.environ.setdefault("SM_APPROVED_BASE", tempfile.mkdtemp(prefix="sm_approved_base_"))
os.environ.setdefault("SM_EVENTS_LOG", os.path.join(tempfile.mkdtemp(prefix="sm_events_"), "process_events.jsonl"))
os.environ.setdefault("SM_BLOG_STATE", tempfile.mkdtemp(prefix="sm_blog_state_"))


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


@pytest.fixture(autouse=True)
def _blog_sectioned_off(monkeypatch):
    """섹션 조립(BLOG_SECTIONED)은 호출 횟수를 세는 기존 draft 테스트와 분리 — 전용 테스트가 build() 를 직접 검증한다."""
    monkeypatch.setenv("BLOG_SECTIONED", "0")


@pytest.fixture(autouse=True)
def _no_real_telegram_from_profile_lock(monkeypatch):
    """테스트가 가짜 pid 로 대기 시간 초과를 만들 때 실제 텔레그램 경고가 나가지 않게 한다."""
    try:
        from tools import profile_lock
        monkeypatch.setattr(profile_lock, "notify", lambda t: None)
    except ImportError:
        pass




@pytest.fixture(autouse=True)
def _no_web_facts_in_tests(monkeypatch):
    """IT 슬롯은 근거 보강(ddgs 웹 검색)이 기본 켜짐이라, 테스트가 실제 네트워크를 치지 않게 끈다(필요한 테스트는 web 를 주입한다)."""
    monkeypatch.setenv("BLOG_FACTS_DDGS", "0")
    monkeypatch.setenv("BLOG_FACTS_PERSPECTIVES", "0")
