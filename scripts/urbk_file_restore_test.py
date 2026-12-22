"""파일 복구 테스트: Server 저장소 확인 → Client 테스트파일 → 백업 → 삭제 → 복구 검증.
사용: python scripts/urbk_file_restore_test.py [prep|backup|delete|restore|verify|all]
Prod 무변경. 계정 값은 로컬 설정 파일에서만 읽는다."""
import sys, time, hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from urbk_vm import detect, Guest

TEST_DIR = r"C:\urbk_test"
TEST_FILE = TEST_DIR + r"\restore_me.txt"
CTL = r"C:\Program Files\UrBackup\urbackupclientctl.exe"
CONTENT = "urbackup-restore-test"
HASH = hashlib.sha256(CONTENT.encode()).hexdigest()


def guests():
    d = detect()
    if not (d["server"] and d["client"]):
        raise SystemExit(f"VM 탐지 실패: {d}")
    return Guest(d["server"]), Guest(d["client"])


def prep(srv, cli):
    print(srv.ps(r"New-Item -ItemType Directory -Force C:\urbackup_store | Out-Null; "
                 r"icacls C:\urbackup_store /grant 'NT AUTHORITY\SYSTEM:(OI)(CI)F' 'BUILTIN\Administrators:(OI)(CI)F' | Out-Null; "
                 r"(Get-Acl C:\urbackup_store).Access | Format-Table IdentityReference,FileSystemRights -Auto | Out-String"))
    print(cli.ps(f"New-Item -ItemType Directory -Force {TEST_DIR} | Out-Null; "
                 f"Set-Content -Path {TEST_FILE} -Value '{CONTENT}' -NoNewline -Encoding ascii"))
    print("※ 서버 웹UI: backup storage path=C:\\urbackup_store, Client 백업대상에 C:\\urbk_test 포함 확인")


def backup(srv, cli):
    print(cli.run(CTL, "start", "-f", "-w"))


def delete(srv, cli):
    print(cli.ps(f"Remove-Item -Force {TEST_FILE}; Test-Path {TEST_FILE}"))


def restore(srv, cli):
    print(cli.run(CTL, "restore-start", "-b", "last"))
    time.sleep(20)


def verify(srv, cli):
    _, out = cli.ps(f"if(Test-Path {TEST_FILE}){{(Get-FileHash {TEST_FILE} -Algorithm SHA256).Hash}}else{{'MISSING'}}")
    ok = HASH.upper() in out.upper()
    print("VERIFY", "PASS" if ok else "FAIL", out[-80:])
    return ok


STEPS = {"prep": prep, "backup": backup, "delete": delete, "restore": restore, "verify": verify}

if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "prep"
    s, c = guests()
    for name in (list(STEPS) if step == "all" else [step]):
        print(f"== {name}")
        STEPS[name](s, c)
