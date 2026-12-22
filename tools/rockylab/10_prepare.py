"""다운로드(SHA256 검증)·vmdk 변환·seed.iso 생성."""
import hashlib, subprocess, urllib.request, shutil, io
from pathlib import Path
import pycdlib
from common import *
BASE = "https://dl.rockylinux.org/pub/rocky/9/images/x86_64/"
IMG = "Rocky-9-GenericCloud-Base.latest.x86_64.qcow2"
q = LAB / "img" / IMG
if not q.exists():
    urllib.request.urlretrieve(BASE + IMG, q)
    cs = urllib.request.urlopen(BASE + IMG + ".CHECKSUM").read().decode()
    print(cs[:300])
    want = [l.split("=")[-1].strip() for l in cs.splitlines() if l.startswith("SHA256") and "latest" in l]
    got = hashlib.sha256(q.read_bytes()).hexdigest()
    print("sha256", got, "OK" if got in want else "MISMATCH(확인)")
    assert got in want, "checksum mismatch"
base = LAB / "img" / "base.vmdk"
if not base.exists():
    subprocess.run([QEMU_IMG, "convert", "-O", "vmdk", "-o", "subformat=monolithicSparse", str(q), str(base)], check=True)
if not KEY.exists():
    subprocess.run(["ssh-keygen", "-t", "ed25519", "-N", "", "-C", "rockylab", "-f", str(KEY)], check=True)
pub = KEY.with_suffix(".pub").read_text().strip()
for k, v in VMS.items():
    d = LAB / k; d.mkdir(exist_ok=True)
    disk = d / "disk.vmdk"
    if not disk.exists():
        shutil.copy(base, disk)
        subprocess.run([VDM, "-x", v["size"], str(disk)], check=True)
    ud = f"""#cloud-config
hostname: {v['name']}
fqdn: {v['name']}.lab.local
manage_etc_hosts: true
ssh_pwauth: false
users:
  - name: rocky
    sudo: ALL=(ALL) NOPASSWD:ALL
    shell: /bin/bash
    lock_passwd: true
    ssh_authorized_keys:
      - {pub}
growpart: {{mode: auto, devices: ['/']}}
runcmd:
  - [sh, -c, "dnf -y install open-vm-tools || true"]
  - [systemctl, enable, --now, vmtoolsd]
  - [systemctl, enable, --now, firewalld]
  - [firewall-cmd, --permanent, --add-service=ssh]
  - [firewall-cmd, --reload]
"""
    md = f"instance-id: {v['name']}-1\nlocal-hostname: {v['name']}\n"
    nc = f"""version: 2
ethernets:
  nic0:
    match: {{name: "e*"}}
    dhcp4: false
    addresses: [{v['ip']}/24]
    routes: [{{to: 0.0.0.0/0, via: {GW}}}]
    nameservers: {{addresses: [{GW}, 1.1.1.1]}}
"""
    iso = pycdlib.PyCdlib(); iso.new(interchange_level=3, joliet=3, vol_ident="cidata")
    for n, t in (("user-data", ud), ("meta-data", md), ("network-config", nc)):
        b = t.encode(); iso.add_fp(io.BytesIO(b), len(b), f"/{n.upper().replace('-','_')}.;1", joliet_path=f"/{n}")
    iso.write(str(d / "seed.iso")); iso.close()
    vmxp = vmx(k)
    vmxp.write_text(f'''.encoding = "UTF-8"
config.version = "8"
virtualHW.version = "21"
pciBridge0.present = "TRUE"
pciBridge4.present = "TRUE"
pciBridge4.virtualDev = "pcieRootPort"
pciBridge4.functions = "8"
pciBridge5.present = "TRUE"
pciBridge5.virtualDev = "pcieRootPort"
pciBridge5.functions = "8"
pciBridge6.present = "TRUE"
pciBridge6.virtualDev = "pcieRootPort"
pciBridge6.functions = "8"
pciBridge7.present = "TRUE"
pciBridge7.virtualDev = "pcieRootPort"
pciBridge7.functions = "8"
displayName = "{v['name']}"
guestOS = "rhel9-64"
memsize = "{v['mem']}"
numvcpus = "{v['cpu']}"
firmware = "bios"
scsi0.present = "TRUE"
scsi0.virtualDev = "lsilogic"
scsi0:0.present = "TRUE"
scsi0:0.fileName = "disk.vmdk"
sata0.present = "TRUE"
sata0:0.present = "TRUE"
sata0:0.deviceType = "cdrom-image"
sata0:0.fileName = "seed.iso"
ethernet0.present = "TRUE"
ethernet0.connectionType = "nat"
ethernet0.virtualDev = "vmxnet3"
ethernet0.addressType = "generated"
mks.enable3d = "FALSE"
tools.syncTime = "TRUE"
''', encoding="utf-8")
print("prepared", list(VMS))
