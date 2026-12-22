#!/bin/bash
# srv: Bareos Director/SD/WebUI + PostgreSQL + FD, ReaR NFS 저장소. (sudo 로 실행)
set -euxo pipefail
IP_SRV=192.168.96.20; NET=192.168.96.0/24
dnf -y install epel-release dnf-plugins-core firewalld nfs-utils postgresql-server postgresql-contrib
curl -fsSL https://download.bareos.org/current/EL_9/bareos.repo -o /etc/yum.repos.d/bareos.repo
dnf -y install bareos bareos-database-postgresql bareos-webui
[ -d /var/lib/pgsql/data/base ] || postgresql-setup --initdb
systemctl enable --now postgresql
# Bareos 카탈로그(부분 재실행 안전)
sudo -u postgres psql -tc "select 1 from pg_roles where rolname='bareos'" | grep -q 1 || sudo -u postgres /usr/lib/bareos/scripts/create_bareos_database
sudo -u postgres psql -lqt | grep -q bareos && sudo -u postgres psql bareos -tc "select 1 from pg_tables where tablename='job'" | grep -q 1 || {
  sudo -u postgres /usr/lib/bareos/scripts/make_bareos_tables; sudo -u postgres /usr/lib/bareos/scripts/grant_bareos_privileges; }
# 로컬 소켓 접속 허용(기본 ident → md5 가 필요하면 아래)
systemctl enable --now bareos-dir bareos-sd bareos-fd
# WebUI: admin 콘솔 사용자(비밀번호는 런타임 생성, /root/webui_admin.txt)
if [ ! -f /root/webui_admin.txt ]; then
  PW=$(openssl rand -hex 12); echo "$PW" > /root/webui_admin.txt; chmod 600 /root/webui_admin.txt
  echo "configure add console name=admin password=$PW profile=webui-admin tlsenable=false" | bconsole
fi
systemctl enable --now httpd bareos-webui-proxy
# ReaR 결과 NFS 저장소
mkdir -p /srv/rear; chmod 755 /srv/rear
grep -q /srv/rear /etc/exports || echo "/srv/rear $NET(rw,sync,no_root_squash,no_subtree_check)" >> /etc/exports
systemctl enable --now nfs-server; exportfs -ra
# 방화벽
systemctl enable --now firewalld
for p in 9101/tcp 9102/tcp 9103/tcp; do firewall-cmd --permanent --add-port=$p; done
firewall-cmd --permanent --add-service={http,https,nfs,mountd,rpc-bind}
firewall-cmd --reload
setsebool -P httpd_can_network_connect on || true
echo "SRV PROVISION DONE"
