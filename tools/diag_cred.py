import json, os, datetime
from pathlib import Path
out = Path(__file__).resolve().parent.parent / "output" / "worker" / "diag_cred.log"
out.parent.mkdir(parents=True, exist_ok=True)
L = []
def walk(o, pre=""):
    for k, v in o.items():
        if isinstance(v, dict):
            L.append(pre + k + ":"); walk(v, pre + "  ")
        elif isinstance(v, (int, float)) and k.lower().endswith("at"):
            L.append(f"{pre}{k} = {datetime.datetime.fromtimestamp(v/1000):%Y-%m-%d %H:%M:%S}")
        elif isinstance(v, str):
            L.append(f"{pre}{k} = str(len {len(v)})")
        else:
            L.append(f"{pre}{k} = {v}")
home = Path.home()
L.append(f"now {datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
try:
    walk(json.loads((home / ".claude" / ".credentials.json").read_text(encoding="utf-8")))
except Exception as e:
    L.append(f"credentials 읽기 실패: {e}")
try:
    d = json.loads((home / ".claude.json").read_text(encoding="utf-8"))
    L.append("claude.json oauthAccount 키 있음: " + str("oauthAccount" in d))
    L.append("claude.json 최상위 키 수: " + str(len(d)))
except Exception as e:
    L.append(f"claude.json 읽기 실패: {e}")
out.write_text("\n".join(L), encoding="utf-8")
