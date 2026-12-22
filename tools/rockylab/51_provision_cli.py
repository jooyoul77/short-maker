"""cli: bareos-fd + ReaR 설치, Director 에 클라이언트 등록(비번은 Director 가 생성)."""
from common import *
CLI, SRV = VMS["cli"]["ip"], VMS["srv"]["ip"]
ssh(CLI, "sudo dnf -y install epel-release dnf-plugins-core firewalld && sudo curl -fsSL https://download.bareos.org/current/EL_9/bareos.repo -o /etc/yum.repos.d/bareos.repo && sudo dnf -y install bareos-filedaemon rear syslinux syslinux-extlinux xorriso nfs-utils genisoimage")
# srv: 클라이언트 등록 → export 파일 생성
ssh(SRV, f"sudo bash -c 'test -f /etc/bareos/bareos-dir.d/client/cli.conf || echo \"configure add client name=cli address={CLI} password=$(openssl rand -hex 16)\" | bconsole'")
exp = ssh(SRV, "sudo cat /etc/bareos/bareos-dir-export/client/cli/bareos-fd.d/director/bareos-dir.conf").stdout
import tempfile, os
p = Path(tempfile.gettempdir()) / "bareos-dir-fd.conf"; p.write_text(exp, encoding="utf-8")
scp(CLI, p, "/tmp/bareos-dir.conf"); p.unlink()
ssh(CLI, "sudo bash -c 'cp /tmp/bareos-dir.conf /etc/bareos/bareos-fd.d/director/bareos-dir.conf && chown bareos:bareos /etc/bareos/bareos-fd.d/director/bareos-dir.conf && chmod 640 /etc/bareos/bareos-fd.d/director/bareos-dir.conf && rm /tmp/bareos-dir.conf; systemctl enable --now bareos-fd; systemctl restart bareos-fd; systemctl enable --now firewalld; firewall-cmd --permanent --add-port=9102/tcp; firewall-cmd --reload'")
ssh(SRV, "sudo systemctl reload bareos-dir || sudo systemctl restart bareos-dir")
print(ssh(SRV, "echo 'status client=cli' | sudo bconsole | tail -15").stdout)
