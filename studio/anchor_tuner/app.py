"""로컬 슬라이더 UI. python -m studio.anchor_tuner.app → http://127.0.0.1:8781 (표준 라이브러리만, 외부 CDN 없음)."""
from __future__ import annotations

import copy
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import schema

PORT = 8781
UI_OUT = schema.ROOT / "work" / "anchor_tuner" / "out_ui"

PAGE = """<!doctype html><html lang="ko"><meta charset="utf-8"><title>앵커 튜닝 #252</title>
<style>body{font:14px sans-serif;margin:12px;max-width:1100px}fieldset{margin:8px 0}label{display:block;margin:3px 0}
input[type=range]{width:260px;vertical-align:middle}.w{background:#fde;color:#900;padding:2px 6px;margin:2px;display:inline-block}
table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:2px 6px}img{max-width:440px;display:block;margin:4px 0}#st{color:#06c}</style>
<h2>앵커 튜닝 중간 도구</h2><div id="st">준비</div><div id="warn"></div>
<fieldset><legend>얼굴</legend><div id="face"></div></fieldset>
<fieldset><legend>움직임</legend><div id="motion"></div>
<label><input type="checkbox" id="blink_off">깜빡임 끄기 (blink_interval_s=null)</label></fieldset>
<fieldset><legend>타임라인 자동 배치</legend>그래프 문장 번호 <input id="gs" type="number" value="2" min="1" style="width:40px">
오프셋(초) gaze<input id="o_gaze" value="0" size="4"> blink<input id="o_blink" value="0" size="4"> nod<input id="o_nod" value="0" size="4">
<button onclick="retime()">배치 다시 계산</button><table id="tl"></table></fieldset>
<fieldset><legend>렌더</legend><button onclick="render()">12초 미리보기 렌더</button> <button onclick="eyes()">눈 클로즈업</button>
<div id="vid"></div><img id="strip"></fieldset>
<fieldset><legend>설정 저장</legend>이름 <input id="nm" value="anchor_tuning_v1_base185" size="30">
<button onclick="save()">저장</button> <button onclick="saveas()">다른 이름으로 저장</button>
<select id="files"></select> <button onclick="load()">불러오기</button> <button onclick="lock()">잠금</button></fieldset>
<script>
let S=null,C=null,LAST=null;const $=id=>document.getElementById(id);
async function api(p,b){const r=await fetch(p,b?{method:'POST',body:JSON.stringify(b)}:{});return r.json()}
function mk(box,grp,key,spec){const d=document.createElement('label');const [lo,hi,st,df]=spec;
 if(Array.isArray(spec[0])){d.innerHTML=key+' <select id="s_'+key+'">'+spec[0].map(o=>'<option>'+o+'</option>').join('')+'</select>';
  $(box).appendChild(d);$('s_'+key).onchange=e=>{C[grp][key]=e.target.value;warn()};return}
 d.innerHTML=key+' <input type="range" id="s_'+key+'" min="'+lo+'" max="'+hi+'" step="'+st+'"> <b id="v_'+key+'"></b>';
 $(box).appendChild(d);$('s_'+key).oninput=e=>{const v=parseFloat(e.target.value);C[grp][key]=v;$('v_'+key).textContent=v;warn()}}
function sync(){for(const g of ['face','motion'])for(const k in C[g]){const e=$('s_'+k);if(!e)continue;const v=C[g][k];
 if(v===null){continue}e.value=v;const b=$('v_'+k);if(b)b.textContent=v}
 $('blink_off').checked=C.motion.blink_interval_s===null;$('nm').value=C.name;
 for(const k of ['gaze','blink','nod'])$('o_'+k).value=C.timeline.manual_offsets[k+'_s'];tl()}
function tl(){$('tl').innerHTML='<tr><th>초</th><th>종류</th><th>값</th><th>이유</th></tr>'+C.timeline.auto.map((e,i)=>
 '<tr><td><input size=5 value="'+e.t+'" onchange="C.timeline.auto['+i+'].t=parseFloat(this.value)"></td><td>'+e.kind+'</td><td>'+e.value+'</td><td>'+e.reason+'</td></tr>').join('')
 +'<tr><td colspan=4>미지원: '+C.timeline.unsupported.map(u=>u.item).join(', ')+'</td></tr>'}
async function warn(){offs();const r=await api('/api/warn',C);C.warnings=r.warnings;C.timeline.unsupported=r.unsupported;
 $('warn').innerHTML=r.warnings.map(w=>'<span class=w>'+w+'</span>').join('');tl()}
function offs(){for(const k of ['gaze','blink','nod'])C.timeline.manual_offsets[k+'_s']=parseFloat($('o_'+k).value)||0;
 if($('blink_off').checked)C.motion.blink_interval_s=null;else if(C.motion.blink_interval_s===null)C.motion.blink_interval_s=4.0}
async function retime(){offs();$('st').textContent='타임라인 계산 중…';const r=await api('/api/timeline',{config:C,graph_sentence:parseInt($('gs').value)||2});
 if(r.error){$('st').textContent=r.error;return}C.timeline.auto=r.auto;$('st').textContent='배치 완료';tl()}
async function render(){offs();$('st').textContent='렌더 중… (1~2분)';const r=await api('/api/render',C);
 if(r.error){$('st').textContent=r.error;return}LAST=r;$('st').textContent='렌더 완료';
 $('vid').innerHTML='<video controls width=270 src="/files/'+r.mp4+'?'+Date.now()+'"></video>';$('strip').src='/files/'+r.strip+'?'+Date.now()}
async function eyes(){const r=await api('/api/eyes',{});if(r.error){$('st').textContent=r.error;return}$('strip').src='/files/'+r.strip+'?'+Date.now()}
async function doSave(name){offs();const c=JSON.parse(JSON.stringify(C));c.name=name;const r=await api('/api/save',c);
 $('st').textContent=r.error?r.error:'저장: '+r.file;list()}
function save(){doSave($('nm').value)}function saveas(){const n=prompt('새 이름');if(n)doSave(n)}
async function list(){const r=await api('/api/list');$('files').innerHTML=r.files.map(f=>'<option>'+f+'</option>').join('')}
async function load(){const r=await api('/api/config?file='+encodeURIComponent($('files').value));if(r.error){$('st').textContent=r.error;return}C=r;sync();warn()}
async function lock(){const r=await api('/api/lock',{file:$('files').value});$('st').textContent=r.error||('잠금: '+r.name)}
(async()=>{S=await api('/api/spec');C=S.default;for(const k in S.face)mk('face','face',k,S.face[k]);for(const k in S.motion)mk('motion','motion',k,S.motion[k]);
 await list();sync();warn()})();
</script></html>"""


