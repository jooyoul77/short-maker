"""W1: 토큰 절약 라우팅 표 (5822691f §8.2). python → free_api → ollama → claude 순."""
ROUTES = {
    # 순수 Python (0토큰)
    "pytest": "python", "lint": "python", "qa": "python", "ocr": "python", "render_card": "python",
    "json_validate": "python", "diff_gate": "python", "dispatch": "python", "number_check": "python",
    # 무료 API 체인
    "code_draft": "gemini", "test_write": "gemini", "boilerplate_patch": "gemini",
    # Ollama (gpu_lock 직렬)
    "summarize": "ollama", "tagging": "ollama", "log_summary": "ollama", "first_lint": "ollama",
    # 클로 (설계·RCA·감리만)
    "spec_design": "claude", "rca": "claude", "final_review": "claude",
}
NEEDS = {"ollama": ("gpu",), "claude": ("cpu_io",), "gemini": ("cpu_io",), "python": ("cpu_io",)}


def select_executor(task_kind: str, failures: int = 0) -> str:
    """미등록 종류는 python 으로 안전 기본값. 무료 체인 2회 연속 실패 시 claude(RCA)."""
    ex = ROUTES.get(task_kind, "python")
    if ex in ("gemini", "ollama") and failures >= 2:
        return "claude"
    return ex


def needs_for(executor: str) -> tuple[str, ...]:
    return NEEDS.get(executor, ("cpu_io",))
