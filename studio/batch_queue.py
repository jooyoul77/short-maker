"""소형 claude task 배치 큐 (Test 전용 — worker.py 에는 아직 연결하지 않는다).

같은 모델(sonnet/haiku)의 작은 task 가 연속 대기 중이면 한 번의 `claude -p` 세션에 묶어 콜드스타트 비용을 나눈다.
- 같은 모델·같은 레인(light/heavy)·작은 지시서(SMALL_BYTES 이하)만 묶고, 한 묶음은 MAX_BATCH 개까지.
- 실패 격리: 출력에서 task 별 결과 블록을 따로 읽는다. 블록이 없거나 FAIL 이면 그 task 만 개별 재실행한다.
- 타임아웃: 묶음은 task 수에 비례하되 BATCH_TIMEOUT_CAP 초 상한. 묶음이 시간 초과·비정상 종료면 전부 개별 실행으로 되돌린다.
runner(prompt, timeout) -> (returncode, stdout_text). 실제 호출은 호출자가 주입한다(테스트는 가짜 runner).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SMALL_BYTES = 6000
MAX_BATCH = 4
BATCH_TIMEOUT_CAP = 1800
SINGLE_TIMEOUT = 900


@dataclass
class Item:
    name: str
    text: str
    model: str = "sonnet"
    lane: str = "light"


@dataclass
class Outcome:
    name: str
    ok: bool
    text: str = ""
    mode: str = "batch"          # batch | single
    error: str = ""


def is_small(item: Item) -> bool:
    return len(item.text.encode("utf-8")) <= SMALL_BYTES


def group_batches(items: list[Item], max_batch: int = MAX_BATCH) -> list[list[Item]]:
    """입력 순서를 지키며 연속한 같은 모델·레인의 작은 task 만 묶는다. 큰 task 는 단독 묶음."""
    groups: list[list[Item]] = []
    for it in items:
        cur = groups[-1] if groups else None
        if (cur and is_small(it) and is_small(cur[0]) and len(cur) < max_batch
                and cur[0].model == it.model and cur[0].lane == it.lane):
            cur.append(it)
        else:
            groups.append([it])
    return groups


def _tag(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)


def build_prompt(batch: list[Item]) -> str:
    head = ("아래 TASK 블록 여러 개를 서로 독립적으로, 순서대로 처리하세요. 한 task 가 실패해도 나머지는 계속합니다.\n"
            "각 task 가 끝나면 반드시 다음 형식의 결과 블록을 출력하세요(다른 task 내용 섞지 말 것):\n"
            "=== RESULT <id> OK ===  (또는 FAIL)\n<한 줄~몇 줄 요약>\n=== END <id> ===\n\n")
    body = "\n".join(f"=== TASK {_tag(i.name)} ===\n{i.text.strip()}\n=== END TASK {_tag(i.name)} ===\n" for i in batch)
    return head + body


_RES_RE = re.compile(r"=== RESULT (?P<id>\S+) (?P<st>OK|FAIL) ===\s*(?P<body>.*?)\s*=== END (?P=id) ===", re.S)


def parse_output(out: str, batch: list[Item]) -> dict[str, Outcome]:
    """task 별 결과. 블록이 없는 task 는 결과에 넣지 않는다(호출자가 개별 재실행)."""
    ids = {_tag(i.name): i.name for i in batch}
    res: dict[str, Outcome] = {}
    for m in _RES_RE.finditer(out or ""):
        name = ids.get(m.group("id"))
        if name and name not in res:
            ok = m.group("st") == "OK"
            res[name] = Outcome(name, ok, m.group("body"), "batch", "" if ok else "FAIL 보고")
    return res


def batch_timeout(n: int) -> int:
    return min(BATCH_TIMEOUT_CAP, SINGLE_TIMEOUT // 2 + 300 * max(1, n))


def run_batch(batch: list[Item], runner) -> list[Outcome]:
    """한 묶음 실행. 단독이면 곧바로 개별 실행. 실패·누락 task 만 개별 재실행한다(격리)."""
    if len(batch) == 1:
        return [_run_single(batch[0], runner)]
    try:
        rc, out = runner(build_prompt(batch), batch_timeout(len(batch)))
    except TimeoutError:
        rc, out = -1, ""
    except Exception as e:  # runner 예외도 묶음 전체 실패로 보고 개별로 되돌린다
        rc, out = -1, f"{type(e).__name__}: {e}"
    got = parse_output(out, batch) if rc == 0 else {}
    outcomes: list[Outcome] = []
    for it in batch:
        o = got.get(it.name)
        outcomes.append(o if o and o.ok else _run_single(it, runner))
    return outcomes


def _run_single(it: Item, runner) -> Outcome:
    try:
        rc, out = runner(it.text, SINGLE_TIMEOUT)
    except TimeoutError:
        return Outcome(it.name, False, "", "single", f"시간 초과 {SINGLE_TIMEOUT}s")
    except Exception as e:
        return Outcome(it.name, False, "", "single", f"{type(e).__name__}: {e}")
    return Outcome(it.name, rc == 0, out or "", "single", "" if rc == 0 else f"종료 코드 {rc}")


def run_all(items: list[Item], runner, max_batch: int = MAX_BATCH) -> list[Outcome]:
    out: list[Outcome] = []
    for g in group_batches(items, max_batch):
        out.extend(run_batch(g, runner))
    return out