def spec() -> dict:
    d = schema.default_config()
    face = {k: [lo, hi, 0.01 if isinstance(lo, float) else 1, df] for k, (lo, hi, df) in schema.FACE_NUM.items()}
    face["skin_tone"] = [-2, 2, 1, 0]
    face["hair_style"] = [list(schema.HAIR_STYLES)]
    motion = {"blink_interval_s": [3.0, 5.0, 0.1, 4.0], "eyelid_speed": [list(schema.EYELID_SPEEDS)],
              "gaze_target": [list(schema.GAZE_TARGETS)],
              "nod_strength": [0.0, 1.0, 0.05, 0.3], "tilt_strength": [0.0, 1.0, 0.05, 0.15]}
    return {"face": face, "motion": motion, "default": schema.finalize(d)}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            return self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        if u.path == "/api/state" or u.path == "/api/spec":
            return self._send(200, spec())
        if u.path == "/api/list":
            return self._send(200, {"files": sorted(p.name for p in schema.CONFIG_DIR.glob("*.json") if not p.name.endswith(".example.json") and not p.name.startswith("face_landmarks"))})
        if u.path == "/api/config":
            try:
                return self._send(200, schema.load_config(schema.CONFIG_DIR / Path(parse_qs(u.query)["file"][0]).name))
            except Exception as e:  # noqa: BLE001
                return self._send(200, {"error": str(e)})
        if u.path.startswith("/files/"):
            p = UI_OUT / Path(u.path[7:]).name
            if p.is_file():
                ct = {".mp4": "video/mp4", ".png": "image/png"}.get(p.suffix, "application/octet-stream")
                return self._send(200, p.read_bytes(), ct)
        self._send(404, {"error": "not found"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        try:
            self._send(200, self.route(self.path, body))
        except Exception as e:  # noqa: BLE001
            self._send(200, {"error": f"{type(e).__name__}: {e}"[:300]})

    def route(self, path, b):
        if path == "/api/warn":
            schema.validate(b)
            return {"warnings": schema.compute_warnings(b), "unsupported": schema.compute_unsupported(b)}
        if path == "/api/timeline":
            from . import voice_timeline
            c = b["config"]; schema.validate(c)
            auto, _ = voice_timeline.auto_timeline(c, int(b.get("graph_sentence", 2)))
            return {"auto": auto}
        if path == "/api/render":   # 현재 화면 값을 임시 config 로 써서 render.py 호출
            from . import render
            c = schema.finalize(copy.deepcopy(b)); schema.validate(c)
            render.ensure_timeline(c)
            UI_OUT.mkdir(parents=True, exist_ok=True)
            (UI_OUT / "tmp_config.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
            info = render.render_preview(c, UI_OUT / "anchor_tuning_preview_12s.mp4", log=lambda *_: None)
            render.extract_eyes(UI_OUT / "anchor_tuning_preview_12s.mp4", info, UI_OUT)
            return {"mp4": "anchor_tuning_preview_12s.mp4", "strip": "anchor_tuner_eye_strip_3.png", "frames": info["frames"]}
        if path == "/api/eyes":
            from . import render
            mp4 = UI_OUT / "anchor_tuning_preview_12s.mp4"
            if not mp4.is_file():
                return {"error": "먼저 [12초 미리보기 렌더]를 누르세요"}
            c = json.loads((UI_OUT / "tmp_config.json").read_text(encoding="utf-8"))
            render.extract_eyes(mp4, _frames(c), UI_OUT)
            return {"strip": "anchor_tuner_eye_strip_3.png"}
        if path == "/api/save":
            from . import render
            render.ensure_timeline(b)
            return {"file": schema.save_config(b).name}
        if path == "/api/lock":
            return {"name": schema.lock_config(schema.CONFIG_DIR / Path(b["file"]).name)["name"]}
        raise ValueError("unknown path")


def _frames(c):
    """저장된 임시 config 에서 눈 프레임 번호를 다시 구한다(렌더 없이 눈꺼풀 곡선만 계산)."""
    from . import motion as M
    ev = M.shift_events(c["timeline"]["auto"], c["timeline"]["manual_offsets"])
    cs = [M.state(min(i / 25, 11.05), c["motion"], ev)["c"] for i in range(300)]
    k = max(range(300), key=lambda i: cs[i])
    half = min(range(k + 1), key=lambda i: abs(cs[i] - 0.5))
    return {"frames": {"open": 0, "half": half, "closed": k}}


def make_server(port=PORT):
    return HTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    srv = make_server()
    print(f"http://127.0.0.1:{PORT} 에서 실행 중 (Ctrl+C 종료)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)
