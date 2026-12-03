"""Phase 18 자체 테스트 (GPU·ComfyUI 불필요): 이미지 검수 게이트(합성 이미지), 재생성 루프, schnell 샘플러 정석,
ck-attention 지원 확인/적용, /free 호출."""
import json, os, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
fails = []
def check(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: fails.append(m)

from studio.pipeline import image_gate as G
tmp = Path(tempfile.mkdtemp())

# ---- 합성 이미지
rng = np.random.default_rng(1)
def textured(w=768, h=1344):   # 정상 사진 비슷한 질감 + 색
    base = rng.integers(60, 200, (h // 8, w // 8, 3), dtype=np.uint8)
    return Image.fromarray(base).resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(1.2))
good = textured(); good.save(tmp / "good.png")
dark = Image.fromarray((np.asarray(good) * 0.1).astype(np.uint8)); dark.save(tmp / "dark.png")
blur = good.filter(ImageFilter.GaussianBlur(60)); blur.save(tmp / "blur.png")
flat = Image.new("RGB", (768, 1344), (120, 130, 140)); flat.save(tmp / "flat.png")
def with_text(txt):
    im = textured(); d = ImageDraw.Draw(im)
    try: f = ImageFont.load_default(size=110)
    except TypeError: f = ImageFont.load_default()
    d.rectangle((60, 500, 700, 760), fill=(250, 250, 250)); d.text((90, 540), txt, fill=(10, 10, 10), font=f)
    p = tmp / f"text_{txt.replace(' ', '_')}.png"; im.save(p); return p
text_img = with_text("SALE NOW")

# ---- (b) 픽셀 검사
r = G.pixel_check(tmp / "good.png");  check(not r["reasons"], f"정상 이미지 통과 {r}")
r = G.pixel_check(tmp / "dark.png");  check(any("too_dark" in x for x in r["reasons"]) and r["mean"] < 35, f"어두운 이미지 불합격 mean={r['mean']}")
r = G.pixel_check(tmp / "blur.png");  check(any("blurry" in x or "flat" in x for x in r["reasons"]), f"블러 이미지 불합격 {r['reasons']}")
r = G.pixel_check(tmp / "flat.png");  check(any("flat" in x for x in r["reasons"]), "단색 이미지 불합격")
border = Image.fromarray(np.full((1344, 768, 3), 36, np.uint8)); border.save(tmp / "b36.png")
check(not any("too_dark" in x for x in G.pixel_check(tmp / "b36.png")["reasons"]), "평균 36 은 '어두움' 아님(경계 35)")
border = Image.fromarray(np.full((1344, 768, 3), 34, np.uint8)); border.save(tmp / "b34.png")
check(any("too_dark" in x for x in G.pixel_check(tmp / "b34.png")["reasons"]), "평균 34 는 '어두움'")

# ---- (a) OCR 로직 (mock)
G.set_ocr(lambda p: [("SALE", 0.93), ("a", 0.99), ("12", 0.3), ("끝", 0.9)])
r = G.check_image(tmp / "good.png"); check(not r["ok"] and r["texts"] == ["SALE"] and r["ocr"] == "override", f"OCR: 2자 이상·신뢰도 0.5 이상만 글자 {r['texts']}")
G.set_ocr(lambda p: [("A", 0.99), ("-", 0.9)]); check(G.check_image(tmp / "good.png")["ok"], "OCR: 1자/기호는 무시")
G.set_ocr(lambda p: None); r = G.check_image(tmp / "good.png"); check(r["ok"] and r["ocr"] == "skipped", "OCR 엔진 없으면 건너뜀(픽셀 검사만)")
G.set_ocr(None)

# ---- (a) 실제 OCR (설치돼 있으면)
if G.ocr_name() != "none":
    r = G.check_image(text_img); check(not r["ok"] and r["texts"], f"실제 OCR({r['ocr']}): 글자 있는 이미지 불합격 {r['texts']}")
    r = G.check_image(tmp / "good.png"); check(r["ok"], f"실제 OCR: 글자 없는 이미지 합격 {r['reasons']}")
else:
    print("SKIP 실제 OCR 테스트 (rapidocr/easyocr 없음)")

# ---- 재생성 루프 (project/KitPaths mock)
from studio.core import project as proj
import studio.core.paths as paths
state = {"p": {"scenes": [{"id": "s01", "seed": 11}]}}
class FakeKP:
    def __init__(self, kit): self.out = tmp / "out"
    def scene_image(self, sid): return tmp / "cur.png"
proj.load = lambda kit: json.loads(json.dumps(state["p"]))
proj.save = lambda kit, p, bump=True: state.update(p=json.loads(json.dumps(p))) or p
paths.KitPaths = FakeKP
import shutil
shutil.copy(tmp / "dark.png", tmp / "cur.png")
gens = []
def fake_gen(kit, sid):
    gens.append(state["p"]["scenes"][0]["seed"])
    shutil.copy(tmp / ("good.png" if len(gens) >= 1 else "dark.png"), tmp / "cur.png")
logs = []
G.set_ocr(lambda p: [])
r = G.ensure_scene("k", "s01", generate=fake_gen, log=logs.append)
check(r["ok"] and r["retries"] == 1 and len(gens) == 1 and gens[0] != 11, f"불합격 1회 -> seed 변경 후 재생성 1회로 합격 (seed {gens})")
check(state["p"]["scenes"][0]["seed"] == gens[0], "새 seed 가 project 에 저장됨")
gens.clear(); shutil.copy(tmp / "dark.png", tmp / "cur.png")
fake_gen2 = lambda kit, sid: (gens.append(state["p"]["scenes"][0]["seed"]), shutil.copy(tmp / "dark.png", tmp / "cur.png"))
r = G.ensure_scene("k", "s01", generate=fake_gen2, log=logs.append)
check(not r["ok"] and r["retries"] == 2 and len(gens) == 2 and len(set(gens)) == 2, f"계속 불합격이면 최대 2회 재생성 후 진행 (seeds {gens})")
shutil.copy(tmp / "good.png", tmp / "cur.png"); gens.clear()
r = G.ensure_scene("k", "s01", generate=fake_gen2, log=logs.append)
check(r["ok"] and r["retries"] == 0 and not gens, "합격 컷은 재생성 안 함")
check((tmp / "out" / "image_gate.json").exists(), "검수 결과 image_gate.json 기록")
G.set_ocr(None)
check(G.enabled(False) is False and G.enabled(True) is True, "enabled(flag) 우선")
os.environ["SHORTS_IMAGE_GATE"] = "0"; check(G.enabled() is False, "환경변수 SHORTS_IMAGE_GATE=0 으로 끔")
os.environ.pop("SHORTS_IMAGE_GATE"); check(G.enabled() is True, "기본은 켜짐")

# ---- schnell 샘플러 정석
from studio.pipeline import image as IMG
wf = json.loads((ROOT / "tools/flux_schnell_t2i_api.json").read_text(encoding="utf-8"))
check(IMG.audit_sampler(wf) == [], "tools/flux_schnell_t2i_api.json: 4steps·CFG1·euler·simple 정석")
ks = next(n for n in wf.values() if n["class_type"] == "KSampler")["inputs"]
check(ks["steps"] == 4 and ks["cfg"] == 1.0 and ks["scheduler"] == "simple", "워크플로 KSampler 값 확인")
bad = json.loads(json.dumps(wf)); k2 = next(n for n in bad.values() if n["class_type"] == "KSampler")["inputs"]
k2.update(steps=20, cfg=7.0, scheduler="karras", sampler_name="dpmpp_2m")
check(len(IMG.audit_sampler(bad)) == 4, f"비정석 설정 4건 감지 {IMG.audit_sampler(bad)}")
pw = IMG.patch_workflow(bad, "x", 5, 768, 1344); k3 = next(n for n in pw.values() if n["class_type"] == "KSampler")["inputs"]
check((k3["steps"], k3["cfg"], k3["scheduler"], k3["sampler_name"], k3["seed"]) == (4, 1.0, "simple", "euler", 5), "patch_workflow 가 정석으로 고정")
bad["99"] = {"class_type": "KarrasScheduler", "inputs": {}}
try: IMG.patch_workflow(bad, "x", 5, 768, 1344); ok = False
except IMG.ImageError: ok = True
check(ok, "karras 계열 노드는 거부")

# ---- ComfyUI 실행 옵션 (--use-ck-attention) / free
from studio import worker as W
W.LOG_DIR = tmp / "wlog"; W.COMFY_FLAGS_CACHE = W.LOG_DIR / "comfy_flags.json"
port = tmp / "portable"; (port / "ComfyUI" / "comfy").mkdir(parents=True); (port / "python_embeded").mkdir()
(port / "run_nvidia_gpu.bat").write_text(".\\python_embeded\\python.exe -s ComfyUI\\main.py --windows-standalone-build\npause\n")
(port / "ComfyUI" / "main.py").write_text("import sys\nprint('usage: main.py [-h] [--use-ck-attention]' if '--help' in sys.argv else 'run')\n")
check(W.comfy_supports_flag(W.CK_FLAG, port, sys.executable), "--help 에 플래그가 있으면 지원")
check(W.comfy_supports_flag("--no-such-flag", port, sys.executable) is False, "--help 에 없으면 미지원")
cmd, ck = W.build_comfy_cmd(port, True)
check(ck and cmd.endswith(W.CK_FLAG) and "main.py --windows-standalone-build" in cmd and str(port) in cmd, f"지원 시 자동 적용: {cmd}")
check(W.build_comfy_cmd(port, False) == (None, False), "미지원이면 기존 방식 유지")
check(W.build_comfy_cmd(port, True, enabled=False) == (None, False), "끄기 옵션 존중")
(port / "run_nvidia_gpu.bat").write_text(".\\python_embeded\\python.exe -s ComfyUI\\main.py --use-pytorch-cross-attention\n")
check(W.build_comfy_cmd(port, True) == (None, False), "이미 다른 attention 플래그가 있으면(배타) 적용 안 함")
# --help 실행 실패 시 cli_args.py 소스로 폴백 (캐시 무효화 위해 main.py 변경)
(port / "ComfyUI" / "main.py").write_text("import sys; sys.exit(3)\n")
(port / "ComfyUI" / "comfy" / "cli_args.py").write_text('attn_group.add_argument("--use-ck-attention", action="store_true")\n')
check(W.comfy_supports_flag(W.CK_FLAG, port, sys.executable), "--help 실패 시 cli_args.py 로 확인")
bat = tmp / "5.bat"; bat.write_text(f'@echo off\ncd /d {port}\ncall run_nvidia_gpu.bat\n')
check(W.comfy_portable_dir(bat) == port, "5_start_comfyui.bat 에서 portable 폴더 파싱")
W.mark_ck_bad(); check(W.ck_attention_bad(), "ck 실패 기록(이후 자동 적용 안 함)")

got = []
class H(BaseHTTPRequestHandler):
    def do_POST(self):
        got.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        self.send_response(200); self.end_headers()
    def log_message(self, *a): pass
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
W.COMFY_URL = f"http://127.0.0.1:{srv.server_port}"
check(W.comfy_free() and got == [("/free", {"unload_models": True, "free_memory": True})], f"/free 호출 {got}")
srv.shutdown(); W.COMFY_URL = "http://127.0.0.1:9"
check(W.comfy_free(timeout=2) is False, "ComfyUI 꺼져 있으면 조용히 False")

# ---- restart.flag (관리자 권한 없이 워커 재시작)
fl = tmp / "restart.flag"
check(W.check_restart(None, fl) is False, "플래그 없으면 재시작 안 함")
fl.write_text("code update", encoding="utf-8")
check(W.check_restart(None, fl) is True and not fl.exists(), "플래그 있으면 True + 파일 삭제")
check(W.RESTART_EXIT < 3, "재시작 종료코드는 worker_loop 종료코드(3) 미만")

# 실제 설치된 ComfyUI 정보 (있을 때만)
real = W.comfy_portable_dir()
if real:
    W.LOG_DIR = tmp / "wlog2"; W.COMFY_FLAGS_CACHE = W.LOG_DIR / "c.json"
    print("INFO 실제 ComfyUI --use-ck-attention 지원:", W.comfy_supports_flag(W.CK_FLAG, real), "/ main 줄:", W.comfy_main_line(real))

print("\nALL PASS" if not fails else f"\nFAILED {len(fails)}: {fails[:6]}")
sys.exit(1 if fails else 0)
