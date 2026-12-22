"""Rocky9 Bareos/ReaR 랩 공통 (비밀·키는 D:\\rockylab 에만, 커밋 금지)."""
import subprocess, sys
from pathlib import Path
LAB = Path(r"D:\rockylab")
KEY = LAB / "keys" / "id_ed25519"
VMRUN = r"C:\Program Files\VMware\VMware Workstation\vmrun.exe"
VDM = r"C:\Program Files\VMware\VMware Workstation\vmware-vdiskmanager.exe"
QEMU_IMG = r"C:\Program Files\qemu\qemu-img.exe"
GW = "192.168.96.2"
VMS = {  # DHCP 범위(.128~) 밖 고정 IP
    "srv": dict(name="rocky9-bareos-srv", ip="192.168.96.20", mem=4096, cpu=2, size="40GB"),
    "cli": dict(name="rocky9-bareos-cli", ip="192.168.96.21", mem=2048, cpu=2, size="25GB"),
}
def vmx(k): return LAB / k / f"{VMS[k]['name']}.vmx"
def ssh(ip, cmd, timeout=900, check=True):
    r = subprocess.run(["ssh", "-i", str(KEY), "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=/dev/null", "-o", "ConnectTimeout=8", "-o", "BatchMode=yes",
        f"rocky@{ip}", cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if check and r.returncode:
        sys.exit(f"SSH FAIL {ip}: {cmd[:80]}\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return r
def scp(ip, src, dst):
    subprocess.run(["scp", "-i", str(KEY), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
        str(src), f"rocky@{ip}:{dst}"], check=True)
