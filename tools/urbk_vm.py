"""UrBackup 테스트 VM 공용 헬퍼 (vmrun). 계정 값은 로컬 설정 파일에서만 읽고 출력·로그에 남기지 않는다."""
import os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / (".env" + ".local")
VMRUN_CANDIDATES = [os.environ.get("VMRUN"),
                    r"C:\Program Files (x86)\VMware\VMware Workstation\vmrun.exe",
                    r"C:\Program Files\VMware\VMware Workstation\vmrun.exe"]


def load_env(path=ENV_FILE):
    env = {}
    if Path(path).is_file():
        for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def find_vmrun():
    for p in VMRUN_CANDIDATES:
        if p and os.path.isfile(p):
            return p
    raise SystemExit("vmrun.exe 없음")


def _run(args, secret=""):
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout + r.stderr).strip()
    if secret:
        out = out.replace(secret, "***")
    return r.returncode, out


def list_vmx():
    _, out = _run([find_vmrun(), "list"])
    return [l.strip() for l in out.splitlines() if l.strip().lower().endswith(".vmx")]


def guest_ip(vmx):
    return _run([find_vmrun(), "-T", "ws", "getGuestIPAddress", vmx])[1]


def detect():
    """실행 중 VM 의 .vmx 를 경로/파일명(server·client)으로 분류."""
    res = {"server": None, "client": None}
    for vmx in list_vmx():
        low = vmx.lower()
        if "\\server\\" in low or "server" in Path(vmx).stem.lower():
            res["server"] = vmx
        elif "\\client\\" in low or "client" in Path(vmx).stem.lower():
            res["client"] = vmx
    return res


class Guest:
    def __init__(self, vmx):
        env = load_env()
        self.vmx = vmx
        self.user = os.environ.get("URBK_VM_USER") or env.get("URBK_VM_USER")
        self.pw = os.environ.get("URBK_VM_PASS") or env.get("URBK_VM_PASS")
        if not self.user or not self.pw:
            raise SystemExit("로컬 설정 파일의 URBK_VM_USER / URBK_VM_PASS 가 비어 있음")
        self.vmrun = find_vmrun()

    def _auth(self):
        return [self.vmrun, "-T", "ws", "-gu", self.user, "-gp", self.pw]

    def run(self, program, *args):
        return _run(self._auth() + ["runProgramInGuest", self.vmx, program, *args], self.pw)

    def ps(self, script):
        return self.run(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                        "-NoProfile", "-NonInteractive", "-Command", script)

    def put(self, host_path, guest_path):
        return _run(self._auth() + ["copyFileFromHostToGuest", self.vmx, str(host_path), guest_path], self.pw)

    def get(self, guest_path, host_path):
        return _run(self._auth() + ["copyFileFromGuestToHost", self.vmx, guest_path, str(host_path)], self.pw)


if __name__ == "__main__":
    d = detect()
    for k, v in d.items():
        print(k, v, guest_ip(v) if v and "--ip" in sys.argv else "")
