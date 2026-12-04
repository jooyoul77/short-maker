"""Phase 41 카메라 프리셋 단위 테스트 — 네트워크·GPU 불필요."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai_gateway.presets import camera_preset, compose_prompt, load_camera_presets, negative_prompt  # noqa: E402

REQUIRED = {"cinematic_35mm", "handheld_hook", "macro_product", "rainy_noir"}
HANGUL = re.compile(r"[가-힣]")


class CameraPresetTest(unittest.TestCase):
    def setUp(self):
        self.data = load_camera_presets()
        self.presets = self.data["presets"]

    def test_required_ids_unique(self):
        ids = [p["id"] for p in self.presets]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(REQUIRED <= set(ids))

    def test_fields_and_vertical(self):
        for p in self.presets:
            for k in ("label_ko", "use_case_ko", "prompt_en", "wan_motion_en", "post", "duration_s", "source"):
                self.assertIn(k, p, p["id"])
            self.assertEqual(p["aspect"], "9:16")
            self.assertIn("9:16", p["prompt_en"])
            self.assertTrue(0 < p["duration_s"] <= 5, p["id"])  # Wan 2.2 5B 최대 5초
            self.assertIn(p["focal_mm"], (8, 14, 24, 35, 50, 85, 135))

    def test_model_prompts_are_english_without_text(self):
        for p in self.presets:
            self.assertIsNone(HANGUL.search(p["prompt_en"] + p["wan_motion_en"]), p["id"])
        self.assertIn("text", negative_prompt())  # 그림에 글자 넣지 않기

    def test_post_values_in_range(self):
        ranges = self.data["post_keys"]
        for p in self.presets:
            for k, v in p["post"].items():
                self.assertIn(k, ranges, f"{p['id']}.{k}")
                lo, hi = ranges[k]
                self.assertTrue(lo <= v <= hi, f"{p['id']}.{k}={v}")

    def test_license_attribution(self):
        self.assertIn("Apache-2.0", self.data["notice"])
        for p in self.presets:
            self.assertTrue(all(s.startswith("hildegard:") for s in p["source"]), p["id"])

    def test_macro_product_warns_mechanical(self):
        self.assertIn("before_after", camera_preset("macro_product")["avoid_ko"])

    def test_compose_prompt(self):
        s = compose_prompt("rainy_noir", "a lone businessman with an umbrella,")
        self.assertTrue(s.startswith("a lone businessman with an umbrella, film noir"))
        self.assertEqual(compose_prompt("handheld_hook", "", video=True), camera_preset("handheld_hook")["wan_motion_en"])
        with self.assertRaises(KeyError):
            camera_preset("nope")


class RealismPresetTest(unittest.TestCase):
    """Phase 48 film_realism — 플라스틱 질감 보정."""

    def test_film_realism_applies_once(self):
        from ai_gateway.presets import apply_realism, realism_preset
        p = realism_preset("film_realism")
        self.assertTrue({"product_studio", "cozy_scene"} <= set(p["applies_to"]))
        self.assertIsNone(HANGUL.search(p["prompt_en"] + p["negative_en"]))
        pr, ng = apply_realism("a mug on a desk,", "text")
        self.assertTrue(pr.startswith("a mug on a desk, shot on 35mm Kodak Portra 400 film"))
        self.assertIn("plastic", ng)
        self.assertTrue(ng.startswith("text, "))
        self.assertEqual(apply_realism(pr, ng), (pr, ng))          # 두 번 붙지 않음
        self.assertEqual(apply_realism("x", "y", None), ("x", "y"))
        with self.assertRaises(KeyError):
            realism_preset("nope")

    def test_router_realism_payload(self):
        from ai_gateway import router
        seen = {}

        def fake(req, models):
            seen["req"] = req
            from ai_gateway.adapters.base import ImageResult
            return ImageResult(ok=True, model=req.model)
        models = [{"id": "z_image_turbo", "kind": "image", "installed": True, "commercial_ok": True}]
        res = router.route_and_run("cozy_scene", {"prompt": "warm kitchen", "realism": "film_realism"},
                                   models=models, runners={"image": fake})
        self.assertTrue(res["ok"])
        self.assertIn("Kodak Portra 400", seen["req"].prompt)
        self.assertIn("octane render", seen["req"].negative)

    def test_deep_focus_strips_bokeh(self):
        """Phase 49/50 deep_focus_realism — soft bokeh 제거 + f/11 팬포커스, 필름 질감은 유지."""
        from ai_gateway.presets import apply_realism, realism_preset
        p = realism_preset("deep_focus_realism")
        self.assertIsNone(HANGUL.search(p["prompt_en"] + p["negative_en"]))
        pr, ng = apply_realism("rainy window, a mug, soft bokeh, calm mood", "text", "deep_focus_realism")
        self.assertNotIn("bokeh", pr.lower())
        self.assertIn("calm mood", pr)
        self.assertIn("Kodak Portra 400", pr)
        self.assertIn("shot at f/11 pan-focus", pr)
        self.assertIn("tack-sharp background wooden window frame and far right desk corner", pr)
        self.assertNotIn("f/5.6", pr)
        self.assertIn("shallow depth of field", ng)
        for t in ("depth of field blur", "soft background", "blurred corners", "unfocused background"):
            self.assertIn(t, ng)
        self.assertIn("plastic", ng)
        self.assertEqual(apply_realism(pr, ng, "deep_focus_realism"), (pr, ng))

    def test_deep_focus_strips_blurred_inside_fragment(self):
        """Phase 51 — 'with blurred warm city lights outside' → 'warm city lights outside', 다른 문구는 유지."""
        from ai_gateway.presets import apply_realism
        src = ("cozy rainy night interior, raindrops on a window with blurred warm city lights outside, "
               "a wooden desk, soft bokeh, Blurred background, calm lofi mood")
        pr, ng = apply_realism(src, "text", "deep_focus_realism")
        head = pr.split(", shot on 35mm")[0]
        self.assertNotIn("blurred", head.lower())
        self.assertNotIn("bokeh", head.lower())
        self.assertIn("raindrops on a window warm city lights outside", head)
        self.assertIn("background", head)
        self.assertIn("calm lofi mood", head)
        self.assertIn("blurred corners", ng)          # 네거티브는 건드리지 않는다
        self.assertIn("zero lens blur", pr)           # 프리셋 자체 문구는 유지
        self.assertEqual(apply_realism(pr, ng, "deep_focus_realism"), (pr, ng))

    def test_deep_focus_50mm_no_wide_angle(self):
        """Phase 54 — 50mm 표준 화각·직선 유지 + 광각 왜곡·어안 네거티브."""
        from ai_gateway.presets import apply_realism
        pr, ng = apply_realism("rainy window, a wooden desk", "text", "deep_focus_realism")
        self.assertIn("50mm standard lens, natural perspective, minimal lens distortion, straight architectural lines", pr)
        for t in ("wide angle distortion", "stretched corners", "perspective flare", "fisheye"):
            self.assertIn(t, ng)
        self.assertIn("shot at f/11 pan-focus", pr)
        self.assertEqual(apply_realism(pr, ng, "deep_focus_realism"), (pr, ng))


if __name__ == "__main__":
    unittest.main()
