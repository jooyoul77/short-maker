"""2층 뇌(계단식): Ollama gemma4:12b → 행동 JSON. 연속 2회 실패 시 Escalate(Claude/사람 질문)."""
from __future__ import annotations
import json, re, urllib.request

OLLAMA = "http://localhost:11434/api/chat"
MODEL = "gemma4:12b"
MAX_FAIL = 2
SYSTEM = """너는 Windows GUI 에이전트의 플래너다. 목표를 보고 '다음 행동 1개'만 JSON 으로 답한다.
형식: {"thought":"짧게","action":{"op":"...",...},"done":false}  목표 달성이면 {"done":true}.
허용 op: open_url{url} focus{title} wait_title{any:[..],timeout} require_focus{title} hotkey{keys:[..]}
press{key} paste{text} type{text} click{x,y} sleep{sec} expect_title{any:[..]} wait_file{path}
금지: 결제·계정삭제·공개 발행·캡차/로그인 우회. 위험하거나 모르면 {"ask":"질문"} 으로 답한다. JSON 외 출력 금지."""


class Escalate(RuntimeError):
    """로컬 LLM 이 2회 연속 실패 → 상위(Claude/주열님)에게 넘긴다."""


class AskUser(RuntimeError): ...


def parse_json(text: str) -> dict:
    text = re.sub(r"```(?:json)?", "", text).strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no json")
    return json.loads(m.group(0))


def validate(d: dict) -> dict:
    from action_backend import OPS
    if d.get("done") or d.get("ask"):
        return d
    a = d.get("action")
    if not isinstance(a, dict) or a.get("op") not in OPS:
        raise ValueError(f"bad action {a!r}")
    return d


def chat(messages, model=MODEL, timeout=180) -> str:
    body = json.dumps({"model": model, "messages": messages, "stream": False, "format": "json",
                       "think": False, "options": {"temperature": 0.1}}).encode()
    req = urllib.request.Request(OLLAMA, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["message"]["content"]


class Planner:
    def __init__(self, goal: str, llm=chat):
        self.goal, self.llm, self.fails = goal, llm, 0
        self.history: list[dict] = []

    def next_action(self, perception: dict, last_result: str = "") -> dict:
        user = (f"목표: {self.goal}\n이전 행동·결과: {json.dumps(self.history[-5:], ensure_ascii=False)}\n"
                f"직전 결과: {last_result}\n화면 요소:\n{perception.get('elements_text','(없음)')}")
        msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
        while True:
            try:
                d = validate(parse_json(self.llm(msgs)))
                self.fails = 0
                break
            except Exception as e:  # 파싱·검증·네트워크 실패
                self.fails += 1
                if self.fails >= MAX_FAIL:
                    raise Escalate(f"local planner failed {self.fails}x: {e}") from e
        if d.get("ask"):
            raise AskUser(d["ask"])
        if d.get("action"):
            self.history.append(d["action"])
        return d
