"""Phase 42 단위 테스트 — 대본 AI 티 감지기 · 5원칙 시스템 지시문 삽입 · /v1/script/check. 네트워크·GPU 불필요.

  studio\\.venv\\Scripts\\python.exe -m pytest tests/test_anti_ai_check.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai_gateway import anti_ai_check as aa, registry, router  # noqa: E402
from ai_gateway.adapters.base import TextResult  # noqa: E402
from ai_gateway.server import Gateway  # noqa: E402


def rules(text, **kw):
    return {i["rule"] for i in aa.check(text, **kw)["issues"]}


class TestDetector(unittest.TestCase):
    def test_samples_all_classified(self):
        for s in aa.SAMPLES:
            with self.subTest(s["id"]):
                self.assertEqual(aa.check(s["text"])["verdict"], s["expect"])
        self.assertTrue(aa.run_selftest()["all_pass"])

    def test_greeting_hook(self):
        self.assertIn("인사형 훅", rules("요즘 장 보기 무서우시죠? 계란 한 판 8천 원이에요."))
        self.assertNotIn("인사형 훅", rules("계란 한 판 8천 원. 작년보다 2천 원 올랐어요."))

    def test_translationese_and_endings(self):
        r = rules("이 기능을 통해 시간을 아낄 수 있습니다. 결론적으로 다양한 장점이 있어요.")
        self.assertTrue({"~을 통해", "할 수 있습니다", "결론적으로", "다양한"} <= r)
        self.assertIn("구독과 좋아요", rules("구독과 좋아요 부탁드립니다"))
        self.assertIn("현명한 소비", rules("현명한 소비 하세요"))
        self.assertIn("지금 바로 확인", rules("지금 바로 확인해 보세요"))

    def test_abstract_metaphor_and_listing(self):
        self.assertIn("톱니바퀴", rules("경제는 톱니바퀴예요"))
        self.assertIn("첫째·둘째·셋째", rules("첫째, 싸요. 둘째, 가벼워요."))

    def test_caveat_required_for_full_script(self):
        no = "마늘 30알, 3초 컷. 줄만 당기면 돼요. 칼 안 써요. 써 보고 괜찮은 것만 가져와요."
        self.assertIn("단점·예외 없음", rules(no))
        self.assertNotIn("단점·예외 없음", rules(no + " 다만 생강은 걸려요."))
        self.assertNotIn("단점·예외 없음", rules("한 줄 훅", full_script=False))

    def test_sentence_length(self):
        long = "이번 분기 실적 발표에서 회사는 예상보다 훨씬 좋은 매출과 영업이익을 동시에 기록했다고 밝혔어요."
        r = aa.check(long)
        self.assertGreater(r["stats"]["max_chars"], aa.LONG_LIMIT)
        self.assertIn("긴 문장", {i["rule"] for i in r["issues"]})
        self.assertEqual(aa.check("월급날 통장, 사흘 만에 반 토막.")["stats"]["avg_chars"], 12.0)


class TestSystemPrompt(unittest.TestCase):
    def test_build_system_has_rules_and_signature(self):
        s = aa.build_system("econ_cartoon")
        for w in ("요즘 ~하시죠", "결론적으로", "톱니바퀴", "첫째, 둘째, 셋째", "구독과 좋아요", aa.SIGNATURES["econ_cartoon"]):
            self.assertIn(w, s)
        self.assertIn(aa.SIGNATURES["product_short"], aa.build_system("product_short"))
        self.assertIn("내 시그니처", aa.build_system(None, signature="내 시그니처"))

    def test_router_injects_humanizer_for_script_hook_only(self):
        seen = []

        def text(req, ms):
            seen.append(req)
            return TextResult(ok=True, model=req.model, text="요즘 힘드시죠? 결론적으로 다양한 방법이 있습니다.")

        ms = registry.detect_installed(comfy_files={"checkpoints": [], "diffusion_models": [], "text_encoders": [], "vae": []},
                                       tags=["qwen3.5:9b", "gemma4:12b"], cmd_lookup=lambda c: None, environ={},
                                       include_unknown=False)
        out = router.route_and_run("script_hook", {"prompt": "훅", "script_kind": "product_short"}, models=ms,
                                   runners={"text": text})
        self.assertIn("AI 티 빼기 5원칙", seen[0].system)
        self.assertIn(aa.SIGNATURES["product_short"], seen[0].system)
        self.assertEqual(out["anti_ai"]["verdict"], "ai_tone")
        out2 = router.route_and_run("structured_json", {"prompt": "표"}, models=ms, runners={"text": text})
        self.assertNotIn("AI 티 빼기", seen[-1].system)
        self.assertNotIn("anti_ai", out2)


class TestEndpoint(unittest.TestCase):
    def test_script_check(self):
        gw = Gateway(detect=lambda: [])
        code, body = gw.handle("POST", "/v1/script/check", {"text": "구독과 좋아요 부탁드립니다"})
        self.assertEqual((code, body["verdict"]), (200, "ai_tone"))
        self.assertEqual(gw.handle("POST", "/v1/script/check", {})[0], 400)
        self.assertIn("/v1/script/check", gw.handle("GET", "/health", None)[1]["endpoints"])


if __name__ == "__main__":
    unittest.main()
