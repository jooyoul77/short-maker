"""Bareos 백업→삭제→복구→SHA256, ReaR mkrescue. 결과 JSON + 로그 → D:\\rockylab\\logs"""
import json, time, re
from common import *
SRV, CLI = VMS["srv"]["ip"], VMS["cli"]["ip"]
LOG = LAB / "logs"; res = {}
Q = "'"


def bc(cmd, t=600):
    return ssh(SRV, f"printf '%s\\n' {Q}{cmd}{Q} | sudo bconsole", t, check=False).stdout


def sh(host, cmd, t=900):
    return ssh(host, cmd, t, check=False)


def wfile(host, path, text, owner=None):
    import base64
    b = base64.b64encode(text.encode()).decode()
    ssh(host, f"echo {b} | base64 -d | sudo tee {path} >/dev/null" + (f" && sudo chown {owner} {path}" if owner else ""))


# 1) job/fileset 정의
wfile(SRV, "/etc/bareos/bareos-dir.d/fileset/TestSet.conf",
      'FileSet {\n  Name = "TestSet"\n  Include { Options { Signature = XXH128 }\n    File = /data/bareos_test }\n}\n', "bareos:bareos")
wfile(SRV, "/etc/bareos/bareos-dir.d/job/backup-cli.conf",
      'Job {\n  Name = "backup-cli"\n  JobDefs = "DefaultJob"\n  Client = "cli"\n  FileSet = "TestSet"\n}\n', "bareos:bareos")
bc("reload")
# 2) 테스트 파일
sh(CLI, "sudo rm -rf /data/bareos_test; sudo mkdir -p /data/bareos_test/sub && cd /data/bareos_test && for i in 1 2 3; do sudo head -c 2M /dev/urandom | sudo tee f$i.bin >/dev/null; done; echo 'bareos 테스트 hello' | sudo tee sub/note.txt >/dev/null")
SHA = "cd /data/bareos_test && sudo find . -type f | sort | xargs sudo sha256sum"
before = sh(CLI, SHA).stdout; res["sha_before"] = before
# 3) 백업
out = bc("run job=backup-cli level=Full yes"); (LOG / "bareos_run.txt").write_text(out, encoding="utf-8")
st = ""
for _ in range(40):
    time.sleep(5); st = bc("list jobs")
    if re.search(r"backup-cli\s*\|\s*B\s*\|", st) and re.search(r"\|\s*[TEef]\s*\|", st.split("backup-cli")[-1][:120]):
        break
(LOG / "bareos_list_jobs.txt").write_text(st, encoding="utf-8"); res["backup_listing"] = st[-900:]
res["backup_ok"] = bool(re.search(r"backup-cli\s*\|[^\n]*\|\s*B\s*\|\s*F\s*\|[^\n]*\|\s*T\s*\|\s*$", st, re.M))
# 4) 삭제
sh(CLI, "sudo rm -rf /data/bareos_test"); res["deleted"] = sh(CLI, "ls /data/bareos_test 2>&1").stdout.strip() or "gone"
# 5) 복구
rs = bc("restore client=cli fileset=TestSet where=/ select all done yes", 900); (LOG / "bareos_restore.txt").write_text(rs, encoding="utf-8")
st2 = ""
for _ in range(40):
    time.sleep(5); st2 = bc("list jobs")
    if re.search(r"RestoreFiles\s*\|\s*R\s*\|[^\n]*\|\s*[TEef]\s*\|", st2):
        break
(LOG / "bareos_list_jobs2.txt").write_text(st2, encoding="utf-8")
after = sh(CLI, SHA).stdout; res["sha_after"] = after
res["restore_sha_match"] = (before == after and bool(before.strip()))
# 6) ReaR
wfile(CLI, "/etc/rear/local.conf",
      f"OUTPUT=ISO\nBACKUP=NETFS\nOUTPUT_URL=nfs://{SRV}/srv/rear\nBACKUP_URL=nfs://{SRV}/srv/rear\nBACKUP_PROG_EXCLUDE+=( /data/bareos_test )\nBOOTLOADER=GRUB2\n")
rr = sh(CLI, "sudo rear -v mkrescue 2>&1 | tail -40", 1800); (LOG / "rear_mkrescue.txt").write_text(rr.stdout, encoding="utf-8")
iso = sh(SRV, "sudo find /srv/rear -name '*.iso' -exec ls -l {} \\; -exec sha256sum {} \\;").stdout
res["rear_iso"] = iso; res["rear_ok"] = ".iso" in iso
res["PASS"] = bool(res["backup_ok"] and res["restore_sha_match"] and res["rear_ok"])
(LOG / "verify.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: v for k, v in res.items() if k.startswith(("backup_ok", "restore", "rear_ok", "PASS"))}, ensure_ascii=False)); print(iso)
