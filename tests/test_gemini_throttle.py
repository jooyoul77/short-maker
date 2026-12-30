"""Gemini 호출 속도 제한: 최근 60초 안의 호출이 상한에 닿으면 가장 오래된 호출 후 60초까지 기다린다.
2026-12-30: 글 조각 12~13개를 연달아 보내다 13번째에서 429 → 모델이 바뀌어 글 품질이 떨어졌다."""
from studio import gemini_text as gt


class _Clock:
    def __init__(self):
        self.t = 1000.0
        self.slept = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.slept.append(round(s, 1))
        self.t += s


def _fresh():
    gt._CALL_TIMES.clear()


def test_no_wait_below_cap():
    _fresh()
    c = _Clock()
    for _ in range(3):
        gt._throttle(now=c.now, sleep=c.sleep, cap=3)
    assert c.slept == []


def test_waits_until_oldest_call_leaves_the_window():
    _fresh()
    c = _Clock()
    for _ in range(3):
        gt._throttle(now=c.now, sleep=c.sleep, cap=3)
        c.t += 1                      # 호출 사이 1초
    gt._throttle(now=c.now, sleep=c.sleep, cap=3)
    assert len(c.slept) == 1 and 56 <= c.slept[0] <= 58      # 첫 호출 시각 + 60초까지
    _fresh()


def test_old_calls_do_not_count():
    _fresh()
    c = _Clock()
    for _ in range(3):
        gt._throttle(now=c.now, sleep=c.sleep, cap=3)
    c.t += 61
    gt._throttle(now=c.now, sleep=c.sleep, cap=3)
    assert c.slept == []
    _fresh()


def test_injected_transport_is_not_throttled(monkeypatch):
    """테스트·주입 transport 는 속도 제한을 건너뛴다(테스트가 느려지지 않게)."""
    _fresh()
    called = []
    monkeypatch.setattr(gt, "_throttle", lambda *a, **k: called.append(1))
    ok = {"candidates": [{"content": {"parts": [{"text": "답"}]}, "finishReason": "STOP"}]}
    gt._generate_gemini("p", api_key="k", models=["m"], transport=lambda req: ok)
    assert called == []
