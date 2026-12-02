"""ComfyUI 가짜 서버(127.0.0.1:8199)로 esrgan HTTP 경로(upload/prompt/history/view)를 GPU 없이 검증한다."""
import json, os, sys, tempfile, threading, subprocess, uuid, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.gettempdir()
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
store = {}
class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def _j(self, d):
        b=json.dumps(d).encode(); self.send_response(200); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u=urlparse(self.path)
        if u.path=="/system_stats": return self._j({"ok":1})
        if u.path=="/object_info/UpscaleModelLoader":
            return self._j({"UpscaleModelLoader":{"input":{"required":{"model_name":["COMBO",{"options":["4x-UltraSharp.pth"]}]}}}})
        if u.path.startswith("/history/"):
            pid=u.path.split("/")[-1]
            if pid in store: return self._j({pid:{"status":{"status_str":"success"},"outputs":{"4":{"images":[{"filename":pid+".png","subfolder":"","type":"output"}]}}}})
            return self._j({})
        if u.path=="/view":
            fn=parse_qs(u.query)["filename"][0]; b=open(TMP + "/mock_out_"+fn,"rb").read()
            self.send_response(200); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b); return
        self.send_response(404); self.end_headers()
    def do_POST(self):
        n=int(self.headers.get("Content-Length",0)); body=self.rfile.read(n)
        if self.path=="/upload/image":
            name=body.split(b'filename="')[1].split(b'"')[0].decode()
            data=body.split(b"\r\n\r\n",2)[2].rsplit(b"\r\n--",1)[0]
            open(TMP + "/mock_in_"+name,"wb").write(data); return self._j({"name":name,"subfolder":"","type":"input"})
        if self.path=="/prompt":
            wf=json.loads(body)["prompt"]; name=wf["2"]["inputs"]["image"]; pid=uuid.uuid4().hex
            subprocess.run(["ffmpeg","-y","-loglevel","error","-i",TMP + "/mock_in_"+name,"-vf","scale=iw*4:ih*4:flags=lanczos",TMP + "/mock_out_"+pid+".png"],check=True)
            store[pid]=1; return self._j({"prompt_id":pid})
        if self.path=="/free": return self._j({})
        self.send_response(404); self.end_headers()
srv=HTTPServer(("127.0.0.1",8199),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
from studio.pipeline import upscale, image
upscale.COMFY="http://127.0.0.1:8199"; image.COMFY="http://127.0.0.1:8199"
from studio.pipeline import ffmpeg as ff
(ROOT/"output"/"_test").mkdir(parents=True, exist_ok=True)
ff.run_ffmpeg(["-f","lavfi","-i","testsrc2=size=704x1248:rate=24","-t","1","-c:v","libx264","-pix_fmt","yuv420p","output/_test/synth_mock.mp4"], ROOT)
logs=[]
t0=time.time()
r=upscale.run(None, engine="esrgan", file_in="output/_test/synth_mock.mp4", file_out="output/_test/synth_mock_esr.mp4", max_frames=400, log=lambda m:(logs.append(m),print(m)))
print(json.dumps(r,ensure_ascii=False,default=str)[:600], time.time()-t0)
v=ff.probe_video("output/_test/synth_mock_esr.mp4"); print(v["width"],v["height"],v["r_frame_rate"],round(v["duration"],2))
ok = r["engine"]=="esrgan" and r["done"]["file"]["engine"]=="esrgan" and (v["width"],v["height"])==(1080,1920) and not r["failed"]
print("PASS 가짜 ComfyUI esrgan 경로" if ok else "FAIL 가짜 ComfyUI esrgan 경로")
sys.exit(0 if ok else 1)
