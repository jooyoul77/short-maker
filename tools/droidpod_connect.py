"""DroidPod OAuth 2.0 Device Flow 연결(Tailnet Only). 토큰은 사용자 홈의 비공개 파일에만 저장하고 출력하지 않는다.

사용: python tools/droidpod_connect.py            # 등록 + 승인 대기(승인 페이지 주소만 출력)
      python tools/droidpod_connect.py status     # 토큰으로 status 호출
      python tools/droidpod_connect.py calc       # 계산기 시험(123x456)
페어링 6자리 코드는 폰의 동의 화면에만 입력한다(이 스크립트는 받지도 저장하지도 않는다).
"""
import json, os, sys, time, urllib.request, urllib.parse, urllib.error

ORIGIN = "https://droidpod.tail139389.ts.net"
STORE = os.path.join(os.path.expanduser("~"), ".droidpod", "oauth.json")
UA = {"User-Agent": "shorts-maker-droidpod/1.0"}


def post(path, body, form=False, headers=None):
    h = dict(UA, **(headers or {}))
    if form:
        data = urllib.parse.urlencode(body).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    else:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(ORIGIN + path, data=data, headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace"), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), dict(e.headers)


def load():
    return json.load(open(STORE, encoding="utf-8")) if os.path.exists(STORE) else {}


def save(d):
    os.makedirs(os.path.dirname(STORE), exist_ok=True)
    json.dump(d, open(STORE, "w", encoding="utf-8"))
    try:
        os.chmod(STORE, 0o600)
    except OSError:
        pass


def connect():
    st = load()
    if not st.get("client_id"):
        c, t, _ = post("/oauth/register", {"client_name": "shorts-maker PC", "grant_types": ["urn:ietf:params:oauth:grant-type:device_code", "refresh_token"],
                                            "token_endpoint_auth_method": "none", "redirect_uris": []})
        if c not in (200, 201):
            print("등록 실패 HTTP", c); return 1
        st["client_id"] = json.loads(t)["client_id"]; save(st)
    c, t, _ = post("/oauth/device", {"client_id": st["client_id"], "scope": "droidpod"}, form=True)
    if c != 200:
        print("device 요청 실패 HTTP", c, t[:120]); return 1
    d = json.loads(t)
    print("승인 페이지:", d.get("verification_uri_complete") or d.get("verification_uri"), flush=True)
    if not d.get("verification_uri_complete") and d.get("user_code"):
        print("표시 코드(기기 코드, 페어링 코드 아님):", d["user_code"], flush=True)
    print("만료(초):", d.get("expires_in"), flush=True)
    end, iv = time.time() + int(d.get("expires_in", 600)), int(d.get("interval", 5))
    while time.time() < end:
        time.sleep(iv)
        c, t, _ = post("/oauth/token", {"grant_type": "urn:ietf:params:oauth:grant-type:device_code", "device_code": d["device_code"], "client_id": st["client_id"]}, form=True)
        j = json.loads(t) if t.strip().startswith("{") else {}
        if c == 200 and j.get("access_token"):
            st.update(access=j["access_token"], refresh=j.get("refresh_token"), exp=time.time() + int(j.get("expires_in", 3600)))
            save(st); print("연결 완료(토큰은 비공개 파일에 저장, 출력 안 함)", flush=True); return 0
        if j.get("error") not in ("authorization_pending", "slow_down"):
            print("중단:", j.get("error"), flush=True); return 1
        if j.get("error") == "slow_down":
            iv += 5
    print("시간 초과", flush=True); return 1


def refresh(st):
    if time.time() < st.get("exp", 0) - 60:
        return st
    c, t, _ = post("/oauth/token", {"grant_type": "refresh_token", "refresh_token": st.get("refresh", ""), "client_id": st["client_id"]}, form=True)
    j = json.loads(t) if t.strip().startswith("{") else {}
    if c == 200 and j.get("access_token"):
        st.update(access=j["access_token"], refresh=j.get("refresh_token", st.get("refresh")), exp=time.time() + int(j.get("expires_in", 3600))); save(st)
    return st


def rpc(method, params=None, sid=None, st=None, _id=[0]):
    _id[0] += 1
    body = {"jsonrpc": "2.0", "id": _id[0], "method": method}
    if params is not None:
        body["params"] = params
    h = {"Authorization": "Bearer " + st["access"], "Accept": "application/json, text/event-stream"}
    if sid:
        h["Mcp-Session-Id"] = sid
    c, t, hd = post("/mcp", body, headers=h)
    payload = t
    if "data:" in t:
        payload = [ln[5:].strip() for ln in t.splitlines() if ln.startswith("data:")][-1]
    try:
        return c, json.loads(payload), hd.get("Mcp-Session-Id") or hd.get("mcp-session-id") or sid
    except Exception:
        return c, {"raw": t[:200]}, sid


def session():
    st = refresh(load())
    if not st.get("access"):
        print("연결 안 됨 — 먼저 connect 실행"); sys.exit(1)
    c, r, sid = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "shorts-maker", "version": "1"}}, st=st)
    rpc("notifications/initialized", {}, sid=sid, st=st)
    return st, sid


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "connect"
    if a == "connect":
        sys.exit(connect())
    st, sid = session()
    if a == "tools":
        c, r, _ = rpc("tools/list", {}, sid=sid, st=st)
        print(c, [t["name"] for t in r.get("result", {}).get("tools", [])])
    elif a == "call":   # python tools/droidpod_connect.py call <tool> '<json args>' [최대출력글자]
        args = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
        lim = int(sys.argv[4]) if len(sys.argv) > 4 else 1500
        c, r, _ = rpc("tools/call", {"name": sys.argv[2], "arguments": args}, sid=sid, st=st)
        txt = "".join(x.get("text", "") for x in r.get("result", {}).get("content", []) if isinstance(x, dict)) or json.dumps(r, ensure_ascii=False)
        print(c, txt[:lim])
    elif a == "status":
        c, r, _ = rpc("tools/call", {"name": "status", "arguments": {}}, sid=sid, st=st)
        print(c, json.dumps(r.get("result", r), ensure_ascii=False)[:800])
