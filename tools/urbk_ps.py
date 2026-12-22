"""게스트 PowerShell 을 스크립트 파일로 실행하고 결과를 받아 출력.
사용: python tools/urbk_ps.py server|client 스크립트.ps1"""
import sys, tempfile, os
sys.path.insert(0, os.path.dirname(__file__))
from urbk_vm import detect, Guest

def ps_file(which, ps1_path):
    g = Guest(detect()[which])
    gs, go = r"C:\Windows\Temp\urbk_run.ps1", r"C:\Windows\Temp\urbk_out.txt"
    g.put(ps1_path, gs)
    rc, o = g.run(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                  "-Command", f"& '{gs}' *> '{go}'; exit 0")
    h = os.path.join(tempfile.gettempdir(), f"urbk_{which}.txt")
    if os.path.exists(h): os.remove(h)
    g.get(go, h)
    if not os.path.exists(h): return o
    b = open(h, "rb").read()
    return b.decode("utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in b[:10] else "utf-8", errors="replace")

if __name__ == "__main__":
    print(ps_file(sys.argv[1], sys.argv[2]))
