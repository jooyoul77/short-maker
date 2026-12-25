"""AI 편집국 단톡방 MVP — 로컬 ollama 전용(0원), localhost 바인딩.

실행:  python Test/ai_warroom/warroom.py serve [--port 8765]
       python Test/ai_warroom/warroom.py run "주제"      (CLI, 화면 없이)
Prod(워커·event_router·GitHub 큐)는 건드리지 않는다. 외부 API 호출 0회.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
import urllib.request
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REPORT_DIR = ROOT / "docs" / "reports"
OLLAMA = "http://127.0.0.1:11434"
MAX_ROUNDS = 2

PLANNER = {"key": "planner", "name": "기획", "model": "qwen3:14b",
           "sys": "너는 쇼츠 편집국의 기획 담당이다. 짧은 구어체 한국어로, 번역투 없이 3~5줄로 구체안을 낸다."}
CRITIC = {"key": "critic", "name": "검증/반론", "model": "gemma4:12b",
          "sys": "너는 편집국의 검증·반론 담당이다. 기획안의 허점, 과장, 확인 안 된 팩트를 짚고 대안을 낸다. 3~5줄 한국어."}
SLOT_NAMES = {"claude": "클로드 요약(슬롯)", "muse": "뮤즈 복붙(슬롯)"}


def ollama_chat(model: str, system: str, prompt: str, timeout: int = 600) -> str:
    body = json.dumps({"model": model, "stream": False, "think": False,
                       "options": {"num_ctx": 4096, "temperature": 0.7},
                       "messages": [{"role": "system", "content": system},
                                    {"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(OLLAMA + "/api/chat", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        txt = json.load(r)["message"]["content"]
    return re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()


def _transcript(msgs: list[dict]) -> str:
    return "\n".join(f"[{m['name']}] {m['text']}" for m in msgs) or "(아직 발언 없음)"


def parse_card(text: str) -> dict:
    """결론 텍스트에서 3칸 추출. 헤더가 없으면 전체를 결정 사항으로."""
    keys = {"결정": "decisions", "액션": "actions", "미확인": "unverified"}
    card = {"decisions": [], "actions": [], "unverified": []}
    cur = None
    found = False
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        head = re.sub(r"^[#*\s\d.\-]+", "", s)
        hit = next((v for k, v in keys.items() if head.startswith(k) or head.startswith("다음 " + k)), None)
        if hit and (s.startswith("#") or s.startswith("**") or s.endswith(":") or len(head) < 14):
            cur, found = hit, True
            continue
        if cur:
            card[cur].append(re.sub(r"^[-*•\d.)\s]+", "", s))
    if not found:
        card["decisions"] = [re.sub(r"^[-*•\d.)\s]+", "", l.strip()) for l in text.splitlines() if l.strip()]
    return card


def run_debate(topic: str, chat=ollama_chat, rounds: int = MAX_ROUNDS, slots: dict | None = None,
               on_msg=None) -> dict:
    rounds = max(1, min(int(rounds), MAX_ROUNDS))
    msgs: list[dict] = []

    def add(role, name, text, rnd):
        m = {"role": role, "name": name, "text": text, "round": rnd, "ts": datetime.now().strftime("%H:%M:%S")}
        msgs.append(m)
        if on_msg:
            on_msg(m)

    add("user", "주열", topic, 0)
    for rnd in range(1, rounds + 1):
        for ag, ask in ((PLANNER, "주제에 대한 안을 내라." if rnd == 1 else "반론을 반영해 안을 고쳐라."),
                        (CRITIC, "기획안을 검증하고 반론하라." if rnd == 1 else "수정안을 다시 검증하라. 남은 쟁점만.")):
            try:
                out = chat(ag["model"], ag["sys"], f"주제: {topic}\n\n지금까지 대화:\n{_transcript(msgs)}\n\n{ask}")
            except Exception as e:  # 모델 장애여도 회의는 계속
                out = f"(응답 실패: {type(e).__name__})"
            add(ag["key"], f"{ag['name']} · {ag['model']}", out, rnd)
        if rnd == 1:
            for k, label in SLOT_NAMES.items():
                v = ((slots or {}).get(k) or "").strip()
                if v:
                    add(k, label, v, rnd)
    try:
        raw = chat(PLANNER["model"], "너는 회의 서기다. 대화를 읽고 결론 카드만 쓴다.",
                   f"주제: {topic}\n\n대화:\n{_transcript(msgs)}\n\n아래 3개 제목으로만, 항목은 '- '로 짧게:\n"
                   "## 결정 사항\n## 다음 액션\n## 미확인 팩트")
    except Exception as e:
        raw = f"## 결정 사항\n- 결론 생성 실패({type(e).__name__})"
    card = parse_card(raw)
    return {"topic": topic, "rounds": rounds, "messages": msgs, "card": card}


def to_markdown(res: dict) -> str:
    c = res["card"]
    L = [f"# AI 편집국 회의 — {res['topic']}", "",
         f"- 일시: {datetime.now():%Y-%m-%d %H:%M}  · 라운드 {res['rounds']} · 로컬 ollama(0원)", "", "## 대화"]
    for m in res["messages"]:
        L += [f"**{m['name']}** (R{m['round']})", "", m["text"], ""]
    for title, k in (("결정 사항", "decisions"), ("다음 액션", "actions"), ("미확인 팩트", "unverified")):
        L += [f"## {title}"] + ([f"- {x}" for x in c[k]] or ["- (없음)"]) + [""]
    return "\n".join(L)


def save_report(res: dict, outdir: Path | None = None) -> Path:
    d = outdir or REPORT_DIR
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"ai_warroom_{datetime.now():%Y%m%d_%H%M%S}.md"
    p.write_text(to_markdown(res), encoding="utf-8")
    return p


def github2_draft(res: dict) -> str:
    c = res["card"]
    f = lambda k: "\n".join(f"- {x}" for x in c[k]) or "- (없음)"
    return (f"### [AI 편집국 회의] {res['topic']}\n\n**결정 사항**\n{f('decisions')}\n\n"
            f"**다음 액션**\n{f('actions')}\n\n**미확인 팩트**\n{f('unverified')}\n")


# ---------------- 웹 ----------------
JOBS: dict[str, dict] = {}
PAGE = (HERE / "index.html")


def start_job(topic, rounds, slots, chat=ollama_chat) -> str:
    jid = uuid.uuid4().hex[:8]
    job = {"messages": [], "done": False, "card": None, "report": None, "draft": "", "error": None}
    JOBS[jid] = job

    def work():
        try:
            res = run_debate(topic, chat, rounds, slots, on_msg=job["messages"].append)
            job["card"], job["draft"] = res["card"], github2_draft(res)
            job["report"] = str(save_report(res).relative_to(ROOT)).replace("\\", "/")
        except Exception as e:
            job["error"] = str(e)
        job["done"] = True
    threading.Thread(target=work, daemon=True).start()
    return jid


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        m = re.match(r"/api/job/(\w+)", self.path)
        if m and m.group(1) in JOBS:
            return self._send(200, json.dumps(JOBS[m.group(1)], ensure_ascii=False))
        self._send(404, "{}")

    def do_POST(self):
        if self.path != "/api/run":
            return self._send(404, "{}")
        d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        topic = (d.get("topic") or "").strip()
        if not topic:
            return self._send(400, json.dumps({"error": "주제를 입력하세요"}, ensure_ascii=False))
        jid = start_job(topic[:200], d.get("rounds", MAX_ROUNDS), {"claude": d.get("claude", ""), "muse": d.get("muse", "")})
        self._send(200, json.dumps({"id": jid}))


def serve(port: int):
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)  # localhost 전용
    print(f"AI 편집국 http://127.0.0.1:{port}", flush=True)
    srv.serve_forever()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8765)
    r = sub.add_parser("run"); r.add_argument("topic"); r.add_argument("--rounds", type=int, default=MAX_ROUNDS)
    a = ap.parse_args()
    if a.cmd == "serve":
        serve(a.port)
    else:
        res = run_debate(a.topic, rounds=a.rounds, on_msg=lambda m: print(f"[{m['ts']}] {m['name']}: {m['text'][:120]!r}", flush=True))
        print("saved:", save_report(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
