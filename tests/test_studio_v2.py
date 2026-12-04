"""Phase 40 단위 테스트 — 역할별 라우터 · Wan 2.2 I2V 어댑터 스켈레톤 · 컷 리듬 분석기. 네트워크·GPU 불필요.

  studio\\.venv\\Scripts\\python.exe -m unittest tests.test_studio_v2 -v   (pytest 도 가능)
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai_gateway import generate_video, registry, router  # noqa: E402
from ai_gateway.adapters.base import ImageResult, TextResult, VideoRequest, VideoResult  # noqa: E402
from ai_gateway.adapters import comfyui_video as cv  # noqa: E402
from ai_gateway.server import Gateway  # noqa: E402
from studio_v2 import rhythm_extractor as rx  # noqa: E402

BASE_FILES = {"checkpoints": ["flux1-schnell-fp8.safetensors"], "diffusion_models": [], "text_encoders": [], "vae": []}
WAN_FILES = {"diffusion_models": ["wan2.2_ti2v_5B_fp16.safetensors"],
             "text_encoders": ["umt5_xxl_fp8_e4m3fn_scaled.safetensors"], "vae": ["wan2.2_vae.safetensors"]}
ZIMG_FILES = {"diffusion_models": ["z_image_turbo_bf16.safetensors"], "text_encoders": ["qwen_3_4b.safetensors"],
              "vae": ["ae.safetensors"]}
ANIMA_FILES = {"diffusion_models": ["anima-preview.safetensors"], "text_encoders": ["qwen_3_06b_base.safetensors"],
               "vae": ["qwen_image_vae.safetensors"]}


def merge(*dicts):
    out = {k: [] for k in ("checkpoints", "diffusion_models", "text_encoders", "vae")}
    for d in dicts:
        for k, v in d.items():
            out[k] = out[k] + v
    return out


def models(files=None, tags=("qwen3.5:9b", "gemma4:12b"), tts=("qwen3_tts", "edge_tts")):
    return registry.detect_installed(comfy_files=files or BASE_FILES, tags=list(tags), cmd_lookup=lambda c: None,
                                     environ={}, include_unknown=False,
                                     tts_check=lambda m: (m["id"] in tts, [] if m["id"] in tts else ["없음"]))


class Recorder:
    """route_and_run 에 끼우는 가짜 실행기 — 받은 요청을 기록하고 fail 목록 모델은 실패시킨다."""

    def __init__(self, fail=()):
        self.calls, self.fail = [], set(fail)

    def text(self, req, ms):
        self.calls.append(("text", req))
        ok = req.model not in self.fail
        return TextResult(ok=ok, model=req.model, text="훅" if ok else "", error=None if ok else "boom")

    def image(self, req, ms):
        self.calls.append(("image", req))
        return ImageResult(ok=True, model=req.model, path="x.png")

    def video(self, req, ms):
        self.calls.append(("video", req))
        return VideoResult(ok=True, model=req.model, installed=True, path="v.mp4")

    def kenburns(self, req, out):
        self.calls.append(("kenburns", req))
        return VideoResult(ok=True, model=None, path=str(out), extra={"fallback": "kenburns"})

    def runners(self):
        return {"text": self.text, "image": self.image, "video": self.video, "kenburns": self.kenburns}


# =========================================================================== 라우터
class TestRouter(unittest.TestCase):
    def test_config_has_all_task_types(self):
        cfg = router.load_config()
        self.assertEqual(set(cfg["routes"]), set(router.TASK_TYPES))
        ids = {m["id"] for m in registry.MODELS}
        for t, r in cfg["routes"].items():
            for mid in r["chain"] + (r.get("upgrade") or {}).get("models", []):
                self.assertIn(mid, ids, f"{t}: 등록부에 없는 {mid}")
        self.assertEqual(cfg["routes"]["script_hook"]["chain"][:2], ["gemma4_12b", "qwen3_5_9b"])
        self.assertEqual(cfg["routes"]["structured_json"]["chain"][0], "qwen3_5_9b")
        self.assertEqual(cfg["routes"]["video_motion"]["fallback"], "kenburns")

    def test_default_assignments(self):
        ms = models()
        got = {r["task_type"]: r["model"] for r in router.table(ms)}
        self.assertEqual(got, {"script_hook": "gemma4_12b", "structured_json": "qwen3_5_9b",
                               "image_product": "flux1_schnell", "image_cartoon": "flux1_schnell", "video_motion": None,
                               "tts_voice": "qwen3_tts"})

    def test_script_hook_falls_back_to_qwen_when_gemma_missing(self):
        self.assertEqual(router.resolve("script_hook", models(tags=["qwen3.5:9b"]))["model"], "qwen3_5_9b")

    def test_runtime_failure_moves_to_next_candidate(self):
        rec = Recorder(fail={"gemma4_12b"})
        out = router.route_and_run("script_hook", {"prompt": "반도체 훅"}, models=models(), runners=rec.runners())
        self.assertTrue(out["ok"])
        self.assertEqual(out["model"], "qwen3_5_9b")
        self.assertEqual([a["model"] for a in out["attempts"]], ["gemma4_12b", "qwen3_5_9b"])

    def test_structured_json_defaults_applied(self):
        rec = Recorder()
        out = router.route_and_run("structured_json", {"prompt": "비교표"}, models=models(), runners=rec.runners())
        req = rec.calls[0][1]
        self.assertEqual((out["model"], req.json_mode, req.temperature), ("qwen3_5_9b", True, 0.2))
        rec2 = Recorder()
        router.route_and_run("structured_json", {"prompt": "p", "temperature": 0.0}, models=models(), runners=rec2.runners())
        self.assertEqual(rec2.calls[0][1].temperature, 0.0)          # payload 가 기본값을 덮는다

    def test_image_product_first_place_z_image(self):
        ms = models(merge(BASE_FILES, ZIMG_FILES))
        self.assertEqual(router.resolve("image_product", ms)["model"], "z_image_turbo")
        for alias in ("product_short", "cozy_scene", "product_studio"):   # Phase 46 별칭
            self.assertEqual(router.resolve(alias, ms)["model"], "z_image_turbo")
        cfg = router.load_config()
        cfg["routes"]["image_product"]["chain"] = ["flux1_schnell"]          # 설정만 바꿔 교체
        self.assertEqual(router.resolve("image_product", ms, cfg)["model"], "flux1_schnell")

    def test_aliases_text(self):
        ms = models()
        self.assertEqual(router.resolve("script_tone", ms)["model"], "gemma4_12b")
        self.assertEqual(router.resolve("structured_json", ms)["model"], "qwen3_5_9b")

    def test_cartoon_borderless_suffix(self):
        rec = Recorder()
        out = router.route_and_run("econ_cartoon", {"prompt": "a worried shopper"}, models=models(), runners=rec.runners())
        req = rec.calls[0][1]
        self.assertEqual(out["task_type"], "image_cartoon")
        self.assertIn("borderless", req.prompt)
        self.assertIn("full bleed", req.prompt)
        self.assertIn("white border", req.negative)
        self.assertEqual(router.apply_suffix({"prompt": "x, full bleed, borderless, edge-to-edge illustration filling the entire frame"},
                                             router.load_config()["routes"]["image_cartoon"])["prompt"].count("borderless"), 1)
        rec2 = Recorder()
        router.route_and_run("cozy_scene", {"prompt": "warm kitchen"}, models=models(), runners=rec2.runners())
        self.assertNotIn("borderless", rec2.calls[0][1].prompt)            # 실사엔 꼬리말 없음

    def test_image_cartoon_skips_noncommercial_anima(self):
        r = router.resolve("image_cartoon", models(merge(BASE_FILES, ANIMA_FILES)))
        self.assertEqual(r["model"], "flux1_schnell")
        anima = next(c for c in r["candidates"] if c["id"] == "anima")
        self.assertTrue(anima["installed"])
        self.assertIn("상업", anima["skip"])

    def test_video_motion_not_installed_returns_kenburns_plan(self):
        rec = Recorder()
        out = router.route_and_run("video_motion", {"start_image": "a.png"}, models=models(), runners=rec.runners())
        self.assertTrue(out["ok"])
        self.assertEqual(out["fallback"], "kenburns")
        self.assertEqual(out["result"]["plan"]["camera_preset"], "push_in")
        self.assertEqual(rec.calls, [])                               # 미설치 모델은 실행 시도조차 없음
        out2 = router.route_and_run("video_motion", {"start_image": "a.png", "out_path": "o.mp4"},
                                    models=models(), runners=rec.runners())
        self.assertEqual(rec.calls[0][0], "kenburns")
        self.assertEqual(out2["attempts"][-1]["model"], "kenburns")

    def test_video_motion_uses_wan_when_installed(self):
        rec = Recorder()
        ms = models(merge(BASE_FILES, WAN_FILES))
        out = router.route_and_run("video_motion", {"start_image": "a.png"}, models=ms, runners=rec.runners())
        self.assertEqual((out["ok"], out["model"]), (True, "wan2_2_5b"))
        self.assertEqual(rec.calls[0][1].duration_sec, 2.5)

    def test_forced_model_and_unknown_task(self):
        rec = Recorder()
        out = router.route_and_run("script_hook", {"prompt": "p", "model": "qwen3_5_9b"}, models=models(),
                                   runners=rec.runners())
        self.assertEqual(out["model"], "qwen3_5_9b")
        with self.assertRaises(router.RouteError):
            router.resolve("nope", models())

    def test_server_route_endpoint(self):
        rec = Recorder()
        gw = Gateway(detect=models, route_runners=rec.runners())
        code, j = gw.handle("POST", "/v1/route", {"task_type": "script_hook", "payload": {"prompt": "p"}})
        self.assertEqual((code, j["ok"], j["model"]), (200, True, "gemma4_12b"))
        code, j = gw.handle("POST", "/v1/route", {"task_type": "video_motion", "dry_run": True})
        self.assertEqual((code, j["model"], j["fallback"]), (200, None, "kenburns"))
        self.assertEqual(gw.handle("POST", "/v1/route", {})[0], 400)
        self.assertEqual(gw.handle("POST", "/v1/route", {"task_type": "nope"})[0], 400)
        self.assertIn("/v1/route", gw.handle("GET", "/health", None)[1]["endpoints"])


# =========================================================================== Phase 58 TTS
class TestTTS(unittest.TestCase):
    @staticmethod
    def runners(fail=()):
        from ai_gateway.adapters.base import TTSResult
        calls = []

        def tts(req, ms):
            calls.append(req)
            ok = req.model not in fail
            return TTSResult(ok=ok, model=req.model, path=req.out_path, error=None if ok else "boom")
        return {"tts": tts}, calls

    def test_route_default_and_alias(self):
        for t in ("tts_voice", "narration", "tts"):
            self.assertEqual(router.resolve(t, models())["model"], "qwen3_tts")
        self.assertEqual(router.resolve("tts_voice", models(tts=("edge_tts",)))["model"], "edge_tts")

    def test_runtime_failure_falls_back_to_edge(self):
        run, calls = self.runners(fail={"qwen3_tts"})
        out = router.route_and_run("tts_voice", {"text": "안녕하세요", "speaker": "Sohee"}, models=models(), runners=run)
        self.assertEqual((out["ok"], out["model"]), (True, "edge_tts"))
        self.assertEqual([c.model for c in calls], ["qwen3_tts", "edge_tts"])
        self.assertEqual(calls[0].language, "Korean")

    def test_qwen_adapter_parses_worker_result(self):
        from ai_gateway.adapters.base import TTSRequest
        from ai_gateway.adapters.tts import Qwen3TTSAdapter
        seen = {}

        class P:
            returncode = 0
            stderr = ""
            stdout = 'loading\nRESULT {"ok": true, "audio_sec": 2.5, "sample_rate": 24000, "peak_vram_mb": 4200, "rtf": 1.1}'

        def fake_run(cmd, **kw):
            seen["cmd"] = cmd
            return P()
        m = registry.get("qwen3_tts", models())
        with tempfile.TemporaryDirectory() as d:
            r = Qwen3TTSAdapter(runner=fake_run, free_vram=False).generate(
                m, TTSRequest(model="qwen3_tts", text="한 줄", out_path=str(Path(d) / "a.wav")))
        self.assertTrue(r.ok)
        self.assertEqual((r.speaker, r.audio_sec, r.commercial_ok, r.license), ("Sohee", 2.5, True, "apache-2.0"))
        self.assertIn("--speaker", seen["cmd"])
        self.assertEqual(seen["cmd"][seen["cmd"].index("--speaker") + 1], "Sohee")
        P.stdout = 'RESULT {"ok": false, "error": "CUDA OOM"}'
        r2 = Qwen3TTSAdapter(runner=fake_run, free_vram=False).generate(m, TTSRequest(model="qwen3_tts", text="x"))
        self.assertEqual((r2.ok, r2.error), (False, "CUDA OOM"))

    def test_edge_adapter_mp3(self):
        from ai_gateway.adapters.base import TTSRequest
        from ai_gateway.adapters.tts import EdgeTTSAdapter

        class Comm:
            def __init__(self, text, voice, rate="+0%"):
                self.voice = voice

            async def save(self, p):
                Path(p).write_bytes(b"ID3" + self.voice.encode())
        m = registry.get("edge_tts", models())
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "e.mp3"
            r = EdgeTTSAdapter(communicate=Comm).generate(m, TTSRequest(model="edge_tts", text="한 줄", speaker="Sohee",
                                                                       out_path=str(out)))
            self.assertTrue(r.ok and out.is_file())
        self.assertEqual(r.speaker, "ko-KR-SunHiNeural")      # qwen 성우 이름은 edge 기본 목소리로 바뀐다

    def test_server_tts_endpoint(self):
        run, calls = self.runners()
        gw = Gateway(detect=models, route_runners=run)
        self.assertEqual(gw.handle("POST", "/v1/tts/generate", {})[0], 400)
        code, j = gw.handle("POST", "/v1/tts/generate", {"text": "안녕"})
        self.assertEqual((code, j["ok"], j["model"]), (200, True, "qwen3_tts"))
        self.assertIn("/v1/tts/generate", gw.handle("GET", "/health", None)[1]["endpoints"])


# =========================================================================== Wan 2.2 I2V 어댑터
class FakeComfyVideo(cv.ComfyVideoAdapter):
    def __init__(self):
        super().__init__(vram_probe=lambda: 11000, poll_sec=0)
        self.posted = []

    def _upload_image(self, path):
        return "start.png"

    def _http_json(self, path, data=None, timeout=30):
        if path == "/prompt":
            self.posted.append(data["prompt"])
            return {"prompt_id": "v1", "node_errors": {}}
        if path.startswith("/history/"):
            return {"v1": {"status": {"status_str": "success"},
                           "outputs": {"12": {"images": [{"filename": "a_00001_.mp4", "subfolder": "ai_gateway", "type": "output"}],
                                              "animated": [True]}}}}
        raise AssertionError(path)

    def _http_bytes(self, path, timeout=120):
        return b"\x00\x00\x00\x18ftypmp42"


class TestVideoAdapter(unittest.TestCase):
    def test_registry_entry(self):
        m = registry.get("wan2_2_5b", models())
        self.assertEqual((m["kind"], m["adapter"], m["commercial_ok"]), ("video", "comfyui_video", True))
        self.assertFalse(m["installed"])
        self.assertTrue(registry.get("wan2_2_5b", models(merge(BASE_FILES, WAN_FILES)))["installed"])

    def test_video_request_schema(self):
        r = VideoRequest.from_dict({"model": "wan2_2_5b", "start_image": "a.png", "prompt": "p", "camera_preset": "orbit",
                                    "duration_sec": 2, "seed": 7, "junk": 1})
        self.assertEqual((r.start_image, r.camera_preset, r.duration_sec, r.seed), ("a.png", "orbit", 2, 7))

    def test_frames_for(self):
        self.assertEqual(cv.frames_for(3.0, 24), 73)
        self.assertEqual(cv.frames_for(10.0, 24), cv.MAX_FRAMES)
        for d in (0.5, 1.3, 2.0, 4.9):
            self.assertEqual((cv.frames_for(d, 24) - 1) % 4, 0)

    def test_build_workflow(self):
        m = registry.get("wan2_2_5b", models(merge(BASE_FILES, WAN_FILES)))
        g = cv.build_workflow(m, VideoRequest(model="wan2_2_5b", start_image="a.png", prompt="a pot", seed=9), "start.png")
        cls = {n["class_type"] for n in g.values()}
        self.assertTrue({"UNETLoader", "CLIPLoader", "VAELoader", "LoadImage", "Wan22ImageToVideoLatent", "KSampler",
                         "VAEDecodeTiled", "CreateVideo", "SaveVideo"} <= cls)
        self.assertEqual(g["10"]["inputs"]["tile_size"], 512)          # Phase 46: 12GB 타일 디코드
        self.assertEqual(g["1"]["inputs"]["unet_name"], "wan2.2_ti2v_5B_fp16.safetensors")
        self.assertEqual(g["3"]["inputs"]["type"], "wan")
        # Phase 47: 704x1216 · 2.5초=61프레임 · 28스텝 · 깜빡임/일그러짐 네거티브 가드
        self.assertEqual((g["8"]["inputs"]["width"], g["8"]["inputs"]["height"], g["8"]["inputs"]["length"]), (704, 1216, 61))
        self.assertEqual(g["9"]["inputs"]["steps"], 28)
        self.assertEqual(g["9"]["inputs"]["seed"], 9)
        self.assertIn("push in", g["5"]["inputs"]["text"])
        for w in ("flicker", "camera shake", "handheld jitter", "warping", "bending straight lines", "blurry"):
            self.assertIn(w, g["6"]["inputs"]["text"])
        g2 = cv.build_workflow(m, VideoRequest(model="wan2_2_5b", start_image="a.png", prompt="p", negative="ugly"), "s.png")
        self.assertTrue(g2["6"]["inputs"]["text"].startswith("ugly, "))       # 사용자 네거티브 + 가드
        self.assertIn("strobe", g2["6"]["inputs"]["text"])

    def test_sanitize_prompt_removes_flicker_words(self):
        s = cv.sanitize_prompt("steam rising, city lights softly twinkling outside, gentle light flicker on glass, "
                               "sparkling water, warm lamp")
        self.assertNotIn("twinkl", s)
        self.assertNotIn("flicker", s)
        self.assertIn("sparkling water", s)                                  # 제품 이름(탄산수)은 그대로
        self.assertNotIn(",,", s.replace(" ", ""))
        self.assertIn("locked-off", cv.camera_prompt("a mug", "locked_off"))
        self.assertEqual(cv.frames_for(2.5, 24), 61)

    def test_oom_falls_back_to_576x1024(self):
        m = registry.get("wan2_2_5b", models(merge(BASE_FILES, WAN_FILES)))

        class OomOnce(FakeComfyVideo):
            def __init__(self):
                super().__init__()
                self.freed = 0

            def _http_json(self, path, data=None, timeout=30):
                if path == "/free":
                    self.freed += 1
                    return {}
                if path.startswith("/history/") and self.posted[-1]["8"]["inputs"]["width"] == 704:
                    return {"v1": {"status": {"status_str": "error", "messages": [
                        ["execution_error", {"node_type": "KSampler", "exception_type": "torch.OutOfMemoryError",
                                             "exception_message": "Allocation on device"}]]}}}
                return super()._http_json(path, data, timeout)

        with tempfile.TemporaryDirectory() as d:
            img = Path(d) / "s.png"
            img.write_bytes(b"x")
            fc = OomOnce()
            r = fc.generate(m, VideoRequest(model="wan2_2_5b", start_image=str(img), out_path=str(Path(d) / "o.mp4")))
        self.assertTrue(r.ok, r.error)
        self.assertEqual([p["8"]["inputs"]["width"] for p in fc.posted], [704, 576])
        self.assertEqual(r.extra["size"], "576x1024")
        self.assertTrue(r.extra["oom_fallback"])
        self.assertEqual(fc.freed, 1)
        self.assertTrue(cv.is_oom(r.extra["tries"][0]["error"]))

    def test_not_installed_returns_checklist(self):
        r = generate_video(VideoRequest(model="wan2_2_5b", start_image="a.png"), models())
        self.assertFalse(r.ok)
        self.assertFalse(r.installed)
        self.assertIn("미설치", r.error)
        self.assertTrue(any("Wan_2.2" in c for c in r.checklist))
        self.assertTrue(r.commercial_ok)
        r2 = cv.ComfyVideoAdapter().generate(registry.get("wan2_2_5b", models()), VideoRequest(model="wan2_2_5b", start_image="a"))
        self.assertFalse(r2.installed)                               # 어댑터를 직접 불러도 네트워크 안 탄다

    def test_generate_with_fake_comfy(self):
        m = registry.get("wan2_2_5b", models(merge(BASE_FILES, WAN_FILES)))
        with tempfile.TemporaryDirectory() as d:
            img = Path(d) / "s.png"
            img.write_bytes(b"x")
            fc = FakeComfyVideo()
            r = fc.generate(m, VideoRequest(model="wan2_2_5b", start_image=str(img), out_path=str(Path(d) / "o.mp4")))
            self.assertTrue(r.ok, r.error)
            self.assertTrue(Path(r.path).is_file())
        self.assertEqual(r.peak_vram_mb, 11000)
        self.assertEqual(r.extra["frames"], 61)
        self.assertEqual(fc.posted[0]["7"]["inputs"]["image"], "start.png")

    def test_kenburns_filter_and_render(self):
        vf = cv.kenburns_filter("push_in", 1.0, 24, 72, 128)
        self.assertIn("zoompan", vf)
        self.assertIn("s=72x128", vf)
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg 없음")
        import cv2
        with tempfile.TemporaryDirectory() as d:
            img = Path(d) / "s.png"
            cv2.imwrite(str(img), np.full((256, 144, 3), 120, np.uint8))
            r = cv.render_kenburns(VideoRequest(model="", start_image=str(img), duration_sec=0.5, width=72, height=128),
                                   Path(d) / "kb.mp4")
            self.assertTrue(r.ok, r.error)
            cap = cv2.VideoCapture(r.path)
            n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            cap.release()
            self.assertGreaterEqual(n, 10)


# =========================================================================== 컷 리듬 분석기
def make_video(path: Path, fps: int = 10, w: int = 90, h: int = 160) -> list[float]:
    """색 블록 3개(1.2s·1.5s·2.0s) + 마지막 블록 안에서 움직이는 사각형 → 하드컷 경계 [1.2, 2.7] 반환."""
    import cv2
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    segs = [((30, 30, 220), 12), ((40, 200, 40), 15), ((210, 60, 30), 20)]
    t = 0
    for color, n in segs:
        for k in range(n):
            fr = np.full((h, w, 3), color, np.uint8)
            if color[0] == 210:                                     # 마지막 컷: 움직임
                x = 5 + k * 3
                fr[60:90, x:x + 20] = (255, 255, 255)
            vw.write(fr)
            t += 1
    vw.release()
    return [1.2, 2.7]


class TestRhythmExtractor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.mp4 = Path(cls.tmp.name) / "synth.mp4"
        cls.expected = make_video(cls.mp4)
        cls.bp = rx.build_blueprint(cls.mp4, detector="opencv", audio_db=np.array([]))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_schema_fields(self):
        bp = self.bp
        for k in ("schema", "source", "duration_sec", "hook_cuts_under_3s", "cuts", "total_cuts", "avg_cut_sec",
                  "aspect_ratio", "audio", "captions", "detector"):
            self.assertIn(k, bp)
        self.assertEqual(bp["schema"], "rhythm_blueprint_v1")
        for c in bp["cuts"]:
            self.assertTrue({"idx", "start", "end", "dur", "motion_hint"} <= set(c))
        json.dumps(bp, ensure_ascii=False)

    def test_detects_cuts(self):
        bp = self.bp
        self.assertEqual(bp["total_cuts"], 3)
        starts = [c["start"] for c in bp["cuts"][1:]]
        for got, exp in zip(starts, self.expected):
            self.assertAlmostEqual(got, exp, delta=0.11)
        self.assertAlmostEqual(bp["duration_sec"], 4.7, delta=0.11)
        self.assertAlmostEqual(sum(c["dur"] for c in bp["cuts"]), bp["duration_sec"], delta=0.05)
        self.assertAlmostEqual(bp["avg_cut_sec"], 4.7 / 3, delta=0.05)

    def test_hook_and_motion(self):
        bp = self.bp
        self.assertEqual(bp["hook_cuts_under_3s"], 2)
        self.assertTrue(bp["hook_transition_within_3s"])
        self.assertEqual(bp["cuts"][0]["motion_hint"], "hook")
        last = bp["cuts"][-1]
        self.assertEqual(last["motion"], "fast" if last["motion_level"] >= 0.02 else "slow")
        self.assertNotEqual(last["motion"], "static")
        self.assertEqual(bp["cuts"][1]["motion"], "static")

    def test_aspect_ratio(self):
        self.assertEqual(self.bp["aspect_ratio"], "9:16")
        self.assertEqual(rx.aspect_label(1920, 1080), "16:9")
        self.assertEqual(rx.aspect_label(1000, 700), "10:7")

    def test_audio_analysis(self):
        db = np.full(200, -40.0)
        db[40:46] = -8.0                                           # 2.0초 근처 큰 소리
        db[120:123] = -12.0
        a = rx.audio_analysis(db, win_sec=0.05)
        self.assertTrue(a["available"])
        self.assertEqual(a["peaks"][0]["start"], 2.0)
        self.assertIn(2.0, a["energy_jumps"])
        self.assertIn(6.0, a["energy_jumps"])
        self.assertFalse(rx.audio_analysis(None)["available"])

    def test_srt_captions(self):
        srt = Path(self.tmp.name) / "a.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,500\n안녕\n\n2\n00:00:01,500 --> 00:00:02,500\n하세요\n", encoding="utf-8")
        f = rx.read_features(self.mp4)
        c = rx.caption_rhythm(f, [], srt)
        self.assertEqual((c["method"], c["count"], c["changes"], c["avg_hold_sec"]), ("srt", 2, [0.0, 1.5], 1.25))

    def test_cli_writes_json(self):
        out = Path(self.tmp.name) / "bp.json"
        self.assertEqual(rx.main([str(self.mp4), "-o", str(out), "--detector", "opencv"]), 0)
        j = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(j["total_cuts"], 3)

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            rx.read_features(Path(self.tmp.name) / "none.mp4")


if __name__ == "__main__":
    unittest.main(verbosity=2)
