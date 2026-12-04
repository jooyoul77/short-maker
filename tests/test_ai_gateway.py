"""Phase 39 ai_gateway 단위 테스트 — 네트워크·GPU 불필요 (ComfyUI/Ollama 는 모킹).

  studio\\.venv\\Scripts\\python.exe -m unittest tests.test_ai_gateway -v   (pytest 도 가능)
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai_gateway import bench, registry  # noqa: E402
from ai_gateway.adapters.base import ImageRequest, ImageResult, TextRequest, TextResult, VramMonitor  # noqa: E402
from ai_gateway.adapters.comfyui_image import ComfyImageAdapter, build_workflow  # noqa: E402
from ai_gateway.adapters.ollama_text import OllamaTextAdapter  # noqa: E402
from ai_gateway.server import Gateway, serve  # noqa: E402

FILES = {"checkpoints": ["flux1-schnell-fp8.safetensors", "ltx-video-2b-v0.9.5.safetensors"],
         "diffusion_models": [], "text_encoders": ["t5xxl_fp8_e4m3fn.safetensors"], "vae": []}
TAGS = ["qwen3.5:9b", "gemma4:12b", "llama9:3b"]
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00"
       b"\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82")


def models():
    return registry.detect_installed(comfy_files=FILES, tags=TAGS, cmd_lookup=lambda c: None, environ={})


class FakeComfy(ComfyImageAdapter):
    def __init__(self, fail=False):
        super().__init__(vram_probe=iter([1000, 7000, 9000, 9500, 3000] + [3000] * 999).__next__, poll_sec=0)
        self.fail, self.posted, self.freed = fail, [], 0

    def _http_json(self, path, data=None, timeout=30):
        if path == "/system_stats":
            return {}
        if path == "/free":
            self.freed += 1
            return {}
        if path == "/prompt":
            self.posted.append(data["prompt"])
            return {"prompt_id": "p1", "node_errors": {}}
        if path.startswith("/history/"):
            if self.fail:
                return {"p1": {"status": {"status_str": "error", "messages": [["execution_error", {"m": "OOM"}]]}}}
            return {"p1": {"status": {"status_str": "success"},
                           "outputs": {"7": {"images": [{"filename": "a.png", "subfolder": "", "type": "output"}]}}}}
        raise AssertionError(path)

    def _http_bytes(self, path, timeout=60):
        return PNG


class FakeOllama(OllamaTextAdapter):
    def __init__(self, reply):
        super().__init__(vram_probe=lambda: 8000)
        self.reply, self.bodies, self.unloaded = reply, [], []

    def _post(self, path, body, timeout=900):
        if body.get("keep_alive") == 0:
            self.unloaded.append(body["model"])
            return {}
        self.bodies.append(body)
        return {"message": {"content": self.reply}, "eval_count": 120, "eval_duration": 2_000_000_000,
                "load_duration": 500_000_000}


class TestRegistry(unittest.TestCase):
    def test_schema_fields(self):
        for m in registry.MODELS:
            for k in ("id", "kind", "adapter", "license", "commercial_ok", "default_steps", "notes"):
                self.assertIn(k, m, f"{m['id']} 에 {k} 없음")
            self.assertIn(m["kind"], ("image", "text", "bgm", "video", "tts"))
            self.assertIn(m["adapter"], ("comfyui", "comfyui_video", "ollama", "cmd", "qwen3_tts", "edge_tts", "qwen4_api"))
            self.assertIsInstance(m["commercial_ok"], bool)
        ids = [m["id"] for m in registry.MODELS]
        self.assertEqual(len(ids), len(set(ids)))

    def test_commercial_candidates_registered(self):
        ids = {m["id"] for m in registry.MODELS}
        for c in ("z_image_turbo", "flux2_klein_4b", "anima", "yue2"):
            self.assertIn(c, ids)

    def test_detect_installed(self):
        ms = {m["id"]: m for m in models()}
        self.assertTrue(ms["flux1_schnell"]["installed"])
        self.assertEqual(ms["flux1_schnell"]["resolved_files"]["flux1-schnell-fp8*.safetensors"], "flux1-schnell-fp8.safetensors")
        self.assertTrue(ms["qwen3_5_9b"]["installed"] and ms["gemma4_12b"]["installed"])
        for c in ("z_image_turbo", "flux2_klein_4b", "anima", "yue2"):
            self.assertFalse(ms[c]["installed"])
            self.assertTrue(ms[c]["checklist"] and ms[c]["missing"])
        unk = ms["ollama_llama9_3b"]          # 등록부에 없는 Ollama 모델 자동 추가
        self.assertFalse(unk["commercial_ok"])
        self.assertEqual(unk["license"], "unknown")

    def test_ollama_down_and_cmd_env(self):
        with tempfile.TemporaryDirectory() as d:
            ms = {m["id"]: m for m in registry.detect_installed(comfy_files={}, tags=None, cmd_lookup=lambda c: None,
                                                                 environ={"YUE_DIR": d})}
        self.assertFalse(ms["qwen3_5_9b"]["installed"])
        self.assertTrue(any("꺼짐" in x for x in ms["qwen3_5_9b"]["missing"]))
        self.assertTrue(ms["yue2"]["installed"])

    def test_public_view_hides_internals(self):
        v = registry.public_view(models())
        self.assertTrue(all("workflow" not in m and "installed" in m for m in v))


class TestAdapters(unittest.TestCase):
    def test_build_workflow_checkpoint(self):
        m = registry.get("flux1_schnell", models())
        g = build_workflow(m, ImageRequest(model="flux1_schnell", prompt="p", seed=42, width=768, height=1344))
        self.assertEqual(g["1"]["inputs"]["ckpt_name"], "flux1-schnell-fp8.safetensors")
        self.assertEqual((g["5"]["inputs"]["seed"], g["5"]["inputs"]["steps"], g["5"]["inputs"]["cfg"]), (42, 4, 1.0))
        self.assertEqual((g["4"]["inputs"]["width"], g["4"]["inputs"]["height"]), (768, 1344))

    def test_build_workflow_unet(self):
        m = registry.get("z_image_turbo", models())
        g = build_workflow(m, ImageRequest(model="z_image_turbo", prompt="p"))
        self.assertEqual(g["11"]["inputs"]["type"], "lumina2")
        self.assertEqual(g["5"]["inputs"]["model"], ["13", 0])     # shift 노드 경유
        self.assertEqual(g["5"]["inputs"]["steps"], 8)
        self.assertNotIn("22", g)                                  # 기본은 Hires.fix 없음
        self.assertEqual(g["7"]["inputs"]["images"], ["6", 0])

    def test_build_workflow_hires_fix(self):  # Phase 53
        m = registry.get("z_image_turbo", models())
        g = build_workflow(m, ImageRequest.from_dict({"model": "z_image_turbo", "prompt": "p", "seed": 42,
                                                      "hires_fix": True}))
        self.assertEqual((g["20"]["class_type"], g["20"]["inputs"]["width"], g["20"]["inputs"]["height"]),
                         ("ImageScale", 1152, 2016))
        self.assertEqual(g["21"]["class_type"], "VAEEncode")
        k = g["22"]["inputs"]
        self.assertEqual((k["denoise"], k["steps"], k["seed"], k["latent_image"], k["model"]), (0.38, 6, 42, ["21", 0], ["13", 0]))
        self.assertEqual(g["7"]["inputs"]["images"], ["23", 0])
        g2 = build_workflow(m, ImageRequest(model="z_image_turbo", prompt="p", hires_fix={"denoise": 0.5, "steps": 4}))
        self.assertEqual((g2["22"]["inputs"]["denoise"], g2["22"]["inputs"]["steps"]), (0.5, 4))

    def test_build_workflow_anima_turbo(self):  # Phase 57: Turbo CFG1·10스텝·er_sde + 품질 태그 머리말
        m = registry.get("anima", models())
        g = build_workflow(m, ImageRequest(model="anima", prompt="a girl", seed=42))
        k = g["5"]["inputs"]
        self.assertEqual((k["cfg"], k["steps"], k["sampler_name"]), (1.0, 10, "er_sde"))
        self.assertEqual(g["3"]["class_type"], "ConditioningZeroOut")
        self.assertEqual(g["2"]["inputs"]["text"], "masterpiece, best quality, score_7, safe, a girl")
        g2 = build_workflow(m, ImageRequest(model="anima", prompt=g["2"]["inputs"]["text"]))
        self.assertEqual(g2["2"]["inputs"]["text"].count("masterpiece"), 1)   # 두 번 붙이지 않음
        z = build_workflow(registry.get("z_image_turbo", models()), ImageRequest(model="z_image_turbo", prompt="p"))
        self.assertEqual(z["2"]["inputs"]["text"], "p")                       # 다른 모델은 그대로

    def test_build_workflow_illustrious_xl(self):  # Phase 59: SDXL 체크포인트·CFG5·24스텝·dpmpp_2m karras
        m = dict(registry.get("illustrious_xl", models()), resolved_files={
            "illustrious-xl-v2.0*.safetensors": "Illustrious-XL-v2.0.safetensors"})
        self.assertTrue(m["commercial_ok"])
        g = build_workflow(m, ImageRequest(model="illustrious_xl", prompt="1girl, glasses", seed=7, width=768, height=1344))
        self.assertEqual((g["1"]["class_type"], g["1"]["inputs"]["ckpt_name"]),
                         ("CheckpointLoaderSimple", "Illustrious-XL-v2.0.safetensors"))
        k = g["5"]["inputs"]
        self.assertEqual((k["cfg"], k["steps"], k["sampler_name"], k["scheduler"]), (5.0, 24, "dpmpp_2m", "karras"))
        self.assertEqual((g["4"]["class_type"], g["4"]["inputs"]["width"]), ("EmptyLatentImage", 768))
        self.assertEqual(g["3"]["class_type"], "CLIPTextEncode")              # 기본 네거티브 사용
        self.assertIn("watermark", g["3"]["inputs"]["text"])
        self.assertTrue(g["2"]["inputs"]["text"].startswith("masterpiece") and g["2"]["inputs"]["text"].endswith("glasses"))
        ms = {x["id"]: x for x in registry.detect_installed(comfy_files={"checkpoints": ["Illustrious-XL-v2.0.safetensors"]},
                                                            tags=None, include_unknown=False)}
        self.assertTrue(ms["illustrious_xl"]["installed"])

    def test_comfy_generate_ok(self):
        fc = FakeComfy()
        with tempfile.TemporaryDirectory() as d:
            r = fc.generate(registry.get("flux1_schnell", models()),
                            ImageRequest(model="flux1_schnell", prompt="p", out_path=str(Path(d) / "x.png")))
            self.assertTrue(Path(r.path).exists())
        self.assertIsInstance(r, ImageResult)
        self.assertTrue(r.ok, r.error)
        self.assertTrue(r.commercial_ok)
        self.assertEqual(r.license, "apache-2.0")
        self.assertGreaterEqual(r.peak_vram_mb, 7000)
        self.assertEqual(set(r.to_dict()) >= {"ok", "model", "path", "elapsed_sec", "peak_vram_mb", "commercial_ok",
                                              "license", "error"}, True)

    def test_comfy_generate_error_is_result(self):
        r = FakeComfy(fail=True).generate(registry.get("flux1_schnell", models()),
                                          ImageRequest(model="flux1_schnell", prompt="p", out_path=tempfile.mktemp(".png")))
        self.assertFalse(r.ok)
        self.assertIn("OOM", r.error)

    def test_ollama_generate(self):
        fo = FakeOllama("줄1\n줄2\n줄3")
        r = fo.generate(registry.get("qwen3_5_9b", models()),
                        TextRequest(model="qwen3_5_9b", prompt="hi", temperature=0.3, json_mode=True))
        self.assertIsInstance(r, TextResult)
        self.assertTrue(r.ok)
        self.assertEqual(r.tokens_per_sec, 60.0)
        self.assertEqual(r.peak_vram_mb, 8000)
        b = fo.bodies[0]
        self.assertEqual((b["model"], b["options"]["temperature"], b["options"]["seed"], b["format"], b["think"]),
                         ("qwen3.5:9b", 0.3, 42, "json", False))

    def test_vram_monitor(self):
        vals = iter([100, 500, 300] + [200] * 999)
        with VramMonitor(interval=0.001, probe=lambda: next(vals)) as m:
            pass
        self.assertEqual(m.baseline_mb, 100)
        self.assertGreaterEqual(m.peak_mb, 100)


class TestBench(unittest.TestCase):
    def setUp(self):
        self.suite = json.loads(bench.DEFAULT_SUITE.read_text(encoding="utf-8"))

    def test_suite_fixed_conditions(self):
        s = self.suite
        self.assertEqual(s["image"]["seed"], 42)
        self.assertIn((s["image"]["width"], s["image"]["height"]), ((768, 1344), (1080, 1920)))
        self.assertEqual([x["id"] for x in s["image"]["scenarios"]], ["product_studio", "econ_cartoon", "cozy_scene"])
        self.assertEqual(s["text"]["temperature"], 0.3)
        self.assertEqual([x["id"] for x in s["text"]["scenarios"]], ["shorts_hook", "blog_summary"])

    def test_score_text(self):
        self.assertTrue(bench.score_text("반도체는 올랐는데\n비트코인은 빠졌다\n끝까지 보세요", {"lines": 3, "banned": ["링크"], "no_latin": True})["pass"])
        f = bench.score_text("AI 를 통해 보세요\n링크", {"lines": 3, "banned": ["를 통해", "링크"], "no_latin": True})
        self.assertFalse(f["pass"])
        self.assertEqual(len(f["fails"]), 4)
        self.assertTrue(bench.score_text(json.dumps({"items": [{}] * 5}), {"json": True, "items": 5})["pass"])
        self.assertFalse(bench.score_text("not json", {"json": True})["pass"])

    def test_run_suite_same_conditions_and_grid(self):
        fc, fo = FakeComfy(), FakeOllama('{"items":[1,2,3,4,5]}')
        ms = models()
        with tempfile.TemporaryDirectory() as d:
            rep = bench.run_suite(self.suite, ms, comfy=fc, ollama=fo, out_dir=Path(d))
            self.assertEqual(len(rep["image_results"]), 3)                 # 설치 이미지 1개 × 3 시나리오
            self.assertEqual(len(rep["text_results"]), 3 * 2)             # 텍스트 3개(미등록 포함) × 2
            self.assertTrue(all(g["5"]["inputs"]["seed"] == 42 for g in fc.posted))
            self.assertTrue(all(b["options"]["seed"] == 42 and b["options"]["temperature"] == 0.3 for b in fo.bodies))
            self.assertFalse(any(r["model"] in ("z_image_turbo", "flux2_klein_4b") for r in rep["image_results"]))
            self.assertIn("qwen3.5:9b", fo.unloaded)
            self.assertGreaterEqual(fc.freed, 1)
            json.dumps(rep, ensure_ascii=False)
            p = bench.build_grid(rep, Path(d) / "g.png")
            from PIL import Image
            with Image.open(p) as im:
                self.assertGreater(im.height, im.width)
        self.assertTrue({"model", "runs", "ok", "avg_sec", "peak_vram_mb", "commercial_ok"} <= set(rep["summary"][0]))

    def test_cell_label(self):
        name, meta, _ = bench.cell_label({"model": "flux1_schnell", "ok": True, "elapsed_sec": 12.34,
                                          "peak_vram_mb": 9812, "commercial_ok": True})
        self.assertEqual(meta, "12.3초 | 9,812MB | 상업OK")
        self.assertIn("상업주의", bench.cell_label({"model": "x", "ok": False, "commercial_ok": False})[1])


class TestServer(unittest.TestCase):
    def setUp(self):
        self.gw = Gateway(detect=models,
                          image_fn=lambda req, ms: ImageResult(ok=True, model=req.model, path="x.png", commercial_ok=True,
                                                               license="apache-2.0"),
                          text_fn=lambda req, ms: TextResult(ok=True, model=req.model, text="안녕"),
                          bench_fn=lambda body: {"summary": [], "only": body.get("only")})

    def test_routes(self):
        code, j = self.gw.handle("GET", "/v1/models?kind=image", None)
        self.assertEqual(code, 200)
        self.assertTrue(j["models"] and all(m["kind"] == "image" for m in j["models"]))
        self.assertTrue(all({"installed", "commercial_ok", "license"} <= set(m) for m in j["models"]))
        self.assertEqual(self.gw.handle("POST", "/v1/image/generate", {"model": "flux1_schnell", "prompt": "p"})[1]["ok"], True)
        self.assertEqual(self.gw.handle("POST", "/v1/text/generate", {"model": "qwen3_5_9b", "prompt": "p"})[1]["text"], "안녕")
        self.assertEqual(self.gw.handle("POST", "/v1/bench/run", {"only": "text"})[1]["only"], "text")
        self.assertEqual(self.gw.handle("POST", "/v1/image/generate", {"prompt": "p"})[0], 400)
        self.assertEqual(self.gw.handle("GET", "/v1/nope", None)[0], 404)

    def test_uninstalled_model_returns_error_result(self):
        from ai_gateway import generate_image
        r = generate_image(ImageRequest(model="z_image_turbo", prompt="p"), models())
        self.assertFalse(r.ok)
        self.assertIn("미설치", r.error)

    def test_http_roundtrip(self):
        srv = serve(0, self.gw)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/models", timeout=5) as r:
                self.assertIn("models", json.loads(r.read()))
            req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/text/generate", method="POST",
                                         data=json.dumps({"model": "qwen3_5_9b", "prompt": "p"}).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=5) as r:
                self.assertEqual(json.loads(r.read())["text"], "안녕")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
